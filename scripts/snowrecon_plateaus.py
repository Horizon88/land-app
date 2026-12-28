"""Southern Utah plateau windows, December 2026.

Run python scripts/snowrecon_plateaus.py from the repository root. An empty .plateaus
directory fetches new inputs. Preserve it to re-screen the same study windows.
Weather uses the shared SnowRecon GHCN cache. UGRC filters private land server-side and returns only
parcel ID and geometry. Areas on cards are measured in UTM 12N.

Screen unambiguous single polygons >=10 acres with centroids in the window,
3DEP coverage and <=1% PAD-US fee overlap. This is a private-land proxy.
Pairs must share >=30 m of boundary.
The 20 m 3DEP screen uses the calibrated floor with a separate discretion tier. Unknown fits retain terrain evidence but cannot pass. Private capacity
uses only the 15-35 degree area above the floor. The separate 12-rider pilot
uses whole-site terrain. Return, cat, tracked and lift tests cover the parcel
as a whole and do not establish that the same corridor stays above the floor.
TIGER proximity and a 50 m fee boundary buffer do not establish access rights.
"""

import json
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import requests
import shapely as sh
from shapely.geometry import box, shape

import snowrecon_bitterroot as br
import snowrecon_inholdings as west
import snowrecon_snowline as snow
import snowrecon_us_gates as us
from snowrecon_inputs import stamped

SOURCE = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_{}/FeatureServer/0"
WINDOWS = {
    "Tushar West": ("Beaver", (-112.67, 38.20, -112.34, 38.54)),
    "Tushar East": ("Piute", (-112.48, 38.19, -112.15, 38.54)),
    "Markagunt West": ("Iron", (-112.98, 37.47, -112.61, 37.85)),
    "Markagunt East": ("Garfield", (-112.77, 37.55, -112.43, 37.94)),
    "Sevier South": ("Garfield", (-112.24, 37.91, -111.77, 38.20)),
    "Sevier Plateau": ("Piute", (-112.15, 38.2, -111.8, 38.54)),
    "Fish Lake": ("Sevier", (-112.08, 38.53, -111.55, 38.89)),
    "Wasatch West": ("Sanpete", (-111.56, 39.12, -111.17, 39.66)),
    "Wasatch East": ("Emery", (-111.4, 39.09, -111.05, 39.58)),
}
CACHE = Path(".plateaus")
# The merged US config lacks the discretion margin. Prefer it once present.
CFG = {**json.loads(Path(__file__).with_suffix(".json").read_bytes()), **us.CFG}


def tiled_dem(name):
    """Smaller exports avoid 3DEP gateway timeouts on broad mountain windows."""
    target = CACHE / (name + "dem")
    if target.exists():
        return target
    zone = box(*WINDOWS[name][1])
    crs = west.local_crs(zone)
    left, bottom, right, top = west.to_metres(zone, crs).buffer(3200).bounds
    width, height = math.ceil((right - left) / 20), math.ceil((top - bottom) / 20)
    grid = rasterio.transform.from_origin(left, top, 20, 20)
    size = 700
    tmp = target.with_suffix(".part")
    with rasterio.open(
        tmp,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        transform=grid,
        crs=crs,
        count=1,
        dtype="float32",
        nodata=-999999,
    ) as dst:
        for y in range(0, height, size):
            for x in range(0, width, size):
                w, h = min(size, width - x), min(size, height - y)
                window = rasterio.windows.Window(x, y, w, h)
                tile = CACHE / f"{name}-{size}-{x}-{y}.tif"
                if not tile.exists():
                    params = dict(
                        bbox=",".join(map(str, dst.window_bounds(window))),
                        bboxSR=crs,
                        imageSR=crs,
                        size=f"{w},{h}",
                        format="tiff",
                        pixelType="F32",
                        f="image",
                    )
                    r = requests.get(west.DEM, params=params, timeout=125)
                    r.raise_for_status()
                    if r.content[:2] not in (b"II", b"MM"):
                        raise ValueError("invalid 3DEP tile")
                    tile.write_bytes(r.content)
                with rasterio.open(tile) as src:
                    if (
                        src.shape != (h, w)
                        or src.crs != dst.crs
                        or not src.transform.almost_equals(dst.window_transform(window), precision=0.01)
                    ):
                        raise ValueError("misaligned 3DEP tile")
                    dst.write(src.read(1, masked=True).filled(dst.nodata), 1, window=window)
    return tmp.replace(target)


