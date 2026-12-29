"""Bitterroot diagnostic only. Run with a new scratch directory and the #199 source cache."""

import json, sys, math, shutil, time
from heapq import heappop, heappush
from pathlib import Path
import fiona, requests, rasterio
import numpy as np
import shapely as sh
from shapely.ops import transform, nearest_points
from affine import Affine
from scipy import ndimage as nd
import snowrecon_bitterroot_evidence as ev
from snowrecon_public_contact import public_contact
from snowrecon_terrain import segment_return, SUSTAINED_M

br, us = ev.br, ev.us
ROOT = ev.ROOT
OUT = ROOT / "evidence/base_usfs_2.json"
IMAGE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"
PRIORITY = [
    "BR-" + s
    for s in "13136604101030000 13146721101410000 13146709101190000 13146733101270000 13146709101240000".split()
]


def read(p):
    return json.loads(p.read_bytes())


def save(p, d):
    p.write_text(json.dumps(d, allow_nan=False, separators=(",", ":")) + "\n")


def guard(extra=0):
    free = min(shutil.disk_usage(p).free for p in (work, ROOT))
    size = sum(f.stat().st_size for f in work.iterdir() if f.is_file())
    if free - extra < 5 * 2**30 or size + extra > 1.5 * 2**30:
        raise RuntimeError("Disk guard")
    f = work / "disk"
    log = read(f) if f.exists() else dict(before=free, peak=0)
    save(f, dict(log, after=free, peak=max(size, log["peak"])))


def plots():
    ids = dict.fromkeys(PRIORITY + [r["id"] for r in read(ROOT / "evidence/base_usfs.json")["rows"]])
    return {i: br.projected({"geometry": read(ROOT / (i + ".json"))["plot"]}) for i in ids}


def fetch(url, params):
    for retry in range(3):
        try:
            guard(70000000)
            r = requests.get(url, params=params, timeout=100)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if retry == 2:
                raise
            time.sleep(2)


def acquire():
    guard()
    bounds = "-114.32,46.16,-114.11,46.51"
    if not (work / "tnm").exists():
        save(
            work / "tnm",
            fetch(
                TNM,
                dict(
                    bbox=bounds,
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                    outputFormat="JSON",
                ),
            ).json(),
        )
    if not (work / "catalog").exists():
        save(
            work / "catalog",
            fetch(
                IMAGE + "/query",
                dict(
                    geometry=bounds,
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    where="Category=1 AND title LIKE 'USGS 1 Meter%'",
                    outFields="Name,title,URL,DEM_Type",
                    outSR=32611,
                    returnGeometry="true",
                    f="json",
                ),
            ).json(),
        )
    allowed = {r["downloadURL"] for r in read(work / "tnm")["items"]}
    catalog = read(work / "catalog")
    tiles = {}
    for f in catalog["features"]:
        a = f["attributes"]
        if a["DEM_Type"] == 1 and a["URL"] in allowed:
            tiles[a["OBJECTID"]] = (sh.Polygon(f["geometry"]["rings"][0]).buffer(0), a["URL"])
    groups = {}
    for key, g in plots().items():
        y = br.inverse(*g.centroid.coords[0])[1]
        group = next(t for t in (230, 260, 290, 360, 450) if abs(y - 46 - t / 1000) < 0.012)
        groups.setdefault(group, {})[key] = g
    windows = []
    for group, gs in groups.items():
        a, b, c, d = sh.total_bounds(list(gs.values()))
        x, y, X, Y = (
            np.array(
                [
                    np.floor((a - 3030) / 3),
                    np.floor((b - 3030) / 3),
                    np.ceil((c + 3030) / 3),
                    np.ceil((d + 3030) / 3),
                ],
                int,
            )
            * 3
        )
        box = sh.box(x, y, X, Y)
        ids = sorted(i for i, (p, url) in tiles.items() if p.intersects(box))
        print(
            group,
            ids,
            sh.union_all([tiles[i][0] for i in ids]).intersection(box).area / box.area,
            flush=True,
        )
        if not ids:
            raise ValueError("No lidar")
        w, h = (X - x) // 3, (Y - y) // 3
        params = dict(
            f="image",
            bbox=f"{x},{y},{X},{Y}",
            bboxSR=32611,
            imageSR=32611,
            size=f"{w},{h}",
            pixelType="F32",
            format="tiff",
            interpolation="RSP_BilinearInterpolation",
            mosaicRule=json.dumps(dict(mosaicMethod="esriMosaicLockRaster", lockRasterIds=ids)),
        )
        path = work / f"{group}.tif"
        if not path.exists():
            path.write_bytes(fetch(IMAGE + "/exportImage", params).content)
        with rasterio.open(path) as ds:
            if (
                ds.crs.to_epsg() != 32611
                or ds.shape != (h, w)
                or not ds.transform.almost_equals(Affine(3, 0, x, 0, -3, Y))
            ):
                raise ValueError("Grid")
            z = ds.read(1, masked=True).filled(np.nan)
            for k, g in gs.items():
                vals = z[ev.pixels([g.buffer(3010)], z.shape, ds.transform)]
                print(k, np.nanmin(vals), np.nanmax(vals), np.count_nonzero(~np.isfinite(vals)), flush=True)
        windows.append(
            dict(
                group=group,
                keys=list(gs),
                tiles={i: tiles[i][1] for i in ids},
                params=params,
                sha256=us.file_digest(path),
            )
        )
        guard()
    save(work / "windows", windows)


