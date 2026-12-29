"""SW Montana mining-district windows. Run python scripts/snowrecon_swmt.py from root."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time

import fiona
import numpy as np
from pyproj import Transformer
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
import requests
from scipy import ndimage
import shapely as sh
from shapely.ops import transform

from snowrecon_bitterroot import AWS, MT
import snowrecon_inholdings as west
import snowrecon_us_gates as us

CACHE = Path.home() / ".cache/snowrecon/us"
OUT = west.DOCS / "snowrecon_us/swmt"
# Search windows, not plot coordinates. Centers (lat, lon), +/- .08 and .10 degrees.
WINDOWS = {
    "flint-creek-north": (46.48, -113.2),
    "flint-creek-west": (46.32, -113.45),
    "anaconda-west": (46.2, -113.03),
    "pintler-south": (45.87, -113.38),
    "big-hole-north": (45.84, -113.58),
    "wise-river": (45.78, -113.07),
    "tobacco-root-south": (45.3, -112.03),
    "deer-lodge-west": (46.38, -113.0),
    "flint-creek-southwest": (46.16, -113.45),
    "pioneer-elkhorn": (45.47, -113.08),
    "pioneer-argenta": (45.32, -112.92),
    "pioneer-hecla": (45.63, -112.90),
    "tobacco-root-pony": (45.62, -111.98),
    "tobacco-root-sheridan": (45.46, -112.03),
    "highland": (45.82, -112.50),
    "flint-creek-philipsburg": (46.32, -113.20),
    "flint-creek-georgetown": (46.18, -113.24),
    "big-hole": (45.66, -113.72),
    "pintler-east": (46.03, -113.14),
    "boulder-basin": (46.31, -112.30),
    "wickes": (46.38, -112.09),
}
COUNTIES = {
    "Beaverhead": "001",
    "Madison": "057",
    "Silver Bow": "093",
    "Deer Lodge": "023",
    "Granite": "039",
    "Jefferson": "043",
}
CRS = 32612
project = Transformer.from_crs(4326, CRS, always_xy=True).transform
inverse = Transformer.from_crs(CRS, 4326, always_xy=True).transform
MIN = us.CFG["minimum_vertical_m"]


def bounds(lat, lon):
    return tuple(round(x, 5) for x in (lon - 0.1, lat - 0.08, lon + 0.1, lat + 0.08))


def fits():
    us.inventory()
    with ThreadPoolExecutor(4) as pool:
        stations = {
            k
            for k, (_, _, p) in us.inventory().items()
            if any(us.sl.distance(c, p) <= us.CFG["radius_km"] for c in WINDOWS.values())
        }
        list(pool.map(us.annual, sorted(stations)))
    return {name: us.floor(*point) for name, point in WINDOWS.items()}


def tiles(b):
    x, y, X, Y = b
    for i in range(math.floor(x - 0.025), math.ceil(X + 0.025)):
        for j in range(math.floor(y - 0.025), math.ceil(Y + 0.025)):
            yield f"n{j+1}w{-i}"


def fetch(pair):
    path, url = pair
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", f.name], check=True)
            Path(f.name).replace(path)


def prefetch_tiles(bbox_list):
    inputs = {}
    for t in sorted(set(t for b in bbox_list for t in tiles(b))):
        path = CACHE / "dem" / f"USGS_13_{t}.tif"
        inputs[path] = AWS + t + "/" + path.name
    for code in COUNTIES.values():
        path = CACHE / f"tl_2025_30{code}_roads.zip"
        inputs[path] = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + path.name
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, inputs.items()))
    return inputs


def grid(name, center=None):
    x, y, X, Y = b = bounds(*(center or WINDOWS[name]))
    path = CACHE / f"swmt-{name}-{x}-{y}.tif"
    sources = [CACHE / "dem" / f"USGS_13_{k}.tif" for k in tiles(b)]
    if not path.exists() or any(src.stat().st_mtime_ns > path.stat().st_mtime_ns for src in sources):
        a, t = merge(
            sources,
            bounds=(x - 0.025, y - 0.025, X + 0.025, Y + 0.025),
        )
        z, dst = reproject(
            a[0],
            src_transform=t,
            src_crs=4269,
            src_nodata=-999999,
            dst_crs=CRS,
            dst_resolution=10,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
        with rasterio.open(
            path.with_suffix(".tmp"),
            "w",
            driver="GTiff",
            height=z.shape[-2],
            width=z.shape[-1],
            count=1,
            dtype="float32",
            crs=CRS,
            transform=dst,
            nodata=np.nan,
            tiled=True,
            compress="deflate",
        ) as ds:
            ds.write(z.squeeze(), 1)
        path.with_suffix(".tmp").replace(path)
    return path


def relief_mask(z, fit):
    h = fit["floor_m"]
    eligible = np.isfinite(z)
    if h is not None:
        eligible &= z >= h - fit["se_m"]
    labels, n = ndimage.label(eligible)
    if not n:
        return eligible
    ids = np.arange(1, n + 1)
    low = ndimage.minimum(z, labels, ids)
    high = ndimage.maximum(z, labels, ids)
    if h is not None:
        low = np.maximum(low, h)
    return np.r_[False, high - low >= MIN][labels]


def query(url, params):
    for i in range(5):
        try:
            r = requests.get(url + "/query", params=params, timeout=120)
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                raise ValueError(data["error"])
            return data
        except (ValueError, requests.RequestException):
            if i == 4:
                raise
            time.sleep(2 ** (i + 1))


def layer(name, b, pad=False):
    url = west.PAD if pad else MT + "1"
    fields = "OBJECTID,Own_Type,Own_Name" if pad else "OBJECTID,CountyName,PARCELID,PropType"
    where = (
        "1=1"
        if pad
        else "PropType IN ('Vacant Land','Improved Property') AND CountyName IN ("
        + ",".join("'" + k + "'" for k in COUNTIES)
        + ")"
    )
    params = dict(
        geometry=",".join(map(str, b)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where=where,
    )
    key = hashlib.sha256(str((url, params, fields)).encode()).hexdigest()
    path = CACHE / ("pad" if pad else "parcels/MT") / name / (key + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        data = json.loads(path.read_bytes())
        if len(data["features"]) == data["count"]:
            return data["features"]
    for attempt in range(3):
        count = query(url, dict(params, returnCountOnly="true", f="json"))["count"]
        features = {}
        offset = 0
        while offset < count:
            p = dict(
                params,
                outFields=fields,
                f="geojson",
                geometryPrecision=8,
                orderByFields="OBJECTID ASC",
                resultOffset=offset,
                resultRecordCount=500,
            )
            if pad:
                p["maxAllowableOffset"] = 0.00001
            page = query(url, p)["features"]
            if not page:
                break
            for ft in page:
                a = ft["properties"]
                if set(a) != set(fields.split(",")):
                    raise ValueError(list(a))
                features[a["OBJECTID"]] = ft
            offset += len(page)
        if len(features) == count:
            rows = list(features.values())
            path.with_suffix(".tmp").write_text(json.dumps(dict(count=count, features=rows)))
            path.with_suffix(".tmp").replace(path)
            return rows
    raise ValueError("incomplete tile " + key)


def acquire(name, fit):
    x, y, X, Y = bounds(*WINDOWS[name])
    with rasterio.open(grid(name)) as ds:

        def clip(b):
            return geometry_window(ds, [transform(project, sh.box(*b))])

        window = clip((x, y, X, Y))
        mask = relief_mask(ds.read(1, window=window), fit)
        tiles_kept = []
        for i in range(4):
            for j in range(3):
                b = tuple(
                    round(v, 8)
                    for v in (x + i * 0.05, y + j * 0.16 / 3, x + (i + 1) * 0.05, y + (j + 1) * 0.16 / 3)
                )
                w = clip(b)
                r, c = int(w.row_off - window.row_off), int(w.col_off - window.col_off)
                if mask[r : r + int(w.height), c : c + int(w.width)].any():
                    tiles_kept.append(b)
    lots = {}
    for b in tiles_kept:
        for ft in layer(name, b):
            lots[ft["properties"]["OBJECTID"]] = ft
    pad = layer(name, (x - 0.025, y - 0.025, X + 0.025, Y + 0.025), True) if lots else []
    print(name, len(tiles_kept), len(lots), len(pad), flush=True)
    return list(lots.values()), pad, len(tiles_kept), mask, window


def assemblies(lots):
    """Singles, every eligible pair, then largest-shared-edge-first component merges."""
    ids = sorted(lots)
    tree = sh.STRtree([lots[k] for k in ids])
    edges = []
    groups = {k: (k,) for k in ids}
    areas = {k: lots[k].area for k in ids}
    for i, k in enumerate(ids):
        yield (k,)
        for j in tree.query(lots[k], predicate="touches"):
            if j <= i:
                continue
            b = ids[j]
            length = lots[k].boundary.intersection(lots[b].boundary).length
            if length >= 20 and areas[k] + areas[b] <= 2_000_000:
                edges.append((-length, k, b))
                yield (k, b)
    for _, a, b in sorted(edges):
        if groups[a] == groups[b]:
            continue
        merged = tuple(sorted(groups[a] + groups[b]))
        if sum(areas[k] for k in merged) > 2_000_000:
            continue
        for k in merged:
            groups[k] = merged
        if len(merged) > 2:
            yield merged


def road_tree(b):
    x, y, X, Y = b
    lines = []
    for code in COUNTIES.values():
        with fiona.open("zip://" + str(CACHE / f"tl_2025_30{code}_roads.zip")) as src:
            for ft in src.filter(bbox=(x - 0.05, y - 0.05, X + 0.05, Y + 0.05)):
                if ft.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                    lines.append(transform(project, sh.geometry.shape(ft.geometry)))
    return sh.STRtree(lines)


def overlap_limit(area_m2):
    # PAD-US polygons are simplified. Allow boundary slivers only, even for large lots.
    return min(5.0, max(1.0, area_m2 * 0.00005))


def private(features, pad, ds, window, mask, zone, stats):
    lots = {}
    counties = {}
    freqs = Counter(ft["properties"]["PARCELID"] for ft in features)
    for ft in features:
        a = ft["properties"]
        pid = a["PARCELID"]
        if a["CountyName"] not in COUNTIES or a["PropType"] not in ("Vacant Land", "Improved Property"):
            raise ValueError("Cadastral query filter mismatch")
        if not re.fullmatch(r"\d{17}", pid or "") or freqs[pid] != 1:
            stats["ambiguous"] += 1
            continue
        poly = sh.geometry.shape(ft["geometry"])
        if not zone.contains(poly.centroid) or poly.geom_type != "Polygon" or not poly.is_valid:
            stats["outside_or_invalid"] += 1
            continue
        p = transform(project, poly)
        if not sh.box(*ds.bounds).contains(p.buffer(1050)):
            stats["edge"] += 1
            continue
        try:
            w = geometry_window(ds, [p]).intersection(window)
        except rasterio.errors.WindowError:
            stats["outside_or_invalid"] += 1
            continue
        r, c = int(w.row_off - window.row_off), int(w.col_off - window.col_off)
        sub = mask[r : r + int(w.height), c : c + int(w.width)]
        if not (
            sub & geometry_mask([p], sub.shape, ds.window_transform(w), invert=True, all_touched=True)
        ).any():
            stats["outside_mask"] += 1
            continue
        if any(p.intersection(pad.geometries[j]).area > overlap_limit(p.area) for j in pad.query(p)):
            stats["public_overlap"] += 1
            continue
        lots[pid] = p
        counties[pid] = a["CountyName"]
    return lots, counties


def run(item):
    name, fit = item
    features, lands, num, mask, window = acquire(name, fit)
    stats = Counter(tiles=num, queried=len(features))
    b = bounds(*WINDOWS[name])
    roads = road_tree(b)
    study = transform(project, sh.box(*b)).buffer(4000)
    pad = sh.STRtree(
        [
            sh.make_valid(transform(project, sh.geometry.shape(ft["geometry"]))).intersection(study)
            for ft in lands
        ]
    )
    rows = []
    rejected = set()
    with rasterio.open(grid(name)) as ds:
        lots, counties = private(features, pad, ds, window, mask, sh.box(*b), stats)
        stats["private"] = len(lots)
        raster = ds.read(1)
        us.inventory()
        for group in assemblies(lots):
            stats["candidates"] += 1
            p = sh.union_all([lots[k] for k in group])
            if p.geom_type != "Polygon" or not p.is_valid:
                stats["disconnected"] += 1
                continue
            if not len(roads) or p.distance(roads.geometries[roads.nearest(p)]) > us.CFG["road_limit_m"]:
                stats["road_reject"] += 1
                continue
            w = geometry_window(ds, [p])
            z = raster[w.toslices()]
            if np.ptp(z) < MIN:
                stats["relief_reject"] += 1
                continue
            samples = z[geometry_mask([p], z.shape, ds.window_transform(w), invert=True)]
            if not samples.size or np.ptp(samples) < MIN:
                stats["relief_reject"] += 1
                continue
            lon, lat = map(lambda v: round(v, 6), inverse(p.centroid.x, p.centroid.y))
            stats["routed"] += 1
            # The snow fit is tied to the same window as the mask. The
            # storm series is from the closest eligible station to the plot.
            t = west.terrain(ds, p, *WINDOWS[name])
            if t["calibration"]["floor_m"] != fit["floor_m"]:
                raise ValueError("Inconsistent window fit")
            stations = sorted(
                fit["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2])
            )
            station = next(s for s in stations if us.storm(s["id"])["snwd"]["interval"])
            interval = us.storm(station["id"])["snwd"]["interval"]
            nearby = pad.query(p, predicate="dwithin", distance=50)
            region = ", ".join(sorted({counties[k] for k in group}))
            v = dict(
                deck="west-us",
                snowrecon_id="SWMT-" + hashlib.sha256("-".join(group).encode()).hexdigest()[:16].upper(),
                parcel="+".join(group),
                area=region + ", MT",
                lat=lat,
                lon=lon,
                m2=round(p.area),
                road_m=math.ceil(p.distance(roads.geometries[roads.nearest(p)])),
                usfs_adjacent=any(lands[j]["properties"]["Own_Name"] == "USFS" for j in nearby),
                public_adjacent=bool(len(nearby)),
                station=station["ghcn_id"],
                pilot_storm_days=interval,
                **t,
            )
            west.rank(v)
            cal = v["calibration"]
            stats[cal["tier"]] += 1
            if cal["tier"] == "fail":
                rejected.add(v["snowrecon_id"])
                stats["bind_" + cal["binding_gate"]] += 1
                continue
            v.update(
                tier=cal["tier"],
                binding_gate=cal["binding_gate"],
                zone=name,
                geometry=transform(inverse, p).__geo_interface__,
            )
            rows.append(v)
    print(name, stats, flush=True)
    return dict(stats=stats, fit=fit, bounds=b, rows=rows), inventory_counts(features), rejected


def inventory_counts(features):
    return {ft["properties"]["OBJECTID"]: ft["properties"]["CountyName"] for ft in features}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".tmp").write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
    path.with_suffix(".tmp").replace(path)


def worker(item):
    name = item[0]
    result, inventory, rejected = run(item)
    save(OUT / (name + ".json"), result)
    save(
        OUT / (name + ".geojson"),
        dict(
            type="FeatureCollection",
            features=[
                dict(
                    type="Feature",
                    properties=dict(id=v["snowrecon_id"], tier=v["tier"]),
                    geometry=v["geometry"],
                )
                for v in result["rows"]
            ],
        ),
    )
    return result, inventory, rejected


def publish(results, inputs, failed):
    from snowrecon_inputs import stamp

    rows = {}
    totals = Counter()
    by_window = {}
    inventory = {}
    rejected = set()
    for name in sorted(results):
        zone, parcels, failures = results[name]
        rejected.update(failures)
        inventory.update(parcels)
        totals.update(zone["stats"])
        by_window[name] = zone["stats"]
        for row in zone["rows"]:
            # Windows overlap slightly. Never pick the more favorable snow fit.
            key = row["snowrecon_id"]
            if key not in rows or us.tier_order(row) > us.tier_order(rows[key]):
                rows[key] = row.copy()
    suppressed = sorted(rows.keys() & rejected)
    for key in suppressed:
        del rows[key]
    cards = sorted(rows.values(), key=lambda v: (us.tier_order(v), -v["score"], v["snowrecon_id"]))
    for rank, v in enumerate(cards, 1):
        v["deck_rank"] = rank
    save(OUT / "index.json", dict(screened=by_window, rows=cards))
    baseline = 12 * len(results)
    report = dict(
        _inputs=stamp([str(k.relative_to(CACHE)) for k in inputs], root=CACHE),
        windows=by_window,
        failed=sorted(failed),
        suppressed_by_failure=suppressed,
        totals=totals,
        unique_cadastral_records_by_county=dict(sorted(Counter(inventory.values()).items())),
        possible_tiles=baseline,
        tile_fraction=totals["tiles"] / baseline if baseline else None,
        routed_fraction=totals["routed"] / totals["candidates"] if totals["candidates"] else None,
        published={
            tier: sum(v["tier"] == tier for v in cards) for tier in ("pass", "near", "unverified")
        },
    )
    save(OUT / "report.json", report)
    print(totals, report["published"], flush=True)


def build():
    windows = fits()
    inputs = prefetch_tiles([bounds(*p) for p in WINDOWS.values()])
    results, failed = {}, []
    with ProcessPoolExecutor(4) as pool:
        jobs = {k: pool.submit(worker, (k, v)) for k, v in windows.items()}
        for name, job in jobs.items():
            try:
                results[name] = job.result()
            except Exception as exc:
                print(name, exc, flush=True)
                failed.append(name)
    publish(results, inputs, failed)
    if failed:
        raise RuntimeError(failed)


if __name__ == "__main__":
    build()
