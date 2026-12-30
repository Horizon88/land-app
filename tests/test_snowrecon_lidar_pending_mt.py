"""Offline checks on the Montana site references, including unchanged R0."""

import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_lidar_pending_mt as mt

data = mt.read(mt.OUT)
sites = data["sites"]
rows = data["rows"]
cards = mt.read(mt.CARDS)


def test_unchanged_r0_and_exact_footprint_only():
    audit = mt.read(mt.DATA / "snowrecon_us_standing_rules_diff.json")
    ids = set(audit["states"]["MT"]["pass_to_pending_lidar"])
    assert len(ids) == 100 and set(rows) == set(cards) == ids
    source = {
        r["snowrecon_id"]: r
        for f in {audit["rows"][k]["source"] for k in ids}
        for r in mt.read(mt.ROOT / f)["rows"]
        if r["snowrecon_id"] in ids
    }
    assert set(sites) == {"+".join(g) for g in mt.components(source.values())}
    assert Counter(k for site in sites.values() for k in site["members"]) == Counter(
        ids
    )
    for k, item in rows.items():
        r = source[k]
        assert item["passed"] == r["passed"] is True
        assert item["tier"] == r["tier"] == "pass"
        assert item["source"] == audit["rows"][k]["source"]
        site = sites[item["site"]]
        assert k in site["members"] and set(mt.prior.lots(r)) <= set(
            item["site"].split("+")
        )
        lots = set(mt.prior.lots(r))
        ref = set(site["measured_lots"])
        assert mt.layout_evidence(r, site) == {
            key: item[key]
            for key in (
                "reference_relation",
                "lidar_check",
                "lidar_pass",
                "proposed_tier_under_standing_rules",
            )
        }
        if lots == ref:
            assert item["reference_relation"] == "exact"
            assert item["lidar_check"]["status"] == site["lidar_check"]["status"]
            for key in ("lidar_pass", "proposed_tier_under_standing_rules"):
                assert item[key] == site[key]
        else:
            assert item["reference_relation"] == (
                "contains" if ref < lots else "overlaps" if ref & lots else "disjoint"
            )
            assert item["lidar_check"] == {"status": "reference_only"}
            assert item["lidar_pass"] is None
            assert item["proposed_tier_under_standing_rules"] == "unverified"
        assert cards[k] == mt.card(site) and "Site reference only" in cards[k]
    assert Counter(x["reference_relation"] for x in rows.values()) == {
        "exact": 1,
        "contains": 40,
        "overlaps": 9,
        "disjoint": 50,
    }
    assert data["counts"]["layouts"] == {"no_lidar": 1, "reference_only": 99}
    assert data["counts"]["sites"] == Counter(
        x["lidar_check"]["status"] for x in sites.values()
    )
    assert data["counts"]["layouts"] == Counter(
        x["lidar_check"]["status"] for x in rows.values()
    )


def test_replay_and_no_new_leads():
    old = {r["id"]: r for r in mt.read(mt.ROOT / mt.OLD_FILE)["rows"]}
    ref = old[data["regression"]["id"]]
    assert ref["lidar_check"]["same_grid_regression"] == {
        k: v for k, v in data["regression"].items() if k != "id"
    }
    assert mt.regression(ref)["status"] == ref["lidar_check"]["status"]
    for key, site in sites.items():
        assert len(site["measured_lots"]) <= 5
        assert set(site["measured_lots"]) <= set(key.split("+"))
        if site["commit"] == mt.OLD:
            r = old[site["measured_id"]]
            assert site["source"] == mt.OLD_FILE and r["rule"] == "R0"
            assert (
                site["measured_lots"] == r["parcels"]
                and site["floor_m"] == r["floor_m"]
            )
            c = site["lidar_check"]
            assert (
                mt.regression(r)["status"] == c["status"] == r["lidar_check"]["status"]
            )
            assert c["misses"] == r["lidar_check"]["failed"]
            for k in ("return_m", "vertical_m", "days", "steep_max_run_m", "shortfall"):
                assert c[k] == r["lidar_check"][k]
        else:
            assert site["dem"]["tiles"] and all(t["cog"] for t in site["dem"]["tiles"])
            assert site["dem"]["reason"] == "incomplete coverage"
            assert (
                site["lidar_check"]["status"] == "no_lidar" and not site["lidar_pass"]
            )
    assert data["new_confirmed"] == mt.read(mt.DD)["sites"] == []
    assert all(s["commit"] == mt.OLD for s in sites.values() if s["lidar_pass"])


def test_no_duplicate_claims_or_personal_fields():
    def distinct(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)

    claims = json.loads(mt.CLAIMS.read_bytes(), object_pairs_hook=distinct)
    expected = {"+".join(sorted(s["measured_lots"])) for s in sites.values()}
    assert {k for k, c in claims.items() if c["lane"] == mt.LANE} == expected
    seen = set()
    for site in sites.values():
        key = "+".join(sorted(site["measured_lots"]))
        assert claims[key]["id"] == site["measured_id"]
        assert claims[key]["status"] == site["lidar_check"]["status"]
        lots = set(key.split("+"))
        assert not seen & lots
        seen.update(lots)
    for path in (mt.OUT, mt.CARDS, mt.CLAIMS, mt.DD):
        assert not re.search(
            r'ownername|mailaddr|situs|lastsell|locationad|legal|"owner"',
            path.read_text(),
            re.I,
        )
    m = data["meter"]
    assert 0 < m["used"] <= m["limit"] == 2**31
    assert min(m["start"], m["low"], m["end"]) >= 5 * 2**30


def test_steep_and_discretion():
    def check(cat, ret, vertical):
        v = dict(
            steep_max_run_m=mt.west.rt.terrain.SUSTAINED_M,
            cat=True,
            return_line=True,
            cat_steep_cells=cat,
            return_steep_cells=ret,
            return_m=160,
            relief_m=170,
            vert_above_floor_m=vertical,
            reachable_ski_ac=500,
            reachable_vertical_m=vertical,
        )
        return mt.west.evaluate_site(dict(road_m=0), v)["status"]

    assert check(0, 0, 150) == "confirmed_with_steep_review"
    assert check(0, 0, 145) == "weakened"
    for args in ((1, 0, 150), (0, 1, 150), (None, 0, 150), (0, 0, 144.99999)):
        assert check(*args) == "fails_on_lidar"
