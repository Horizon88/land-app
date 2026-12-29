"""Offline checks for the terrain-only Nevada screen."""

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_nv_shadow as n
    from snowrecon_stale import changes


def test_sources_and_masks():
    source = n.read(n.META / "sources.json")
    assert source["outFields"] == n.FIELDS == "APN,Acres,County,PIN"
    with pytest.raises(ValueError):
        n.query(outFields="*")
    masks = n.read(n.META / "relief.json")
    assert masks["road_m"] == 1000 and masks["resolution_m"] == 10
    assert (
        {r["cell"] for r in masks["cells"]}
        == set(map(int, source["counts"]))
        == {r["cell"] for r in n.selected()}
    )
    for row in masks["cells"]:
        assert 0 <= row["query_pixels"] <= row["non_public"] <= row["relief150"] <= row["near"]
        if not row["query_pixels"]:
            assert not source["counts"][str(row["cell"])]
    assert changes(n.PRODUCT) == []


def test_refit_partition():
    rows = list(n.grid())
    first = next(r["cell"] for r in rows if r["floor_m"] is None)
    update = dict(
        nevada=dict(
            cells=[
                dict(cell=r["cell"], after=dict(floor_m=1 if r["cell"] == first else r["floor_m"]))
                for r in rows
            ]
        )
    )
    assert {r["cell"] for r in n.partition(rows, update)} == {r["cell"] for r in n.partition(rows, {})} - {
        first
    }
    with pytest.raises(KeyError):
        n.partition(rows, dict(nevada={"cells": []}))


def test_exact_terrain_boundary_and_shadow():
    m = dict(drop=150, road_m=0, return_15_25_m=150, steep_sustained=False, transport=True)
    z = np.linspace(0, 150, 40000).reshape(200, 200)
    terrain = (z, np.ones_like(z, bool), np.full_like(z, 20), 100)
    row = n.assess(m, terrain, 0)
    assert row["shadow_only"] and row["shadow"]["shadow_only"] and row["terrain_ready"]
    assert row["shadow_tier"] == "pass" and row["tier"] == "unverified" and not row["passed"]
    for field, value in [
        ("drop", 149.99),
        ("return_15_25_m", 149.99),
        ("road_m", 1001),
        ("steep_sustained", True),
        ("transport", False),
    ]:
        out = n.assess(dict(m, **{field: value}), terrain, 0)
        assert not out["terrain_ready"] and out["shadow_tier"] is None
    for key in n.NON_SNOW:
        assert not n.ready(dict(row["gates"], **{key: None}))


def test_counts_tiers_and_display():
    report = n.read(n.OUT)
    rows = report["rows"]
    fits = report["fits"]["rows"]
    assert report["passes"] == report["distinct_pass_sites"] == 0 and report["shadow_only"]
    assert rows == sorted(rows, key=n.order)
    assert report["summary"] == n.summary(rows, fits)
    for name in n.RANGES:
        assert report["ranges"][name] == n.summary(
            [r for r in rows if r["range"] == name], [f for f in fits if f["range"] == name]
        )
    lookup = {(f["cell"], f["range"]): f for f in fits}
    assert set(lookup) == {(r["cell"], name) for r in n.selected() for name in r["ranges"]}
    for f in fits:
        assert f["R0"]["floor_m"] is None and f["R1"]["shadow_only"] and f["R2"]["shadow_only"]
    for r in rows:
        assert r["tier"] in ("unverified", "fail") and not r["passed"]
        assert (
            r["lot_count"]
            == len(set(r["parcels"]))
            <= {"single": 1, "high_point": 5, "return_directed": 8}[r["mode"]]
        )
        assert r["gates"]["floor"] is r["gates"]["capacity"] is None
        assert r["terrain_ready"] == all(r["gates"][k] is True for k in n.NON_SNOW)
        assert r["terrain_ready"] == (
            r["drop"] >= 150
            and r["return_15_25_m"] >= 150
            and r["road_m"] <= n.us.CFG["road_limit_m"]
            and r["transport"]
            and not r["steep_sustained"]
        )
        expected = r["terrain_ready"] and lookup[r["cell"], r["range"]]["R2"]["floor_m"] is not None
        assert ("shadow" in r) == expected and r["shadow_only"]
        if expected:
            assert r["shadow"]["shadow_only"] and r["tier"] == "unverified"
    cards = n.read(n.SHARD)["rows"]
    assert (
        len(cards)
        == report["terrain_cards"]
        == sum(r["terrain_ready"] and "also_in" not in r for r in rows)
    )
    assert cards == sorted(cards, key=n.order)
    for card in cards:
        assert (
            card["terrain_ready"]
            and card["tier"] == "unverified"
            and card["lot_count"] == len(card["parcel_shapes"]) < 10
        )
        assert n.sh.geometry.shape(card["geometry"]).is_valid


def test_distinct_sites():
    groups = [dict(county="a", parcels=list(p)) for p in ("12", "34", "23")]
    assert len(n.site_sets(groups + [dict(county="b", parcels=["1"])])) == 2


def test_row_fields_and_shadow_replay():
    report = n.read(n.OUT)
    allowed = set(
        "county parcels lot_count mode cell range lat lon m2 drop return_15_25_m road_m steep_sustained transport low high cat steep_max_run_m tier passed terrain_ready gates binding_gate shadow_only shadow_tier shadow also_in".split()
    )
    for row in report["rows"]:
        assert not set(row) - allowed
        assert row["county"] in {"Nye", "Lander", "Elko", "Humboldt"}
        assert all(n.re.fullmatch("[0-9A-Z-]{4,20}", p) for p in row["parcels"])
        if "shadow" not in row:
            continue
        s = row["shadow"]
        models = n.us.capacity(s["ski_ac_above_floor"], s["vert_above_floor_m"])
        result = n.us.evaluate(dict(row, **s, models=models))
        assert result["tier"] == row["shadow_tier"] and result["gates"] == s["gates"]
        assert s["vert_above_floor_m"] == max(0, row["high"] - max(row["low"], s["floor_m"]))


def test_pinned_privacy_and_polygons():
    with patch.object(sys, "path", [str(n.ROOT / "scripts"), *sys.path]):
        from check_snowrecon_privacy import check_nv_shadow
        from check_snowrecon_polygons import check_nv_shadow as check_outlines
    check_nv_shadow(n.ROOT)
    cards = n.read(n.SHARD)["rows"]
    assert not check_outlines(cards)
    if cards:
        assert check_outlines([dict(cards[0], parcel_shapes=[])])
