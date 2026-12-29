"""Swan/Seeley and Big Belt MT. Publish fits before any parcel requests."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import sys

import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
import shapely as sh
from shapely.ops import transform

import snowrecon_discretion as discretion
import snowrecon_swmt as mt
import snowrecon_inholdings as west
import snowrecon_us_gates as us

CACHE = mt.CACHE / "swan-bigbelt"
OUT = west.DOCS / "snowrecon_us/swan-bigbelt"
WINDOWS = {
    "swan": (47.35, -113.70),
    "swan-west": (47.35, -113.90),
    "swan-north": (47.51, -113.70),
    "mission": (47.51, -113.90),
    "seeley": (47.19, -113.50),
    "seeley-west": (47.19, -113.70),
    "clearwater": (47.03, -113.50),
    "clearwater-west": (47.03, -113.70),
    "big-belt": (46.60, -111.25),
    "big-belt-west": (46.60, -111.45),
    "big-belt-north": (46.76, -111.45),
    "big-belt-northwest": (46.76, -111.65),
    "big-belt-south": (46.44, -111.25),
    "big-belt-southeast": (46.44, -111.05),
    "madison-west": (45.25, -111.62),
    "madison-north": (45.41, -111.62),
    "madison-south": (45.09, -111.62),
    "madison-lake": (44.93, -111.62),
    "sapphires": (46.25, -113.80),
    "skalkaho": (46.09, -113.80),
    "sapphires-north": (46.41, -113.80),
    "garnet": (46.90, -113.30),
    "garnet-west": (46.87, -113.50),
    "garnet-south": (46.74, -113.30),
    "garnet-east": (46.90, -113.10),
}


def fits():
    table = {}
    for name, point in WINDOWS.items():
        fit = us.floor(*point)
        table[name] = dict(
            bounds=mt.bounds(*point),
            center=point,
            **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m", "basis")},
        )
    return table


def publish_fits():
    table = fits()
    mt.save(OUT / "fits.json", table)
    for name, row in table.items():
        print(name, row["n"], row["r2"], row["floor_m"], row["se_m"])


DNRC = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"
FIELDS = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
COUNTIES = {
    "Missoula": "063",
    "Powell": "077",
    "Lake": "047",
    "Broadwater": "007",
    "Lewis and Clark": "049",
    "Meagher": "059",
    "Madison": "057",
    "Ravalli": "081",
    "Granite": "039",
}
TIGER = "https://www2.census.gov/geo/tiger/TIGER2025/"
ROADS = ["tl_2025_30" + code + "_roads.zip" for code in COUNTIES.values()]
TRIBES = "tl_2025_us_aiannh.zip"
# COUNTYCD coded domain from the DNRC layer, distinct from Census FIPS.
CODES = {
    43: "Broadwater",
    46: "Granite",
    15: "Lake",
    5: "Lewis and Clark",
    25: "Madison",
    47: "Meagher",
    4: "Missoula",
    28: "Powell",
    13: "Ravalli",
}


def bounds(name, pad=0):
    a, b, c, d = mt.bounds(*WINDOWS[name])
    return a - pad, b - pad, c + pad, d + pad


def prepare():
    files = {mt.CACHE / f: TIGER + "ROADS/" + f for f in ROADS}
    files[CACHE / TRIBES] = TIGER + "AIANNH/" + TRIBES
    for name in WINDOWS:
        for t in mt.tiles(bounds(name)):
            path = mt.CACHE / "dem" / f"USGS_13_{t}.tif"
            files[path] = mt.AWS + t + "/" + path.name
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(mt.fetch, files.items()))
    return files


def grid(name):
    return mt.grid(name, WINDOWS[name])


def relief(ds, name, fit):
    w = geometry_window(ds, [transform(mt.project, sh.box(*bounds(name)))])
    return w, mt.relief_mask(ds.read(1, window=w), fit)


def parcels(name):
    params = dict(
        geometry=",".join(map(str, bounds(name))),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where="PropType IN ('Vacant Land','Improved Property')",
    )
    key = hashlib.sha256(str((params, DNRC, FIELDS)).encode()).hexdigest()
    path = CACHE / (name + "-" + key + ".json")
    if path.exists():
        data = json.loads(path.read_bytes())
    else:
        count = mt.query(DNRC, dict(params, f="json", returnCountOnly="true"))["count"]
        rows = []
        # The service may spatially filter after paging. Advance by requested page size.
        for offset in range(0, count + 2000, 2000):
            page = mt.query(
                DNRC,
                dict(
                    params,
                    f="geojson",
                    outFields=FIELDS,
                    orderByFields="OBJECTID ASC",
                    geometryPrecision=8,
                    resultOffset=offset,
                    resultRecordCount=2000,
                ),
            )["features"]
            rows.extend(page)
            if len(rows) >= count:
                break
        data = dict(count=count, features=rows)
    rows = data["features"]
    if len(rows) != data["count"] or len({json.dumps(r, sort_keys=True) for r in rows}) != len(rows):
        raise ValueError((name, len(rows), data["count"]))
    if any(set(r["properties"]) != set(FIELDS.split(",")) for r in rows):
        raise ValueError("Unexpected parcel fields")
    if any(r["properties"]["PropType"] not in ("Improved Property", "Vacant Land") for r in rows):
        raise ValueError("Unexpected classification")
    if not path.exists():
        mt.save(path, data)
    return rows


def acquire(name):
    fit = us.floor(*WINDOWS[name])
    with rasterio.open(grid(name)) as ds:
        if not relief(ds, name, fit)[1].any():
            return [], []
    rows = parcels(name)
    lands = mt.layer("swan5-" + name, bounds(name, 0.025), True)
    print(name, len(rows), len(lands), flush=True)
    return rows, lands


def ready():
    if json.loads((OUT / "fits.json").read_bytes()) != json.loads(json.dumps(fits())):
        raise ValueError("Publish current fits before fetching parcels")
    prepare()


DESIGNATIONS = (
    "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0"
)
ROADLESS = "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/RoadlessDEIS_InventoriedRoadlessAreas_5070_20260126/FeatureServer/26"


def flags(name):
    layers = {}
    for label, url, where in [
        ("wilderness", DESIGNATIONS, "Des_Tp IN ('WA','SW')"),
        ("scenic", DESIGNATIONS, "Des_Tp='NSBV'"),
        ("roadless", ROADLESS, "1=1"),
    ]:
        params = dict(
            geometry=",".join(map(str, bounds(name, 0.025))),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            where=where,
        )
        path = CACHE / (name + "-" + label + ".json")
        if not path.exists():
            n = mt.query(url, dict(params, f="json", returnCountOnly="true"))["count"]
            data = (
                mt.query(url, dict(params, f="geojson", outFields="OBJECTID", maxAllowableOffset=0.00001))[
                    "features"
                ]
                if n
                else []
            )
            if len(data) != n or any(set(f["properties"]) != {"OBJECTID"} for f in data):
                raise ValueError(label)
            mt.save(path, [f["geometry"] for f in data])
        layers[label] = sh.STRtree([project(g) for g in json.loads(path.read_bytes())])
    return layers


def project(g):
    return sh.make_valid(transform(mt.project, sh.geometry.shape(g)))


def tiger(name, file):
    with fiona.open("zip://" + str((mt.CACHE if file in ROADS else CACHE) / file)) as src:
        for f in src.filter(bbox=bounds(name, 0.06)):
            yield f.properties, project(f.geometry)


def private(name, ds, rows, pad, tribes, w, mask, stats):
    ids = [r["properties"]["PARCELID"] for r in rows]
    freq = Counter(ids)
    zone = sh.box(*bounds(name))
    lots, names, shapes = {}, {}, []
    for pid, r in zip(ids, rows):
        if not r["geometry"]:
            continue
        geom = sh.geometry.shape(r["geometry"])
        if not geom.is_valid or geom.is_empty:
            continue
        p = project(geom)
        shapes.append((pid, p))
        if not re.fullmatch(r"\d{17}", pid or "") or freq[pid] != 1:
            continue
        if (
            p.geom_type != "Polygon"
            or not zone.contains(geom.centroid)
            or not sh.box(*ds.bounds).contains(p.buffer(1050))
        ):
            continue
        county = CODES.get(r["properties"]["COUNTYCD"])
        if not county:
            continue
        stats["screened"] += 1
        if len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
            continue
        if any(not p.touches(pad.geometries[j]) for j in pad.query(p, predicate="intersects")):
            stats["public"] += 1
            continue
        stats["private"] += 1
        sub = geometry_window(ds, [p]).intersection(w)
        y, x = int(sub.row_off - w.row_off), int(sub.col_off - w.col_off)
        a = mask[y : y + int(sub.height), x : x + int(sub.width)]
        if not (
            a & geometry_mask([p], a.shape, ds.window_transform(sub), invert=True, all_touched=True)
        ).any():
            continue
        lots[pid] = p
        names[pid] = county
    return lots, names, shapes


def verdict(row):
    """Translate shared terrain decisions into the western calibration schema."""
    c = row["calibration"]
    flags = dict(row["gates"])
    flags["transport"] = flags.pop("cat")
    tier, binding, evidence = discretion.decide(
        dict(
            gates=flags,
            drop=row["drop"],
            return_15_25_m=row["return_15_25_m"],
            active_capacity_days=c["models"][us.CFG["active"]]["days_without_refill"],
        ),
        us.CFG,
    )
    key = {"return": "intermediate", "relief": "vertical"}.get(binding, binding)
    result = dict(tier=tier, binding_gate="floor" if tier == "unverified" else key)
    if evidence:
        result["shortfall"] = dict(
            gate=key,
            value=evidence["measured_m"],
            threshold=evidence["threshold_m"],
            margin=-float(evidence["shortfall_m"]),
        )
    return result


def measure(ds, p, name, fit, group, roads, land, pad, county):
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    # Window fits drive acquisition. A missing window fit cannot be upgraded.
    point = (lat, lon) if fit["floor_m"] is not None else WINDOWS[name]
    fit = us.floor(*point)
    t = west.terrain(ds, p, *point)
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
    row = dict(
        deck="west-us",
        zone=name,
        area=county + ", MT",
        parcel=pid,
        snowrecon_id="MT-" + hashlib.sha256((county + ":" + pid).encode()).hexdigest()[:16].upper(),
        lat=lat,
        lon=lon,
        m2=p.area,
        road_m=p.distance(roads.geometries[roads.nearest(p)]),
        public_adjacent=bool(len(near)),
        usfs_adjacent=any(land[j]["properties"]["Own_Name"] == "USFS" for j in near),
        station=st["ghcn_id"],
        pilot_storm_days=us.storm(st["id"])["snwd"]["interval"],
        **t,
    )
    west.rank(row)
    decision = verdict(row)
    row["calibration"].pop("shortfall", None)
    row["calibration"].update(decision)
    row.update(
        tier=decision["tier"], binding_gate=decision["binding_gate"], passed=decision["tier"] == "pass"
    )
    return row


def neighbors(shapes, group, p):
    box = sh.box(*p.bounds).buffer(450)
    bits = []
    for pid, other in shapes:
        if pid in group or not box.intersects(other):
            continue
        for piece in sh.get_parts(other.boundary.intersection(box)):
            if piece.geom_type == "LineString" and piece.length:
                bits.append(transform(mt.inverse, piece).coords[:])
    return dict(type="MultiLineString", coordinates=bits)


def public_fee(feature):
    return feature["properties"]["Own_Type"] != "PVT"


def run(name):
    fit = us.floor(*WINDOWS[name])
    features, lands = acquire(name)
    land = [f for f in lands if public_fee(f)]
    pad = sh.STRtree([sh.make_valid(transform(mt.project, sh.geometry.shape(f["geometry"]))) for f in land])
    roads = sh.STRtree(
        [p for file in ROADS for a, p in tiger(name, file) if a["MTFCC"] in ("S1100", "S1200", "S1400")]
    )
    tribes = sh.STRtree([p for a, p in tiger(name, TRIBES)])
    layers = flags(name)
    if not len(roads):
        raise ValueError("Missing roads " + name)
    min_relief = us.CFG["minimum_vertical_m"] - us.CFG["discretion_margin_m"]
    stats = Counter(records=len(features), tribal_features=len(tribes))
    cards = []
    best_failed = None
    with rasterio.open(grid(name)) as ds:
        w, mask = relief(ds, name, fit)
        plots, county_by_id, shapes = private(name, ds, features, pad, tribes, w, mask, stats)
        stats["in_mask"] = len(plots)
        raster = ds.read(1)
        print(name, "lots", len(plots), flush=True)
        for group in mt.assemblies(plots):
            stats["singles" if len(group) == 1 else "assemblies"] += 1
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
            if not samples.size or float(samples.max()) - float(samples.min()) < min_relief:
                stats["relief_reject"] += 1
                continue
            stats["routed"] += 1
            county = ", ".join(sorted({county_by_id[k] for k in group}))
            row = measure(ds, p, name, fit, group, roads, land, pad, county)
            row.update(
                {k: bool(len(tree.query(p, predicate="dwithin", distance=50))) for k, tree in layers.items()}
            )
            stats[row["tier"]] += 1
            if row["tier"] == "fail":
                stats["bind_" + row["binding_gate"]] += 1
                if best_failed is None or row["score"] > best_failed[0]["score"]:
                    best_failed = (row, p, group)
                continue
            row.update(
                geometry=transform(mt.inverse, p).__geo_interface__,
                neighbors=neighbors(shapes, group, p),
            )
            cards.append(row)
    # Keep one explicitly rejected example per routed window for the audit view.
    if best_failed:
        row, p, group = best_failed
        row.update(
            geometry=transform(mt.inverse, p).__geo_interface__,
            neighbors=neighbors(shapes, group, p),
        )
        cards.append(row)
    print(name, stats, flush=True)
    result = dict(
        stats=stats,
        rows=cards,
    )

    return result


TIERS = ("pass", "discretion", "near", "unverified", "fail")


def pass_sites(rows):
    """Connected components by shared parcel, including transitive assemblies."""
    sites = []
    for row in rows:
        if not row["passed"]:
            continue
        ids = set(row["parcel"].split("+"))
        related = [s for s in sites if ids & s]
        sites = [s for s in sites if not ids & s]
        sites.append(ids.union(*related))
    return sorted(sorted(group) for group in sites)


def publish(results):
    table = json.loads((OUT / "fits.json").read_bytes())
    rows = []
    stats = {}
    counts = Counter()
    for name in WINDOWS:
        result = results[name]
        stats[name] = result["stats"]
        counts.update(stats[name])
        rows.extend(result["rows"])
    rows.sort(key=lambda r: (TIERS.index(r["tier"]), -r["score"], r["parcel"]))
    sites = pass_sites(rows)
    summary = dict(screened=counts["screened"], passes=counts["pass"], distinct_pass_sites=len(sites))
    report = dict(
        fits=table, windows=stats, totals=counts, tiers={k: counts[k] for k in TIERS}, sites=sites, **summary
    )
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "index.json", dict(rows=rows, **summary))
    print(counts, sites)


def build():
    from concurrent.futures import ProcessPoolExecutor

    ready()
    with ProcessPoolExecutor(3) as pool:
        results = {}
        keys = list(WINDOWS)
        for group in (keys[:8], keys[8:14], keys[14:18], keys[18:21], keys[21:]):
            results.update(zip(group, pool.map(run, group)))
    publish(results)


if __name__ == "__main__":
    {"fits": publish_fits, "build": build}[sys.argv[1]]()
