"""Offline checks for the two-lot Tsukioka decision, without private caches."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_tsukioka as t


@pytest.fixture
def report():
    d = t.inputs.cached_payload(t.OUT)
    t.check(d)
    return d


def test_six_sourced_decisions(report):
    pins = t.read(t.PINS)["sources"]
    for key in ("canopy", "transport", "partial", "forest", "winter", "land"):
        row = report[key]
        assert row["verdict"] and row["sources"]
        for source in row["sources"]:
            assert pins[source]["url"] == report["evidence"][source]
    tiles = [v for k, v in pins.items() if k.endswith(".jpg")]
    assert len(tiles) == 20
    assert all(len(v["sha256"]) == 64 and "13 Aug 2025" in v["modified"] for v in tiles)
    c = report["canopy"]
    assert c["capture_date"] is None and c["verdict"] == "forest_glade_unknown"
    assert all(v["inside_m"] > 0 and v["open_class_share"] == 0 for v in c["lines"].values())
    for lot in c["cover"]:
        assert sum(x["m2"] for x in lot["classes"]) == pytest.approx(lot["plan_m2"], abs=0.001)


def test_travel_only(report):
    card = t.read(t.order.EDGE)["card"]
    assert report["key"] == card["key"] and card["first_stop"] == "registry_hold"
    live = report["transport"]
    assert live["travel_only"] == "622-1" and live["proposed_works"] == []
    assert live["lift_search_lot"] == "622-2" and live["tbar"]["reason"] == "short"
    assert live["tbar"]["max_span_m"] < 300 and not live["tbar"]["fits"]
    assert live["return_m"] == card["cut"]["return_m"]
    assert live["cat_open"] is None and not any(live["open_endpoints"])
    cat = live["cat_terrain_only"]
    assert cat["max_deg"] <= 25 and cat["outside_m"] == 0
    assert cat["round_trip_m_per_km"] == card["cut"]["relief_m"] / (2 * cat["km"])
    for work in ("lift", "building", "cut", "cleared track"):
        live["proposed_works"] = [work]
        with pytest.raises(ValueError):
            t.check(report)


def test_partial_never_admitted(report):
    p = report["partial"]
    assert p["remaining_m2"] == 234438.68612518412 - 18573.670682340846
    assert abs(p["remaining_m2"] - p["outside_protection_m2"]) <= 1
    assert p["shortfall_m"] == 150 - p["return_m"] > 5
    assert p["cat_open"] is None and p["tbar"]["reason"] == "clearance"
    assert "tier" not in p and p["verdict"] == "requires_subdivision_or_partial_clearing_review"
    p["verdict"] = "pass"
    with pytest.raises(ValueError):
        t.check(report)


def test_no_access_or_title_inference(report):
    winter = report["winter"]
    near, local = winter["roads"]
    assert near["highway"] == "motorway" and near["ref"] == "E48"
    assert abs(near["offset_m"] - winter["road_m"]) < 1e-6
    assert local["offset_m"] > winter["road_m"] and winter["verdict"] == "unknown"
    assert report["pref_forest"] == report["forest"]["verdict"] == "verify via registry"
    land = report["land"]
    assert land["sale"] == land["grouping"] == land["easements"] == "unknown"
    inquiry = land["inquiry"]
    assert inquiry["status"] == "unsent"
    assert [lot["地番"] for lot in inquiry["lots"]] == ["622-2", "622-1"]
    assert all(set(lot) == {"所在", "地番"} for lot in inquiry["lots"])
    inquiry["owner"] = None
    with pytest.raises(ValueError):
        t.check(report)
