"""Ravalli west-side desk screen. Run with an external cache directory argument."""

import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from datetime import date, timedelta
from statistics import mean, median
import fiona
import numpy as np
from pyproj import Transformer
import rasterio
from rasterio.features import geometry_mask
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
from scipy import ndimage
import shapely as sh
from shapely.geometry import shape
from shapely.ops import transform

MT = "https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/Montana_Cadastral_Framework/FeatureServer/"
AWS = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/"
ROADS = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_30081_roads.zip"
BOX = "-114.45,45.7,-114.0,46.68"


def fetch(name, url, retries=3):
    path = CACHE / name
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "--retry", "3", "-m", "240", url, "-o", tmp], check=True)
        if not name.endswith((".zip", ".tif")):
            data = json.loads(tmp.read_bytes())
            if isinstance(data, dict) and "error" in data:
                if data["error"]["code"] == 429 and retries:
                    time.sleep(61)
                    return fetch(name, url, retries - 1)
                raise ValueError(data["error"])
        tmp.replace(path)
    return path


def layer(key, service, where, fields):
    for offset in range(0, 100000, 500):
        params = dict(
            geometry=BOX,
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            where=where,
            outFields=fields,
            f="geojson",
            orderByFields="OBJECTID",
            resultRecordCount=500,
            resultOffset=offset,
        )
        page = json.loads(fetch(f"{key}-{offset}", service + "/query?" + urlencode(params)).read_bytes())
        yield from page["features"]
        if not page.get("properties", {}).get("exceededTransferLimit") and len(page["features"]) < 500:
            return


def cadastral():
    return list(
        layer("mt", MT + "1", "CountyName='Ravalli' AND GISAcres>=10", "PARCELID,GISAcres,PropType")
    )


def public():
    return list(layer("public", MT + "2", "1=1", "OBJECTID"))


def forest():
    return list(layer("forest", MT + "2", "OWNER='US Forest Service'", "OBJECTID"))


def wilderness():
    service = (
        "https://services1.arcgis.com/ERdCHt0sNM6dENSD/arcgis/rest/services/"
        "Wilderness_Areas_in_the_United_States/FeatureServer/0"
    )
    params = dict(where="NAME LIKE 'Selway%'", outFields="NAME", f="geojson", outSR=4326)
    features = json.loads(fetch("selway", service + "/query?" + urlencode(params)).read_bytes())[
        "features"
    ]
    return [ft for ft in features if ft["properties"]["NAME"] == "Selway-Bitterroot Wilderness"]


UTM = 32611
forward = Transformer.from_crs(4326, UTM, always_xy=True).transform
inverse = Transformer.from_crs(UTM, 4326, always_xy=True).transform
STATIONS = ("USS0014C05S", "USS0014C12S", "USS0014C13S", "USS0014D02S")


