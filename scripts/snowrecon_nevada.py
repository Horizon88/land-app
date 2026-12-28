"""Nevada mountain windows, December 2026.

Run python scripts/snowrecon_nevada.py from the repository root. An empty .nv
directory fetches new inputs. Preserve it to re-screen the same nine windows.
Weather uses the shared SnowRecon GHCN cache. The NDWR request asks only for
APN, acreage and geometry. Areas on cards are measured in UTM 11N.

Screen unambiguous single polygons >=10 acres with centroids in the window,
3DEP coverage and <=1% PAD-US fee overlap. This is a private-land proxy.
Pairs must share >=30 m of boundary. Reject known Ruby overlaps before pairing.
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
from concurrent.futures import ThreadPoolExecutor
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

SOURCE = (
    "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
)
WINDOWS = {
    "Ruby": ("Elko", (-115.58, 40.31, -115.32, 40.72)),
    "East Humboldt": ("Elko", (-115.25, 40.78, -114.93, 41.07)),
    "Jarbidge": ("Elko", (-115.62, 41.66, -115.22, 41.95)),
    "Independence": ("Elko", (-116.18, 41.25, -115.87, 41.65)),
    "Toiyabe North": ("Lander", (-117.28, 39.18, -116.96, 39.53)),
    "Toiyabe South": ("Nye", (-117.48, 38.52, -117.14, 38.96)),
    "Toquima": ("Nye", (-117.02, 38.56, -116.69, 38.95)),
    "Monitor": ("Nye", (-116.71, 38.46, -116.38, 38.92)),
    "Santa Rosa": ("Humboldt", (-117.82, 41.39, -117.47, 41.88)),
}
CACHE = Path(".nv")
# The merged US config lacks the discretion margin. Prefer it once present.
CFG = {**json.loads(Path(__file__).with_suffix(".json").read_bytes()), **us.CFG}


def acquire():
    CACHE.mkdir(exist_ok=True)
    west.CACHE = CACHE
    for name, (county, bounds) in WINDOWS.items():
        west.ZONES[name] = bounds
        west.PARCELS[name] = SOURCE, "APN,Acres", f"County='{county}'"

    def load(job):
        for attempt in range(3):
            try:
                return west.download(*job)
            except requests.RequestException:
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(6) as pool:
        list(
            pool.map(
                load,
                [(name, layer) for layer in ("lots", "dem", "pad", "2", "6", "8") for name in WINDOWS],
            )
        )


def weather():
    stations = snow.fetch("stations", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt")
    sites = {}
    for line in stations.splitlines():
        if line.startswith("USS"):
            key, lat, lon, elev, *_ = line.split()
            if 37 < float(lat) < 43 and -120 < float(lon) < -113:
                sites[key] = (float(lat), float(lon), float(elev))

    def observe(key):
        data = snow.ghcn((key, sites[key][2]))
        return key, snow.metric(data), us.storm_days(data[2])["interval"]

    with ThreadPoolExecutor(5) as pool:
        data = list(pool.map(observe, sites))
    return [(k, sites[k][:2], m, d) for k, m, d in data]


def floor_for(point, sites, anchor):
    samples = [m for _, pt, m, _ in sites if m and snow.distance(point, pt) <= CFG["radius_km"]]
    fit = snow.fit(samples)
    snow.calibrate({"McCall": anchor, "NV": fit})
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
    if exception and (
        not unknown
        or (
            # Explicitly retained Santa Rosa lead. Neither unknown is verified.
            v["snowrecon_id"] == "NV-HUMBOLDT-4014113"
            and binding == "intermediate"
            and unknown == ["floor", "capacity"]
        )
    ):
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


def screen(name, sites, anchor, ruby):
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
    roads = sh.STRtree([project(shape(f["geometry"])) for layer in ("2", "6", "8") for f in read(layer)])
    parcels = read("lots")
    counts = Counter(f["properties"]["APN"] for f in parcels)
    lots, overlaps, rows = {}, {}, []
    with rasterio.open(CACHE / (name + "dem")) as ds:
        assert ds.crs.to_epsg() == crs
        for ft in parcels:
            pid = ft["properties"]["APN"]
            if not pid or not re.fullmatch(r"[0-9-]+", pid) or counts[pid] != 1:
                continue
            g = sh.make_valid(shape(ft["geometry"]))
            hits = [
                k
                for k, poly in ruby.items()
                if g.intersection(poly).area > 0.01 * min(poly.area, g.area)
            ]
            if hits:
                overlaps[pid] = hits
                continue
            if not zone.contains(g.centroid) or g.geom_type != "Polygon":
                continue
            p = project(g)
            if p.area < 10 * west.ACRE or not box(*ds.bounds).contains(p.buffer(50)):
                continue
            if sh.union_all([poly.intersection(p) for _, poly in pad]).area > 0.01 * p.area:
                continue
            lots[pid] = p
        pairs = 0
        for ids, p in br.candidates(lots):
            pairs += len(ids) == 2
            center = west.from_metres(p.centroid, crs)
            point = round(center.y, 6), round(center.x, 6)
            fit = floor_for(point, sites, anchor)
            metrics = above_floor(ds, p, fit)
            if metrics is None:
                continue
            terrain = west.terrain(ds, p, *point)
            # Use this window's calibrated station sample, including CA.
            terrain.pop("calibration")
            terrain.update(metrics)
            near = {agency for agency, poly in pad if poly.distance(p) <= 50}
            g = west.from_metres(p, crs)
            v = dict(
                deck="nevada",
                area=f"{name} · {county}, NV",
                parcel=" + ".join(ids),
                snowrecon_id="NV-" + county.upper() + "-" + "-".join(ids),
                lat=point[0],
                lon=point[1],
                m2=round(p.area),
                geometry=g.__geo_interface__,
                parcel_shapes=[west.from_metres(lots[k], crs).__geo_interface__ for k in ids],
                road_m=math.ceil(p.distance(roads.geometries[roads.nearest(p)])),
                usfs_adjacent="USFS" in near,
                blm_adjacent="BLM" in near,
                public_adjacent=bool(near),
                **fit,
                **terrain,
            )
            rank(v)
            if v["drop"] >= CFG["minimum_vertical_m"] or v["tier"] == "discretion":
                rows.append(v)
    print(name, len(parcels), len(lots), pairs, len(rows), overlaps, flush=True)
    return dict(records=len(parcels), singles=len(lots), pairs=pairs, also_in=overlaps), rows


def build():
    sites = weather()
    anchor = snow.fit(
        json.loads(Path("data/snowrecon_snowline.json").read_bytes())["regions"]["McCall"]["stations"]
    )
    ruby = {
        ft["properties"]["id"]: shape(ft["geometry"])
        for ft in json.loads(Path("docs/snowrecon_plots.geojson").read_bytes())["features"]
        if ft["properties"]["deck"] == "ruby"
    }
    assert len(ruby) == 18
    counts, rows = {}, []
    for name in WINDOWS:
        counts[name], cards = screen(name, sites, anchor, ruby)
        rows.extend(cards)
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
        county = v["area"].split(" · ")[1]
        keys = {(county, pid) for pid in v["parcel"].split(" + ")}
        if used.isdisjoint(keys):
            cards.append(v)
            used.update(keys)
    rows = cards
    for i, v in enumerate(rows, 1):
        v["deck_rank"] = i
    path = Path("docs/nevada/index.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        json.dumps(
            stamped("docs/nevada/index.json", dict(screened=counts, rows=rows)),
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )


if __name__ == "__main__":
    acquire()
    build()
