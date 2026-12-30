"""Offline checks for the two Montana neighbour replays."""

from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_neighbour_lidar_msla_meagher as n

report = n.read(n.OUT)
deck = n.read(n.DECK)
originals = {r["snowrecon_id"]: r for r in n.targets()}
cards = {r["snowrecon_id"]: r for r in deck["improvements"]}


def test_inventory_and_claims():
    assert set(originals) == set(report["sites"]) == set(n.IDS)
    claims = {}
    for k, c in n.read(n.mt.CLAIMS).items():
        for lot in k.split("+"):
            assert lot not in claims
            claims[lot] = c["id"]
    expected_claims = {}
    for uid, s in report["sites"].items():
        seed = set(originals[uid]["lots"])
        lots = s["inventory"]["rows"]
        adjacent = lots.keys() - seed
        assert (
            len(adjacent)
            == n.read(n.dd.OUT)["sites"][uid]["neighbors"]["direct_neighbors"]
        )
        assert all(
            lots[k]["acres"] > 0 and max(lots[k]["shared_m"].values()) > 0
            for k in adjacent
        )
        extra = sorted(k for k in adjacent if not lots[k].get("outcome"))
        assert all(lots[k]["same_owner"] for k in extra)
        assert all(
            lots[k]["overlap"]["max_depth_m"] <= 5 for k in lots if "overlap" in lots[k]
        )
        expected = [
            sorted(seed.union(add))
            for size in range(6 - len(seed))
            for add in combinations(extra, size)
        ]
        assert [v["lots"] for v in s["layouts"]] == expected
        for row in s["layouts"]:
            key = "+".join(sorted(k.split(":")[1] for k in row["lots"]))
            assert key not in expected_claims
            expected_claims[key] = dict(id=row["snowrecon_id"], parent=uid, status="measured")
        assert all(k.split(":")[1] not in claims for k in extra if uid == n.IDS[1])
        assert s["source"]["layouts"] == [v["snowrecon_id"] for v in s["layouts"]]
        assert all(t["cog"] for t in s["source"]["tiles"])
    assert report["layout_claims"] == expected_claims
    assert len(expected_claims) == 13


def test_layouts_and_access():
    access = n.read(n.e.ROOT / "docs/snowrecon_access.json")["plots"]
    linked = set()
    for uid, s in report["sites"].items():
        parent = originals[uid]
        assert parent["tier"] == "pass" and parent["passed"]
        assert all(parent[k] == v for k, v in s["regression"]["metrics"].items())
        base = s["layouts"][0]
        assert (
            base["nearest_published_plowed_m"]
            == n.read(n.dd.OUT)["sites"][uid]["winter"]["nearest_published_plowed_m"]
        )
        for v in s["layouts"]:
            m = v["metrics"]
            assert (
                all(g["pass"] for g in m["gates"].values())
                and v["proposed_tier"] == "pass"
            )
            assert m["cat"] and m["return_line"] and m["tracked"] and m["days"] >= 3
            assert v["easement_pct"] == pytest.approx(
                100 * v["easements"]["pad"]["overlap_m2"] / v["easements"]["area_m2"]
            )
            assert (
                v["plow_change_m"]
                == v["nearest_published_plowed_m"] - base["nearest_published_plowed_m"]
            )
            assert (
                v["sources"][0]["status"] == "checked"
                and v["approach"][-1]["source"] == "MDT"
            )
            assert v["nearest_published_plowed_m"] == pytest.approx(
                v["boundary_gap_m"]
                + sum(q["length_m"] for q in v["approach"] if not q["source"])
            )
            assert v["improvements"] == n.improvement(base, v)
            if not v["improvements"]:
                continue
            link = v["winter_connector"]
            assert link["lot"] in set(v["lots"]) - set(base["lots"])
            assert (
                link["status"] == "connected"
                and link["route"]["max_deg"] <= 25
                and link["last_gap_m"] <= 3 * 2**0.5
            )
            assert m["private_road"]["status"] == "road cell reached"
            key = v["snowrecon_id"]
            linked.add(key)
            card = cards[key]
            assert card["tier"] == "block_improvement" and not card["passed"]
            assert (
                card["site_reference"] == uid
                and card["compare_layouts"][0]["id"] == uid
            )
            assert key in [q["id"] for q in parent["compare_layouts"]]
            assert len(access[key]) == 22 and card["dd_lines"]
            assert (
                card["return_m"] == m["return_m"]
                and card["vertical_m"] == m["vert_above_floor_m"]
            )
    assert linked == set(cards) and len(cards) == 10


def test_rule_three_and_exact_margin():
    row = report["sites"][n.IDS[0]]["layouts"][0]

    def check(**kw):
        v = dict(deepcopy(row["metrics"]), **kw)
        return n.e.west.evaluate_site(row, v)["status"]

    assert check(return_m=145) == "weakened"
    assert check(return_m=144.999999) == "fails_on_lidar"
    clear = dict(steep_max_run_m=200, cat_steep_cells=0, return_steep_cells=0)
    assert check(**clear) == "confirmed_with_steep_review"
    for key in ["cat_steep_cells", "return_steep_cells"]:
        assert check(**dict(clear, **{key: 1})) == "fails_on_lidar"


def test_no_private_fields_and_budget():
    assert not re.search(
        r'"(?:owner(?:name)?|address|mailaddr|situs|phone|email|assessmentcode)"\s*:',
        json.dumps([report, cards]),
        re.I,
    )
    d = report["meter"]
    assert 0 < d["used"] <= d["limit"] == 2**31 and min(d["low"], d["end"]) >= 5 * 2**30


def test_publish_leaves_access_evidence_unchanged(tmp_path, monkeypatch):
    files = [
        n.e.ROOT / "data/snowrecon_us_due_diligence" / (uid + ".json") for uid in n.IDS
    ] + [n.dd.OUT]
    before = [p.read_bytes() for p in files]
    monkeypatch.setattr(n, "W", tmp_path)
    n.save(tmp_path / "meter", report["meter"])
    claims = tmp_path / "claims"
    claims.write_bytes(n.mt.CLAIMS.read_bytes())
    monkeypatch.setattr(n.mt, "CLAIMS", claims)
    monkeypatch.setattr(n, "DECK", tmp_path / "deck")
    monkeypatch.setattr(n, "OUT", tmp_path / "report")
    n.write_outputs(deck, report["sites"])
    assert [p.read_bytes() for p in files] == before
    assert n.read(n.DECK) == deck
    assert {p.name for p in tmp_path.iterdir()} == {"meter", "claims", "deck", "report"}


def test_reserve_complete_layouts_and_isolate_retries(tmp_path, monkeypatch):
    groups = [deepcopy(report["sites"][uid]["layouts"]) for uid in n.IDS]
    monkeypatch.setattr(n, "W", tmp_path)
    monkeypatch.setattr(n, "batches", lambda: groups)
    n.reserve()
    reserved = n.read(tmp_path / "layout_claims.json")
    assert reserved == {k: dict(v, status="reserved") for k, v in report["layout_claims"].items()}
    groups[0][-1]["proposed_tier"] = "pending_retry"
    claims = n.exact_claims(groups, measured=True)
    assert [v["id"] for v in claims.values() if v["status"] == "pending_retry"] == [
        "FSE-34-MT-F4D8C790F82CD27D"
    ]
    with pytest.raises(ValueError, match="Duplicate"):
        n.exact_claims(groups + groups)
