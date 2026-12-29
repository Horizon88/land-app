import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh
from affine import Affine

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_base_usfs_shadow2 as d


def test_pending_and_shadow_only():
    plan = json.loads(d.PLAN.read_text())
    report = json.loads(d.OUT.read_text())
    assert not plan["not_scanned"]
    assert sorted(r["id"] for r in report["rows"]) == sorted(d.seeds["not_scanned"])
    summary = d.old.summary({"seeds": d.pending}, report["rows"])
    assert {s: summary[s] for s in ("MT", "ID", "WY", "WA")} == report["states"]
    assert [summary[s]["scanned"] for s in ("MT", "ID", "WY", "WA")] == [2, 16, 9, 1]
    assert all(not s["distinct_sites"] for s in summary.values())
    assert all(r["diagnostic"] and r["passed"] is False for r in report["rows"] + report["sites"])
    assert all(v >= 5 * 2**30 for k, v in report["disk"].items() if k.startswith("free_"))
    assert report["disk"]["peak_scratch_bytes"] <= d.LIMIT
    assert all(len(plan["tiles"][k]["sha256"]) == 64 for r in report["rows"] for k in r["tiles"])


def test_source_decisions_and_links():
    cards = json.loads((d.DIR / "index.json").read_text())["rows"]
    source = {r["id"]: r for r in d.original["rows"]}
    assert len(cards) == 4 and sum(r["control"] for r in cards) == 1
    assert {k for r in cards for k in r["also_in"]} == {
        k for k, r in source.items() if r.get("tier") == "base-usfs" and r["area"].endswith("MT")
    }
    for card in cards:
        assert card["snowrecon_id"] not in source
        assert card["tier"] == "base-usfs" and card["passed"] is False
        assert all(
            source[k]["tier"] == "base-usfs" and source[k]["passed"] is False for k in card["also_in"]
        )
        assert card["floor_m"] == max(source[k]["floor_m"] for k in card["also_in"])
        assert card["parcels"] == sorted({p for k in card["also_in"] for p in source[k]["parcels"]})
        assert card["tiles"] and all(len(v) == 64 for v in card["tiles"].values())
        assert card["verdict"] == d.verdict(card)
        assert card["reachable_public_ac"] <= card["public_ski_ac"]
        assert (
            card["days_without_refill"]
            == d.us.capacity(
                card["reachable_public_ac"], card["reachable_vertical_m"], d.us.CFG["active"]
            )["days_without_refill"]
        )
        if card["ski_route"]:
            assert card["ski_route"]["polyline"][-1] == card["road_route"]["polyline"][0]
        else:
            assert card["verdict"] == "not confirmed" and card["usfs_gap_m"] > 0
            assert card["reachable_public_ac"] == card["days_without_refill"] == 0
            assert card["detached_approach"]["polyline"][-1] != card["road_route"]["polyline"][0]
        for leg in ("ski_route" if card["ski_route"] else "detached_approach", "road_route"):
            route = card[leg]
            line = d.old.swan.project({"type": "LineString", "coordinates": route["polyline"]})
            assert line.length == pytest.approx(route["length_m"])
            assert route["grade_pct"] == pytest.approx(100 * route["vertical_m"] / line.length)
        assert d.old.swan.project(card["geometry"]).buffer(0.01).covers(line)


@pytest.mark.parametrize("kind", ["tribal", "wilderness"])
def test_excluded_pixels_are_outside_public_metrics(kind):
    grid = Affine(3, 0, 0, 0, -3, 60)
    shape = (20, 20)
    zone = sh.box(13, 8, 26, 50)
    excluded = {kind: [zone]}
    eligible = d.ev.eligible(
        [sh.box(0, 0, 60, 60)], excluded.get("wilderness", []), excluded.get("tribal", []), shape, grid
    )
    touched = d.ev.pixels([zone], shape, grid, True)
    assert eligible.any() and not (d.old.binary_dilation(touched) & eligible).any()
    z = np.arange(400, dtype=float).reshape(shape)
    slope = np.full(shape, 20.0)
    before = d.us.above_floor((z, eligible, slope, 9), {"floor_m": 0})
    z[touched] = 10000
    assert before == d.us.above_floor((z, eligible, slope, 9), {"floor_m": 0})


def test_private_road_avoids_public_and_tribal():
    private = sh.box(3, 3, 99, 99)
    blocks = [sh.box(25, 0, 35, 65), sh.box(60, 35, 69, 100)]
    safe = d.private_area(private, blocks)
    grid = Affine(3, 0, 0, 0, -3, 105)
    z = np.zeros((35, 35))
    mask = d.ev.pixels([safe.buffer(-2.16)], z.shape, grid)
    start = np.zeros_like(mask)
    start[22, 4] = True
    reached, trace, _ = d.paths(z, mask, start, 3)
    assert reached[22, 28]
    line, _ = d.route(trace(22 * 35 + 28), z, grid)
    assert safe.covers(line) and not any(line.intersects(b) for b in blocks)


def test_verdict():
    r = dict(
        road_route=True,
        ski_route={"vertical_m": 150},
        reachable_public_ac=10,
        reachable_vertical_m=150,
        days_without_refill=3,
        steep_run_m=99,
    )
    assert d.verdict(r) == d.verdict(dict(r)) == "confirmed"
    assert d.verdict(dict(r, days_without_refill=2.99)) == "weakened"
    assert d.verdict(dict(r, steep_run_m=100)) == "weakened"
    assert d.verdict(dict(r, road_route=None)) == "not confirmed"


def test_r0_members_still_have_their_original_private_decisions():
    docs = d.DIR.parent
    members = {k for r in json.loads(d.OUT.read_text())["sites"] for k in r["also_in"]}
    decisions = {}
    for slug in ("mtidwy-assemblies", "mt-assemblies-2"):
        for row in json.loads((docs / slug / "assemblies.json").read_text())["rows"]:
            if row["snowrecon_id"] in members:
                decisions[row["snowrecon_id"]] = (row["tier"], row["passed"])
    assert len(members) == 116
    assert decisions == dict.fromkeys(members, ("fail", False))


def test_route_uses_descending_band_without_corner_jumps():
    z = np.arange(49, dtype=float).reshape(7, 7)
    allowed = np.zeros_like(z, dtype=bool)
    allowed[1:5, 2] = True
    allowed[5, 3] = True
    source = np.zeros_like(allowed)
    source[1, 2] = True
    reached, trace, drop = d.paths(z, allowed, source, 3, True)
    assert not reached[5, 3]
    assert drop[4, 2] == z[4, 2] - z[1, 2]
    assert np.all(np.diff(z.flat[trace(4 * 7 + 2)]) < 0)
