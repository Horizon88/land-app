"""Offline verification of four specific follow-ups, independent of live TNM."""

import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_lidar_fsedge_idwy as lane

f = lane.f
report = f.read(lane.OUT)
cards = lane.cards()


def test_claims_and_frozen_tiers():
    ledger = f.read(lane.CLAIMS)
    access = f.read(f.OUT / "access.json")["plots"]
    seen = set()
    for key in ledger:
        assert seen.isdisjoint(key.split("+"))
        seen.update(key.split("+"))
    assert list(report["sites"]) == [cards[i]["snowrecon_id"] for i in lane.ORDER]
    for i, row in cards.items():
        uid = row["snowrecon_id"]
        site = report["sites"][uid]
        assert site["lots"] == row["lots"]
        assert (
            row["tier"]
            == site["published"]
            == {106: "pending_lidar", 122: "discretion", 29: "discretion", 139: "near"}[i]
        )
        assert not row["passed"] and len(access[uid]) == 22
        assert site["line"] == row["lidar_followup"] == lane.line(site)
        key = "+".join(f.west.prior.lots(row))
        assert ledger[key]["id"] == uid and ledger[key]["status"] == site["status"]
        lots = lane.block(i, row)["lots"]
        adjacent = site["neighbors"]["adjoining"]
        assert sorted(adjacent) == lane.adjacent(row, lots)
        if i != 106:
            assert all(adjacent[k]["tests"] for k in lane.eligible(row, lots))
        for k, record in adjacent.items():
            assert record["reason"]
            for v in record["tests"]:
                assert set(v["lots"]) == (set(row["lots"]) - {v["removed"]}) | {k}
                assert len(v["lots"]) <= 5
                assert v["id"] in report["sources"][v["window"]]["layouts"]
                assert v["return_margin_m"] == v["return_m"] - f.us.CFG["minimum_return_m"]
                assert v["capacity_margin_days"] == v["days"] - f.us.CFG["capacity_target_days"]
                assert not v["closes_all"]


def test_cog_replay():
    meter = report["meter"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31
    assert min(meter["low"], meter["end"]) >= 5 * 2**30
    for src in report["sources"].values():
        assert src["products"] and all(t["cog"] for t in src["tiles"])
    for uid, site in report["sites"].items():
        if site["status"] == "pending_retry":
            assert site["missing_cells"] == report["sources"][uid]["retry"]["missing_cells"][uid] > 0
            assert site["host"] and "metrics" not in site
            continue
        m = site["metrics"]
        proof = site["proof"]
        assert proof["id"] == uid
        values = {k: m[k] for k in proof["fields"]}
        assert hashlib.sha256(json.dumps(values).encode()).hexdigest() == proof["sha256"]
        for k, v in site["baseline_10m"].items():
            assert site["delta_from_10m"][k] == m[k] - v
        assert m["cat"]["polyline"] and m["return_line"]["polyline"] and m["private_road"]["status"]
        assert m["return_steep_cells"] == m["cat_steep_cells"] == 0
        assert f.west.evaluate_site(site, m.copy()) == site["check"]
    wy = report["sites"][cards[29]["snowrecon_id"]]
    assert wy["metrics"]["return_m"] == cards[29]["return_m"] == 146.154296875
    assert wy["proposed_tier"] == "discretion" and wy["margin"] == -3.845703125


def test_both_routes_and_exact_margin():
    site = report["sites"][cards[29]["snowrecon_id"]]

    def classify(**kw):
        return f.west.evaluate_site(site, dict(site["metrics"], **kw))["status"]

    assert classify(return_m=145) == "weakened"
    assert classify(return_m=144.999999999) == "fails_on_lidar"
    high = dict(steep_max_run_m=f.west.rt.terrain.SUSTAINED_M, return_m=150)
    assert classify(**high) == "confirmed_with_steep_review"
    for field in ["cat_steep_cells", "return_steep_cells"]:
        assert classify(**high, **{field: 1}) == "fails_on_lidar"


def test_privacy():
    for p in [lane.OUT, lane.CLAIMS, f.OUT / "id.json", f.OUT / "wy.json"]:
        assert not re.search(
            r'"(?:owner(?:name)?[12]?|address|mailaddr|situs|phone|email|legal|lastsell)"\s*:',
            p.read_text(),
            re.I,
        )
