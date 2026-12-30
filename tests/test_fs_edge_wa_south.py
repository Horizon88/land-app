"""Offline replay of the southern WA forest-edge review."""

import gzip
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import numpy as np
from affine import Affine

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_fs_edge_wa_south as wa

f = wa.e
out = wa.OUT
ledger = json.loads(gzip.decompress((out.parent / "wa-south.ledger.json.gz").read_bytes()))
report = wa.read(out / "report.json")


def test_cells_and_evidence():
    assert report["benchmark"] == f.benchmark()
    plan = wa.read(out / "plan.json")
    fits = wa.read(out.parent.parent / "pnw-sweep/fits.json")["rows"]
    assert plan["completed"] == [x["fit"]["cell"] for x in ledger]
    assert not plan["remaining_cells"]
    assert [x["fit"]["se_m"] for x in ledger] == sorted(x["fit"]["se_m"] for x in ledger)
    assert len(set(plan["completed"])) == len(ledger) == 13
    assert report["states"]["wa"]["totals"] == json.loads(json.dumps(f.stats(ledger)))
    for x in ledger:
        fit = x["fit"].copy()
        fit.pop("centroid_in_wa")
        assert fit in fits and fit["lat"] < 47 and fit["inside"] and fit["floor_m"] is not None
        assert x["parity"] and len(x["parcels"]) <= sum(x["counts"])
        assert report["states"]["wa"]["cells"][str(fit["cell"])] == json.loads(json.dumps(f.stats([x])))
        for r in x["parcels"] + list(x["rings"]["excluded"].values()):
            assert r["outcome"]
            if r.get("strip_review"):
                assert (
                    0 < r["overlap"]["max_width_m"] <= 5 and r["overlap"]["reason"] == "class_unverified"
                )
            if r["outcome"] == "box_edge":
                assert r["truncated_acres"] > 0
        roots = [r for r in x["parcels"] if r["outcome"] == "high_corner"]
        assert all(
            r["contact_m"] > 0 and r["max_z"] >= fit["floor_m"] + f.us.CFG["minimum_vertical_m"]
            for r in roots
        )
        assert sorted(map(wa.lot, roots)) == sorted(k for b in x["blocks"] for k in b["roots"])


def test_contiguity_and_closure():
    assert any(len(b["lots"]) > 5 for x in ledger for b in x["blocks"])
    strips = [r for x in ledger for r in x["parcels"] if r.get("strip_review")]
    assert len(strips) == 531
    assert all(
        r["max_z"] is not None
        or (r["outcome"] in ("no_pixel", "no_private_area") and r["gross_touched_max_z"] is not None)
        for r in strips
    )
    assert {"038044002000", "10050000080100", "034934000000"} <= {
        r["pid"] for r in strips if r["outcome"] == "high_corner"
    }
    for x in ledger:
        for b in x["blocks"]:
            assert b["basis"] == "contiguity (no owner field)" and b["truncated_acres"] == 0
            assert b["outcome"]
            graph = {k: set(v["same"]) for k, v in b["lots"].items()}
            options = set(f.ob.groups(graph, set(b["roots"])))
            rows = [r for r in x["layouts"] if r["block_id"] == b["block_id"]]
            actual = {tuple(r["lots"]) for r in rows}
            assert len(actual) == len(rows) and actual <= options
            if options - actual:
                assert all(len(g) > 3 for g in options - actual)
                assert any(r["tier_10m"] in ("pass", "steep_review") for r in rows)


