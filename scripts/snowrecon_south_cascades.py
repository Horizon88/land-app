"""South Cascades mountain windows.

Run python scripts/snowrecon_south_cascades.py /path/to/empty-cache with main's requirements.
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
    "Klickitat": (-121.64, 45.68, -121.01, 46.29),
    "Skamania": (-121.93, 45.62, -121.49, 46.36),
    "Yakima": (-121.6, 46.24, -120.76, 46.96),
    "Hood River": (-121.81, 45.29, -121.37, 45.72),
    "Wasco": (-121.6, 45.13, -121.04, 45.7),
}
WA = (
    "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0",
    "OBJECTID",
    "ORIG_PARCEL_ID",
)

HOOD = "https://services7.arcgis.com/xtfQPw7zwSRPkcfN/arcgis/rest/services/"
SOURCES = {
    "Yakima": WA,
    "Klickitat": WA,
    "Skamania": WA,
    "Hood River": (
        HOOD + "Tax_Lot_Parcels_Public/FeatureServer/54",
        "OBJECTID",
        "MAPTAXLOT",
    ),
    "Wasco": (
        "https://public.co.wasco.or.us/gisserver/rest/services/Taxlots/MapServer/0",
        "OBJECTID",
        "MapTaxlot",
    ),
}
FIPS = {
    "Yakima": "53077",
    "Klickitat": "53039",
    "Skamania": "53059",
    "Hood River": "41027",
    "Wasco": "41065",
}
STATE = {"41": "OR", "53": "WA"}
UTM = 32610
DEM_CACHE = Path.home() / ".cache/snowrecon/us/dem"
CFG = us.CFG
MARGIN = CFG.get("discretion_margin_m", 5)
OUT = west.DOCS / "snowrecon_us" / "south-cascades"


@lru_cache(None)
def window_fit(county):
    w, s, e, n = WINDOWS[county]
    result = us.floor((s + n) / 2, (e + w) / 2)
    return {k: result[k] for k in ("n", "r2", "floor_m", "se_m")}


def query(county, pad):
    window_fit(county)
    path = CACHE / (county + (".fee" if pad else ".lots"))
    if county == "Wasco" and not pad:
        path = CACHE / "Wasco.byid.lots"
    url, order, fields = SOURCES[county]
    bounds = box(*WINDOWS[county])
    if pad:
        url, order, fields = west.PAD, "OBJECTID", "Own_Type,Own_Name"
        bounds = bounds.buffer(0.1)
    params = {
        "geometry": ",".join(map(str, bounds.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "where": "1=1"
        if pad or SOURCES[county] != WA
        else f"COUNTY_NM='{int(FIPS[county][2:])}'",
    }
    if pad:
        params["where"] = "Category = 'Fee' AND (Own_Type <> 'PVT' OR Own_Type IS NULL)"

    def read(**extra):
        r = requests.get(url + "/query", params={**params, **extra}, timeout=180)
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            raise ValueError(data["error"])
        return data

    total = read(returnCountOnly="true", f="json")["count"]
    print(county, fields, total, flush=True)
    if not total:
        raise ValueError("empty county or invalid county code")

    def validate(rows):
        if len(rows) != total or any(
            set(r["properties"]) - set(fields.split(",")) for r in rows
        ):
            raise ValueError("incomplete or unexpected public attributes")
        return rows

    if path.exists():
        return validate(json.loads(path.read_bytes()))
    rows = []
    if county == "Wasco" and not pad:
        # Envelope pagination can return fewer than the requested records.
        # Reconcile each batch against independently listed object IDs.
        keys = sorted(set(read(returnIdsOnly="true", f="json")["objectIds"]))
        if len(keys) != total:
            raise ValueError("Wasco object count")
        params = {}

        def page_by_id(batch):
            page = read(
                f="geojson",
                outSR=4326,
                outFields="OBJECTID,MapTaxlot",
                objectIds=",".join(map(str, batch)),
                geometryPrecision=7,
            )
            features = page["features"]
            if sorted(f["properties"].pop("OBJECTID") for f in features) != batch:
                raise ValueError("Wasco missing object")
            return features

        with ThreadPoolExecutor(4) as pool:
            for batch in pool.map(
                page_by_id, [keys[i : i + 100] for i in range(0, len(keys), 100)]
            ):
                rows.extend(batch)
                print(county, len(rows), flush=True)
    page_size = 500
    while len(rows) < total:
        page = read(
            f="geojson",
            outSR=4326,
            outFields=fields,
            orderByFields=order,
            resultOffset=len(rows),
            resultRecordCount=page_size,
            geometryPrecision=7,
            **({"maxAllowableOffset": 0.00002} if pad else {}),
        )
        if not page["features"]:
            raise ValueError("incomplete page")
        rows.extend(page["features"])
        print(county, fields, len(rows), flush=True)
    validate(rows)
    path.write_text(json.dumps(rows))
    return rows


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
    bounds = box(*WINDOWS[county]).buffer(0.035)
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
    return {
        "Yakima": "White Pass / Naches",
        "Skamania": "Mount Adams",
        "Klickitat": "Mount Adams",
    }.get(county, "Mount Hood east")


@lru_cache(None)
def reservations():
    url = "https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/tl_2025_us_aiannh.zip"
    path = br.fetch("ai.zip", url)
    envelope = box(-122.1, 44.9, -120.5, 47.1)
    with fiona.open("zip://" + str(path)) as src:
        regions = [
            shape(f.geometry).buffer(0) for f in src.filter(bbox=envelope.bounds)
        ]
    area = sh.union_all(regions).intersection(envelope)
    if area.is_empty:
        raise ValueError("missing reservation boundary")
    sh.prepare(area)
    return area


@lru_cache(None)
def gorge():
    path = br.fetch(
        "gorge.json",
        HOOD
        + "NationalScenicArea/FeatureServer/0/query?where=1%3D1&returnGeometry=true&outFields=OBJECTID&outSR=4326&f=geojson",
    )
    data = json.loads(path.read_bytes())
    if len(data["features"]) != 1:
        raise ValueError("Gorge boundary")
    return shape(data["features"][0]["geometry"]).buffer(0)


def inventory(county):
    zone = box(*WINDOWS[county])
    fee_features = query(county, True)

    if any(not f.get("geometry") for f in fee_features):
        raise ValueError("Missing PAD-US geometry")
    excluded = reservations()
    blocked = 0
    fee = [
        ((f["properties"]["Own_Name"], f["properties"]["Own_Type"]), p)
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
        if county == "Wasco":
            pid = re.sub(r"\s+", " ", pid)
        if not re.fullmatch(r"[A-Z0-9 -]{5,32}", pid) or not re.search(r"\d{3}", pid):
            continue
        g = polygons[index]
        if g.geom_type != "Polygon":
            continue
        if excluded.intersects(shape(f["geometry"])):
            blocked += 1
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
    return (
        lots,
        tree,
        fee,
        {
            "parcel_count": len(features),
            "reservation_exclusions": blocked,
            "fee_count": len(fee_features),
            "fit": window_fit(county),
        },
    )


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
        -v["return_15_25_m"],
        -v["pilot_capacity_days"],
        v["snowrecon_id"],
    )


def weather(county, lat, lon):
    fit = us.floor(lat, lon)
    if window_fit(county)["floor_m"] is None:
        fit["floor_m"] = fit["se_m"] = None
    nearest = min(
        us.inventory(), key=lambda k: snow.distance((lat, lon), us.inventory()[k][2])
    )
    storm = us.storm(nearest)
    return {
        "station": storm["ghcn_id"],
        "station_km": snow.distance((lat, lon), us.inventory()[nearest][2]),
        "pilot_storm_days": storm["snwd"]["interval"],
        "floor_stations": fit["n"],
        "floor_r2": fit["r2"],
        "floor_m": fit["floor_m"],
        "se_m": fit["se_m"],
    }


def band(v, ds, p):
    window = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
    grid = ds.window_transform(window)
    z = ds.read(1, window=window)
    inside = west.geometry_mask([p], z.shape, grid, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, grid.a))))
    terrain = z, inside, slope, grid.a**2
    net = us.above_floor(terrain, v)
    gross = us.above_floor(terrain, {"floor_m": -math.inf})

    def days(metrics, model):
        return us.capacity(
            metrics["ski_ac_above_floor"], metrics["vert_above_floor_m"], model
        )["days_without_refill"]

    v.update(
        vert_above_snowline_m=net["vert_above_floor_m"],
        ski_ac_above_floor=net["ski_ac_above_floor"],
        capacity_days=days(net, CFG["active"]),
        pilot_capacity_days=days(gross, "commercial_cat"),
    )


def decide(v):
    result = us.evaluate(
        dict(
            v,
            vert_above_floor_m=v["vert_above_snowline_m"],
            transport=v["cat"]["feasible"],
            models={CFG["active"]: {"days_without_refill": v["capacity_days"]}},
        )
    )
    gates = result["gates"]
    gates["vertical"] = us.gate(v["drop"], CFG["minimum_vertical_m"])
    misses = [k for k, g in gates.items() if g["pass"] is False]
    binding = result["binding_gate"]
    tier = result["tier"]
    note = None
    if "vertical" in misses or "intermediate" in misses:
        tier = "fail"
    if len(misses) == 1 and misses[0] in ("floor", "vertical", "intermediate"):
        key = misses[0]
        m = gates[key]
        delta = m["threshold"] - m["value"]
        if 0 < delta <= MARGIN:
            if (
                all(g["pass"] is True for k, g in gates.items() if k != key)
                and v["ski_ac_above_floor"] > 0
            ):
                binding = key
                tier = "discretion"
                note = {
                    "gate": key,
                    "value": m["value"],
                    "threshold": m["threshold"],
                    "shortfall_m": delta,
                }
            elif gates["floor"]["pass"] is None:
                tier = "unverified"
                binding = "floor"
    v.update(
        tier=tier,
        passed=tier == "pass",
        binding_gate=binding,
        discretion=note,
        gates={k: g["pass"] for k, g in gates.items()},
        return_tier="pass" if gates["intermediate"]["pass"] else tier,
        floor_verdict={True: "pass", False: "fail", None: "unverified"}[
            gates["floor"]["pass"]
        ],
    )


def scan(county):
    lots, tree, fee, audit = inventory(county)
    network = roads(county)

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
                snowrecon_id="SC-"
                + FIPS[county]
                + "-"
                + "-".join(ids).replace(" ", "_"),
                deck="south-cascades",
                county=county,
                area=area + ", " + county + " Co., " + STATE[FIPS[county][:2]],
                parcel=" + ".join(ids),
                m2=round(display.area),
                lat=round(center.y, 6),
                lon=round(center.x, 6),
                road_m=br.distance(network, p),
                gorge_nsa=gorge().intersects(shape(geom)),
                local_fee_adjacent=any(kind == "LOC" for _, kind in agencies),
                public_adjacent=bool(agencies),
                usfs_adjacent=any(a == "USFS" for a, _ in agencies),
                blm_adjacent=any(a == "BLM" for a, _ in agencies),
                geometry=geom,
                **weather(county, center.y, center.x),
            )
            if reservations().intersects(shape(geom)):
                raise ValueError("reservation after assembly")
            band(row, ds, p)
            if row["road_m"] > CFG["road_limit_m"] or (
                row["floor_m"] is not None
                and (
                    not row["ski_ac_above_floor"]
                    or row["capacity_days"]
                    < CFG["near_capacity_ratio"] * CFG["capacity_target_days"]
                    or row["vert_above_snowline_m"]
                    < CFG["minimum_vertical_m"]
                    - max(MARGIN, CFG["near_floor_se"] * row["se_m"])
                )
            ):
                count["prefiltered"] += 1
                continue
            rows.append(row)
    print(county, counts, flush=True)
    (CACHE / (county + ".queue")).write_text(
        json.dumps({"rows": rows, "counts": counts, "audit": audit})
    )


def analyze(job):
    path, rows = job
    with rasterio.open(path) as ds:
        for v in rows:
            g = west.to_metres(shape(v["geometry"]), UTM)
            window = west.geometry_window(ds, [g], pad_x=2, pad_y=2)
            grid = ds.window_transform(window)
            z = ds.read(1, window=window, masked=True).filled(np.nan)
            inside = west.geometry_mask([g], z.shape, grid, invert=True)
            low, high = float(z[inside].min()), float(z[inside].max())
            ret = float(west.segment_return(z, inside, grid.a, local=g, dst=grid))
            if ret < CFG["minimum_return_m"] - MARGIN:
                v.update(tier="fail", binding_gate="intermediate")
                continue
            terrain = west.terrain(ds, g, v["lat"], v["lon"])
            del terrain["calibration"]
            v.update(terrain)
            v.update(drop=high - low, low=low, high=high, return_15_25_m=ret)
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
        features = json.loads(
            (
                CACHE / ("Wasco.byid.lots" if county == "Wasco" else county + ".lots")
            ).read_bytes()
        )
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

    cards, counts, audits = [], {}, {}
    for county in WINDOWS:
        data = json.loads((CACHE / (county + ".results")).read_bytes())
        audits[county] = data["audit"]
        counts[county] = data["counts"]
        used = set()
        for area, count in counts[county].items():
            rows = [v for v in data["rows"] if v["area"].startswith(area + ",")]
            count["tiers"] = dict(Counter(v["tier"] for v in rows))
            count["published"] = 0
            for v in sorted((r for r in rows if r["tier"] != "fail"), key=rank):
                ids = set(v["parcel"].split(" + "))
                if v["tier"] == "unverified" and ids & used:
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
    (OUT / "reservations.json").write_text(sh.to_geojson(reservations()) + "\n")
    out = {"screened": counts, "rows": cards, "audit": audits}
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
