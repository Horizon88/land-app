"""California west slope. Publish Sierra fits before any high-ground search."""

import json
import math
import shutil
import fiona
import shapely as sh
import snowrecon_truckee as t
from snowrecon_truckee import carson, snow, us
import snowrecon_clearwater_mt as sweep
from contextlib import contextmanager
import subprocess
import zlib
import rasterio
import numpy as np
import requests
import time
import re
from affine import Affine
from collections import Counter, defaultdict
from shapely.geometry import shape
from snowrecon_core import to_metres, from_metres
from rasterio.warp import reproject, Resampling
from rasterio.io import MemoryFile
from snowrecon_rich import rank
from snowrecon_inputs import stamped

OUT = t.OUT.parent / "sierra-west"
WORK = sweep.mt.CACHE / "sierra-west"
COUNTIES = {
    "06017": "El Dorado",
    "06005": "Amador",
    "06003": "Alpine",
    "06009": "Calaveras",
    "06109": "Tuolumne",
}
GIB = 2**30


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def land():
    with fiona.open("zip://" + str(sweep.mt.CACHE / "tl_2025_us_county.zip")) as src:
        parts = [sh.geometry.shape(f.geometry) for f in src if f.properties["GEOID"] in COUNTIES]
    assert len(parts) == len(COUNTIES)
    previous = [sh.box(*b) for b in t.WINDOWS.values()] + [sh.box(*b) for _, b in carson.WINDOWS.values()]
    return (
        sh.union_all(parts)
        .difference(sh.union_all(previous))
        .intersection(sh.box(-120.8, 38, -119.8, 39.1))
    )


def fit(lat, lon):
    sites, anchor = t.stations()
    f = carson.floor_for((lat, lon), sites, anchor)
    sample = [m for _, pt, m, _ in sites if m and snow.distance((lat, lon), pt) <= us.CFG["radius_km"]]
    return dict(n=len(sample), r2=snow.fit(sample)["r2"], floor_m=f["floor_m"], se_m=f["se_m"])


def fits():
    clip = land()
    rows = []
    for i in range(4):
        for j in range(3):
            bounds = [
                round(v, 4)
                for v in (
                    -120.8 + 0.4 * j,
                    38 + 0.32 * i,
                    min(-119.8, -120.4 + 0.4 * j),
                    min(39.1, 38.32 + 0.32 * i),
                )
            ]
            area = clip.intersection(sh.box(*bounds))
            if not area.area:
                continue
            w, s, e, n = bounds
            lat, lon = (n + s) / 2, (e + w) / 2
            tiles = [
                f"n{y+1}w{-x}"
                for x in range(math.floor(w), math.ceil(e))
                for y in range(math.floor(s), math.ceil(n))
                if area.intersection(sh.box(x, y, x + 1, y + 1)).area
            ]
            rows.append(dict(cell=3 * i + j, bounds=bounds, lat=lat, lon=lon, tiles=tiles, **fit(lat, lon)))
    save("fits.json", dict(rows=rows))
    good = [r for r in rows if r["floor_m"] is not None]
    tiles = sorted({k for r in good for k in r["tiles"]})
    save(
        "plan.json",
        dict(cells=[r["cell"] for r in good], tiles=tiles, estimated_bytes_per_tile=10812**2 * 4),
    )
    print(len(rows), len(good), tiles)


def guard():
    free = shutil.disk_usage(WORK).free
    used = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    print("disk", free, used, flush=True)
    if free < 5 * GIB or used > 2 * GIB:
        raise RuntimeError("disk guard")
    return dict(free_bytes=free, scratch_bytes=used)


@contextmanager
def source(tile):
    name = "USGS_13_" + tile + ".tif"
    cached = sweep.mt.CACHE / "dem" / name
    path = cached if cached.exists() else WORK / name
    guard()
    try:
        if not path.exists():
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--max-filesize",
                    "600000000",
                    "--retry",
                    "2",
                    "-m",
                    "360",
                    sweep.mt.AWS + tile + "/" + name,
                    "-o",
                    str(path),
                ],
                check=True,
            )
        guard()
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() != 4269 or abs(ds.res[0] - 1 / 10800) > 1e-8:
                raise ValueError("DEM grid")
            yield ds
    finally:
        if path != cached:
            path.unlink(missing_ok=True)


