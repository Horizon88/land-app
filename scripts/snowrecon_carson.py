"""Carson mountain windows, December 2026.

Run python scripts/snowrecon_carson.py from the repository root. An empty .carson
directory fetches new inputs. Preserve it to re-screen the same study windows.
Weather uses the shared SnowRecon GHCN cache. Nevada and California parcel requests ask only for
parcel ID and geometry. Areas on cards are measured in UTM 11N.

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

NV = "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
CA = "https://services5.arcgis.com/bz1uwWPKUInZBK94/arcgis/rest/services/CA_Statewide_Parcels_Public_view/FeatureServer/0"
WINDOWS = {
    "Mount Rose": ("Washoe", (-120, 39.22, -119.805, 39.47)),
    "Spooner": ("Carson City", (-119.96, 39.08, -119.78, 39.23)),
    "Kingsbury": ("Douglas", (-119.97, 38.77, -119.79, 39.1)),
    "Woodfords": ("Alpine", (-120, 38.60, -119.65, 38.87)),
    "Markleeville": ("Alpine", (-119.95, 38.36, -119.53, 38.60)),
    "Walker": ("Mono", (-119.67, 38.25, -119.32, 38.69)),
    "Bridgeport": ("Mono", (-119.55, 38.0, -119.08, 38.25)),
    "June Lake": ("Mono", (-119.31, 37.74, -118.93, 38.0)),
    "Mammoth": ("Mono", (-119.10, 37.46, -118.62, 37.74)),
    "Bishop": ("Inyo", (-118.75, 37.13, -118.35, 37.47)),
    "Big Pine": ("Inyo", (-118.55, 36.84, -118.21, 37.13)),
    "Lone Pine": ("Inyo", (-118.37, 36.48, -118.04, 36.84)),
}


def state(county):
    return "NV" if county in {"Washoe", "Carson City", "Douglas"} else "CA"


CACHE = Path(".carson")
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
    size = 640 if name == "Bishop" else 700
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
        if state(county) == "NV":
            west.PARCELS[name] = NV, "APN", f"County='{county}' AND Acres>=10"
        else:
            west.PARCELS[name] = (
                CA,
                "PARCEL_APN",
                f"COUNTYNAME='{county.upper()}' AND Shape__Area>=30000",
            )

    def load(job):
        for attempt in range(5):
            try:
                if job[1] == "dem":
                    return tiled_dem(job[0])
                return west.download(*job)
            except (requests.RequestException, ValueError):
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
        if x["stateCode"] in {"CA", "NV"} and 35 < x["latitude"] < 41 and -122 < x["longitude"] < -116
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
    snow.calibrate({"McCall": anchor, "Sierra": fit})
    km, key, interval = min((snow.distance(point, pt), k, d) for k, pt, _, d in sites if d)
    return dict(
        station=key,
        station_km=round(km, 1),
        pilot_storm_days=interval,
        floor_stations=len(samples),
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
    field = "APN" if state(county) == "NV" else "PARCEL_APN"
    counts = Counter(f["properties"][field] for f in parcels)
    lots, rows = {}, []
    with rasterio.open(CACHE / (name + "dem")) as ds:
        assert ds.crs.to_epsg() == crs
        for ft in parcels:
            pid = ft["properties"][field]
            if not pid or not re.fullmatch(r"[0-9]{5,14}", pid) or counts[pid] != 1:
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
            # Use this window's calibrated station sample, including CA.
            terrain.pop("calibration")
            terrain.update(metrics)
            near = {agency for agency, poly in pad if poly.distance(p) <= 50}
            g = west.from_metres(p, crs)
            v = dict(
                deck="carson",
                area=f"{name} · {county}, {state(county)}",
                parcel=" + ".join(ids),
                snowrecon_id=state(county)
                + "-"
                + county.upper().replace(" ", "")
                + "-"
                + "--".join(ids),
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


# Supplement PAD-US fee lands with local government and utility holdings.
LOCAL = "https://services1.arcgis.com/jUJYIo9tSA7EHvfZ/arcgis/rest/services/Public_Land_Ownership_view/FeatureServer/0"


def local_lands(name):
    path = CACHE / (name + "local")
    if not path.exists():
        params = dict(
            geometry=",".join(map(str, WINDOWS[name][1])),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            where="Own_Level IN ('City','County','Special District','Tribal')",
            outFields="OBJECTID",
            geometryPrecision=7,
            f="geojson",
        )
        r = requests.get(LOCAL + "/query", params=params, timeout=120)
        r.raise_for_status()
        data = r.json()
        if data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit"):
            raise ValueError("Incomplete local public land coverage")
        path.write_text(json.dumps([f["geometry"] for f in data["features"]]))
    return json.loads(path.read_bytes())


def exclude_local_land(rows):
    by_name = {}
    for v in rows:
        if not v["area"].endswith(", CA"):
            yield v
            continue
        name = v["area"].split(" · ")[0]
        if name not in by_name:
            by_name[name] = sh.STRtree([sh.make_valid(shape(g)) for g in local_lands(name)])
        tree = by_name[name]
        p = shape(v["geometry"])
        intersections = [tree.geometries[i].intersection(p) for i in tree.query(p)]
        if not intersections or sh.union_all(intersections).area <= p.area * 0.01:
            yield v


def publish(counts, rows):
    from check_carson import check_carson

    rows = list(exclude_local_land(rows))
    # OpenSkiMap ski_areas.geojson, Diamond Peak representative point.
    # A control can pass the terrain gates without being a new private lead.
    diamond_peak = sh.Point(-119.91605283384614, 39.25359379046155)
    for v in rows:
        v["resort_control"] = bool(shape(v["geometry"]).covers(diamond_peak))
    rows.sort(
        key=lambda v: (
            v["resort_control"],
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
    path = Path("docs/snowrecon_us/carson/index.json")
    path.parent.mkdir(exist_ok=True, parents=True)
    data = json.dumps(
        stamped("docs/snowrecon_us/carson/index.json", dict(screened=counts, rows=rows)),
        allow_nan=False,
        separators=(",", ":"),
    )
    check_carson(json.loads(data))
    path.write_text(data + "\n")


if __name__ == "__main__":
    acquire()
    build()
