"""Payette and Cuddy Mountains. Publish the 60 km fits before acquisition."""

import json
import re
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import combinations

import numpy as np
from pyogrio.raw import read as read_layer
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
import shapely as sh
import fiona

import snowrecon_garnet as gn
import snowrecon_inholdings as west
import snowrecon_swmt as mt
import snowrecon_us_gates as us
import snowrecon_wave2 as wave
import snowrecon_wyoming as wy
from snowrecon_core import transformer, to_metres, from_metres
from snowrecon_inputs import stamped, payload

OUT = mt.OUT.parent / "payette"
CACHE = mt.CACHE / "payette"
PRODUCT = "docs/snowrecon_us/payette/index.json"
WINDOWS = {
    "crouch": (44.32, -116.10),
    "crouch-east": (44.32, -115.90),
    "smiths-ferry": (44.48, -116.10),
    "cascade-west": (44.48, -116.30),
    "west-mtn-west": (44.65, -116.25),
    "cuddy-north": (44.80, -116.78),
    "cuddy-south": (44.64, -116.78),
}
COUNTIES = {"Boise": "015", "Valley": "085", "Gem": "045", "Washington": "087"}
TARGETS = {
    "crouch": ("Boise", "Valley"),
    "crouch-east": ("Boise", "Valley"),
    "smiths-ferry": ("Boise", "Valley"),
    "cascade-west": ("Valley", "Gem", "Washington"),
    "west-mtn-west": ("Valley",),
    "cuddy-north": ("Washington",),
    "cuddy-south": ("Washington",),
}
FIELDS = "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"


@lru_cache(None)
def exclusions():
    plots = json.loads((west.DOCS / "snowrecon_plots.geojson").read_bytes())["features"]
    old = {
        r["properties"]["id"]: sh.geometry.shape(r["geometry"])
        for r in plots
        if r["properties"]["deck"] == "orid"
    }
    ids = set()
    for fn in ("snowrecon_inholdings.json", "snowrecon_v2.json"):
        for r in json.loads((west.DOCS / fn).read_bytes())["rows"]:
            if fn == "snowrecon_v2.json" and r["deck"] != "orid":
                continue
            for k in ("parcel", "parcel_id"):
                ids.update((r.get(k) or "").split(" + "))
    if not old or not ids - {""}:
        raise ValueError("Missing prior parcel screen")
    return old, ids - {""}


def guard():
    prior = [v[-1] for zones in (wy.ZONES, wave.ZONES) for v in zones.values()]
    prior.append(west.ZONES["ID"])
    outlines, _ = exclusions()
    result = {}
    for name, pt in WINDOWS.items():
        box = sh.box(*mt.bounds(*pt))
        if (
            box.bounds[3] >= 46
            or not set(TARGETS[name]) <= set(COUNTIES)
            or any(box.intersection(sh.box(*b)).area for b in prior)
        ):
            raise ValueError("Window conflict " + name)
        prior.append(box.bounds)
        # McCall includes polygons within the Smiths Ferry envelope. Cut them
        # out of the study area and reject entire intersecting lots as well.
        hits = {k: p for k, p in outlines.items() if p.intersection(box).area}
        region = box.difference(sh.union_all(list(hits.values())))
        if region.is_empty or any(region.intersection(p).area > 0 for p in outlines.values()):
            raise ValueError("Prior outline conflict")
        result[name] = (region, sorted(hits))
    return result


def fits():
    regions = guard()
    table = {}
    for name, pt in WINDOWS.items():
        fit = us.floor(*pt)
        table[name] = dict(
            center=list(pt),
            bounds=list(mt.bounds(*pt)),
            exclude=regions[name][1],
            radius_km=us.CFG["radius_km"],
            **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m", "basis")},
        )
    return table


CRS = 32611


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
        dst_crs=CRS,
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
        crs=CRS,
        transform=dst,
        nodata=np.nan,
        compress="deflate",
    ) as out:
        out.write(z.squeeze(), 1)
    path.with_suffix(".tmp").replace(path)
    return path


