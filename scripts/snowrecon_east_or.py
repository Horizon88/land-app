"""Eastern Oregon mountain windows.

Run python scripts/snowrecon_east_or.py /path/to/empty-cache with main's requirements.
Use a fresh external directory when windows, sources or GIS versions change.
The 3DEP mosaics, ID-only parcel responses and intermediate rows stay there.
Only the selected deck and aggregate counts are published.
"""

import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import fiona
import numpy as np
import rasterio
import requests
import shapely as sh
import snowrecon_bitterroot as br
import snowrecon_inholdings as west
import snowrecon_snowline as snow
import snowrecon_us_gates as us
from shapely.geometry import box, shape
from shapely.ops import transform

WINDOWS = {
    "Union": (-118.65, 44.97, -117.85, 45.55),
    "Grant": (-119.52, 44.33, -118.25, 44.93),
    "Wallowa": (-117.86, 45.08, -117.02, 45.55),
    "Baker": (-118.58, 44.54, -117.12, 45.15),
    "Harney": (-119.04, 42.32, -118.36, 43.11),
}
SOURCES = {
    "Union": (
        "https://services2.arcgis.com/V8IPEyZH8kw6EljL/arcgis/rest/services/694_82_Taxlots/FeatureServer/1",
        "OBJECTID",
        "MapTaxlot,ORTaxlot",
    ),
    "Grant": (
        "https://services6.arcgis.com/J5UstI05FoSIiaxY/arcgis/rest/services/Taxlots7_13_26/FeatureServer/0",
        "FID",
        "MapTaxlot",
    ),
    "Wallowa": (
        "https://services8.arcgis.com/IMdJDKFYUN1k5T2P/arcgis/rest/services/Taxlots_Public/FeatureServer/0",
        "OBJECTID",
        "OBJECTID,Taxlot",
    ),
    "Baker": (
        "https://services3.arcgis.com/QNL6ESLaMOiSE2DQ/arcgis/rest/services/Baker_County_Oregon_Taxlot_Shapefile/FeatureServer/0",
        "FID",
        "MapTaxlot",
    ),
    "Harney": (
        "https://services3.arcgis.com/e3KSI9Py4B7m3xu6/arcgis/rest/services/02_arcgis_online_Address_and_Tax_Lots_1/FeatureServer/1",
        "OBJECTID",
        "MapTaxlot",
    ),
}


