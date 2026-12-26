"""Offline road-start geometry and card precedence."""
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import box

from scripts.check_snowrecon_privacy import check_routes
from scripts.snowrecon_merge import add_road_evidence

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from snowrecon_routes import eligible, road_points, road_record


def test_missing_context_distance_and_touching():
    lot = box(141, 43, 141.01, 43.01)
    ctx = {"X": dict(road_pt=[141, 42.999], osm_road_class="secondary")}
    roads = road_points({"X": lot}, context=ctx)
    assert roads["X"]["distance_m"] == 111
    assert roads["X"]["basis"] == "context"
    road = road_record(lot, [141, 43], "secondary", "routes_osm")
    assert road["distance_m"] == 0
    card = dict(snowrecon_id="X")
    add_road_evidence([card], {}, {"X": dict(road=road)})
    assert card == dict(snowrecon_id="X", osm_road_m=0, osm_road_class="secondary", road_basis="routes_osm")


def test_track_rejection_and_context_precedence():
    assert eligible({"highway": "primary"})
    assert not eligible({"highway": "track"})
    assert not eligible({"highway": "primary", "access": "private"})
    card = dict(snowrecon_id="X")
    ctx = {"X": dict(osm_road_m=0, osm_road_class="track")}
    road = dict(distance_m=1200, road_class="primary", basis="routes_osm", point=[141, 43])
    add_road_evidence([card], ctx, {"X": dict(road=road)})
    assert card == dict(snowrecon_id="X", osm_road_m=0, osm_road_class="track", road_basis="context")
    for extra in (dict(road_class="track"), dict(name="unexpected"), dict(basis="unknown")):
        with pytest.raises(ValueError):
            check_routes({"X": dict(road={**road, **extra}, cat=None, tracked=None)}, ["X"])


def test_selects_crossing_road_over_track(monkeypatch):
    from types import SimpleNamespace

    def way(kind, x):
        return SimpleNamespace(tags={"highway": kind},
                               nodes=[SimpleNamespace(lon=x, lat=y) for y in (42.99, 43.02)])

    class Ways(list):
        def with_locations(self):
            return self

        def with_filter(self, _):
            return self

    ways = Ways([way("track", 141.001), way("primary", 141.02), way("secondary", 141.005)])
    filters = SimpleNamespace(EntityFilter=lambda _: None, TagFilter=lambda *args: None)
    monkeypatch.setitem(sys.modules, "osmium", SimpleNamespace(
        FileProcessor=lambda _: ways, filter=filters, osm=SimpleNamespace(WAY=1)))
    road = road_points({"X": box(141, 43, 141.01, 43.01)}, regions=("fixture",),
                       context={"X": dict(road_pt=[141, 43], osm_road_class="track")})["X"]
    assert road["basis"] == "routes_osm"
    assert road["road_class"] == "secondary"
    assert road["distance_m"] == 0
    assert road["point"][0] == pytest.approx(141.005)


def test_daily_enrichment_survives_road_merge_but_not_a_moved_plot():
    from scripts.snowrecon_merge import merge_card

    source = dict(snowrecon_id="X", lat=43.123456, lon=141, ski_km=1.5, r=83)
    previous = dict(source, lat=43.12346, ski_km=2, coast_km=5, rank_score=78, rank_tier="top")
    row = dict(source, osm_road_m=23, road_basis="routes_osm", osm_road_class="primary")
    assert merge_card(previous, row, set(source)) == dict(
        previous, osm_road_m=23, road_basis="routes_osm", osm_road_class="primary")
    for change in (dict(lat=43.2), dict(r=82)):
        assert merge_card(dict(previous, **change), row, set(source)) == row
