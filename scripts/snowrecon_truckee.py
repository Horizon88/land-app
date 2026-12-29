"""Publish the station table before screening Sierra and backup Elko windows."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import sys
from time import sleep

import numpy as np
import rasterio
import requests
import shapely as sh
from shapely.geometry import shape, box

from snowrecon_inputs import stamped
import snowrecon_carson as carson
import snowrecon_snowline as snow
import snowrecon_us_gates as us
import snowrecon_inholdings as west
import snowrecon_bitterroot as br

PRODUCT = "docs/snowrecon_us/truckee/plots.json"
OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/truckee"
CACHE = Path.home() / ".cache/snowrecon/us/truckee"
CFG = us.CFG
WINDOWS = {}
for i, names in enumerate(
    [
        ("French Meadows", "Granite Chief", "North Tahoe"),
        ("Emigrant Gap", "Donner Summit", "Truckee"),
        ("Sierra Buttes edge", "Independence Lake", "Sagehen"),
    ]
):
    for j, name in enumerate(names):
        w, s = -120.6 + 0.2 * j, 39.15 + 0.16 * i
        WINDOWS[name] = tuple(round(x, 6) for x in (w, s, min(-120.000001, w + 0.2), s + 0.16))
# Clip the middle backup at Jarbidge's eastern boundary.
for lon in (-116.0, -115.2, -114.8):
    WINDOWS[f"Elko {abs(lon)}"] = (
        round(lon - (0.02 if lon == -115.2 else 0.10), 6),
        41.84,
        round(lon + 0.1, 6),
        41.999999,
    )


@lru_cache(None)
def stations():
    anchor = snow.fit(
        json.loads(Path("data/snowrecon_snowline.json").read_bytes())["regions"]["McCall"]["stations"]
    )
    return carson.weather(), anchor


def fit_at(lat, lon):
    if lon > -120:
        f = us.floor(lat, lon)
        return {k: f[k] for k in ("n", "floor_m", "se_m", "r2")}
    sites, anchor = stations()
    result = carson.floor_for((lat, lon), sites, anchor)
    sample = [m for _, pt, m, _ in sites if m and snow.distance((lat, lon), pt) <= CFG["radius_km"]]
    return dict(n=len(sample), r2=snow.fit(sample)["r2"], floor_m=result["floor_m"], se_m=result["se_m"])


def fits():
    table = {}
    for name, (w, s, e, n) in WINDOWS.items():
        lat, lon = (s + n) / 2, (w + e) / 2
        table[name] = dict(bounds=[w, s, e, n], lat=lat, lon=lon, **fit_at(lat, lon))
    return table


def publish_fits():
    OUT.mkdir(parents=True, exist_ok=True)
    table = fits()
    (OUT / "fits.json").write_text(json.dumps(table, indent=2, allow_nan=False) + "\n")
    lines = [
        "# Truckee and north Elko station fits",
        "",
        "Window centres, 60 km radius. Sierra uses the Carson California and Nevada sample. Elko uses the shared US inventory. Parcel centroids are fitted separately.",
        "",
        "| Window | n | R² | Floor (m) | SE (m) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, v in table.items():
        lines.append(
            "| "
            + name
            + " | "
            + " | ".join(
                str(round(v[k], 4)) if v[k] is not None else "Unverified"
                for k in ("n", "r2", "floor_m", "se_m")
            )
            + " |"
        )
    (OUT / "fits.md").write_text("\n".join(lines) + "\n")


PAD = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__"
PAD_FILES = {
    "CA": "bd%2F8c%2F61%2Fbd8c611fdc2b86e2ef3c8a77b55823bd8adeb052",
    "NV": "1e%2Fed%2F9a%2F1eed9a60539ffe516af957398b2238de12d37edb",
}
FIPS = {
    "Nevada": "06057",
    "Placer": "06061",
    "Sierra": "06091",
    "Elko": "32007",
    "Washoe": "32031",
    "Carson City": "32510",
}
TIGER = "https://www2.census.gov/geo/tiger/TIGER2025/"
FIELDS = {"CA": "PARCEL_APN,FIPS_CODE,COUNTYNAME", "NV": "APN,Acres,County,PIN"}


def source(state, county=None):
    if state == "CA":
        return carson.CA, FIELDS[state], "COUNTYNAME IN ('NEVADA','PLACER','SIERRA') AND Shape__Area>=30000"
    if county not in FIPS:
        raise ValueError("County")
    return carson.NV, FIELDS[state], "County='" + county + "'"


def acquire():
    if fits() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish station fits first")
    CACHE.mkdir(parents=True, exist_ok=True)
    west.CACHE = CACHE
    west.ZONES.update(WINDOWS)
    for name in WINDOWS:
        west.PARCELS[name] = source("NV", "Elko") if name.startswith("Elko") else source("CA")
    files = {state + ".zip": PAD + url for state, url in PAD_FILES.items()}
    files.update({f"tl_2025_{f}_roads.zip": TIGER + f"ROADS/tl_2025_{f}_roads.zip" for f in FIPS.values()})
    files["tl_2025_us_aiannh.zip"] = TIGER + "AIANNH/tl_2025_us_aiannh.zip"

    def load(item):
        for attempt in range(4):
            try:
                if isinstance(item, str):
                    path = us.download(CACHE / item, files[item])
                else:
                    path = west.download(*item)
                    if item[1] == "lots":
                        fields = set(west.PARCELS[item[0]][1].split(","))
                        if any(set(f["properties"]) - fields for f in json.loads(path.read_bytes())):
                            raise ValueError("Unexpected fields")
                print(path.name, path.stat().st_size, flush=True)
                return
            except Exception as exc:
                print(item, type(exc).__name__, str(exc)[:85], flush=True)
                if attempt == 3:
                    raise
                sleep(5 * (1 + attempt))

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(load, list(files) + [(name, layer) for layer in ("dem", "lots") for name in WINDOWS]))


def pad(state, region, crs, wilderness=False):
    from pyogrio.raw import read

    layer = "Designation" if wilderness else "Fee"
    extent = west.to_metres(region, "ESRI:102039").envelope
    meta, _, raw, fields = read(
        f"/vsizip/{CACHE}/{state}.zip/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0{layer}_State_{state}",
        columns=["Own_Type", "Own_Name", "Unit_Nm", "Des_Tp"],
        bbox=extent.bounds,
    )
    for data, values in zip(raw, zip(*fields)):
        a = dict(zip(meta["fields"], values))
        if (wilderness and a["Des_Tp"] != "WA") or (not wilderness and a["Own_Type"] == "PVT"):
            continue
        g = sh.from_wkb(data)
        if not g.is_valid:
            g = sh.make_valid(g)
        clipped = g.intersection(extent)
        if not clipped.is_empty:
            yield a, sh.make_valid(west.to_metres(clipped, crs, source=meta["crs"]))


def context(state, region, crs):
    import fiona

    bounds = region.buffer(0.065).envelope
    land = list(pad(state, bounds, crs))
    if not land:
        raise ValueError("Missing PAD coverage")

    def layer(file, roads=False):
        with fiona.open("zip://" + str(CACHE / file)) as src:
            for f in src.filter(bbox=bounds.bounds):
                if not roads or f.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                    yield west.to_metres(shape(f.geometry), crs)

    tribes = sh.STRtree(list(layer("tl_2025_us_aiannh.zip")))
    roads = sh.STRtree([g for code in FIPS.values() for g in layer(f"tl_2025_{code}_roads.zip", True)])
    if not len(roads):
        raise ValueError("No TIGER roads")
    return land, sh.STRtree([g for a, g in land]), tribes, roads


def exclude(p, ctx):
    land, fees, tribes, _ = ctx
    if len(tribes.query(p, predicate="intersects")):
        return "tribal"
    overlaps = [p.intersection(land[i][1]) for i in fees.query(p, predicate="intersects")]
    if overlaps and sh.union_all(overlaps).area > p.area * 0.01:
        return "public"


def measure(ds, p, ctx, counts=None, fit=None):
    """Early exits for discovery only. Follow-up assemblies run every gate."""
    import snowrecon_wave2 as wave

    land, fees, _, roads = ctx
    low, high = wave.relief(ds, p)
    road = float(p.distance(roads.geometries[roads.nearest(p)]))
    c = west.from_metres(p.centroid, ds.crs.to_epsg())
    if counts is not None:
        if high - low < us.screening_relief_m() or road > CFG["road_limit_m"]:
            return
        counts["road_relief"] += 1
    local = fit or fit_at(c.y, c.x)
    win = west.geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(win)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    mask = west.geometry_mask([p], z.shape, dst, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, abs(dst.e), dst.a))))
    above = us.above_floor((z, mask, slope, abs(dst.a * dst.e)), local)
    vert = above["vert_above_floor_m"]
    models = us.capacity(above["ski_ac_above_floor"], vert)
    days = models[CFG["active"]]["days_without_refill"]
    if counts is not None:
        if vert is not None and (vert < us.screening_relief_m() or not above["ski_ac_above_floor"]):
            return
        counts["supported_or_unknown"] += 1
        if days is not None and days < CFG["capacity_target_days"] * CFG["near_capacity_ratio"]:
            return
        counts["routed"] += 1
    ret = float(west.segment_return(z, mask, dst.a, local=p, dst=dst))
    if counts is not None and ret < CFG["minimum_return_m"] - CFG["discretion_margin_m"]:
        counts["short_return"] += 1
        return
    t = west.terrain(ds, p, c.y, c.x)
    # Keep only the gross scenario from the Western terrain helper.
    gross = t.pop("calibration")["gross_models"]
    cal = dict(
        **above, models=models, gross_models=gross, **{k: local[k] for k in ("n", "floor_m", "se_m")}
    )
    near = {land[i][0]["Own_Name"] for i in fees.query(p, predicate="dwithin", distance=50)}
    t.update(low=low, high=high, drop=high - low, return_15_25_m=ret, calibration=cal)
    return dict(
        lat=round(c.y, 6),
        lon=round(c.x, 6),
        m2=round(p.area),
        road_m=road,
        public_adjacent=bool(near),
        usfs_adjacent="USFS" in near,
        blm_adjacent="BLM" in near,
        **t,
    )


def climate(v):
    point = v["lat"], v["lon"]
    if point[1] < -120:
        station = carson.floor_for(point, *stations())
        return dict(station=station["station"], pilot_storm_days=station["pilot_storm_days"])
    for k in sorted(us.inventory(), key=lambda k: snow.distance(point, us.inventory()[k][2])):
        storm = us.storm(k)
        if storm["snwd"]["interval"]:
            return dict(station=storm["ghcn_id"], pilot_storm_days=storm["snwd"]["interval"])
    raise ValueError("No storm data")


def screen(name):
    from snowrecon_rich import rank

    region = box(*WINDOWS[name])
    state = "NV" if name.startswith("Elko") else "CA"
    crs = west.local_crs(region)
    ctx = context(state, region, crs)
    rows = []
    counts = {}
    features = json.loads((CACHE / (name + "lots")).read_bytes())
    grouped = {}
    for f in features:
        a = f["properties"]
        if set(a) - set(FIELDS[state].split(",")):
            raise ValueError("Parcel fields")
        county = a["County"] if state == "NV" else a["COUNTYNAME"].title()
        if county not in FIPS or state == "CA" and a["FIPS_CODE"] != FIPS[county]:
            raise ValueError("County")
        grouped.setdefault(county, []).append((a.get("PARCEL_APN", a.get("APN")), f["geometry"]))
    with rasterio.open(CACHE / (name + "dem")) as ds:
        assert ds.crs.to_epsg() == crs
        for county, items in grouped.items():
            stats = counts[county] = Counter(records=len(items), private_proxy=0, pairs=0, routed=0)
            ids = Counter(pid for pid, _ in items)
            lots = {}
            for pid, geom in items:
                if not pid or not re.fullmatch("[0-9-]{5,18}", pid) or ids[pid] != 1 or not geom:
                    continue
                g = sh.make_valid(shape(geom))
                if g.geom_type != "Polygon" or not region.contains(g.centroid):
                    continue
                p = west.to_metres(g, crs)
                if not p.is_valid or p.area < 10 * west.ACRE or not box(*ds.bounds).contains(p.buffer(50)):
                    continue
                reason = exclude(p, ctx)
                if reason:
                    stats[reason] += 1
                    continue
                lots[pid] = p
            stats["private_proxy"] = len(lots)
            for ids, p in br.candidates(lots):
                if p.geom_type != "Polygon" or len(ids) > 1 and p.area > 2000000:
                    continue
                stats["pairs"] += len(ids) > 1
                t = measure(ds, p, ctx, stats)
                if not t:
                    continue
                v = dict(
                    deck="west-us",
                    wave="truckee",
                    area=county + ", " + state,
                    zone=name,
                    snowrecon_id="TRK-" + FIPS[county] + "-" + "--".join(ids),
                    parcel=" + ".join(ids),
                    geometry=west.from_metres(p, crs).__geo_interface__,
                    parcels=[west.from_metres(lots[i], crs).__geo_interface__ for i in ids],
                    **climate(t),
                    **t,
                )
                rank(v)
                stats["candidate_" + v["tier"]] += 1
                if v["tier"] != "fail" and shape(v["geometry"]).is_valid:
                    rows.append(v)
    print(name, counts, len(rows), flush=True)
    (CACHE / (name + ".result")).write_text(json.dumps(dict(counts=counts, rows=rows), allow_nan=False))


def verify_members(rows):
    """Count all county fragments and match finalist outlines without an area filter."""
    from snowrecon_rich import keys

    verified = set()
    for county, code in FIPS.items():
        ids = sorted({pid for v in rows for label, pid in keys(v) if label.split(",")[0] == county})
        if not ids:
            continue
        state = "CA" if code.startswith("06") else "NV"
        field = "PARCEL_APN" if state == "CA" else "APN"
        restriction = f"FIPS_CODE='{code}'" if state == "CA" else f"County='{county}'"
        for start in range(0, len(ids), 30):
            batch = ids[start : start + 30]
            assert all(re.fullmatch("[0-9-]{5,18}", pid) for pid in batch)
            where = restriction + " AND " + field + " IN ('" + "','".join(batch) + "')"
            res = requests.get(
                source(state, county)[0] + "/query",
                params=dict(
                    where=where, outFields=FIELDS[state], outSR=4326, geometryPrecision=7, f="geojson"
                ),
                timeout=120,
            )
            res.raise_for_status()
            data = res.json()
            if data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit"):
                raise ValueError("Truncated member verification")
            for pid in batch:
                features = [f for f in data["features"] if f["properties"][field] == pid]
                if len(features) != 1:
                    continue
                g = shape(features[0]["geometry"])
                area = county + ", " + state
                parts = [
                    shape(part)
                    for row in rows
                    if row["area"] == area
                    for k, part in zip(row["parcel"].split(" + "), row["parcels"])
                    if k == pid
                ]
                if all(g.symmetric_difference(p).area < g.area * 1e-6 for p in parts):
                    verified.add((area, pid))
    return verified


def lift_index():
    import fiona

    path = us.download(CACHE / "lifts.geojson", "https://tiles.openskimap.org/geojson/lifts.geojson")
    with fiona.open(path) as src:
        lines = [shape(f.geometry) for f in src.filter(bbox=(-120.7, 39, -114, 42)) if f.geometry]
    if not lines:
        raise ValueError("Missing lift data")
    return sh.STRtree(lines)


def validate(rows):
    from snowrecon_rich import keys, rank
    from check_snowrecon_privacy import coordinates, require

    numbers = set(
        "lat lon mapped_lifts m2 road_m view_rays low high drop intermediate return_15_25_m steep_sustained steep_max_run_m lift pilot_capacity_days pilot_storm_days passed floor_m se_m floor_stations vert_above_snowline_m score active_capacity_days ski_ac_above_floor public_adjacent usfs_adjacent blm_adjacent deck_rank".split()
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
            "Truckee metrics",
        )
        members = v["parcel"].split(" + ")
        county = v["area"].split(",")[0]
        require(
            v["deck"] == "west-us"
            and v["wave"] == "truckee"
            and v["deck_rank"] == index
            and county in FIPS
            and v["area"] == county + (", CA" if FIPS[county].startswith("06") else ", NV")
            and v["zone"] in WINDOWS
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["snowrecon_id"] == "TRK-" + FIPS[county] + "-" + "--".join(members)
            and 1 <= len(set(members)) == len(members) == len(v["parcels"]) <= 2
            and not used & keys(v)
            and all(re.fullmatch(r"[0-9-]{5,18}", pid) for pid in members),
            "Truckee parcel identity",
        )
        used.update(keys(v))
        for part in [v["geometry"], *v["parcels"]]:
            require(
                set(part) == {"type", "coordinates"}
                and part["type"] == "Polygon"
                and coordinates(part["coordinates"], 2)
                and shape(part).is_valid,
                "Truckee geometry",
            )
        footprint = shape(v["geometry"])
        require(
            footprint.symmetric_difference(sh.union_all([shape(p) for p in v["parcels"]])).area < 1e-12
            and (len(members) == 1 or v["m2"] <= 2000000),
            "Truckee assembly",
        )
        for route in (v["cat"], v["tracked"]):
            require(
                set(route)
                == ({"feasible", "km", "round_trip_m_per_km"} if route["feasible"] else {"feasible"})
                and all(isinstance(x, (int, float)) and math.isfinite(x) for x in route.values()),
                "Truckee routes",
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
            "Truckee verdict",
        )


def publish():
    from snowrecon_rich import distinct_pass_sites, keys
    from snowrecon_wave2 import priority

    by_name = {name: json.loads((CACHE / (name + ".result")).read_bytes()) for name in WINDOWS}
    candidates = [v for r in by_name.values() for v in r["rows"]]
    verified = verify_members(candidates)
    lifts = lift_index()
    used = set()
    rows = []
    for v in sorted(candidates, key=priority):
        if not keys(v) <= verified or keys(v) & used:
            continue
        used.update(keys(v))
        v["deck_rank"] = len(rows) + 1
        v["mapped_lifts"] = len(lifts.query(shape(v["geometry"]), predicate="intersects"))
        rows.append(v)
    validate(rows)
    report = dict(
        source_sha256={
            name: us.file_digest(CACHE / name)
            for name in sorted(
                ["lifts.geojson", "CA.zip", "NV.zip", "tl_2025_us_aiannh.zip"]
                + [f"tl_2025_{code}_roads.zip" for code in FIPS.values()]
            )
        },
        distinct_pass_sites=distinct_pass_sites(rows),
        passes=sum(v["passed"] for v in rows),
        new_pass_sites=distinct_pass_sites([v for v in rows if not v["mapped_lifts"]]),
        tiers=dict(Counter(v["tier"] for v in rows)),
        winter_access="unknown",
        ambiguous_or_changed=sum(not keys(v) <= verified for v in candidates),
        verified_members=len(verified),
        zones={},
    )
    for name, item in by_name.items():
        selected = [v for v in rows if v["zone"] == name]
        report["zones"][name] = dict(
            counts=item["counts"],
            tiers=dict(Counter(v["tier"] for v in selected)),
            distinct_pass_sites=distinct_pass_sites(selected),
        )
    for key, data in (("report", report), ("plots", dict(rows=rows))):
        if key == "plots":
            data = stamped(PRODUCT, data)
        (OUT / (key + ".json")).write_text(
            json.dumps(data, indent=2 if key == "report" else None, allow_nan=False) + "\n"
        )
    print(report["tiers"], report["distinct_pass_sites"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["fits"]:
        publish_fits()
    elif sys.argv[1:] in (["screen"], ["rebuild"]):
        if sys.argv[1:] == ["rebuild"]:
            import snowrecon_sierra_evidence as evidence

            publish_fits()
            evidence.acquire()
            evidence.publish()
        acquire()
        for name in WINDOWS:
            screen(name)
        publish()
    else:
        raise SystemExit("Run fits, screen or rebuild")
