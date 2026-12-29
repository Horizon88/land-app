"""Bear River Range and Pioneer Mountains. Publish fits before requesting lots."""

from concurrent.futures import ThreadPoolExecutor, as_completed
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
import snowrecon_us_gates as us
from snowrecon_wave2 import vertical_rank, card_calibration, priority

OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/bear-river"
CACHE = Path.home() / ".cache/snowrecon/us/bear-river"
ZONES = {
    "Bloomington": ("Bear Lake", (-111.75, 42.06, -111.45, 42.34)),
    "Paris": ("Bear Lake", (-111.67, 42.00, -111.35, 42.06)),
    "Georgetown": ("Bear Lake", (-111.65, 42.34, -111.31, 42.54)),
    "Preston": ("Franklin", (-111.91, 42.06, -111.75, 42.34)),
    "Soda Springs": ("Caribou", (-111.72, 42.54, -111.36, 42.78)),
    "Pioneer": ("Blaine", (-114.10, 43.72, -113.80, 43.98)),
    "East Fork": ("Blaine", (-114.23, 43.50, -113.92, 43.72)),
    "Little Wood": ("Blaine", (-113.92, 43.50, -113.62, 43.72)),
    "Hyndman": ("Blaine", (-114.23, 43.72, -114.10, 43.98)),
    "Bellevue": ("Blaine", (-114.23, 43.28, -113.92, 43.50)),
    "Carey": ("Blaine", (-113.92, 43.28, -113.62, 43.50)),
    "Antelope": ("Butte", (-113.80, 43.72, -113.51, 43.98)),
}


def fit_table():
    rows = {}
    for name, (county, (w, s, e, n)) in ZONES.items():
        lat, lon = (s + n) / 2, (w + e) / 2
        f = us.floor(lat, lon)
        rows[name] = dict(
            county=county,
            bounds=[w, s, e, n],
            lat=lat,
            lon=lon,
            **{k: f[k] for k in ("n", "r2", "floor_m", "se_m", "basis")},
        )
        print(name, rows[name], flush=True)
    return rows


CFG = us.CFG
MIN_RELIEF = CFG["minimum_vertical_m"] - CFG["discretion_margin_m"]
ACTIVE = [k for k, (county, _) in ZONES.items() if county in ("Bear Lake", "Blaine")]
FIELDS = {
    "Bear Lake": "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS",
    "Blaine": "Parcel_Num",
}


def source(zone):
    county = ZONES[zone][0]
    fields = FIELDS[county]
    if county == "Blaine":
        return (
            "https://services9.arcgis.com/5rkKDrGuFJxI7V5b/arcgis/rest/services/Blaine_County_Parcel_Data/FeatureServer/0",
            fields,
            "Total_Acre>=20 AND Taxbl_Val>0",
            "FID",
        )
    return (
        west.PARCELS["ID"][0],
        fields,
        "County='Bear Lake' AND ASR_ACRES>=20 AND VAL_LAND>0 AND PUBLIC_STD IS NULL",
        "OBJECTID",
    )


def weather(zone):
    c = box(*ZONES[zone][1]).centroid
    for km, k in sorted((snow.distance((c.y, c.x), point), k) for k, (_, _, point) in us.inventory().items()):
        if km > CFG["radius_km"]:
            break
        if us.annual(k):
            st = us.storm(k)
            if st["snwd"]["interval"]:
                return dict(station=st["ghcn_id"], pilot_storm_days=st["snwd"]["interval"])
    raise ValueError("No storm history: " + zone)


def window_fit(zone):
    c = box(*ZONES[zone][1]).centroid
    return us.floor(c.y, c.x)


def path(zone, layer):
    return CACHE / (zone.replace(" ", "_") + "-" + layer)


def cache_bytes(out, data):
    """Never treat a partial layer as complete after a failed transfer or write."""
    tmp = out.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(out)


