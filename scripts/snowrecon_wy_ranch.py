"""R0-only Wyoming ranch screen. Publish fits before running build."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import math
import json
import re
from pyogrio.raw import read as read_layer

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
import shapely as sh

import snowrecon_bear_river as bear
import snowrecon_garnet as gn
import snowrecon_inholdings as west
import snowrecon_rich as rich
import snowrecon_swmt as mt
import snowrecon_us_gates as us
import snowrecon_wave2 as wave
import snowrecon_wyoming as wy
from snowrecon_core import to_metres, from_metres

OUT = mt.OUT.parent / "wy-ranch"
CACHE = mt.CACHE / "wy-ranch"
WINDOWS = {
    "bear-river-divide": (41.95, -110.85),
    "absaroka-sunlight": (44.70, -109.55),
    "absaroka-wapiti": (44.45, -109.45),
}
COUNTIES = {"Lincoln": "023", "Uinta": "041", "Park": "029"}


def guard():
    prior = [v[-1] for zones in (wave.ZONES, wy.ZONES, bear.ZONES) for v in zones.values()]
    prior.extend(rich.WINDOWS.values())
    for name, point in WINDOWS.items():
        b = mt.bounds(*point)
        if b[0] <= -111.05 or (name == "bear-river-divide" and b[3] >= 42.40):
            raise ValueError(name)
        if any(sh.box(*b).intersection(sh.box(*p)).area for p in prior):
            raise ValueError("Overlapping window " + name)
        prior.append(b)


def fits():
    guard()
    table = {}
    for name, point in WINDOWS.items():
        fit = us.floor(*point)
        table[name] = dict(
            center=list(point),
            bounds=list(mt.bounds(*point)),
            radius_km=us.CFG["radius_km"],
            **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m", "basis")},
        )
    return table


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


def layer(name, b, county, ids=(), offset=0):
    """Fetch only parcel keys and geometry, with count parity per query."""
    guard()
    if name not in WINDOWS or county not in counties(name):
        raise ValueError("County outside window")
    label = f"{name}-parts-{offset}" if ids else name
    dest = CACHE / (label + "-" + county + "-lots.json")
    params = dict(
        geometry=",".join(map(str, b)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where=f"jurisdicti='{county.upper()}'",
    )
    if ids:
        if not county or not all(re.fullmatch(r"[0-9]{14}", k) for k in ids):
            raise ValueError("Invalid parcel reference")
        keys = ",".join("'" + k + "'" for k in ids)
        params = dict(where=params["where"] + f" AND parcelnb IN ({keys})", outSR=4326)
    if dest.exists():
        data = json.loads(dest.read_bytes())
        if data["params"] != params or data["fields"] != "parcelnb":
            raise ValueError("Stale query")
    else:
        count = mt.query(wy.WY, dict(params, f="json", returnCountOnly="true"))["count"]
        rows = []
        for offset in range(0, count + 2000, 2000):
            if len(rows) == count:
                break
            page = mt.query(
                wy.WY,
                dict(
                    params,
                    f="geojson",
                    outFields="parcelnb",
                    orderByFields="FID ASC",
                    resultOffset=offset,
                    resultRecordCount=2000,
                    geometryPrecision=8,
                ),
            )
            for r in page["features"]:
                rows.append(dict(properties=r["properties"], geometry=r["geometry"]))
        data = dict(params=params, fields="parcelnb", count=count, rows=rows)
    rows = data["rows"]
    if len(rows) != data["count"]:
        raise ValueError(("Incomplete layer", name, county))
    if any(
        set(f) != {"properties", "geometry"}
        or set(f["properties"]) != {"parcelnb"}
        or (f["geometry"] and set(f["geometry"]) != {"type", "coordinates"})
        for f in rows
    ):
        raise ValueError("Unexpected response fields")
    if len({json.dumps(f, sort_keys=True) for f in rows}) != len(rows):
        raise ValueError("Repeated cadastral page")
    if not dest.exists():
        mt.save(dest, data)
    return rows


def counties(name):
    return ("Lincoln", "Uinta") if name == "bear-river-divide" else ("Park",)


def acquire(name):
    b = sh.box(*mt.bounds(*WINDOWS[name]))
    for county in counties(name):
        print(name, county, len(layer(name, b.bounds, county)), flush=True)
    print(grid(name), flush=True)


def prepare():
    if fits() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish current fits before acquisition")
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(acquire, name) for name in WINDOWS]
        for code in COUNTIES.values():
            file = CACHE / f"tl_2025_56{code}_roads.zip"
            mt.fetch((file, gn.TIGER + "ROADS/" + file.name))
        file = CACHE / "tl_2025_us_aiannh.zip"
        mt.fetch((file, gn.TIGER + "AIANNH/" + file.name))
        for job in jobs:
            job.result()


PAD_URL = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__be%2F94%2F6e%2Fbe946eac4eb359ca15374f89b87acbe90f01192a"
PAD_HASH = "edacbef8dd3d4582960b4eb58250f31ad657c8af8d56bcbaef0433fd15e28151"


def context(name):
    b = sh.box(*mt.bounds(*WINDOWS[name])).buffer(0.05).bounds
    archive = CACHE / "PADUS4_0_State_WY_GDB.zip"
    mt.fetch((archive, PAD_URL))
    if us.file_digest(archive) != PAD_HASH:
        raise ValueError("Unexpected PAD-US 4.0 Wyoming archive")
    meta, _, geoms, columns = read_layer(
        f"/vsizip/{archive}/PADUS4_0_StateWY.gdb",
        layer="PADUS4_0Fee_State_WY",
        columns=["Own_Type", "Own_Name"],
        bbox=to_metres(sh.box(*b), "ESRI:102039").bounds,
    )
    land, polys = [], []
    for wkb, values in zip(geoms, zip(*columns)):
        props = dict(zip(meta["fields"], values))
        if gn.public_fee(props):
            land.append(props)
            polys.append(sh.make_valid(to_metres(sh.from_wkb(wkb), mt.CRS, source=meta["crs"])))
    tribes = sh.STRtree(list(gn.tiger(CACHE / "tl_2025_us_aiannh.zip", b)))
    roads = sh.STRtree(
        [g for c in counties(name) for g in gn.tiger(CACHE / f"tl_2025_56{COUNTIES[c]}_roads.zip", b, True)]
    )
    if not len(roads) or not polys:
        raise ValueError("Missing context " + name)
    return land, sh.STRtree(polys), tribes, roads


def eligible(name, county, ds, pad, tribes, stats):
    b = sh.box(*mt.bounds(*WINDOWS[name]))
    features = layer(name, b.bounds, county)
    stats["records"] += len(features)
    ids = [ft["properties"]["parcelnb"] for ft in features]
    # Lincoln frequently returns multiple features per parcel. Retrieve all
    # parts county-wide, including any outside the study envelope.
    if county == "Lincoln":
        valid = sorted({k for k in ids if re.fullmatch("[0-9]{14}", k or "")})
        parts = {k: [] for k in valid}
        for i in range(0, len(valid), 40):
            for ft in layer(name, b.bounds, county, valid[i : i + 40], offset=i):
                parts[ft["properties"]["parcelnb"]].append(ft["geometry"])
        features = []
        for k, pieces in parts.items():
            if not pieces:
                raise ValueError("Missing county geometry")
            if not all(pieces):
                continue
            geoms = [sh.geometry.shape(g) for g in pieces]
            if all(g.is_valid for g in geoms):
                features.append(
                    dict(properties=dict(parcelnb=k), geometry=sh.union_all(geoms).__geo_interface__)
                )
        ids = [ft["properties"]["parcelnb"] for ft in features]
    counts = Counter(ids)
    lots, shapes = {}, []
    for pid, ft in zip(ids, features):
        if not ft["geometry"]:
            continue
        g = sh.geometry.shape(ft["geometry"])
        if g.is_empty or not g.is_valid:
            continue
        p = to_metres(g, mt.CRS)
        shapes.append((pid, p))
        if not (
            re.fullmatch(r"[0-9]{14}", pid or "")
            and counts[pid] == 1
            and g.geom_type == "Polygon"
            and b.contains(g.centroid)
        ):
            continue
        stats["screened"] += 1
        if len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif any(not pad.geometries[i].touches(p) for i in pad.query(p, predicate="intersects")):
            stats["public"] += 1
        elif not sh.box(*ds.bounds).buffer(-1050).covers(p):
            stats["edge"] += 1
        else:
            lots[pid] = p
    stats["private"] += len(lots)
    return lots, shapes


def vertical(ds, p):
    win = geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(win)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    inside = geometry_mask([p], z.shape, dst, invert=True)
    if not inside.any() or not np.isfinite(z).all():
        return
    low, high = float(z[inside].min()), float(z[inside].max())
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    fit = us.floor(lat, lon)
    return dict(
        low=low,
        high=high,
        drop=high - low,
        lon=lon,
        lat=lat,
        floor_m=fit["floor_m"],
        se_m=fit["se_m"],
        floor_stations=fit["n"],
        vert_above_snowline_m=None if fit["floor_m"] is None else max(0.0, high - max(low, fit["floor_m"])),
    )


def verdict(r):
    return us.evaluate(
        dict(
            vert_above_floor_m=r["vert_above_snowline_m"],
            ski_ac_above_floor=r["ski_ac_above_floor"],
            drop=r["drop"],
            road_m=r["road_m"],
            steep_sustained=r["steep_sustained"],
            return_15_25_m=r["return_15_25_m"],
            transport=r["cat"]["feasible"],
            models={us.CFG["active"]: dict(days_without_refill=r["active_capacity_days"])},
        )
    )


def shortfalls(gates):
    # Even if other gates fail, keep the exact small miss visible on audit cards.
    return {
        k: g
        for k, g in gates.items()
        if k in ("floor", "vertical", "intermediate")
        and g["margin"] is not None
        and -us.CFG["discretion_margin_m"] <= g["margin"] < 0
    }


def route(name, county, ds, p, group, lots, shapes, land, pad, r):
    t = west.terrain(ds, p, r["lat"], r["lon"])
    c = t.pop("calibration")
    if c["vert_above_floor_m"] != r["vert_above_snowline_m"]:
        raise ValueError("Inconsistent vertical")
    r = dict(t, **r)
    r.update(
        zone=name,
        area=county + ", WY",
        parcel=" + ".join(group),
        m2=p.area,
        snowrecon_id="WR-" + "-".join(group),
        winter_access="unknown",
        active_capacity_days=c["models"][us.CFG["active"]]["days_without_refill"],
        ski_ac_above_floor=c["ski_ac_above_floor"],
        **gn.edges(p, land, pad),
    )
    point = (r["lat"], r["lon"])
    stations = sorted((us.sl.distance(point, loc), k) for k, (_, _, loc) in us.inventory().items())
    storm = next(
        us.storm(k)
        for km, k in stations
        if km <= us.CFG["radius_km"] and us.annual(k) and us.storm(k)["snwd"]["interval"]
    )
    r.update(station=storm["ghcn_id"], pilot_storm_days=storm["snwd"]["interval"])
    r.update(verdict(r))
    r["passed"] = r["tier"] == "pass"
    r["misses"] = shortfalls(r["gates"])
    r.update(
        geometry=from_metres(p, mt.CRS).__geo_interface__,
        parcels=[from_metres(lots[k], mt.CRS).__geo_interface__ for k in group],
        neighbors=gn.neighbors(shapes, group, p),
    )
    return r


def screen(name):
    land, pad, tribes, roads = context(name)
    stats = Counter(
        records=0,
        screened=0,
        private=0,
        above_floor=0,
        assemblies=0,
        routed=0,
        assemblies_above_floor=0,
        any_above=0,
        unknown_floor=0,
    )
    binding = Counter()
    rows = []
    best = None
    with rasterio.open(grid(name)) as ds:
        for county in counties(name):
            lots, shapes = eligible(name, county, ds, pad, tribes, stats)
            print(name, county, stats, flush=True)
            for group in mt.assemblies(lots):
                if len(group) > 3:
                    continue
                single = len(group) == 1
                if not single:
                    stats["assemblies"] += 1
                p = sh.union_all([lots[k] for k in group])
                if not p.is_valid or p.geom_type != "Polygon":
                    binding["geometry"] += 1
                    continue
                r = vertical(ds, p)
                if r is None:
                    binding["no_sample"] += 1
                    continue
                v = r["vert_above_snowline_m"]
                if v is None:
                    stats["unknown_floor"] += 1
                elif v > 0:
                    stats["any_above"] += 1
                if v is not None and v >= us.CFG["minimum_vertical_m"]:
                    stats["above_floor" if single else "assemblies_above_floor"] += 1
                r["road_m"] = p.distance(roads.geometries[roads.nearest(p)])
                if best is None or (v or 0, r["drop"]) > best[0]:
                    best = ((v or 0, r["drop"]), (name, county, ds, p, group, lots, shapes, land, pad, r))
                if r["drop"] < us.screening_relief_m():
                    binding["vertical"] += 1
                elif v is not None and v < us.screening_relief_m():
                    binding["floor"] += 1
                elif r["road_m"] > us.CFG["road_limit_m"]:
                    binding["road"] += 1
                else:
                    row = route(name, county, ds, p, group, lots, shapes, land, pad, r)
                    stats["routed"] += 1
                    if row["binding_gate"]:
                        binding[row["binding_gate"]] += 1
                    rows.append(row)
        # Where no option reaches routing, retain one explicitly failed audit
        # example, selected by supported vertical and then raw relief.
        if best and not rows:
            example = route(*best[1])
            assert example["tier"] == "fail"
            rows.append(example)
    result = dict(counts=stats, binding=binding, rows=rows)
    mt.save(CACHE / (name + "-result.json"), result)
    print(name, stats, binding, Counter(r["tier"] for r in rows), flush=True)


TIERS = ("pass", "discretion", "near", "unverified", "fail")


def totals(rows):
    return dict(**gn.metrics(rows), tiers={t: sum(r["tier"] == t for r in rows) for t in TIERS})


def publish():
    rows = []
    zones = {}
    for name in WINDOWS:
        data = json.loads((CACHE / (name + "-result.json")).read_bytes())
        cards = data["rows"]
        zones[name] = dict(**data["counts"], binding_gates=data["binding"], **totals(cards))
        rows.extend(cards)
    rows.sort(
        key=lambda r: (
            TIERS.index(r["tier"]),
            -r["vert_above_snowline_m"] if r["vert_above_snowline_m"] is not None else 0,
            r["snowrecon_id"],
        )
    )
    deck = dict(rows=rows, **totals(rows))
    report = dict(zones=zones, **totals(rows))
    validate(deck, report)
    mt.save(OUT / "index.json", deck)
    mt.save(OUT / "report.json", report)


def validate(deck, report):
    from check_snowrecon_privacy import require, coordinates

    rows = deck["rows"]
    guard()
    require(
        deck == dict(rows=rows, **totals(rows)) and report == dict(zones=report["zones"], **totals(rows)),
        "WY totals",
    )
    require(set(report["zones"]) == set(WINDOWS), "WY windows")
    fields = set(
        "records screened private public tribal edge above_floor assemblies assemblies_above_floor any_above unknown_floor routed passes distinct_pass_sites".split()
    )
    for name, s in report["zones"].items():
        numbers = {k: v for k, v in s.items() if k not in ("tiers", "binding_gates")}
        group = [r for r in rows if r["zone"] == name]
        reasons = s["binding_gates"]
        require(
            set(numbers) <= fields
            and set(reasons)
            <= set("geometry no_sample vertical floor road steep transport intermediate capacity".split())
            and all(type(x) is int and x >= 0 for x in [*numbers.values(), *reasons.values()])
            and s["private"] + s["assemblies"] == sum(reasons.values()) + s["passes"]
            and s["screened"] == s["private"] + sum(s.get(k, 0) for k in ("public", "edge", "tribal"))
            and len(group) in ({s["routed"]} if s["routed"] else {0, 1})
            and all(s[k] == v for k, v in totals(group).items()),
            "WY window counts",
        )
    nums = set(
        "view_rays low high drop intermediate return_15_25_m steep_max_run_m lon lat floor_m se_m floor_stations vert_above_snowline_m road_m m2 active_capacity_days ski_ac_above_floor public_shared_m boundary_m pilot_storm_days".split()
    )
    flags = set("steep_sustained lift inholding public_adjacent usfs_adjacent blm_adjacent passed".split())
    allowed = (
        nums
        | flags
        | set(
            "cat tracked zone area parcel snowrecon_id winter_access station tier gates binding_gate misses geometry parcels neighbors".split()
        )
    )
    seen = set()
    for r in rows:
        keys = r["parcel"].split(" + ")
        require(
            set(r) == allowed | ({"shortfall"} if "shortfall" in r else set())
            and all(type(r[k]) is bool for k in flags)
            and all(r[k] is None or type(r[k]) in (int, float) and math.isfinite(r[k]) for k in nums)
            and r["zone"] in WINDOWS
            and r["area"] in {c + ", WY" for c in counties(r["zone"])}
            and r["winter_access"] == "unknown"
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", r["station"])
            and all(re.fullmatch("[0-9]{14}", k) for k in keys)
            and len(set(keys)) == len(keys) == len(r["parcels"]) <= 3
            and r["snowrecon_id"] == "WR-" + "-".join(keys)
            and r["snowrecon_id"] not in seen,
            "WY fields",
        )
        seen.add(r["snowrecon_id"])
        for k in ("cat", "tracked"):
            route_data = r[k]
            require(
                type(route_data["feasible"]) is bool
                and set(route_data)
                == ({"feasible", "km", "round_trip_m_per_km"} if route_data["feasible"] else {"feasible"})
                and all(type(x) in (int, float, bool) for x in route_data.values()),
                "WY route",
            )
        result = verdict(r)
        require(
            all(r[k] == v for k, v in result.items())
            and r.get("shortfall") == result.get("shortfall")
            and r["misses"] == shortfalls(result["gates"])
            and r["passed"] == (r["tier"] == "pass")
            and r["drop"] == r["high"] - r["low"]
            and r["vert_above_snowline_m"]
            == (None if r["floor_m"] is None else max(0.0, r["high"] - max(r["low"], r["floor_m"])))
            and r["active_capacity_days"]
            == us.capacity(r["ski_ac_above_floor"], r["vert_above_snowline_m"], us.CFG["active"])[
                "days_without_refill"
            ],
            "WY gates",
        )
        for g in [r["geometry"], *r["parcels"], r["neighbors"]]:
            near = g is r["neighbors"]
            require(
                set(g) == {"type", "coordinates"}
                and g["type"] == ("MultiLineString" if near else "Polygon")
                and ((near and g["coordinates"] == []) or coordinates(g["coordinates"], 2))
                and sh.geometry.shape(g).is_valid,
                "WY geometry",
            )
        p = to_metres(sh.geometry.shape(r["geometry"]), mt.CRS)
        union = sh.union_all([to_metres(sh.geometry.shape(g), mt.CRS) for g in r["parcels"]])
        require(
            abs(p.area - r["m2"]) < 0.01
            and p.symmetric_difference(union).area < 0.01
            and p.centroid.distance(to_metres(sh.Point(r["lon"], r["lat"]), mt.CRS)) < 0.001,
            "WY footprint",
        )
    print("Verified Wyoming ranch cards and boundaries", len(rows))


def check():
    validate(*(json.loads((OUT / (k + ".json")).read_bytes()) for k in ("index", "report")))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fits", "build", "check"))
    action = parser.parse_args().action
    if action == "fits":
        mt.save(OUT / "fits.json", fits())
    elif action == "build":
        prepare()
        for name in WINDOWS:
            screen(name)
        publish()
    else:
        check()
