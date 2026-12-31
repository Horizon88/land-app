"""Offline evidence checks for the #316 western subset."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from west_audit_snapshot import UTAH, WEBER, audit_read

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_lidar_pending_west as w

report = w.read(w.OUT)
sites = {s["key"]: s for s in report["sites"]}
rows = report["rows"]


def test_coverage_and_inheritance():
    assert len(sites) == len(report["sites"]) == 30
    assert len(rows) == len(w.pending()) == 70
    assert Counter(r["id"] for r in rows) == Counter(w.pending().keys())
    assert Counter(r["state"] for r in rows) == dict(ID=48, WA=10, OR=6, NV=2, UT=4)
    assert [s["key"] for s in w.groups()] == list(sites)
    assert list(report["counts"]) == list(w.STATES)
    for state in w.STATES:
        ss = [s for s in sites.values() if s["state"] == state]
        assert report["counts"][state]["classes"] == Counter(s["lidar_check"]["status"] for s in ss)
    snapshot = {r["snowrecon_id"]: r for r in audit_read(w.ROOT / UTAH)["rows"]}
    for r in rows:
        src = w.pending()[r["id"]]
        if r["id"] == WEBER:
            assert src["source"] == UTAH
            src = snapshot[WEBER]
        assert src["tier"] == r["published"] == "pass" and src["passed"] == r["passed_at_source"]
        assert (
            src["floor_m"] == r["baseline"]["floor_m"]
            and src["return_15_25_m"] == r["baseline"]["return_m"]
        )
        site = sites[r["site"]]
        assert r["id"] in site["members"] and r["evidence_id"] == site["source"]["id"]
        assert w.prior.lots(src) == r["lots"]
        for key in ["lidar_check", "lidar_pass", "proposed_tier_under_standing_rules"]:
            assert r[key] == site[key]
        assert (
            r["proposed_tier_under_standing_rules"]
            == w.apply_lidar({"tier": "pass"}, True, r["lidar_check"])["tier"]
        )
    assert w.read(w.CARDS) == {r["id"]: w.card(sites[r["site"]], r["id"]) for r in rows}


def test_claims_unique():
    def unique(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)

    claims = json.loads(w.CLAIMS.read_text(), object_pairs_hook=unique)
    claimed = set()
    for key in claims:
        lots = set(key.split("+"))
        assert not claimed & lots
        claimed.update(lots)
    used = set()
    for key, s in sites.items():
        assert claims[key]["lane"] == w.LANE and claims[key]["id"] == s["source"]["id"]
        lots = {(s["state"], lot) for lot in s["lots"]}
        assert not lots & used
        used.update(lots)
        assert set(s["lots"]) == set().union(*(w.prior.lots(w.pending()[k]) for k in s["members"]))


def test_windows_and_reuse():
    meter = report["meter"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31 and meter["low"] > 5 * 2**30
    for s in sites.values():
        matches = w.reuse(s)
        if matches:
            plan, a, source = matches[0]
            assert s["source"]["commit"] == source["commit"] and s["source"]["id"] == a["id"]
            assert set(plan["parcels"]) <= set(s["lots"])
            assert s["floor_m"] == a["floor_m"]
            for k in ["metrics", "dem", "lidar_check", "lidar_pass"]:
                assert s[k] == a.get(k)
            if s["metrics"]:
                replay = w.west.evaluate_site(a, s["metrics"].copy())
                assert all(s["lidar_check"][k] == v for k, v in replay.items())
        else:
            assert s["source"]["id"] == s["members"][0]
            assert s["source"]["catalog"] == w.west.rt.TNM
            assert s["metrics"] or s["dem"]["reviewed_all_products"]
        assert all(tile["cog"] for tile in s["dem"]["tiles"])
    assert w.read(w.DIR / "handoff_dd.json")["sites"] == []
    assert not any(s["lidar_pass"] is True for s in sites.values())


def test_sierra():
    fits = report["sierra_replay"]
    assert fits == w.read(w.prior.PLAN)["sierra_replay"] and len(fits) == 2
    for r in rows:
        if r["state"] == "NV":
            fit = fits[r["id"]]
            assert fit["method"] == "carson.floor_for"
            assert r["baseline"]["floor_m"] == fit["floor_m"] == sites[r["site"]]["floor_m"]


@pytest.mark.parametrize(
    "value,status",
    [(150, "confirmed_with_steep_review"), (145, "weakened"), (144.999999, "fails_on_lidar")],
)
def test_route_regression_and_exact_margin(value, status):
    site = next(s for s in sites.values() if s["source"]["id"] == "IDW-ID-1E28125EBA53F410")
    assert site["metrics"]["return_m"] == 87.5616455078125
    v = dict(site["metrics"], steep_max_run_m=120, cat_steep_cells=0, return_steep_cells=0, return_m=value)
    assert w.west.evaluate_site({"road_m": 0}, v)["status"] == status
    for key in ["cat_steep_cells", "return_steep_cells"]:
        assert (
            w.west.evaluate_site({"road_m": 0}, dict(v, return_m=150, **{key: 1}))["status"]
            == "fails_on_lidar"
        )


def test_privacy():
    for p in [w.CLAIMS, w.CARDS, w.OUT, *w.DIR.glob("*.json")]:
        assert not re.search(
            r'owner|mailing|situs|lastsell|mailaddres|locationad|registry|"tier"|"passed"',
            p.read_text(),
            re.I,
        )


def test_fresh_shoshone_replay():
    s = next(s for s in sites.values() if s["replay"])
    proof = s["replay"]
    assert proof["id"] == s["source"]["id"] == "NW-ID-47N02E300200-47N02E304400-47N02E306100"
    measured = s["metrics"]
    data = {key: measured[key] for key in proof["fields"]}
    assert (
        hashlib.sha256(json.dumps(data).encode()).hexdigest()
        == proof["sha256"]
        == "595813237dbe9dfe164a17bfd097ddbb10ebff0eb408a2bfe95187668963b585"
    )
    assert measured["return_m"] == 96.022216796875
    assert s["lidar_check"]["misses"] == {"intermediate": -53.977783203125}
    assert s["lidar_check"] == w.west.evaluate_site(w.pending()[proof["id"]], measured.copy())
