"""Replay north Washington counts and guard against cross-lane or private data."""

import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_fs_edge_wa_north as wa

e = wa.e
audit = e.read(wa.DATA / "report.json")
plan = e.read(wa.DATA / "plan.json")
ledger = json.loads(gzip.decompress((e.OUT / "wa-north.ledger.json.gz").read_bytes()))
cards = e.read(e.OUT / "wa-north.json")["rows"]
layouts = {r["snowrecon_id"]: r for a in ledger for r in a["layouts"]}


def test_north_and_sweet_grass():
    assert set(e.benchmark()) == set(audit["benchmark"]) == e.rules.TRIO
    fits = e.read(e.OUT.parent / "pnw-sweep/fits.json")["rows"]
    eligible = {
        v["cell"]: v
        for v in fits
        if v["inside"] and v["lat"] >= 47 and v["floor_m"] is not None
    }
    assert len(eligible) == len(ledger) == 15
    assert not audit["unscanned"] and not plan["remaining_cells"]
    assert [v["fit"]["source_cell"] for v in ledger] == sorted(
        eligible, key=lambda k: eligible[k]["se_m"]
    )
    for a in ledger:
        fit = a["fit"]
        assert (
            fit["lat"] >= 47
            and fit["floor_m"] == eligible[fit["source_cell"]]["floor_m"]
        )
        assert fit["block_basis"] == wa.d.NO and fit["fields"] == wa.FIELDS
        assert a["parity"] and len(a["parcels"]) <= sum(a["counts"])
        assert json.loads(json.dumps(e.stats([a]))) == audit["cells"][fit["cell"]]
    assert json.loads(json.dumps(e.stats(ledger))) == audit["totals"]
    assert audit["lidar"]["used"] <= 2**31 and audit["lidar"]["low"] >= 5 * 2**30
    assert min(audit["disk"].values()) >= 5 * 2**30


def test_lots_and_layouts():
    assert len(layouts) == sum(len(a["layouts"]) for a in ledger)
    for a in ledger:
        high = Counter()
        for r in a["parcels"] + a.get("neighbors", {}).get("excluded", []):
            assert r["outcome"]
            if r["outcome"] == "high_corner":
                assert (
                    r["contact_m"] >= 10
                    and r["max_z"] >= r["threshold_m"] == a["fit"]["floor_m"] + 150
                )
                high[wa.d.key(r)] += 1
            if r["outcome"] == "duplicate_id":
                assert r["matching_records"] > 1
            if r["outcome"] == "overlap_strip":
                assert 0 <= r["overlap"]["max_depth_m"] <= 5
        assert high == Counter(k for b in a["blocks"] for k in b["roots"])
        for b in a["blocks"]:
            assert b["basis"] == wa.d.NO and b["outcome"]
            if not b["lots"]:
                assert b["reason"] == "duplicate_id"
                continue
            assert b["truncated_acres"] == 0 and b["outside_cell_acres"] >= 0
            lengths = [
                len(r["lots"]) for r in a["layouts"] if r["block_id"] == b["block_id"]
            ]
            assert lengths == sorted(lengths) and 1 <= min(lengths) <= max(lengths) <= 5
    assert any(b["acres"] and b["acres"] > 500 for a in ledger for b in a["blocks"])
    for r in layouts.values():
        assert r["outcome"] and bool(r["known_lots"]) == (
            r["outcome"] == "known_site_variant"
        )
        if r["tier"] == "fail":
            assert r["binding_gate"] and r["margin"] is not None
        if r["tier"] in ("pass", "steep_review"):
            assert r["lidar_class"] in (
                "confirmed",
                "confirmed_with_steep_review",
                "no_lidar",
            )
        if r["tier_10m"] == "steep_review" and r["tier"] == "pending_lidar":
            assert r["cat_hits"] == r["return_hits"] == 0 and r["missing_cells"] > 0


def test_exact_claims_and_access():
    seen = set()
    claims = e.read(wa.ROOT / "data/snowrecon_us_lidar_claims.json")
    for key, v in claims.items():
        if v["lane"] != "WA-NORTH-FOLLOW":
            seen.update(key.split("+"))
        if v["lane"] == "FS-EDGE-WA-NORTH":
            measured = plan["measured"][v["id"]]
            assert key == "+".join(sorted(k.split(":")[1] for k in measured["lots"]))
            assert measured["status"] == layouts[v["id"]]["lidar_class"] == v["status"]
    assert set(plan["measured"]) == {
        uid for uid, r in layouts.items() if r["lidar_class"] == "fails_on_lidar"
    }
    assert {v["id"] for v in plan["retry"]} == {
        uid for uid, r in layouts.items() if r["tier"] == "pending_lidar"
    }
    access = e.read(e.OUT / "wa-north-access.json")
    dd = e.read(wa.DATA / "handoff_dd.json")["sites"]
    assert (
        {v["id"] for v in dd}
        == set(access["plots"])
        == {c["snowrecon_id"] for c in cards}
    )
    assert all(v["owner_type"] == "unknown" for v in dd)
    for c in cards:
        assert (
            c["owner_type"] == "unknown"
            and not c["same_owner"]
            and c["block_basis"] == wa.d.NO
        )
        assert not c["known_lots"] and not c["passed"] and c["tier"] == "pending_lidar"
        assert not seen.intersection(k.split(":")[1] for k in c["lots"])
        assert {c[k] for k in ("upper_lot", "return_lot", "road_lot")} <= set(c["lots"])
        row = access["plots"][c["snowrecon_id"]]
        assert len(row) == 22
        origin = tuple(round(x, 7) for x in e.travel.origin(c["geometry"]))
        for i, km in zip(row[::2], row[1::2]):
            assert round(e.travel.distance(origin, access["points"][i][-2:]) * 10) == km


def test_privacy_and_allowlist(monkeypatch):
    marker = "private sentinel"

    def fake(*args, **kw):
        assert kw["outFields"] == "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"
        return dict(features=[dict(properties=dict(OBJECTID=1, OWNER=marker))])

    monkeypatch.setattr(wa.d, "query", fake)
    with pytest.raises(AssertionError):
        list(wa.parcel("wa", "WA", [1]))
    payload = json.dumps(
        [
            ledger,
            audit,
            cards,
            plan,
            e.read(wa.DATA / "handoff_dd.json"),
            e.read(e.OUT / "wa-north-access.json"),
        ]
    )
    assert marker not in payload and not re.search(
        r'"(?:owner(?:name)?[12]?|address|mailaddr|situs|phone|email)"\s*:',
        payload,
        re.I,
    )