def query(county, pad):
    path = CACHE / (county + (".pad" if pad else ".lots"))

    url, order, fields = SOURCES[county]
    bounds = box(*WINDOWS[county])
    if pad:
        url, order, fields = west.PAD, "OBJECTID", "Own_Name"
        bounds = bounds.buffer(0.1)
    params = {
        "geometry": ",".join(map(str, bounds.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "outSR": 4326,
        "where": "1=1",
        "outFields": fields,
        "orderByFields": order,
        "resultRecordCount": 500,
        "geometryPrecision": 7,
        "f": "geojson",
    }
    if pad:
        params["maxAllowableOffset"] = 0.00002
    total = requests.get(
        url + "/query",
        params={
            **{k: params[k] for k in ("geometry", "geometryType", "inSR", "where")},
            "f": "json",
            "returnCountOnly": "true",
        },
        timeout=120,
    ).json()["count"]
    if path.exists():
        cached = json.loads(path.read_bytes())
        if len(cached) == total:
            return cached
    rows = []
    while True:
        res = requests.get(
            url + "/query", params=dict(params, resultOffset=len(rows)), timeout=150
        )
        res.raise_for_status()
        page = res.json()
        if "features" not in page:
            raise ValueError(page.get("error"))
        rows.extend(page["features"])
        print(path, len(rows), flush=True)
        if not (
            page.get("exceededTransferLimit")
            or page.get("properties", {}).get("exceededTransferLimit")
        ):
            break
        if not page["features"] or len(rows) > 60000:
            raise ValueError("pagination")
    if len(rows) != total:
        raise ValueError("incomplete inventory")
    path.write_text(json.dumps(rows))
    return rows


# Main supplies all thresholds except the discretion margin until it lands.
CFG = json.loads(Path(__file__).with_suffix(".json").read_bytes()) | us.CFG
OUT = west.DOCS / "snowrecon_us" / "east-or"


@lru_cache(maxsize=1)
def observations():
    from collections import defaultdict
    from datetime import timedelta
    from statistics import mean

    sites = snow.snotel_sites()
    positions = {
        s["stationTriplet"]: (s["latitude"], s["longitude"])
        for s in sites
        if any(
            box(*b).buffer(1).contains(sh.Point(s["longitude"], s["latitude"]))
            for b in WINDOWS.values()
        )
    }
    # The regional_us branch of noaa() enforces the unique AWDB match.
    rows = {k: {"point": p, "region": "Wallowas"} for k, p in positions.items()}
    matches = defaultdict(list)
    for _, (key, elev, triplet) in snow.noaa(rows, sites):
        if triplet in positions:
            matches[triplet].append((key, elev))

    def load(item):
        triplet, ((key, elev),) = item
        data = snow.ghcn((key, elev))
        daily = data[2]
        gaps = []
        months = CFG["winter_months"]
        for year in range(snow.END - snow.SEASONS + 1, snow.END + 1):
            days = sorted(
                d
                for d in daily
                if d.month in months and d.year + (d.month == months[0]) == year
            )
            if len(days) < CFG["min_winter_days"]:
                continue
            last = prev = None
            rising = False
            for d in days:
                if prev is None or d - prev != timedelta(days=1):
                    last, rising, prev = None, False, d
                    continue
                gain = daily[d] - daily[prev] >= CFG["snwd_gain_cm"]
                if gain and not rising:
                    if last:
                        gaps.append((d - last).days)
                    last = d
                rising, prev = gain, d
        return key, (
            positions[triplet],
            snow.metric(data),
            round(mean(gaps), 2) if gaps else None,
        )

    with ThreadPoolExecutor(5) as pool:
        return dict(
            pool.map(load, [(t, x) for t, x in sorted(matches.items()) if len(x) == 1])
        )


D_STAR = json.loads((west.ROOT / "data/snowrecon_snowline.json").read_bytes())[
    "calibration"
]["D_star"]


def weather(lat, lon, sites):
    distances = {k: snow.distance((lat, lon), s[0]) for k, s in sites.items()}
    nearby = [
        s[1] for k, s in sites.items() if distances[k] <= CFG["radius_km"] and s[1]
    ]
    floor, se = snow.crossing(snow.fit(nearby), D_STAR, "elev_m")
    station = min((k for k, s in sites.items() if s[2]), key=distances.get)
    return {
        "station": station,
        "station_km": round(distances[station], 1),
        "pilot_storm_days": sites[station][2],
        "floor_stations": len(nearby),
        "floor_m": floor,
        "se_m": se,
    }


def capacity(area, drop, model):
    if not drop:
        return 0.0
    length = drop / math.tan(math.radians(CFG["angle_deg"]))
    return (
        area
        * CFG["usable"]
        / (CFG["models"][model]["guests"] * CFG["laps"] * CFG["track_m"] * length)
    )


def decide(v):
    """Use western cat transport. Near misses never turn into passes."""
    target = CFG["minimum_return_m"]
    above = v["vert_above_snowline_m"]
    days = v["capacity_days"]
    minimum = CFG["minimum_vertical_m"]
    floor = None if above is None else above >= minimum and v["ski_ac_above_floor"] > 0
    gates = {
        "floor": floor,
        "road": v["road_m"] <= CFG["road_limit_m"],
        "steep": not v["steep_sustained"],
        "intermediate": v["return_15_25_m"] >= target,
        "cat": v["cat"]["feasible"],
        "capacity": None if days is None else days >= CFG["capacity_target_days"],
        "vertical": v["drop"] >= minimum,
    }
    failed = [k for k, b in gates.items() if b is False]
    unknown = [k for k, b in gates.items() if b is None]
    binding = next(iter(failed or unknown), None)
    measurements = {
        "floor": (above, minimum),
        "vertical": (v["drop"], minimum),
        "intermediate": (v["return_15_25_m"], target),
    }
    # A small measured miss cannot verify missing snow or capacity evidence.
    shortfall = None
    if not failed:
        tier = "unverified" if unknown else "pass"
    elif len(failed) != 1:
        tier = "fail"
    elif binding in measurements and (floor is None or v["ski_ac_above_floor"] > 0):
        measured, cutoff = measurements[binding]
        delta = cutoff - measured
        tier = "fail"
        if 0 < delta <= CFG["discretion_margin_m"]:
            shortfall = delta
            if unknown:
                tier = "unverified"
                binding = unknown[0]
            else:
                tier = "discretion"
    elif (
        not unknown
        and binding == "capacity"
        and days >= CFG["near_capacity_ratio"] * CFG["capacity_target_days"]
    ):
        tier = "near"
    else:
        tier = "fail"
    v.update(
        gates=gates,
        passed=tier == "pass",
        tier=tier,
        binding_gate=binding,
        shortfall_m=shortfall,
        floor_verdict={True: "pass", False: "fail", None: "unverified"}[floor],
        return_tier="pass" if gates["intermediate"] else tier,
    )


def band(v, ds, p):
    """Keep whole-parcel pilot days separate from the snow-covered capacity gate."""
    w = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
    grid = ds.window_transform(w)
    z = ds.read(1, window=w)
    inside = west.geometry_mask([p], z.shape, grid, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, grid.a))))
    lo, hi = CFG["ski_degrees"]
    ski = inside & (slope >= lo) & (slope <= hi)
    low, high = float(z[inside].min()), float(z[inside].max())
    area = grid.a**2
    v["pilot_capacity_days"] = round(
        capacity(float(ski.sum()) * area, high - low, "commercial_cat"), 2
    )
    floor = v["floor_m"]
    drop = ac = days = None
    if floor is not None:
        drop = max(0.0, high - max(low, floor))
        covered = float((ski & (z >= floor)).sum()) * area
        ac = covered / west.ACRE
        days = capacity(covered, drop, CFG["active"])
    v.update(vert_above_snowline_m=drop, ski_ac_above_floor=ac, capacity_days=days)