def snow():
    meta = fetch("ghcn", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt")
    sites = {}
    for line in meta.read_text().splitlines():
        key = line[:11]
        if key not in STATIONS:
            continue
        dly = fetch(key + ".dly", "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/" + key + ".dly")
        depth = {}
        for row in dly.read_text().splitlines():
            if row[17:21] != "SNWD":
                continue
            for i in range(31):
                cell = row[21 + i * 8 : 29 + i * 8]
                if cell[6] == " " and int(cell[:5]) >= 0:
                    depth[date(int(row[11:15]), int(row[15:17]), i + 1)] = int(cell[:5]) / 10
        gaps, means = [], []
        for y in range(2017, 2027):
            days = [date(y - 1, 12, 1) + timedelta(days=i) for i in range(121)]
            values = [depth[d] for d in days if d in depth]
            if len(values) < 110:
                continue
            means.append(median(values))
            storms = [
                i
                for i in range(1, 121)
                if days[i] in depth
                and days[i - 1] in depth
                and depth[days[i]] - depth[days[i - 1]] >= 10
            ]
            starts = [i for j, i in enumerate(storms) if not j or i > storms[j - 1] + 1]
            gaps.extend(np.diff(starts).tolist())
        sites[key] = dict(
            lat=float(line[12:20]),
            lon=float(line[21:30]),
            elev=float(line[31:37]),
            winters=len(means),
            depth=round(median(means), 1),
            storm=round(mean(gaps), 1),
        )
    assert set(sites) == set(STATIONS)
    return sites


def dem():
    tiles = []
    for n in (46, 47):
        tile = f"n{n}w115"
        tiles.append(fetch(f"{n}.tif", AWS + tile + "/USGS_13_" + tile + ".tif"))
    arr, affine = merge(tiles, bounds=(-114.5, 45.65, -114, 46.7))
    z, grid = reproject(
        arr[0],
        src_transform=affine,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=UTM,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return z.squeeze(), grid


def projected(ft):
    return transform(forward, shape(ft["geometry"])).buffer(0)


def distance(tree, g):
    return g.distance(tree.geometries[tree.nearest(g)])


def inventory():
    path = fetch("roads.zip", ROADS)
    with fiona.open("zip://" + str(path.resolve())) as src:
        roads = [x for x in src if x.properties["MTFCC"] in ("S1100", "S1200", "S1400")]
    highway = sh.union_all(
        [shape(x.geometry) for x in roads if "Hwy 93" in (x.properties["FULLNAME"] or "")]
    )
    roads = sh.STRtree([transform(forward, shape(x.geometry)) for x in roads])
    lands = [sh.STRtree([projected(x) for x in fn()]) for fn in (public, forest, wilderness)]
    lots, context = {}, []
    for ft in cadastral():
        p = ft["properties"]
        g = projected(ft)
        context.append(g)
        if p["PropType"] not in ("Vacant Land", "Improved Property") or p["GISAcres"] < 40:
            continue
        x, y = inverse(*g.centroid.coords[0])
        if not (-114.45 <= x < -114 and 45.7 <= y <= 46.68):
            continue
        cross = highway.intersection(sh.LineString([(-115, y), (-113, y)]))
        if cross.is_empty or x >= cross.bounds[0] or g.geom_type != "Polygon":
            continue
        if any(g.intersection(lands[0].geometries[j]).area > 1 for j in lands[0].query(g)):
            continue
        pid = p["PARCELID"]
        assert pid and pid not in lots
        lots[pid] = g
    return lots, context, roads, lands


def candidates(lots):
    ids = sorted(lots)
    tree = sh.STRtree([lots[i] for i in ids])
    for i, pid in enumerate(ids):
        g = lots[pid]
        yield (pid,), g
        for j in sorted(tree.query(g)):
            if j <= i:
                continue
            h = lots[ids[j]]
            if g.boundary.intersection(h.boundary).length >= 30 and g.touches(h):
                yield (pid, ids[j]), g.union(h)


def terrain(g, raster):
    dem_z, grid = raster
    left, bottom, right, top = g.bounds
    a, b = ~grid * (left, top)
    c, d = ~grid * (right, bottom)
    x, y = int(a) - 2, int(b) - 2
    if min(x, y) < 0 or c + 3 >= dem_z.shape[1] or d + 3 >= dem_z.shape[0]:
        return
    z = dem_z[y : int(d) + 3, x : int(c) + 3]
    mask = geometry_mask([g], z.shape, grid * rasterio.Affine.translation(x, y), invert=True)
    dy, dx = np.gradient(z, 10)
    slope = np.degrees(np.arctan(np.hypot(dx, dy)))
    if not mask.any() or not np.isfinite(slope[mask]).all():
        return
    low, high = float(z[mask].min()), float(z[mask].max())
    mid = mask & (slope >= 15) & (slope <= 25)
    ski = mask & (slope >= 15) & (slope <= 35)
    steep = mask & (slope > 35)
    sustained = np.logical_or.reduce(
        [
            ndimage.binary_opening(steep, structure=k)
            for k in (np.ones((1, 11)), np.ones((11, 1)), np.eye(9), np.fliplr(np.eye(9)))
        ]
    )

    def pct(m):
        return round(float(m.sum() / mask.sum() * 100), 2)

    days = ski.sum() * 100 * 0.5 / (12 * 6 * 8 * max(10, (high - low) / np.tan(np.radians(22))))
    metrics = dict(
        low=round(low, 1),
        high=round(high, 1),
        drop=round(high - low, 1),
        intermediate=pct(mid),
        steep=pct(steep),
        sustained=pct(sustained),
        north=pct(ski & (dy >= abs(dx))),
        capacity_days=round(float(days), 2),
    )
    return metrics, z, mask, mid, slope


def routes(z, mask, mid, slope):
    # Connected, strictly downhill 15–25 degree terrain. Propagate each
    # upstream starting elevation only to lower neighbors.
    start = np.where(mid, z, -np.inf)
    while True:
        higher = start.copy()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            src = np.roll(start, (dr, dc), (0, 1))
            valid = mid & (np.roll(z, (dr, dc), (0, 1)) > z)
            np.maximum(higher, src, out=higher, where=valid)
        if np.array_equal(start, higher):
            break
        start = higher
    ret = round(float(np.max(start - z)), 1) if mid.any() else 0
    # Direct in-parcel fall-line samples between lower and upper deciles.
    lo, hi = z[mask].min(), z[mask].max()
    lower = np.argwhere(mask & (z <= lo + 0.1 * (hi - lo)))
    upper = np.argwhere(mask & (z >= hi - 0.1 * (hi - lo)))

    def sample(points):
        return points[np.linspace(0, len(points) - 1, min(16, len(points)), dtype=int)]

    base, summit = sample(lower), sample(upper)
    a, b = np.repeat(base, len(summit), axis=0), np.tile(summit, (len(base), 1))
    length = np.linalg.norm(b - a, axis=1) * 10
    n = int(length.max() / 5) + 2
    coords = np.linspace(a, b, n).transpose(2, 1, 0)
    inside = ndimage.map_coordinates(mask, coords, order=0).all(axis=1)
    profile = ndimage.map_coordinates(z, coords, order=1)
    gain = profile[:, -1] - profile[:, 0]
    step = np.diff(profile, axis=1) * (n - 1) / length[:, None]

    def feasible(max_grade, min_grade):
        return (
            inside
            & (step.max(axis=1) <= np.tan(np.radians(max_grade)))
            & (step.min(axis=1) >= np.tan(np.radians(min_grade)))
        )

    cat = feasible(20, -5) & (ndimage.map_coordinates(slope, coords, order=1).max(axis=1) <= 30)
    lift = feasible(30, -2)
    efficiency = float((gain[cat] * 500 / length[cat]).max()) if cat.any() else None
    return dict(
        return_m=ret,
        cat=bool(cat.any()),
        tbar=bool(lift.any()),
        round_trip=round(efficiency, 1) if efficiency is not None else None,
    )


def screen():
    sites = snow()
    floor = min(s["elev"] for s in sites.values() if s["depth"] >= 50)
    lots, context, roads, lands = inventory()
    raster = dem()
    rows = []
    counts = dict(singles=0, pairs=0, missing_dem=0)
    for ids, g in candidates(lots):
        counts["singles" if len(ids) == 1 else "pairs"] += 1
        t = terrain(g, raster)
        if not t:
            counts["missing_dem"] += 1
            continue
        r = t[0]
        if r["drop"] < 150:
            continue
        x, y = g.centroid.coords[0]
        lon, lat = inverse(x, y)
        key = min(
            sites, key=lambda k: sh.Point(forward(sites[k]["lon"], sites[k]["lat"])).distance(g.centroid)
        )
        r.update(
            ids=ids,
            lat=round(lat, 6),
            lon=round(lon, 6),
            m2=round(g.area),
            road=round(distance(roads, g), 1),
            site=key,
            storm=sites[key]["storm"],
            public=round(distance(lands[0], g), 1),
            usfs=round(distance(lands[1], g), 1),
            wilderness=round(distance(lands[2], g), 1),
            **routes(*t[1:]),
        )
        r["gates"] = dict(
            floor=r["low"] >= floor,
            road=r["road"] <= 1000,
            steep=r["sustained"] == 0,
            intermediate=r["return_m"] >= 150,
            capacity=r["capacity_days"] >= 3,
            transport=r["cat"] or r["tbar"],
        )
        rows.append(r)
    print(len(lots), len(rows), sum(len(r["ids"]) == 1 for r in rows), flush=True)
    return rows, sites, floor, lots, context, counts


def small():
    return list(layer("small", MT + "1", "CountyName='Ravalli' AND GISAcres<10", "OBJECTID"))


def rank(r):
    return (
        not all(r["gates"].values()),
        r["road"] > 100,
        not r["gates"]["steep"],
        not r["gates"]["intermediate"],
        not r["gates"]["transport"],
        r["usfs"] > 1,
        -r["capacity_days"],
        -r["return_m"],
        r["ids"],
    )


def geo(g):
    return json.loads(sh.to_geojson(sh.set_precision(transform(inverse, g), 1e-7)))


def publish(rows, sites, floor, lots, context, counts):
    folder = Path(__file__).resolve().parents[1] / "docs" / "bitterroot"
    folder.mkdir(exist_ok=True)
    tree = sh.STRtree(context + [projected(x) for x in small()])
    rows.sort(key=rank)
    outputs = [folder / ("BR-" + "-".join(r["ids"]) + ".json") for r in rows]
    for stale in set(folder.glob("BR-*.json")).difference(outputs):
        stale.unlink()
    for r, out in zip(rows, outputs):
        g = sh.union_all([lots[i] for i in r["ids"]])
        clip = g.envelope.buffer(750)
        lines = [tree.geometries[j].boundary.intersection(clip) for j in sorted(tree.query(clip))]
        lines = sh.union_all(lines)
        edges = sh.MultiLineString(
            [l for l in sh.get_parts(lines) if l.geom_type == "LineString" and l.length > 0.1]
        )
        out.write_text(json.dumps(dict(plot=geo(g), lines=geo(edges)), separators=(",", ":")))
    summary = dict(rows=rows, sites=sites, floor=floor, counts=counts)
    (folder / "index.json").write_text(json.dumps(summary, separators=(",", ":")) + "\n")
    print(counts, "all gates passed", sum(all(r["gates"].values()) for r in rows))


if __name__ == "__main__":
    CACHE = Path(sys.argv[1]).resolve()
    CACHE.mkdir(exist_ok=True, parents=True)
    publish(*screen())
