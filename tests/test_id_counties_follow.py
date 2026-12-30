"""Offline checks for the #366 layouts, prior measurements and coarse labels."""

import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_id_counties_follow as f

audit = f.read(f.OUT)
checks = audit["rechecks"]


def test_tiers_claims_and_access():
    expected = {r["snowrecon_id"]: r["tier"] for r in f.ROWS if r.get("representative")}
    assert len(expected) == 10
    access = f.read(f.c.INFO / "access.json")["plots"]
    claims = f.read(f.c.shared.CLAIMS)
    assert len({frozenset(k.split("+")) for k in claims}) == len(claims)
    parcels = [p for k, v in claims.items() if v["lane"] == f.LANE for p in k.split("+")]
    assert len(parcels) == len(set(parcels))
    for row in f.CARDS:
        k = f.uid(row)
        s = audit["sites"][k]
        assert s["published_tier"] == expected[k] == row["tier"] == s["proposed_tier"]
        assert s["final_class"] and len(access[k]) == 22 and row["lidar_followup"]
    assert audit["meter"]["used"] <= audit["meter"]["limit"] == 2**31
    assert audit["meter"]["low"] >= 5 * 2**30
    for row in f.ROWS + f.CARDS:
        if row["lidar_class"].startswith("not checked") and "check" in row:
            assert row["check"]["status"] == "not_checked_10m"


def test_all_neighbors_and_sublayouts():
    for row in f.CARDS:
        if row["tier"] not in ("discretion", "near"):
            continue
        k = f.uid(row)
        site = audit["sites"][k]
        lot = f.block(row)["lots"][row["lots"][0]]
        assert set(site["adjoining"]) == set(lot["neighbors"])
        assert {key for key, v in site["adjoining"].items() if v["same_owner"]} == set(
            lot["same"]
        )
        assert all(v["shared_edge_m"] > 0 for v in site["adjoining"].values())
        layouts = {v["id"]: v for v in site["layouts"]}
        assert set(layouts) == {
            f.uid(r)
            for r in f.ROWS
            if r["block_id"] == row["block_id"] and row["lots"][0] in r["lots"]
        }
        for v in site["adjoining"].values():
            if v["same_owner"]:
                assert layouts[v["layout"]]["margin"] is not None
        assert all(
            len(r["lots"]) <= 5 and r["tier"] != "pass" for r in layouts.values()
        )


def test_corner_touch_and_steep_discretion():
    steep = np.zeros((3, 3), dtype=bool)
    steep[0, 1] = True
    assert f.cells_hit([0, 4], steep) == 1
    assert f.cells_hit([0, 3, 4], steep) == 0
    assert f.cells_hit([], steep) is None
    assert len(f.targets()) == 27
    assert sum(bool(r["known_lots"]) for r in f.targets()) == 1
    for r in f.targets():
        k = f.uid(r)
        v = checks[k]
        assert v["lots"] == r["lots"] and k in audit["sources"][v["window"]]["layouts"]
        assert v["original"]["cat_hits"] == v["original"]["return_hits"] == 0
        assert v["alternative"]["cat_hits"] == v["alternative"]["return_hits"] == 0
        assert v["route_check"]["steep_review"] and v["penalty_points"] == 20
        routes = audit["routes"][v["route_key"]]
        assert (
            hashlib.sha256(json.dumps(routes, sort_keys=True).encode()).hexdigest()
            == v["route_key"]
        )
        assert routes["cat"]["max_deg"] <= 25 and all(
            -25 <= g <= -15 for g in routes["return_line"]["grade_deg"]
        )
        assert routes["return_line"]["vertical_m"] == v["return_m"]
        assert v["proposed_tier"] == f.proposal(v) != "pass"
        if v["known_site_variant"]:
            assert v["proposed_tier"] == "steep_review"
        else:
            assert v["proposed_tier"] == "discretion"
            assert (
                -5 <= v["return_m"] - 150 == v["route_check"]["shortfall"]["margin"] < 0
            )
            assert f.proposal(dict(v, cat_hits=1)) == "fail"
            assert f.proposal(dict(v, return_hits=1)) == "fail"


def test_benewah_regression_clearwater_retry():
    assert audit["regression"]["return_m"] == f.BEN["return_m"] == 149.01953125
    assert audit["regression"]["vertical_m"] == f.BEN["vertical_m"]
    assert checks[f.uid(f.BEN)]["proposed_tier"] == "discretion"
    site = audit["sites"][f.uid(f.PENDING)]
    assert (
        site["final_class"] == "pending_retry"
        and site["missing_cells"] == 339439
        and site["host"] == "prd-tnm.s3.amazonaws.com"
    )


def test_privacy_and_diligence():
    assert set(audit["diligence"]) >= {
        f.uid(r) for r in f.CARDS if r["tier"] in ("steep_review", "discretion")
    }
    for d in audit["diligence"].values():
        assert all(v["status"] == "checked" or v["reason"] for v in d.values())
        assert d["sale"]["value"] != "not for sale"
        assert d["owner_type"]["value"] in f.dd.TYPES
        assert d["easement"]["easement_pct"] == 0 and not d["easement"]["features"]
    raw = json.dumps(audit).lower()
    for k in [
        "owner1",
        "owner_1",
        "displaynam",
        "owner_full",
        "address",
        "situs",
        "owner",
        "mailing",
        "properties",
    ]:
        assert '"' + k + '":' not in raw


def test_only_exact_measured_claims(tmp_path):
    path = tmp_path / "claims.json"
    actual = f.read(f.c.shared.CLAIMS)
    f.save(path, actual)
    with patch.object(f.c.shared, "CLAIMS", path):
        f.claim()
        f.require_claims()
        f.publish_claims(checks)
        assert f.read(path) == actual
    assert "RP46N01W121200" not in actual
    assert "44N07E260200+44N07E350200" not in actual
    for key, v in actual.items():
        if v["lane"] == f.LANE:
            layout = checks[v["id"]]
            assert layout["window"] and f.members(layout) == set(key.split("+"))
            assert v["status"] == layout["route_check"]["status"]
    for key in ["FSE-291-ID-EEA5F45EB464AA5C", "FSE-276-ID-EE5B2EC200F412F9"]:
        row = checks[key]
        lots = sorted(f.members(row))
        candidate = [(key, row, row["route_check"]["status"])]
        prior = {lots[0]: {"lane": "other"}}
        assert f.exact_claims(prior, candidate) == prior
        free = f.exact_claims({}, candidate)
        assert list(free) == ["+".join(lots)]
        assert free["+".join(lots)]["id"] == key
