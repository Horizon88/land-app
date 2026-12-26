"""The screening thresholds use unrounded square metres."""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from shapely import box, Point

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from snowrecon_landuse import measure


@pytest.mark.parametrize("kind,status", [
    ("park_protection", "blocked"), ("park_1", "blocked"),
    ("park_2", "permit"), ("park_3", "permit"), ("park_ordinary", "notice"),
    ("wildlife", "notice"), ("wildlife_special", "blocked"),
    ("conservation_special", "blocked"), ("park_special", "unknown"),
])
def test_zones(kind, status):
    row = measure(box(0, 0, 10, 10), [(kind, "", box(9, 0, 20, 10))])
    assert row["status"] == status
    assert row["zones"] == {kind: 10}


@pytest.mark.parametrize("size,water,blocked", [(100, 10, False), (100, 10.01, True),
                                                (1000, 500, False), (1000, 500.01, True)])
def test_water_union(size, water, blocked):
    hits = [(source, "", box(0, 0, water / 10, 10)) for source in ("W09", "OSM")]
    row = measure(box(0, 0, size, size), hits)
    assert row["water_m2"] == water
    assert row["status"] == ("blocked" if blocked else "none")


def test_precedence_and_nested_areas():
    lot = box(0, 0, 10, 10)
    hits = [("park_ordinary", "", lot), ("park_special", "", box(0, 0, 5, 10)),
            ("park_2", "", box(0, 0, 5, 10))]
    row = measure(lot, hits)
    assert row["status"] == "permit"
    assert row["zones"] == {"park_ordinary": 50, "park_2": 50}
    hits.append(("wildlife_special", "", box(0, 0, .01, .01)))
    assert measure(lot, hits)["status"] == "blocked"
    assert measure(lot, [("park_1", "", box(10, 0, 20, 10)), ("W01", "", Point(1, 1))])["status"] == "none"
    assert measure(Point(1, 1), hits)["reason"] == "no_outline"


def test_forest_independent():
    from scripts.snowrecon_merge import merge_card
    source = dict(snowrecon_id="example", base_clear=True, jp_bonus={"base_clear": True})
    land = measure(box(0, 0, 1, 1), [("OSM", "", box(0, 0, 1, 1))])
    row = merge_card(dict(source, rank_score=2), dict(source, jp_landuse=land), set(source))
    assert row["jp_landuse"]["status"] == "blocked"
    assert row["base_clear"] is row["jp_bonus"]["base_clear"] is True
    assert row["rank_score"] == 2


def test_only_submetre_ordinary_remainders_are_removed():
    lot = box(0, 0, 10, 1)
    for remainder in (0.5, 1):
        row = measure(lot, [("park_ordinary", "", lot), ("park_special", "", box(remainder, 0, 10, 1))])
        assert ("park_ordinary" in row["zones"]) == (remainder == 1)
        assert row["status"] == "unknown"
    assert measure(lot, [("park_ordinary", "", box(0, 0, .5, 1))])["status"] == "notice"
