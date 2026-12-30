import copy
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh
from shapely.ops import transform

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_owner_blocks as privacy
    import snowrecon_owner_blocks as ob

report = ob.load(ob.OUT)
cards = ob.load(ob.DECK)
base, north, west, east, south = ob.SWEET_IDS


def test_benchmark_discovered_from_base_only():
    # Original raw DNRC ring and the in-memory comparison's published partition.
    raw = {
        k: transform(ob.mt.project, sh.geometry.shape(g))
        for k, g in report["benchmark_parcels"].items()
    }
    assert all(p.area > 2_000_000 for p in raw.values())
    assert all(len(g) == 1 for g in ob.mt.assemblies(raw))
    window = ob.load(ob.ROOT / "docs/snowrecon_us/colorado/montana-report.json")[
        "windows"
    ]["crazy-south"]
    assert window["stats"]["private"] == window["stats"]["candidates"] == 5
    assert (
        window["bounds"][-1]
        == 45.945
        < sh.geometry.shape(report["benchmark_parcels"][north]).centroid.y
    )
    assert (
        ob.SWEET
        not in (ob.ROOT / "docs/snowrecon_us/mtidwy-assemblies/seeds.json").read_text()
    )
    graph = ob.edges(raw)
    blocks = report["blocks"]
    assert len(next(b for b in blocks if base in b)) > 5
    assert all({base, k} in [set(g) for g in ob.groups(graph)] for k in graph[base])
    order = {k: v["order_10m"] for k, v in report["lots"].items()}
    found = ob.extensions({base}, graph, blocks, order)
    assert set(found["high_corner"]["parcels"]) == {base, north, west}
    assert len(found) == 5
    assert order[west]["road_m"] > 1000
    row = next(
        r for r in cards["rows"] if set(r["parcel"].split(" + ")) == {base, north, west}
    )
    assert row["same_owner"] and row["reused"] and row["road_m"] < 1000
    assert row["tier"] == "steep terrain review" and row["steep_max_run_m"] > 100
    assert (
        row["return_m"] == 482.558837890625 and row["vertical_m"] == 804.4054647218741
    )
    assert row["cat_clear"] and row["return_clear"] and row["sweet_restriction"]


@pytest.mark.parametrize(
    "depth,expected", [(4.999999, "strip"), (5, "strip"), (5.000001, "boundary_review")]
)
def test_width_not_area(depth, expected):
    p = sh.box(0, 0, 400, 800)
    g = sh.box(0, 0, depth, 800)
    result = ob.overlap(p, g)
    assert result["status"] == expected
    assert result["max_depth_m"] == pytest.approx(depth, abs=1e-6)
    assert ob.overlap(p, sh.box(1, 2, 2, 3))["status"] == "boundary_review"


@pytest.mark.parametrize(
    "k,area,width", [(west, 70.09749, 0.178266), (east, 236.99767, 0.181394)]
)
def test_old_pad_exclusion(k, area, width):
    lot = report["lots"][k]
    assert lot["pad"]["area_m2"] == pytest.approx(area)
    assert lot["pad"]["area_m2"] > ob.mt.overlap_limit(lot["area_m2"])
    assert lot["pad"]["max_depth_m"] == pytest.approx(width, abs=1e-6)
    assert lot["pad"]["status"] == "strip"
    row = next(r for r in cards["rows"] if r["parcel"] == k)
    assert row["m2"] <= lot["area_m2"] - area + 2


def test_gate_and_routes():
    assert len(report["seeds"]) == 13
    assert len(report["steep_replay"]) == 6
    assert len(report["boundary_review"]) == 7
    assert len(cards["rows"]) == 81
    for r in cards["rows"]:
        assert len(r["parcel_shapes"]) <= 5
        if r["tier"] not in ("pass", "discretion", "steep terrain review"):
            continue
        assert r["cat_clear"] and r["return_clear"]
        p = sh.geometry.shape(r["geometry"])
        for name in ("descent", "cat_line"):
            assert p.buffer(1e-8).covers(sh.LineString(r[name]))
        if r["tier"] == "discretion":
            assert -5 <= r["shortfall"]["margin"] < 0
        if r["tier"] == "steep terrain review":
            assert all(
                ob.classify(dict(r, status="fails_on_lidar"), a, b)[0] == "fail"
                for a, b in [(False, True), (True, False)]
            )


def test_privacy_and_comparison():
    privacy.validate(report, cards)
    assert ob.normalize(" A.B.  ") == ob.normalize("a b")
    assert not ob.normalize("unknown")
    g = {0: {1}, 1: {0, 2}, 2: {1}}
    assert ob.component(0, g, {0: "a", 1: "a", 2: "b"}) == {0, 1}
    assert ob.component(0, g, {0: None, 1: None, 2: None}) == {0}
    for extra in [
        {"OwnerName": "x"},
        {"AssessmentCode": 123},
        {"owner_hash": "0" * 64},
        {"mail": "x"},
        {"area": "raw text"},
    ]:
        row = copy.deepcopy(cards["rows"][0])
        row.update(extra)
        with pytest.raises(ValueError):
            privacy.validate(report, {"rows": [row]})


def test_clear_steep_routes_preserve_discretion():
    near = [r for r in cards["rows"] if r["tier"] == "discretion"]
    assert len(near) == 5
    steep = [r for r in near if not r["gates"]["steep"]["pass"]]
    assert sorted(r["return_m"] for r in steep) == [148.636474609375, 149.942138671875]
    for r in steep:
        assert r["snowrecon_id"] in report["steep_reviews"]
        assert ob.classify(r, True, True) == ("discretion", r["shortfall"])
        assert r["shortfall"]["margin"] == r["return_m"] - 150
        for a, b in [(True, False), (False, True)]:
            assert ob.classify(r, a, b)[0] == "fail"
        bad = copy.deepcopy(r)
        bad["gates"]["intermediate"]["value"] = 144.999
        assert ob.classify(bad, True, True) == ("fail", None)
        bad["gates"]["intermediate"]["value"] = 145
        bad["gates"]["road"]["value"] = 1001
        assert ob.classify(bad, True, True) == ("fail", None)