def download(zone, layer, query_extent=None):
    out = path(zone, layer)
    if out.exists():
        return
    extent = box(*ZONES[zone][1])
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
        cache_bytes(out, r.content)
        return
    params = dict(
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        f="geojson",
        geometryPrecision=7,
    )
    if layer == "lots":
        extent = query_extent
        url, fields, where, order = source(zone)
        params["orderByFields"] = order + " ASC"
    else:
        extent = from_metres(box(*bounds), crs)
        if layer != "pad":
            params["maxAllowableOffset"] = 0.00002
        if layer == "pad":
            url, fields, where = west.PAD, "Own_Name,Own_Type", "1=1"
        else:
            url, fields, where = (
                west.TIGER + layer,
                "MTFCC",
                "MTFCC IN ('S1100','S1200','S1400')",
            )
    params.update(geometry=",".join(map(str, extent.bounds)), outFields=fields, where=where)
    if layer == "lots" and fields != FIELDS[ZONES[zone][0]]:
        raise ValueError("Parcel field list")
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
    cache_bytes(out, json.dumps(rows, separators=(",", ":")).encode())


def terrain_mask(ds, fit):
    from scipy import ndimage

    z = ds.read(1, masked=True).filled(np.nan)
    floor = fit["floor_m"]
    eligible = np.isfinite(z)
    if floor is not None:
        eligible &= z >= floor - fit["se_m"]
    labels, n = ndimage.label(eligible)
    if not n:
        return eligible
    ids = np.arange(1, n + 1)
    low = ndimage.minimum(z, labels, ids)
    high = ndimage.maximum(z, labels, ids)
    if floor is not None:
        low = np.maximum(low, floor)
    return np.r_[False, high - low >= CFG["minimum_vertical_m"]][labels]


def fetch_context(zone):
    from rasterio.windows import get_data_window, bounds

    fit = window_fit(zone)
    download(zone, "dem")
    region = box(*ZONES[zone][1])
    with rasterio.open(path(zone, "dem")) as ds:
        mask = terrain_mask(ds, fit)
        if not mask.any():
            path(zone, "lots").write_text("[]")
            return
        frame = bounds(get_data_window(mask.astype("uint8"), nodata=0), ds.transform)
        extent = region.intersection(from_metres(box(*frame), ds.crs.to_epsg()))
    if extent.is_empty:
        path(zone, "lots").write_text("[]")
        return
    download(zone, "lots", extent)
    if json.loads(path(zone, "lots").read_bytes()):
        for layer in ("pad", "8", "6", "2"):
            download(zone, layer)


def prepare():
    if json.loads((OUT / "fits.json").read_bytes()) != fit_table():
        raise ValueError("Publish current fits first")
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        jobs = {pool.submit(fetch_context, z): z for z in ACTIVE}
        for job in as_completed(jobs):
            print("Layers", jobs[job], job.exception() or "ok", flush=True)
        if any(job.exception() for job in jobs):
            raise ValueError("Incomplete source layers")


def tribal_areas(region):
    import fiona

    archive = CACHE / "tl_2025_us_aiannh.zip"
    if not archive.exists():
        r = requests.get(
            "https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/" + archive.name,
            timeout=120,
        )
        r.raise_for_status()
        cache_bytes(archive, r.content)
    with fiona.open("zip://" + str(archive)) as src:
        return sh.union_all(
            [sh.make_valid(shape(f.geometry)) for f in src.filter(bbox=region.buffer(0.1).bounds)]
        )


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


