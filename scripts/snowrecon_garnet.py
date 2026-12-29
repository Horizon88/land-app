"""Garnet/Blackfoot and Gravelly/Snowcrest. Publish fits before querying DNRC."""

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.windows import get_data_window, bounds as window_bounds
import shapely as sh
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
import snowrecon_inholdings as west
from snowrecon_discretion import decide
from snowrecon_wave2 import vertical_rank
from snowrecon_core import to_metres, from_metres

import snowrecon_swmt as mt
import snowrecon_us_gates as us

CFG = us.CFG
OUT = mt.OUT.parent / "garnet"
CACHE = mt.CACHE / "garnet"
WINDOWS = {
    "blackfoot-west": (46.87, -113.90),
    "blackfoot": (46.87, -113.70),
    "clinton": (46.71, -113.90),
    "rock-creek": (46.71, -113.70),
    "drummond-west": (46.71, -113.50),
    "drummond-east": (46.74, -113.10),
    "avon": (46.74, -112.90),
    "blackfoot-east": (46.90, -112.90),
    "gravelly": (44.95, -111.95),
    "gravelly-north": (45.11, -111.95),
    "gravelly-south": (44.79, -111.95),
    "snowcrest": (44.95, -112.15),
    "snowcrest-north": (45.11, -112.15),
    "snowcrest-south": (44.79, -112.15),
}
REFERENCE = (46.90, -113.30)  # Already screened in #192. Fit only.


def fit_table():
    table = {}
    for name, point in dict(reference=REFERENCE, **WINDOWS).items():
        f = us.floor(*point)
        table[name] = dict(
            center=list(point),
            bounds=list(mt.bounds(*point)) if name in WINDOWS else None,
            **{k: f[k] for k in ("n", "r2", "floor_m", "se_m", "basis")},
        )
    return table