def acquire():
    CACHE.mkdir(exist_ok=True)
    west.CACHE = CACHE
    for name, (county, bounds) in WINDOWS.items():
        west.ZONES[name] = bounds
        west.PARCELS[name] = (
            SOURCE.format(county.replace(" ", "")),
            "PARCEL_ID",
            "Shape__Area >= 30000 AND OWN_TYPE = 'Private'",
        )

    def load(job):
        for attempt in range(5):
            try:
                if job[1] == "dem":
                    return tiled_dem(job[0])
                return west.download(*job)
            except requests.RequestException:
                if attempt == 4:
                    raise

    with ThreadPoolExecutor(6) as pool:
        list(
            pool.map(
                load,
                [(name, layer) for layer in ("lots", "dem", "pad", "2", "6", "8") for name in WINDOWS],
            )
        )


def weather():
    meta = snow.snotel_sites()
    # Same unambiguous AWDB/GHCN join as the regional USA model.
    points = {
        x["stationTriplet"]: (x["latitude"], x["longitude"])
        for x in meta
        if x["stateCode"] in {"UT", "NV", "AZ"}
        and 36 < x["latitude"] < 41
        and -114 < x["longitude"] < -110
    }
    regions = {k: dict(point=pt, region="Montana SNOTEL") for k, pt in points.items()}
    matches = [(k, z, t) for _, (k, z, t) in snow.noaa(regions, meta) if t in points]
    counts = Counter(t for _, _, t in matches)
    sites = {k: (*points[t], z) for k, z, t in matches if counts[t] == 1}

    def observe(key):
        data = snow.ghcn((key, sites[key][2]))
        return key, snow.metric(data), us.storm_days(data[2])["interval"]

    with ThreadPoolExecutor(5) as pool:
        data = list(pool.map(observe, sites))
    return [(k, sites[k][:2], m, d) for k, m, d in data]


def floor_for(point, sites, anchor):
    samples = [m for _, pt, m, _ in sites if m and snow.distance(point, pt) <= CFG["radius_km"]]
    fit = snow.fit(samples)
    snow.calibrate({"McCall": anchor, "UT": fit})
    km, key, interval = min((snow.distance(point, pt), k, d) for k, pt, _, d in sites if d)
    return dict(
        station=key,
        station_km=round(km, 1),
        pilot_storm_days=interval,
        floor_stations=len(samples),
        r2=fit["r2"],
        min_station_m=min((m["elev_m"] for m in samples), default=None),
        max_station_m=max((m["elev_m"] for m in samples), default=None),
        floor_m=fit["floor_m"],
        se_m=fit["se_m"],
    )


def capacity(acres, vertical, model):
    return us.capacity(acres, vertical, model)["days_without_refill"]


