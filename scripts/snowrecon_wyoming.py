"""Wyoming Bighorns, Snowy Range and Sierra Madre screen with Idaho backup windows."""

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

from snowrecon_wave2 import CFG

MIN_RELIEF = CFG["minimum_vertical_m"] - CFG["discretion_margin_m"]
CACHE = west.CACHE / "wyoming"
ZONES = {
    "Big Horn foothills": ("WY", "Sheridan", (-107.50, 44.51, -107.03, 44.78)),
    "Bighorn north": ("WY", "Sheridan", (-107.56, 44.78, -107.23, 44.99)),
    "Clear Creek": ("WY", "Johnson", (-106.98, 44.22, -106.72, 44.48)),
    "Crazy Woman": ("WY", "Johnson", (-107.09, 43.94, -106.76, 44.22)),
    "Shell": ("WY", "Big Horn", (-107.91, 44.42, -107.51, 44.72)),
    "Ten Sleep": ("WY", "Washakie", (-107.48, 43.86, -107.13, 44.19)),
    "Centennial": ("WY", "Albany", (-106.22, 41.20, -105.96, 41.52)),
    "Woods Landing": ("WY", "Albany", (-106.28, 41.01, -105.94, 41.20)),
    "Saratoga": ("WY", "Carbon", (-106.79, 41.12, -106.37, 41.41)),
    "Encampment": ("WY", "Carbon", (-107.14, 41.01, -106.79, 41.24)),
    "Idaho City": ("ID", "Boise", (-116.03, 43.72, -115.69, 43.96)),
    "Placerville": ("ID", "Boise", (-116.14, 43.96, -115.77, 44.19)),
    "Lowman": ("ID", "Boise", (-115.77, 43.96, -115.37, 44.20)),
    "Mores Creek": ("ID", "Boise", (-115.69, 43.72, -115.38, 43.96)),
    "Soldier": ("ID", "Camas", (-115.01, 43.38, -114.67, 43.63)),
}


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


WY = "https://services3.arcgis.com/r0iJ85SKZ4zAzz3P/arcgis/rest/services/Wyoming_Parcels_for_2026/FeatureServer/0"


def source(zone):
    state, county, _ = ZONES[zone]
    if state == "ID":
        # Neither county supplies land value or ownership class.
        # These are terrain leads only, never verified private lots.
        url, key, _ = west.PARCELS["ID"]
        return url, key, f"County='{county}' AND ASR_ACRES>=80", "OBJECTID"
    county = county.upper().replace("BIG HORN", "BIGHORN")
    return WY, "parcelnb", f"jurisdicti='{county}' AND assessedva>0 AND landgrossa>=80", "FID"


def window_fit(zone):
    c = box(*ZONES[zone][2]).centroid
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
        cache_bytes(out, r.content)
        return
    params = dict(
        geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326, f="geojson", geometryPrecision=7
    )
    if layer == "lots":
        extent = query_extent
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
    return np.r_[False, high - low >= MIN_RELIEF][labels]


def fetch_context(zone):
    from rasterio.windows import get_data_window, bounds

    fit = window_fit(zone)
    download(zone, "dem")
    region = box(*ZONES[zone][2])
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
    CACHE.mkdir(parents=True, exist_ok=True)
    for zone in ZONES:
        fit = window_fit(zone)
        print(zone, fit["n"], fit["floor_m"], flush=True)
    with ThreadPoolExecutor(4) as pool:
        jobs = {pool.submit(fetch_context, z): z for z in ZONES}
        for job in as_completed(jobs):
            print("Layers", jobs[job], job.exception() or "ok", flush=True)
        if any(job.exception() for job in jobs):
            raise ValueError("Incomplete source layers")


def tribal_areas(region):
    import fiona

    archive = CACHE / "tl_2025_us_aiannh.zip"
    if not archive.exists():
        r = requests.get("https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/" + archive.name, timeout=120)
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


