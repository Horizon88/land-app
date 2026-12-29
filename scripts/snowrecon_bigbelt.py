"""Big Belt seam and Bangtail. Run fits, then build, from the repository root."""

from collections import Counter
from itertools import combinations
import hashlib
import json
import re
import sys

import fiona
import numpy as np
import rasterio
import shapely as sh
from pyogrio.raw import read
from pyproj import Transformer
from rasterio.features import geometry_mask, geometry_window
from shapely.ops import transform

import snowrecon_colorado as colorado
import snowrecon_garnet as garnet
import snowrecon_swan as swan
import snowrecon_wave2 as wave
from snowrecon_swan import mt, us, west

OUT = west.DOCS / "snowrecon_us/bigbelt-seam"
CACHE = mt.CACHE / "bigbelt-seam"
WINDOWS = {
    "big-belt-east": (46.60, -111.05),
    "big-belt-southeast-south": (46.28, -111.05),
    "big-belt-far-southeast": (46.28, -110.85),
    "bangtail": (45.85, -110.72),
    "centennial-mt-east": (44.62, -111.75),
}


def footprints():
    # Two nominal rectangles reach into #163. Remove only that intersection.
    bridger = sh.box(*wave.ZONES["North Bridger"][2])
    areas = {k: sh.box(*mt.bounds(*p)).difference(bridger) for k, p in WINDOWS.items()}
    prior = [
        sh.box(*mt.bounds(*p))
        for windows in (swan.WINDOWS, mt.WINDOWS, garnet.WINDOWS)
        for p in windows.values()
    ]
    prior.extend(sh.box(*colorado.bounds(k)) for k in colorado.BACKUP)
    prior.extend(sh.box(*v[2]) for v in wave.ZONES.values())
    for name, area in areas.items():
        if not area.contains(sh.Point(*WINDOWS[name][::-1])) or any(area.intersection(b).area for b in prior):
            raise ValueError("Invalid or overlapping window " + name)
    if any(a.intersection(b).area for a, b in combinations(areas.values(), 2)):
        raise ValueError("Overlapping seam windows")
    return areas


def fits():
    areas = footprints()
    table = {}
    for name, center in WINDOWS.items():
        fit = us.floor(*center)
        table[name] = dict(
            center=list(center),
            ring=[list(p) for p in areas[name].exterior.coords],
            **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m", "basis")},
        )
    return table


def publish_fits():
    table = fits()
    OUT.mkdir(exist_ok=True, parents=True)
    mt.save(OUT / "fits.json", table)
    for name, row in table.items():
        print(name, row["n"], row["r2"], row["floor_m"], row["se_m"])


def ready():
    if fits() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish current R0 fits before acquisition")
    CACHE.mkdir(exist_ok=True, parents=True)


def parcels(name):
    area = footprints()[name]
    path = CACHE / (name + "-dnrc.json")
    params = dict(
        geometry=json.dumps({"rings": [list(sh.geometry.polygon.orient(area, -1).exterior.coords)]}),
        geometryType="esriGeometryPolygon",
        inSR=4326,
        outSR=4326,
        where="PropType IN ('Vacant Land','Improved Property')",
    )
    fields = "PARCELID,GISAcres"
    if path.exists():
        data = json.loads(path.read_bytes())
    else:
        count = mt.query(swan.DNRC, dict(params, f="json", returnCountOnly="true"))["count"]
        rows = []
        for offset in range(0, count + 2000, 2000):
            if len(rows) == count:
                break
            page = mt.query(
                swan.DNRC,
                dict(
                    params,
                    f="geojson",
                    outFields=fields,
                    orderByFields="OBJECTID ASC",
                    geometryPrecision=8,
                    resultOffset=offset,
                    resultRecordCount=2000,
                ),
            )
            for f in page["features"]:
                if set(f["properties"]) != set(fields.split(",")):
                    raise ValueError("Unexpected parcel fields")
                rows.append(dict(properties=f["properties"], geometry=f["geometry"]))
        data = dict(count=count, features=rows, query=params)
    rows = data["features"]
    if (
        data["query"] != params
        or len(rows) != data["count"]
        or len({json.dumps(f, sort_keys=True) for f in rows}) != len(rows)
    ):
        raise ValueError("DNRC count or query mismatch " + name)
    if any(
        set(f) != {"properties", "geometry"} or set(f["properties"]) != set(fields.split(",")) for f in rows
    ):
        raise ValueError("Unexpected parcel fields")
    if not path.exists():
        mt.save(path, data)
    return rows


PAD_URL = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__35%2F56%2F75%2F3556758d9b72252542ceda0b5ec6bace2a8ee917"
PAD_SHA = "6c7040d89474d609dd3368e83347c870529b24db29d329516d9410776b98ecf0"
COUNTIES = {
    "30001": "Beaverhead",
    "30007": "Broadwater",
    "30031": "Gallatin",
    "30059": "Meagher",
    "30067": "Park",
}


