"""Rich County and Monte Cristo. Publish fits before running the terrain screen."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import math
import re
import sys
from pathlib import Path
from time import sleep

import numpy as np
import requests
import rasterio
import shapely as sh
from shapely.geometry import box, shape

import snowrecon_inholdings as west
import snowrecon_bitterroot as br
import snowrecon_wave2 as wave
from snowrecon_snake_schell import terrain_mask, public_fee

import snowrecon_us_gates as us

OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/rich"
WINDOWS = {
    "Monte Cristo": (-111.50, 41.30, -111.10, 41.60),
    "Bear River Plateau": (-111.50, 41.60, -111.10, 41.80),
    "Garden City": (-111.50, 41.80, -111.10, 42.00),
    "Woodruff": (-111.50, 41.10, -111.10, 41.30),
}


def fits():
    result = {}
    for name, (w, s, e, n) in WINDOWS.items():
        lat, lon = round((s + n) / 2, 6), round((w + e) / 2, 6)
        fit = us.floor(lat, lon)
        result[name] = dict(
            bounds=[w, s, e, n],
            lat=lat,
            lon=lon,
            **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m", "basis")}
        )
    return result


CACHE = Path.home() / ".cache/snowrecon/us/rich"
CFG = us.CFG
SOURCE = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_{}/FeatureServer/0"
FIELDS = "PARCEL_ID"
COUNTIES = ("Rich", "Cache", "Weber")


def setup():
    CACHE.mkdir(exist_ok=True, parents=True)
    west.CACHE = CACHE
    west.ZONES.update(WINDOWS)
    for name, b in WINDOWS.items():
        wave.ZONES[name] = ("UT", "Rich", b)
        for county in COUNTIES:
            west.ZONES[name + county] = b
            west.PARCELS[name + county] = SOURCE.format(county), FIELDS, "Shape__Area >= 30000"
    if fits() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish the current fits first")


def download(job):
    name, layer = job
    for attempt in range(4):
        try:
            path = west.download(name, layer)
            if layer == "lots":
                if any(set(ft["properties"]) != {FIELDS} for ft in json.loads(path.read_bytes())):
                    raise ValueError("Unexpected parcel fields")
            print(name, layer, path.stat().st_size, flush=True)
            return
        except (requests.RequestException, ValueError) as exc:
            print(name, layer, type(exc).__name__, flush=True)
            if attempt == 3:
                raise
            sleep(61 if "429" in str(exc) else 3)


def acquire():
    setup()
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                download, [(name, layer) for layer in ("dem", "pad", "2", "6", "8") for name in WINDOWS]
            )
        )
        list(pool.map(download, [(name + county, "lots") for name in WINDOWS for county in COUNTIES]))


def tribal():
    import fiona

    archive = CACHE / "tl_2025_us_aiannh.zip"
    if not archive.exists():
        r = requests.get(
            "https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/" + archive.name, timeout=120
        )
        r.raise_for_status()
        archive.write_bytes(r.content)
    region = sh.union_all([box(*b) for b in WINDOWS.values()])
    with fiona.open("zip://" + str(archive)) as src:
        return sh.union_all(
            [sh.make_valid(shape(f.geometry)) for f in src.filter(bbox=region.buffer(0.1).bounds)]
        )


def rank(v):
    cal = v["calibration"]
    wave.vertical_rank(v)
    v["vert_above_snowline_m"] = vert = cal["vert_above_floor_m"]
    gates = v["gates"]
    if (
        gates["floor"] is False
        and gates["vertical"]
        and all(ok is True for key, ok in gates.items() if key != "floor")
    ):
        delta = Decimal(str(CFG["minimum_vertical_m"])) - Decimal(str(vert))
        if v["ski_ac_above_floor"] and 0 < delta <= CFG["discretion_margin_m"]:
            v.update(
                tier="discretion",
                binding_gate="floor",
                discretion=dict(
                    measured_m=vert, threshold_m=CFG["minimum_vertical_m"], shortfall_m=str(delta)
                ),
            )
    if v["tier"] == "fail" and gates["vertical"] and cal["tier"] == "near":
        v.update(tier="near", binding_gate=cal["binding_gate"])
    v["passed"] = v["tier"] == "pass"
    v["calibration"] = wave.card_calibration(v)


def screen(name, tribal_land):
    region = box(*WINDOWS[name])
    crs = west.local_crs(region)
    fit = json.loads((OUT / "fits.json").read_bytes())[name]

    def load(layer):
        return json.loads((CACHE / (name + layer)).read_bytes())

    def proj(g):
        return sh.make_valid(west.to_metres(g, crs))

    study = proj(region).buffer(3300)
    pad = [
        (f["properties"]["Own_Name"], proj(shape(f["geometry"])).intersection(study))
        for f in load("pad")
        if public_fee(f["properties"].get("Own_Type"))
    ]
    if not pad:
        raise ValueError("No public fee coverage")
    fees = sh.STRtree([p for _, p in pad])
    roads = sh.STRtree([proj(shape(f["geometry"])) for layer in ("2", "6", "8") for f in load(layer)])
    climate = wave.weather(name)
    rows = []
    counts = {}
    with rasterio.open(CACHE / (name + "dem")) as ds:
        assert ds.crs.to_epsg() == crs
        z = ds.read(1, masked=True).filled(np.nan)
        mask = terrain_mask(z, fit)
        for county in COUNTIES:
            features = load(county + "lots")
            stats = counts[county] = Counter(
                records=len(features),
                private_proxy=0,
                terrain=0,
                above_floor=0 if fit["floor_m"] is not None else None,
                assemblies=0,
                routed=0,
            )
            ids = Counter(f["properties"][FIELDS] for f in features)
            lots = {}
            for f in features:
                pid = f["properties"][FIELDS]
                if not pid or ids[pid] != 1 or not re.fullmatch(r"[0-9-]{8,16}", pid):
                    continue
                g = sh.make_valid(shape(f["geometry"]))
                if (
                    g.geom_type != "Polygon"
                    or not region.contains(g.centroid)
                    or g.intersects(tribal_land)
                ):
                    continue
                p = proj(g)
                if (
                    p.geom_type != "Polygon"
                    or p.area < 10 * west.ACRE
                    or not box(*ds.bounds).contains(p.buffer(50))
                ):
                    continue
                overlap = [p.intersection(pad[i][1]) for i in fees.query(p, predicate="intersects")]
                if overlap and sh.union_all(overlap).area > p.area * 0.01:
                    continue
                stats["private_proxy"] += 1
                win = west.geometry_window(ds, [p])
                inside = west.geometry_mask(
                    [p], (int(win.height), int(win.width)), ds.window_transform(win), invert=True
                )
                if not (inside & mask[win.toslices()]).any():
                    continue
                cells = z[win.toslices()][inside]
                if not np.isfinite(cells).all():
                    raise ValueError("DEM gap")
                if fit["floor_m"] is not None and cells.max() >= fit["floor_m"]:
                    stats["above_floor"] += 1
                stats["terrain"] += 1
                lots[pid] = p
            for members, p in br.candidates(lots):
                if p.geom_type != "Polygon" or (len(members) > 1 and p.area > 200 * 10000):
                    continue
                stats["assemblies"] += int(len(members) > 1)
                low, high = wave.relief(ds, p)
                if high - low < CFG["minimum_vertical_m"] - CFG["discretion_margin_m"]:
                    continue
                road = float(p.distance(roads.geometries[roads.nearest(p)]))
                if road > CFG["road_limit_m"]:
                    continue
                c = west.from_metres(p.centroid, crs)
                win = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
                dst = ds.window_transform(win)
                heights = z[win.toslices()]
                inside = west.geometry_mask([p], heights.shape, dst, invert=True)
                slope = np.degrees(np.arctan(np.hypot(*np.gradient(heights, abs(dst.e), dst.a))))
                terrain = (heights, inside, slope, abs(dst.a * dst.e))
                local = us.floor(c.y, c.x) if fit["floor_m"] is not None else fit
                above = us.above_floor(terrain, local)
                vert = above["vert_above_floor_m"]
                if vert is not None and (
                    not above["ski_ac_above_floor"]
                    or vert
                    < CFG["minimum_vertical_m"]
                    - max(CFG["discretion_margin_m"], CFG["near_floor_se"] * local["se_m"])
                ):
                    continue
                models = us.capacity(above["ski_ac_above_floor"], vert)
                days = models[CFG["active"]]["days_without_refill"]
                if days is not None and days < CFG["capacity_target_days"] * CFG["near_capacity_ratio"]:
                    continue
                stats["routed"] += 1
                ret = float(west.segment_return(heights, inside, dst.a, local=p, dst=dst))
                if ret < CFG["minimum_return_m"] - CFG["discretion_margin_m"]:
                    continue
                t = west.terrain(ds, p, c.y, c.x)
                cal = t["calibration"]
                cal.update(**above, models=models, **{k: local[k] for k in ("n", "se_m", "floor_m")})
                t.update(low=low, high=high, drop=high - low, return_15_25_m=ret)
                adjacent = {pad[i][0] for i in fees.query(p, predicate="dwithin", distance=50)}
                v = dict(
                    deck="west-us",
                    wave="rich",
                    zone=name,
                    area=county + ", UT",
                    snowrecon_id="RICH-UT-" + county.upper() + "-" + "--".join(members),
                    parcel=" + ".join(members),
                    lat=round(c.y, 6),
                    lon=round(c.x, 6),
                    m2=round(p.area),
                    road_m=road,
                    public_adjacent=bool(adjacent),
                    usfs_adjacent="USFS" in adjacent,
                    blm_adjacent="BLM" in adjacent,
                    geometry=west.from_metres(p, crs).__geo_interface__,
                    parcels=[west.from_metres(lots[k], crs).__geo_interface__ for k in members],
                    **climate,
                    **t
                )
                rank(v)
                if v["tier"] != "fail" and shape(v["geometry"]).is_valid:
                    rows.append(v)
            print(name, county, dict(stats), len(rows), flush=True)
    (CACHE / (name + ".result")).write_text(json.dumps(dict(counts=counts, rows=rows), allow_nan=False))


def build():
    setup()
    land = tribal()
    for name in WINDOWS:
        screen(name, land)


def keys(v):
    return {(v["area"], pid) for pid in v["parcel"].split(" + ")}


def distinct_pass_sites(rows):
    groups = []
    for v in rows:
        if not v["passed"]:
            continue
        group = keys(v)
        for other in groups.copy():
            if group & other:
                group.update(other)
                groups.remove(other)
        groups.append(group)
    return len(groups)


def unique_ids(rows):
    """No area or spatial restriction may hide another fragment of a finalist."""
    unique = set()
    for county in COUNTIES:
        area = county + ", UT"
        ids = sorted({pid for v in rows for label, pid in keys(v) if label == area})
        for start in range(0, len(ids), 40):
            batch = ids[start : start + 40]
            if not all(re.fullmatch(r"[0-9-]{8,16}", pid) for pid in batch):
                raise ValueError("Invalid APN")
            r = requests.get(
                SOURCE.format(county) + "/query",
                params=dict(
                    where="PARCEL_ID IN ('" + "','".join(batch) + "')",
                    outFields=FIELDS,
                    returnGeometry="false",
                    f="json",
                ),
                timeout=120,
            )
            r.raise_for_status()
            data = r.json()
            if data.get("exceededTransferLimit") or "features" not in data:
                raise ValueError("Incomplete parcel census")
            counts = Counter(f["attributes"][FIELDS] for f in data["features"])
            unique.update((area, pid) for pid in batch if counts[pid] == 1)
    return unique


def validate(rows):
    from check_snowrecon_privacy import coordinates, require

    numbers = set(
        "lat lon m2 road_m view_rays low high drop intermediate return_15_25_m steep_sustained steep_max_run_m lift pilot_capacity_days pilot_storm_days passed floor_m se_m floor_stations vert_above_snowline_m score active_capacity_days ski_ac_above_floor public_adjacent usfs_adjacent blm_adjacent deck_rank".split()
    )
    fields = numbers | set(
        "deck wave zone area parcel snowrecon_id cat tracked station gates floor_verdict tier binding_gate discretion geometry parcels calibration".split()
    )
    used = set()
    for index, v in enumerate(rows, 1):
        require(
            set(v) == fields
            and all(
                v[k] is None or isinstance(v[k], (int, float)) and math.isfinite(v[k]) for k in numbers
            ),
            "Rich metrics",
        )
        members = v["parcel"].split(" + ")
        county = v["area"].split(",")[0]
        require(
            v["deck"] == "west-us"
            and v["wave"] == "rich"
            and v["deck_rank"] == index
            and county in COUNTIES
            and v["area"] == county + ", UT"
            and v["zone"] in WINDOWS
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["snowrecon_id"] == "RICH-UT-" + county.upper() + "-" + "--".join(members)
            and 1 <= len(set(members)) == len(members) == len(v["parcels"]) <= 2
            and not used & keys(v)
            and all(re.fullmatch(r"[0-9-]{8,16}", pid) for pid in members),
            "Rich parcel identity",
        )
        used.update(keys(v))
        for part in [v["geometry"], *v["parcels"]]:
            require(
                set(part) == {"type", "coordinates"}
                and part["type"] == "Polygon"
                and coordinates(part["coordinates"], 2)
                and shape(part).is_valid,
                "Rich geometry",
            )
        footprint = shape(v["geometry"])
        require(
            footprint.symmetric_difference(sh.union_all([shape(p) for p in v["parcels"]])).area < 1e-12
            and (len(members) == 1 or v["m2"] <= 2000000),
            "Rich assembly",
        )
        for route in (v["cat"], v["tracked"]):
            require(
                set(route)
                == ({"feasible", "km", "round_trip_m_per_km"} if route["feasible"] else {"feasible"})
                and all(isinstance(x, (int, float)) and math.isfinite(x) for x in route.values()),
                "Rich routes",
            )
        # Re-evaluate the raw measurements against the shared thresholds.
        replay = dict(v)
        replay["calibration"] = dict(
            n=v["floor_stations"],
            floor_m=v["floor_m"],
            se_m=v["se_m"],
            vert_above_floor_m=v["vert_above_snowline_m"],
            ski_ac_above_floor=v["ski_ac_above_floor"],
            models=us.capacity(v["ski_ac_above_floor"], v["vert_above_snowline_m"]),
            gross_models={"commercial_cat": {"days_without_refill": v["pilot_capacity_days"]}},
        )
        rank(replay)
        require(
            v == replay
            and v["tier"] != "fail"
            and v["passed"] is (v["tier"] == "pass")
            and v["passed"] == all(v["gates"].values())
            and (v["tier"] != "discretion" or None not in v["gates"].values()),
            "Rich verdict",
        )


def publish():
    results = {name: json.loads((CACHE / (name + ".result")).read_bytes()) for name in WINDOWS}
    options = [v for result in results.values() for v in result["rows"]]
    good = unique_ids(options)
    verified = [v for v in options if keys(v) <= good]
    used = set()
    rows = []
    for v in sorted(verified, key=wave.priority):
        if used & keys(v):
            continue
        used.update(keys(v))
        v["deck_rank"] = len(rows) + 1
        rows.append(v)
    validate(rows)
    report = dict(
        zones={},
        excluded_ambiguous=len(options) - len(verified),
        passes=sum(v["passed"] for v in rows),
        distinct_pass_sites=distinct_pass_sites(rows),
        tiers=dict(Counter(v["tier"] for v in rows)),
    )
    for name, result in results.items():
        selected = [v for v in rows if v["zone"] == name]
        report["zones"][name] = dict(
            counts=result["counts"],
            tiers=dict(Counter(v["tier"] for v in selected)),
            passes=sum(v["passed"] for v in selected),
            distinct_pass_sites=distinct_pass_sites(selected),
        )
    for key, data in (("plots", dict(rows=rows)), ("report", report)):
        (OUT / (key + ".json")).write_text(
            json.dumps(data, allow_nan=False, indent=2 if key == "report" else None) + "\n"
        )
    print(report["tiers"], report["distinct_pass_sites"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["fits"]:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "fits.json").write_text(json.dumps(fits(), indent=2) + "\n")
    elif sys.argv[1:] == ["screen"]:
        acquire()
        build()
        publish()
    elif sys.argv[1:] == ["check"]:
        validate(json.loads((OUT / "plots.json").read_bytes())["rows"])
    else:
        raise SystemExit("Run fits, screen or check")