def test_prior_and_lidar():
    rows = {r["snowrecon_id"]: r for x in ledger for r in x["layouts"]}
    sources = {uid for d in report["sources"].values() for uid in d["layouts"]}
    assert sources == {
        uid
        for uid, r in rows.items()
        if not r["known_lots"] and r["tier_10m"] in ("pass", "steep_review")
    }
    assert "FSE-250-WA-2439395B7BE4A6C4" in sources
    assert sources >= {
        uid for c in wa.read(wa.CLAIMS).values() if c["lane"] == wa.LANE for uid in c["layouts"]
    }
    assert {r["id"] for r in wa.read(out / "plan.json")["retry"]} == {
        k for k, r in rows.items() if r["tier"] == "pending_lidar"
    }
    for r in rows.values():
        assert bool(r["known_lots"]) == (r["outcome"] == "known_site_variant")
        for hits in r["known_lots"].values():
            assert hits and all(h["tier"] in ("pass", "discretion", "shadow_only") for h in hits)
        if r["tier"] == "fail":
            assert r["binding_gate"] and r["margin"] is not None
        if r["tier"] in ("pass", "steep_review"):
            assert r["lidar_class"] in ("confirmed", "confirmed_with_steep_review")
        if r["tier"] == "steep_review":
            assert r["cat_hits"] == r["return_hits"] == 0
    assert any("regression" in r for r in rows.values())
    cards = wa.read(out.parent / "wa-south.json")["rows"]
    assert (
        {r["snowrecon_id"] for r in cards}
        == set(wa.read(out / "access.json")["plots"])
        == {r["id"] for r in wa.read(out / "handoff_dd.json")["sites"]}
    )
    assert all(
        r["block_basis"] == wa.BASIS and r["owner_type"] == "unknown" and not r["same_owner"]
        for r in cards
    )
    assert 0 < report["lidar"]["used"] <= report["lidar"]["limit"] == 2**31
    assert min(report["lidar"]["low"], *report["disk"].values()) >= 5 * 2**30


def test_no_owner_fields():
    assert wa.FIELDS == "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"
    with pytest.raises(ValueError):
        wa.pnw.identify("WA", dict.fromkeys(wa.FIELDS.split(",") + ["Owner"], "privacy sentinel"))
    raw = json.dumps([ledger, report, *[wa.read(p) for p in out.glob("*.json")]]).lower()
    for token in ["privacy sentinel", "ownername", "owner_name", "mailing", "address", "@", '"owner"']:
        assert token not in raw
    for x in ledger:
        for r in x["parcels"] + list(x["rings"]["excluded"].values()):
            assert not r.get("pid") or f.valid_id(r["pid"])


def test_steep_and_discretion():
    flags = dict(f.rules.ON, lidar_required=False)
    route = dict(
        cat=[(10, 10, 0), (510, 10, 180)],
        returns=[[(510, 10, 180), (10, 10, 0)]],
        high_point=(510, 10, 180),
    )
    data = dict(
        drop=200,
        road_m=0,
        steep_sustained=True,
        return_15_25_m=180,
        transport=True,
        vert_above_floor_m=200,
        ski_ac_above_floor=400,
        models=f.us.capacity(400, 200),
        route_geometry=route,
    )
    mask = np.zeros((4, 60), bool)
    mask[3, 20] = True

    def decide(r):
        return f.rules.evaluate(r, flags=flags, sustained_mask=mask, grid=Affine.scale(10))

    assert decide(data)["steep_penalty_points"] > 0
    for key in ("returns", "cat"):
        assert decide(dict(data, route_geometry=dict(route, **{key: []})))["tier"] == "fail"
    mask[1, 20] = True
    assert decide(data)["tier"] == "fail"
    assert decide(dict(data, steep_sustained=False, return_15_25_m=145))["tier"] == "discretion"
    assert decide(dict(data, steep_sustained=False, return_15_25_m=144.999999))["tier"] == "fail"


def test_exact_claims_and_global_cards():
    claims = {k: v for k, v in wa.read(wa.CLAIMS).items() if v["lane"] == wa.LANE}
    expected = {}
    for cell in ledger:
        for row in cell["layouts"]:
            if row["known_lots"] or row["tier_10m"] not in ("pass", "steep_review"):
                continue
            key = "+".join(sorted(lot.split(":")[1] for lot in row["lots"]))
            expected.setdefault(key, []).append(row["snowrecon_id"])
            status = row["lidar_class"]
            if key in claims:
                assert claims[key]["status"] == ("pending_retry" if status == "pending_lidar" else status)
    assert len(expected) == 19
    assert 0 < len(claims) < len(expected)
    for k, v in claims.items():
        assert v["layouts"] == sorted(expected[k])
    lots = [lot for k in wa.read(wa.CLAIMS) for lot in k.split("+")]
    assert len(lots) == len(set(lots))
    assert "034917001000+038044002000" in claims
    cards = {r["snowrecon_id"] for r in wa.read(out.parent / "wa-south.json")["rows"]}
    for name in ("access", "story"):
        assert cards <= wa.read(f.ROOT / f"docs/snowrecon_{name}.json")["plots"].keys()
