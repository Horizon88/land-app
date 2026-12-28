"""Warner Mountains and East Cascades.

Run python scripts/snowrecon_warners.py /path/to/empty-cache with main's requirements.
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

WINDOWS = {
    "Chelan": (-120.93, 47.32, -120.38, 47.91),
    "Kittitas": (-121.38, 47.09, -120.68, 47.51),
    "Lake": (-120.43, 42.0, -119.79, 42.53),
    "Modoc": (-120.44, 41.21, -119.99, 42.0),
    "Deschutes": (-121.91, 43.66, -121.46, 44.38),
    "Klamath": (-122.24, 42.17, -121.69, 43.59),
    "Okanogan": (-120.75, 48.20, -120.05, 48.88),
}
WA = (
    "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0",
    "OBJECTID",
    "ORIG_PARCEL_ID",
)
SOURCES = {
    "Chelan": WA,
    "Kittitas": WA,
    "Lake": (
        "https://services.arcgis.com/H6Mh1bySxR4oHx6x/arcgis/rest/services/LakeCoTaxlots/FeatureServer/0",
        "OBJECTID",
        "MapTaxlot",
    ),
    "Modoc": (
        "https://bz1uwWPKUInZBK94.svcs5.arcgis.com/bz1uwWPKUInZBK94/arcgis/rest/services/CA_Statewide_Parcels_Public_view/FeatureServer/0",
        "OBJECTID",
        "PARCEL_APN",
    ),
    "Deschutes": (
        "https://services1.arcgis.com/znO8Hz1SuVVohYhZ/arcgis/rest/services/Taxlots/FeatureServer/0",
        "OBJECTID",
        "TAXLOT",
    ),
    "Klamath": (
        "https://services.arcgis.com/H6Mh1bySxR4oHx6x/arcgis/rest/services/KC_TaxlotPolys/FeatureServer/0",
        "OBJECTID",
        "MAPTAXLOT_",
    ),
    "Okanogan": WA,
}
FIPS = {
    "Chelan": "53007",
    "Kittitas": "53037",
    "Lake": "41037",
    "Modoc": "06049",
    "Deschutes": "41017",
    "Klamath": "41035",
    "Okanogan": "53047",
}
STATE = {"41": "OR", "06": "CA", "53": "WA"}
UTM = 32610
DEM_CACHE = Path.home() / ".cache/snowrecon/us/dem"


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
        "where": "UPPER(COUNTYNAME)='MODOC'"
        if not pad and county == "Modoc"
        else "1=1",
        "outFields": fields,
        "orderByFields": order,
        "resultRecordCount": 500,
        "geometryPrecision": 7,
        "f": "geojson",
    }
    if not pad and SOURCES[county] == WA:
        params["where"] = f"COUNTY_NM='{int(FIPS[county][2:])}'"
    if pad and county != "Lake":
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


# Main takes precedence once the shared config includes the discretion margin.
CFG = json.loads(Path(__file__).with_suffix(".json").read_bytes()) | us.CFG
OUT = west.DOCS / "snowrecon_us" / "warners-east-cascades"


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
    # Include California SNOTEL for the Warner window, with the same fit rules.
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
    # No exception for multiple misses, missing evidence or zero skiable area.
    shortfall = None
    if not failed:
        tier = "unverified" if unknown else "pass"
    elif (
        failed == ["intermediate"]
        and "floor" in unknown
        and target - v["return_15_25_m"] <= CFG["discretion_margin_m"]
    ):
        # A short return inside the margin still needs snow evidence.
        tier = "unverified"
        binding = "floor"
        shortfall = target - v["return_15_25_m"]
    elif len(failed) != 1 or unknown:
        tier = "fail"
    elif binding in measurements and v["ski_ac_above_floor"] > 0:
        measured, cutoff = measurements[binding]
        delta = cutoff - measured
        tier = "fail"
        if 0 < delta <= CFG["discretion_margin_m"]:
            tier = "discretion"
            shortfall = delta
    elif (
        binding == "capacity"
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


def roads(county):
    file = "tl_2025_" + FIPS[county] + "_roads.zip"
    path = br.fetch(file, br.ROADS.rsplit("/", 1)[0] + "/" + file)
    with fiona.open("zip://" + str(path.resolve())) as src:
        segments = [
            shape(x.geometry)
            for x in src
            if x.properties["MTFCC"] in ("S1100", "S1200", "S1400")
        ]
        return sh.STRtree(west.to_metres(segments, UTM))


def mosaic(county):
    from rasterio.warp import Resampling, reproject

    path = CACHE / (county + ".tif")
    if path.exists():
        return path
    bounds = box(*WINDOWS[county]).buffer(0.06)
    x, y, e, n = west.to_metres(bounds, UTM).bounds
    grid = rasterio.transform.from_origin(x, n, 20, 20)
    z = np.full(
        (math.ceil((n - y) / 20), math.ceil((e - x) / 20)), np.nan, dtype="float32"
    )
    for north in range(math.ceil(bounds.bounds[1]), math.ceil(bounds.bounds[3]) + 1):
        for w in range(math.ceil(-bounds.bounds[2]), math.ceil(-bounds.bounds[0]) + 1):
            tile = f"n{north}w{w}"
            name = "USGS_13_" + tile + ".tif"
            src = DEM_CACHE / name
            if not src.exists():
                import subprocess

                DEM_CACHE.mkdir(exist_ok=True, parents=True)
                tmp = src.with_suffix(".download")
                subprocess.run(
                    [
                        "curl",
                        "-fsSL",
                        "--retry",
                        "3",
                        br.AWS + tile + "/" + name,
                        "-o",
                        str(tmp),
                    ],
                    check=True,
                )
                tmp.replace(src)
            with rasterio.open(src) as ds:
                reproject(
                    rasterio.band(ds, 1),
                    z,
                    dst_transform=grid,
                    dst_crs=UTM,
                    dst_nodata=np.nan,
                    init_dest_nodata=False,
                    resampling=Resampling.bilinear,
                )
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        crs=UTM,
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


def geo(g):
    geographic = west.from_metres(g, UTM)
    # A shared UTM vertex can drift a few ulps on inverse projection.
    if not geographic.is_valid and geographic.geom_type in ("Polygon", "MultiPolygon"):
        geographic = geographic.buffer(0)
    return json.loads(sh.to_geojson(sh.set_precision(geographic, 1e-7)))


def projected(ft):
    return west.to_metres(shape(ft["geometry"]), UTM).buffer(0)


def group(county):
    return "Warners" if county in ("Lake", "Modoc") else "East Cascades"


def inventory(county):
    zone = box(*WINDOWS[county])
    fee_features = query(county, True)
    # The Lake buffer also returns a sub-metre BLM sliver in California
    # (PAD-US 2027, northern edge 41.997488). The service emits null geometry.
    missing = [
        f["properties"]["Own_Name"] for f in fee_features if not f.get("geometry")
    ]
    if missing and (county != "Lake" or missing != ["BLM"]):
        raise ValueError("Missing PAD-US geometry")
    fee = [
        (f["properties"]["Own_Name"], p)
        for f in fee_features
        if f.get("geometry")
        for p in sh.get_parts(projected(f))
    ]
    tree = sh.STRtree([g for _, g in fee])
    # Skip expensive polygon intersections where the fee polygon covers the
    # entire lot or misses it, including large national forest geometries.
    sh.prepare(tree.geometries)
    lots, ambiguous = {}, set()
    features = [f for f in query(county, False) if f.get("geometry")]
    polygons = sh.buffer(
        west.to_metres([shape(f["geometry"]) for f in features], UTM), 0
    )
    eligible = (sh.area(polygons) >= 40 * west.ACRE) & sh.contains(
        zone, west.from_metres(sh.centroid(polygons), UTM)
    )
    for index in np.flatnonzero(eligible):
        f = features[index]
        a = f["properties"]
        pid = str(a[SOURCES[county][2]] or "").strip()
        if not re.fullmatch(r"[A-Z0-9-]{5,32}", pid) or not re.search(r"\d{3}", pid):
            continue
        g = polygons[index]
        if g.geom_type != "Polygon":
            continue
        neighbors = tree.geometries[tree.query(g)]
        if sh.covers(neighbors, g).any():
            continue
        intersecting = neighbors[sh.intersects(neighbors, g)]
        if sum(g.intersection(p).area for p in intersecting) > 0.01 * g.area:
            continue
        if pid in lots:
            ambiguous.add(pid)
        lots[pid] = g
    for pid in ambiguous:
        del lots[pid]
    print(county, len(lots), flush=True)
    return lots, tree, fee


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
        # Preserve original whole-metre ranking ties when deduplicating
        # assemblies. Gate decisions and published measurements use full precision.
        -math.floor(v["return_15_25_m"]),
        -v["pilot_capacity_days"],
        v["snowrecon_id"],
    )


def scan(county):
    lots, tree, fee = inventory(county)
    network = roads(county)
    sites = observations()
    counts = {}
    rows = []
    with rasterio.open(mosaic(county)) as ds:
        for ids, g in br.candidates(lots):
            geom = geo(g)
            p = west.to_metres(shape(geom), UTM)
            center = west.from_metres(p.centroid, UTM)
            area = group(county)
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
            display_crs = west.local_crs(shape(geom))
            display = west.to_metres(shape(geom), display_crs)
            center = west.from_metres(display.centroid, display_crs)
            row = dict(
                snowrecon_id="WEC-" + FIPS[county] + "-" + "-".join(ids),
                deck="warners-east-cascades",
                county=county,
                area=area + ", " + county + " Co., " + STATE[FIPS[county][:2]],
                parcel=" + ".join(ids),
                m2=round(display.area),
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
        json.dumps({"rows": rows, "counts": counts})
    )


def analyze(job):
    path, rows = job
    with rasterio.open(path) as ds:
        for v in rows:
            g = west.to_metres(shape(v["geometry"]), UTM)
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


def covered_return(v):
    """Additional route diagnostic. Keep the calibrated whole-lot gate unchanged."""
    from rasterio.features import shapes

    if v["floor_m"] is None:
        return None
    p = projected(v)
    with rasterio.open(mosaic(v["county"])) as ds:
        window = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
        grid = ds.window_transform(window)
        z = ds.read(1, window=window, masked=True).filled(np.nan)
    above = z >= v["floor_m"]
    # Clip entire chords to the covered cells. The start mask alone only
    # restricts the first point of each descent.
    limit = p.intersection(
        sh.union_all(
            [
                shape(g)
                for g, _ in shapes(above.astype("uint8"), mask=above, transform=grid)
            ]
        )
    )
    inside = west.geometry_mask([p], z.shape, grid, invert=True)
    return float(west.segment_return(z, inside & above, grid.a, local=limit, dst=grid))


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
            p = west.to_metres(shape(v["geometry"]), UTM)
            clip = p.envelope.buffer(750)
            hits = tree.query(west.from_metres(clip, UTM))
            local = west.to_metres(tree.geometries[sorted(hits)], UTM)
            edges = sh.line_merge(sh.union_all(sh.intersection(local, clip)))
            parts = [
                l
                for l in sh.get_parts(edges)
                if l.length > 0.1 and l.geom_type == "LineString"
            ]
            if not parts:
                raise ValueError(v["snowrecon_id"])
            boundary = geo(sh.MultiLineString(parts).simplify(0.6))
            (folder / (v["snowrecon_id"] + ".json")).write_text(
                json.dumps(boundary, allow_nan=False, separators=(",", ":")) + "\n"
            )


def publish():
    from collections import Counter

    cards, counts = [], {}
    for county in WINDOWS:
        data = json.loads((CACHE / (county + ".results")).read_bytes())
        for row in data["rows"]:
            decide(row)
        counts[county] = data["counts"]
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
    cards.sort(key=rank)
    for i, v in enumerate(cards, 1):
        v["deck_rank"] = i
        v["covered_return_m"] = covered_return(v)
    OUT.mkdir(exist_ok=True, parents=True)
    publish_neighbors(cards)
    wanted = {v["snowrecon_id"] for v in cards}
    for path in (OUT / "neighbors").glob("*.json"):
        if path.stem not in wanted:
            path.unlink()
    out = {"screened": counts, "rows": cards}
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