def prepare():
    ready()
    mt.fetch((CACHE / "mt.zip", PAD_URL))
    if us.file_digest(CACHE / "mt.zip") != PAD_SHA:
        raise ValueError("PAD-US Montana archive mismatch")
    for path in ["COUNTY/tl_2025_us_county.zip", "AIANNH/" + swan.TRIBES] + [
        f"ROADS/tl_2025_{code}_roads.zip" for code in COUNTIES
    ]:
        mt.fetch((mt.CACHE / path.split("/")[1], swan.TIGER + path))
    for center in WINDOWS.values():
        for k in mt.tiles(mt.bounds(*center)):
            name = f"USGS_13_{k}.tif"
            mt.fetch((mt.CACHE / "dem" / name, mt.AWS + k + "/" + name))


def public_land():
    region = sh.union_all(list(footprints().values())).envelope.buffer(0.1)
    albers = Transformer.from_crs(4326, "ESRI:102039", always_xy=True).transform
    meta, _, geometry, fields = read(
        f"/vsizip/{CACHE}/mt.zip/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        bbox=transform(albers, region).bounds,
        columns=["Own_Type", "Mang_Name"],
    )
    project = Transformer.from_crs(meta["crs"], mt.CRS, always_xy=True).transform
    labels = dict(zip(meta["fields"], fields))
    public = []
    usfs = []
    for geom, kind, manager in zip(geometry, labels["Own_Type"], labels["Mang_Name"]):
        if kind == "PVT":
            continue
        g = sh.make_valid(transform(project, sh.from_wkb(geom)))
        public.extend(sh.get_parts(g))
        if manager == "USFS":
            usfs.extend(sh.get_parts(g))
    if not public:
        raise ValueError("No public polygons")
    return sh.STRtree(public), sh.STRtree(usfs)


def tiger(file, area):
    with fiona.open("zip://" + str(mt.CACHE / file)) as src:
        for f in src.filter(bbox=area.buffer(0.06).bounds):
            yield f.properties, swan.project(f.geometry)


def inventory(area, ds, features, public, stats, fit):
    zone = transform(mt.project, area)
    counties = {
        COUNTIES[a["GEOID"]]: g for a, g in tiger("tl_2025_us_county.zip", area) if a["GEOID"] in COUNTIES
    }
    tribal = sh.STRtree([g for _, g in tiger(swan.TRIBES, area)])
    z = ds.read(1)
    window = geometry_window(ds, [zone])
    tile = z[window.toslices()]
    valid = geometry_mask([zone], tile.shape, ds.window_transform(window), invert=True)
    mask = np.zeros_like(z, dtype=bool)
    mask[window.toslices()] = mt.relief_mask(np.where(valid, tile, np.nan), fit)
    ids = Counter(f["properties"]["PARCELID"] for f in features)
    lots, names, shapes = {}, {}, []
    for f in features:
        pid = f["properties"]["PARCELID"]
        if not f["geometry"]:
            continue
        geom = sh.geometry.shape(f["geometry"])
        if not geom.is_valid or geom.is_empty:
            continue
        p = swan.project(geom)
        shapes.append((pid, p))
        if (
            not re.fullmatch(r"[0-9]{17}", pid or "")
            or ids[pid] != 1
            or p.geom_type != "Polygon"
            or not area.contains(geom.centroid)
            or not sh.box(*ds.bounds).contains(p.buffer(1050))
        ):
            continue
        stats["screened"] += 1
        if len(tribal.query(p, predicate="intersects")):
            stats["tribal"] += 1
            continue
        if any(not p.touches(public.geometries[j]) for j in public.query(p, predicate="intersects")):
            stats["public"] += 1
            continue
        stats["private"] += 1
        w = geometry_window(ds, [p])
        inside = geometry_mask([p], z[w.toslices()].shape, ds.window_transform(w), invert=True)
        if (z[w.toslices()][inside] >= fit["floor_m"]).any():
            stats["above_floor"] += 1
        if not (inside & mask[w.toslices()]).any():
            continue
        stats["in_mask"] += 1
        names[pid] = next(k for k, v in counties.items() if v.covers(p.centroid))
        lots[pid] = p
    return lots, names, shapes, z


def measure(ds, p, group, name, county, road, public, usfs, drop):
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    t = west.terrain(ds, p, lat, lon)
    t["drop"] = drop
    nearby = sorted(
        us.floor(lat, lon)["stations"], key=lambda s: us.sl.distance((lat, lon), us.inventory()[s["id"]][2])
    )
    st = next(s for s in nearby if us.storm(s["id"])["snwd"]["interval"])
    pid = "+".join(group)
    row = dict(
        deck="west-us",
        zone=name,
        area=county + ", MT",
        parcel=pid,
        snowrecon_id="MT-" + hashlib.sha256((county + ":" + pid).encode()).hexdigest()[:16].upper(),
        lat=lat,
        lon=lon,
        m2=p.area,
        road_m=road,
        public_adjacent=bool(len(public.query(p, predicate="dwithin", distance=50))),
        usfs_adjacent=bool(len(usfs.query(p, predicate="dwithin", distance=50))),
        station=st["ghcn_id"],
        pilot_storm_days=us.storm(st["id"])["snwd"]["interval"],
        **t,
    )
    west.rank(row)  # us.apply -> us.evaluate, using the active shared model
    row.update(tier=row["calibration"]["tier"], binding_gate=row["calibration"]["binding_gate"])
    return row


