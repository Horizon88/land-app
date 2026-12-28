"""Northwest Montana and Idaho Panhandle terrain screen using county and state cadastral polygons."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import numpy as np
from pathlib import Path
import json
import math
import re
from itertools import combinations

import rasterio
import requests
import shapely as sh
from shapely.geometry import box, shape
from snowrecon_core import local_crs, to_metres, from_metres
from snowrecon_discretion import decide
import snowrecon_inholdings as west
import snowrecon_snowline as snow

try:
    import snowrecon_us_gates as us
except ModuleNotFoundError as exc:
    if exc.name != "snowrecon_us_gates":
        raise
    import snowrecon_wave2_gates as us

FROZEN = json.loads(Path(__file__).with_name("snowrecon_wave2_gates.json").read_bytes())
CFG = {**FROZEN, **us.CFG}
MIN_RELIEF = CFG["minimum_vertical_m"] - CFG["discretion_margin_m"]
CACHE = west.CACHE / "panhandle"
ZONES = {
    "West Cabinets": ("MT", "Lincoln", (-116.05, 48.13, -115.68, 48.39)),
    "Yaak": ("MT", "Lincoln", (-116.05, 48.63, -115.66, 48.94)),
    "Purcell": ("MT", "Lincoln", (-115.66, 48.48, -115.19, 48.75)),
    "Troy": ("MT", "Lincoln", (-116.05, 48.39, -115.66, 48.63)),
    "Bull Lake": ("MT", "Lincoln", (-116.05, 47.86, -115.68, 48.13)),
    "East Cabinets": ("MT", "Lincoln", (-115.68, 48.08, -115.35, 48.39)),
    "Noxon": ("MT", "Sanders", (-116.05, 47.81, -115.61, 48.07)),
    "Trout Creek": ("MT", "Sanders", (-115.75, 47.65, -115.34, 47.81)),
    "Thompson Falls": ("MT", "Sanders", (-115.54, 47.42, -115.14, 47.65)),
    "Stillwater": ("MT", "Flathead", (-114.82, 48.44, -114.42, 48.72)),
    "Whitefish": ("MT", "Flathead", (-114.42, 48.40, -114.15, 48.67)),
    "Salish": ("MT", "Flathead", (-114.82, 48.12, -114.43, 48.44)),
    "Selkirk": ("ID", "Boundary", (-116.66, 48.58, -116.36, 48.92)),
    "Moyie": ("ID", "Boundary", (-116.36, 48.55, -116.06, 48.93)),
    "Priest River": ("ID", "Bonner", (-116.93, 48.18, -116.68, 48.53)),
    "Schweitzer": ("ID", "Bonner", (-116.68, 48.24, -116.39, 48.51)),
    "Clark Fork": ("ID", "Bonner", (-116.34, 48.02, -116.06, 48.34)),
    "Coeur d Alene": ("ID", "Kootenai", (-116.84, 47.51, -116.58, 47.74)),
    "Fourth of July": ("ID", "Kootenai", (-116.58, 47.51, -116.31, 47.74)),
    "Silver Valley": ("ID", "Shoshone", (-116.28, 47.46, -116.04, 47.65)),
    "Wallace": ("ID", "Shoshone", (-116.04, 47.39, -115.75, 47.57)),
    "Pine Creek": ("ID", "Shoshone", (-116.37, 47.28, -116.04, 47.46)),
    "St Joe": ("ID", "Shoshone", (-116.04, 47.21, -115.69, 47.39)),
}


@lru_cache(None)
def weather(zone):
    c = box(*ZONES[zone][2]).centroid
    for km, k in sorted((snow.distance((c.y, c.x), point), k) for k, (_, _, point) in us.inventory().items()):
        if km > CFG["radius_km"]:
            break
        if us.annual(k):
            st = us.storm(k)
            if st["snwd"]["interval"]:
                return dict(station=st["ghcn_id"], pilot_storm_days=st["snwd"]["interval"])
    raise ValueError("No storm history: " + zone)


def calibrated(ds, p, c):
    # Above-floor screen before D8 paths, chord tracing or viewsheds.
    w = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(w)
    z = ds.read(1, window=w, masked=True).filled(np.nan)
    mask = west.geometry_mask([p], z.shape, dst, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, dst.a))))
    fit = us.floor(c.y, c.x)
    terrain = (z, mask, slope, abs(dst.a * dst.e))
    above = us.above_floor(terrain, fit)
    if fit["floor_m"] is not None and (
        above["vert_above_floor_m"] < MIN_RELIEF or not above["ski_ac_above_floor"]
    ):
        return None
    # Reject obvious terrain failures before shortest-path and viewshed calculations.
    metrics, _ = west.diagnose(z, mask, dst.a, "3DEP")
    if not metrics or metrics["steep_sustained"]:
        return None
    if (
        west.segment_return(z, mask, dst.a, local=p, dst=dst)
        < CFG["minimum_return_m"] - CFG["discretion_margin_m"]
    ):
        return None
    gross = us.above_floor(terrain, dict(floor_m=-math.inf))
    return dict(
        **{k: v for k, v in fit.items() if k != "stations"},
        **above,
        models=us.capacity(above["ski_ac_above_floor"], above["vert_above_floor_m"]),
        gross_models=us.capacity(gross["ski_ac_above_floor"], gross["vert_above_floor_m"]),
    )


COUNTY_CODES = {"Lincoln": 56, "Sanders": 35, "Flathead": 7}
IDAHO = {
    "Bonner": (
        "https://cloudgis.bonnercountyid.gov/server/rest/services/Map_Services/Cadastral_Public/MapServer/0",
        "pin",
        "lglacres>=20 AND lastasmvalue>0",
        "objectid",
    ),
    "Boundary": (
        "https://server.boundarycountyid.org/arcgis/rest/services/BC_Pub_LandRecords/FeatureServer/32",
        "parcel_id",
        "acres_assessed>=20",
        "objectid",
    ),
    "Shoshone": (
        "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Shoshone_County_Parcels/FeatureServer/0",
        "PV_ID",
        "GIS_Acre>=5",
        "FID",
    ),
    "Kootenai": (
        "https://services1.arcgis.com/igNkUJZ7SGoMjDNi/arcgis/rest/services/ParcelsFull_KC/FeatureServer/7",
        "PIN",
        "Acres>=20 AND Net_Val>0",
        "OBJECTID",
    ),
}


def source(zone):
    state, county, _ = ZONES[zone]
    if state == "ID":
        return IDAHO[county]
    return (
        west.PARCELS["MT"][0],
        "PARCELID",
        f"COUNTYCD={COUNTY_CODES[county]} AND GISAcres>=20 AND PropType IN ('Vacant Land','Improved Property')",
        "OBJECTID",
    )


DIR = Path.home() / ".cache/snowrecon/us/dem"


def tile(k):
    DIR.mkdir(parents=True, exist_ok=True)
    f = DIR / f"USGS_13_{k}.tif"
    if f.exists():
        return f
    url = f"https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/{k}/{f.name}"
    tmp = f.with_suffix(".panhandle.tmp")
    with requests.get(url, stream=True, timeout=150) as r:
        r.raise_for_status()
        with tmp.open("wb") as stream:
            for b in r.iter_content(524288):
                stream.write(b)
        if tmp.stat().st_size != int(r.headers["Content-Length"]):
            raise ValueError(k)
    tmp.replace(f)
    print(k, flush=True)
    return f


def tiles(zone):
    a, b, c, d = ZONES[zone][2]
    return [
        f"n{y}w{x}"
        for y in range(math.ceil(b - 0.04), math.ceil(d + 0.04) + 1)
        for x in range(math.ceil(-c - 0.06), math.ceil(-a + 0.06) + 1)
    ]


def dem(zone):
    from rasterio.warp import reproject, Resampling
    from rasterio.transform import from_origin

    out = path(zone, "grid")
    if out.exists():
        return
    extent = box(*ZONES[zone][2])
    crs = local_crs(extent)
    a, b, c, d = to_metres(extent, crs).buffer(2500).bounds
    transform = from_origin(a, d, 20, 20)
    z = np.full((math.ceil((d - b) / 20), math.ceil((c - a) / 20)), np.nan, dtype="float32")
    for k in tiles(zone):
        with rasterio.open(tile(k)) as ds:
            reproject(
                rasterio.band(ds, 1),
                z,
                dst_transform=transform,
                dst_crs=f"EPSG:{crs}",
                resampling=Resampling.bilinear,
                init_dest_nodata=False,
                dst_nodata=np.nan,
            )
    if not np.isfinite(z).all():
        raise ValueError("3DEP gap " + zone)
    with rasterio.open(
        out,
        "w",
        driver="GTiff",
        width=z.shape[1],
        height=z.shape[0],
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform,
    ) as ds:
        ds.write(z, 1)


@lru_cache(None)
def window_fit(zone):
    c = box(*ZONES[zone][2]).centroid
    return us.floor(c.y, c.x)


def mask(zone, ds):
    from scipy.ndimage import label, maximum, minimum

    fit = window_fit(zone)
    z = ds.read(1)
    if fit["floor_m"] is None:
        return np.isfinite(z)
    components, n = label(z >= fit["floor_m"] - fit["se_m"])
    indices = np.arange(1, n + 1)
    if not n:
        return np.zeros_like(z, dtype=bool)
    peaks = maximum(z, components, indices)
    bases = minimum(z, components, indices)
    keep = peaks - np.maximum(bases, fit["floor_m"]) >= MIN_RELIEF
    return np.r_[False, keep][components]


def lots(zone):
    from rasterio.windows import get_data_window, bounds

    out = path(zone, "lots")
    if (
        out.exists()
        and path(zone, "count").exists()
        and len(json.loads(out.read_bytes())) == int(path(zone, "count").read_text())
    ):
        return
    url, field, where, order = source(zone)
    with rasterio.open(path(zone, "grid")) as ds:
        allowed = mask(zone, ds)
        if not allowed.any():
            path(zone, "count").write_text("0")
            out.write_text("[]")
            return
        extent = from_metres(
            box(*bounds(get_data_window(allowed.astype("uint8"), nodata=0), ds.transform)), ds.crs.to_epsg()
        ).intersection(box(*ZONES[zone][2]))
    if extent.is_empty:
        raise ValueError("Empty extent")
    params = dict(
        where=where,
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        geometry=",".join(map(str, extent.bounds)),
        outFields=field,
    )

    def query(**kw):
        r = requests.get(url + "/query", params=dict(params, **kw), timeout=120)
        r.raise_for_status()
        d = r.json()
        if "error" in d:
            raise ValueError(d["error"])
        return d

    count = query(f="json", returnCountOnly="true")["count"]
    rows = []
    while len(rows) < count:
        data = query(
            f="geojson",
            orderByFields=order + " ASC",
            resultOffset=len(rows),
            resultRecordCount=500,
            geometryPrecision=7,
        )
        if not data["features"]:
            raise ValueError("Pagination")
        for f in data["features"]:
            if set(f["properties"]) != {field}:
                raise ValueError("Unexpected cadastral fields")
            rows.append(dict(properties=f["properties"], geometry=f["geometry"]))
    if len(rows) != count:
        # Some layers page by spatial-index matches before applying the exact predicate.
        ids = sorted(set(query(f="json", returnIdsOnly="true")["objectIds"]))
        if len(ids) != count:
            raise ValueError(("Count mismatch", len(ids), count))
        rows = []
        for start in range(0, count, 100):
            chunk = ids[start : start + 100]
            data = query(
                f="geojson",
                objectIds=",".join(map(str, chunk)),
                orderByFields=order + " ASC",
                geometryPrecision=7,
            )
            if len(data["features"]) != len(chunk):
                raise ValueError("Missing parcel batch")
            for f in data["features"]:
                if set(f["properties"]) != {field}:
                    raise ValueError("Unexpected cadastral fields")
                rows.append(dict(properties=f["properties"], geometry=f["geometry"]))
    path(zone, "count").write_text(str(count))
    out.write_text(json.dumps(rows, separators=(",", ":")))
    print(zone, count, flush=True)


def path(zone, layer):
    return CACHE / (zone.replace(" ", "_") + "-" + layer)


def download(zone, layer):
    out = path(zone, layer)
    if out.exists():
        return
    extent = box(*ZONES[zone][2])
    crs = local_crs(extent)
    bounds = to_metres(extent, crs).buffer(3200).bounds
    params = dict(
        geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326, f="geojson", geometryPrecision=7
    )
    if layer not in ("pad", "2", "6", "8"):
        raise ValueError(layer)
    else:
        extent = from_metres(box(*bounds), crs)
        params["maxAllowableOffset"] = 0.00002
        if layer == "pad":
            url, fields, where = west.PAD, "Own_Name,Own_Type", "1=1"
        else:
            url, fields, where = west.TIGER + layer, "MTFCC", "MTFCC IN ('S1100','S1200','S1400')"
    params.update(geometry=",".join(map(str, extent.bounds)), outFields=fields, where=where)
    rows = []
    while True:
        r = requests.get(url + "/query", params=params, timeout=120)
        r.raise_for_status()
        data = r.json()
        if "features" not in data:
            raise ValueError(data.get("error", {}))
        rows.extend(data["features"])
        if not (data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit")):
            break
        if not data["features"] or len(rows) > 40000:
            raise ValueError("Pagination")
        params["resultOffset"] = len(rows)
    if layer in ("pad", "8") and not rows:
        raise ValueError("Empty response")
    if any(set(f["properties"]) - set(fields.split(",")) for f in rows):
        raise ValueError("Unexpected fields")
    out.write_text(json.dumps(rows, separators=(",", ":")))


def prepare(zone):
    window_fit(zone)
    dem(zone)
    lots(zone)
    for k in ("pad", "2", "6", "8"):
        download(zone, k)


def acquire():
    CACHE.mkdir(parents=True, exist_ok=True)
    DIR.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(tile, sorted({k for z in ZONES for k in tiles(z)})))
        list(pool.map(prepare, ZONES))


def features(zone, layer):
    for f in json.loads(path(zone, layer).read_bytes()):
        if f.get("geometry"):
            yield f["properties"], shape(f["geometry"])


def relief(ds, p):
    w = west.geometry_window(ds, [p])
    z = ds.read(1, window=w, masked=True)
    mask = west.geometry_mask([p], z.shape, ds.window_transform(w), invert=True)
    cells = z[mask]
    if not cells.size or cells.count() != cells.size:
        raise ValueError("DEM coverage")
    return float(cells.min()), float(cells.max())


def screening(zone):
    state, county, bounds = ZONES[zone]
    region = box(*bounds)
    crs = local_crs(region)
    if not path(zone, "lots").exists():
        raise FileNotFoundError(zone)
    climate = weather(zone)
    old = json.loads((west.DOCS / "snowrecon_inholdings.json").read_bytes())["rows"]
    previous = [shape(r["geometry"]) for r in old]
    study = to_metres(region, crs).buffer(3300)
    agencies = []
    fees = []
    for a, g in features(zone, "pad"):
        clipped = sh.make_valid(to_metres(g, crs)).intersection(study)
        for part in sh.get_parts(clipped):
            if part.area:
                agencies.append(a)
                fees.append(part)
    fee_index = sh.STRtree(fees)
    roads = sh.STRtree(to_metres([g for k in ("2", "6", "8") for a, g in features(zone, k)], crs))
    if not len(roads) or not fees:
        raise ValueError("Missing access data")
    field = source(zone)[1]
    lots = {}
    ambiguous = set()
    for a, g in features(zone, "lots"):
        pid = a[field]
        if not pid or not re.fullmatch("[A-Z0-9]{12,17}", pid):
            continue
        if pid in lots and not lots[pid].equals(g):
            ambiguous.add(pid)
        lots[pid] = g
    overlaps = []
    parcels = []
    with rasterio.open(path(zone, "grid")) as ds:
        if ds.crs.to_epsg() != crs:
            raise ValueError("DEM projection")
        allowed = mask(zone, ds)
        interior = box(*ds.bounds).buffer(-1050)
        for pid, g in sorted(lots.items()):
            if pid in ambiguous or not g.is_valid or not region.covers(g.centroid):
                continue
            p = to_metres(g, crs)
            if p.area < (5 if county == "Shoshone" else 20) * west.ACRE or not interior.covers(p):
                continue
            if any(g.intersects(t) for t in previous) or any(
                pid == v["parcel"].replace("-", "") for v in old
            ):
                overlaps.append(pid)
                continue
            w = west.geometry_window(ds, [p])
            if not (
                allowed[w.toslices()]
                & west.geometry_mask([p], (int(w.height), int(w.width)), ds.window_transform(w), invert=True)
            ).any():
                continue
            nearby = fee_index.query(p, predicate="dwithin", distance=50)
            if sum(fees[i].intersection(p).area for i in nearby) > 0.01 * p.area:
                continue
            names = {
                agencies[i]["Own_Name"]
                for i in nearby
                if agencies[i]["Own_Type"] in ("FED", "STAT", "LOC", "DIST")
            }
            low, high = relief(ds, p)
            parcels.append((pid, g, names, low, high))
        index = sh.STRtree([x[1] for x in parcels])
        options = []
        triples = set()
        for i, (pid, g, names, low, high) in enumerate(parcels):
            if high - low >= MIN_RELIEF:
                options.append(((pid,), g, names))
            neighbors = [
                j
                for j in index.query(g, predicate="touches")
                if to_metres(g.intersection(parcels[j][1]), crs).length >= 20
            ]
            triples.update(tuple(sorted((i, j, k))) for j, k in combinations(neighbors, 2))
            for j in neighbors:
                if j <= i:
                    continue
                other, h, edge, lo, hi = parcels[j]
                if max(hi, high) - min(lo, low) < MIN_RELIEF:
                    continue
                joined = g.union(h)
                if joined.geom_type != "Polygon" or not joined.is_valid:
                    continue
                options.append(((pid, other), joined, names | edge))
        for trio in sorted(triples):
            ids, geoms, edges, lows, highs = zip(*(parcels[i] for i in trio))
            if max(highs) - min(lows) < MIN_RELIEF:
                continue
            if any(a.intersection(b).area for a, b in combinations(geoms, 2)):
                continue
            joined = sh.union_all(geoms)
            if joined.geom_type == "Polygon" and joined.is_valid:
                options.append((ids, joined, set.union(*edges)))
        print(zone, len(parcels), "eligible parcels", len(options), "options", flush=True)
        candidates = []
        evaluated = 0
        for ids, g, names in options:
            p = to_metres(g, crs)
            if len(ids) > 1 and p.area > 2_000_000:
                continue
            road_m = math.ceil(p.distance(roads.geometries[roads.nearest(p)]))
            if road_m > CFG["road_limit_m"]:
                continue
            center = from_metres(p.centroid, crs)
            calibration = calibrated(ds, p, center)
            if calibration is None:
                continue
            evaluated += 1
            days = calibration["models"][CFG["active"]]["days_without_refill"]
            if days is not None and days < CFG["capacity_target_days"] * CFG["near_capacity_ratio"]:
                continue
            if hasattr(west, "us"):
                t = west.terrain(ds, p, center.y, center.x)
            else:
                t = west.terrain(ds, p)
            t["calibration"] = calibration
            v = dict(
                deck="west-us",
                wave=3,
                zone=zone,
                area=county + ", " + state,
                parcel=" + ".join(ids),
                snowrecon_id="NW-" + state + "-" + "-".join(ids),
                lat=round(center.y, 6),
                lon=round(center.x, 6),
                m2=round(p.area),
                public_adjacent=bool(names),
                usfs_adjacent="USFS" in names,
                blm_adjacent="BLM" in names,
                road_m=road_m,
                **t,
                **climate,
            )
            vertical_rank(v)
            candidates.append(
                dict(v, geometry=g.__geo_interface__, parcels=[lots[i].__geo_interface__ for i in ids])
            )
    selected = unique(v for v in candidates if v["tier"] != "fail")
    result = dict(
        queried=int(path(zone, "count").read_text()),
        screened=len(parcels),
        relief_options=len(options),
        evaluated=evaluated,
        overlaps=overlaps,
        rows=selected,
    )
    path(zone, "screen").write_text(json.dumps(result, allow_nan=False))
    print(zone, "selected", len(selected), "passed", sum(v["passed"] for v in selected), flush=True)
    return result


def vertical_rank(v):
    us.apply(v)
    cal = v["calibration"]
    if cal["floor_m"] is not None and cal["vert_above_floor_m"] < CFG["minimum_vertical_m"]:
        v["vert_above_snowline_m"] = cal["vert_above_floor_m"]
    # Same ranking weights as the calibrated Western deck, separate from gating.
    days = cal["models"][CFG["active"]]["days_without_refill"] or 0
    score = (
        30 * max(0, 1 - v["road_m"] / 1500)
        + 15 * (v["floor_verdict"] == "pass")
        + 15 * min(1, v["return_15_25_m"] / CFG["minimum_return_m"])
        + 8 * min(1, v["drop"] / 300)
        + 2 * v["view_rays"] / 16
        + 10 * min(1, days / 5)
        + 5 * min(1, days / v["pilot_storm_days"])
        + 8 * min(1, v["cat"].get("round_trip_m_per_km", 0) / 200)
        + 4 * (v["lift"] or v["tracked"]["feasible"])
        + 3 * v["usfs_adjacent"]
        - 20 * v["steep_sustained"]
    )
    v["score"] = round(max(0, score), 1)
    v["active_capacity_days"] = days if cal["floor_m"] is not None else None
    v["ski_ac_above_floor"] = cal["ski_ac_above_floor"]
    v["tier"], v["binding_gate"], v["discretion"] = decide(v, CFG)
    v["passed"] = v["tier"] == "pass"
    del v["calibration"]


def priority(v):
    return (
        ("pass", "discretion", "near", "unverified", "fail").index(v["tier"]),
        v["drop"] < 250,
        not (v["usfs_adjacent"] or v["blm_adjacent"]),
        -v["score"],
        v["snowrecon_id"],
    )


def unique(candidates):
    used = set()
    selected = []
    geometries = []
    # A new exception must not displace a previously eligible parcel or assembly.
    for v in sorted(candidates, key=lambda v: (v["discretion"] is not None, priority(v))):
        ids = v["parcel"].split(" + ")
        if used.intersection(ids):
            continue
        geom = shape(v["geometry"])
        if any(geom.intersects(g) and geom.intersection(g).area > 0 for g in geometries):
            continue
        geometries.append(geom)
        used.update(ids)
        selected.append(v)
    return sorted(selected, key=priority)


OUTPUT = west.DOCS / "snowrecon_us/panhandle/index.json"


def inputs():
    import hashlib

    root = Path(__file__).resolve().parents[1]
    files = [
        "scripts/snowrecon_panhandle.py",
        "scripts/snowrecon_discretion.py",
        "scripts/snowrecon_wave2_gates.json",
        "scripts/snowrecon_wave2_gates.py",
        "scripts/snowrecon_snowline.py",
        "data/snowrecon_snowline.json",
    ]
    return {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in files}


def card_calibration(v):
    """Keep decision evidence readable by the shared calibrated Western card."""
    return dict(
        n=v["floor_stations"],
        floor_m=v["floor_m"],
        se_m=v["se_m"],
        tier=v["tier"],
        binding_gate=v["binding_gate"],
        gates=dict(
            floor=us.gate(v["vert_above_snowline_m"], CFG["minimum_vertical_m"]),
            capacity=us.gate(v["active_capacity_days"], CFG["capacity_target_days"]),
        ),
    )


NEIGHBORS = OUTPUT.parent / "neighbors"
CLIP_M = 2000


def context_edges(row, clip, crs):
    """For isolated lots only, include nearby smaller and public lots omitted by the screen."""
    zone = row["zone"]
    url, field, _, order = source(zone)
    out = path(zone, row["snowrecon_id"] + "-context")
    if not out.exists():
        params = dict(
            where="1=1",
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            geometry=",".join(map(str, from_metres(clip, crs).bounds)),
            outFields=field,
            orderByFields=order + " ASC",
            geometryPrecision=7,
            f="geojson",
        )
        geoms = []
        offset = 0
        while True:
            r = requests.get(url + "/query", params=dict(params, resultOffset=offset), timeout=120)
            r.raise_for_status()
            data = r.json()
            for f in data["features"]:
                if set(f["properties"]) != {field}:
                    raise ValueError("Unexpected cadastral fields")
                if f["properties"][field] not in row["parcel"].split(" + ") and f["geometry"]:
                    geoms.append(f["geometry"])
            if not (
                data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit")
            ):
                break
            if not data["features"]:
                raise ValueError("Empty context page")
            offset += len(data["features"])
        out.write_text(json.dumps(geoms))
    nearby = [shape(g) for g in json.loads(out.read_bytes())]
    return sh.intersection(to_metres(sh.boundary(nearby), crs), clip)


def write_neighbors(rows):
    """Clip cadastral edges, never polygon fills or artificial clip-box edges."""
    NEIGHBORS.mkdir(parents=True, exist_ok=True)
    lots = []
    for zone in ZONES:
        key = source(zone)[1]
        lots.extend((a[key], g) for a, g in features(zone, "lots") if g.is_valid and not g.is_empty)
    tree = sh.STRtree([g for _, g in lots])
    for row in rows:
        footprint = shape(row["geometry"])
        crs = local_crs(footprint)
        p = to_metres(footprint, crs)
        clip = p.buffer(CLIP_M).difference(p.buffer(0.25))
        ids = set(row["parcel"].split(" + "))
        nearby = [lots[i][1] for i in sorted(tree.query(from_metres(clip, crs))) if lots[i][0] not in ids]
        edges = sh.intersection(to_metres(sh.boundary(nearby), crs), clip)
        if not sh.length(edges).sum():
            edges = context_edges(row, clip, crs)
        merged = sh.line_merge(sh.union_all(edges, grid_size=0.01))
        lines = [g for g in sh.get_parts(merged) if g.length >= 1]
        if not lines:
            raise ValueError("No nearby cadastral edges for " + row["snowrecon_id"])
        coords = [np.round(np.asarray(g.coords), 7).tolist() for g in from_metres(lines, crs)]
        data = dict(type="MultiLineString", coordinates=coords)
        (NEIGHBORS / (row["snowrecon_id"] + ".geojson")).write_text(
            json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n"
        )


def check_neighbors(rows, folder=NEIGHBORS):
    from check_snowrecon_privacy import require, coordinates

    require(
        {f.name for f in folder.iterdir()} == {v["snowrecon_id"] + ".geojson" for v in rows},
        "Northwest neighbor coverage",
    )
    for row in rows:
        data = json.loads((folder / (row["snowrecon_id"] + ".geojson")).read_bytes())
        require(
            set(data) == {"type", "coordinates"}
            and data["type"] == "MultiLineString"
            and coordinates(data["coordinates"], 2)
            and all(len(line) >= 2 for line in data["coordinates"]),
            "Northwest neighbor fields",
        )
        footprint = shape(row["geometry"])
        crs = local_crs(footprint)
        p = to_metres(footprint, crs)
        edges = to_metres(shape(data), crs)
        require(
            edges.is_valid and p.buffer(CLIP_M + 1).covers(edges) and p.disjoint(edges),
            "Northwest neighbor geometry",
        )
    print("Checked Northwest neighbor outlines", len(rows))


def publish(results):
    rows = unique(v for result in results.values() for v in result.pop("rows"))
    import hashlib

    hashes = {}
    for k in sorted({k for z in ZONES for k in tiles(z)}):
        h = hashlib.sha256()
        with tile(k).open("rb") as src:
            for block in iter(lambda: src.read(1 << 20), b""):
                h.update(block)
        hashes[k] = h.hexdigest()
    for i, v in enumerate(rows, 1):
        v["deck_rank"] = i
        v["calibration"] = card_calibration(v)
    data = (
        json.dumps(
            dict(_inputs=inputs(), tiles=hashes, zones=results, rows=rows),
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
    write_neighbors(rows)
    validate(json.loads(data))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(data)


def validate(data):
    from check_snowrecon_privacy import require, coordinates
    from check_snowrecon_polygons import check_inholdings

    # #161 predates the discretion rule. Only that key may be absent.
    for key, value in FROZEN.items():
        if key == "discretion_margin_m" and key not in us.CFG:
            continue
        require(us.CFG.get(key) == value, f"shared gate {key}")

    require(
        set(data) == {"_inputs", "tiles", "zones", "rows"} and data["_inputs"] == inputs(), "Panhandle inputs"
    )
    require(
        set(data["tiles"]) == {k for z in ZONES for k in tiles(z)}
        and all(re.fullmatch("[0-9a-f]{64}", h) for h in data["tiles"].values()),
        "DEM fingerprints",
    )
    require(set(data["zones"]) == ZONES.keys(), "zones")
    parcel_pattern = r"[A-Z0-9]{12,17}"
    for zone, stats in data["zones"].items():
        require(
            set(stats) == {"screened", "evaluated", "relief_options", "overlaps", "queried"}
            and all(
                type(stats[k]) is int and stats[k] >= 0
                for k in ("screened", "evaluated", "relief_options", "queried")
            )
            and stats["evaluated"] <= stats["relief_options"]
            and isinstance(stats["overlaps"], list)
            and all(re.fullmatch(parcel_pattern, p) for p in stats["overlaps"]),
            zone,
        )
    numbers = set(
        "lat lon m2 road_m view_rays low high drop intermediate return_15_25_m steep_sustained steep_max_run_m lift pilot_capacity_days pilot_storm_days passed floor_m se_m floor_stations vert_above_snowline_m score active_capacity_days ski_ac_above_floor public_adjacent usfs_adjacent blm_adjacent wave deck_rank".split()
    )
    fields = numbers | set(
        "deck zone area parcel snowrecon_id cat tracked station gates floor_verdict tier binding_gate discretion geometry parcels calibration".split()
    )
    old = json.loads((west.DOCS / "snowrecon_inholdings.json").read_bytes())["rows"]
    used = {v["parcel"].replace("-", "") for v in old}
    footprints = []
    for rank, v in enumerate(data["rows"], 1):
        require(
            set(v) == fields
            and all(v[k] is None or isinstance(v[k], (float, int)) and math.isfinite(v[k]) for k in numbers),
            "metrics",
        )
        state, county, _ = ZONES[v["zone"]]
        ids = v["parcel"].split(" + ")
        require(
            v["deck"] == "west-us"
            and v["wave"] == 3
            and v["deck_rank"] == rank
            and v["zone"] in data["zones"]
            and v["area"] == county + ", " + state
            and re.fullmatch("USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["snowrecon_id"] == "NW-" + state + "-" + "-".join(ids)
            and 1 <= len(set(ids)) == len(ids) <= 3
            and not used.intersection(ids)
            and all(re.fullmatch(parcel_pattern, p) for p in ids),
            "identity",
        )
        used.update(ids)
        require(len(v["parcels"]) == len(ids), "parcel count")
        for part in v["parcels"]:
            require(
                set(part) == {"type", "coordinates"}
                and part["type"] in ("Polygon", "MultiPolygon")
                and coordinates(part["coordinates"], 2 if part["type"] == "Polygon" else 3),
                "parcel",
            )
        geo = v["geometry"]
        require(
            set(geo) == {"type", "coordinates"}
            and geo["type"] in ("Polygon", "MultiPolygon")
            and coordinates(geo["coordinates"], 2 if geo["type"] == "Polygon" else 3),
            "outline",
        )
        require(sh.union_all([shape(p) for p in v["parcels"]]).equals(shape(geo)), "assembly")
        require(not any(shape(geo).intersects(shape(o["geometry"])) for o in old), "overlap")
        footprints.append(shape(geo))
        for route in (v["cat"], v["tracked"]):
            require(
                set(route)
                == ({"feasible", "km", "round_trip_m_per_km"} if route["feasible"] else {"feasible"})
                and all(isinstance(n, (int, float)) and math.isfinite(n) for n in route.values()),
                "route",
            )
        require(v["calibration"] == card_calibration(v), "calibration evidence")
        gates = v["gates"]
        require(
            set(gates) == set("floor road steep intermediate capacity cat vertical".split())
            and all(x is None or type(x) is bool for x in gates.values())
            and gates["road"]
            and v["road_m"] <= CFG["road_limit_m"]
            and gates["steep"]
            and not v["steep_sustained"]
            and gates["cat"]
            and v["cat"]["feasible"]
            and gates["vertical"] == (v["drop"] >= CFG["minimum_vertical_m"])
            and gates["intermediate"] == (v["return_15_25_m"] >= CFG["minimum_return_m"])
            and all(v["calibration"]["gates"][k]["pass"] == gates[k] for k in ("capacity", "floor"))
            and v["floor_verdict"] == {True: "pass", False: "fail", None: "unverified"}[gates["floor"]]
            and (v["floor_m"] is None) == (gates["floor"] is None) == (gates["capacity"] is None)
            and v["passed"] == all(gates.values())
            and v["passed"] == (v["tier"] == "pass")
            and (v["tier"] != "discretion" or (gates["floor"] is True and gates["capacity"] is True))
            and v["tier"] != "fail"
            and (v["tier"], v["binding_gate"], v["discretion"]) == decide(v, CFG),
            "gates",
        )
    tree = sh.STRtree(footprints)
    for i, p in enumerate(footprints):
        require(
            not any(p.intersection(footprints[j]).area > 0 for j in tree.query(p) if j < i), "mutual overlap"
        )
    require(not check_inholdings(data["rows"]), "geometry")
    check_neighbors(data["rows"])


if __name__ == "__main__":
    import argparse
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        validate(json.loads(OUTPUT.read_bytes()))
    else:
        acquire()
        zones = list(ZONES)
        with ProcessPoolExecutor(4) as pool:
            publish(dict(zip(zones, pool.map(screening, zones))))
