"""Replay the western edge ledgers offline, including state-specific safeguards."""

import gzip
import hashlib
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
    import snowrecon_fs_edge_ornvut as d
    import snowrecon_fs_edge_west_report as audit

e = d.e
report = e.read(d.DATA / "report.json")
ledger = {
    st: json.loads(gzip.decompress((e.OUT / (st + ".ledger.json.gz")).read_bytes()))
    for st in audit.STATES
}
cards = [r for st in ledger for r in e.read(e.OUT / (st + ".json"))["rows"]]


def test_vendor_and_benchmark():
    # Git blob from UsaB 290df74cd8cd85c142726c79f098d4b758f4072f.
    blob = Path(e.__file__).read_bytes()
    assert (
        hashlib.sha1(b"blob " + str(len(blob)).encode() + b"\0" + blob).hexdigest()
        == "db21f4d295057a34972950738f034135eae9e5e4"
    )
    assert set(e.benchmark()) == set(report["benchmark"]) == e.rules.TRIO
    assert report["lidar"]["used"] <= 2**31 and report["lidar"]["low"] >= 5 * 2**30


@pytest.mark.parametrize("st", audit.STATES)
def test_outcomes(st):
    entries = ledger[st]
    assert not report["states"][st]["unscanned"]
    assert report["states"][st]["totals"] == json.loads(json.dumps(e.stats(entries)))
    for a in entries:
        fit = a["fit"]
        assert a["parity"] and len(a["parcels"]) <= sum(a["counts"])
        assert report["states"][st]["cells"][fit["cell"]] == json.loads(
            json.dumps(e.stats([a]))
        )
        if st == "nv" and fit["source_cell"] in ("Mount Rose", "Kingsbury", "Spooner"):
            assert fit["model"] == "Sierra #173"
        if st == "nv" and fit["source_cell"] in (331, 346, 347):
            assert fit["model"] == "R0 #288"
        if st in ("ut", "nv"):
            assert fit["block_basis"] == d.NO
        if st == "or" and fit.get("block_basis") == "same_owner":
            assert e.read(d.DATA / "or_fields.json")[fit["county"]]["owner_field"]
        high = Counter()
        for v in a["parcels"]:
            assert v["outcome"]
            if v["outcome"] == "high_corner":
                assert (
                    v["max_z"]
                    >= v["threshold_m"]
                    == fit["floor_m"] + e.us.CFG["minimum_vertical_m"]
                )
                assert v["contact_m"] >= 10
                high[d.key(v)] += 1
            if v["outcome"] == "overlap_strip":
                assert 0 <= v["overlap"]["max_depth_m"] <= 5
        assert high == Counter(k for b in a["blocks"] for k in b["roots"])
        for b in a["blocks"]:
            assert b["outcome"]
            if b["lots"]:
                assert (
                    b["acres"] > 0
                    and b["outside_cell_acres"] >= 0
                    and b["truncated_acres"] == 0
                )
                lengths = [
                    len(v["lots"])
                    for v in a["layouts"]
                    if v["block_id"] == b["block_id"]
                ]
                assert (
                    lengths
                    and lengths == sorted(lengths)
                    and 1 <= min(lengths) <= max(lengths) <= 5
                )
        for v in a["layouts"]:
            assert v["outcome"] and bool(v["known_lots"]) == (
                v["outcome"] == "known_site_variant"
            )
            if v["tier"] == "fail":
                assert v["binding_gate"] and v["margin"] is not None
            if v["tier"] in ("pass", "steep_review"):
                assert v["lidar_class"] in (
                    "confirmed",
                    "confirmed_with_steep_review",
                    "no_lidar",
                )
                if v["tier"] == "steep_review":
                    assert (
                        v["check"]["penalty_points"] > 0
                        and v["cat_hits"] == v["return_hits"] == 0
                    )
    assert len({v["snowrecon_id"] for a in entries for v in a["layouts"]}) == sum(
        len(a["layouts"]) for a in entries
    )


def test_access_claims_and_dd():
    table = e.read(e.OUT / "ornvut-access.json")
    assert (
        {r["snowrecon_id"] for r in cards}
        == set(table["plots"])
        == {r["id"] for r in e.read(d.DATA / "handoff_dd.json")["sites"]}
    )
    claims = e.read(d.ROOT / "data/snowrecon_us_lidar_claims.json")
    plan = e.read(d.DATA / "plan.json")
    layouts = {r["snowrecon_id"]: r for entries in ledger.values()
               for a in entries for r in a["layouts"]}
    assert set(plan["measured"]) == {uid for s in report["sources"].values() for uid in s["layouts"]}
    for key, claim in claims.items():
        if claim["lane"] != "FS-EDGE-ORNVUT":
            continue
        uid = claim["id"]
        row = layouts[uid]
        assert key == "+".join(sorted(k.split(":")[1] for k in row["lots"]))
        assert plan["measured"][uid]["lots"] == row["lots"]
        assert claim["status"] == row["lidar_class"] == plan["measured"][uid]["status"]
    pending = [v for v in plan["pending"] if v["id"].startswith("FSE-BearRiverPlateau-")]
    assert len(pending) == 10
    assert any(v["id"] == "FSE-BearRiverPlateau-UT-ABB5F8E5EF30A0E8" for v in pending)
    for v in plan["pending"]:
        assert v["status"] == "pending_lidar" and v["reason"]
        assert v["id"] not in plan["measured"] and not layouts[v["id"]].get("window")
    for v in cards:
        assert not v["known_lots"] and v["passed"] == (v["tier"] == "pass")
        assert v["block_basis"] == d.NO and not v["same_owner"]
        assert {v[k] for k in ["upper_lot", "return_lot", "road_lot"]} <= set(v["lots"])
        assert len(v["lots"]) == len(v["parcel_shapes"])
        row = table["plots"][v["snowrecon_id"]]
        assert len(row) == 22
        origin = tuple(round(x, 7) for x in e.travel.origin(v["geometry"]))
        for i, km in zip(row[::2], row[1::2]):
            assert round(e.travel.distance(origin, table["points"][i][-2:]) * 10) == km


def test_privacy(monkeypatch):
    marker = "in memory sentinel"
    monkeypatch.setattr(
        d,
        "query",
        lambda *a, **k: dict(
            features=[
                dict(properties={"MapTaxlot": "", "OWNER": marker}, geometry=None)
            ]
        ),
    )
    v, token = next(d.parcel("or", "Harney", [0], True))
    assert marker in token and marker not in json.dumps(v)
    for data in (ledger, report, cards):
        text = json.dumps(data)
        assert marker not in text
        assert not re.search(
            r'"(?:owner(?:name)?[12]?|address|mailaddr|parcel_add\w*|coparcel_url|website|sitecity|situs|phone|email)"\s*:',
            text,
            re.I,
        )
