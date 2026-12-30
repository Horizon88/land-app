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

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_lidar_id_south_nv as w

data = w.read(w.OUT)
sites = data["sites"]
cards = w.read(w.CARDS)
layouts = data["layouts"]


def test_partition_and_order():
    pending = {
        k: d["result"]
        for k, d in w.layouts("ID").items()
        if d["result"]["tier"] == "pending_lidar"
    }
    north = {k for k, v in pending.items() if v["area"].split(",")[0] in w.NORTH}
    south = set(layouts) & pending.keys()
    assert len(pending) == 184 and len(north) == 64 and len(south) == 120
    assert north.isdisjoint(south) and north | south == set(pending)
    assert {pending[k]["area"] for k in south} == {"Adams, ID", "Valley, ID"}
    assert [s["state"] for s in sites.values()] == ["ID"] * 7 + ["NV"] * 3
    assert w.read(w.DIR / "plan.json")["order"] == list(sites)
    for st in ("ID", "NV"):
        ordered = [s["members"][0] for s in sites.values() if s["state"] == st]
        assert ordered == [w.key(group[0]) for lots, group in w.groups(st)]


def test_floors():
    floors = {
        w.key(r): r["floor_m"]
        for r in w.read(w.ROOT / "docs/snowrecon_us/carson/index.json")["rows"]
    }
    for s in sites.values():
        if s["area"] in ("Washoe, NV", "Carson City, NV"):
            assert s["floor_rule"] == "#173 Sierra"
            assert all(
                layouts[k]["floor_m"] == floors[s["floor_source"]] for k in s["members"]
            )
        else:
            assert s["floor_rule"] == "R0"
    elko = next(s for s in sites.values() if s["area"] == "Elko, NV")
    assert elko["floor_m"] == next(
        v["floor"] for v in w.ledger("NV")["seeds"] if v["id"] == elko["measured_id"]
    )
    assert elko["lidar_pass"] and (w.ROOT / elko["diligence"]).exists()
    assert not elko["metrics"]["private_road"].get("route")


@pytest.mark.parametrize("st,n", [("ID", 120), ("NV", 16)])
def test_inherit(st, n):
    published = w.layouts(st)
    actual = set(layouts) & published.keys()
    assert len(actual) == n
    assert data["counts"][st]["classes"] == Counter(
        s["lidar_check"]["status"] for s in sites.values() if s["state"] == st
    )
    for k in actual:
        r = layouts[k]
        s = sites[r["site"]]
        src = published[k]["result"]
        assert r["inherited"] == (
            set(src["lots"]) != set(s["measured_lots"])
            or src["floor_m"] != s["floor_m"]
        )
        assert (
            src["tier"] == r["published"] == "pending_lidar"
            and src["passed"] == r["passed_at_source"] == False
        )
        assert k in s["members"] and set(src["lots"]) <= set(s["lots"])
        assert r == w.layout_result(src, s)
        if r["inherited"]:
            assert r["reference_class"] == s["lidar_check"]["status"]
            assert r["reason"] and not r["lidar_pass"]
            assert (
                r["proposed_tier_under_standing_rules"]
                == r["lidar_class"]
                == "pending_lidar"
            )
        else:
            assert r["lidar_class"] == s["lidar_check"]["status"]
            assert r["lidar_pass"] == s["lidar_pass"]
    for row in cards["rows"]:
        if w.key(row) in actual:
            assert row["tier"] == "pending_lidar" and not row["passed"]
            assert shape(row["geometry"]).is_valid
            if layouts[w.key(row)]["inherited"]:
                assert not row["cat_line"] and not row["descent"]
                assert "Inherited" in row["blockLidar"]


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
            assert all(
                set(c.split("+")).intersection(s["lots"]) for c in s["related_claims"]
            )
        else:
            assert claims[k]["id"] == s["measured_id"]
        if s["method"] == "published reference":
            original = next(
                x
                for x in w.read(w.ROOT / s["source"])["rows"]
                if x["id"] == s["measured_id"]
            )
            assert original["lidar_check"]["status"] == s["lidar_check"]["status"]
            assert original["metrics"] == s["metrics"]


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
            assert (
                s["hosts"]
                and s["dem"]["products"]
                and c["reason"] == "incomplete coverage"
            )
        for t in s.get("dem", {}).get("tiles", []):
            assert t["cog"]
    assert w.read(w.DIR / "handoff_dd.json")["sites"] == data["new_confirmed"] == []


def test_regression_and_routes():
    for row in cards["rows"]:
        uid = w.key(row)
        site = sites[layouts[uid]["site"]]
        if site["method"] != "3DEP window":
            continue
        v = site["metrics"]
        if site["replay"]:
            proof = site["replay"]
            assert proof["id"] == uid == "OBW-ID-BCC9B47A216632D4"
            assert (
                hashlib.sha256(
                    json.dumps({f: v[f] for f in proof["fields"]}).encode()
                ).hexdigest()
                == proof["sha256"]
                == "3d335e313b2c0ea7663503259489b722c6dd7c05f8ef442a2284ec60713922c3"
            )
        assert w.west.evaluate_site(row, v.copy()) == site["lidar_check"]
        assert not v["private_road"]["missing"]
        for route in (
            v["cat"],
            v["tracked"],
            v["return_line"],
            v["private_road"].get("route"),
        ):
            if route:
                assert (
                    shape(row["geometry"])
                    .buffer(1e-7)
                    .covers(LineString(route["polyline"]))
                )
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
    uid = "OBW-NV-40878908197ABB81"
    v = sites[layouts[uid]["site"]]["metrics"]
    assert (
        w.west.evaluate_site(
            w.layouts("NV")[uid]["result"], dict(v, steep_max_run_m=200, **change)
        )["status"]
        == status
    )


def test_privacy():
    for path in (w.OUT, w.CARDS, w.CLAIMS, *w.DIR.glob("*.json")):
        assert not re.search(
            r'ownername|mailaddr|situs|lastsell|locationad|registry|"owner"|legal_desc',
            path.read_text(),
            re.I,
        )


def test_elko_confirmation_is_limited_to_measured_pair():
    elko = next(s for s in sites.values() if s["area"] == "Elko, NV")
    exact = "OBW-NV-40878908197ABB81"
    assert len(elko["members"]) == 6
    assert [k for k in layouts if layouts[k]["lidar_pass"]] == [exact]
    for k in set(elko["members"]) - {exact}:
        assert layouts[k]["inherited"] and layouts[k]["reference_class"] == "confirmed"
        assert layouts[k]["proposed_tier_under_standing_rules"] == "pending_lidar"
        assert not layouts[k]["lidar_pass"] and layouts[k]["reason"]
    card = next(row for row in cards["rows"] if w.key(row) == exact)
    assert "Road reach unverified" in card["blockLidar"]