FIPS = {
    "Union": "41061",
    "Grant": "41023",
    "Baker": "41001",
    "Wallowa": "41063",
    "Harney": "41025",
}


def roads(county):
    file = "tl_2025_" + FIPS[county] + "_roads.zip"
    path = br.fetch(file, br.ROADS.rsplit("/", 1)[0] + "/" + file)
    with fiona.open("zip://" + str(path.resolve())) as src:
        return sh.STRtree(
            [
                transform(br.forward, shape(x.geometry))
                for x in src
                if x.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            ]
        )


def mosaic(county):
    from rasterio.warp import Resampling, reproject

    path = CACHE / (county + ".tif")
    if path.exists():
        return path
    bounds = box(*WINDOWS[county]).buffer(0.06)
    if county == "Wallowa":
        # Keep the eastern edge on the degree seam while allowing a wider northern halo.
        bounds = bounds.intersection(box(-119, 45, -117, 46))
    x, y, e, n = transform(br.forward, bounds).bounds
    grid = rasterio.transform.from_origin(x, n, 20, 20)
    z = np.full(
        (math.ceil((n - y) / 20), math.ceil((e - x) / 20)), np.nan, dtype="float32"
    )
    for north in range(math.ceil(bounds.bounds[1]), math.ceil(bounds.bounds[3]) + 1):
        for w in range(math.ceil(-bounds.bounds[2]), math.ceil(-bounds.bounds[0]) + 1):
            tile = f"n{north}w{w}"
            src = br.fetch(tile + ".tif", br.AWS + tile + "/USGS_13_" + tile + ".tif")
            with rasterio.open(src) as ds:
                reproject(
                    rasterio.band(ds, 1),
                    z,
                    dst_transform=grid,
                    dst_crs=br.UTM,
                    dst_nodata=np.nan,
                    init_dest_nodata=False,
                    resampling=Resampling.bilinear,
                )
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        crs=br.UTM,
        transform=grid,
        width=z.shape[1],
        height=z.shape[0],
        count=1,
        dtype=z.dtype,
        nodata=np.nan,
        tiled=True,
    ) as ds:
        ds.write(z, 1)
    return path


def legacy():
    return {
        f["properties"]["id"]: br.projected(f)
        for f in json.loads((west.DOCS / "snowrecon_plots.geojson").read_bytes())[
            "features"
        ]
        if f["properties"]["deck"] == "orid"
    }


def group(county, lon, lat):
    """Approximate search windows only, including separately labeled southern Baker."""
    if county == "Grant":
        return "Blue Mountains"
    if county == "Harney":
        return "Steens"
    if county == "Baker" and lat < 44.8:
        return "Baker foothills"
    if county == "Wallowa" or (county == "Baker" and lon >= -117.8):
        return "Wallowas"
    return "Elkhorn / Blue"


