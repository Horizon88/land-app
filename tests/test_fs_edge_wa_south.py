"""Offline replay of the southern WA zero-yield closure."""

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
    assert not plan["remaining_cells"] and not plan["retry"]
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
            if r["outcome"] == "overlap_strip":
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
    for x in ledger:
        for b in x["blocks"]:
            assert b["basis"] == "contiguity (no owner field)" and b["truncated_acres"] == 0
            assert b["outcome"] == "known_site_variant"
            assert set(b["roots"]) == set(b["known_roots"])
            for k, sources in b["known_roots"].items():
                assert any(k.split(":")[1] in (f.ROOT / src).read_text() for src in sources)
            graph = {k: set(v["same"]) for k, v in b["lots"].items()}
            options = {g for g in f.ob.groups(graph, set(b["roots"])) if len(g) <= 3}
            rows = [r for r in x["layouts"] if r["block_id"] == b["block_id"]]
            assert len(rows) == len(options) and {tuple(r["lots"]) for r in rows} == options
        for r in x["layouts"]:
            assert r["known_lots"] and r["outcome"] == r["tier"] == "known_site_variant"
            assert r["lidar_class"] == "not checked (known lot)"
            if r["tier_10m"] == "fail":
                assert r["binding_gate"] and r["margin"] is not None
            if r["tier_10m"] == "steep_review":
                assert r["cat_hits"] == r["return_hits"] == 0
    assert wa.read(out.parent / "wa-south.json") == {"rows": []}
    assert wa.read(out / "handoff_dd.json")["defaults"]["owner_type"] == "unknown"
    assert report["lidar"]["used"] == 0 and report["lidar"]["limit"] == 2**31
    assert min(report["disk"].values()) >= 5 * 2**30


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
