import json
import shutil
import sys
from pathlib import Path

import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_day1 as check
import snowrecon_day1 as d


def test_published():
    check.check()


def test_source_snapshots():
    for path, sha in d.SOURCE_PINS.items():
        assert d.view.digest(d.ROOT / path) == sha
    assert (
        d.view.digest(d.ROOT / d.SHARED)
        == "74f239931a43e64bb6262ef663deb703a00838ab7b2474017899f29a17861f60"
    )


def test_unmapped():
    towns = d.work()["towns"]
    for name in ("恵庭市", "千歳市"):
        assert (
            set(towns[name]["gaps"]) == set(towns[name]["cells"])
            and towns[name]["sets"] == 0
        )


@pytest.fixture
def tasks():
    return list(d.tasks(d.work(), []))[:2]


def test_down(tasks, tmp_path):
    assert {
        r["status"]
        for r in d.acquire_all(
            tasks, 503, tmp_path, tmp_path, {}, lambda *a: pytest.fail("network")
        ).values()
    } == {"ckan_down"}


def copy_fixture(url, path, tmp):
    shutil.copyfile(d.FIXTURE, path)
    return d.view.digest(path)


def test_isolation(tasks, tmp_path):
    tasks[1]["sha256"] = d.view.digest(d.FIXTURE)
    result = d.acquire_all(tasks, 200, tmp_path, tmp_path, {}, copy_fixture)
    assert [v["status"] for v in result.values()] == ["pin_mismatch", "ready"]


def test_double(tasks, tmp_path):
    t = tasks[0]
    t.pop("sha256")
    pins = {}

    def drift(url, path, tmp):
        if path.exists():
            path.write_bytes(b"changed")
        else:
            copy_fixture(url, path, tmp)
        return d.view.digest(path)

    assert d.obtain(t, tmp_path, tmp_path, pins, drift)["status"] == "pin_mismatch"
    assert not pins
    r = d.obtain(t, tmp_path, tmp_path, pins, copy_fixture)
    assert r["repeat"] == r["sha256"]
    assert d.obtain(t, tmp_path, tmp_path, pins, lambda *a: pytest.fail("redownload"))[
        "cached"
    ]


def test_placeholder(tasks, tmp_path):
    t = tasks[0]
    t.pop("sha256")
    t["kind"] = "forest"
    out = d.obtain(t, tmp_path, tmp_path, {}, copy_fixture)
    assert (
        out["status"] == "forest_source_unusable"
        and out["bytes"] == d.FIXTURE.stat().st_size
    )


@pytest.mark.parametrize(
    "vertical,gate", [(145.00, "discretion"), (144.99, "fail"), (150, "eligible")]
)
def test_dispatch(tmp_path, vertical, gate):
    result = d.fixture_dispatch(tmp_path, vertical)
    assert result["gates"] == {gate: 1}
    rows = d.cards({"fixture": result})
    assert bool(rows) == (gate == "eligible")
    if rows:
        assert set(rows[0]["travel"]) == set(d.ACCESS)
        assert "SYNTHETIC" in d.packet(rows) and "SYNTHETIC" not in d.LOOKUP.read_text()


@pytest.mark.parametrize("width,label", [(5, "sliver_review"), (6, "forest_review")])
def test_forest(width, label):
    g = sh.box(0, 0, width, 100)
    result = d.compare_forest(g, [(g, [(2, [11], "1"), (3, [27], "2")])], sh.Polygon())
    check.forest_fields(result)
    assert result["type_share"] == {"1": 0.4, "2": 0.6}
    assert result["differences"][0]["review"] == label
    with pytest.raises(ValueError):
        check.forest_fields(dict(result, extra="x"))


def test_egress():
    for url in (
        "http://geospatial.jp/ckan/x",
        "https://geospatial.jp.example/ckan/x",
        "https://geospatial.jp/other",
    ):
        with pytest.raises(ValueError):
            d.allowed(url)


def test_no_gate_bypass():
    r = next(
        r
        for r in json.loads(d.REPORT.read_text())["precheck"]["local"].values()
        if r["audit"]
    )
    assert d.qualifies(r, r["records"])
    for patch in (
        dict(steep=100),
        dict(miss=True),
        dict(review=["farm"]),
        dict(cat=False),
        dict(audit=False),
    ):
        assert not d.qualifies(dict(r, **patch), r["records"])
    r["records"][r["lots"][0]]["overlaps"]["hoan"] = [0.001, 0.001, 0.001]
    assert not d.qualifies(r, r["records"])


@pytest.mark.parametrize("town", ["寿都町", "恵庭市"])
def test_no_lots_real_phase_b(monkeypatch, tmp_path, town):
    monkeypatch.setattr(d, "CACHE", d.FIXTURE.parent)
    q = d.work()["towns"][town]
    with d.native.guarded():
        result = d.dispatch(
            town,
            q,
            dict(
                filename=d.FIXTURE.name,
                url=str(d.FIXTURE),
                sha256=d.view.digest(d.FIXTURE),
            ),
            tmp_path,
            ([None], None, None, None),
            d.mid.Budget(tmp_path, 0),
            set(),
        )
    assert result["status"] == "no_lots" and result["moj_gaps"] == sorted(q["cells"])


def test_partial_resume(monkeypatch, tmp_path):
    old = json.loads(d.REPORT.read_text())
    old["mode"] = "live"
    town = next(iter(old["work"]["towns"]))
    old["results"][town] = dict(
        status="no_lots", moj_gaps=old["work"]["towns"][town]["cells"]
    )
    previous = old["archives"][town] = dict(
        status="ready", **old["work"]["towns"][town]["pin"]
    )
    monkeypatch.setattr(d, "CACHE", tmp_path)
    monkeypatch.setattr(d, "PINS", tmp_path / "pins.json")
    monkeypatch.setattr(d.coast, "probe", lambda: dict(status=503))
    monkeypatch.setattr(d, "publish", lambda _: None)
    report = dict(
        work=d.work(),
        requests=old["requests"],
        archives={},
        results={},
        precheck=old["precheck"],
        mode="live",
    )
    d.run_live(report, old, tmp_path)
    assert report["archives"][town] == previous
    assert report["results"][town] == old["results"][town]
    assert all(
        t["status"] == "ckan_down" for n, t in report["results"].items() if n != town
    )
    assert not d.PINS.exists()