TRIBAL = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/AIANNHA/MapServer"


def exclusions():
    path = work / "tribal"
    if not path.exists():
        checks = {}
        for layer in (1, 2, 3, 4, 10):
            q = dict(
                geometry="-114.32,46.16,-114.11,46.51",
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnCountOnly="true",
                f="json",
            )
            checks[str(layer)] = fetch(TRIBAL + f"/{layer}/query", q).json()["count"]
        save(path, dict(url=TRIBAL, query=q, counts=checks))
    check = read(path)
    if any(check["counts"].values()):
        raise ValueError("Tribal overlap, stop pending geometry review")
    return check


STEP = 3
DIRS = [(dy, dx, STEP * math.hypot(dy, dx)) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]


def shortest(z, mask, seeds, low, high, ascending=True):
    """Multi-source Dijkstra. Walk uphill for a downhill return, with no corner cutting."""
    dist = {s: 0.0 for s in seeds}
    parent = {}
    todo = []
    for s in dist:
        heappush(todo, (0.0, s))
    lo, hi = map(lambda a: math.tan(math.radians(a)), (low, high))
    while todo:
        cost, p = heappop(todo)
        if cost != dist[p]:
            continue
        y, x = p
        for dy, dx, length in DIRS:
            j, i = y + dy, x + dx
            if not (0 <= j < z.shape[0] and 0 <= i < z.shape[1] and mask[j, i]):
                continue
            if dx and dy and not (mask[y, i] and mask[j, x]):
                continue
            new = cost + length
            if new >= dist.get((j, i), math.inf):
                continue
            grade = (float(z[j, i]) - float(z[y, x])) / length
            if lo <= (grade if ascending else abs(grade)) <= hi:
                parent[j, i] = p
                dist[j, i] = new
                heappush(todo, (new, (j, i)))
    return dist, parent


def trace(start, parent):
    line = [start]
    while line[-1] in parent:
        line.append(parent[line[-1]])
    return line


def xy(grid, p):
    return grid * (int(p[1]) + 0.5, int(p[0]) + 0.5)


def polyline(z, grid, path, tail=None):
    points = [xy(grid, p) for p in path]
    heights = [float(z[p]) for p in path]
    if tail is not None and math.dist(points[-1], tail) > 1e-7:
        points.append(tail)
        x, y = (~grid) * tail
        heights.append(float(nd.map_coordinates(z, [[y - 0.5], [x - 0.5]], order=1)[0]))
    if len(points) < 2:
        return None
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    grades = np.degrees(np.arctan(np.abs(np.diff(heights)) / lengths))
    return dict(
        length_m=float(lengths.sum()),
        vertical_m=heights[0] - heights[-1],
        min_deg=float(grades.min()),
        max_deg=float(grades.max()),
        line=[br.inverse(*p) for p in points],
    )


def best_return(z, allowed, edge, grid, floor):
    seeds = list(zip(*np.where(allowed & edge)))
    distances, prev = shortest(z, allowed, seeds, 15, 25)
    roots = {}

    def root(p):
        if p not in roots:
            path = trace(p, prev)
            for pt in path:
                roots[pt] = path[-1]
        return roots[p]

    def rank(p):
        drop = float(z[p]) - float(z[root(p)])
        return (z[p] >= floor and drop >= us.CFG["minimum_return_m"], drop, -distances[p])

    if not prev:
        return None, None
    best = max(prev, key=rank)
    path = trace(best, prev)
    return dict(**polyline(z, grid, path), start_m=float(z[best]), end_m=float(z[path[-1]])), path[-1]


