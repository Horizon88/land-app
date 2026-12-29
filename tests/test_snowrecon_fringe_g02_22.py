"""Run 99 cohort, bounded field cache and published evidence."""

import sys
from pathlib import Path
from collections import Counter
from types import SimpleNamespace
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_fringe_g02_22 as r
import check_snowrecon_fringe_g02_22 as checker


def test_scope_and_backup():
    rows = r.census()
    assert {n: Counter(x["source"] for x in xs) for n, xs in rows.items()} == {
        r.DATE: dict(open=6, snow=6, road=42, forest=6),
        r.TOYOU: dict(doyu=22, doyu_partial=8),
        r.ASHI: dict(doyu=303),
    }
    assert r.deferred(rows[r.ASHI])["exclusive_lower_bound"] > r.CAPS[1]


def test_snow_resume_and_priority():
    town = r.inputs.cached_payload(r.inputs.FRINGE)["towns"][r.DATE]
    cells = town["cells"]
    assert [x["source"] for x in cells] == ["open"] * 6 + ["snow"] * 6
    for chunk in [cells[:6], cells[6:]]:
        assert chunk == sorted(chunk, key=r.priority)
    assert all(x["native"]["sha256"] and x["stage1"] != "unknown" for x in cells)


def test_prefilter_union():
    road = dict(rdCtg="市町村道", state="通常部")
    assert r.road_gate(2000, None, {}) == "osm"
    assert r.road_gate(None, 2000, road) == "gsi"
    assert r.road_gate(None, 2000.001, road) is None
    assert r.road_gate(None, 2000, dict(road, rdCtg="市区町村道等")) is None


def test_disk_guard_and_cleanup(tmp_path, monkeypatch):
    scratch = tmp_path / "field"
    monkeypatch.setenv("SNOWRECON_SCRATCH", str(scratch))
    monkeypatch.setattr(
        r.shutil, "disk_usage", lambda _: SimpleNamespace(free=600 * r.MB - 1)
    )
    with pytest.raises(ValueError, match="600 MB"), r.workspace():
        pass
    assert not scratch.exists()
    monkeypatch.setattr(
        r.shutil, "disk_usage", lambda _: SimpleNamespace(free=600 * r.MB)
    )
    with pytest.raises(RuntimeError), r.workspace() as w:
        assert w.path.exists()
        raise RuntimeError
    assert not scratch.exists()
    scratch.mkdir()
    with pytest.raises(FileExistsError), r.workspace():
        pass
    assert scratch.exists()


def test_lru():
    with pytest.raises(ValueError):
        r.Cache(250 * r.MB + 1)
    cache = r.Cache(16)
    for k in ("a", "b", "a", "c"):
        cache.remember(k, np.zeros(1))
    assert list(cache.data) == ["a", "c"] and cache.peak == 16
    cache.remember("oversized", np.zeros(3))
    assert not cache.data


@pytest.mark.parametrize(
    "value,eligible", [(145, True), (144.99999, False), (150, False)]
)
def test_margin(value, eligible):
    row = dict(median=value, p25=135, relief_1a=150)
    assert bool(r.resume.exception(row)) == eligible
    assert not r.resume.exception(dict(row, relief_1a=140))


def test_public_fields():
    for key in ("owner", "email", "policy", "objective", "mesh_src"):
        with pytest.raises(ValueError):
            checker.public([{"nested": {key: None}}])
    checker.public(r.inputs.cached_payload(r.inputs.FRINGE))


def test_dedup():
    data = r.inputs.cached_payload(r.inputs.FRINGE)
    used = set()
    for s in data["sites"]:
        t = data["towns"][s["town"]]
        row = next(
            x
            for x in t["trials"]
            if x["outline"] == s["fingerprint"] and x["gate"] in ("find", "discretion")
        )
        checker.check_site(s, t, row, used, set())
        with pytest.raises(ValueError, match="duplicate lot"):
            checker.check_site(s, t, row, used, set())


def test_public_geometry():
    from check_snowrecon_privacy import fringe_fields, check_fringe

    check_fringe()
    d = r.inputs.cached_payload(r.inputs.FRINGE)
    lot = d["sites"][0]["map"]["parcels"][0]
    lot["geometry"]["properties"] = {}
    with pytest.raises(ValueError, match="geometry"):
        fringe_fields(d)
    del lot["geometry"]["properties"]
    lot["geometry"]["type"] = "LineString"
    with pytest.raises(ValueError, match="geometry"):
        fringe_fields(d)