def above_floor(ds, p, fit):
    win = rasterio.features.geometry_window(ds, [p], pad_x=2, pad_y=2)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    mask = rasterio.features.geometry_mask([p], z.shape, ds.window_transform(win), invert=True)
    if not mask.any() or not np.isfinite(z[mask]).all():
        raise ValueError("Incomplete DEM")
    low, high = float(z[mask].min()), float(z[mask].max())
    minimum = CFG["minimum_vertical_m"]
    if high - low < minimum - CFG["discretion_margin_m"]:
        return None
    floor = fit["floor_m"]
    vertical = None if floor is None else max(0, high - max(low, floor))
    if floor is not None and vertical < minimum - CFG["discretion_margin_m"]:
        return None
    gy, gx = np.gradient(z, *ds.res[::-1])
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    a, b = CFG["ski_degrees"]
    ski = mask & (slope >= a) & (slope <= b)
    acres = math.prod(ds.res) / west.ACRE
    above = None if floor is None else float((ski & (z >= floor)).sum()) * acres
    if above == 0:
        return None
    return dict(
        vert_above_snowline_m=vertical,
        ski_ac_above_floor=above,
        private_days=capacity(above, vertical, CFG["active"]),
        pilot_capacity_days=round(capacity(float(ski.sum()) * acres, high - low, "commercial_cat"), 2),
    )


def precise_relief(ds, p):
    # Restore full precision before any gate or shortfall calculation.
    win = rasterio.features.geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(win)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    mask = rasterio.features.geometry_mask([p], z.shape, dst, invert=True)
    low, high = float(z[mask].min()), float(z[mask].max())
    ret = west.segment_return(z, mask, dst.a, local=p, dst=dst)
    return dict(low=low, high=high, drop=high - low, return_15_25_m=float(ret))


def rank(v):
    minimum = CFG["minimum_vertical_m"]
    vert = v["vert_above_snowline_m"]
    days = v["private_days"]
    ret = v["return_15_25_m"]
    # Keep the Western pilot score as a tie-breaker, separate from the gates.
    days_pilot, cat = v["pilot_capacity_days"], v["cat"]
    floor = snow.verdict(v["high"] - minimum, v["floor_m"], v["se_m"])
    score = (
        30 * max(0, 1 - v["road_m"] / 1500)
        + 15 * (floor == "pass")
        + 15 * min(1, ret / CFG["minimum_return_m"])
        + 8 * min(1, v["drop"] / 300)
        + 2 * v["view_rays"] / 16
        + 10 * min(1, days_pilot / 5)
        + 5 * min(1, days_pilot / v["pilot_storm_days"])
        + 8 * min(1, cat.get("round_trip_m_per_km", 0) / 200)
        + 4 * (v["lift"] or v["tracked"]["feasible"])
        + 3 * (v["usfs_adjacent"] or v["blm_adjacent"])
        - 20 * v["steep_sustained"]
    )
    v["score"] = round(max(0, score), 1)
    result = us.evaluate(
        dict(
            vert_above_floor_m=vert,
            ski_ac_above_floor=v["ski_ac_above_floor"] if vert is not None else None,
            se_m=v["se_m"],
            road_m=v["road_m"],
            steep_sustained=v["steep_sustained"],
            return_15_25_m=ret,
            transport=cat["feasible"],
            models={CFG["active"]: dict(days_without_refill=days)},
        )
    )
    gates = {("cat" if k == "transport" else k): g["pass"] for k, g in result["gates"].items()}
    gates["vertical"] = v["drop"] >= minimum
    # "cat" is the Western transport gate. Gross relief and above-floor
    # vertical stay separate. Only one measured cutoff may miss by up to 5 m.
    failed = [k for k, ok in gates.items() if ok is False]
    unknown = [k for k, ok in gates.items() if ok is None]
    shortfalls = {
        "vertical": minimum - v["drop"],
        "intermediate": CFG["minimum_return_m"] - ret,
    }
    if vert is not None and v["ski_ac_above_floor"] > 0:
        shortfalls["floor"] = minimum - vert
    binding = next(iter(failed or unknown), None)
    exception = len(failed) == 1 and 0 < shortfalls.get(binding, 0) <= CFG["discretion_margin_m"]
    if exception and not unknown:
        tier = "discretion"
    elif (
        failed == ["capacity"]
        and not unknown
        and days >= CFG["capacity_target_days"] * CFG["near_capacity_ratio"]
    ):
        tier = "near"
    else:
        tier = "fail" if failed else "unverified" if unknown else "pass"
    v.update(
        gates=gates,
        tier=tier,
        passed=tier == "pass",
        binding_gate=binding,
        floor_verdict={True: "pass", False: "fail", None: "unverified"}[gates["floor"]],
        return_tier=(
            "pass" if gates["intermediate"] else "discretion" if tier == "discretion" else "fail"
        ),
    )