def calibrated(ds, p, c, zone_fit, rejected, evidence):
    # Above-floor screen before D8 paths, chord tracing or viewsheds.
    w = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(w)
    z = ds.read(1, window=w, masked=True).filled(np.nan)
    mask = west.geometry_mask([p], z.shape, dst, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, dst.a))))
    fit = us.floor(c.y, c.x) if zone_fit["floor_m"] is not None else zone_fit
    terrain = (z, mask, slope, abs(dst.a * dst.e))
    above = us.above_floor(terrain, fit)
    evidence.update(
        floor_m=fit["floor_m"],
        n=fit["n"],
        se_m=fit["se_m"],
        above_m=above["vert_above_floor_m"],
        ski_ac=above["ski_ac_above_floor"],
    )
    if fit["floor_m"] is not None and (
        above["vert_above_floor_m"] < MIN_RELIEF or not above["ski_ac_above_floor"]
    ):
        evidence["binding_gate"] = "floor"
        rejected["floor"] += 1
        return None
    ret = west.segment_return(z, mask, dst.a, local=p, dst=dst)
    evidence["return_m"] = ret
    if ret < CFG["minimum_return_m"] - CFG["discretion_margin_m"]:
        evidence["binding_gate"] = "return"
        rejected["return"] += 1
        return None
    gross = us.above_floor(terrain, dict(floor_m=-math.inf))
    return dict(
        **{k: v for k, v in fit.items() if k != "stations"},
        **above,
        return_m=ret,
        relief_m=gross["vert_above_floor_m"],
        models=us.capacity(above["ski_ac_above_floor"], above["vert_above_floor_m"]),
        gross_models=us.capacity(gross["ski_ac_above_floor"], gross["vert_above_floor_m"]),
    )


def public_fee(attributes):
    return attributes.get("Own_Type") != "PVT"


