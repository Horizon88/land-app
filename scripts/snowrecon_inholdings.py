"""Parcel-first Western US pilot. Run from root with the requirements installed."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import math
from pathlib import Path
import re
from statistics import mean

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
import requests
from scipy.ndimage import map_coordinates
import shapely as sh
from shapely.geometry import box, shape

from snowrecon_core import local_crs, to_metres, from_metres
from snowrecon_inputs import stamped
from snowrecon_snowline import RADIUS, calibrate, distance, fetch, fit, ghcn, metric, verdict
from snowrecon_terrain import diagnose, segment_return
from snowrecon_routes import shortest_path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".west"
DOCS = ROOT / "docs"
ZONES = {
    "MT": (-112.65, 45.90, -112.43, 46.06),
    "ID": (-116.23, 44.80, -116.02, 44.96),
    "WY": (-111.05, 42.65, -110.88, 42.79),
}
PARCELS = {
    "MT": (
        "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0",
        "PARCELID",
        "GISAcres>=80 AND PropType IN ('Vacant Land','Improved Property')",
    ),
    "ID": (
        "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7",
        "PARCEL_ID",
        "County='Valley' AND ASR_ACRES>=80 AND VAL_LAND>0 AND PUBLIC_STD IS NULL",
    ),
    "WY": (
        "https://services1.arcgis.com/mAJPyaZkZWzjRIy7/arcgis/rest/services/Public_Download_Parcels/FeatureServer/0",
        "PIN",
        "LANDUSE IN ('Agricultural','Res Vacant Land','Residential')",
    ),
}
PAD = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Fee_Managers_PADUS/FeatureServer/0"
TIGER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Transportation/MapServer/"
DEM = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"


def download(state, layer):
    zone = box(*ZONES[state])
    crs = local_crs(zone)
    bounds = to_metres(zone, crs).buffer(3200).bounds
    path = CACHE / (state + layer)
    if path.exists():
        return path
    if layer == "dem":
        width, height = [round((bounds[i + 2] - bounds[i]) / 20) for i in (0, 1)]
        r = requests.get(
            DEM,
            params=dict(
                bbox=",".join(map(str, bounds)),
                bboxSR=crs,
                imageSR=crs,
                size=f"{width},{height}",
                format="tiff",
                pixelType="F32",
                f="image",
            ),
            timeout=150,
        )
        r.raise_for_status()
        if r.content[:2] not in (b"II", b"MM"):
            raise ValueError(r.text[:150])
        path.write_bytes(r.content)
    else:
        parcel = layer == "lots"
        if parcel:
            url, fields, where = PARCELS[state]
        elif layer == "pad":
            url, fields, where = PAD, "Own_Name,Own_Type", "1=1"
        else:
            url, fields, where = TIGER + layer, "MTFCC", "MTFCC IN ('S1100','S1200','S1400')"
        extent = zone if parcel else from_metres(box(*bounds), crs)
        params = dict(
            geometry=",".join(map(str, extent.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            outFields=fields,
            where=where,
            f="geojson",
            geometryPrecision=7,
        )
        if parcel:
            params["orderByFields"] = "FID ASC" if state == "WY" else "OBJECTID ASC"
        if not parcel:
            params["maxAllowableOffset"] = 0.00002
        rows = []
        while True:
            r = requests.get(url + "/query", params=params, timeout=120)
            r.raise_for_status()
            data = r.json()
            if "features" not in data:
                raise ValueError(data)
            rows.extend(data["features"])
            if not (
                data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit")
            ):
                break
            if not data["features"] or len(rows) > 30000:
                raise ValueError("pagination")
            params["resultOffset"] = len(rows)
        path.write_text(json.dumps(rows))
    return path


def acquire():
    CACHE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        jobs = [
            pool.submit(download, state, layer)
            for state in ZONES
            for layer in ("lots", "pad", "dem", "2", "6", "8")
        ]
        for job in jobs:
            print(job.result(), flush=True)


COUNTIES = {"MT": "Silver Bow", "ID": "Valley", "WY": "Lincoln"}
STATIONS = {"MT": "USS0012D09S", "ID": "USS0016E11S", "WY": "USS0010G25S"}
ACRE = 4046.8564224


def storm_days(daily):
    """Dec–Mar snow-depth gains >=10 cm. Collapse consecutive storm days."""
    intervals = []
    for winter in range(2017, 2027):
        days = sorted(d for d in daily if d.year + (d.month == 12) == winter and d.month in (12, 1, 2, 3))
        if len(days) < 115:
            continue
        last = None
        rising = False
        for day in days:
            prev = day - timedelta(days=1)
            if prev not in daily:
                last = None
                rising = False
                continue
            gain = daily[day] - daily[prev] >= 10
            if gain and not rising:
                if last:
                    intervals.append((day - last).days)
                last = day
            rising = gain
    return round(mean(intervals), 2) if intervals else None


def regional_fit(state, lines):
    """Apply the shared ten-season completeness and McCall calibration rules."""
    anchor = json.loads((ROOT / "data/snowrecon_snowline.json").read_bytes())["regions"]["McCall"]
    regions = {"McCall": fit(anchor["stations"])}
    if state != "ID":
        center = box(*ZONES[state]).centroid
        nearby = []
        for line in lines.splitlines():
            if not line.startswith("USS"):
                continue
            key, lat, lon, elevation, *_ = line.split()
            if distance((center.y, center.x), (float(lat), float(lon))) <= RADIUS:
                station = metric(ghcn((key, float(elevation))))
                if station:
                    nearby.append(station)
        regions[state] = fit(nearby)
    calibrate(regions)
    return regions["McCall" if state == "ID" else state]


def weather(state):
    key = STATIONS[state]
    lines = fetch("stations", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt")
    elevation = float(next(line.split()[3] for line in lines.splitlines() if line.startswith(key)))
    interval = storm_days(ghcn((key, elevation))[2])
    if interval is None:
        raise ValueError(key)
    region = regional_fit(state, lines)
    return dict(
        station=key,
        pilot_storm_days=interval,
        floor_m=region["floor_m"],
        se_m=region["se_m"],
        floor_stations=region["n"],
    )


def route(z, inside, low, high, step, limit):
    path = shortest_path(np.where(inside, z, np.nan), low, high, step, limit)
    if path is None:
        return dict(feasible=False)
    km = float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum() * step / 1000)
    if not km:
        return dict(feasible=False)
    return dict(
        feasible=True, km=round(km, 3), round_trip_m_per_km=round(float(z[high] - z[low]) / (2 * km), 1)
    )


def terrain(ds, p, *, exact=False):
    window = geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(window)
    z = ds.read(1, window=window, masked=True).filled(np.nan)
    inside = geometry_mask([p], z.shape, dst, invert=True)
    t, _ = diagnose(z, inside, dst.a, "3DEP")
    if not t:
        raise ValueError("DEM void")
    low = np.unravel_index(np.where(inside, z, np.inf).argmin(), z.shape)
    high = np.unravel_index(np.where(inside, z, -np.inf).argmax(), z.shape)
    drop = float(z[high]) - float(z[low]) if exact else float(z[high] - z[low])
    length = float(np.linalg.norm(np.subtract(high, low)) * dst.a)
    # Straight chord lift screen with local uphill pitch checks.
    n = max(2, math.ceil(length / dst.a) + 1)
    heights = map_coordinates(z, np.linspace(low, high, n).T, order=1)
    grades = np.diff(heights) * (n - 1) / max(1, length)
    chord = sh.LineString([dst * (j + 0.5, i + 0.5) for i, j in (low, high)])
    lift = (
        drop >= 150
        and p.covers(chord)
        and bool(((grades >= 0) & (grades <= math.tan(math.radians(25)))).all())
    )
    ret = segment_return(z, inside, dst.a, local=p, dst=dst)
    # One independent track per rider/lap, nominal 20 degree descent.
    area = inside.sum() * dst.a**2 * (t["pct_15_25"] + t["pct_25_35"]) / 100
    days = area * 0.5 / (12 * 6 * 8 * max(1, drop / math.tan(math.radians(20))))
    # 16 sightlines from the high point to ground 1 km away.
    y, x = high
    radius = math.ceil(1000 / dst.a)
    view_window = rasterio.windows.Window(
        window.col_off + x - radius, window.row_off + y - radius, 2 * radius + 1, 2 * radius + 1
    )
    view = ds.read(1, window=view_window, boundless=True, masked=True).filled(np.nan)
    angles = np.arange(16) * math.pi / 8
    rays = radius + np.array([np.sin(angles), np.cos(angles)])[:, :, None] * np.linspace(
        0, 1000 / dst.a, radius + 1
    )
    profile = map_coordinates(view, rays, order=1)
    line = np.linspace(z[high] + 2, profile[:, -1], radius + 1).T
    clear = (profile[:, :-1] < line[:, :-1]).all(axis=1) & (profile[:, -1] < z[high] - 100)
    return dict(
        view_rays=int(clear.sum()),
        low=math.floor(z[low]),
        high=math.floor(z[high]),
        drop=drop if exact else math.floor(drop),
        intermediate=t["pct_15_25"],
        return_15_25_m=ret if exact else math.floor(ret),
        steep_sustained=t["steep_sustained"],
        steep_max_run_m=t["steep_max_run_m"],
        lift=lift,
        pilot_capacity_days=math.floor(days * 100) / 100,
        cat=route(z, inside, low, high, dst.a, 25),
        tracked=route(z, inside, low, high, dst.a, 15),
    )


def rank(v):
    days, cat = v["pilot_capacity_days"], v["cat"]
    floor = verdict(v["low"], v["floor_m"], v["se_m"])
    above = None if v["floor_m"] is None else round(max(0, v["high"] - max(v["low"], v["floor_m"])))
    gates = dict(
        floor={"pass": True, "fail": False}.get(floor),
        vertical=v["drop"] >= 150,
        road=v["road_m"] <= 1000,
        steep=not v["steep_sustained"],
        intermediate=v["return_15_25_m"] >= 150,
        cat=cat["feasible"],
    )
    score = (
        30 * max(0, 1 - v["road_m"] / 1500)
        + 15 * (floor == "pass")
        + 15 * min(1, v["return_15_25_m"] / 150)
        + 8 * min(1, v["drop"] / 300)
        + 2 * v["view_rays"] / 16
        + 10 * min(1, days / 5)
        + 5 * min(1, days / v["pilot_storm_days"])
        + 8 * min(1, cat.get("round_trip_m_per_km", 0) / 200)
        + 4 * (v["lift"] or v["tracked"]["feasible"])
        + 3 * v["usfs_adjacent"]
        - 20 * v["steep_sustained"]
    )
    v.update(
        score=round(max(0, score), 1),
        gates=gates,
        passed=all(ok is True for ok in gates.values()),
        floor_verdict=floor or "unverified",
        vert_above_snowline_m=above,
    )


def screen(state):
    zone = box(*ZONES[state])
    crs = local_crs(zone)

    def read(layer):
        for f in json.loads((CACHE / (state + layer)).read_text()):
            yield f["properties"], shape(f["geometry"])

    def project(g):
        return sh.make_valid(to_metres(g, crs))

    study = to_metres(zone, crs).buffer(3300)
    pad = [(a["Own_Name"], project(g).intersection(study)) for a, g in read("pad")]
    roads = sh.STRtree([project(g) for layer in ("2", "6", "8") for _, g in read(layer)])
    weather_data = weather(state)
    rows = []
    lots, ambiguous = {}, set()
    for a, g in read("lots"):
        pid = a[PARCELS[state][1]]
        if pid in lots and not lots[pid].equals(g):
            ambiguous.add(pid)
        lots[pid] = g
    with rasterio.open(CACHE / (state + "dem")) as ds:
        assert ds.crs.to_epsg() == crs
        for pid, g in lots.items():
            if pid in ambiguous or not pid or (state == "MT" and not pid.startswith("01")):
                continue
            p = project(g)
            if (
                p.area < 80 * ACRE
                or not zone.contains(g.centroid)
                or not box(*ds.bounds).contains(p.buffer(50))
            ):
                continue
            if not re.fullmatch("[A-Z0-9-]+", pid):
                raise ValueError("unexpected parcel identifier")
            nearby = [(name, poly) for name, poly in pad if poly.distance(p) <= 50]
            if any(poly.intersection(p).area > 0.01 * p.area for _, poly in nearby):
                continue
            centre = from_metres(p.centroid, crs)
            v = dict(
                deck="west-us",
                snowrecon_id=f"WEST-{state}-{pid}",
                parcel=pid,
                area=COUNTIES[state] + ", " + state,
                lat=round(centre.y, 6),
                lon=round(centre.x, 6),
                m2=round(p.area),
                road_m=math.ceil(p.distance(roads.geometries[roads.nearest(p)])),
                usfs_adjacent=any(name == "USFS" for name, _ in nearby),
                public_adjacent=bool(nearby),
                **weather_data,
                **terrain(ds, p),
            )
            rank(v)
            rows.append((v, g))
    print(state, len(rows), sum(v["passed"] for v, g in rows), flush=True)
    return rows


def build():
    acquire()
    cards, counts = [], {}
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(screen, ZONES))
    for state, rows in zip(ZONES, results):
        counts[state] = len(rows)
        for v, g in rows:
            if v["drop"] >= 150:
                cards.append(dict(v, geometry=g.__geo_interface__))
    cards.sort(key=lambda v: (not v["passed"], -v["score"], v["snowrecon_id"]))
    for i, v in enumerate(cards, 1):
        v["deck_rank"] = i
    out = DOCS / "snowrecon_inholdings.json"
    data = stamped("docs/snowrecon_inholdings.json", dict(screened=counts, rows=cards))
    out.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    build()
