"""Offline reconciliation of the 20 parent comparisons."""

import json, re, sys
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_blocks_ut_nv_id as b

n = b.n
packet = b.read(b.OUT / "adjacency.json")
table = packet["lots"]
ledger = b.read(b.OUT / "layouts.json")
sites = b.read(b.OUT / "sites.json")
scope = b.read(b.OUT / "scope.json")["sites"]
land = b.read(b.OUT / "land.json")["sites"]
cards = b.read(b.CARDS)
travel = b.read(b.OUT / "travel.json")


def test_scope_and_adjacency():
    assert len(scope) == len(sites) == len(cards) == 20
    assert {r["id"] for r in scope} == sites.keys() == cards.keys()
    assert (
        not sites.keys()
        & b.read(n.ROOT / "docs/snowrecon_us/neighbour-evidence.json").keys()
    )
    assert {k for r in scope for k in r["lots"]} == table.keys()
    assert len(table) == 38 and sum(len(t["neighbours"]) for t in table.values()) == 376
    with patch.multiple(n, OUT=b.OUT, PIN=b.PIN):
        for r in b.plans():
            site = sites[r["id"]]
            assert site["layouts"] == r["plans"]
            roots = set(r["lots"])
            ids = set()
            for x in roots:
                assert table[x]["status"] == "checked"
                for a in table[x]["neighbours"]:
                    assert (
                        a["contact_m"] >= 0
                        and a["overlap_m2"] >= 0
                        and a["area_m2"] > 0
                    )
                    assert a["reason"]
                    if a["reason"] != "missing or nonunique identifier":
                        ids.add(a["lot"])
                        if n.eligible(a):
                            assert n.key([x, a["lot"]]) in site["layouts"]
            assert len(ids - roots) == site["distinct_external_ids"]
            if r["county"] == "Wasatch":
                assert r["neighbours"] == 0 and len(ids - roots) == 37


def test_connected_and_private():
    for k, row in ledger.items():
        ids = set(k.split("+"))
        assert 1 <= len(ids) <= 5 and row["basis"] == n.basis(k, table)
        assert len(travel[k]) == 7
        if not any(x["status"] == "measured" for x in row["fits"].values()):
            continue
        graph = {i: set() for i in ids}
        for x in ids:
            for a in table.get(x, {}).get("neighbours", []):
                if a["lot"] in ids and a["contact_m"] > 0:
                    graph[x].add(a["lot"])
                    graph[a["lot"]].add(x)
        seen = {min(ids)}
        for _ in ids:
            seen.update(set().union(*(graph[x] for x in seen)))
        assert seen == ids
    for t in table.values():
        for a in t["neighbours"]:
            assert set(a) == {
                "lot",
                "basis",
                "contact",
                "contact_m",
                "overlap_m2",
                "area_m2",
                "reason",
            }
            assert a["basis"] in ("contiguity_only", "same_owner", "different_owner")
    for path in [*b.OUT.glob("*.json"), b.CARDS]:
        assert not re.search(
            r"ownername|owner[12]|mailing|grantee|holder_name|parcel_add|@",
            path.read_text(),
            re.I,
        )


def test_boundary_and_handoff():
    improvements = {r["parent"]: r for r in b.read(b.OUT / "handoff.json")}
    assert improvements.keys() == {
        pid for pid, s in sites.items() if s["outcome"] == "block_improvement"
    }
    strips = 0
    for pid, s in sites.items():
        assert "tier" not in s and "published decision unchanged" in cards[pid]
        for k in s["layouts"]:
            for i, depth in ledger[k]["public_depth_m"].items():
                strip = land[pid]["lots"][i]["strip"]
                assert depth == (strip or {}).get("max_depth_m", 0)
                if strip and strip["status"] == "strip":
                    strips += 1
                    assert 0 < depth <= 5
            assert ledger[k]["boundary_review"] == any(
                (land[pid]["lots"][i]["strip"] or {}).get("status", "strip") != "strip"
                for i in k.split("+")
            )
        if s["best"]:
            row = ledger[s["best"]]
            assert not row["boundary_review"] and row["basis"] != "contiguity_only"
            m = row["fits"][str(s["floor_m"])]
            assert m["status"] == "measured" and m["cat_clear"] and m["return_clear"]
            assert m["assessment"] in ("pass", "steep terrain review")
    assert strips


def test_replay_claims_and_budget():
    first = scope[0]
    x = sites[first["id"]]
    assert x["parent_rerun"] and x["parent"]["return_m"] == first["return_m"]
    assert x["parent"]["vertical_m"] == first["snow"]["vertical_m"]
    assert (
        next(s for s in scope if s["county"] == "Elko")["snow"]["floor_m"]
        == sites["NV-ELKO-7070007-7080091"]["floor_m"]
    )
    claims = b.read(n.CLAIMS)
    lots = [i for k in claims for i in k.split("+")]
    assert len(lots) == len(set(lots))
    meter = b.read(b.OUT / "windows.json")
    assert 0 < packet["bytes_reserved"] <= meter["bytes_reserved"] <= 2**31
    assert (
        min(packet["start_free"], packet["end_free"], meter["free_after"]) >= 5 * 2**30
    )
    for row in ledger.values():
        for x in row["fits"].values():
            if x["status"] == "measured":
                assert all(meter["windows"][i]["source_m"] == 1 for i in x["windows"])
                if x["assessment"] == "discretion":
                    assert -5 <= x["shortfall"]["margin"] < 0
            else:
                assert x["reason"]


def test_exact_shortfalls_and_bonner_control():
    for pid, site in sites.items():
        floor = str(site["floor_m"])
        for k in site["discretion_only"]:
            m = ledger[k]["fits"][floor]
            assert m["assessment"] == "discretion" and site["best"] != k
            short = m["shortfall"]
            assert -5 <= short["margin"] < 0
            assert short["value"] == m["gates"][short["gate"]]["value"]
            assert (
                str(short["value"]) in cards[pid]
                and str(-short["margin"]) in cards[pid]
            )
    for k in ["00-0009-9692", "230070012"]:
        assert any(k in s["discretion_only"] for s in sites.values())
    trio = next(
        s for s in sites.values() if s["root"].startswith("RP57") and "+" in s["root"]
    )
    assert ledger[trio["root"]]["basis"] == "contiguity_only"
    assert trio["measured"] == len(trio["layouts"])
    assert ledger["RP57N03W020301A+RP57N03W024800A"]["basis"] == "same_owner"
    assert "RP57N03W110005A" not in "+".join(trio["layouts"])


def test_edges_and_reconciliation():
    peaks = b.read(b.OUT / "corners.json")
    assert set(peaks) == {i for k in ledger for i in k.split("+")}
    assert any(
        p["high_m"] is not None
        and p["forest_or_blm_gap_m"] is not None
        and p["forest_or_blm_gap_m"] <= 5
        for p in peaks.values()
    )
    for pid, s in sites.items():
        rows = [ledger[k]["fits"][str(s["floor_m"])] for k in s["layouts"]]
        assert s["measured"] == sum(x["status"] == "measured" for x in rows)
        assert s["pending"] == sum(
            x["status"] in ("pending_retry", "unverified") for x in rows
        )
        if s["outcome"] == "block_improvement":
            assert s["best"] != s["root"] and s["parent_rerun"]
            assert s["land_screen"] in (
                "owner not checked",
                "no resort or club evidence",
                "pending",
            )
            assert str(s["best_metrics"]["return_m"]) in cards[pid]
        if s["outcome"] == "pending_retry":
            assert s["reason"]