def private_road(z, grid, private, base, roads):
    if not base.any() or roads.is_empty:
        return None
    ends = list(zip(*np.where(private & ev.pixels([roads], z.shape, grid, True))))
    if not ends:
        return None
    # Each target must be on the actual road, not just a nearby road pixel.
    targets = {}
    for end in ends:
        point = sh.Point(xy(grid, end))
        q = nearest_points(point, roads)[1]
        tail = q.coords[0]
        if point.distance(q) > STEP / math.sqrt(2) + 1e-7:
            continue
        leg = polyline(z, grid, [end], tail)
        if leg and leg["max_deg"] > 25:
            continue
        targets[end] = tail
    dist, prev = shortest(z, private, targets, 0, 25, False)
    starts = [p for p in zip(*np.where(base & private)) if p in dist]
    if not starts:
        return None
    path = trace(min(starts, key=dist.get), prev)
    return polyline(z, grid, path, targets[path[-1]])


def verdict(ret, road, vertical, steep, days, h):
    if (
        not ret
        or ret["vertical_m"] < us.CFG["minimum_return_m"]
        or ret["start_m"] < h
        or vertical < us.CFG["minimum_vertical_m"]
    ):
        return "not confirmed"
    if not road or steep >= SUSTAINED_M or days is None or days < us.CFG["capacity_target_days"]:
        return "weakened"
    return "confirmed"


def road_tree(path):
    with fiona.open("zip://" + str(path.resolve())) as ds:
        return sh.STRtree(
            [
                transform(br.forward, sh.geometry.shape(f.geometry))
                for f in ds
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            ]
        )


def analyse(k, g, z, grid, fee, wild, roads, old):
    area = g.buffer(3000, quad_segs=64)
    zone = ev.pixels([area], z.shape, grid)
    public = ev.eligible(fee, wild, [], z.shape, grid) & zone
    # Raster-centre allocation follows #199. Disallow conflicting fee land on road routes.
    parcel = ev.pixels([g], z.shape, grid)
    public &= ~parcel
    private = parcel & ~ev.pixels(fee + wild, z.shape, grid, True)
    if not np.isfinite(z[nd.binary_dilation(zone)]).all():
        raise ValueError("Incomplete terrain")
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, STEP))))
    steep, _ = ev.steep_runs(z, public & (slope > 35), STEP)
    mid = public & (slope >= 15) & (slope <= 25)
    edge = public & nd.binary_dilation(parcel)
    east = old["east_100"]["floor_m"]
    pixel_return, pixel_snow = ev.returns(z, mid, edge, east)
    ret, end = best_return(z, mid, edge, grid, east)
    # Never replace a missing link to the selected return by a different contact.
    contact = edge.copy()
    if end is not None:
        contact[:] = False
        contact[end] = True
    # Keep the transfer separate. Search up to two grid steps for a private
    # centre after excluding every pixel touched by federal land.
    base = private & nd.binary_dilation(contact, iterations=2)
    lines = sh.union_all(roads.geometries[roads.query(g, predicate="intersects")]).intersection(g)
    road = private_road(z, grid, private, base, lines)
    gap = None
    if road:
        line = transform(br.forward, sh.LineString(road["line"]))
        if not g.covers(line) or any(line.intersects(p) for p in fee + wild):
            road = None
        elif end is not None:
            gap = math.dist(xy(grid, end), line.coords[0])
    ski = public & (slope >= 15) & (slope <= 35)
    reach = np.zeros(z.shape, bool)
    if end is not None:
        dist, _ = shortest(z, ski, [end], 15, 35)
        reach[tuple(np.array(list(dist)).T)] = True
    reachable = reach & (z >= east)
    acres = float(reachable.sum() * STEP**2 / us.ACRE)
    heights = z[reachable]
    span = float(heights.max()) - max(east, float(z[end])) if heights.size else 0.0
    days = us.capacity(acres, span, us.CFG["active"])["days_without_refill"]
    columns = {}
    for name, label in [
        ("R0", "unverified"),
        ("R1", "shadow"),
        ("R2", "shadow"),
        ("east_100", "diagnostic"),
    ]:
        fit = old[name] if name == "east_100" else old["floor_evidence"][name]
        metrics = us.above_floor((z, public, slope, STEP**2), fit)
        columns[name] = dict(label=label, **fit, **metrics)
    if columns["R0"]["floor_m"] is not None:
        raise ValueError("Revisit R0")
    ext = columns["east_100"]
    w = rasterio.features.geometry_window(SimpleGrid(grid, z), [g], pad_x=12, pad_y=12)
    sl = w.toslices()
    localgrid = rasterio.windows.transform(w, grid)
    evidence = {}
    private_ret = segment_return(z[sl], parcel[sl], STEP, local=g, dst=localgrid, evidence=evidence)
    private_line = None
    if "path" in evidence:
        coords = (evidence["path"][:, ::-1] + 0.5) * [localgrid.a, localgrid.e] + [localgrid.c, localgrid.f]
        heights = nd.map_coordinates(z[sl], evidence["path"].T, output=float, order=1)
        grades = np.degrees(np.arctan(-np.diff(heights) / 30))
        private_line = dict(
            length_m=30 * (len(coords) - 1),
            vertical_m=private_ret,
            min_deg=float(grades.min()),
            max_deg=float(grades.max()),
            line=[br.inverse(*pt) for pt in coords],
        )
    return dict(
        id=k,
        dem="1m",
        grid_m=STEP,
        diagnostic=True,
        passed=False,
        tier="base-usfs",
        floors=columns,
        contact_m=public_contact(g, sh.STRtree(fee)),
        wilderness_m=min(g.distance(p) for p in wild),
        osv_status="unknown",
        public_return=ret,
        private_return_m=private_ret,
        private_road=road,
        transfer_gap_m=gap,
        road_distance_m=g.distance(roads.geometries[roads.nearest(g)]),
        private_return=private_line,
        pixel_return_m=pixel_return,
        pixel_return_from_above_m=pixel_snow,
        road_status=(
            "private leg only"
            if road
            else (
                "no mapped road inside parcel"
                if lines.is_empty
                else "no verified private link from selected contact"
            )
        ),
        prior_return_m=old["base_usfs"]["public_return_m"],
        road_origin="selected return" if ret else "independent boundary check",
        public_vert_above_floor_m=ext["vert_above_floor_m"],
        public_ski_ac=ext["ski_ac_above_floor"],
        steep_run_m=float(steep),
        prior_steep_run_m=old["base_usfs"]["public_steep_max_run_m"],
        reachable_public_ac=acres,
        reachable_vertical_m=span,
        days_without_refill=days,
        verdict=verdict(
            ret,
            road if gap is not None and gap <= STEP + 1e-6 else None,
            ext["vert_above_floor_m"],
            steep,
            days,
            east,
        ),
    )


