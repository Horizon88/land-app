import hashlib
import json
from itertools import combinations
from pathlib import Path
import re
import sys
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_lidar_fsedge_ut as u

report = u.read(u.OUT)
cards = u.read(u.CARDS)["rows"]
rows = report["rows"]


def test_evidence_and_meter():
    meter = report["meter"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31
    assert min(meter[k] for k in ("low", "start", "end")) >= 5 * 2**30
    assert len(rows) == 3
    access = u.read(u.e.OUT / "ornvut-access.json")
    for r, c in zip(rows, cards):
        assert r["id"] == c["snowrecon_id"]
        assert len(access["plots"][r["id"]]) == 22
        assert c["tier"] == c["tier_10m"] or c["tier"] == "steep_review"
        assert c["owner_type"] == "unknown" and c["own_type"] == "private"
        assert c["block_basis"] == u.d.NO and not c["same_owner"]
        assert r["neighbors"]["count"] == r["neighbors"]["received"]
        assert r["source"]["tiles"] and all(
            t["cog"] and "/1m/" in t["url"] for t in r["source"]["tiles"]
        )
        m = r["metrics"]
        assert r["delta"] == u.delta(m, r["coarse"])
        assert m["private_road"]["route"]["polyline"]
        assert str(m["return_m"]) in " ".join(c["lidar_audit"])
        assert r["coarse"]["return_m"] == c["return_10m"]
        assert not r.get("alt_lidar_available")
        assert m["return_line"]["polyline"] and m["cat"]["polyline"]
        assert r["diligence"]["easement_map"]["source"]["date"]
    assert rows[0]["diligence"]["winter_road"]["unverified_m"] > 0
    assert rows[0]["diligence"]["exchanges"]


def test_regression_and_routes():
    rich = rows[0]
    m = rich["metrics"]
    assert rich["verified_existing"] == rich["id"]
    assert (
        rich["source"]["sha256"]
        == u.read(u.d.DATA / "report.json")["sources"][rich["id"]]["sha256"]
    )
    assert m["cat"]["polyline"] == cards[0]["cat_line"]
    assert m["return_line"]["polyline"] == cards[0]["descent"]
    assert (
        rich["proposed_tier"] == "steep_review" and rich["check"]["penalty_points"] > 0
    )
    assert m["cat_steep_cells"] == m["return_steep_cells"] == 0
    proof = rich["proof"]
    original = dict(m, cat=proof["original_cat"])
    assert m["cat_rerouted"] and m["cat"] != original["cat"]
    assert (
        hashlib.sha256(
            json.dumps({k: original[k] for k in proof["fields"]}).encode()
        ).hexdigest()
        == proof["sha256"]
    )
    for key in ("cat", "return_line"):
        assert (
            u.west.evaluate_site(cards[0], dict(m, **{key: None}))["status"]
            == "fails_on_lidar"
        )
    for v, status in [(145, "weakened"), (144.999999, "fails_on_lidar")]:
        assert u.west.evaluate_site(cards[0], dict(m, return_m=v))["status"] == status


def test_exact_footprints_and_neighbors():
    prior = u.prior_rows()
    claims = u.read(u.ROOT / "data/snowrecon_us_lidar_claims.json")
    for r in rows:
        key = "+".join(sorted(k.split(":")[1] for k in r["lots"]))
        assert (
            claims[key]["id"] == r["id"] and claims[key]["status"] == r["lidar_class"]
        )
    for r in rows[1:]:
        assert tuple(sorted(r["lots"])) not in prior
        assert r["margin"] < -5 and r["proposed_tier"] == "fail"
        expected = {
            tuple(sorted([*r["lots"], *extra]))
            for n in (1, 2)
            for extra in combinations(r["eligible"], n)
        }
        assert {tuple(v["lots"]) for v in r["extensions"]} == expected
        assert len(r["extensions"]) == len(expected)
        for v in r["extensions"]:
            old = prior.get(tuple(v["lots"]))
            if old:
                assert (
                    v["prior"] == old["snowrecon_id"]
                    and v["return_m"] == old["return_m"]
                )
            else:
                assert not v.get("prior")
            assert v["return_m"] < 145 and v["proposed_tier"] == "fail"
    assert len(rows[2]["extensions"]) == 36


def test_alternative_only_and_privacy():
    v = u.pending({}, "state-only")
    assert v["proposed_tier"] == "pending_lidar" and "metrics" not in v
    assert (
        u.pending(dict(host="example", reason="timeout"))["proposed_tier"]
        == "pending_retry"
    )
    assert not re.search(
        r'"(?:owner(?:name)?[12]?|address|mailaddr|parcel_add\w*|coparcel_url|situs|phone|email)"\s*:',
        json.dumps([report, cards]),
        re.I,
    )
