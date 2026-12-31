"""Display-only road-to-summit terrain screens for SnowRecon."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import math
import os

import numpy as np
from shapely.geometry import Point, shape
from snowrecon_core import read_tile, tile_xy
from snowrecon_context import ROADS, road_geom, road_ok, to_metres
from snowrecon_dem import GSI, TERRARIUM, fetch
from snowrecon_inputs import ROUTES, cached_payload, stamped
from snowrecon_shard import encode, write_routes

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("SNOWRECON_ROUTE_CACHE", "/tmp/sr5-routes"))


def plots():
    features = json.loads((ROOT / "docs/snowrecon_plots.geojson").read_bytes())["features"]
    return {f["properties"]["id"]: shape(f["geometry"]).buffer(0) for f in features
            if f["properties"]["deck"] != "resort-belt"}


def road_record(lot, point, kind, basis, line=None):
    from shapely.ops import nearest_points
    c = lot.centroid
    area = to_metres(lot, c.y, c.x)
    road = to_metres(line if line is not None else Point(point), c.y, c.x)
    distance = area.distance(road)
    if line is not None:
        pt = nearest_points(area, road)[1]
        point = [c.x + pt.x / (111320 * math.cos(math.radians(c.y))), c.y + pt.y / 110540]
    return dict(point=point, road_class=kind, distance_m=round(distance), basis=basis)


def eligible(tags):
    return tags.get("highway") in ROADS and road_ok(tags)


def road_points(lots, *, regions=("hokkaido", "tohoku", "montana", "idaho", "oregon", "nevada"), context=None):
    """Reuse road starts, filling gaps and replacing tracks from OSM ways."""
    import shapely
    from shapely import STRtree
    from shapely.geometry import LineString
    from shapely.ops import nearest_points

    if context is None:
        context = json.loads((ROOT / "data/snowrecon_context.json").read_bytes())
    points = {}
    missing = {}
    for pid, lot in lots.items():
        row = context.get(pid, {})
        if row.get("osm_road_class") in ROADS and row.get("road_pt"):
            points[pid] = road_record(lot, row["road_pt"], row["osm_road_class"], "context", road_geom(row))
        else:
            missing[pid] = lot

    if not missing:
        return points
    import osmium

    index = STRtree([lot.envelope.buffer(0.2) for lot in missing.values()])
    ids = list(missing)
    best = {}
    for region in regions:
        path = CACHE / "osm" / f"{region}.osm.pbf"
        ways = (
            osmium.FileProcessor(path)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in ROADS]))
        )
        lines, classes = [], []
        for way in ways:
            if eligible(way.tags) and len(way.nodes) >= 2:
                classes.append(way.tags["highway"])
                lines.append(LineString([(n.lon, n.lat) for n in way.nodes]))
        if not lines:
            continue
        lines = np.asarray(lines)
        plot_idx, line_idx = index.query(lines)[::-1]
        for i in np.unique(plot_idx):
            pid = ids[i]
            lot = missing[pid]
            c = lot.centroid
            scale = np.array([111320 * math.cos(math.radians(c.y)), 110540])
            indices = line_idx[plot_idx == i]
            local = shapely.transform(
                lines[indices], lambda xy: (xy - [c.x, c.y]) * scale
            )
            area = to_metres(lot, c.y, c.x)
            distances = shapely.distance(area, local)
            j = distances.argmin()
            if distances[j] < best.get(pid, 12000):
                best[pid] = distances[j]
                pt = nearest_points(area, local[j])[1]
                point = ([c.x, c.y] + np.array([pt.x, pt.y]) / scale).tolist()
                points[pid] = road_record(lot, point, classes[indices[j]], "routes_osm")
        print(region, len(points), flush=True)
    return points


def cache_tile(key):
    z, x, y = key
    path = CACHE / f"{z}-{x}-{y}.png"
    japan = x >= 2 ** (z - 1)
    if not path.exists():
        url = (GSI if japan else TERRARIUM).format(layer="dem_png", z=z, x=x, y=y)
        path.write_bytes(fetch(url))
    return path


def tile(key):
    z, x, _ = key
    japan = x >= 2 ** (z - 1)
    return read_tile(cache_tile(key), japan)


def window(lot, start=None):
    west, south, east, north = lot.bounds
    if start:
        west, south = min(west, start[0]), min(south, start[1])
        east, north = max(east, start[0]), max(north, start[1])
    z = 14 if west > 0 else 13
    left, top = tile_xy(north, west, z)
    right, bottom = tile_xy(south, east, z)
    # At these latitudes 0.32 tile gives at least 500 m of detour space.
    return z, *(math.floor(v) for v in (left - 0.32, top - 0.32, right + 0.32, bottom + 0.32))


def prefetch(lots, starts):
    keys = set()
    for pid, lot in lots.items():
        z, a, b, c, d = window(lot, starts.get(pid))
        keys.update((z, x, y) for x in range(a, c + 1) for y in range(b, d + 1))
    print(len(keys), "tiles", flush=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(cache_tile, keys))


def grade_graph(dem, metres, limit):
    """Shared grade-limited edges for one route or many destinations."""
    from scipy.sparse import csr_matrix

    ids = np.arange(dem.size, dtype=np.int32).reshape(dem.shape)
    sources, targets, costs = [], [], []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = ids[: len(ids) - dy, max(0, -dx) : ids.shape[1] - max(0, dx)]
        b = a + dy * ids.shape[1] + dx
        step = metres * math.hypot(dx, dy)
        ok = np.abs(dem.flat[a] - dem.flat[b]) <= step * math.tan(math.radians(limit))
        sources.append(a[ok])
        targets.append(b[ok])
        costs.append(np.full(ok.sum(), step))
    graph = csr_matrix(
        (np.concatenate(costs), (np.concatenate(sources), np.concatenate(targets))),
        shape=(dem.size, dem.size),
    )
    return graph, ids


def shortest_path(dem, start, end, metres, limit):
    """Minimum horizontal distance on an eight-neighbour, grade-limited grid."""
    from scipy.sparse.csgraph import dijkstra
    graph, ids = grade_graph(dem, metres, limit)
    dist, pred = dijkstra(graph, directed=False, indices=ids[start], return_predecessors=True)
    if not np.isfinite(dist[ids[end]]):
        return None
    path = [ids[end]]
    while path[-1] != ids[start]:
        path.append(pred[path[-1]])
    return np.column_stack(np.unravel_index(path[::-1], dem.shape))


def measure(dem, start, end, metres, limit, coords):
    route = shortest_path(dem, start, end, metres, limit)
    if route is None:
        return None if not np.isfinite(dem).all() else {"feasible": False}
    steps = np.linalg.norm(np.diff(route, axis=0), axis=1) * metres
    heights = dem[tuple(route.T)]
    km = steps.sum() / 1000
    grade = np.degrees(np.arctan2(np.abs(np.diff(heights)), steps))
    return {
        "feasible": True,
        ("cat_route_km" if limit == 25 else "tracked_route_km"): round(float(km), 3),
        "max_grade": round(float(grade.max(initial=0)), 2),
        "round_trip_m_per_km": (
            round(float(max(0, heights[-1] - heights[0]) / (2 * km)), 1) if km else None
        ),
        "path": [coords(*cell) for cell in route],
    }


def calculate(lot, start):
    from shapely import contains_xy

    if start is None:
        return None
    z, a, b, c, d = window(lot, start)
    grid = np.block([[tile((z, x, y)) for x in range(a, c + 1)] for y in range(b, d + 1)])
    n = 256 * 2**z
    lon = (a * 256 + np.arange(grid.shape[1]) + 0.5) * 360 / n - 180
    lat = np.degrees(
        np.arctan(np.sinh(np.pi * (1 - 2 * (b * 256 + np.arange(len(grid)) + 0.5) / n)))
    )
    inside = contains_xy(lot, lon[None, :], lat[:, None])
    if not inside.any() or not np.isfinite(grid[inside]).all():
        return None
    summit = np.unravel_index(np.where(inside, grid, -np.inf).argmax(), grid.shape)
    road = (np.abs(lat - start[1]).argmin(), np.abs(lon - start[0]).argmin())
    if not np.isfinite(grid[road]):
        return None
    metres = 40075016.686 * math.cos(math.radians(lot.centroid.y)) / n
    pad = math.ceil(500 / metres)
    y, x = np.minimum(road, summit) - pad
    y, x = max(0, y), max(0, x)
    bottom, right = np.maximum(road, summit) + pad + 1
    dem = grid[y:bottom, x:right]

    def coords(i, j):
        return [round(float(lon[x + j]), 6), round(float(lat[y + i]), 6)]

    return {
        vehicle: measure(
            dem, (road[0] - y, road[1] - x), (summit[0] - y, summit[1] - x), metres, limit, coords
        )
        for vehicle, limit in (("cat", 25), ("tracked", 15))
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--roads-only", action="store_true", help="keep current vehicle metrics and paths")
    args = parser.parse_args()
    lots = plots()
    if args.roads_only:
        rows = cached_payload(ROUTES)
        if rows.keys() != lots.keys():
            raise ValueError("route inventory differs from outlines")
    roads = road_points(lots)
    if not args.roads_only:
        starts = {pid: road["point"] for pid, road in roads.items()}
        prefetch(lots, starts)
        rows = {pid: calculate(lot, starts.get(pid)) for pid, lot in lots.items()}
    for pid, row in rows.items():
        if row is None:
            rows[pid] = row = dict(cat=None, tracked=None)
        row["road"] = roads.get(pid, {"reason": "no_eligible_road"})
    if args.roads_only:
        (ROOT / ROUTES).write_bytes(encode(stamped(ROUTES, rows)))
    else:
        write_routes(ROOT / "docs", rows)


if __name__ == "__main__":
    main()
