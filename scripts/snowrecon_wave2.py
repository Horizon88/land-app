"""Additional Western parcel windows. Uses Wave 1 terrain and shared snowline calibration."""

from concurrent.futures import ThreadPoolExecutor, as_completed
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
CACHE = west.CACHE / "wave2"
UNAVAILABLE = {"Sawtooth", "Snake River benches"}
# Each window uses one county and one local projected DEM.
ZONES = {
    "Wood River": ("ID", "Blaine", (-114.51, 43.55, -114.24, 43.81)),
    "Sawtooth": ("ID", "Custer", (-115.11, 44.08, -114.83, 44.31)),
    "Big Hole": ("ID", "Teton", (-111.51, 43.58, -111.28, 43.86)),
    "Snake River benches": ("ID", "Teton", (-111.38, 43.42, -111.05, 43.56)),
    "North Bridger": ("MT", "Gallatin", (-111.17, 46.02, -110.87, 46.24)),
    "Paradise Valley": ("MT", "Park", (-110.79, 45.04, -110.43, 45.25)),
    "Jackson north": ("WY", "Teton", (-110.87, 43.62, -110.50, 43.86)),
    "Teton Valley": ("ID", "Teton", (-111.28, 43.56, -111.05, 43.81)),
    "Henrys Lake": ("ID", "Fremont", (-111.59, 44.60, -111.16, 44.77)),
    "Upper Wood River": ("ID", "Blaine", (-114.68, 43.81, -114.37, 44.04)),
    "Upper Gallatin": ("MT", "Gallatin", (-111.25, 44.93, -111.04, 45.14)),
    "Upper Green": ("WY", "Sublette", (-110.18, 43.04, -109.82, 43.28)),
    "Salt River south": ("WY", "Lincoln", (-111.04, 42.40, -110.81, 42.65)),
    "Island Park": ("ID", "Fremont", (-111.58, 44.35, -111.25, 44.60)),
    "Gallatin": ("MT", "Gallatin", (-111.49, 45.14, -111.23, 45.38)),
    "Bridger": ("MT", "Gallatin", (-111.09, 45.78, -110.83, 46.02)),
    "Absaroka": ("MT", "Park", (-110.73, 45.25, -110.44, 45.50)),
    "Boulder River": ("MT", "Sweet Grass", (-110.24, 45.39, -109.94, 45.62)),
    "Beartooth": ("MT", "Carbon", (-109.50, 45.01, -109.22, 45.25)),
    "Wind River east": ("WY", "Fremont", (-109.99, 43.40, -109.64, 43.64)),
    "Wind River west": ("WY", "Sublette", (-110.06, 42.79, -109.72, 43.04)),
    "Tetons": ("WY", "Teton", (-111.05, 43.37, -110.76, 43.62)),
    "Salt River": ("WY", "Lincoln", (-111.04, 42.82, -110.82, 43.07)),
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
    gross = us.above_floor(terrain, dict(floor_m=-math.inf))
    return dict(
        **{k: v for k, v in fit.items() if k != "stations"},
        **above,
        models=us.capacity(above["ski_ac_above_floor"], above["vert_above_floor_m"]),
        gross_models=us.capacity(gross["ski_ac_above_floor"], gross["vert_above_floor_m"]),
    )


WY = "https://services3.arcgis.com/r0iJ85SKZ4zAzz3P/arcgis/rest/services/Wyoming_Parcels_for_2026/FeatureServer/0"
COUNTY_CODES = {"Gallatin": 6, "Park": 49, "Sweet Grass": 40, "Carbon": 10}


def source(zone):
    state, county, _ = ZONES[zone]
    if state == "ID" and county == "Fremont":
        return (
            "https://services6.arcgis.com/tNgqqEFlzKrVeDPz/arcgis/rest/services/Parcels/FeatureServer/6",
            "PIDN",
            "PIDN LIKE 'RP%' AND Shape__Area>=3484800",
            "FID",
        )
    if county == "Blaine":
        return (
            "https://services9.arcgis.com/5rkKDrGuFJxI7V5b/arcgis/rest/services/Blaine_County_Parcel_Data/FeatureServer/0",
            "Parcel_Num",
            "Total_Acre>=80 AND Taxbl_Val>0",
            "FID",
        )
    if state == "WY":
        return WY, "parcelnb", f"jurisdicti='{county.upper()}' AND assessedva>0 AND landgrossa>=80", "FID"
    url, field, where = west.PARCELS[state]
    if state == "MT":
        where += f" AND COUNTYCD={COUNTY_CODES[county]}"
    else:
        where = where.replace("Valley", county)
    return url, field, where, "OBJECTID"


def path(zone, layer):
    return CACHE / (zone.replace(" ", "_") + "-" + layer)


def download(zone, layer):
    out = path(zone, layer)
    if out.exists():
        return
    extent = box(*ZONES[zone][2])
    crs = local_crs(extent)
    bounds = to_metres(extent, crs).buffer(3200).bounds
    if layer == "dem":
        sizes = [round((bounds[i + 2] - bounds[i]) / 20) for i in range(2)]
        r = requests.get(
            west.DEM,
            params=dict(
                bbox=",".join(map(str, bounds)),
                bboxSR=crs,
                imageSR=crs,
                size=",".join(map(str, sizes)),
                format="tiff",
                pixelType="F32",
                f="image",
            ),
            timeout=180,
        )
        r.raise_for_status()
        if r.content[:2] not in (b"II", b"MM"):
            raise ValueError("DEM response")
        out.write_bytes(r.content)
        return
    params = dict(
        geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326, f="geojson", geometryPrecision=7
    )
    if layer == "lots":
        url, fields, where, order = source(zone)
        params["orderByFields"] = order + " ASC"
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
    if layer in ("lots", "pad", "8") and not rows:
        raise ValueError("Empty response")
    if any(set(f["properties"]) - set(fields.split(",")) for f in rows):
        raise ValueError("Unexpected fields")
    out.write_text(json.dumps(rows, separators=(",", ":")))


def acquire():
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(9) as pool:
        jobs = {
            pool.submit(download, z, k): (z, k)
            for k in ("lots", "dem", "pad", "8", "2", "6")
            for z in ZONES
            if z not in UNAVAILABLE
        }
        failures = []
        for job in as_completed(jobs):
            if job.exception():
                failures.append(jobs[job])
                print(jobs[job], job.exception(), flush=True)
        if failures:
            raise ValueError(failures)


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
        if not pid or not re.fullmatch("[A-Z0-9]{14,17}", pid):
            continue
        if pid in lots and not lots[pid].equals(g):
            ambiguous.add(pid)
        lots[pid] = g
    overlaps = []
    parcels = []
    with rasterio.open(path(zone, "dem")) as ds:
        if ds.crs.to_epsg() != crs:
            raise ValueError("DEM projection")
        interior = box(*ds.bounds).buffer(-1050)
        for pid, g in sorted(lots.items()):
            if pid in ambiguous or not g.is_valid or not region.covers(g.centroid):
                continue
            p = to_metres(g, crs)
            if p.area < 80 * west.ACRE or not interior.covers(p):
                continue
            if any(g.intersects(t) for t in previous) or any(
                pid == v["parcel"].replace("-", "") for v in old
            ):
                overlaps.append(pid)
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
                if to_metres(g.intersection(parcels[j][1]), crs).length >= 50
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
        for ids, g, names in options:
            p = to_metres(g, crs)
            center = from_metres(p.centroid, crs)
            calibration = calibrated(ds, p, center)
            if calibration is None:
                continue
            if hasattr(west, "us"):
                t = west.terrain(ds, p, center.y, center.x)
            else:
                t = west.terrain(ds, p)
            t["calibration"] = calibration
            v = dict(
                deck="west-us",
                wave=2,
                zone=zone,
                area=county + ", " + state,
                parcel=" + ".join(ids),
                snowrecon_id="W2-" + state + "-" + "-".join(ids),
                lat=round(center.y, 6),
                lon=round(center.x, 6),
                m2=round(p.area),
                public_adjacent=bool(names),
                usfs_adjacent="USFS" in names,
                blm_adjacent="BLM" in names,
                road_m=math.ceil(p.distance(roads.geometries[roads.nearest(p)])),
                **t,
                **climate,
            )
            vertical_rank(v)
            candidates.append(
                dict(v, geometry=g.__geo_interface__, parcels=[lots[pid].__geo_interface__ for pid in ids])
            )
    selected = unique(v for v in candidates if v["tier"] != "fail")
    result = dict(
        screened=len(parcels),
        relief_options=len(options),
        evaluated=len(candidates),
        overlaps=overlaps,
        rows=selected,
    )
    path(zone, "options").write_text(json.dumps(candidates, allow_nan=False))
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
    # A new exception must not displace a previously eligible parcel or assembly.
    for v in sorted(candidates, key=lambda v: (v["discretion"] is not None, priority(v))):
        ids = v["parcel"].split(" + ")
        if used.intersection(ids):
            continue
        used.update(ids)
        selected.append(v)
    return sorted(selected, key=priority)


OUTPUT = west.DOCS / "snowrecon_us/wave2/plots.json"


def inputs():
    import hashlib

    root = Path(__file__).resolve().parents[1]
    files = [
        "scripts/snowrecon_wave2.py",
        "scripts/snowrecon_discretion.py",
        "scripts/snowrecon_wave2_gates.json",
        "scripts/snowrecon_wave2_gates.py",
        "scripts/snowrecon_snowline.py",
        "data/snowrecon_snowline.json",
        "docs/snowrecon_inholdings.json",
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


def original_adjustments():
    """Re-evaluate existing Western near-returns in place, keeping their IDs and outlines."""
    changes = {}
    for old in json.loads((west.DOCS / "snowrecon_inholdings.json").read_bytes())["rows"]:
        if not 0 < CFG["minimum_return_m"] - old["return_15_25_m"] <= CFG["discretion_margin_m"]:
            continue
        state = old["area"].split(", ")[-1]
        west.download(state, "dem")
        with rasterio.open(west.CACHE / (state + "dem")) as ds:
            p = to_metres(shape(old["geometry"]), ds.crs.to_epsg())
            center = from_metres(p.centroid, ds.crs.to_epsg())
            fit = calibrated(ds, p, center)
        if fit is None:
            continue
        v = dict(old, calibration=fit)
        vertical_rank(v)
        if v["tier"] == "discretion" and v["floor_m"] is not None:
            v["calibration"] = card_calibration(v)
            changes[v["snowrecon_id"]] = {k: v[k] for k in sorted(ADJUSTED)}
    return changes


ADJUSTED = set(
    "active_capacity_days ski_ac_above_floor floor_stations floor_m floor_verdict se_m vert_above_snowline_m pilot_capacity_days passed gates score tier binding_gate discretion calibration".split()
)


def publish(results):
    rows = unique(v for result in results.values() for v in result.pop("rows"))
    for i, v in enumerate(rows, 1):
        v["deck_rank"] = i
        v["calibration"] = card_calibration(v)
    data = (
        json.dumps(
            dict(_inputs=inputs(), zones=results, rows=rows, adjustments=original_adjustments()),
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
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
        set(data) == {"_inputs", "zones", "rows", "adjustments"} and data["_inputs"] == inputs(),
        "Wave 2 inputs",
    )
    require(set(data["zones"]) == ZONES.keys() - UNAVAILABLE, "zones")
    parcel_pattern = r"[A-Z0-9]{14,17}"
    for zone, stats in data["zones"].items():
        require(
            set(stats) == {"screened", "evaluated", "relief_options", "overlaps"}
            and all(
                type(stats[k]) is int and stats[k] >= 0 for k in ("screened", "evaluated", "relief_options")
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
    original = {v["snowrecon_id"]: v for v in old}
    for key, change in data["adjustments"].items():
        require(key in original and set(change) == ADJUSTED, "Western overlay")
        v = dict(original[key], **change)
        require(
            all(
                v[k] is None or type(v[k]) in (int, float, bool) and math.isfinite(v[k])
                for k in numbers & ADJUSTED
            ),
            "overlay metrics",
        )
        require(
            set(v["gates"]) == set("floor road steep intermediate capacity cat vertical".split())
            and all(type(x) is bool for x in v["gates"].values()),
            "overlay flags",
        )
        require(
            v["floor_verdict"] == "pass"
            and v["gates"]["floor"]
            and v["gates"]["capacity"]
            and v["vert_above_snowline_m"] >= CFG["minimum_vertical_m"]
            and v["active_capacity_days"] >= CFG["capacity_target_days"]
            and v["calibration"] == card_calibration(v)
            and not v["passed"]
            and v["tier"] == "discretion"
            and v["binding_gate"] == "return"
            and (v["tier"], v["binding_gate"], v["discretion"]) == decide(v, CFG),
            "Western discretion",
        )
    used = {v["parcel"].replace("-", "") for v in old}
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
            and v["wave"] == 2
            and v["deck_rank"] == rank
            and v["zone"] in data["zones"]
            and v["area"] == county + ", " + state
            and re.fullmatch("USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["snowrecon_id"] == "W2-" + state + "-" + "-".join(ids)
            and 1 <= len(set(ids)) == len(ids) <= 3
            and not used.intersection(ids)
            and all(re.fullmatch(parcel_pattern, p) for p in ids),
            "identity",
        )
        used.update(ids)
        require(isinstance(v["parcels"], list) and len(v["parcels"]) == len(ids), "parcel count")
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
    require(not check_inholdings(data["rows"]), "geometry")


if __name__ == "__main__":
    import argparse
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        validate(json.loads(OUTPUT.read_bytes()))
    else:
        acquire()
        zones = [z for z in ZONES if z not in UNAVAILABLE]
        with ProcessPoolExecutor(4) as pool:
            publish(dict(zip(zones, pool.map(screening, zones))))