def layer(name, b, county):
    """Request the six screening fields and geometry, with count parity per query."""
    guard()
    if name not in WINDOWS or county not in TARGETS[name]:
        raise ValueError("County outside window")
    if tuple(b) != mt.bounds(*WINDOWS[name]):
        raise ValueError("Envelope outside study window")
    dest = CACHE / (name + "-" + county + "-lots.json")
    params = dict(
        geometry=",".join(map(str, b)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where=f"County='{county}'",
    )
    if dest.exists():
        data = json.loads(dest.read_bytes())
        if data["params"] != params or data["fields"] != FIELDS:
            raise ValueError("Stale query")
    else:
        count = mt.query(west.PARCELS["ID"][0], dict(params, f="json", returnCountOnly="true"))["count"]
        rows = []
        for offset in range(0, count + 2000, 2000):
            if len(rows) == count:
                break
            page = mt.query(
                west.PARCELS["ID"][0],
                dict(
                    params,
                    f="geojson",
                    outFields=FIELDS,
                    orderByFields="OBJECTID ASC",
                    resultOffset=offset,
                    resultRecordCount=2000,
                    geometryPrecision=8,
                ),
            )
            for r in page["features"]:
                rows.append(dict(properties=r["properties"], geometry=r["geometry"]))
        data = dict(params=params, fields=FIELDS, count=count, rows=rows)
    rows = data["rows"]
    if len(rows) != data["count"]:
        raise ValueError(("Incomplete layer", name, county))
    if any(
        set(f) != {"properties", "geometry"}
        or set(f["properties"]) != set(FIELDS.split(","))
        or (f["geometry"] and set(f["geometry"]) != {"type", "coordinates"})
        for f in rows
    ):
        raise ValueError("Unexpected response fields")
    if len({json.dumps(f, sort_keys=True) for f in rows}) != len(rows):
        raise ValueError("Repeated cadastral page")
    if not dest.exists():
        mt.save(dest, data)
    return rows


def acquire(name):
    b = sh.box(*mt.bounds(*WINDOWS[name]))
    for county in TARGETS[name]:
        print(name, county, len(layer(name, b.bounds, county)), flush=True)
    print(grid(name), flush=True)


def prepare():
    if fits() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish current fits before acquisition")
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(acquire, name) for name in WINDOWS]
        for code in COUNTIES.values():
            file = CACHE / f"tl_2025_16{code}_roads.zip"
            mt.fetch((file, gn.TIGER + "ROADS/" + file.name))
        file = CACHE / "tl_2025_us_aiannh.zip"
        mt.fetch((file, gn.TIGER + "AIANNH/" + file.name))
        file = CACHE / "tl_2025_us_county.zip"
        mt.fetch((file, gn.TIGER + "COUNTY/" + file.name))
        for job in jobs:
            job.result()


PAD_URL = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__c1%2Fb6%2F23%2Fc1b623d4bbfb5653a3ae1e0968cc5176f6a8e322"
PAD_HASH = "955f4e2d388a6869223eddfb9a0dea8a5207a6dc4139be494bd6adaf2495a2ad"


def context(name):
    b = sh.box(*mt.bounds(*WINDOWS[name])).buffer(0.05).bounds
    archive = CACHE / "PADUS4_0_State_ID_GDB.zip"
    mt.fetch((archive, PAD_URL))
    if us.file_digest(archive) != PAD_HASH:
        raise ValueError("Unexpected PAD-US 4.0 Idaho archive")
    meta, _, geoms, columns = read_layer(
        f"/vsizip/{archive}/PADUS4_0_StateID.gdb",
        layer="PADUS4_0Fee_State_ID",
        columns=["Own_Type", "Own_Name"],
        bbox=to_metres(sh.box(*b), "ESRI:102039").bounds,
    )
    land, polys = [], []
    for wkb, values in zip(geoms, zip(*columns)):
        props = dict(zip(meta["fields"], values))
        if gn.public_fee(props):
            land.append(props)
            polys.append(sh.make_valid(to_metres(sh.from_wkb(wkb), CRS, source=meta["crs"])))
    if not polys:
        raise ValueError("Missing fee context " + name)
    return land, sh.STRtree(polys)


forward = transformer(4326, CRS)
inverse = transformer(CRS, 4326)


def project(g):
    return sh.transform(g, lambda xy: np.column_stack(forward(*xy.T)))


def tiger(name):
    b = sh.box(*mt.bounds(*WINDOWS[name])).buffer(0.05).bounds

    def read(file):
        with fiona.open("zip://" + str(CACHE / file)) as src:
            for ft in src.filter(bbox=b):
                yield ft.properties, sh.geometry.shape(ft.geometry)

    counties = {a["GEOID"]: g for a, g in read("tl_2025_us_county.zip")}
    tribes = sh.STRtree([project(g) for _, g in read("tl_2025_us_aiannh.zip")])
    lines, highway = [], []
    for code in COUNTIES.values():
        for a, g in read(f"tl_2025_16{code}_roads.zip"):
            if a["MTFCC"] in {"S1100", "S1200", "S1400"}:
                lines.append(project(g))
                if a["FULLNAME"] == "State Hwy 55":
                    highway.append((lines[-1], a["MTFCC"]))
    if not lines:
        raise ValueError("Missing road data")
    return counties, tribes, sh.STRtree(lines), highway