def context(clip):
    fees = list(t.pad("CA", clip.envelope, 4326))
    if not fees:
        raise ValueError("missing public land")
    with fiona.open("zip://" + str(t.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribal = [sh.geometry.shape(f.geometry) for f in src.filter(bbox=clip.bounds)]
    return fees, sh.STRtree([g for _, g in fees]), sh.STRtree(tribal)


def masks():
    WORK.mkdir(parents=True, exist_ok=True)
    start = guard()
    clip = land()
    fees, public, tribes = context(clip)
    rows = json.loads((OUT / "fits.json").read_bytes())["rows"]
    parts = []
    logs = [start]
    folder = OUT / "masks"
    folder.mkdir(exist_ok=True)
    for tile in json.loads((OUT / "plan.json").read_bytes())["tiles"]:
        x, y = -int(tile[4:]), int(tile[1:3]) - 1
        with source(tile) as ds:
            logs.append(guard())
            for r in rows:
                if r["floor_m"] is None or tile not in r["tiles"]:
                    continue
                b = sh.box(*r["bounds"]).intersection(sh.box(x, y, x + 1, y + 1))
                win = ds.window(*b.bounds).round_offsets().round_lengths()
                z = ds.read(1, window=win, masked=True)
                grid = ds.window_transform(win)
                area = clip.intersection(b)
                inside = sweep.raster([area], z.shape, grid)
                if np.any(inside & np.ma.getmaskarray(z)):
                    raise ValueError("DEM gap")
                high = inside & (z.data >= r["floor_m"] + us.CFG["minimum_vertical_m"])
                private = high.copy()
                if high.any():
                    for tree in (public, tribes):
                        geoms = tree.geometries[tree.query(area)]
                        private &= ~sweep.raster(geoms, z.shape, grid)
                key = f"{r['cell']}-{tile}"
                path = folder / (key + ".bin")
                path.write_bytes(zlib.compress(np.packbits(private).tobytes(), 9))
                parts.append(
                    dict(
                        key=key,
                        cell=r["cell"],
                        shape=list(z.shape),
                        affine=list(grid)[:6],
                        high=int(high.sum()),
                        query_cells=int(private.sum()),
                        sha256=us.file_digest(path),
                    )
                )
                print(key, parts[-1]["high"], parts[-1]["query_cells"], flush=True)
                save("mask.json", dict(parts=parts, disk=logs))


FIELDS = "PARCEL_APN,FIPS_CODE,COUNTYNAME"


def query(params):
    for attempt in range(4):
        try:
            r = requests.post(carson.CA + "/query", data=params, timeout=75)
            r.raise_for_status()
            j = r.json()
            if "error" in j:
                raise ValueError(j["error"]["code"])
            return j
        except (requests.RequestException, ValueError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def check_feature(f):
    a = f["properties"]
    if set(a) != set(FIELDS.split(",")):
        raise ValueError("unexpected field")
    code = a["FIPS_CODE"]
    if code not in COUNTIES or a["COUNTYNAME"].title() != COUNTIES[code]:
        raise ValueError("county")
    return dict(properties=a, geometry=f["geometry"])


def acquire(info):
    guard()
    dest = WORK / (info["key"] + ".json")
    if dest.exists() and json.loads(dest.read_bytes())["sha256"] == info["sha256"]:
        return
    path = OUT / "masks" / (info["key"] + ".bin")
    if us.file_digest(path) != info["sha256"]:
        raise ValueError("mask digest")
    bits = np.unpackbits(np.frombuffer(zlib.decompress(path.read_bytes()), dtype=np.uint8))
    a = bits[: math.prod(info["shape"])].reshape(info["shape"]).astype(bool)
    if int(a.sum()) != info["query_cells"]:
        raise ValueError("mask count")
    rows = {}
    counts = []
    for geom in sweep.batches(a, Affine(*info["affine"])):
        params = dict(
            geometryType="esriGeometryPolygon",
            geometry=geom,
            inSR=4326,
            outSR=4326,
            spatialRel="esriSpatialRelIntersects",
            where="FIPS_CODE IN (" + ",".join("'" + k + "'" for k in COUNTIES) + ")",
        )
        n = query(dict(params, f="json", returnCountOnly="true"))["count"]
        ids = sorted(query(dict(params, f="json", returnIdsOnly="true"))["objectIds"] or [])
        if len(set(ids)) != n or len(ids) != n:
            raise ValueError("ID parity")
        counts.append(n)
        print(info["key"], len(counts), n, flush=True)
        for offset in range(0, n, 200):
            page = ids[offset : offset + 200]
            features = query(
                dict(
                    params,
                    objectIds=",".join(map(str, page)),
                    outFields=FIELDS,
                    f="geojson",
                    geometryPrecision=8,
                )
            )["features"]
            if len(features) != len(page):
                raise ValueError("count parity")
            for f in features:
                clean = check_feature(f)
                rows[json.dumps(clean, sort_keys=True)] = clean
    dest.write_text(json.dumps(dict(sha256=info["sha256"], counts=counts, features=list(rows.values()))))


def fetch():
    for info in json.loads((OUT / "mask.json").read_bytes())["parts"]:
        acquire(info)


CRS = 32610


def roads(clip):
    out = []
    for code in COUNTIES:
        name = f"tl_2025_{code}_roads.zip"
        file = WORK / name
        guard()
        sweep.mt.fetch((file, t.TIGER + "ROADS/" + name))
        with fiona.open("zip://" + str(file)) as src:
            for f in src.filter(bbox=clip.bounds):
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                    out.append(to_metres(shape(f.geometry), CRS))
    if not out:
        raise ValueError("missing TIGER roads")
    return sh.STRtree(out)


def inventory(infos):
    clip = land()
    fees, public, tribes = context(clip.buffer(0.05))
    stats = Counter()
    unique = {}
    for info in infos:
        src = json.loads((WORK / (info["key"] + ".json")).read_bytes())
        if src["sha256"] != info["sha256"]:
            raise ValueError("mask")
        stats["records"] += sum(src["counts"])
        for feature in src["features"]:
            check_feature(feature)
            unique[json.dumps(feature, sort_keys=True)] = feature
    stats["screened"] = len(unique)
    stats["duplicates"] = stats["records"] - len(unique)
    lots = {}
    ids = Counter()
    for f in unique.values():
        a = f["properties"]
        pid = a["PARCEL_APN"]
        if not pid or not re.fullmatch(r"[0-9-]{5,18}", pid) or not f["geometry"]:
            stats["invalid"] += 1
            continue
        key = (a["FIPS_CODE"], pid)
        ids[key] += 1
        p = sh.make_valid(shape(f["geometry"]))
        if p.geom_type != "Polygon" or p.is_empty or not clip.covers(p.centroid):
            stats["outside_or_multipart"] += 1
        elif len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif any(p.intersection(fees[i][1]).area > 0 for i in public.query(p)):
            stats["public"] += 1
        else:
            lots[key] = to_metres(p, CRS)
    for k in list(lots):
        if ids[k] != 1:
            del lots[k]
            stats["ambiguous"] += 1
    stats["private"] = len(lots)
    return lots, stats


def groups(lots):
    keys = sorted(lots)
    tree = sh.STRtree([lots[k] for k in keys])
    links = defaultdict(set)
    for i, k in enumerate(keys):
        for j in tree.query(lots[k], predicate="touches"):
            other = keys[j]
            if other[0] == k[0] and lots[k].boundary.intersection(lots[other].boundary).length >= 20:
                links[k].add(other)
    level = {(k,) for k in keys}
    for length in range(1, 6):
        for group in sorted(level):
            yield group
        if length < 5:
            level = {
                tuple(sorted((*group, n)))
                for group in level
                for k in group
                for n in links[k]
                if n not in group
            }


PRODUCT = "docs/snowrecon_us/sierra-west/plots.json"


def measure(ds, group, p, ctx):
    w = sh.box(*from_metres(p.buffer(1200), CRS).bounds)
    if not sh.box(*ds.bounds).covers(w):
        raise ValueError("candidate needs cross-tile DEM")
    win = ds.window(*w.bounds).round_offsets().round_lengths()
    dem, grid = reproject(
        ds.read(1, window=win),
        src_transform=ds.window_transform(win),
        src_crs=ds.crs,
        src_nodata=ds.nodata,
        dst_crs=CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    z = dem.squeeze()
    c = from_metres(p.centroid, CRS)
    local = fit(c.y, c.x)
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff",
            height=z.shape[0],
            width=z.shape[1],
            count=1,
            dtype=z.dtype,
            crs=CRS,
            transform=grid,
            nodata=np.nan,
        ) as dst:
            dst.write(z, 1)
        with mem.open() as dst:
            m = t.measure(dst, p, ctx, fit=local)
    station = carson.floor_for((c.y, c.x), *t.stations())
    code = group[0][0]
    ids = [k[1] for k in group]
    row = dict(
        deck="west-us",
        wave="sierra-west",
        area=COUNTIES[code] + ", CA",
        zone="Sierra West",
        snowrecon_id="SW-" + code + "-" + "--".join(ids),
        parcel=" + ".join(ids),
        station=station["station"],
        pilot_storm_days=station["pilot_storm_days"],
        **m,
    )
    rank(row)
    return row


def screen():
    manifest = json.loads((OUT / "mask.json").read_bytes())
    infos = manifest["parts"]
    rows = json.loads((OUT / "fits.json").read_bytes())["rows"]
    assert {(r["cell"], tile) for r in rows if r["floor_m"] is not None for tile in r["tiles"]} == {
        (i["cell"], i["key"].split("-")[1]) for i in infos
    }
    lots, stats = inventory(infos)
    clip = land().buffer(0.05)
    road = roads(clip)
    fees = list(t.pad("CA", clip, CRS))
    ctx = (fees, sh.STRtree([p for _, p in fees]), None, road)
    candidates = defaultdict(list)
    for group in groups(lots):
        p = sh.union_all([lots[k] for k in group])
        stats["singles" if len(group) == 1 else "assemblies"] += 1
        if p.geom_type != "Polygon":
            stats["invalid"] += 1
            continue
        if p.distance(road.geometries[road.nearest(p)]) > us.CFG["road_limit_m"]:
            stats["road_reject"] += 1
            continue
        c = from_metres(p.centroid, CRS)
        tile = f"n{math.ceil(c.y)}w{math.ceil(-c.x)}"
        candidates[tile].append((group, p))
    evidence = []
    cards = []
    for tile, items in candidates.items():
        with source(tile) as ds:
            manifest["disk"].append(guard())
            for group, p in items:
                v = measure(ds, group, p, ctx)
                stats["routed"] += 1
                stats[v["tier"]] += 1
                if v["binding_gate"]:
                    stats["binding_" + v["binding_gate"]] += 1
                evidence.append(
                    {
                        k: v[k]
                        for k in (
                            "snowrecon_id",
                            "tier",
                            "binding_gate",
                            "drop",
                            "road_m",
                            "floor_m",
                            "vert_above_snowline_m",
                            "return_15_25_m",
                            "active_capacity_days",
                        )
                    }
                )
                print(evidence[-1], flush=True)
                if v["tier"] != "fail":
                    v.update(
                        geometry=from_metres(p, CRS).__geo_interface__,
                        parcels=[from_metres(lots[k], CRS).__geo_interface__ for k in group],
                    )
                    cards.append(v)
    return cards, stats, evidence, manifest["disk"]


def publish(cards, stats, evidence, logs):
    sites = []
    for card in cards:
        if card["tier"] != "pass":
            continue
        members = set(card["parcel"].split(" + "))
        overlapping = [site for site in sites if site.intersection(members)]
        for site in overlapping:
            sites.remove(site)
            members.update(site)
        sites.append(members)
    sites = [sorted(site) for site in sites]
    windows = {}
    for r in json.loads((OUT / "fits.json").read_bytes())["rows"]:
        windows[str(r["cell"])] = dict(
            scanned=r["floor_m"] is not None, high=0, query_cells=0, records=0, batches=[]
        )
    for info in json.loads((OUT / "mask.json").read_bytes())["parts"]:
        w = windows[str(info["cell"])]
        src = json.loads((WORK / (info["key"] + ".json")).read_bytes())
        w["batches"].extend(src["counts"])
        w["records"] += sum(src["counts"])
        for k in ("high", "query_cells"):
            w[k] += info[k]
    tiers = {k: stats.get(k, 0) for k in ("pass", "discretion", "near", "unverified", "fail")}
    stats.update(
        assemblies=stats.get("assemblies", 0),
        passes=tiers["pass"],
        distinct_pass_sites=len(sites),
        tribal=stats.get("tribal", 0),
    )
    assert sum(w["records"] for w in windows.values()) == stats["records"]
    save(
        "report.json",
        dict(
            windows=windows,
            totals=stats,
            tiers=tiers,
            sites=sites,
            screened=stats["screened"],
            passes=tiers["pass"],
            distinct_pass_sites=len(sites),
            prior=[],
            new_ids=[v["snowrecon_id"] for v in cards],
            also_in={},
            evidence=evidence,
            disk=logs,
        ),
    )
    save("plots.json", stamped(PRODUCT, dict(rows=cards)))


if __name__ == "__main__":
    import sys

    fits()
    if sys.argv[1:] == ["build"]:
        WORK.mkdir(parents=True, exist_ok=True)
        guard()
        masks()
        fetch()
        publish(*screen())