def screen(name, sites, anchor):
    county, bounds = WINDOWS[name]
    zone = box(*bounds)
    crs = west.local_crs(zone)

    def read(layer):
        return json.loads((CACHE / (name + layer)).read_bytes())

    def project(g):
        return sh.make_valid(west.to_metres(g, crs))

    study = project(zone).buffer(3300)
    pad = [
        (f["properties"]["Own_Name"], project(shape(f["geometry"])).intersection(study))
        for f in read("pad")
    ]
    pad = [(k, g) for k, g in pad if not g.is_empty]
    for _, poly in pad:
        sh.prepare(poly)
    lines = (project(shape(f["geometry"])) for layer in ("2", "6", "8") for f in read(layer))
    roads = sh.STRtree([g for g in lines if not g.is_empty])
    parcels = read("lots")
    counts = Counter(f["properties"]["PARCEL_ID"] for f in parcels)
    lots, rows = {}, []
    with rasterio.open(CACHE / (name + "dem")) as ds:
        assert ds.crs.to_epsg() == crs
        for ft in parcels:
            pid = ft["properties"]["PARCEL_ID"]
            if not pid or not re.fullmatch(r"(?=.*[0-9])[A-Z0-9-]{2,40}", pid) or counts[pid] != 1:
                continue
            g = sh.make_valid(shape(ft["geometry"]))
            if not zone.contains(g.centroid) or g.geom_type != "Polygon":
                continue
            p = project(g)
            if p.area < 10 * west.ACRE or not box(*ds.bounds).contains(p.buffer(50)):
                continue
            if any(poly.covers(p) for _, poly in pad):
                continue
            overlap = [poly.intersection(p) for _, poly in pad if poly.intersects(p)]
            if overlap and sh.union_all(overlap).area > 0.01 * p.area:
                continue
            lots[pid] = p
        pairs = routed = 0
        for ids, p in br.candidates(lots):
            pairs += len(ids) == 2
            road = math.ceil(p.distance(roads.geometries[roads.nearest(p)]))
            if road > CFG["road_limit_m"]:
                continue
            center = west.from_metres(p.centroid, crs)
            point = round(center.y, 6), round(center.x, 6)
            fit = floor_for(point, sites, anchor)
            metrics = above_floor(ds, p, fit)
            if metrics is None:
                continue
            days = metrics["private_days"]
            if days is not None and days < CFG["capacity_target_days"] * CFG["near_capacity_ratio"]:
                continue
            routed += 1
            terrain = west.terrain(ds, p, *point)
            # Use this window's calibrated station sample, including the full regional station set.
            terrain.pop("calibration")
            terrain.update(metrics)
            terrain.update(precise_relief(ds, p))
            near = {agency for agency, poly in pad if poly.distance(p) <= 50}
            g = west.from_metres(p, crs)
            v = dict(
                deck="plateaus",
                area=f"{name} · {county}, UT",
                parcel=" + ".join(ids),
                snowrecon_id="UT-" + county.upper().replace(" ", "") + "-" + "--".join(ids),
                lat=point[0],
                lon=point[1],
                m2=round(p.area),
                geometry=g.__geo_interface__,
                road_m=road,
                usfs_adjacent="USFS" in near,
                blm_adjacent="BLM" in near,
                public_adjacent=bool(near),
                **fit,
                **terrain,
            )
            rank(v)
            if v["tier"] != "fail":
                v["parcel_shapes"] = [west.from_metres(lots[k], crs).__geo_interface__ for k in ids]
                rows.append(v)
    print(name, len(parcels), len(lots), pairs, routed, len(rows), flush=True)
    return dict(records=len(parcels), singles=len(lots), pairs=pairs, routed=routed), rows


