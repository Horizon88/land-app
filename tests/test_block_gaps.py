"""Offline checks for the pre-block reported-site inventory."""

import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_block_gaps as gaps

report = gaps.read(gaps.OUT)
rows = report["inventory"]
sites = report["candidates"]


def test_published_inventory():
    expected = []
    for p in gaps.west.audit.deck_files():
        packet = gaps.read(p)
        if not isinstance(packet, dict):
            continue
        for r in packet.get("rows", []):
            tier = r.get("tier", r.get("calibration", {}).get("tier"))
            if tier in ("pass", "discretion", "near", "steep_review", "pending_lidar") and not r[
                "area"
            ].endswith(", CA"):
                expected.append(
                    (
                        str(p.relative_to(gaps.ROOT)),
                        r["snowrecon_id"],
                        tier,
                        [pid.strip() for pid in r["parcel"].split("+")],
                    )
                )
    assert expected == [(r["deck"], r["id"], r["tier"], r["lots"]) for r in rows]
    assert Counter(r["reason"] for r in rows) == dict(block=496, claimed=9, gap=3)
    assert {s["id"] for s in sites} == {r["id"] for r in rows if r["reason"] == "gap"}
    for r in rows:
        assert r["reason"] == ("block" if r["block_hits"] else "claimed" if r["claim_hits"] else "gap")
        assert set(r["block_hits"] + r["claim_hits"]) <= set(r["lots"])
        if r["reason"] == "claimed":
            assert r["claim_refs"]
    assert [(s["priority"], len(s["lots"])) for s in sites] == sorted(
        (s["priority"], len(s["lots"])) for s in sites
    )


def test_builder_and_exclusions():
    assert gaps.e.benchmark() == report["benchmark"]
    assert gaps.west.ob is gaps.e.ob
    assert gaps.west.BASIS == "contiguity (no owner field)"
    claims = {
        i for k in gaps.read(gaps.ROOT / "data/snowrecon_us_lidar_claims.json") for i in k.split("+")
    }
    for s in sites:
        assert claims.isdisjoint(s["lots"]) and not s["claim_hits"]
        assert s["prior_gap"] and s["comparison"]
        assert set(s["neighbors"]) == set(s["lots"])
        if s["state"] == "MT":
            assert s["outcome"] == "no_same_owner_neighbours"
            assert all(len(b) == 1 for b in s["blocks"])
            assert sorted(r["lots"] for r in s["layouts"]) == sorted(s["blocks"])
            for r in s["layouts"]:
                assert r["tier"] == "fail" and r["margin"] < 0
                assert r["lot_count_delta"] == -1 and r["road_delta_m"] == 0
                assert "check" not in r
        else:
            assert s["state"] == "ID" and s["outcome"] == "block_no_better"
            assert s["previous_lidar"]["status"] == "fails_on_lidar"
            assert not s["layouts"] and not s["blocks"]
            assert len(s["neighbors"][s["lots"][0]]) == 5
            if s["boundary"]:
                assert s["boundary"]["width_m"] > 5
                assert s["boundary"]["over_limit_m"] == s["boundary"]["width_m"] - 5
            else:
                assert s["prior_gap"] == "public or tribal class"


def test_no_promotion_or_personal_data():
    assert report["lidar"]["used"] == 0 and report["lidar"]["limit"] == 2**31
    assert min(report["disk"].values()) >= 5 * 2**30
    for state, summary in report["states"].items():
        assert summary["reported"] == Counter(r["reason"] for r in rows if r["state"] == state)
        assert not summary["block_improvement"] and not summary["new_site"]
        assert gaps.read(gaps.SHARDS / (state.lower() + ".json")) == {"rows": []}
    raw = json.dumps(report).lower()
    for token in [
        "ownername",
        "owner_full",
        "mailing",
        "address",
        "@",
        '"owner"',
        '"owner1"',
        '"owner2"',
    ]:
        assert token not in raw
