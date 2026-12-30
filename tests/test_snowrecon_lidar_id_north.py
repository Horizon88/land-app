"""Offline assertions for the northern part of the #325 Idaho ledger."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_lidar_id_north as n

report = n.read(n.OUT)
rows = report["rows"]
sites = report["sites"]
source = {k: d["result"] for k, d in n.layouts("ID").items()}


def test_split_and_order():
    north_counties = set(
        "Boundary Bonner Kootenai Shoshone Benewah Latah Clearwater Lewis Idaho".split()
    ) | {"Nez Perce"}
    assert n.NORTH == north_counties
    pending = {k for k, r in source.items() if r["tier"] == "pending_lidar"}

    def county(k):
        return source[k]["area"].rsplit(", ", 1)[0]

    north = {k for k in pending if county(k) in north_counties}
    south = {k for k in pending if county(k) not in north_counties}
    assert (
        not north & south
        and north | south == pending
        and (len(north), len(south)) == (64, 120)
    )
    assert set(rows) & pending == north
    assert all(n.north(v) == (county(k) in north_counties) for k, v in source.items())
    assert {k for k, v in source.items() if n.north(v) and n.special(v)} == set(
        rows
    ) - north
    assert {source[k]["tier"] for k in set(rows) - north} == {
        "near",
        "pass",
        "steep terrain review",
    }
    assert list(rows) == n.read(n.DIR / "plan.json")["order"]
    assert [n.priority(g[0]) for _, g in n.groups()] == sorted(
        n.priority(g[0]) for _, g in n.groups()
    )


def test_site_links_and_exact_results():
    assert Counter(k for s in sites.values() for k in s["members"]) == Counter(
        rows.keys()
    )
    assert len(sites) == len(n.groups())
    seen = set()
    for sitekey, s in sites.items():
        lots = set(sitekey.split("+"))
        assert not seen & lots
        seen.update(lots)
        assert lots == set().union(*(source[k]["lots"] for k in s["members"]))
        assert rows[s["reference"]]["lidar_check"]["status"] == s["status"]
        assert s["measured_lots"] == rows[s["reference"]]["lots"]
        for k in s["members"]:
            row = rows[k]
            assert row["site"] == sitekey and row["site_reference"] == s["reference"]
            assert row["site_class"] == s["status"]
            for field in ("tier", "passed", "floor_m", "lots", "area"):
                assert row[field] == source[k][field]
            assert row["lidar_pass"] == (
                row["lidar_check"]["status"] in n.west.CLASSES[:2]
            )
            assert row["method"] == n.existing(source[k])[0]
            if row["method"] == "copy":
                ref = n.existing(source[k])[1]
                assert set(ref["lots"]) == set(row["lots"])
                assert (
                    row["floor_m"] == ref["floor_m"] and row["commit"] == ref["commit"]
                )
                assert (
                    row.get("prior_status", row["lidar_check"]["status"])
                    == ref["check"]["status"]
                )
            if row["method"] == "card":
                assert row["lidar_check"]["status"] == source[k]["lidar_class"]
    assert report["counts"]["layouts"] == Counter(
        r["lidar_check"]["status"] for r in rows.values()
    )
    assert report["counts"]["sites"] == Counter(s["status"] for s in sites.values())


def test_cog_and_regression():
    m = report["meter"]
    assert (
        0 < m["used"] <= m["limit"] == 2**31
        and min(m["start"], m["end"], m["low"]) >= 5 * 2**30
    )
    assert report["source_m"] == 1 and report["grid_m"] == 3 and report["replay"]
    for proof in report["replay"]:
        r = rows[proof["id"]]
        metrics = {k: r["metrics"][k] for k in proof["fields"]}
        assert (
            hashlib.sha256(json.dumps(metrics).encode()).hexdigest() == proof["sha256"]
        )
    for k, r in rows.items():
        if r["method"] != "fresh":
            continue
        status = r["lidar_check"]["status"]
        if status == "no_lidar":
            assert r["dem"]["products"] == []
        if status in ("pending_retry", "no_lidar"):
            assert not r["lidar_pass"]
            continue
        assert r["dem"]["tiles"] and all(t["cog"] for t in r["dem"]["tiles"])
        v = r["metrics"]
        assert n.west.evaluate_site(source[k], dict(v)) == r["lidar_check"]
        assert not v["private_road"]["missing"]
        if status == "confirmed_with_steep_review":
            assert (
                v["cat"]
                and v["return_line"]
                and v["cat_steep_cells"] == v["return_steep_cells"] == 0
            )
        if status == "weakened":
            assert -5 <= r["lidar_check"]["shortfall"]["margin"] < 0


def test_rule_boundaries():
    def verdict(cat, descent, vert):
        metrics = dict(
            steep_max_run_m=110,
            return_line=True,
            cat=True,
            cat_steep_cells=cat,
            return_steep_cells=descent,
            relief_m=200,
            vert_above_floor_m=vert,
            return_m=170,
            reachable_vertical_m=vert,
            reachable_ski_ac=400,
        )
        return n.west.evaluate_site({"road_m": 0}, metrics)["status"]

    assert verdict(0, 0, 150) == "confirmed_with_steep_review"
    assert verdict(0, 0, 145) == "weakened"
    for args in [(0, 1, 150), (1, 0, 150), (None, 0, 150), (0, 0, 144.99999)]:
        assert verdict(*args) == "fails_on_lidar"


def test_claims_and_handoff():
    def unique(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)

    claims = json.loads(n.CLAIMS.read_bytes(), object_pairs_hook=unique)
    lots = set()
    for key, c in claims.items():
        assert frozenset(key.split("+")) not in lots
        lots.add(frozenset(key.split("+")))
        if c["lane"] == n.LANE:
            assert sorted(rows[c["id"]]["lots"]) == key.split("+")
    for k, s in sites.items():
        assert (
            s.get("related_claims")
            or claims["+".join(sorted(s["measured_lots"]))]["lane"] == n.LANE
        )
    assert n.read(n.DIR / "handoff_dd.json")["sites"] == report["new_confirmed"]
    prior = {
        lot
        for seed in n.ledger("ID")["seeds"]
        if seed["tier"] == "pass"
        for lot in seed["ids"]
    }
    for h in report["new_confirmed"]:
        assert prior.isdisjoint(h["site"].split("+")) and rows[h["id"]]["lidar_pass"]


def test_cards_and_privacy():
    bundle = n.read(n.CARDS)
    assert bundle["lines"] == {k: n.line(r) for k, r in rows.items()}
    for v in bundle["rows"]:
        r = rows[n.key(v)]
        assert v["passed"] == r["passed"] and v["tier"] == r["tier"]
        assert v["return_m"] == r["metrics"]["return_m"]
        assert v["lidar_class"] == r["lidar_check"]["status"]
    for f in [n.OUT, n.CARDS, n.CLAIMS, *n.DIR.glob("*.json")]:
        assert not re.search(
            r'"(owner|ownername|mailaddr|situs|deed|lastsell|locationad|legal|address)"\s*:',
            f.read_text(),
            re.I,
        )


def test_pending_counts_and_retries():
    pending = [r for r in rows.values() if r["tier"] == "pending_lidar"]
    assert report["counts"]["pending"] == Counter(
        r["lidar_check"]["status"] for r in pending
    )
    plan = n.read(n.DIR / "plan.json")
    assert set(plan["retry"]) == {
        k for k, r in rows.items() if r["lidar_check"]["status"] == "pending_retry"
    }
    for k in plan["retry"]:
        row = rows[k]
        if row["method"] == "fresh":
            assert plan["retry"][k]["hosts"]
            assert row["dem"]["window"] == k
    for site in sites.values():
        r = rows[site["reference"]]
        if r["lidar_pass"] and not site["published_pass_lots"]:
            field = "new_confirmed" if r["method"] == "fresh" else "previously_reported"
            assert r["id"] in {v["id"] for v in report[field]}
