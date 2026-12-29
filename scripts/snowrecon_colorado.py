"""Colorado and central Montana. Use only allowlisted, non-personal cadastral data."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
from decimal import Decimal
import hashlib
import json
import re

import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
from pyproj import Transformer
import shapely as sh
from shapely.ops import transform
import snowrecon_inholdings as west
import snowrecon_swmt as mt
import snowrecon_us_gates as us

# These are search centers, never candidate coordinates.
CENTERS = {
    "red-mountain": ("San Juan", 37.9, -107.71),
    "silverton": ("San Juan", 37.79, -107.6),
    "telluride": ("San Miguel", 37.92, -107.82),
    "tincup": ("Gunnison", 38.75, -106.47),
    "crested-butte": ("Gunnison", 38.89, -107.04),
    "gothic": ("Gunnison", 38.98, -107.01),
    "aspen": ("Pitkin", 39.14, -106.79),
    "ashcroft": ("Pitkin", 39.06, -106.8),
    "taylor-park": ("Gunnison", 38.82, -106.54),
    "ouray": ("Ouray", 37.98, -107.66),
    "garfield": ("Chaffee", 38.55, -106.31),
    "st-elmo": ("Chaffee", 38.7, -106.35),
    "breckenridge": ("Summit", 39.47, -105.99),
    "animas-forks": ("San Juan", 37.93, -107.57),
    "mineral-creek": ("San Juan", 37.81, -107.72),
    "ophir": ("San Miguel", 37.85, -107.84),
    "wilson-mesa": ("San Miguel", 37.91, -107.96),
    "alder-creek": ("San Miguel", 38.01, -107.96),
    "east-river": ("Gunnison", 38.8, -106.89),
    "ohio-pass": ("Gunnison", 38.79, -107.11),
    "cement-creek": ("Gunnison", 38.84, -106.79),
    "brush-creek": ("Gunnison", 38.91, -106.87),
    "marble": ("Gunnison", 39.07, -107.19),
    "coal-basin": ("Pitkin", 39.18, -107.29),
    "lincoln-creek": ("Pitkin", 39.12, -106.63),
    "independence": ("Pitkin", 39.11, -106.53),
    "cottonwood": ("Chaffee", 38.82, -106.33),
    "clear-creek": ("Chaffee", 39.0, -106.32),
    "monarch": ("Chaffee", 38.52, -106.21),
    "valley-floor": ("San Miguel", 37.94, -107.91),
    "trout-lake": ("San Miguel", 37.8, -107.9),
    "hastings-mesa": ("San Miguel", 38.06, -107.92),
    "howardsville": ("San Juan", 37.84, -107.55),
    "irwin": ("Gunnison", 38.88, -107.14),
    "slate-river": ("Gunnison", 38.96, -107.1),
    "schofield": ("Gunnison", 39.05, -107.05),
    "spring-creek": ("Gunnison", 38.78, -106.72),
    "snowmass": ("Pitkin", 39.23, -106.96),
    "woody-creek": ("Pitkin", 39.26, -106.82),
    "blue-river": ("Summit", 39.39, -106.05),
    "french-gulch": ("Summit", 39.54, -105.97),
    "montezuma": ("Summit", 39.58, -105.86),
    "boston-mine": ("Summit", 39.42, -106.16),
    "tennessee-pass": ("Summit", 39.43, -106.26),
    "winfield": ("Chaffee", 38.99, -106.45),
}
WINDOWS = {k: (lat, lon) for k, (_, lat, lon) in CENTERS.items()}
COUNTY = {k: v[0] for k, v in CENTERS.items()}


BACKUP = {
    "neihart": (46.94, -110.74),
    "monarch-mt": (47.09, -110.84),
    "kings-hill": (46.85, -110.7),
    "little-belt-east": (46.9, -110.31),
    "little-belt-north": (47.05, -110.36),
    "yogo": (46.94, -110.5),
    "barker": (47.07, -110.65),
    "hughesville": (47.06, -110.56),
    "castle-town": (46.46, -110.66),
    "castle-north": (46.56, -110.62),
    "castle-east": (46.48, -110.46),
    "castle-west": (46.47, -110.77),
    "crazy-north": (46.21, -110.31),
    "crazy-west": (46.04, -110.58),
    "crazy-east": (46.09, -110.14),
    "crazy-south": (45.91, -110.26),
    "crazy-southwest": (45.9, -110.49),
}
MT_CODES = {
    2: ("Cascade", "013"),
    36: ("Judith Basin", "045"),
    47: ("Meagher", "059"),
    49: ("Park", "067"),
    40: ("Sweet Grass", "097"),
    44: ("Wheatland", "107"),
}
DNRC = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"
MT_FIELDS = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"


def point(name):
    return BACKUP[name] if name in BACKUP else WINDOWS[name]


def fits(backup=False):
    centers = BACKUP if backup else WINDOWS
    if "CO" not in us.CFG["states"]:
        us.CFG["states"].append("CO")
        us.inventory.cache_clear()
    stations = [
        k
        for k, (_, _, p) in us.inventory().items()
        if any(us.sl.distance(c, p) <= us.CFG["radius_km"] for c in centers.values())
    ]
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(us.annual, stations))
    return {name: us.floor(*point) for name, point in centers.items()}


CACHE = mt.CACHE / "colorado"
OUT = west.DOCS / "snowrecon_us/colorado"
CRS = 32613
project = Transformer.from_crs(4326, CRS, always_xy=True).transform
inverse = Transformer.from_crs(CRS, 4326, always_xy=True).transform
MARGIN = us.CFG.get("discretion_margin_m", 5)  # mirror #176 until merged
MIN = us.CFG["minimum_vertical_m"] - MARGIN
TIERS = ("pass", "discretion", "near", "unverified")
# FIPS, layer, object key and parcel key. No address, link or ownership attributes.
SOURCES = {
    "San Juan": (
        "111",
        "https://services9.arcgis.com/wkH46IqOhYntFxVp/arcgis/rest/services/SanJuanCountyParcelData_20260209/FeatureServer/116",
        "OBJECTID",
        "parcel_id",
    ),
    "Ouray": (
        "091",
        "https://services7.arcgis.com/pehZWDHjiyZAAcRP/arcgis/rest/services/OURAYCOUNTY_JUNE2024_PARCELS/FeatureServer/0",
        "FID",
        "PARCELNB",
    ),
    "San Miguel": (
        "113",
        "https://services.arcgis.com/aXqye4IXyXsdIpPb/arcgis/rest/services/TaxParcelsPublic/FeatureServer/0",
        "OBJECTID",
        "PIN",
    ),
    "Gunnison": (
        "051",
        "https://services3.arcgis.com/8xb9EjXemnmbZ7XM/arcgis/rest/services/GunnCo_TaxParcel_Public/FeatureServer/0",
        "OBJECTID",
        "ParcelNo",
    ),
    "Pitkin": (
        "097",
        "https://maps.pitkincounty.com/arcgis/rest/services/Hosted/Parcels/FeatureServer/0",
        "objectid",
        "parcel",
    ),
    "Chaffee": (
        "015",
        "https://services8.arcgis.com/fRzYA77NIM7odeAM/arcgis/rest/services/CHAFFEE_PARCELS_20260803/FeatureServer/0",
        "FID",
        "PARCEL",
    ),
    "Summit": (
        "117",
        "https://services8.arcgis.com/YKIZLV97YLZN6bol/arcgis/rest/services/Parcels_Public_Summit_County_Colorado/FeatureServer/0",
        "FID",
        "PPI",
    ),
}


def bounds(name, pad=0):
    lat, lon = point(name)
    return tuple(
        round(v, 6) for v in (lon - 0.045 - pad, lat - 0.035 - pad, lon + 0.045 + pad, lat + 0.035 + pad)
    )


def grid(name):
    epsg = mt.CRS if name in BACKUP else CRS
    b = bounds(name, 0.03)
    path = CACHE / ("dem-" + "-".join(map(str, b)) + ".tif")
    if not path.exists():
        sources = ["/vsicurl/" + mt.AWS + k + "/USGS_13_" + k + ".tif" for k in mt.tiles(b)]
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY=4):
            a, t = merge(sources, bounds=b)
        z, dst = reproject(
            a[0],
            src_transform=t,
            src_crs=4269,
            src_nodata=-999999,
            dst_crs=epsg,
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
            crs=epsg,
            transform=dst,
            nodata=np.nan,
            compress="deflate",
        ) as ds:
            ds.write(z.squeeze(), 1)
        path.with_suffix(".tmp").replace(path)
    return path


def road_files(backup):
    if backup:
        return ["tl_2025_30" + f + "_roads.zip" for _, f in MT_CODES.values()]
    return ["tl_2025_08" + v[0] + "_roads.zip" for v in SOURCES.values()]


def tiger(backup):
    files = ["AIANNH/tl_2025_us_aiannh.zip"] + ["ROADS/" + file for file in road_files(backup)]
    for file in files:
        mt.fetch((CACHE / Path(file).name, "https://www2.census.gov/geo/tiger/TIGER2025/" + file))


def prepare(backup=False):
    CACHE.mkdir(parents=True, exist_ok=True)
    snow = fits(backup)
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(tiger, backup)] + [pool.submit(grid, k) for k in snow]
        for job in jobs:
            job.result()
    return snow


def relief(ds, name, fit):
    """Connected 3DEP components, with the same uncertainty mask as SW Montana."""
    w = geometry_window(ds, [transform(mt.project if name in BACKUP else project, sh.box(*bounds(name)))])
    z = ds.read(1, window=w)
    h = fit["floor_m"]
    mask = np.isfinite(z)
    if h is not None:
        mask &= z >= h - fit["se_m"]
    labels, n = mt.ndimage.label(mask)
    if not n:
        return w, mask
    ids = np.arange(1, n + 1)
    low = mt.ndimage.minimum(z, labels, ids)
    high = mt.ndimage.maximum(z, labels, ids)
    if h is not None:
        low = np.maximum(h, low)
    return w, np.r_[False, high - low >= MIN][labels]


def parcels(name):
    if name in BACKUP:
        url, oid, key = DNRC, "OBJECTID", "PARCELID"
    else:
        _, url, oid, key = SOURCES[COUNTY[name]]
    params = dict(
        geometry=",".join(map(str, bounds(name))),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where="1=1",
    )
    fields = oid + "," + key
    if name in BACKUP:
        fields = MT_FIELDS
        params["where"] = (
            "PropType IN ('Vacant Land','Improved Property') AND COUNTYCD IN ("
            + ",".join(map(str, MT_CODES))
            + ")"
        )
    path = CACHE / (
        name + "-" + hashlib.sha256(str((url, params, fields)).encode()).hexdigest()[:16] + ".json"
    )
    if path.exists():
        data = json.loads(path.read_bytes())
    else:
        count = mt.query(url, dict(params, f="json", returnCountOnly="true"))["count"]
        features = []
        while len(features) < count:
            req = dict(
                params,
                f="geojson",
                outFields=fields,
                orderByFields=oid + " ASC",
                geometryPrecision=8,
                resultOffset=len(features),
                resultRecordCount=500,
            )
            page = mt.query(url, req)["features"]
            if not page:
                break
            features.extend(page)
        data = dict(count=count, features=features)
    rows = data["features"]
    identities = {json.dumps(r, sort_keys=True) if name in BACKUP else r["properties"][oid] for r in rows}
    if len(rows) != data["count"] or len(identities) != len(rows):
        raise ValueError("Incomplete tile " + name)
    if any(set(r["properties"]) != set(fields.split(",")) for r in rows):
        raise ValueError("Unexpected cadastral fields")
    if name in BACKUP and any(
        r["properties"]["COUNTYCD"] not in MT_CODES
        or r["properties"]["PropType"] not in ("Vacant Land", "Improved Property")
        for r in rows
    ):
        raise ValueError("Inconsistent Montana property classification")
    if not path.exists():
        mt.save(path, data)
    return rows


def acquire(item):
    name, fit = item
    with rasterio.open(grid(name)) as ds:
        if not relief(ds, name, fit)[1].any():
            return [], []
    rows = parcels(name)
    lands = mt.layer("co-" + name, bounds(name, 0.03), True)
    print(name, len(rows), Counter(f["properties"]["Own_Type"] for f in lands), flush=True)
    return rows, lands


def lines(name, tribal=False):
    files = ["tl_2025_us_aiannh.zip"] if tribal else road_files(name in BACKUP)
    for file in files:
        with fiona.open("zip://" + str(CACHE / file)) as src:
            for ft in src.filter(bbox=bounds(name, 0.06)):
                if tribal or ft.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                    yield transform(
                        mt.project if name in BACKUP else project, sh.geometry.shape(ft.geometry)
                    )


def private(name, ds, rows, pad, tribes, w, mask, stats):
    key = "PARCELID" if name in BACKUP else SOURCES[COUNTY[name]][-1]
    ids = [str(r["properties"][key]) for r in rows]
    freq = Counter(ids)
    zone = sh.box(*bounds(name))
    plots = {}
    shapes = []
    for pid, r in zip(ids, rows):
        if not r["geometry"]:
            continue
        geom = sh.geometry.shape(r["geometry"])
        if geom.is_empty or not geom.is_valid:
            continue
        p = transform(mt.project if name in BACKUP else project, geom)
        shapes.append((pid, p))
        if not re.fullmatch(r"(?:\d{17}|[NC]\d{4}|\d{12}|\d{4}-\d{4}-\d{2}-\d{3})", pid) or freq[pid] != 1:
            stats["ambiguous"] += 1
            continue
        if (
            geom.geom_type != "Polygon"
            or not zone.contains(geom.centroid)
            or not sh.box(*ds.bounds).contains(p.buffer(1050))
        ):
            stats["outside"] += 1
            continue
        sub = geometry_window(ds, [p]).intersection(w)
        y, x = int(sub.row_off - w.row_off), int(sub.col_off - w.col_off)
        a = mask[y : y + int(sub.height), x : x + int(sub.width)]
        if not (
            a & geometry_mask([p], a.shape, ds.window_transform(sub), invert=True, all_touched=True)
        ).any():
            stats["outside_mask"] += 1
            continue
        if len(tribes.query(p, predicate="intersects")) or any(
            p.intersection(pad.geometries[j]).area > mt.overlap_limit(p.area) * (1 + 1e-9)
            for j in pad.query(p)
        ):
            stats["excluded_land"] += 1
            continue
        plots[pid] = p
    return plots, shapes


def classify(row):
    c = row["calibration"]
    gates = c["gates"]
    gates["vertical"] = us.gate(row["drop"], us.CFG["minimum_vertical_m"])
    # Use the decimal values printed on cards, including for #176-era reports.
    for key, metric in gates.items():
        if metric["value"] is not None:
            delta = Decimal(str(metric["value"])) - Decimal(str(metric["threshold"]))
            metric["margin"] = float(-delta if key in ("road", "steep") else delta)
    row["vert_above_snowline_m"] = c.get("vert_above_floor_m")
    misses = [k for k, g in gates.items() if g["pass"] is False]
    missing = [k for k, g in gates.items() if g["pass"] is None]
    # Keep both card measurements, but count only the limiting vertical.
    if "floor" in misses and "vertical" in misses and gates["floor"]["value"] <= row["drop"]:
        misses.remove("vertical")
    if misses:
        k = misses[0]
        g = gates[k]
        short = Decimal(str(g["threshold"])) - Decimal(str(g["value"]))
        if (
            len(misses) == 1
            and k in ("floor", "vertical", "intermediate")
            and 0 < short <= MARGIN
            and (k != "floor" or g["ski_ac"] > 0)
        ):
            if missing:
                c.update(tier="unverified", binding_gate=missing[0])
            else:
                c.update(tier="discretion", binding_gate=k, shortfall_m=float(short))
        elif len(misses) > 1 or k != "capacity":
            c.update(tier="fail", binding_gate=k)
    row.update(tier=c["tier"], binding_gate=c["binding_gate"], passed=c["tier"] == "pass")


def measure(ds, p, name, fit, group, roads, land, pad, county):
    lon, lat = (mt.inverse if name in BACKUP else inverse)(p.centroid.x, p.centroid.y)
    t = west.terrain(ds, p, *point(name))
    if fit["floor_m"] != t["calibration"]["floor_m"]:
        raise ValueError("Fit mismatch")
    # Older Western builds truncate terrain values before ranking.
    w = geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(w)
    z = ds.read(1, window=w)
    inside = geometry_mask([p], z.shape, dst, invert=True)
    t["drop"] = float(z[inside].max()) - float(z[inside].min())
    t["return_15_25_m"] = float(west.segment_return(z, inside, dst.a, local=p, dst=dst))
    stations = sorted(fit["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2]))
    st = next(s for s in stations if us.storm(s["id"])["snwd"]["interval"])
    near = pad.query(p, predicate="dwithin", distance=50)
    pid = "+".join(group)
    state = "MT" if name in BACKUP else "CO"
    row = dict(
        deck="west-us",
        zone=name,
        area=county + ", " + state,
        parcel=pid,
        snowrecon_id=state + "-" + hashlib.sha256((county + ":" + pid).encode()).hexdigest()[:16].upper(),
        lat=lat,
        lon=lon,
        m2=p.area,
        road_m=p.distance(roads.geometries[roads.nearest(p)]),
        public_adjacent=bool(len(near)),
        usfs_adjacent=any(land[j]["properties"]["Own_Name"] == "USFS" for j in near),
        station=st["ghcn_id"],
        pilot_storm_days=us.storm(st["id"])["snwd"]["interval"],
        **t
    )
    west.rank(row)
    classify(row)
    return row


def neighbors(name, shapes, group, p):
    box = sh.box(*p.bounds).buffer(450)
    bits = []
    for pid, other in shapes:
        if pid in group or not box.intersects(other):
            continue
        for piece in sh.get_parts(other.boundary.intersection(box)):
            if piece.geom_type == "LineString" and piece.length:
                bits.append(transform(mt.inverse if name in BACKUP else inverse, piece).coords[:])
    return dict(type="MultiLineString", coordinates=bits)


def run(item):
    name, fit = item
    features, lands = acquire(item)
    land = [f for f in lands if f["properties"]["Own_Type"] != "PVT"]
    pad = sh.STRtree(
        [
            sh.make_valid(
                transform(mt.project if name in BACKUP else project, sh.geometry.shape(f["geometry"]))
            )
            for f in land
        ]
    )
    roads = sh.STRtree(list(lines(name)))
    tribes = sh.STRtree(list(lines(name, True)))
    if not len(roads):
        raise ValueError("No roads " + name)
    county_by_id = (
        {str(r["properties"]["PARCELID"]): MT_CODES[r["properties"]["COUNTYCD"]][0] for r in features}
        if name in BACKUP
        else {}
    )
    stats = Counter(records=len(features), tribal_features=len(tribes))
    cards = []
    best_failed = None
    with rasterio.open(grid(name)) as ds:
        w, mask = relief(ds, name, fit)
        plots, shapes = private(name, ds, features, pad, tribes, w, mask, stats)
        stats["private"] = len(plots)
        raster = ds.read(1)
        print(name, "lots", len(plots), flush=True)
        for group in mt.assemblies(plots):
            stats["candidates"] += 1
            p = sh.union_all([plots[k] for k in group])
            if p.geom_type != "Polygon" or not p.is_valid:
                stats["invalid"] += 1
                continue
            if p.distance(roads.geometries[roads.nearest(p)]) > us.CFG["road_limit_m"]:
                stats["road_reject"] += 1
                continue
            win = geometry_window(ds, [p])
            z = raster[win.toslices()]
            samples = z[geometry_mask([p], z.shape, ds.window_transform(win), invert=True)]
            if not samples.size or np.ptp(samples) < MIN:
                stats["relief_reject"] += 1
                continue
            stats["routed"] += 1
            county = ", ".join(sorted({county_by_id[k] for k in group})) if name in BACKUP else COUNTY[name]
            row = measure(ds, p, name, fit, group, roads, land, pad, county)
            stats[row["tier"]] += 1
            if row["tier"] == "fail":
                stats["bind_" + row["binding_gate"]] += 1
                if best_failed is None or row["score"] > best_failed[0]["score"]:
                    best_failed = (row, p, group)
                continue
            row.update(
                geometry=transform(mt.inverse if name in BACKUP else inverse, p).__geo_interface__,
                neighbors=neighbors(name, shapes, group, p),
            )
            cards.append(row)
    # Keep one explicitly rejected example per routed window for the audit view.
    if best_failed:
        row, p, group = best_failed
        row.update(
            geometry=transform(mt.inverse if name in BACKUP else inverse, p).__geo_interface__,
            neighbors=neighbors(name, shapes, group, p),
        )
        cards.append(row)
    print(name, stats, flush=True)
    result = dict(
        county=sorted(set(county_by_id.values())) if name in BACKUP else COUNTY[name],
        bounds=bounds(name),
        fit=fit,
        stats=stats,
        rows=cards,
    )
    return result


def publish(results, backup=False):
    centers = BACKUP if backup else WINDOWS
    prefix = "montana-" if backup else ""
    totals = Counter()
    windows = {}
    cards = []
    if len(results) != len(centers):
        raise ValueError("Incomplete window inventory")
    for name, result in zip(centers, results):
        if tuple(result["bounds"]) != bounds(name):
            raise ValueError("Mismatched window")
        for card in result["rows"]:
            classify(card)
        if result["rows"]:
            tribal = sh.STRtree(list(lines(name, True)))
            for card in result["rows"]:
                poly = transform(mt.project if backup else project, sh.geometry.shape(card["geometry"]))
                if len(tribal.query(poly, predicate="intersects")):
                    raise ValueError("Tribal overlap")
        result["tribal_intersections"] = 0
        stats = result["stats"]
        stats["invalid_source"] = (
            stats["records"]
            - stats["private"]
            - sum(stats.get(k, 0) for k in ("outside", "outside_mask", "excluded_land", "ambiguous"))
        )
        totals.update(stats)
        cards.extend(result["rows"])
        windows[name] = {k: v for k, v in result.items() if k != "rows"}
    cards.sort(key=lambda r: ((*TIERS, "fail").index(r["tier"]), -r["score"], r["snowrecon_id"]))
    if len({r["snowrecon_id"] for r in cards}) != len(cards):
        raise ValueError("Duplicate plot")
    mt.save(
        OUT / (prefix + "index.json"),
        dict(
            rows=[r for r in cards if r["tier"] != "fail"],
            rejected=[r for r in cards if r["tier"] == "fail"],
        ),
    )
    mt.save(
        OUT / (prefix + "report.json"),
        dict(
            windows=windows,
            totals=totals,
            published={k: sum(r["tier"] == k for r in cards) for k in TIERS},
            input_sha256={
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [CACHE / v for v in road_files(backup) + ["tl_2025_us_aiannh.zip"]]
                + [grid(name) for name in centers]
            },
        ),
    )
    print(totals, flush=True)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    for backup in (False, True):
        snow = prepare(backup)
        with ProcessPoolExecutor(4, initializer=fits, initargs=(backup,)) as pool:
            publish(list(pool.map(run, snow.items())), backup)