def edges(p, land, pad):
    near = pad.query(p, predicate="dwithin", distance=50)
    names = {land[i]["Own_Name"] for i in near}
    shared = sh.union_all([p.boundary.intersection(pad.geometries[i].boundary) for i in near]).length
    return dict(
        public_shared_m=shared,
        boundary_m=p.length,
        inholding=shared >= 0.75 * p.length,
        public_adjacent=bool(len(near)),
        usfs_adjacent="USFS" in names,
        blm_adjacent="BLM" in names,
    )


def eligible(name, county, ds, pad, tribes, county_shapes, stats):
    old, ids = exclusions()
    region, _ = guard()[name]
    b = mt.bounds(*WINDOWS[name])
    features = layer(name, b, county)
    stats["records"] += len(features)
    records = Counter(ft["properties"]["PARCEL_ID"] for ft in features)
    lots, shapes = {}, []
    interior = sh.box(*ds.bounds).buffer(-1050)
    prior = sh.STRtree(list(old.values()))
    for ft in features:
        a = ft["properties"]
        pid = a["PARCEL_ID"]
        if not ft["geometry"]:
            continue
        g = sh.geometry.shape(ft["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        p = project(g)
        shapes.append((pid, p))
        if (
            not re.fullmatch(r"[A-Z0-9-]{5,28}", pid or "")
            or records[pid] != 1
            or g.geom_type != "Polygon"
            or not sh.box(*b).contains(g.centroid)
        ):
            continue
        stats["screened"] += 1
        if (
            a["County"] != county
            or a["FIPS"] != "16" + COUNTIES[county]
            or not county_shapes[a["FIPS"]].covers(g.centroid)
        ):
            stats["county_mismatch"] += 1
        elif (
            pid in ids
            or not region.contains(g.centroid)
            or any(g.intersection(prior.geometries[i]).area for i in prior.query(g))
        ):
            stats["prior"] += 1
        elif len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif a["PUBLIC_STD"] or any(
            not pad.geometries[i].touches(p) for i in pad.query(p, predicate="intersects")
        ):
            stats["public"] += 1
        elif not interior.covers(p):
            stats["edge"] += 1
        else:
            lots[pid] = p
    stats["private"] += len(lots)
    return lots, shapes


def elevations(ds, p):
    win = geometry_window(ds, [p], pad_x=2, pad_y=2)
    dst = ds.window_transform(win)
    z = ds.read(1, window=win, masked=True).filled(np.nan)
    inside = geometry_mask([p], z.shape, dst, invert=True)
    if inside.any() and np.isfinite(z).all():
        return float(z[inside].min()), float(z[inside].max())


def neighbors(shapes, group, p):
    clip = sh.box(*p.bounds).buffer(600)
    lines = []
    for key, g in shapes:
        if key in group or not clip.intersects(g):
            continue
        for part in sh.get_parts(clip.intersection(g.boundary)):
            if part.geom_type == "LineString" and part.length:
                lines.append(sh.transform(part, lambda xy: np.column_stack(inverse(*xy.T))).coords[:])
    return dict(type="MultiLineString", coordinates=lines)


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
        area=county + ", ID",
        parcel=" + ".join(group),
        m2=p.area,
        snowrecon_id="PAY-" + "-".join(group),
        winter_access="unknown",
        active_capacity_days=c["models"][us.CFG["active"]]["days_without_refill"],
        ski_ac_above_floor=c["ski_ac_above_floor"],
        **edges(p, land, pad),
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
        geometry=from_metres(p, CRS).__geo_interface__,
        parcels=[from_metres(lots[k], CRS).__geo_interface__ for k in group],
        neighbors=neighbors(shapes, group, p),
    )
    return r


def groups(lots):
    """Boise screen from #186. Count connected triples once, without an area cap."""
    keys = sorted(lots)
    tree = sh.STRtree([lots[k] for k in keys])
    triples = set()
    for i, k in enumerate(keys):
        yield (k,)
        g = lots[k]
        adjacent = [
            keys[j]
            for j in tree.query(g, predicate="touches")
            if g.intersection(tree.geometries[j]).length >= 50
        ]
        for other in adjacent:
            if k < other:
                yield k, other
        for a, b in combinations(adjacent, 2):
            triples.add(tuple(sorted((k, a, b))))
    for group in sorted(triples):
        if not any(lots[a].intersection(lots[b]).area for a, b in combinations(group, 2)):
            yield group


def screen(name):
    land, pad = context(name)
    county_shapes, tribes, roads, highway = tiger(name)
    by_county = {}
    stats = Counter(
        records=0,
        public=0,
        tribal=0,
        prior=0,
        county_mismatch=0,
        edge=0,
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
        for county in TARGETS[name]:
            before = stats["records"]
            lots, shapes = eligible(name, county, ds, pad, tribes, county_shapes, stats)
            by_county[county] = stats["records"] - before
            spans = {k: elevations(ds, v) for k, v in lots.items()}
            print(name, county, stats, flush=True)
            for group in groups(lots):
                single = len(group) == 1
                if not single:
                    stats["assemblies"] += 1
                samples = [spans[k] for k in group if spans[k] is not None]
                if not samples:
                    binding["no_sample"] += 1
                    continue
                low = min(s[0] for s in samples)
                high = max(s[1] for s in samples)
                if high - low < us.screening_relief_m():
                    binding["vertical"] += 1
                    continue
                p = sh.union_all([lots[k] for k in group])
                if p.geom_type != "Polygon" or not p.is_valid:
                    binding["geometry"] += 1
                    continue
                lon, lat = inverse(p.centroid.x, p.centroid.y)
                fit = us.floor(lat, lon)
                r = dict(
                    low=low,
                    high=high,
                    drop=high - low,
                    lon=lon,
                    lat=lat,
                    floor_m=fit["floor_m"],
                    se_m=fit["se_m"],
                    floor_stations=fit["n"],
                    vert_above_snowline_m=(
                        None if fit["floor_m"] is None else max(0.0, high - max(low, fit["floor_m"]))
                    ),
                )
                v = r["vert_above_snowline_m"]
                if v is None:
                    stats["unknown_floor"] += 1
                elif v > 0:
                    stats["any_above"] += 1
                if v is not None and v >= us.CFG["minimum_vertical_m"]:
                    stats["above_floor" if single else "assemblies_above_floor"] += 1
                r["road_m"] = p.distance(roads.geometries[roads.nearest(p)])
                r["id55_class"] = min(highway, key=lambda pair: p.distance(pair[0]))[1] if highway else None
                r["id55_m"] = min((p.distance(g) for g, _ in highway), default=None)
                if best is None or (v or 0, r["drop"]) > best[0]:
                    best = ((v or 0, r["drop"]), (name, county, ds, p, group, lots, shapes, land, pad, r))
                if v is not None and v < us.screening_relief_m():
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
    result = dict(counts=stats, binding=binding, rows=rows, county_records=by_county)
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
        zones[name] = dict(
            **data["counts"],
            county_records=data["county_records"],
            binding_gates=data["binding"],
            **totals(cards),
        )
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
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "index.json", stamped(PRODUCT, deck))


def validate(deck, report):
    from check_snowrecon_privacy import require, coordinates

    rows = deck["rows"]
    regions = guard()
    prior, excluded = exclusions()
    require(
        deck == dict(rows=rows, **totals(rows)) and report == dict(zones=report["zones"], **totals(rows)),
        "Payette totals",
    )
    require(set(report["zones"]) == set(WINDOWS), "Payette windows")
    fields = set(
        "records screened private public tribal prior county_mismatch edge above_floor assemblies assemblies_above_floor any_above unknown_floor routed passes distinct_pass_sites".split()
    )
    for name, s in report["zones"].items():
        numbers = {k: v for k, v in s.items() if k not in ("tiers", "binding_gates", "county_records")}
        group = [r for r in rows if r["zone"] == name]
        reasons = s["binding_gates"]
        require(
            set(numbers) == fields
            and set(s["county_records"]) == set(TARGETS[name])
            and all(type(x) is int and x >= 0 for x in s["county_records"].values())
            and sum(s["county_records"].values()) == s["records"]
            and set(reasons)
            <= set("geometry no_sample vertical floor road steep transport intermediate capacity".split())
            and all(type(x) is int and x >= 0 for x in [*numbers.values(), *reasons.values()])
            and s["private"] + s["assemblies"] == sum(reasons.values()) + s["passes"]
            and s["screened"]
            == s["private"]
            + sum(s.get(k, 0) for k in ("public", "edge", "tribal", "prior", "county_mismatch"))
            and len(group) in ({s["routed"]} if s["routed"] else {0, 1})
            and all(s[k] == v for k, v in totals(group).items()),
            "Payette window counts",
        )
    nums = set(
        "id55_m view_rays low high drop intermediate return_15_25_m steep_max_run_m lon lat floor_m se_m floor_stations vert_above_snowline_m road_m m2 active_capacity_days ski_ac_above_floor public_shared_m boundary_m pilot_storm_days".split()
    )
    flags = set("steep_sustained lift inholding public_adjacent usfs_adjacent blm_adjacent passed".split())
    allowed = (
        nums
        | flags
        | set(
            "id55_class cat tracked zone area parcel snowrecon_id winter_access station tier gates binding_gate misses geometry parcels neighbors".split()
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
            and r["area"] in {c + ", ID" for c in TARGETS[r["zone"]]}
            and r["winter_access"] == "unknown"
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", r["station"])
            and all(re.fullmatch("[A-Z0-9-]{5,28}", k) and any(ch.isdigit() for ch in k) for k in keys)
            and not excluded.intersection(keys)
            and r["id55_class"] in (None, "S1200", "S1100", "S1400")
            and (r["id55_class"] is None) == (r["id55_m"] is None)
            and len(set(keys)) == len(keys) == len(r["parcels"]) <= 3
            and r["snowrecon_id"] == "PAY-" + "-".join(keys)
            and r["snowrecon_id"] not in seen,
            "Payette fields",
        )
        seen.add(r["snowrecon_id"])
        for k in ("cat", "tracked"):
            route_data = r[k]
            require(
                type(route_data["feasible"]) is bool
                and set(route_data)
                == ({"feasible", "km", "round_trip_m_per_km"} if route_data["feasible"] else {"feasible"})
                and all(type(x) in (int, float, bool) for x in route_data.values()),
                "Payette route",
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
            "Payette gates",
        )
        for g in [r["geometry"], *r["parcels"], r["neighbors"]]:
            near = g is r["neighbors"]
            require(
                set(g) == {"type", "coordinates"}
                and g["type"] == ("MultiLineString" if near else "Polygon")
                and ((near and g["coordinates"] == []) or coordinates(g["coordinates"], 2))
                and sh.geometry.shape(g).is_valid,
                "Payette geometry",
            )
        shape = sh.geometry.shape(r["geometry"])
        require(not any(shape.intersection(g).area for g in prior.values()), "Prior outline")
        require(
            all(regions[r["zone"]][0].contains(sh.geometry.shape(part).centroid) for part in r["parcels"]),
            "Payette study window",
        )
        p = to_metres(shape, CRS)
        union = sh.union_all([to_metres(sh.geometry.shape(g), CRS) for g in r["parcels"]])
        require(
            abs(p.length - r["boundary_m"]) < 0.001
            and 0 <= r["public_shared_m"] <= p.length + 0.001
            and r["inholding"] == (r["public_shared_m"] >= 0.75 * r["boundary_m"])
            and abs(p.area - r["m2"]) < 0.01
            and p.symmetric_difference(union).area < 0.01
            and p.centroid.distance(to_metres(sh.Point(r["lon"], r["lat"]), CRS)) < 0.001,
            "Payette footprint",
        )
    print("Verified Payette cards and boundaries", len(rows))


def check():
    from check_snowrecon_privacy import require

    regions = guard()
    table = json.loads((OUT / "fits.json").read_bytes())
    require(set(table) == set(WINDOWS), "Payette fits")
    for name, v in table.items():
        require(
            set(v) == {"center", "bounds", "exclude", "radius_km", "basis", "n", "r2", "floor_m", "se_m"}
            and v["center"] == list(WINDOWS[name])
            and v["bounds"] == list(mt.bounds(*WINDOWS[name]))
            and v["exclude"] == regions[name][1]
            and v["basis"] == "D_star"
            and v["radius_km"] == us.CFG["radius_km"]
            and all(
                type(v[k]) in (int, float) and math.isfinite(v[k]) for k in ("n", "r2", "floor_m", "se_m")
            ),
            "Payette fit",
        )
    deck = json.loads((OUT / "index.json").read_bytes())
    require("_inputs" in deck, "Payette stamp")
    validate(payload(PRODUCT, deck), json.loads((OUT / "report.json").read_bytes()))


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
