"""Offline fixtures for resort discovery and the browser's actual ordering function."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_scan as scan


def test_area_clips_at_polygon_edge_and_excludes_listed():
    def town(name, x):
        return {
            "properties": {"N03_002": "後志総合振興局", "N03_004": name},
            "geometry": sh.geometry.mapping(sh.box(x, 43, x + 0.02, 43.01)),
        }

    config = scan.REGIONS["resort_belt"]
    areas, excluded = scan.search_area(
        config,
        {"niseko": sh.box(140, 43, 140.1, 43.1)},
        [town("仁木町", 140.4), town("岩内町", 140.2), town("倶知安町", 140.2), town("遠方", 140.5)],
    )
    assert list(areas) == ["仁木町"]
    assert 140.4 < areas["仁木町"].bounds[2] < 140.42
    assert set(excluded) == {"倶知安町", "岩内町"}


def test_connected_return_and_drop():
    z = np.tile(np.arange(60, dtype=float) * 3.6, (4, 1))
    inside = np.ones_like(z, bool)
    assert len(list(scan.find_pods(z, inside, 10, lambda xy: xy))) == 1
    inside[:, 30] = False
    assert not list(scan.find_pods(z, inside, 10, lambda xy: xy))


def test_only_explicit_clear_and_unlisted():
    for value in (False, None, "unverified", 1, True):
        assert scan.qualified({"base_clear": value, "doyu_basis": "municipality-absent"}) is (
            value is True
        )
    assert not scan.qualified(None)
    assert not scan.qualified({"base_clear": True, "doyu_basis": "polygon"})


def test_kiroro_must_be_unique_and_pinned():
    ref = ("way", 1081650641)
    assert scan.resorts.kiroro([ref]) == ref
    for matches in ([], [("way", 2)], [ref, ("relation", 2)]):
        assert scan.resorts.kiroro(matches) is None


def test_ids_by_top_mesh_then_area():
    rows = [{"run": [[x, 43]], "area_m2": a} for x, a in [(141, 100), (140, 200), (140, 100)]]
    expected = {"RB-001": rows[2], "RB-002": rows[1], "RB-003": rows[0]}
    assert scan.assign_ids(rows, "RB") == scan.assign_ids(reversed(rows), "RB") == expected


def test_planner_order():
    html = (ROOT / "docs/index.html").read_text()
    order = html[html.index("function plannerOrder(") : html.index("function snowDeck(")]
    js = """
    const snowFacts=r=>r, verifiedChecks=[[0,0,r=>r.pass]];
    const rows=[[false,true,1,500],[true,false,1,300],[true,true,9,200],
                [true,true,9,400],[true,true,2,200],[true,null,null,999]];
    const result=plannerOrder(rows.map(([pass,jp_view,resort_km,drop],id)=>({pass,jp_view,resort_km,drop,id})));
    console.log(JSON.stringify(result.map(r=>r.id)));
    """
    assert json.loads(subprocess.check_output(["node", "-e", order + js])) == [4, 3, 2, 1, 5, 0]


def resolve_fixture(polygons, strips=(), length=1500):
    with (
        patch.object(scan.honshu, "tiles", return_value={0}),
        patch.object(scan.honshu, "fude", return_value=polygons),
    ):
        return scan.parcel([(0, 0), (length / 111320, 0)], strips)


def split_run(width):
    return [
        sh.box(-0.001, -0.001, (750 - width / 2) / 111320, 0.001),
        sh.box((750 + width / 2) / 111320, -0.001, 0.015, 0.001),
    ]


def test_road_gap_retains_only_real_polygons():
    parts = split_run(12)
    road = sh.LineString([(750 / 111320, -0.001), (750 / 111320, 0.001)])
    lot, resolution = resolve_fixture(parts, [("road", road)])
    assert resolution == {"reason": "ok", "gap_m": 12, "gap_basis": ["road"]}
    assert lot.equals(sh.union_all(parts))
    assert not lot.covers(sh.Point(750 / 111320, 0))
    assert resolve_fixture(parts)[1]["reason"] == "partial"  # disconnected


def test_gap_threshold_and_waterway():
    parts = split_run(60)
    lot, result = resolve_fixture(parts)
    assert lot is None and result == {"reason": "gap", "gap_m": 60, "gap_basis": ["unexplained"]}
    creek = [("waterway", sh.LineString([(0, 0), (0.015, 0)]))]
    assert resolve_fixture(parts, creek)[1]["reason"] == "ok"
    assert resolve_fixture(split_run(80), creek)[1]["reason"] == "gap"


def test_short_hole_top_and_area():
    full = sh.box(-0.001, -0.001, 0.015, 0.001)
    hole = full.difference(sh.box(0.005, -0.0001, 0.0051, 0.0001))
    lot, result = resolve_fixture([hole])
    assert result["gap_basis"] == ["short"] and lot.equals(hole)
    for g in [sh.box(0.00001, -0.001, 0.015, 0.001), sh.box(-1, -1, 1, 1)]:
        assert resolve_fixture([g])[1]["reason"] == "partial"


def test_empty_and_unrelated_tiles():
    assert resolve_fixture([]) == (None, {"reason": "no_tiles"})
    assert resolve_fixture([sh.box(1, 1, 2, 2)]) == (None, {"reason": "partial"})


def test_expansion_follows_overlapping_fragments_only():
    first = sh.box(-0.001, -0.001, 0.015, 0.001)
    extension = sh.box(0.014, -0.001, 0.016, 0.001)
    neighbor = sh.box(0.016, -0.001, 0.017, 0.001)
    with (
        patch.object(scan.honshu, "tiles", side_effect=[{0}, {0, 1}, {0, 1}]),
        patch.object(scan.honshu, "fude", side_effect=[[first], [extension, neighbor]]) as fetch,
    ):
        lot, result = scan.parcel([(0, 0), (0.01, 0)])
        assert result["reason"] == "ok" and lot.equals(first.union(extension))
        assert fetch.call_count == 2


def test_truncation_caps_expansions_and_tiles():
    for sizes, calls in [([1, 2, 3, 4, 5], 4), ([1, 37], 1)]:
        with (
            patch.object(scan.honshu, "tiles", side_effect=[set(range(n)) for n in sizes]),
            patch.object(scan.honshu, "fude", return_value=[sh.box(-1, -1, 1, 1)]) as fetch,
        ):
            assert scan.parcel([(0, 0), (0.01, 0)]) == (None, {"reason": "window_truncated"})
            assert fetch.call_count == calls


def test_saved_marker_keeps_id_when_new_top_sorts_first():
    saved = {"run": [[141, 43]], "area_m2": 5}
    new = {"run": [[140, 43]], "area_m2": 2}
    assert scan.assign_ids([new, saved], "RB", {"RB-001": saved}) == {"RB-001": saved, "RB-002": new}


def test_waterway_split_across_osm_ways():
    strips = [
        ("waterway", sh.LineString([(a / 111320, 0), (b / 111320, 0)]))
        for a, b in [(710, 750), (750, 790)]
    ]
    assert resolve_fixture(split_run(60), strips)[1]["reason"] == "ok"


def test_checker_rejects_filled_gap_and_wrong_length(tmp_path):
    with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
        import check_snowrecon_polygons as checker

    parts = split_run(12)
    road = sh.LineString([(750 / 111320, -0.001), (750 / 111320, 0.001)])
    strips = [("road", road)]
    lot, result = resolve_fixture(parts, strips)
    row = {
        "marker": False,
        "parcel_clear": True,
        "run": [(0, 0), (1500 / 111320, 0)],
        "resolution": result,
    }

    def check(g):
        ft = {"properties": {"id": "RB-002"}, "geometry": sh.geometry.mapping(g)}
        return checker.check_scan_outlines({"RB-002": row}, [ft])

    (tmp_path / "osm").mkdir()
    (tmp_path / "osm/hokkaido.osm.pbf").touch()
    tile = tmp_path / "amx-1-2.json"
    tile.write_text(json.dumps([sh.geometry.mapping(g) for g in parts]))
    with (
        patch("importlib.util.find_spec", return_value=object()),
        patch.object(scan.routes, "CACHE", tmp_path),
        patch.object(scan.honshu, "CACHE", tmp_path),
        patch.object(scan, "osm_strips", return_value={"RB-002": strips}) as osm,
        patch.object(scan.honshu, "tiles", return_value={(1, 2)}) as tiles,
        patch.object(scan.honshu, "fude", side_effect=AssertionError("network fetch")),
    ):
        assert not check(lot)
        assert check(lot.convex_hull)
        row["resolution"] = dict(result, gap_m=0)
        assert check(lot)
        row["resolution"] = result
        osm.reset_mock()
        ft = {"properties": {"id": "RB-002"}, "geometry": sh.geometry.mapping(lot)}
        pin = scan.japan.fingerprint([[ft, row["run"], result]])
        with patch.object(checker, "SCAN_OUTLINE_SHA256", pin):
            with patch("importlib.util.find_spec", return_value=None):
                assert not check(lot)
                assert check(lot.convex_hull)
            tiles.side_effect = [{(1, 2)}, {(1, 2), (1, 3)}]
            assert not check(lot)
            (tmp_path / "osm/hokkaido.osm.pbf").unlink()
            row["resolution"] = dict(result, gap_m=0)
            assert check(lot)
        osm.assert_not_called()


def test_islands_only_join_mapped_gaps_and_keep_source_geometry():
    a, b, blocked = [sh.box(x, 0, x + 40, 40) for x in (0, 52, 92)]
    road = sh.LineString([(46, -10), (46, 50)])
    tiles = {(1, 1): [a, b, blocked]}
    forest = sh.STRtree([sh.box(125, 30, 150, 50)])
    assert len(scan.clear_islands(tiles, forest, [], units=1)[0]) == 2
    islands, count, clear = scan.clear_islands(tiles, forest, [road], units=1)
    assert (count, clear) == (3, 2)
    assert len(islands) == 1
    lot, size = islands[0]
    assert size == 2 and lot.equals(a.union(b)) and lot.disjoint(road)


def test_low_relief_island():
    z = np.array([[0, 149], [1, 2]])
    with patch.object(scan.terrain, "elevation_grid", return_value=(z, z >= 0)):
        assert scan.island_terrain(sh.box(0, 0, 1, 1)) is None


def test_shared_tile_budget(capsys):
    keys = {(x, 0) for x in range(405)}
    selected = scan.tile_budget({"a": keys, "b": keys}, {"a": keys, "b": keys})
    assert len(set.union(*selected.values())) == 400
    assert "overflow 5" in capsys.readouterr().out


def test_parcel_first_preserves_pod_ids():
    old = {"RB-001": dict(run=[[142, 43]], area_m2=10)}
    added = dict(run=[[140, 42]], area_m2=5, origin="parcel_first")
    assert scan.assign_ids([added, *old.values()], "RB", old) == {**old, "RB-002": added}


def test_slope_tile_needs_same_steep_cell_near_public_road():
    z = np.tile(np.arange(6, dtype=float), (4, 1))
    inside = np.zeros_like(z, dtype=bool)
    inside[1, 2] = True
    area = sh.box(0, 0, 6, 4)
    roads = sh.STRtree([sh.LineString([(0, 0), (0, 4)])])

    def keys(height, metres):
        grid = (height, inside, metres, None, None, lambda xy: xy, lambda xy: xy)
        with patch.object(scan.terrain, "elevation_grid", return_value=grid):
            return scan.slope_tiles(area, roads)

    assert keys(z, 1)
    assert not keys(z * 0, 1)
    assert not keys(z * 1000, 1000)


def test_screen_whole_seam_parcel_before_dissolve():
    tiles = {(1, 1): [sh.box(0, 0, 100, 100)], (2, 1): [sh.box(90, 0, 200, 100)]}
    forest = sh.STRtree([sh.box(199.99, 0, 300, 100)])
    assert scan.clear_islands(tiles, forest, [], units=1) == ([], 1, 0)
    forest = sh.STRtree([sh.box(200, 0, 300, 100)])
    islands, count, clear = scan.clear_islands(tiles, forest, [], units=1)
    assert count == clear == 1 and islands[0][0].equals(sh.box(0, 0, 200, 100))


def test_crossing_longer_than_30m_stays_separate_even_if_mapped():
    tiles = {(1, 1): [sh.box(0, 0, 10, 10), sh.box(41, 0, 51, 10)]}
    road = sh.LineString([(0, 5), (51, 5)])
    islands, _, _ = scan.clear_islands(tiles, sh.STRtree([]), [road], units=1)
    assert len(islands) == 2


def test_parcel_first_search_uses_original_boundary_for_containment(monkeypatch):
    boundary = {"town": sh.box(0, 0, 3, 3)}
    halo = {"town": sh.box(0, 0, 1, 1)}
    crossing = sh.box(.5, .5, 2, 2)
    assert not halo["town"].covers(crossing)
    monkeypatch.setattr(scan, "road_index", lambda: None)
    with patch.object(scan, "slope_tiles", return_value=set()) as slope, \
            patch.object(scan, "island_rows", return_value=[]) as islands, \
            patch.object(scan, "snow_roads", return_value=({"town": {"snow": 0}}, {}, {})):
        scan.parcel_first(halo, {}, boundaries=boundary)
    slope.assert_called_once_with(halo["town"], None)
    assert islands.call_args.args[0]["town"].covers(crossing)


def test_limit_scan_passes_only_budget_deferred_targets(monkeypatch):
    path = ROOT / "data/snowrecon_scan_targets.json"
    codes = json.loads(path.read_bytes())["limit"]
    assert codes
    mask = {"town": scan.climate.mesh_cell(codes[0])}
    monkeypatch.setattr(sys, "argv", ["scan", "resort_belt", "--targets", str(path),
                                      "--open-kind", "limit", "--dry-run"])
    with patch.object(scan, "resolve", return_value={}), patch.object(scan, "boundaries"), \
            patch.object(scan, "search_area", return_value=(mask, [])), \
            patch.object(scan, "discover", return_value=[]) as discover, \
            patch.object(scan, "funnel", return_value=({}, [])), patch.object(scan, "publish") as publish:
        scan.main()
    assert discover.call_args.args[1].keys() == set(codes)
    publish.assert_not_called()