class SimpleGrid:
    def __init__(self, grid, z):
        self.transform = grid
        self.height, self.width = z.shape


def build(cache, roadfile):
    guard()
    br.CACHE = cache
    original = read(ROOT / "evidence/index.json")
    earlier = read(ROOT / "evidence/base_usfs.json")
    roads = road_tree(roadfile)
    tribal = exclusions()
    if us.file_digest(cache / "selway") != original["sha256"]["selway"]:
        raise ValueError("Wilderness hash")
    wild = [br.projected(f) for f in br.wilderness()]
    fee = ev.fee_land()
    gs = plots()
    rows = {}
    windows = read(work / "windows")
    for win in windows:
        path = work / f"{win['group']}.tif"
        if us.file_digest(path) != win["sha256"]:
            raise ValueError("DEM hash")
        with rasterio.open(path) as ds:
            z = ds.read(1, masked=True).filled(np.nan)
            grid = ds.transform
            clip = sh.box(*ds.bounds).buffer(100)
            local = [sh.clip_by_rect(p, *clip.bounds).buffer(0) for p in fee]
            local = [p for p in local if not p.is_empty]
            for k in win["keys"]:
                guard()
                r = analyse(k, gs[k], z, grid, local, wild, roads, original["cards"][k])
                r.update(
                    sha256=win["sha256"],
                    source_group=win["group"],
                    original_12=any(a["id"] == k for a in earlier["rows"]),
                )
                print(
                    k,
                    r["verdict"],
                    (r["public_return"] or {}).get("vertical_m"),
                    (r["private_road"] or {}).get("length_m"),
                    r["reachable_public_ac"],
                    flush=True,
                )
                rows[k] = r
                save(work / "progress", rows)
    guard()
    save(
        OUT,
        dict(
            diagnostic=True,
            passes=0,
            cards={k: rows[k] for k in gs},
            sources=dict(
                tnm=TNM,
                server=IMAGE,
                windows=windows,
                roads=dict(url=br.ROADS, sha256=us.file_digest(roadfile)),
                fee=dict(url=ev.PAD, sha256=original["sha256"]["PADUS4_0_State_MT_GDB.zip"]),
                wilderness=dict(
                    url="https://services1.arcgis.com/ERdCHt0sNM6dENSD/arcgis/rest/services/Wilderness_Areas_in_the_United_States/FeatureServer/0",
                    sha256=original["sha256"]["selway"],
                ),
                tribal=tribal,
                osv=earlier["checks"],
                floors=us.file_digest(ROOT / "evidence/index.json"),
            ),
            disk_bytes=read(work / "disk"),
        ),
    )


if __name__ == "__main__":
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    if sys.argv[2] == "acquire":
        acquire()
    elif sys.argv[2] == "build":
        build(Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        raise ValueError("Use acquire or build")
