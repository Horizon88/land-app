"""Montana backup: query only above-floor cells remaining after mapped public and tribal exclusions."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import math
import re
import time
import zlib

from affine import Affine
import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, shapes
from rasterio.merge import merge
import requests
import shapely as sh
from shapely.ops import transform

import snowrecon_clearwater as c
from snowrecon_clearwater import OUT, CACHE, belt, mt, swan, us

MASKS = OUT / "masks"
WORK = CACHE / "montana"
GRID = [(round(44.4 + i * 0.32, 2), round(-116 + j * 0.40, 2)) for i in range(15) for j in range(17)]


def state():
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        return sh.union_all([sh.geometry.shape(f.geometry) for f in src if f.properties["STATEFP"] == "30"])


def fit_grid():
    land = state()
    sh.prepare(land)
    rows = []
    for i, (lat, lon) in enumerate(GRID):
        f = us.floor(lat, lon)
        rows.append(
            dict(
                cell=i,
                lat=lat,
                lon=lon,
                inside=bool(land.contains(sh.Point(lon, lat))),
                **{k: f[k] for k in ("n", "r2", "floor_m", "se_m")},
            )
        )
    return rows


def bounds(r):
    a, b = r["lat"], r["lon"]
    return tuple(round(x, 5) for x in (b - 0.20, a - 0.16, b + 0.20, a + 0.16))


def sources(r):
    x, y, X, Y = bounds(r)

    return [
        f"n{j+1}w{-i}" for i in range(math.floor(x), math.ceil(X)) for j in range(math.floor(y), math.ceil(Y))
    ]


def raster(geoms, shape, grid):
    return geometry_mask(geoms, shape, grid, invert=True) if len(geoms) else np.zeros(shape, bool)


def masks():
    rows = fit_grid()
    mt.save(OUT / "mt-fits.json", dict(rows=rows))
    land = state()
    MASKS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    mt.fetch((belt.CACHE / "mt.zip", belt.PAD_URL))
    if us.file_digest(belt.CACHE / "mt.zip") != belt.PAD_SHA:
        raise ValueError("MT PAD-US checksum")
    # Read class only, in the full study extent.
    meta, _, geometry, fields = belt.read(
        f"/vsizip/{belt.CACHE}/mt.zip/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Own_Type"],
    )
    project = belt.Transformer.from_crs(meta["crs"], 4326, always_xy=True).transform
    public = sh.STRtree(
        [transform(project, sh.from_wkb(g)) for g, kind in zip(geometry, fields[0]) if kind != "PVT"]
    )
    with fiona.open("zip://" + str(mt.CACHE / swan.TRIBES)) as src:
        tribal = sh.STRtree([sh.geometry.shape(f.geometry) for f in src.filter(bbox=land.bounds)])
    for r in rows:
        if not r["inside"] or r["floor_m"] is None:
            continue
        key = str(r["cell"])
        files = [mt.CACHE / "dem" / f"USGS_13_{t}.tif" for t in sources(r)]
        for tile, path in zip(sources(r), files):
            mt.fetch((path, mt.AWS + tile + "/" + path.name))
        b = bounds(r)
        arr, grid = merge(files, bounds=b)
        z = arr[0]
        cell = sh.box(*b)
        mask = (z >= r["floor_m"] + us.CFG["minimum_vertical_m"]) & raster(
            [land.intersection(cell)], z.shape, grid
        )
        path = MASKS / f"{key}.bin"
        path.write_bytes(zlib.compress(np.packbits(mask).tobytes(), 9))
        # Keep a border for private fragments crossing a public edge.
        from scipy.ndimage import binary_erosion

        blocked = np.zeros(z.shape, bool)
        if mask.any():
            for tree in (public, tribal):
                ids = tree.query(cell)
                blocked |= raster(tree.geometries[ids], z.shape, grid)
        candidate = mask & ~binary_erosion(blocked, iterations=2)
        # A different fit or raster invalidates cached parcel intersections.
        old = WORK / (key + ".npz")
        if not old.exists() or not np.array_equal(np.load(old)["candidate"], candidate):
            (WORK / f"dnrc-{key}.json").unlink(missing_ok=True)
            np.savez_compressed(old, candidate=candidate)
        info = dict(
            cell=r["cell"],
            shape=list(z.shape),
            affine=list(grid)[:6],
            high=int(mask.sum()),
            query_cells=int(candidate.sum()),
            sha256=us.file_digest(path),
        )
        mt.save(WORK / (key + ".json"), info)
        print(key, info["high"], info["query_cells"], flush=True)


FIELDS = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"


def query(params):
    for attempt in range(4):
        try:
            response = requests.post(swan.DNRC + "/query", data=params, timeout=120)
            response.raise_for_status()
            j = response.json()
            if "error" in j:
                raise ValueError("DNRC query error " + str(j["error"]["code"]))
            return j
        except (requests.RequestException, ValueError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def batches(a, grid):
    if not a.any():
        return
    rings = []
    for g, _ in shapes(a.astype("uint8"), mask=a, transform=grid):
        for p in sh.get_parts(sh.make_valid(sh.geometry.shape(g))):
            if p.geom_type != "Polygon":
                continue
            q = sh.geometry.polygon.orient(p, -1)
            rings.extend(
                [[[round(x, 9), round(y, 9)] for x, y in ring.coords] for ring in (q.exterior, *q.interiors)]
            )
    if sum(map(len, rings)) > 18000:
        axis = np.argmax(a.shape)
        cut = a.shape[axis] // 2
        left, right = np.split(a, [cut], axis=axis)
        yield from batches(left, grid)
        yield from batches(right, grid * Affine.translation(cut if axis == 1 else 0, cut if axis == 0 else 0))
    else:
        yield json.dumps(dict(rings=rings), separators=(",", ":"))


def acquire(path):
    info = json.loads(path.read_bytes())
    dest = WORK / f"dnrc-{path.stem}.json"
    if dest.exists():
        return
    a = np.load(path.with_suffix(".npz"))["candidate"]
    items = {}
    counts = []
    for geom in batches(a, Affine(*info["affine"])):
        params = dict(geometryType="esriGeometryPolygon", geometry=geom, inSR=4326, outSR=4326, where="1=1")
        n = query(dict(params, f="json", returnCountOnly="true"))["count"]
        ids = sorted(query(dict(params, f="json", returnIdsOnly="true"))["objectIds"] or [])
        if len(ids) != n:
            raise ValueError((path.stem, n, len(ids)))
        rows = []
        for offset in range(0, n, 500):
            page = query(
                dict(
                    objectIds=",".join(map(str, ids[offset : offset + 500])),
                    outSR=4326,
                    f="geojson",
                    outFields=FIELDS,
                    geometryPrecision=8,
                )
            )
            for f in page["features"]:
                if set(f["properties"]) != set(FIELDS.split(",")):
                    raise ValueError("Unexpected DNRC fields")
                rows.append(dict(properties=f["properties"], geometry=f["geometry"]))
        if len(rows) != n:
            raise ValueError((path.stem, n, len(rows)))
        counts.append(n)
        for f in rows:
            items[json.dumps(f, sort_keys=True)] = f
    mt.save(dest, dict(counts=counts, features=list(items.values())))
    print(path.stem, len(counts), len(items), flush=True)


def fetch():
    with ThreadPoolExecutor(3) as pool:
        cells = json.loads((OUT / "mt-fits.json").read_bytes())["rows"]
        jobs = [
            pool.submit(acquire, WORK / f"{r['cell']}.json")
            for r in cells
            if r["inside"] and r["floor_m"] is not None
        ]
        for job in jobs:
            job.result()


DECKS = [
    "swmt/index",
    "garnet/index",
    "swan-bigbelt/index",
    "bigbelt-seam/index",
    "wave2/plots",
    "panhandle/index",
    "colorado/montana-index",
    "../snowrecon_inholdings",
    "../bitterroot/index",
]


def existing():
    old = set()
    for deck in DECKS:
        for r in json.loads((OUT.parent / (deck + ".json")).read_bytes())["rows"]:
            old.update(re.findall(r"[0-9]{17}", r.get("parcel", "")))
            old.update(r.get("ids", []))
    return old


def fee():
    meta, _, geometry, fields = belt.read(
        f"/vsizip/{belt.CACHE}/mt.zip/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Own_Type", "Mang_Name"],
    )
    return c.fee_trees(meta, geometry, fields)


@contextmanager
def terrain(area):
    b = area.bounds
    files = []
    for k in mt.tiles(b):
        path = mt.CACHE / "dem" / f"USGS_13_{k}.tif"
        mt.fetch((path, mt.AWS + k + "/" + path.name))
        files.append(path)
    a, t = merge(files, bounds=area.buffer(0.022).bounds)
    z, dst = mt.reproject(
        a[0],
        src_transform=t,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=mt.CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=mt.Resampling.bilinear,
    )
    with rasterio.MemoryFile() as mem:
        with mem.open(
            driver="GTiff",
            height=z.shape[-2],
            width=z.shape[-1],
            count=1,
            dtype="float32",
            crs=mt.CRS,
            transform=dst,
            nodata=np.nan,
        ) as ds:
            ds.write(z.squeeze(), 1)
        with mem.open() as ds:
            yield ds, [p.name for p in files]


def screen():
    old = existing()
    public, usfs = fee()
    area = sh.box(-116.4, 44, -109, 49.2)
    counties = [
        (a["GEOID"], a["NAME"], p)
        for a, p in belt.tiger("tl_2025_us_county.zip", area)
        if a["STATEFP"] == "30"
    ]
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, area)])
    records = defaultdict(dict)
    cells = json.loads((OUT / "mt-fits.json").read_bytes())["rows"]
    for path in sorted(
        WORK / f"dnrc-{r['cell']}.json" for r in cells if r["inside"] and r["floor_m"] is not None
    ):
        for f in json.loads(path.read_bytes())["features"]:
            if set(f) != {"geometry", "properties"} or set(f["properties"]) != set(FIELDS.split(",")):
                raise ValueError("Unexpected cached DNRC fields")
            pid = f["properties"]["PARCELID"]
            if re.fullmatch("[0-9]{17}", pid or ""):
                records[pid].setdefault(json.dumps(f, sort_keys=True), (path.stem, f))
    stats = c.counts()
    stats.update(records=len(records), prior=len(old & records.keys()), new_ids=len(records.keys() - old))
    groups = defaultdict(dict)
    names = {}
    shapes = []
    for pid, parts in sorted(records.items()):
        if pid in old or len(parts) != 1:
            continue
        key, f = next(iter(parts.values()))
        if not f["geometry"]:
            continue
        g = sh.geometry.shape(f["geometry"])
        if g.geom_type != "Polygon" or g.is_empty or not g.is_valid:
            continue
        p = swan.project(g)
        shapes.append((pid, p))
        county = next((name for _, name, h in counties if h.covers(p.centroid)), None)
        if not county:
            continue
        stats["screened"] += 1
        kind = f["properties"]["PropType"]
        if kind == "Tribal Property" or len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif any(not p.touches(public.geometries[i]) for i in public.query(p, predicate="intersects")):
            stats["public"] += 1
        elif kind in (
            "Exempt Property",
            "Partial Exempt Property",
            "Non-Valued Property",
            "Non-Valued with Specials",
            None,
        ):
            stats["ambiguous"] += 1
        else:
            groups[key][pid] = p
            names[pid] = county
            stats["private"] += 1
    stats["in_mask"] = stats["private"]
    print(stats, flush=True)
    rows = []
    tiles = set()
    for key, lots in groups.items():
        box = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
        codes = [code for code, _, p in counties if p.intersects(transform(mt.project, box.buffer(0.025)))]
        print(key, len(lots), codes, list(mt.tiles(box.bounds)), flush=True)
        region = transform(mt.project, box.buffer(0.01))
        nearby = [(pid, p) for pid, p in shapes if p.intersects(region)]
        with terrain(box) as (ds, files):
            tiles.update(files)
            rows.extend(
                c.route(ds, lots, names, nearby, c.roads(box, codes), public, usfs, "montana", stats, "MT")
            )
        print(stats, flush=True)
    mt.save(WORK / "screen.json", dict(rows=rows, stats=stats, tiles=sorted(tiles)))