def inventory(county):
    zone = box(*WINDOWS[county])
    fee = [
        (f["properties"]["Own_Name"], p)
        for f in query(county, True)
        for p in sh.get_parts(br.projected(f))
    ]
    tree = sh.STRtree([g for _, g in fee])
    old = legacy()
    lots, overlap, ambiguous = {}, {}, set()
    for f in query(county, False):
        a = f["properties"]
        if not f["geometry"]:
            continue
        if county == "Wallowa":
            if not re.fullmatch("[0-9]+", a["Taxlot"] or ""):
                continue
            pid = f"{a['OBJECTID']}-{a['Taxlot']}"
        else:
            pid = a["MapTaxlot"]
            if not re.fullmatch("[0-9]{2}[NS][0-9]{2}V?E[A-Z0-9]*[0-9]{3}", pid or ""):
                continue
        if county == "Union" and not (a["ORTaxlot"] or "").startswith("31"):
            continue
        g = br.projected(f)
        if (
            not zone.contains(transform(br.inverse, g.centroid))
            or g.area < 40 * west.ACRE
        ):
            continue
        known = [
            k
            for k, p in old.items()
            if g.intersection(p).area > 0.01 * min(g.area, p.area)
        ]
        if known:
            overlap[pid] = known
            continue
        if g.geom_type != "Polygon":
            continue
        if sum(g.intersection(fee[j][1]).area for j in tree.query(g)) > 0.01 * g.area:
            continue
        if pid in lots:
            ambiguous.add(pid)
        lots[pid] = g
    for pid in ambiguous:
        del lots[pid]
    print(county, len(lots), overlap, flush=True)
    return lots, tree, fee, overlap


def rank(v):
    return (
        ("pass", "discretion", "near", "unverified", "fail").index(v["tier"]),
        sum(x is not True for x in v["gates"].values()),
        v["return_tier"] != "pass",
        v["steep_sustained"],
        v["floor_verdict"] == "fail",
        v["drop"] < 250,
        not (v["usfs_adjacent"] or v["blm_adjacent"]),
        v["road_m"] > 100,
        -v["high"],
        # Keep historical whole-metre ranking ties for overlapping alternatives.
        # Gate decisions and shortfalls use the original measurements.
        -math.floor(v["return_15_25_m"]),
        -v["pilot_capacity_days"],
        v["snowrecon_id"],
    )


def scan(county):
    lots, tree, fee, overlap = inventory(county)
    network = roads(county)
    sites = observations()
    counts = {}
    rows = []
    with rasterio.open(mosaic(county)) as ds:
        for ids, g in br.candidates(lots):
            geom = br.geo(g)
            p = west.to_metres(shape(geom), br.UTM)
            center = west.from_metres(p.centroid, br.UTM)
            area = group(county, center.x, center.y)
            count = counts.setdefault(
                area,
                {"singles": 0, "pairs": 0, "missing": 0, "relief": 0, "prefiltered": 0},
            )
            if not box(*ds.bounds).contains(p.buffer(60)):
                count["missing"] += 1
                continue
            window = west.geometry_window(ds, [p])
            inside = west.geometry_mask(
                [p],
                (window.height, window.width),
                ds.window_transform(window),
                invert=True,
            )
            z = ds.read(1, window=window)[inside]
            if not z.size or not np.isfinite(z).all():
                count["missing"] += 1
                continue
            count["singles" if len(ids) == 1 else "pairs"] += 1
            # A sub-threshold total relief also caps the return and above-floor
            # vertical. It cannot clear all other gates for a single exception.
            if float(z.max()) - float(z.min()) < CFG["minimum_vertical_m"]:
                continue
            count["relief"] += 1
            agencies = {
                fee[j][0] for j in tree.query(p, predicate="dwithin", distance=50)
            }
            row = dict(
                snowrecon_id="EOR-" + FIPS[county] + "-" + "-".join(ids),
                deck="east-or",
                county=county,
                area=area + ", " + county + " Co., OR",
                parcel=" + ".join(ids),
                m2=round(p.area),
                lat=round(center.y, 6),
                lon=round(center.x, 6),
                road_m=math.ceil(br.distance(network, p)),
                public_adjacent=bool(agencies),
                usfs_adjacent="USFS" in agencies,
                blm_adjacent="BLM" in agencies,
                geometry=geom,
                **weather(center.y, center.x, sites),
            )
            band(row, ds, p)
            if (
                row["floor_m"] is not None
                and row["vert_above_snowline_m"]
                < CFG["minimum_vertical_m"] - CFG["discretion_margin_m"]
            ):
                count["prefiltered"] += 1
                continue
            rows.append(row)
    print(county, counts, flush=True)
    (CACHE / (county + ".queue")).write_text(
        json.dumps({"rows": rows, "counts": counts, "overlap": overlap})
    )