def build():
    sites = weather()
    anchor = snow.fit(
        json.loads(Path("data/snowrecon_snowline.json").read_bytes())["regions"]["McCall"]["stations"]
    )
    counts, rows = {}, []
    with ProcessPoolExecutor(3) as pool:
        jobs = {name: pool.submit(screen, name, sites, anchor) for name in WINDOWS}
        for name, job in jobs.items():
            counts[name], cards = job.result()
            rows.extend(cards)
    publish(counts, rows)


def unique_candidates(rows):
    """Check every finalist against the entire county before choosing assemblies.

    Neither the area threshold nor the search window may hide a second fragment.
    Fetch IDs alone. Missing IDs and ambiguous IDs disqualify every containing pair.
    """
    by_county = {}
    for v in rows:
        county = WINDOWS[v["area"].split(" · ")[0]][0]
        by_county.setdefault(county, set()).update(v["parcel"].split(" + "))
    verified = set()
    for county, ids in sorted(by_county.items()):
        ordered = sorted(ids)
        for start in range(0, len(ordered), 40):
            batch = ordered[start : start + 40]
            if not all(re.fullmatch(r"(?=.*[0-9])[A-Z0-9-]{2,40}", pid) for pid in batch):
                raise ValueError("Unexpected parcel ID")
            response = requests.get(
                SOURCE.format(county.replace(" ", "")) + "/query",
                params=dict(
                    where="PARCEL_ID IN (" + ",".join("'" + pid + "'" for pid in batch) + ")",
                    outFields="PARCEL_ID",
                    returnGeometry="false",
                    f="json",
                ),
                timeout=90,
            )
            response.raise_for_status()
            data = response.json()
            if data.get("exceededTransferLimit") or "features" not in data:
                raise ValueError("Incomplete county parcel check")
            counts = Counter(f["attributes"]["PARCEL_ID"] for f in data["features"])
            for pid in batch:
                if counts[pid] == 1:
                    verified.add((county, pid))
                else:
                    print("Excluded", county, pid, counts[pid], "records", flush=True)
    return [
        v
        for v in rows
        if all(
            (WINDOWS[v["area"].split(" · ")[0]][0], pid) in verified for pid in v["parcel"].split(" + ")
        )
    ]


def publish(counts, rows):
    from check_plateaus import check_plateaus

    rows = unique_candidates(rows)
    rows.sort(
        key=lambda v: (
            ("pass", "discretion", "near", "unverified", "fail").index(v["tier"]),
            sum(x is not True for x in v["gates"].values()),
            v["drop"] < 250,
            -v["score"],
            v["snowrecon_id"],
        )
    )
    # Publish the strongest alternative per APN. A single lot can otherwise
    # generate dozens of nearly identical pairs with small adjoining lots.
    used = set()
    cards = []
    for v in rows:
        # Reject any union that self-intersects after reprojection.
        if not all(shape(g).is_valid for g in [v["geometry"], *v["parcel_shapes"]]):
            continue
        county = v["area"].split(" · ")[1]
        keys = {(county, pid) for pid in v["parcel"].split(" + ")}
        if used.isdisjoint(keys):
            cards.append(v)
            used.update(keys)
    rows = cards
    for i, v in enumerate(rows, 1):
        v["deck_rank"] = i
    path = Path("docs/snowrecon_us/plateaus/index.json")
    path.parent.mkdir(exist_ok=True, parents=True)
    data = json.dumps(
        stamped("docs/snowrecon_us/plateaus/index.json", dict(screened=counts, rows=rows)),
        allow_nan=False,
        separators=(",", ":"),
    )
    check_plateaus(json.loads(data))
    path.write_text(data + "\n")


if __name__ == "__main__":
    acquire()
    build()
