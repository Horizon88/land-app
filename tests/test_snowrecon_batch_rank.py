"""Offline planner checks. No terrain or station downloads."""
import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT/"scripts"), *sys.path]):
    import snowrecon_batch_rank as rank
    import snowrecon_inputs as inputs
    import snowrecon_resorts as resorts


def test_station_area_radius_snow_and_nearest():
    manifest = json.loads((ROOT/"scripts/snowrecon_batch_stations.json").read_bytes())
    stations = manifest["stations"]
    point = Point(140.9716647863388, 42.61896386040749)
    with pytest.raises(ValueError, match="No JMA observation area"):
        rank.nearest("unknown", point, stations)
    km, key = rank.nearest("壮瞥町", point, stations)
    assert key == "21161" and 0 < km < 30
    assert rank.nearest("美瑛町", point, stations) == (None, None)
    assert rank.nearest("壮瞥町", point, {"16126": stations[key]}) == (None, None)
    assert rank.nearest("壮瞥町", point, {key: dict(stations[key], elems="000000")}) == (None, None)


def test_failed_terrain_test_never_runs_capacity():
    assert rank.capacity(False, None, None, None, {"observed_pairs": 1, "mean_days": 2}) is None


def test_planner_order_and_tie():
    def sample(gate="verified", view=True, km=6, lasts=False, median=160, road=80):
        return dict(planner=dict(gate=gate, nearby_view=view, resort_km=km, storm_days=5,
                                 lasts_to_refill=lasts), return_msr=dict(median=median), road_m=road)
    rows = dict(e=sample("pending"), c=sample(view=False), d=sample("lane"),
                b=sample(), a=sample(km=9, lasts=True))
    assert sorted(rows, key=lambda k: rank.order((k, rows[k]))) == list("abcde")
    rows["a"] = sample()
    assert sorted(rows, key=lambda k: rank.order((k, rows[k]))) == list("abcde")
    for change in (dict(km=10), dict(lasts=None), dict(median=159), dict(road=81)):
        assert rank.order(("a", sample(**change))) > rank.order(("b", sample()))


def test_rim_search_uses_native_peak_sampler():
    node = Point(140.81, 42.82)
    def summit(area, used):
        assert area.contains(node)
        assert resorts.GEOD.inv(*node.coords[0], *area.exterior.coords[0])[2] == pytest.approx(1000)
        return area.exterior.coords[0]
    assert resorts.yotei_peak(node, set(), summit) != node.coords[0]


def test_ranked_csv_and_public_schema():
    rows = json.loads((ROOT/inputs.BATCH).read_bytes())["plots"]
    manifest = json.loads((ROOT/"scripts/snowrecon_batch_stations.json").read_bytes())
    exported = list(csv.DictReader((ROOT/"data/snowrecon_handoff_batch.csv").read_text().splitlines()))
    audit = inputs.cached_payload(inputs.HANDOFF_AUDIT)["plots"]
    assert all(r["audit"] == audit[r["id"]]["status"] in inputs.PASSING for r in exported)
    assert not list(csv.DictReader(inputs.batch_csv(rows, set(), audit={}).splitlines()))
    ranks = [int(r["planner_rank"]) for r in exported]
    assert ranks == sorted(ranks)
    assert [*dict.fromkeys(r["id"] for r in exported)] == [
        pid for pid, r in sorted(rows.items(), key=rank.order) if r["planner"]["gate"] == "verified"]
    assert all("owner" not in k.lower() for k in exported[0])
    for row in rows.values():
        p = row["planner"]
        inputs.validate_planner(p, manifest)
        with pytest.raises(ValueError):
            inputs.validate_planner(dict(p, owner=""), manifest)
        with pytest.raises(ValueError):
            inputs.validate_planner(dict(p, series_sha256="0"*64), manifest)
        with pytest.raises(ValueError):
            inputs.validate_planner(dict(p, view_osm={}), manifest)

def test_clearance_and_separate_targets():
    flags = inputs.view_flags("rusutsu", 7.44, {"rusutsu": .78, "yotei": 3.19})
    assert flags == dict(view_targets=[], resort_view=False, yotei_view=False, nearby_view=False)
    flags = inputs.view_flags("rusutsu", 25, {"rusutsu": 4.999, "yotei": 5})
    assert flags == dict(view_targets=["yotei"], resort_view=False, yotei_view=True, nearby_view=True)
    flags = inputs.view_flags("rusutsu", 25.01, {"rusutsu": 5, "yotei": None})
    assert flags == dict(view_targets=["rusutsu"], resort_view=True, yotei_view=False, nearby_view=False)


def test_ray_layers_exclude_peak_search_cells(monkeypatch, tmp_path):
    from shapely.geometry import box
    lot = box(140.9, 42.6, 140.91, 42.61)
    areas = dict(rusutsu=box(140.92, 42.7, 140.93, 42.71), yotei=Point(140.81, 42.82))

    def peak(area, layers):
        layers.add("DEM10B")
        return area.centroid.x, area.centroid.y, 100

    def sample(x, y, layers):
        layers.add("DEM1A")
        return 0

    monkeypatch.setattr(resorts, "CACHE", tmp_path)
    monkeypatch.setattr(resorts, "anchors", lambda extra: (areas, {}))
    monkeypatch.setattr(resorts, "batch_highest", peak)
    monkeypatch.setattr(resorts, "batch_elevation", sample)
    assert resorts.batch_views({"test": lot})["test"]["dem"] == ["DEM1A"]
