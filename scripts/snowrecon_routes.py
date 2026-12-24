"""Display-only road-to-summit terrain screens for SnowRecon."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import math
import os

import numpy as np
from PIL import Image
from shapely.geometry import shape
from snowrecon_aerial import tile_xy
from snowrecon_context import ROADS, road_ok, to_metres

try:
    from snowrecon_dem import GSI, TERRARIUM, decode_gsi, decode_terrarium, fetch
except ModuleNotFoundError:  # Before the shared terrain helper lands.
    from snowrecon_slope import GSI, TERRARIUM, decode_gsi, decode_terrarium, fetch

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("SNOWRECON_ROUTE_CACHE", "/tmp/sr5-routes"))


def plots():
    features = json.loads((ROOT / "docs/snowrecon_plots.geojson").read_bytes())["features"]
    return {f["properties"]["id"]: shape(f["geometry"]).buffer(0) for f in features}


def road_points(lots):
    """Reuse road starts, filling gaps and replacing tracks from OSM ways."""
    import osmium
    import shapely
    from shapely import STRtree
    from shapely.geometry import LineString
    from shapely.ops import nearest_points

    context = json.loads((ROOT / "data/snowrecon_context.json").read_bytes())
    points = {}
    missing = {}
    for pid, lot in lots.items():
        row = context.get(pid, {})
        if row.get("osm_road_class") in ROADS and row.get("road_pt"):
            points[pid] = row["road_pt"]
        else:
            missing[pid] = lot

    index = STRtree([lot.envelope.buffer(0.2) for lot in missing.values()])
    ids = list(missing)
    best = {}
    for region in ("hokkaido", "tohoku", "montana", "idaho", "oregon", "nevada"):
        path = CACHE / "osm" / f"{region}.osm.pbf"
        ways = (
            osmium.FileProcessor(path)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in ROADS]))
        )
        lines = []
        for way in ways:
            if road_ok(way.tags) and len(way.nodes) >= 2:
                lines.append(LineString([(n.lon, n.lat) for n in way.nodes]))
        lines = np.asarray(lines)
        plot_idx, line_idx = index.query(lines)[::-1]
        for i in np.unique(plot_idx):
            pid = ids[i]
            lot = missing[pid]
            c = lot.centroid
            scale = np.array([111320 * math.cos(math.radians(c.y)), 110540])
            local = shapely.transform(
                lines[line_idx[plot_idx == i]], lambda xy: (xy - [c.x, c.y]) * scale
            )
            edge = to_metres(lot.boundary, c.y, c.x)
            distances = shapely.distance(edge, local)
            j = distances.argmin()
            if distances[j] < best.get(pid, 12000):
                best[pid] = distances[j]
                pt = nearest_points(edge, local[j])[1]
                points[pid] = ([c.x, c.y] + np.array([pt.x, pt.y]) / scale).tolist()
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
    with Image.open(cache_tile(key)) as im:
        return (decode_gsi if japan else decode_terrarium)(np.asarray(im.convert("RGB")))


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


def shortest_path(dem, start, end, metres, limit):
    """Minimum horizontal distance on an eight-neighbour, grade-limited grid."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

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
    lots = plots()
    starts = road_points(lots)
    prefetch(lots, starts)
    rows = {pid: calculate(lot, starts.get(pid)) for pid, lot in lots.items()}
    (ROOT / "docs/snowrecon_routes.json").write_text(
        json.dumps(rows, allow_nan=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    main()
