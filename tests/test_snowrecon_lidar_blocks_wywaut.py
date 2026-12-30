"""Reconcile the three ledgers, route proof, claims and public sidecars offline."""

import hashlib
import json
import re
import sys
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import pytest
from shapely.geometry import shape, LineString

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_lidar_blocks_wywaut as w

data = w.read(w.OUT)
sites = data["sites"]
cards = w.read(w.CARDS)
layouts = data["layouts"]


def test_wy_first():
    assert list(data["counts"]) == ["WY", "WA", "UT"]
    wy = data["wyoming"]
    assert wy == w.wyoming()
    assert len(wy["blocks"]) == 30 and len(wy["layouts"]) == 63
    assert all(r["tier"] == "fail" and r["reason"] for r in wy["layouts"])


@pytest.mark.parametrize("st,n,extra", [("WA", 291, 3), ("UT", 882, 1)])
def test_inherit(st, n, extra):
    published = w.layouts(st)
    pending = {k for k, d in published.items() if d["result"]["tier"] == "pending_lidar"}
    assert len(pending) == n
    actual = {k for k in layouts if k in published}
    assert len(actual) == n + extra and pending <= actual
    assert data["counts"][st]["classes"] == Counter(
        s["lidar_check"]["status"] for s in sites.values() if s["state"] == st
    )
    for k in actual:
        r = layouts[k]
        s = sites[r["site"]]
        src = published[k]["result"]
        assert k in s["members"] and set(src["lots"]) <= set(s["lots"])
        assert (src["tier"], src["passed"], src["floor_m"]) == (
            r["published"],
            r["passed_at_source"],
            r["floor_m"],
        )
        assert s["lidar_check"]["status"] == r["lidar_class"]
        assert s["lidar_pass"] == r["lidar_pass"]
        assert s["proposed_tier_under_standing_rules"] == r["proposed_tier_under_standing_rules"]
    for r in cards["rows"]:
        src = w.layouts("UT")[w.key(r)]["result"]
        assert r["tier"] == src["tier"] and r["passed"] == src["passed"]


def test_claims_and_sources():
    def unique(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)

    claims = json.loads(w.CLAIMS.read_text(), object_pairs_hook=unique)
    claimed = set()
    for k in claims:
        assert frozenset(k.split("+")) not in claimed
        claimed.add(frozenset(k.split("+")))
    seen = set()
    for k, s in sites.items():
        assert k == "+".join(s["lots"]) and set(s["measured_lots"]) <= set(s["lots"])
        assert not seen.intersection(s["lots"])
        seen.update(s["lots"])
        assert s["source"] and len(s["commit"]) == 40 and s["floor_m"]
        if s.get("related_claims"):
            assert all(set(c.split("+")).intersection(s["lots"]) for c in s["related_claims"])
        else:
            assert claims[k]["id"] == s["measured_id"]
        if s["method"] == "published reference":
            original = next(x for x in w.read(w.ROOT / s["source"])["rows"] if x["id"] == s["measured_id"])
            assert original["lidar_check"]["status"] == s["lidar_check"]["status"]
            assert original["metrics"]["return_m"] == s["lidar_check"]["return_m"]
        if s["method"] == "published card":
            original = next(x for x in w.shard(s["state"]) if w.key(x) == s["measured_id"])
            assert original["lidar_class"] == s["lidar_check"]["status"]
            if "steep" in original["lidar_class"]:
                assert original["cat_clear"] and original["return_clear"]


def test_index_and_meter():
    m = data["meter"]
    assert m["low"] > 5 * 2**30 and 0 < m["used"] <= m["limit"] == 2**31
    for s in sites.values():
        c = s["lidar_check"]
        if c["status"] == "no_lidar":
            assert s["dem"]["products"] == [] and s["dem"]["catalog"] == w.west.rt.TNM
            assert "tiles" not in s["dem"] and c["reason"] == "empty TNM index"
        if c["status"] == "pending_retry":
            assert c["reason"] and not s["lidar_pass"]
            if s["state"] == "UT":
                assert s["alt_lidar_available"] and s["alternative_index"]["paths"]
        for t in s.get("dem", {}).get("tiles", []):
            assert t["cog"]
    assert w.read(w.DIR / "handoff_dd.json")["sites"] == data["new_confirmed"] == []


def test_regression_and_routes():
    for row in cards["rows"]:
        uid = w.key(row)
        site = sites[layouts[uid]["site"]]
        v = site["metrics"]
        if site["replay"]:
            proof = site["replay"]
            assert proof["id"] == uid == "OBW-UT-FA3E7EE96B31FAA1"
            assert (
                hashlib.sha256(json.dumps({f: v[f] for f in proof["fields"]}).encode()).hexdigest()
                == proof["sha256"]
                == "26970c151e4ed3ade63f6cb533aa3cdf0e62277a36b37b46a0fb0104913130c1"
            )
        assert w.west.evaluate_site(row, v.copy()) == site["lidar_check"]
        assert not v["private_road"]["missing"]
        for route in (v["cat"], v["tracked"], v["return_line"], v["private_road"].get("route")):
            if route:
                assert shape(row["geometry"]).buffer(1e-7).covers(LineString(route["polyline"]))
    assert sum(bool(s.get("replay")) for s in sites.values()) == 1


@pytest.mark.parametrize(
    "change,status",
    [
        ({}, "confirmed_with_steep_review"),
        ({"cat": None}, "fails_on_lidar"),
        ({"return_line": None}, "fails_on_lidar"),
        ({"cat_steep_cells": 1}, "fails_on_lidar"),
        ({"return_steep_cells": 1}, "fails_on_lidar"),
        ({"return_m": 145}, "weakened"),
        ({"return_m": 144.999999}, "fails_on_lidar"),
    ],
)
def test_steep_and_margin(change, status):
    uid = "OBW-UT-F49704DC1803D56B"
    v = sites[layouts[uid]["site"]]["metrics"]
    assert w.west.evaluate_site(w.layouts("UT")[uid]["result"], dict(v, **change))["status"] == status


def test_privacy():
    for path in (w.OUT, w.CARDS, w.CLAIMS, *w.DIR.glob("*.json")):
        assert not re.search(
            r'ownername|mailaddr|situs|lastsell|locationad|registry|"owner"|legal_desc',
            path.read_text(),
            re.I,
        )