def analyze(job):
    path, rows = job
    with rasterio.open(path) as ds:
        for v in rows:
            g = west.to_metres(shape(v["geometry"]), br.UTM)
            terrain = west.terrain(ds, g, v["lat"], v["lon"])
            del terrain["calibration"]
            v.update(terrain)
            # The legacy Western helper floors both measures. Integer gate
            # thresholds allow this cheap rejection before exact remeasurement.
            decide(v)
            if v["tier"] != "fail":
                window = west.geometry_window(ds, [g], pad_x=2, pad_y=2)
                grid = ds.window_transform(window)
                z = ds.read(1, window=window, masked=True).filled(np.nan)
                inside = west.geometry_mask([g], z.shape, grid, invert=True)
                v["drop"] = float(z[inside].max()) - float(z[inside].min())
                v["return_15_25_m"] = float(
                    west.segment_return(z, inside, grid.a, local=g, dst=grid)
                )
                decide(v)
    return rows


def evaluate(county):
    from concurrent.futures import ProcessPoolExecutor

    data = json.loads((CACHE / (county + ".queue")).read_bytes())
    rows = data["rows"]
    jobs = [(mosaic(county), rows[i : i + 8]) for i in range(0, len(rows), 8)]
    results = []
    with ProcessPoolExecutor(4) as pool:
        for batch in pool.map(analyze, jobs):
            results.extend(batch)
            if len(results) % 80 == 0:
                print(county, len(results), flush=True)
    data["rows"] = results
    (CACHE / (county + ".results")).write_text(json.dumps(data, allow_nan=False))


def publish_neighbors(cards):
    """Clip actual cadastral edges, including small lots and assembly seams."""
    folder = OUT / "neighbors"
    folder.mkdir(exist_ok=True, parents=True)
    for county in WINDOWS:
        selected = [v for v in cards if v["county"] == county]
        if not selected:
            continue
        features = json.loads((CACHE / (county + ".lots")).read_bytes())
        lines = [shape(f["geometry"]).boundary for f in features if f.get("geometry")]
        tree = sh.STRtree(lines)
        for v in selected:
            p = west.to_metres(shape(v["geometry"]), br.UTM)
            clip = p.envelope.buffer(750)
            hits = tree.query(west.from_metres(clip, br.UTM))
            local = west.to_metres(tree.geometries[sorted(hits)], br.UTM)
            edges = sh.line_merge(sh.union_all(sh.intersection(local, clip)))
            parts = [
                l
                for l in sh.get_parts(edges)
                if l.length > 0.1 and l.geom_type == "LineString"
            ]
            if not parts:
                raise ValueError(v["snowrecon_id"])
            boundary = br.geo(sh.MultiLineString(parts).simplify(0.6))
            (folder / (v["snowrecon_id"] + ".json")).write_text(
                json.dumps(boundary, allow_nan=False, separators=(",", ":")) + "\n"
            )


def publish():
    from collections import Counter

    cards, counts, overlap = [], {}, {}
    for county in WINDOWS:
        data = json.loads((CACHE / (county + ".results")).read_bytes())
        for row in data["rows"]:
            decide(row)
        counts[county] = data["counts"]
        overlap[county] = data["overlap"]
        used = set()
        for area, count in counts[county].items():
            rows = [v for v in data["rows"] if v["area"].startswith(area + ",")]
            count["tiers"] = dict(Counter(v["tier"] for v in rows))
            count["published"] = 0
            for v in sorted(rows, key=rank):
                ids = set(v["parcel"].split(" + "))
                if v["tier"] == "fail" or (v["tier"] == "unverified" and ids & used):
                    continue
                used.update(ids)
                v["score"] = None
                cards.append(v)
                count["published"] += 1
    cards.sort(
        key=lambda v: (v["tier"] == "unverified", "foothills" in v["area"], rank(v))
    )
    for i, v in enumerate(cards, 1):
        v["deck_rank"] = i
    OUT.mkdir(exist_ok=True, parents=True)
    publish_neighbors(cards)
    wanted = {v["snowrecon_id"] for v in cards}
    for path in (OUT / "neighbors").glob("*.json"):
        if path.stem not in wanted:
            path.unlink()
    out = {"screened": counts, "also_in": overlap, "rows": cards}
    (OUT / "index.json").write_text(
        json.dumps(out, allow_nan=False, separators=(",", ":")) + "\n"
    )
    print(counts, len(cards))


if __name__ == "__main__":
    CACHE = br.CACHE = Path(sys.argv[1]).resolve()
    CACHE.mkdir(exist_ok=True, parents=True)
    for county in WINDOWS:
        scan(county)
        evaluate(county)
    publish()