def screening(zone):
    county, bounds = ZONES[zone]
    region = box(*bounds)
    crs = local_crs(region)
    if not path(zone, "lots").exists():
        raise FileNotFoundError(zone)
    fit = window_fit(zone)
    queried = len(json.loads(path(zone, "lots").read_bytes()))
    rejected = {"road": 0, "floor": 0, "return": 0}
    stats = dict(
        private_proxy=0,
        rejected=rejected,
        queried=queried,
        floor_m=fit["floor_m"],
        n=fit["n"],
    )
    if not queried:
        cache_bytes(path(zone, "details"), b"[]")
        return dict(
            **stats,
            assemblies=0,
            screened=0,
            relief_options=0,
            evaluated=0,
            rows=[],
            overlaps=[],
        )
    tribal = tribal_areas(region)
    climate = weather(zone)
    old = json.loads((west.DOCS / "snowrecon_inholdings.json").read_bytes())["rows"]
    old.extend(json.loads((west.DOCS / "snowrecon_us/wave2/plots.json").read_bytes())["rows"])
    previous = [shape(r["geometry"]) for r in old]
    study = to_metres(region, crs).buffer(3300)
    agencies = []
    fees = []
    for a, g in features(zone, "pad"):
        if not public_fee(a):
            continue
        clipped = sh.make_valid(to_metres(g, crs)).intersection(study)
        for part in sh.get_parts(clipped):
            if part.area:
                agencies.append(a)
                fees.append(part)
    fee_index = sh.STRtree(fees)
    roads = sh.STRtree(to_metres([g for k in ("2", "6", "8") for a, g in features(zone, k)], crs))
    if not len(roads) or not fees:
        raise ValueError("Missing access data")
    field = FIELDS[county].split(",")[0]
    lots = {}
    ambiguous = set()
    for a, g in features(zone, "lots"):
        pid = a[field]
        if not pid or not re.fullmatch("[A-Z0-9]{14}", pid):
            continue
        if pid in lots and not lots[pid].equals(g):
            ambiguous.add(pid)
        lots[pid] = g
    overlaps = []
    parcels = []
    with rasterio.open(path(zone, "dem")) as ds:
        if ds.crs.to_epsg() != crs:
            raise ValueError("DEM projection")
        allowed = terrain_mask(ds, fit)
        interior = box(*ds.bounds).buffer(-1050)
        for pid, g in sorted(lots.items()):
            if pid in ambiguous or not g.is_valid or not region.covers(g.centroid):
                continue
            p = to_metres(g, crs)
            if p.area < 20 * west.ACRE or not interior.covers(p):
                continue
            if any(g.intersects(t) for t in previous) or any(pid in v["parcel"].split(" + ") for v in old):
                overlaps.append(pid)
                continue
            if g.intersects(tribal):
                continue
            nearby = fee_index.query(p, predicate="dwithin", distance=50)
            if sum(fees[i].intersection(p).area for i in nearby) > 0:
                continue
            stats["private_proxy"] += 1
            w = west.geometry_window(ds, [p])
            cells = allowed[w.toslices()]
            if not (cells & west.geometry_mask([p], cells.shape, ds.window_transform(w), invert=True)).any():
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
        options = [
            (ids, g, names)
            for ids, g, names in options
            if len(ids) == 1 or to_metres(g, crs).area <= 200 * 10000
        ]
        stats["assemblies"] = sum(len(ids) > 1 for ids, g, names in options)
        print(zone, len(parcels), "eligible parcels", len(options), "options", flush=True)
        candidates = []
        diagnostics = []
        for ids, g, names in options:
            p = to_metres(g, crs)
            road_m = float(p.distance(roads.geometries[roads.nearest(p)]))
            center = from_metres(p.centroid, crs)
            low, high = relief(ds, p)
            evidence = dict(
                zone=zone,
                parcel=" + ".join(ids),
                road_m=road_m,
                lat=center.y,
                lon=center.x,
                acres=p.area / west.ACRE,
                drop=high - low,
                floor_m=None,
                se_m=None,
                n=None,
                above_m=None,
                ski_ac=None,
                return_m=None,
                usfs="USFS" in names,
                blm="BLM" in names,
                tier="fail",
                binding_gate="road",
                parcels=[lots[pid].__geo_interface__ for pid in ids],
                storm=climate["pilot_storm_days"],
                station=climate["station"],
            )
            diagnostics.append(evidence)
            if road_m > CFG["road_limit_m"]:
                rejected["road"] += 1
                continue
            calibration = calibrated(ds, p, center, fit, rejected, evidence)
            if calibration is None:
                continue
            ret = calibration.pop("return_m")
            drop = calibration.pop("relief_m")
            t = west.terrain(ds, p, center.y, center.x)
            t.update(calibration=calibration, return_15_25_m=ret, drop=drop)

            v = dict(
                deck="west-us",
                wave=5,
                zone=zone,
                area=county + ", ID",
                parcel=" + ".join(ids),
                snowrecon_id="BR-ID-" + "-".join(ids),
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
            v["vert_above_snowline_m"] = calibration["vert_above_floor_m"]
            v["tier"], v["binding_gate"], v["discretion"] = verdict(v)
            v["passed"] = v["tier"] == "pass"
            v["calibration"] = card_calibration(v)
            v["geometry"] = g.__geo_interface__
            v["parcels"] = evidence["parcels"]
            candidates.append(v)
            evidence.update(tier=v["tier"], binding_gate=v["binding_gate"])
    cache_bytes(path(zone, "details"), json.dumps(diagnostics, allow_nan=False).encode())
    return dict(
        **stats,
        screened=len(parcels),
        relief_options=len(options),
        evaluated=len(candidates),
        overlaps=overlaps,
        rows=[v for v in candidates if v["tier"] != "fail"],
    )


def verdict(v):
    from decimal import Decimal

    tier, gate, evidence = decide(v, CFG)
    # The shared helper covers raw relief and return. Apply the same configured
    # single-miss rule to measured vertical above a qualified line.
    if (
        v["gates"]["floor"] is False
        and all(ok is True for k, ok in v["gates"].items() if k != "floor")
        and v["ski_ac_above_floor"]
        and v["floor_m"] is not None
    ):
        value = v["vert_above_snowline_m"]
        limit = CFG["minimum_vertical_m"]
        delta = Decimal(str(limit)) - Decimal(str(value))
        if 0 < delta <= CFG["discretion_margin_m"]:
            return (
                "discretion",
                "floor",
                dict(measured_m=value, threshold_m=limit, shortfall_m=str(delta)),
            )
    return tier, gate, evidence


def run(zone):
    result = screening(zone)
    cache_bytes(path(zone, "screen"), json.dumps(result, allow_nan=False).encode())
    return result


def distinct_pass_sites(rows):
    """Connected components through shared parcel keys, including bridges."""
    sites = []
    for row in rows:
        if row["tier"] != "pass":
            continue
        keys = set(row["parcel"].split(" + "))
        connected = [site for site in sites if site & keys]
        sites = [site for site in sites if site not in connected]
        sites.append(keys.union(*connected))
    return len(sites)


def publish():
    zones = {}
    rows = []
    evidence = []
    for zone in ACTIVE:
        stats = json.loads(path(zone, "screen").read_bytes())
        selected = stats.pop("rows")
        rows.extend(selected)
        stats.setdefault("assemblies", 0)
        stats["passes"] = sum(v["passed"] for v in selected)
        stats["distinct_pass_sites"] = distinct_pass_sites(selected)
        zones[zone] = stats
        for item in json.loads(path(zone, "details").read_bytes()):
            if item["tier"] == "fail":
                evidence.append({k: item[k] for k in EVIDENCE})
    rows.sort(key=priority)
    for i, row in enumerate(rows, 1):
        row["deck_rank"] = i
    data = dict(
        zones=zones,
        passes=sum(v["passed"] for v in rows),
        distinct_pass_sites=distinct_pass_sites(rows),
        failures=evidence,
    )
    check_report(data)
    for name, obj in [("report", data), ("plots", dict(rows=rows))]:
        (OUT / (name + ".json")).write_text(json.dumps(obj, allow_nan=False, indent=2) + "\n")


EVIDENCE = "zone parcel lat lon acres road_m drop floor_m se_m n above_m ski_ac return_m usfs blm storm station binding_gate".split()


def check_report(data):
    from check_snowrecon_privacy import require

    require(
        set(data) == {"zones", "passes", "distinct_pass_sites", "failures"}
        and set(data["zones"]) == set(ACTIVE),
        "Bear River report",
    )
    for item in data["failures"]:
        require(
            set(item) == set(EVIDENCE)
            and item["zone"] in ACTIVE
            and re.fullmatch(r"[A-Z0-9]{14}(?: \+ [A-Z0-9]{14}){0,2}", item["parcel"])
            and re.fullmatch(r"US[A-Z0-9]{9}", item["station"]),
            "Idaho keys",
        )
        require(
            all(
                item[k] is None or isinstance(item[k], (int, float)) and math.isfinite(item[k])
                for k in set(EVIDENCE) - {"parcel", "zone", "station", "binding_gate"}
            ),
            "Idaho metrics",
        )
        require(
            item["binding_gate"] in ("floor", "return", "road", "capacity", "steep", "cat", "relief"),
            "Idaho rejection",
        )
        if item["binding_gate"] == "floor":
            require(
                item["floor_m"] is not None and (item["above_m"] < MIN_RELIEF or not item["ski_ac"]),
                "floor evidence",
            )
        if item["binding_gate"] == "return":
            require(
                item["return_m"] < CFG["minimum_return_m"] - CFG["discretion_margin_m"], "return evidence"
            )
    for z, stats in data["zones"].items():
        fields = set(
            "private_proxy queried floor_m n assemblies screened relief_options evaluated passes distinct_pass_sites".split()
        )
        require(
            set(stats) == fields | {"overlaps", "rejected"}
            and all(stats[k] is None or isinstance(stats[k], (int, float)) for k in fields)
            and all(re.fullmatch("[A-Z0-9]{14}", v) for v in stats["overlaps"])
            and set(stats["rejected"]) == {"road", "floor", "return"}
            and all(type(n) is int for n in stats["rejected"].values()),
            z,
        )
        require(
            stats["evaluated"] + sum(stats["rejected"].values()) == stats["relief_options"],
            z,
        )


def check():
    from check_snowrecon_privacy import require

    data = json.loads((OUT / "report.json").read_bytes())
    check_report(data)
    deck = json.loads((OUT / "plots.json").read_bytes())
    rows = deck["rows"]
    require(set(deck) == {"rows"} and isinstance(rows, list), "Bear River shard")
    require(
        data["passes"] == sum(r["tier"] == "pass" for r in rows)
        and data["distinct_pass_sites"] == distinct_pass_sites(rows),
        "Bear River sites",
    )
    for z, stats in data["zones"].items():
        survivors = [r for r in rows if r["zone"] == z]
        failures = [v for v in data["failures"] if v["zone"] == z]
        require(
            len(survivors) + len(failures) == stats["relief_options"]
            and stats["passes"] == sum(r["tier"] == "pass" for r in survivors)
            and stats["distinct_pass_sites"] == distinct_pass_sites(survivors),
            z,
        )
        for gate, n in stats["rejected"].items():
            require(sum(v["binding_gate"] == gate for v in failures) >= n, z)
    # Do not allow arbitrary fields from a future rerun to reach public cards.
    if rows:
        from check_snowrecon_polygons import check_inholdings
        from check_snowrecon_privacy import coordinates

        require(not check_inholdings(rows), "Bear River geometry")
        template = json.loads((west.DOCS / "snowrecon_us/wave2/plots.json").read_bytes())["rows"][0]
        for r in rows:
            ids = r["parcel"].split(" + ")
            require(
                set(r) == set(template)
                and r["zone"] in ACTIVE
                and r["area"] == ZONES[r["zone"]][0] + ", ID"
                and r["deck"] == "west-us"
                and r["wave"] == 5
                and re.fullmatch("USS[0-9]{4}[A-Z][0-9]{2}S", r["station"])
                and r["snowrecon_id"] == "BR-ID-" + "-".join(ids)
                and all(re.fullmatch("[A-Z0-9]{14}", pid) for pid in ids),
                "Bear River key",
            )
            for k, v in template.items():
                if type(v) in (int, float, bool):
                    require(r[k] is None or isinstance(r[k], (int, float)) and math.isfinite(r[k]), k)
            for route in (r["cat"], r["tracked"]):
                require(
                    set(route) <= {"feasible", "km", "round_trip_m_per_km"}
                    and all(type(n) in (int, float, bool) for n in route.values()),
                    "route",
                )
            for g in [r["geometry"], *r["parcels"]]:
                require(
                    set(g) == {"type", "coordinates"}
                    and g["type"] in ("Polygon", "MultiPolygon")
                    and coordinates(g["coordinates"], 2 if g["type"] == "Polygon" else 3),
                    "rings",
                )
            require(sh.union_all([shape(g) for g in r["parcels"]]).equals(shape(r["geometry"])), "assembly")
            require(
                set(r["gates"]) == set(template["gates"])
                and all(v is None or type(v) is bool for v in r["gates"].values())
                and r["floor_verdict"] in ("pass", "fail", "unverified")
                and r["calibration"] == card_calibration(r)
                and (r["tier"], r["binding_gate"], r["discretion"]) == verdict(r)
                and r["tier"] != "fail"
                and r["passed"] == (r["tier"] == "pass"),
                "Idaho gates",
            )

    fits = json.loads((OUT / "fits.json").read_bytes())
    require(set(fits) == set(ZONES), "Bear River fits")
    for z, (county, bounds) in ZONES.items():
        r = fits[z]
        fields = set("n lat lon r2 floor_m se_m".split())
        require(
            set(r) == fields | {"county", "bounds", "basis"}
            and r["county"] == county
            and r["bounds"] == list(bounds)
            and r["basis"] in ("D_star", "unverified")
            and all(r[k] is None or isinstance(r[k], (int, float)) for k in fields),
            z,
        )
    print("Checked Bear River and Pioneer evidence", len(data["failures"]))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fits", "screen", "check"])
    action = parser.parse_args().action
    if action == "fits":
        (OUT / "fits.json").write_text(json.dumps(fit_table(), indent=2, allow_nan=False) + "\n")
    elif action == "screen":
        prepare()
        for name in ACTIVE:
            run(name)
        publish()
        check()
    else:
        check()
