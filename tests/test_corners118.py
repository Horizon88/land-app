"""Offline acceptance for ranks 546–645."""

import hashlib, sys
from collections import Counter
from unittest.mock import patch
import pytest

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_corners118 as c
    from check_snowrecon_story import safe
    from snowrecon_dossiers import records

rows = c.read(c.D / "screen.json")
layouts = [v for r in rows for v in r["layouts"]]
summary = c.read(c.D / "summary.json")


def test_pins_and_queue():
    assert c.read(c.D / "control.json") == c.read(c.Path("data/s2p90/control.json"))
    assert c.read(c.D / "inventory.json")["pins"] == c.prev.PINS
    assert [r["id"] for r in c.batch()] == [r["id"] for r in rows]
    assert [r["rank"] for r in rows] == list(range(546, 646))
    assert summary["next_rank"] == 646 and summary["remaining"] == 5331
    old = c.read(c.prev.y.D / "run.json")
    assert (
        hashlib.sha256((c.US / "sweetgrass/sweetgrass.json").read_bytes()).hexdigest()
        == old["sweetgrass_sha256"]
    )
    mt = c.read(c.prev.x.D / "run.json")["controls"]["MT96"]["best"]
    assert (mt["drop_m"], mt["road_m"]) == (157.9189453125, 784.0867941459047)


def test_overlap_and_flags():
    flags = {i: f for r in rows for i, f in r["flags"].items()}
    assert len(flags) == 126 and all(v["verified"] for v in flags.values())
    assert sum(v["built"] for v in flags.values()) == 61
    assert sum(v["high_value"] for v in flags.values()) == 22
    assert not set(flags).intersection(c.prev.prior_ids())
    assert not summary["excluded"]
    for r in rows:
        assert r["flags"].keys() == r["boundary"].keys() == r["links"].keys()
        assert all(
            set(v) == {"sma", "pad", "state", "tribal"} for v in r["boundary"].values()
        )
        graph = {
            i: {
                j
                for j, t in edges.items()
                if j in r["flags"] and t["reason"] == "same group" and t["connected"]
            }
            for i, edges in r["links"].items()
        }
        groups = c.a.gate.same_owner(
            graph, dict.fromkeys(graph, r["id"]), [r["corner"]]
        )
        assert [list(g) for g in groups if len(g) <= 3] == [
            v["lots"] for v in r["layouts"]
        ]
    assert len(layouts) == 129 and all(v["area_m2"] > 0 for v in layouts)


def test_station_gate_and_no_tnm_for_failed_fits():
    assert (
        Counter(v["status"] for v in layouts)
        == summary["statuses"]
        == dict(
            floor_near_miss=83,
            floor_fail=10,
            missing_cache=5,
            **{"below proxy threshold": 31}
        )
    )
    assert not any("tnm" in r.get("host", "") for r in c.records())
    assert not any(c.eligible(v) for v in layouts)
    assert c.read(c.D / "validity.json")["measurements"] == []
    for v in layouts:
        f = v["fit"]
        assert c.prefilter(f) == v["prefilter"]
        assert f["n"] == len(f["stations"]) and all(
            s["ghcn"].startswith("USS") for s in f["stations"]
        )
        assert "return_m" not in v and "days" not in v
        if f["n"] == 5:
            assert v["status"] == "floor_near_miss"
        if v["prefilter"] != "qualified":
            assert "proxy" not in v
            assert not c.eligible(dict(v, status="shortlist", proxy={"best": True}))
        elif "proxy" in v:
            if v["proxy"]["maximum_m"] is None:
                assert v["r_p90"] is None and v["r_median"] is None
                continue
            assert v["r_p90"] < 150
            assert v["r_p90"] == (v["proxy"]["maximum_m"] or 0) * 0.9306833983331612
        else:
            assert v["status"] == "missing_cache"
    assert [r["rank"] for r in rows if any("tile" in v for v in r["layouts"])] == [
        559,
        578,
        597,
        603,
        626,
    ]


def test_frozen_discretion():
    for gap in [
        134.17776362629957,
        257.42980343981844,
        164.99746786214428,
        44.985198910878125,
        0.01,
    ]:
        assert (
            c.prev.x.b.evaluate(2000 - gap, 2000, 500, 4, 149, 200, 200)
            == "floor failure"
        )
    for state in ["contact_only", "ownership_unverified", "multi-owner"]:
        assert not c.a.same_block(["a"], {"a": state})


def test_meter_and_privacy():
    req = [r for r in c.records() if "kind" in r]
    assert sum(r["bytes"] for r in req) == summary["bytes"] == 24118213 < 0.3 * c.GiB
    assert len(req) == summary["requests"] == 179
    for r in req:
        assert r["utc"] and r["free"] >= (6 if r["kind"] == "metadata" else 7) * c.GiB
        if r["kind"] == "metadata":
            assert r["bytes"] <= 1000000
    for file in c.D.glob("*.json"):
        safe(c.read(file))
    safe(c.records())


def test_clean_fences(tmp_path):
    work = tmp_path / "lane"
    work.mkdir()
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / c.marker).write_text(c.marker)
    tile = shared / "tile"
    tile.write_text("keep")
    with pytest.raises(ValueError, match="shared"):
        c.clean(shared, "fixture", [shared])
    with pytest.raises(ValueError, match="unmarked"):
        c.clean(work, "fixture", [shared])
    (work / c.marker).write_text(c.marker)
    (work / "link").symlink_to(tile)
    with pytest.raises(ValueError, match="outside"):
        c.clean(work, "fixture", [shared])
    assert tile.read_text() == "keep"


def test_archive():
    archive = c.read(c.US.parent / "dossiers/us-corners118.json")
    assert len(archive) == len(layouts)
    assert len(c.read(c.D / "travel.json")) == len(layouts)
    for (key, v), entry in zip(records("corners118", "+screen"), archive):
        assert (
            entry["id"] == hashlib.sha256(("+screen:" + key).encode()).hexdigest()[:16]
        )
        assert entry["geometry"]["coordinates"] == [v["fit"]["lon"], v["fit"]["lat"]]
        assert len(c.read(c.D / "travel.json")[key]) == 7
