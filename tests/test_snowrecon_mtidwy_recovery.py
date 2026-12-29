import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_mtidwy_recovery as r
    from check_snowrecon_privacy import check_us_metrics


@pytest.mark.parametrize(
    "key,name",
    [
        ("mt", None),
        ("red", None),
        ("wy", None),
        ("south", None),
        ("id", "Boise"),
        ("gaps", "Adams"),
        ("gaps", "Elmore"),
        *(("id", n) for n in r.LOCAL),
    ],
)
def test_field_boundary(key, name, tmp_path):
    fields = r.allowed(key, name)
    props = dict.fromkeys(fields.split(","))
    path = tmp_path / "page.json"
    data = dict(counts=[1], features=[dict(properties=props, geometry=None)])
    path.write_text(json.dumps(data))
    assert r.batch(path, key, name) == data
    props["unexpected"] = None
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="source fields"):
        r.batch(path, key, name)


def test_short_page_is_never_published(tmp_path):
    path = tmp_path / "page.json"
    path.write_text(json.dumps(dict(counts=[1], features=[])))
    with pytest.raises(ValueError, match="incomplete batch"):
        r.batch(path, "mt", None)


def test_no_bridging_disconnected_pieces():
    square = sh.box(0, 0, 1, 1)
    g = r.union_parts([square, square, sh.box(1, 0, 2, 1), sh.box(4, 0, 5, 1)])
    assert g.area == 3 and len(g.geoms) == 2


def test_disk_guard(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(r.shutil, "disk_usage", lambda p: SimpleNamespace(free=5 * 2**30 - 1))
    with pytest.raises(RuntimeError):
        r.preflight()


def test_corridors_diagnostic_only():
    folder = r.ROOT / "docs/bitterroot/evidence"
    r.check_evidence(folder)
    data = r.read(folder / "base_usfs.json")
    assert data["diagnostic"]
    assert all("tier" not in row and "passed" not in row for row in data["rows"])
    flags = [row["ward_bear_creek"] for row in data["rows"]]
    assert flags == sorted(flags, reverse=True)


def test_published():
    r.validate(r.OUT, check_us_metrics)
    report = r.read(r.OUT / "report.json")
    cov = r.read(r.OUT / "coverage.json")
    assert len(report["sites"]) == report["distinct_pass_sites"]
    assert cov["free_before"] >= 5 * 2**30 and cov["scratch_bytes"] <= 2 * 2**30
    for key, grid in cov["grids"].items():
        assert len(grid) == len({row["cell"] for row in grid})
        assert all(row["voids"] == 0 or "rerun_voids" in row for row in grid)


def test_existing_decisions_unchanged():
    import hashlib

    # Compare decisions independently of timestamps and input stamps. Some
    # source branches are still awaiting merge at recovery build time.
    checks = {
        "bitterroot": "637ea5eb2e6bb6812867ec79d8711479424ee5d4f3fe2db75b0201f404c7741e",
        "snowrecon_us/clearwater": "162b0ccaa412f710a50fd6e8438d8e8711806503d79acd46095712a4551bec7a",
        "snowrecon_us/id-sweep": "4b65a0c2211dad360987eb7a7435874b0548adb373a262931f6ae2b867a32345",
        "snowrecon_us/mtid-gaps": "9be9b47535c26dccddaba4b99c1187d9dceff1a72887345d3adff12de0cb8a48",
        # Nine Wyoming cards after removing the duplicate Teton pair already in id-sweep.
        "snowrecon_us/wy-sweep": "dec8269bf3e84fe24d7c66cab013d16bbd55cae9b8fe5035c9a63b320ca3a7a3",
    }
    published = {x["parcel"] for x in r.read(r.OUT / "index.json")["rows"]}
    for deck, digest in checks.items():
        path = r.ROOT / "docs" / deck / "index.json"
        if not path.exists():
            assert deck in ("snowrecon_us/wy-sweep", "snowrecon_us/mtid-gaps")
            continue
        rows = r.read(path)["rows"]
        decisions = [(x.get("ids", x.get("parcel")), x["calibration"]["tier"], x["passed"]) for x in rows]
        assert hashlib.sha256(json.dumps(decisions).encode()).hexdigest() == digest
        for x in rows:
            assert not published.intersection(x.get("parcel", "").split("+"))
