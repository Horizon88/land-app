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


def test_distance_uses_whole_line_and_filled_area():
    from shapely.geometry import LineString
    lot = box(141, 43, 141.01, 43.01)
    assert road_record(lot, [141.005, 43.005], "track", "context")["distance_m"] == 0
    start = [140.99, 43.004]
    line = LineString([start, [141.02, 43.004]])
    record = road_record(lot, start, "secondary", "context", line)
    assert record["distance_m"] == 0
    assert 141 <= record["point"][0] <= 141.01


def test_access_retains_context_tracks_and_labels_point_fallback():
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        from snowrecon_score_roads import access
    lot = box(141, 43, 141.01, 43.01)
    ctx = dict(road=[[141, 43], [141.02, 43]], osm_road_class="track")
    route = dict(point=[141, 42.99], road_class="primary", basis="routes_osm")
    assert access(lot, ctx, route, {}) == dict(m=0, kind="track", basis="context_line")
    assert access(lot, {}, route, {})["basis"] == "point"
    assert access(lot, {}, {}, {}) is None


def test_japan_context_lines_and_regional_extract():
    import json
    import subprocess
    from snowrecon_routes import plots
    from snowrecon_context import road_geom
    lots = plots()
    path = Path("data/snowrecon_context.json")
    ctx = json.loads(path.read_bytes() if path.exists() else
                     subprocess.check_output(["git", "show", f"HEAD:{path}"]))
    roads = json.loads(Path("docs/snowrecon_score_roads.json").read_bytes())["roads"]
    for pid, distance in {"PF-193": 0, "W4-01": 7, "E01-02": 39, "W1-01": 18,
                          "PF-221": 2, "E01-04": 11}.items():
        c = ctx[pid]
        result = road_record(lots[pid], c["road_pt"], c["osm_road_class"], "context", road_geom(c))
        assert result["distance_m"] == distance
    for pid in ("W7-01", "W1-04", "HR1-16", "HON-003", "HON-005", "PF-193", "B3-06"):
        assert roads[pid]["m"] == 0
    assert roads["B3-01"] == dict(basis="osm_line", kind="track", m=0, way=1169864294)
    assert roads["PF-221"]["m"] == 5  # full geometry vs simplified display line