def screening(zone):
    state, county, bounds = ZONES[zone]
    region = box(*bounds)
    crs = local_crs(region)
    if not path(zone, "lots").exists():
        raise FileNotFoundError(zone)
    fit = window_fit(zone)
    queried = len(json.loads(path(zone, "lots").read_bytes()))
    rejected = {"road": 0, "floor": 0, "return": 0}
    stats = dict(rejected=rejected, queried=queried, floor_m=fit["floor_m"], n=fit["n"])
    if not queried:
        cache_bytes(path(zone, "details"), b"[]")
        return dict(**stats, screened=0, relief_options=0, evaluated=0, rows=[], overlaps=[])
    tribal = tribal_areas(region)
    climate = weather(zone)
    old = json.loads((west.DOCS / "snowrecon_inholdings.json").read_bytes())["rows"]
    old.extend(json.loads((west.DOCS / "snowrecon_us/wave2/plots.json").read_bytes())["rows"])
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
        allowed = terrain_mask(ds, fit)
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
            w = west.geometry_window(ds, [p])
            cells = allowed[w.toslices()]
            if not (cells & west.geometry_mask([p], cells.shape, ds.window_transform(w), invert=True)).any():
                continue
            if g.intersects(tribal):
                continue
            nearby = fee_index.query(p, predicate="dwithin", distance=50)
            if sum(fees[i].intersection(p).area for i in nearby) > min(5.0, max(1.0, p.area * 0.00005)):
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
        diagnostics = []
        for ids, g, names in options:
            p = to_metres(g, crs)
            road_m = math.ceil(p.distance(roads.geometries[roads.nearest(p)]))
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
                capacity=None,
                cat=None,
                steep=None,
                lift=None,
                tracked=None,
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
                wave=3,
                zone=zone,
                area=county + ", " + state,
                tenure="unverified" if state == "ID" else "private proxy",
                parcel=" + ".join(ids),
                snowrecon_id="W3-" + state + "-" + "-".join(ids),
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
            west.rank(v)
            v["active_capacity_days"] = calibration["models"][CFG["active"]]["days_without_refill"]
            v["ski_ac_above_floor"] = calibration["ski_ac_above_floor"]
            v["vert_above_snowline_m"] = calibration["vert_above_floor_m"]
            v["tier"], v["binding_gate"], v["discretion"] = decide(v, CFG)
            if state == "ID" and v["tier"] != "fail":
                v["tier"], v["binding_gate"] = "unverified", "tenure"
            v["passed"] = v["tier"] == "pass"
            v["calibration"].update(tier=v["tier"], binding_gate=v["binding_gate"])
            evidence.update(
                tier=v["tier"],
                binding_gate=v["binding_gate"],
                capacity=v["active_capacity_days"],
                cat=v["cat"]["feasible"],
                steep=v["steep_sustained"],
                lift=v["lift"],
                tracked=v["tracked"]["feasible"],
            )
            candidates.append(
                dict(v, geometry=g.__geo_interface__, parcels=[lots[pid].__geo_interface__ for pid in ids])
            )
    selected = unique(v for v in candidates if v["tier"] != "fail")
    result = dict(
        **stats,
        screened=len(parcels),
        relief_options=len(options),
        evaluated=len(candidates),
        overlaps=overlaps,
        rows=selected,
    )
    keep = {v["parcel"] for v in selected}
    details = [v for v in diagnostics if v["parcel"] in keep or (state == "WY" and v["tier"] == "fail")]
    cache_bytes(path(zone, "details"), json.dumps(details, allow_nan=False).encode())
    path(zone, "screen").write_text(json.dumps(result, allow_nan=False))
    print(zone, "selected", len(selected), "passed", sum(v["passed"] for v in selected), flush=True)
    return result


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


def report(results):
    """Write a local screening summary with the first rejection reason and any surviving leads."""
    lines = [
        "# Wyoming and Idaho backup screening",
        "",
        "Each row covers one search window. Record counts follow the DEM query envelope and may overlap between windows. Screened parcels passed the footprint, coverage, public-land and prior-deck checks. Options include individual parcels and contiguous pairs and triples. Rejections count the first missed gate per option.",
        "",
        "| Window | County | Floor stations | Floor (m) | Records | Screened | Relief options | Road misses | Floor misses | Return misses | Full evaluations | Selected | Passes |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for zone, (state, county, _) in ZONES.items():
        r = results[zone]
        rejected = r["rejected"]
        if sum(rejected.values()) + r["evaluated"] != r["relief_options"]:
            raise ValueError("Gate accounting mismatch")
        cells = [
            zone,
            county + ", " + state,
            r["n"],
            r["floor_m"] if r["floor_m"] is not None else "Unverified",
            r["queried"],
            r["screened"],
            r["relief_options"],
            rejected["road"],
            rejected["floor"],
            rejected["return"],
            r["evaluated"],
            len(r["rows"]),
            sum(v["passed"] for v in r["rows"]),
        ]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    lines += [
        "",
        "Run `python scripts/snowrecon_wyoming.py` to repeat the screen. Public services can change. The builder caches inputs in `.west/wyoming`.",
        "",
        "The screen uses the 60 km SNOTEL fit and USGS 3DEP at 20 m. It excludes Census TIGER 2025 AIANNH areas and mapped PAD-US fee overlap beyond boundary slivers. Cadastral queries request parcel keys only. Each parcel must have at least 80 acres. Wyoming requires positive assessment. Idaho’s Boise and Camas layers lack populated valuation and public-status fields, so any Idaho terrain lead remains unverified.",
        "",
        "The 150 m relief and return thresholds allow a 5 m review margin. Discretion requires a passing floor and capacity. A weak window fit cannot yield a pass. No candidate is published automatically.",
    ]
    lines.extend(["", "## Unpublished candidates", ""])
    for zone, r in results.items():
        for v in r["rows"]:
            lines.extend(
                [
                    "### " + zone + " · " + v["area"],
                    "",
                    "Parcel keys `" + v["parcel"] + "`",
                    "",
                    f"Centroid {v['lat']}, {v['lon']}. Area {v['m2']} m². Mapped road distance {v['road_m']} m. USFS adjacency {v['usfs_adjacent']}.",
                    "",
                    f"Relief {v['drop']} m. Intermediate return {v['return_15_25_m']} m. Cat route feasibility {v['cat']['feasible']}.",
                    "",
                    f"Above-floor vertical {str(v['vert_above_snowline_m'])+' m' if v['vert_above_snowline_m'] is not None else 'unverified'}. Terrain capacity {str(v['active_capacity_days'])+' days' if v['active_capacity_days'] is not None else 'unverified'}. Tier {v['tier']}. Tenure {v['tenure']}.",
                    "",
                ]
            )
    return "\n".join(lines) + "\n"


def screen_all():
    from concurrent.futures import ProcessPoolExecutor

    # Warm the shared Census cache before spawning workers.
    tribal_areas(box(*next(iter(ZONES.values()))[2]))
    with ProcessPoolExecutor(2) as pool:
        results = dict(zip(ZONES, pool.map(screening, ZONES)))
    cache_bytes(CACHE / "results.json", json.dumps(results, allow_nan=False).encode())
    (CACHE / "report.md").write_text(report(results))
    return results


if __name__ == "__main__":
    prepare()
    screen_all()
