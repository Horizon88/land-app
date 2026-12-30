"""Offline accounting, precision, source and privacy checks for the evidence audit."""

import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest
from shapely.ops import transform
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_evidence_gaps as audit

report = audit.read(audit.OUT)
sites = report["sites"]
cards = audit.read(audit.US / "evidence-gaps.json")
neighbors = [a for s in sites for a in s.get("neighbors", {}).get("adjacent", [])]
checks = [v["lidar"] for v in sites + neighbors if "lidar" in v]


def test_inventory_and_unchanged_tiers():
    assert len(sites) == 238
    seen = set()
    paths = {}
    for s in sites:
        assert set(s["final"]) == set("LNDG") and all(s["final"].values())
        assert set(s["access"]) == {r["id"] for r in s["members"]}
        if s["exclude"]:
            assert s["final"]["L"] == "excluded" and "lidar" not in s
        assert s["lots"] == sorted({lot for m in s["members"] for lot in m["lots"]})
        for lot in s["lots"]:
            assert (s["state"], lot) not in seen
            seen.add((s["state"], lot))
        for m in s["members"]:
            if m["pr"]:
                assert s["exclude"]
                continue
            path = m["source"]
            if path not in paths:
                d = audit.read(audit.ROOT / path)
                rows = [d["card"]] if "card" in d else d["rows"] + d.get("rejected", [])
                paths[path] = {r.get("snowrecon_id", r.get("id")): r for r in rows}
            r = paths[path][m["id"]]
            tier = r.get("tier") or r.get("calibration", {}).get("tier")
            if m["shadow_only"]:
                tier = "pass" if r["would_pass_if_R2"] == "yes" else r["would_pass_if_R2"]
            assert m["tier"] == ("steep_review" if tier == "steep terrain review" else tier)
    assert sum(len(s["members"]) for s in sites) == 694
    assert len(report["alaska"]["access"]) == 512
    assert set(report["alaska"]["access"].values()) == {
        "docs/snowrecon_access.json",
        "#359:docs/snowrecon_access.json",
    }
    assert {s["id"] for s in sites if audit.card(s)} == set(cards)


def test_claims_and_index():
    meter = report["meter"]
    assert meter["used"] <= meter["limit"] == 2**31 and min(meter["low"], meter["after"]) >= 5 * 2**30
    claims = audit.read(audit.CLAIMS)
    seen = set()
    for key, v in claims.items():
        lots = key.split("+")
        assert not seen.intersection(lots)
        seen.update(lots)
        if v["lane"] == audit.LANE:
            assert v["status"] != "reserved"
    assert len(checks) == 54
    for l in checks:
        source = l["source"]
        if l["status"] == "no_lidar":
            assert source["coverage"] is False
        elif l["status"] in ("pending_retry", "unreachable"):
            assert source["host"] and source["reason"]
        else:
            assert source["tiles"] and all(
                t["cog"] and t["url"] and t["bounds"] for t in source["tiles"]
            )
            assert (
                audit.west.evaluate_site(
                    dict(road_m=l["metrics"]["gates"]["road"]["value"]), dict(l["metrics"])
                )
                == l["check"]
            )
            assert l["proposed_tier"] == audit.proposed(l["status"])
    assert any(l.get("replay") for l in checks)


@pytest.mark.parametrize(
    "return_m,status",
    [(145.0, "weakened"), (144.99999, "fails_on_lidar"), (150.0, "confirmed_with_steep_review")],
)
def test_routes_and_shortfall(return_m, status):
    v = dict(
        steep_max_run_m=160,
        cat=True,
        return_line=True,
        cat_steep_cells=0,
        return_steep_cells=0,
        relief_m=300,
        return_m=return_m,
        vert_above_floor_m=250,
        reachable_ski_ac=200,
        reachable_vertical_m=250,
    )
    assert audit.west.evaluate_site(dict(road_m=0), v)["status"] == status
    for field in ["return_steep_cells", "cat_steep_cells"]:
        assert (
            audit.west.evaluate_site(dict(road_m=0), dict(v, **{field: 1}))["status"] == "fails_on_lidar"
        )


def test_adjacency_privacy_and_dd():
    assert len(neighbors) == 227
    for n in neighbors:
        assert n["reason"] or "terrain_10m" in n
        if not n["reason"] and n["terrain_10m"]["tier"] in ("pass", "steep terrain review"):
            assert "lidar" in n
    for x in sites + neighbors:
        if "diligence" not in x:
            continue
        d = x["diligence"]
        assert d["sale_status"]["result"] in ("listed", "no_listing_found", "unknown")
        for key in [
            "owner_type",
            "sale_status",
            "winter_access",
            "land_exchange_or_deed_limits",
            "summary",
        ]:
            v = d[key]
            if v["status"] == "checked":
                assert (v.get("date") or v.get("checked_on")) and (
                    v.get("source") or v.get("url") or v.get("sources")
                )
            else:
                assert v["status"] in ("not_checked", "not_available_public") and v["reason"]
        shapes = [sh.geometry.shape(v["polygon"]) for v in d["easements"] if v.get("polygon")]
        if shapes:
            geom = sh.union_all(shapes)
            fwd = audit.obw.projector(geom.centroid.x)[0]
            assert 100 * transform(fwd, geom).area / d["area_m2"] == pytest.approx(
                d["easement_pct"], abs=1e-6
            )
        else:
            assert d["easement_pct"] in (0, None)
    assert not re.search(
        r"owner_?name|mailing|accountno|not for sale|@", json.dumps([report, cards]), re.I
    )


def test_discretion_extensions_are_named_and_accounted_for():
    plan = audit.read(audit.PLAN)
    entries = audit.discretion_plan(sites)
    assert entries == plan["discretion"] and len(entries) == 3
    for x in entries:
        seed, lot = x["id"].split("+")
        assert any(lot in line and x["reason"] in line for line in cards[seed])
        assert (x["status"] == "pending_retry") == (x["id"] in plan["retry"])
        assert "short of 150 m" in x["reason"]


def test_claims_match_only_exact_layouts():
    claims = audit.read(audit.CLAIMS)
    assert audit.exact_claims(claims, audit.audit_layouts(sites)) == claims
    lane = {v["id"]: (key, v["status"]) for key, v in claims.items() if v["lane"] == audit.LANE}
    direct = [s for s in sites if "lidar" in s]
    assert len(lane) == len(direct) == 38
    for s in direct:
        layout = next(m for m in s["members"] if m["id"] == s["id"])
        assert lane[s["id"]] == ("+".join(sorted(layout["lots"])), s["lidar"]["status"])
    assert lane["HG-WY-30142030001000"][0] == "30142030001000"
    assert len(lane["ASM-MT-B3D74969D2C9F600"][0].split("+")) == 3
    assert len([a for a in neighbors if "lidar" in a]) == 16


def test_free_combination_claims_all_lots_or_none():
    pair = ("pair", ["b", "a"], "reserved")
    assert set(audit.exact_claims({}, [pair])) == {"a+b"}
    occupied = {"a": {"lane": "earlier"}}
    assert audit.exact_claims(occupied, [pair]) == occupied
