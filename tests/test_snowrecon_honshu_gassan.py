from pathlib import Path
import sys
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_honshu_gassan as g


@pytest.fixture
def data():
    return g.c.batch.inputs.cached_payload(str(g.OUT))


def test_gassan_publication(data):
    g.check(data)
    assert data["funnel"] == {
        "cells": 1044,
        "corridors": 20,
        "covers": 6,
        "measured": 1,
        "first_stops": dict(
            no_low_lot=12, no_connected_cover=2, national=3, farm=1, protected_base=1, **{"return": 1}
        ),
        "tiers": {"pass": 0, "discretion": 0, "unverified": 0, "fail": 6},
    }
    assert len(data["growth"]) == sum(data["growth_stops"].values()) == 87
    assert data["unique_replays"] == 54
    assert data["replay_stops"] == {"relief": 46, "return": 10}
    assert all(t["lots"][-1]["land"] == "none" for t in data["attempts"])


def test_original_and_overlap(data):
    s = data["rescue"]
    base, through = s["lots"]
    assert base["地番"] == "675-1" and not base["protected"] and base["forest"]["clear10"]
    assert through["地番"] == "622-1" and through["protected"] and through["contains_low"]
    f = through["forest"]
    assert 2.11 < f["depth_lower_m"] <= f["depth_upper_m"] < through["ledger_forest"]["depth_upper_m"]
    assert f["depth_upper_m"] - f["depth_lower_m"] <= 1e-6
    assert f["remaining_m2"] == data["subtract"]["remaining_m2"]
    assert s["base_only"]["relief_m"] < 145 and s["base_only"]["robustness"]["median_m"] < 145
    assert s["runout"]["line"] is None and s["runout"]["base_min_m"] > s["runout"]["low_m"]


def test_base_replacements(data):
    assert len(data["replacements"]) == 6
    assert data["setback"]["distance_m"] >= 10
    for t, clip, buffer in zip(data["replacements"], data["subtract"]["tests"], data["setback"]["tests"]):
        m = t["measurement"]
        assert m["key"] == clip["key"] == buffer["key"]
        assert m["gates"]["G2"] and clip["low_on_base"] and buffer["low_on_base"]
        assert t["tier"] == "fail" and t["first_stop"] == "national_10m_through"
        assert clip["robustness"]["median_m"] > 150 and buffer["robustness"]["median_m"] < 145
        assert buffer["robustness"]["p25_m"] < 135


@pytest.mark.parametrize("tier", ["pass", "discretion"])
def test_no_runout_promotion(data, tier):
    data["rescue"]["runout"]["tier"] = tier
    with pytest.raises(ValueError, match="runout"):
        g.check(data)


@pytest.mark.parametrize("key", ["owner", "住所", "電話", "registry_name", "email"])
def test_closed_lot_fields(data, key):
    data["attempts"][0]["lots"][0][key] = "synthetic"
    with pytest.raises(ValueError, match="parcel fields"):
        g.check(data)


def test_unreviewed_value(data):
    data["growth"][0]["lot"]["所在"] = "synthetic"
    with pytest.raises(ValueError, match="unreviewed"):
        g.check(data)


def test_beam_limits():
    adj = {i: set(range(20)) - {i} for i in range(20)}
    paths = list(g.beam([0], adj, [True] * 19 + [False], list(range(20)), 10))
    assert max(map(len, paths)) == 10
    assert len([p for p in paths if len(p) == 2]) == 12
    assert all(len(p) == len(set(p)) and 19 not in p for p in paths)
