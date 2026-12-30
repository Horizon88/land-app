"""Offline acceptance for the #313 forest-edge extension."""

from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh
from affine import Affine

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_fs_edge_corners as f

report = f.read(f.OUT / "report.json")
ledger = {s: json.loads(gzip.decompress((f.OUT / (s + ".ledger.json.gz")).read_bytes())) for s in f.SRC}
cards = [r for st in f.SRC for r in f.read(f.OUT / (st + ".json"))["rows"]]
layouts = {r["snowrecon_id"]: r for entries in ledger.values() for e in entries for r in e["layouts"]}


def test_sweet_grass():
    assert set(f.benchmark()) == set(report["benchmark"]) == f.rules.TRIO
    for st in ledger:
        assert any(
            r["acres"] > 500 for e in ledger[st] for r in e["parcels"] if r["outcome"] == "high_corner"
        )
    assert any(len(b["lots"]) > 5 for e in ledger["id"] for b in e["blocks"])


@pytest.mark.parametrize("st", ["id", "wy"])
def test_all_cells_and_counts(st):
    entries = ledger[st]
    assert [e["fit"] for e in entries] == list(f.cells(st))
    assert len(entries) == {"id": 54, "wy": 63}[st]
    assert report["states"][st]["totals"] == json.loads(json.dumps(f.stats(entries)))
    for e in entries:
        assert e["parity"] and len(e["parcels"]) <= sum(e["counts"])
        assert report["states"][st]["cells"][str(e["fit"]["cell"])] == json.loads(json.dumps(f.stats([e])))
        roots = Counter()
        for v in e["parcels"]:
            assert v["outcome"] and v["threshold_m"] == e["fit"]["floor_m"] + f.us.CFG["minimum_vertical_m"]
            if v["outcome"] == "high_corner":
                assert v["max_z"] >= v["threshold_m"] and v["contact_m"] > 0
                roots[v["county"] + ":" + v["pid"]] += 1
            if v["outcome"] == "box_edge":
                assert v["truncated_acres"] > 0
            if v.get("overlap", {}).get("status") == "strip":
                assert 0 <= v["overlap"]["max_depth_m"] <= 5 and v["overlap"]["area_m2"] > 0
        assert roots == Counter(k for b in e["blocks"] for k in b["roots"])
        for b in e["blocks"]:
            assert b["outcome"]
            if not b["lots"]:
                assert b["reason"] == "duplicate_id"
                continue
            sites = [r for r in e["layouts"] if r["block_id"] == b["block_id"]]
            sizes = [len(r["lots"]) for r in sites]
            assert sizes == sorted(sizes)
            graph = {k: set(v["same"]) for k, v in b["lots"].items() if "outcome" not in v}
            graph = {k: g & graph.keys() for k, g in graph.items()}
            options = set(f.ob.groups(graph, graph.keys() & set(b["roots"])))
            actual = {tuple(r["lots"]) for r in sites}
            assert actual <= options
            assert not options - actual or (
                all(len(g) > 3 for g in options - actual)
                and any(r["tier"] in ("pass", "steep_review") for r in sites)
            )


def test_lidar_and_tiers():
    meter = report["lidar"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31
    assert min(meter["low"], *report["disk"].values()) >= 5 * 2**30
    assert len(layouts) == sum(len(e["layouts"]) for rows in ledger.values() for e in rows)
    source_ids = Counter(k for d in report["sources"].values() for k in d["layouts"])
    assert source_ids == Counter(k for k, r in layouts.items() if r["tier_10m"] in ("pass", "steep_review"))
    assert all(t["cog"] for d in report["sources"].values() for t in d.get("tiles", []))
    proofs = []
    for k, r in layouts.items():
        assert r["outcome"] and bool(r["known_lots"]) == (r["outcome"] == "known_site_variant")
        if r["tier"] == "fail":
            assert r["binding_gate"] and r["margin"] is not None
        if r["tier"] == "pending_lidar":
            assert r["reason"] and r["missing_cells"] > 0
        if r["tier"] in ("pass", "steep_review"):
            assert r["lidar_class"] in ("confirmed", "confirmed_with_steep_review", "no_lidar")
            if r["lidar_class"] == "no_lidar":
                assert report["sources"][r["window"]]["products"] == []
        if r["tier"] == "discretion":
            assert -5 <= r["margin"] < 0 and sum(g["pass"] is False for g in r["gates"].values()) == 1
            assert f.us.gate(r["shortfall"]["value"], r["shortfall"]["threshold"])["margin"] == r["margin"]
        if "regression" in r:
            proof = r["regression"]
            assert hashlib.sha256(json.dumps(proof["metrics"]).encode()).hexdigest() == proof["sha256"]
            proofs.append(proof)
    assert proofs
    assert {k for d in f.read(f.OUT / "plan.json")["retry"] for k in d["layouts"]} == {
        k for k, r in layouts.items() if r["tier"] == "pending_lidar"
    }


def test_steep_and_discretion():
    flags = dict(f.rules.ON, lidar_required=False)
    route = dict(
        cat=[(10, 10, 0), (510, 10, 180)], returns=[[(510, 10, 180), (10, 10, 0)]], high_point=(510, 10, 180)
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


def test_privacy(monkeypatch):
    marker = "opaque comparison sentinel"
    props = dict(PARCEL_ID=None, County=None, PUBLIC_STD=None, OWNER1=marker, OWNER2=None)
    monkeypatch.setattr(f, "basis", lambda st: "same_owner")
    monkeypatch.setattr(f, "query", lambda *a, **kw: dict(features=[dict(properties=props, geometry=None)]))
    record, token = next(f.parcel("id", [None], True))
    assert marker in token and marker not in json.dumps(record)
    for p in f.OUT.iterdir():
        if p.suffix not in (".json", ".gz"):
            continue
        text = gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()
        assert marker not in text
        assert not re.search(
            r'"(?:owner(?:name)?[12]?|address|mailaddr|situs|phone|email|legal|lastsell)"\s*:', text, re.I
        )


def test_access_and_cards():
    table = f.read(f.OUT / "access.json")
    assert (
        set(table["plots"])
        == {r["snowrecon_id"] for r in cards}
        == {k for k, r in layouts.items() if r.get("representative")}
    )
    seen = set()
    for v in cards:
        assert not v["known_lots"] and not seen.intersection(v["lots"])
        seen.update(v["lots"])
        assert v["passed"] == (v["tier"] == "pass")
        assert {v[k] for k in ["upper_lot", "road_lot", "return_lot"]} <= set(v["lots"])
        assert sh.geometry.shape(v["geometry"]).is_valid and len(v["lots"]) == len(v["parcel_shapes"])
        row = table["plots"][v["snowrecon_id"]]
        assert len(row) == 22
        origin = tuple(round(x, 7) for x in f.travel.origin(v["geometry"]))
        for i, km in zip(row[::2], row[1::2]):
            assert round(f.travel.distance(origin, table["points"][i][-2:]) * 10) == km
        points = [table["points"][i] for i in row[::2]]
        assert (
            points[1][2] == "public"
            and points[3][5]
            and points[5][6]
            and points[9][1] >= 50000
            and points[10][1] >= 100000
        )
