"""Offline audit of exact Boundary parcel sets and 1 m evidence."""

import math
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_neighbour_lidar_boundary as b
    import snowrecon_discretion as discretion

report = b.read(b.OUT)
sites = report["sites"]


def test_edges_and_footprints():
    assert len(sites) == 6
    assert sum(len(s["adjoining"]) for s in sites.values()) == 37
    for r in b.CARDS:
        key = b.uid(r)
        s = sites[key]
        expected = {(k, j) for k in r["lots"] for j in b.f.block(r)["lots"][k]["neighbors"]}
        assert expected == {(v["root"], v["lot"]) for v in s["adjoining"]}
        for v in s["adjoining"]:
            assert v["shared_edge_m"] > 0 and v["acres"] > 0
            assert v["reason"] in ("public", "different recorded group", "already included")
            assert (v["reason"] == "already included") == (v["lot"] in r["lots"])
        assert s["outcome"] == "no_eligible_neighbours"
        assert b.combinations(r["lots"], s["adjoining"]) == [sorted(r["lots"])]
        assert len(s["layouts"]) == 1
        layout = s["layouts"][0]
        assert layout["lots"] == r["lots"] and layout["delta"]["lots"] == 0
        assert all(
            t["cog"] and t["url"].startswith("https://prd-tnm.s3.amazonaws.com/")
            for t in layout["source"]["tiles"]
        )


def test_order_and_limit():
    layouts = b.combinations(["a"], [dict(root="a", lot=k, reason="eligible") for k in "bcdef"])
    assert [len(v) for v in layouts] == [1] + [2] * 5 + [3] * 10 + [4] * 10 + [5] * 5


def test_claims_routes_and_regression():
    claims = b.read(b.CLAIMS)
    assert len({frozenset(k.split("+")) for k in claims}) == len(claims)
    assert Counter(s["layouts"][0]["proposed_tier"] for s in sites.values()) == dict(
        fail=3, near=1, steep_review=2
    )
    for r in b.CARDS:
        key = b.uid(r)
        site = sites[key]
        layout = site["layouts"][0]
        v = layout["measurement"]
        claim = claims["+".join(sorted(b.members(r)))]
        assert claim["id"] == key and claim["status"] == v["check"]["status"]
        assert site["published_tier"] == r["tier"] == b.read(b.f.OUT)["sites"][key]["published_tier"]
        assert key in b.read(b.e.ROOT / "docs/snowrecon_access.json")["plots"]
        assert key in b.read(b.e.ROOT / "docs/snowrecon_story.json")["plots"]
        assert v["routes"]["return_line"]["vertical_m"] == v["return_m"]
        assert not v["routes"]["private_road"]["missing"]
        if v["check"]["steep_review"]:
            assert v["routes"]["cat"] and v["routes"]["return_line"]
            assert v["cat_hits"] == v["return_hits"] == 0
        if r["tier"] == "steep_review":
            assert (v["vertical_m"], v["return_m"], v["tier"]) == (
                r["vertical_m"],
                r["return_m"],
                r["tier"],
            )
        assert str(v["return_m"]) in " ".join(r["lidar_audit"])
    assert report["regression"] == dict(
        id=b.uid(b.f.BEN), tier="discretion", return_m=b.f.BEN["return_m"]
    )


def test_exact_margin_privacy_and_meter():
    cfg = b.e.us.CFG
    edge = cfg["minimum_return_m"] - cfg["discretion_margin_m"]
    row = dict(gates=dict(intermediate=False, capacity=True, floor=True), return_15_25_m=edge)
    assert discretion.decide(row, cfg)[0] == "discretion"
    assert discretion.decide(dict(row, return_15_25_m=math.nextafter(edge, 0)), cfg)[0] == "fail"
    m = report["meter"]
    assert 0 < m["used"] <= m["limit"] == 2**31
    assert min(m[k] for k in ("before", "low", "after")) >= 5 * 2**30
    for token in ('"owner"', "owner_1", "mailing", "address", "ownername", "@"):
        assert token not in b.OUT.read_text().lower()