def publish_fits():
    table = fit_table()
    mt.save(OUT / "fits.json", table)
    lines = [
        "# Montana window fits",
        "",
        "Shared 60 km snow-line model. The reference point belongs to #192 and is excluded from parcel queries. Full precision and window bounds are in [fits.json](fits.json).",
        "",
        "| Window | n | R² | Floor (m) | SE (m) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, f in table.items():
        lines.append(
            "| %s | %d | %.4f | %s | %s |"
            % (
                name,
                f["n"],
                f["r2"],
                *("unverified" if f[k] is None else format(f[k], ".2f") for k in ["floor_m", "se_m"]),
            )
        )
    (OUT / "fits.md").write_text("\n".join(lines) + "\n")


CODES = {4: "Missoula", 46: "Granite", 28: "Powell", 25: "Madison", 18: "Beaverhead"}
FIPS = {"Missoula": "063", "Granite": "039", "Powell": "077", "Madison": "057", "Beaverhead": "001"}
FIELDS = "PARCELID,COUNTYCD,PropType"
TIGER = "https://www2.census.gov/geo/tiger/TIGER2025/"


def grid(name):
    """Read only this 3DEP window, using HTTP range reads for uncached national tiles."""
    path = CACHE / (name + "-tile.tif")
    if path.exists():
        return path
    x, y, X, Y = b = mt.bounds(*WINDOWS[name])
    sources = []
    for k in mt.tiles(b):
        src = mt.CACHE / "dem" / f"USGS_13_{k}.tif"
        sources.append(str(src) if src.exists() else "/vsicurl/" + mt.AWS + k + "/" + src.name)
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_TIMEOUT="45",
    ):
        a, t = merge(sources, bounds=(x - 0.025, y - 0.025, X + 0.025, Y + 0.025))
    z, dst = reproject(
        a[0],
        src_transform=t,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=mt.CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    with rasterio.open(
        path.with_suffix(".tmp"),
        "w",
        driver="GTiff",
        width=z.shape[-1],
        height=z.shape[-2],
        count=1,
        dtype="float32",
        crs=mt.CRS,
        transform=dst,
        nodata=np.nan,
        compress="deflate",
    ) as out:
        out.write(z.squeeze(), 1)
    path.with_suffix(".tmp").replace(path)
    return path


def layer(name, b, fee=False):
    fields = "Own_Name,Own_Type" if fee else FIELDS
    url = west.PAD if fee else west.PARCELS["MT"][0]
    dest = CACHE / (name + ("-fee.json" if fee else "-lots.json"))
    params = dict(
        geometry=",".join(map(str, b)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where="1=1" if fee else "PropType IN ('Vacant Land','Improved Property')",
    )
    if dest.exists():
        data = json.loads(dest.read_bytes())
        if data["params"] != params or data["fields"] != fields:
            raise ValueError("Stale query")
    else:
        count = mt.query(url, dict(params, f="json", returnCountOnly="true"))["count"]
        rows = []
        for offset in range(0, count + 2000, 2000):
            if len(rows) == count:
                break
            page = mt.query(
                url,
                dict(
                    params,
                    f="geojson",
                    outFields=fields,
                    orderByFields="OBJECTID ASC",
                    resultOffset=offset,
                    resultRecordCount=2000,
                    geometryPrecision=8,
                ),
            )
            for r in page["features"]:
                rows.append(dict(properties=r["properties"], geometry=r["geometry"]))
        data = dict(params=params, fields=fields, count=count, rows=rows)
    rows = data["rows"]
    if len(rows) != data["count"] or (fee and not rows):
        raise ValueError(("Incomplete layer", name, fee))
    if any(set(f["properties"]) != set(fields.split(",")) for f in rows):
        raise ValueError("Unexpected response fields")
    if not fee and len({json.dumps(f, sort_keys=True) for f in rows}) != len(rows):
        raise ValueError("Repeated cadastral page")
    if not dest.exists():
        mt.save(dest, data)
    return rows


def region(name, ds, fit):
    boundary = sh.box(*mt.bounds(*WINDOWS[name]))
    w = geometry_window(ds, [to_metres(boundary, mt.CRS)])
    z = ds.read(1, window=w, masked=True).filled(np.nan)
    mask = mt.relief_mask(z, fit)
    if not mask.any():
        return w, mask, None
    frame = window_bounds(get_data_window(mask.astype("uint8"), nodata=0), ds.window_transform(w))
    extent = boundary.intersection(from_metres(sh.box(*frame), mt.CRS))
    return w, mask, extent.bounds if not extent.is_empty else None


def acquire(name):
    fit = us.floor(*WINDOWS[name])
    with rasterio.open(grid(name)) as ds:
        _, _, b = region(name, ds, fit)
    if b is None:
        return
    rows = layer(name, b)
    if rows:
        layer(name, sh.box(*mt.bounds(*WINDOWS[name])).buffer(0.05).bounds, True)
    print(name, len(rows), flush=True)


def prepare():
    if fit_table() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish current fits first")
    CACHE.mkdir(parents=True, exist_ok=True)
    files = {}
    for code in FIPS.values():
        f = mt.CACHE / f"tl_2025_30{code}_roads.zip"
        files[f] = TIGER + "ROADS/" + f.name
    f = CACHE / "tl_2025_us_aiannh.zip"
    files[f] = TIGER + "AIANNH/" + f.name
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(mt.fetch, files.items()))
        list(pool.map(acquire, WINDOWS))


def tiger(file, extent, roads=False):
    with fiona.open("zip://" + str(file)) as src:
        for ft in src.filter(bbox=extent):
            if not roads or ft.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                yield to_metres(sh.geometry.shape(ft.geometry), mt.CRS)


def public_fee(a):
    return a["Own_Type"] != "PVT"


def edges(p, land, tree):
    """Measure actual shared boundary. The 50 m proximity flag cannot add length."""
    near = tree.query(p, predicate="dwithin", distance=50)
    names = {land[i]["Own_Name"] for i in near}
    lines = [
        p.boundary.intersection(tree.geometries[i].boundary)
        for i in near
        if land[i]["Own_Type"] == "STAT" or land[i]["Own_Name"] in ("USFS", "BLM")
    ]
    shared = float(sh.union_all(lines).length)
    return dict(
        public_shared_m=shared,
        boundary_m=p.length,
        inholding=shared >= 0.75 * p.length,
        public_adjacent=bool(len(near)),
        usfs_adjacent="USFS" in names,
        blm_adjacent="BLM" in names,
    )


def eligible(ds, w, mask, b, features, pad, tribes, stats):
    counts = Counter(r["properties"]["PARCELID"] for r in features)
    plots, county, shapes = {}, {}, []
    interior = sh.box(*ds.bounds).buffer(-1050)
    for row in features:
        a = row["properties"]
        pid = a["PARCELID"]
        if not row["geometry"]:
            continue
        g = sh.geometry.shape(row["geometry"])
        if not g.is_valid or g.is_empty:
            continue
        p = to_metres(g, mt.CRS)
        shapes.append((pid, p))
        if (
            not re.fullmatch("[0-9]{17}", pid or "")
            or counts[pid] != 1
            or a["COUNTYCD"] not in CODES
            or a["PropType"] not in ("Improved Property", "Vacant Land")
            or not b.contains(g.centroid)
            or not interior.covers(p)
            or p.geom_type != "Polygon"
        ):
            continue
        stats["screened"] += 1
        if len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
            continue
        if any(not pad.geometries[i].touches(p) for i in pad.query(p, predicate="intersects")):
            stats["public"] += 1
            continue
        stats["private"] += 1
        sub = geometry_window(ds, [p]).intersection(w)
        y, x = int(sub.row_off - w.row_off), int(sub.col_off - w.col_off)
        area = mask[y : y + int(sub.height), x : x + int(sub.width)]
        if (
            area & geometry_mask([p], area.shape, ds.window_transform(sub), invert=True, all_touched=True)
        ).any():
            plots[pid] = p
            county[pid] = CODES[a["COUNTYCD"]]
    return plots, county, shapes


def neighbors(shapes, group, p):
    clip = sh.box(*p.bounds).buffer(600)
    parts = []
    for key, geom in shapes:
        if key in group or not clip.intersects(geom):
            continue
        for bit in sh.get_parts(clip.intersection(geom.boundary)):
            if bit.geom_type == "LineString" and bit.length:
                parts.append(from_metres(bit, mt.CRS).coords[:])
    return dict(type="MultiLineString", coordinates=parts)


def verdict(row):
    # The shared Western helper labels relief and return misses. The current
    # US evaluator also handles a supported-vertical miss and counts it once.
    decision = decide(row, CFG)
    if row["gates"]["floor"] is not False:
        return decision
    result = us.evaluate(
        dict(
            vert_above_floor_m=row["vert_above_snowline_m"],
            ski_ac_above_floor=row["ski_ac_above_floor"],
            road_m=row["road_m"],
            steep_sustained=row["steep_sustained"],
            drop=row["drop"],
            return_15_25_m=row["return_15_25_m"],
            transport=row["cat"]["feasible"],
            models={CFG["active"]: dict(days_without_refill=row["active_capacity_days"])},
        )
    )
    if result["tier"] == "discretion" and result["shortfall"]["gate"] == "floor":
        note = result["shortfall"]
        return (
            "discretion",
            "floor",
            dict(measured_m=note["value"], threshold_m=note["threshold"], shortfall_m=str(-note["margin"])),
        )
    return decision


def assess(ds, p, group, zone, county, distance, fit, land, pad, stats):
    win = geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(win)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    inside = geometry_mask([p], z.shape, dst, invert=True)
    samples = z[inside]
    if not samples.size or not np.isfinite(samples).all():
        stats["void"] += 1
        return
    lo, hi = float(samples.min()), float(samples.max())
    if hi - lo < us.screening_relief_m():
        stats["relief_reject"] += 1
        return
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    cal = us.floor(lat, lon)
    # An unqualified window cannot be upgraded by a stronger plot fit.
    use = cal if fit["floor_m"] is not None else fit
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, dst.a))))
    above = us.above_floor((z, inside, slope, abs(dst.a * dst.e)), use)
    if use["floor_m"] is not None and (
        above["vert_above_floor_m"] < us.screening_relief_m() or not above["ski_ac_above_floor"]
    ):
        stats["floor_reject"] += 1
        return
    stats["routed"] += 1
    result = west.terrain(ds, p, *((lat, lon) if fit["floor_m"] is not None else WINDOWS[zone]))
    if result["calibration"]["floor_m"] != use["floor_m"]:
        raise ValueError("Inconsistent fit")
    result.update(
        low=lo, high=hi, drop=hi - lo, return_15_25_m=west.segment_return(z, inside, dst.a, local=p, dst=dst)
    )
    stations = sorted(cal["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2]))
    st = next((us.storm(s["id"]) for s in stations if us.storm(s["id"])["snwd"]["interval"]), None)
    if st is None:
        raise ValueError("No storm interval for " + zone)
    row = dict(
        deck="west-us",
        zone=zone,
        area=county + ", MT",
        parcel=" + ".join(group),
        snowrecon_id="GN-" + "-".join(group),
        lat=lat,
        lon=lon,
        m2=p.area,
        road_m=distance,
        station=st["ghcn_id"],
        pilot_storm_days=st["snwd"]["interval"],
        **edges(p, land, pad),
        **result,
    )
    vertical_rank(row)
    row["vert_above_snowline_m"] = above["vert_above_floor_m"]
    row["tier"], row["binding_gate"], row["discretion"] = verdict(row)
    row["passed"] = row["tier"] == "pass"
    return row


def screen(name):
    fit = us.floor(*WINDOWS[name])
    stats = Counter(records=0, screened=0, private=0, in_mask=0, assemblies=0, routed=0)
    cards = []
    with rasterio.open(grid(name)) as ds:
        w, mask, extent = region(name, ds, fit)
        features = layer(name, extent) if extent else []
        stats["records"] = len(features)
        if features:
            b = sh.box(*mt.bounds(*WINDOWS[name]))
            extent = b.buffer(0.05).bounds
            study = to_metres(b, mt.CRS).buffer(3500)
            land, polys = [], []
            for f in layer(name, extent, True):
                if not public_fee(f["properties"]):
                    continue
                poly = sh.make_valid(to_metres(sh.geometry.shape(f["geometry"]), mt.CRS)).intersection(study)
                for part in sh.get_parts(poly):
                    if part.area:
                        land.append(f["properties"])
                        polys.append(part)
            pad = sh.STRtree(polys)
            tribes = sh.STRtree(list(tiger(CACHE / "tl_2025_us_aiannh.zip", extent)))
            roads = sh.STRtree(
                [
                    g
                    for code in FIPS.values()
                    for g in tiger(mt.CACHE / f"tl_2025_30{code}_roads.zip", extent, True)
                ]
            )
            if not len(roads) or not len(pad):
                raise ValueError("Missing context " + name)
            lots, counties, shapes = eligible(ds, w, mask, b, features, pad, tribes, stats)
            stats["in_mask"] = len(lots)
            print(name, "in mask", len(lots), flush=True)
            for group in mt.assemblies(lots):
                stats["singles" if len(group) == 1 else "assemblies"] += 1
                p = sh.union_all([lots[k] for k in group])
                if p.geom_type != "Polygon" or not p.is_valid:
                    stats["invalid"] += 1
                    continue
                road = p.distance(roads.geometries[roads.nearest(p)])
                if road > CFG["road_limit_m"]:
                    stats["road_reject"] += 1
                    continue
                county = ", ".join(sorted({counties[k] for k in group}))
                row = assess(ds, p, group, name, county, road, fit, land, pad, stats)
                if row is None:
                    continue
                stats[row["tier"]] += 1
                if row["inholding"]:
                    stats["inholdings"] += 1
                if row["tier"] == "fail":
                    stats["bind_" + row["binding_gate"]] += 1
                row.update(
                    geometry=from_metres(p, mt.CRS).__geo_interface__,
                    parcels=[from_metres(lots[k], mt.CRS).__geo_interface__ for k in group],
                    neighbors=neighbors(shapes, group, p),
                )
                cards.append(row)
    mt.save(CACHE / (name + "-run.json"), dict(stats=stats, rows=cards))
    print(name, dict(stats), flush=True)


def distinct_pass_sites(rows):
    """Merge pass components transitively, including parcel sets bridged by a later row."""
    sites = []
    for r in rows:
        if not r["passed"]:
            continue
        keys = set(r["parcel"].split(" + "))
        connected = [s for s in sites if keys & s]
        sites = [s for s in sites if s not in connected]
        sites.append(keys.union(*connected))
    return len(sites)


def metrics(rows):
    return dict(passes=sum(r["passed"] for r in rows), distinct_pass_sites=distinct_pass_sites(rows))


def publish():
    zones = {}
    rows = []
    for name in WINDOWS:
        data = json.loads((CACHE / (name + "-run.json")).read_bytes())
        zones[name] = dict(data["stats"], **metrics(data["rows"]))
        rows.extend(data["rows"])
    order = ("pass", "discretion", "near", "unverified", "fail")
    rows.sort(
        key=lambda r: (
            order.index(r["tier"]),
            not r["inholding"],
            -r["return_15_25_m"] if r["tier"] == "fail" else -r["score"],
            r["snowrecon_id"],
        )
    )
    deck = dict(rows=rows, **metrics(rows))
    report = dict(zones=zones, **metrics(rows))
    validate(deck, report)
    mt.save(OUT / "index.json", deck)
    mt.save(OUT / "report.json", report)


def validate(deck, report):
    from check_snowrecon_privacy import require, coordinates
    import math

    rows = deck["rows"]
    require(
        deck == dict(rows=rows, **metrics(rows)) and report == dict(zones=report["zones"], **metrics(rows)),
        "Garnet site counts",
    )
    require(set(report["zones"]) == set(WINDOWS), "Garnet windows")
    stats = set(
        "records screened private public tribal in_mask singles assemblies invalid void routed road_reject relief_reject floor_reject pass fail discretion near unverified inholdings passes distinct_pass_sites".split()
    )
    gates = set("floor road steep intermediate capacity cat vertical".split())
    stats.update("bind_" + g for g in gates | {"return", "relief"})
    for name, s in report["zones"].items():
        group = [r for r in rows if r["zone"] == name]
        require(set(s) <= stats and all(type(v) is int and v >= 0 for v in s.values()), "Garnet counts")
        require(
            s["routed"] == len(group)
            and s["private"] <= s["screened"] <= s["records"]
            and s["in_mask"] <= s["private"]
            and all(s[k] == v for k, v in metrics(group).items())
            and s.get("inholdings", 0) == sum(r["inholding"] for r in group),
            "Garnet totals",
        )
    nums = set(
        "lat lon m2 road_m pilot_storm_days public_shared_m boundary_m view_rays low high drop intermediate return_15_25_m steep_max_run_m floor_m se_m floor_stations vert_above_snowline_m pilot_capacity_days score active_capacity_days ski_ac_above_floor".split()
    )
    flags = set("inholding public_adjacent usfs_adjacent blm_adjacent steep_sustained lift passed".split())
    fields = (
        nums
        | flags
        | set(
            "deck zone area parcel snowrecon_id station cat tracked gates floor_verdict tier binding_gate discretion geometry parcels neighbors".split()
        )
    )
    seen = set()
    for r in rows:
        require(
            set(r) == fields
            and r["deck"] == "west-us"
            and r["zone"] in WINDOWS
            and all(type(r[k]) is bool for k in flags),
            "Garnet fields",
        )
        require(
            all(r[k] is None or type(r[k]) in (float, int) and math.isfinite(r[k]) for k in nums),
            "Garnet measurements",
        )
        keys = r["parcel"].split(" + ")
        require(
            all(re.fullmatch("[0-9]{17}", k) for k in keys)
            and len(set(keys)) == len(keys) == len(r["parcels"])
            and r["snowrecon_id"] == "GN-" + "-".join(keys)
            and r["snowrecon_id"] not in seen
            and r["area"] == ", ".join(sorted({CODES[int(k[:2])] for k in keys})) + ", MT"
            and re.fullmatch("USS[0-9]{4}[A-Z][0-9]{2}S", r["station"]),
            "Garnet identifiers",
        )
        seen.add(r["snowrecon_id"])
        for k in ("cat", "tracked"):
            path = r[k]
            require(
                set(path) == ({"feasible", "km", "round_trip_m_per_km"} if path["feasible"] else {"feasible"})
                and type(path["feasible"]) is bool
                and all(type(v) in (bool, int, float) for v in path.values()),
                "Garnet route",
            )
        for g in [r["geometry"], *r["parcels"], r["neighbors"]]:
            kind = "MultiLineString" if g is r["neighbors"] else "Polygon"
            require(
                set(g) == {"coordinates", "type"}
                and g["type"] == kind
                and coordinates(g["coordinates"], 2)
                and sh.geometry.shape(g).is_valid,
                "Garnet geometry",
            )
        p = to_metres(sh.geometry.shape(r["geometry"]), mt.CRS)
        parts = sh.union_all([to_metres(sh.geometry.shape(g), mt.CRS) for g in r["parcels"]])
        require(
            parts.symmetric_difference(p).area < 0.01
            and abs(p.area - r["m2"]) < 0.01
            and abs(p.length - r["boundary_m"]) < 0.001
            and p.centroid.distance(to_metres(sh.Point(r["lon"], r["lat"]), mt.CRS)) < 0.001
            and 0 <= r["public_shared_m"] <= p.length + 0.001
            and r["inholding"] == (r["public_shared_m"] >= 0.75 * r["boundary_m"]),
            "Garnet boundary",
        )
        require(
            set(r["gates"]) == gates and all(v is None or type(v) is bool for v in r["gates"].values()),
            "Garnet gates",
        )
        floor = us.floor_test(
            dict(
                vert_above_floor_m=r["vert_above_snowline_m"],
                ski_ac_above_floor=r["ski_ac_above_floor"],
                se_m=r["se_m"],
            )
        )[0]["pass"]
        expected = dict(
            floor=floor,
            road=r["road_m"] <= CFG["road_limit_m"],
            steep=not r["steep_sustained"],
            intermediate=r["return_15_25_m"] >= CFG["minimum_return_m"],
            cat=r["cat"]["feasible"],
            vertical=r["drop"] >= CFG["minimum_vertical_m"],
            capacity=us.gate(r["active_capacity_days"], CFG["capacity_target_days"])["pass"],
        )
        require(
            r["gates"] == expected
            and r["floor_verdict"] == {True: "pass", False: "fail", None: "unverified"}[floor]
            and (r["tier"], r["binding_gate"], r["discretion"]) == verdict(r)
            and r["passed"] == (r["tier"] == "pass"),
            "Garnet tier",
        )
    print("Checked Garnet cards and neighbor geometry", len(rows))


def check():
    validate(*(json.loads((OUT / (k + ".json")).read_bytes()) for k in ("index", "report")))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fits", "build", "check"))
    action = parser.parse_args().action
    if action == "fits":
        publish_fits()
    elif action == "build":
        prepare()
        for zone in WINDOWS:
            screen(zone)
        publish()
    else:
        check()