def previous():
    rows = json.loads((swan.OUT / "index.json").read_bytes())["rows"]
    passed = [r for r in rows if r["passed"]]
    if len(passed) != 6:
        raise ValueError("Check previous Big Belt pass inventory")
    return {r["parcel"]: swan.project(r["geometry"]) for r in passed}


def prior_ids(old):
    return {pid for key in old for pid in key.split("+")}


def screen(name, area, public, usfs, old):
    features = parcels(name)
    if prior_ids(old).intersection(f["properties"]["PARCELID"] for f in features):
        raise ValueError("Review an intersecting #192 pass before screening")
    roads = sh.STRtree(
        [
            g
            for code in COUNTIES
            for a, g in tiger(f"tl_2025_{code}_roads.zip", area)
            if a["MTFCC"] in ("S1100", "S1200", "S1400")
        ]
    )
    if not len(roads):
        raise ValueError("No roads")
    stats = Counter(
        dict.fromkeys(
            (
                "screened",
                "private",
                "public",
                "tribal",
                "above_floor",
                "in_mask",
                "assemblies",
                "routed",
                *swan.TIERS,
            ),
            0,
        )
    )
    stats["records"] = len(features)
    cards = []
    rejected = None
    with rasterio.open(mt.grid(name, WINDOWS[name])) as ds:
        lots, names, shapes, z = inventory(area, ds, features, public, stats, us.floor(*WINDOWS[name]))
        print(name, stats, flush=True)
        for group in mt.assemblies(lots):
            if len(group) > 3:
                continue
            stats["singles" if len(group) == 1 else "assemblies"] += 1
            p = sh.union_all([lots[k] for k in group])
            if p.geom_type != "Polygon" or not p.is_valid:
                stats["invalid"] += 1
                continue
            road = p.distance(roads.geometries[roads.nearest(p)])
            if road > us.CFG["road_limit_m"]:
                stats["road_reject"] += 1
                continue
            w = geometry_window(ds, [p])
            tile = z[w.toslices()]
            samples = tile[geometry_mask([p], tile.shape, ds.window_transform(w), invert=True)]
            drop = float(samples.max()) - float(samples.min())
            if drop < us.screening_relief_m():
                stats["relief_reject"] += 1
                continue
            stats["routed"] += 1
            county = ", ".join(sorted({names[k] for k in group}))
            row = measure(ds, p, group, name, county, road, public, usfs, drop)
            row["also_in"] = [k for k, g in old.items() if p.distance(g) <= 1]
            stats[row["tier"]] += 1
            if row["tier"] == "fail":
                stats["bind_" + row["binding_gate"]] += 1
                if rejected and row["score"] <= rejected["score"]:
                    continue
                rejected = row
            else:
                cards.append(row)
            row.update(
                geometry=transform(mt.inverse, p).__geo_interface__,
                neighbors=swan.neighbors(shapes, group, p),
            )
    if rejected:
        cards.append(rejected)
    print(name, stats, flush=True)
    return stats, cards


def build():
    prepare()
    public, usfs = public_land()
    old = previous()
    windows = {}
    rows = []
    totals = Counter()
    for name, area in footprints().items():
        stats, group = screen(name, area, public, usfs, old)
        windows[name] = stats
        totals.update(stats)
        rows.extend(group)
    rows.sort(key=lambda r: (swan.TIERS.index(r["tier"]), -r["score"], r["parcel"]))
    sites = swan.pass_sites(rows)
    summary = dict(screened=totals["screened"], passes=totals["pass"], distinct_pass_sites=len(sites))
    mt.save(
        OUT / "index.json",
        dict(rows=rows, routed=totals["routed"], floor_rejects=totals["bind_floor"], **summary),
    )
    mt.save(
        OUT / "report.json",
        dict(
            fits=fits(),
            windows=windows,
            totals=totals,
            sites=sites,
            tiers={k: totals[k] for k in swan.TIERS},
            **summary,
        ),
    )
    print(totals, sites)


def check_geometry(rows):
    old = previous()
    areas = footprints()
    seen = set()
    for row in rows:
        p = swan.project(row["geometry"])
        lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
        if (
            p.geom_type != "Polygon"
            or not sh.geometry.shape(row["geometry"]).is_valid
            or not sh.geometry.shape(row["neighbors"]).is_valid
            or abs(p.area - row["m2"]) > 0.01
            or abs(lat - row["lat"]) > 1e-8
            or abs(lon - row["lon"]) > 1e-8
            or prior_ids(old).intersection(row["parcel"].split("+"))
            or row["parcel"] in seen
            or row["zone"] not in areas
            or not areas[row["zone"]].covers(sh.Point(lon, lat))
            or row["also_in"] != [k for k, g in old.items() if p.distance(g) <= 1]
        ):
            raise ValueError("Invalid Big Belt seam outline or cross-reference")
        seen.add(row["parcel"])
    print("Checked Big Belt seam outlines", len(seen))


if __name__ == "__main__":
    {"fits": publish_fits, "build": build}[sys.argv[1]]()
