"""State-configured high-ground sweep. Run fits, masks, fetch, screen, publish in order."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import os
import math
from pathlib import Path
import re
import sys
import time
import zlib

from affine import Affine
import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window, shapes
from rasterio.merge import merge
import requests
import shapely as sh
from shapely.ops import transform

import snowrecon_bigbelt as belt
from snowrecon_bigbelt import mt, swan, us, west
from snowrecon_inputs import stamped
import snowrecon_wy_ranch as ranch

OUT = mt.OUT.parent / "wy-sweep"
PRODUCT = "docs/snowrecon_us/wy-sweep/index.json"


@dataclass(frozen=True)
class State:
    code: str
    state_fips: str
    grid: list
    source: str
    allow_fields: str
    decks_to_dedupe: tuple
    archive: Path
    url: str
    digest: str
    counties: tuple = ()

    @property
    def work(self):
        return mt.CACHE / "clearwater/montana" if self.code == "MT" else mt.CACHE / "parcels" / self.code

    @property
    def folder(self):
        return self.work / "replay" if self.code == "MT" else OUT if self.code == "WY" else OUT / "idaho"

    @property
    def prefix(self):
        return "dnrc" if self.code == "MT" else "parcels"


def grid(y, x, n, m):
    return [(round(y + i * 0.32, 2), round(x + j * 0.40, 2)) for i in range(n) for j in range(m)]


COMMON = ("wave2/plots", "wyoming/screen", "../snowrecon_inholdings")
WY = State(
    "WY",
    "56",
    grid(41, -111, 13, 17),
    ranch.wy.WY,
    "parcelnb,jurisdicti,landgrossa,taxyear",
    COMMON + ("wy-ranch/index",),
    ranch.CACHE / "PADUS4_0_State_WY_GDB.zip",
    ranch.PAD_URL,
    ranch.PAD_HASH,
)
ID = State(
    "ID",
    "16",
    grid(42, -117.2, 16, 17),
    west.PARCELS["ID"][0],
    "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS",
    COMMON + ("bear-river/plots", "panhandle/index", "id-sweep/index"),
    mt.CACHE / "clearwater/id.zip",
    "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__c1%2Fb6%2F23%2Fc1b623d4bbfb5653a3ae1e0968cc5176f6a8e322",
    "955f4e2d388a6869223eddfb9a0dea8a5207a6dc4139be494bd6adaf2495a2ad",
    ("Bear Lake", "Camas", "Oneida", "Teton", "Nez Perce", "Gooding", "Lincoln", "Jerome", "Minidoka", "Ada"),
)
MT = State(
    "MT",
    "30",
    grid(44.4, -116, 15, 17),
    swan.DNRC,
    "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres",
    (
        "swmt/index",
        "garnet/index",
        "swan-bigbelt/index",
        "bigbelt-seam/index",
        "wave2/plots",
        "panhandle/index",
        "colorado/montana-index",
        "../snowrecon_inholdings",
        "../bitterroot/index",
    ),
    belt.CACHE / "mt.zip",
    belt.PAD_URL,
    belt.PAD_SHA,
)
STATES = {s.code: s for s in (WY, ID, MT)}


def state(s):
    """TIGER 2025 study polygon, restricted to selected counties when configured."""
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        return sh.union_all(
            [
                sh.geometry.shape(f.geometry)
                for f in src
                if f.properties["STATEFP"] == s.state_fips
                and (not s.counties or f.properties["NAME"] in s.counties)
            ]
        )


def fit_grid(s):
    land = state(s)
    sh.prepare(land)
    rows = []
    for i, (lat, lon) in enumerate(s.grid):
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
    if s != MT:
        for r in rows:
            r["inside"] = land.intersection(sh.box(*bounds(r))).area > 0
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


def fits(s):
    for file, sub in [(swan.TRIBES, "AIANNH"), ("tl_2025_us_county.zip", "COUNTY")]:
        mt.fetch((mt.CACHE / file, swan.TIGER + sub + "/" + file))
    rows = fit_grid(s)
    mt.save(s.folder / "fits.json", dict(rows=rows))
    print(s.code, len(rows), sum(r["floor_m"] is not None for r in rows), len(selected(s)), flush=True)


def selected(s):
    return [
        r
        for r in json.loads((s.folder / "fits.json").read_bytes())["rows"]
        if r["inside"] and r["floor_m"] is not None
    ]


@lru_cache(maxsize=5)
def tile(k):
    """Use bounded in-memory GeoTIFFs on small scratch volumes."""
    path = mt.CACHE / "dem" / f"USGS_13_{k}.tif"
    url = mt.AWS + k + "/" + path.name
    if not path.exists() and os.environ.get("SWEEP_IN_MEMORY"):
        for i in range(4):
            try:
                with requests.get(url, stream=True, timeout=120) as src:
                    src.raise_for_status()
                    mem = rasterio.MemoryFile()
                    h = hashlib.sha256()
                    for chunk in src.iter_content(1024**2):
                        mem.write(chunk)
                        h.update(chunk)
                    mem.seek(0)
                    print(k, h.hexdigest(), flush=True)
                    return mem.name, h.hexdigest(), mem
            except requests.RequestException:
                if i == 3:
                    raise
    mt.fetch((path, url))
    return str(path), us.file_digest(path), None


def files(keys):
    with ThreadPoolExecutor(3) as pool:
        entries = list(pool.map(tile, keys))
    return entries


def pad(s, columns):
    mt.fetch((s.archive, s.url))
    if us.file_digest(s.archive) != s.digest:
        raise ValueError("PAD-US checksum")
    return belt.read(
        f"/vsizip/{s.archive}/PADUS4_0_State{s.code}.gdb",
        layer=f"PADUS4_0Fee_State_{s.code}",
        columns=columns,
    )


def masks(s):
    if fit_grid(s) != json.loads((s.folder / "fits.json").read_bytes())["rows"]:
        raise ValueError("Refresh fits before masking")
    land = state(s)
    work = s.work
    folder = s.folder / "masks"
    folder.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    meta, _, geometry, fields = pad(s, ["Own_Type"])
    project = belt.Transformer.from_crs(meta["crs"], 4326, always_xy=True).transform
    public = sh.STRtree(
        [transform(project, sh.from_wkb(g)) for g, kind in zip(geometry, fields[0]) if kind != "PVT"]
    )
    with fiona.open("zip://" + str(mt.CACHE / swan.TRIBES)) as src:
        tribal = sh.STRtree([sh.geometry.shape(f.geometry) for f in src.filter(bbox=land.bounds)])

    for r in sorted(selected(s), key=lambda r: (int(r["lat"]), r["lon"], r["lat"])):
        key = str(r["cell"])
        path = folder / f"{key}.bin"
        b = bounds(r)
        keys = sources(r)
        entries = files(keys)
        arr, grid = merge([t[0] for t in entries], bounds=b)
        z = arr[0]
        cell = sh.box(*b)
        mask = (z >= r["floor_m"] + us.CFG["minimum_vertical_m"]) & raster(
            [land.intersection(cell)], z.shape, grid
        )
        # Keep a border for private fragments crossing a public edge.
        from scipy.ndimage import binary_erosion

        blocked = np.zeros(z.shape, bool)
        if mask.any():
            for tree in (public, tribal):
                ids = tree.query(cell)
                blocked |= raster(tree.geometries[ids], z.shape, grid)
        candidate = mask & ~binary_erosion(blocked, iterations=2)

        path.write_bytes(zlib.compress(np.packbits(mask if s.code == "MT" else candidate).tobytes(), 9))
        # A different fit or raster invalidates cached parcel intersections.
        old = work / (key + ".npz")
        if not old.exists() or not np.array_equal(np.load(old)["candidate"], candidate):
            (work / f"{s.prefix}-{key}.json").unlink(missing_ok=True)
            np.savez_compressed(old, candidate=candidate)
        info = dict(
            cell=r["cell"],
            shape=list(z.shape),
            affine=list(grid)[:6],
            high=int(mask.sum()),
            query_cells=int(candidate.sum()),
            sha256=us.file_digest(path),
            dem={k: t[1] for k, t in zip(keys, entries)},
        )
        mt.save(work / (key + ".json"), info)
        print(key, info["high"], info["query_cells"], flush=True)


def query(s, params):
    for attempt in range(4):
        try:
            response = requests.post(s.source + "/query", data=params, timeout=120)
            response.raise_for_status()
            j = response.json()
            if "error" in j:
                raise ValueError("parcel query error " + str(j["error"]["code"]))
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


def acquire(s, path):
    info = json.loads(path.read_bytes())
    dest = s.work / f"{s.prefix}-{path.stem}.json"
    if dest.exists():
        return
    a = np.load(path.with_suffix(".npz"))["candidate"]
    items = {}
    counts = []
    for geom in batches(a, Affine(*info["affine"])):
        params = dict(geometryType="esriGeometryPolygon", geometry=geom, inSR=4326, outSR=4326, where="1=1")
        n = query(s, dict(params, f="json", returnCountOnly="true"))["count"]
        ids = sorted(query(s, dict(params, f="json", returnIdsOnly="true"))["objectIds"] or [])
        if len(ids) != n:
            raise ValueError((path.stem, n, len(ids)))
        rows = []
        for offset in range(0, n, 500):
            page = query(
                s,
                dict(
                    objectIds=",".join(map(str, ids[offset : offset + 500])),
                    outSR=4326,
                    f="geojson",
                    outFields=s.allow_fields,
                    geometryPrecision=8,
                ),
            )
            for f in page["features"]:
                if set(f["properties"]) != set(s.allow_fields.split(",")):
                    raise ValueError("Unexpected parcel fields")
                rows.append(dict(properties=f["properties"], geometry=f["geometry"]))
        if len(rows) != n:
            raise ValueError((path.stem, n, len(rows)))
        counts.append(n)
        for f in rows:
            items[json.dumps(f, sort_keys=True)] = f
    mt.save(dest, dict(counts=counts, features=list(items.values())))
    print(path.stem, len(counts), len(items), flush=True)


def fetch(s):
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(acquire, s, s.work / f"{r['cell']}.json") for r in selected(s)]
        for job in jobs:
            job.result()


def fee_trees(meta, geometry, fields):
    """Keep every non-PVT fee class, with a separate USFS adjacency index."""
    project = belt.Transformer.from_crs(meta["crs"], mt.CRS, always_xy=True).transform
    labels = dict(zip(meta["fields"], fields))
    public, usfs = [], []
    for g, kind, manager in zip(geometry, labels["Own_Type"], labels["Mang_Name"]):
        if kind == "PVT":
            continue
        p = sh.make_valid(transform(project, sh.from_wkb(g)))
        public.extend(sh.get_parts(p))
        if manager == "USFS":
            usfs.extend(sh.get_parts(p))
    if not public:
        raise ValueError("No public polygons")
    return sh.STRtree(public), sh.STRtree(usfs)


def roads(area, codes):
    lines = []
    for code in codes:
        file = f"tl_2025_{code}_roads.zip"
        mt.fetch((mt.CACHE / file, swan.TIGER + "ROADS/" + file))
        lines.extend(g for a, g in belt.tiger(file, area) if a["MTFCC"] in ("S1100", "S1200", "S1400"))
    if not lines:
        raise ValueError("No TIGER roads")
    return sh.STRtree(lines)


def counts():
    return Counter(
        dict.fromkeys(
            (
                "records",
                "screened",
                "private",
                "public",
                "tribal",
                "above_floor",
                "in_mask",
                "singles",
                "assemblies",
                "road_reject",
                "relief_reject",
                "invalid",
                "routed",
                *swan.TIERS,
            ),
            0,
        )
    )


def route(ds, lots, names, shapes, tree, public, usfs, name, stats, state):
    cards = []
    rejected = None
    for group in mt.assemblies(lots):
        if len(group) > 3:
            continue
        stats["singles" if len(group) == 1 else "assemblies"] += 1
        p = sh.union_all([lots[k] for k in group])
        if p.geom_type != "Polygon" or not p.is_valid:
            stats["invalid"] += 1
            continue
        road = p.distance(tree.geometries[tree.nearest(p)])
        if road > us.CFG["road_limit_m"]:
            stats["road_reject"] += 1
            continue
        w = geometry_window(ds, [p])
        tile = ds.read(1, window=w)
        samples = tile[geometry_mask([p], tile.shape, ds.window_transform(w), invert=True)]
        if not samples.size or not np.isfinite(samples).all():
            stats["invalid"] += 1
            continue
        drop = float(samples.max()) - float(samples.min())
        if drop < us.screening_relief_m():
            stats["relief_reject"] += 1
            continue
        stats["routed"] += 1
        county = ", ".join(sorted({names[k] for k in group}))
        row = belt.measure(ds, p, group, name, county, road, public, usfs, drop)
        row.update(
            area=county + ", " + state,
            winter_status="unknown",
            snowrecon_id=("CW-" if state == "MT" else "HG-") + state + "-" + row["parcel"].replace("+", "-"),
        )
        stats[row["tier"]] += 1
        if row["tier"] == "fail":
            stats["bind_" + row["binding_gate"]] += 1
            if rejected and row["score"] <= rejected["score"]:
                continue
            rejected = row
        else:
            cards.append(row)
        row.update(
            geometry=transform(mt.inverse, p).__geo_interface__, neighbors=swan.neighbors(shapes, group, p)
        )
    if rejected:
        cards.append(rejected)
    return cards


def existing(s):
    old = defaultdict(set)
    for deck in s.decks_to_dedupe:
        for r in json.loads((OUT.parent / (deck + ".json")).read_bytes())["rows"]:
            if s.code == "MT":
                ids = re.findall(r"[0-9]{17}", r.get("parcel", "")) + r.get("ids", [])
            elif r["area"].endswith(", " + s.code):
                ids = [pid.strip().replace("-", "") for pid in r["parcel"].split("+")]
            else:
                continue
            for pid in ids:
                old[pid].add(deck.split("/")[0] if not deck.startswith("..") else "west-us")
    return old


def fee(s):
    meta, _, geometry, fields = pad(s, ["Own_Type", "Mang_Name"])
    return fee_trees(meta, geometry, fields)


@contextmanager
def terrain(area, manifest):
    keys = list(mt.tiles(area.bounds))

    # Memory-constrained rebuilds can read ranges of tiles already hashed in the mask stage.
    def load(k):
        if (
            os.environ.get("SWEEP_IN_MEMORY")
            and k in manifest
            and not (mt.CACHE / "dem" / f"USGS_13_{k}.tif").exists()
        ):
            return "/vsicurl/" + mt.AWS + k + f"/USGS_13_{k}.tif", manifest[k], None
        return tile(k)

    entries = [load(k) for k in keys]
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_MULTIRANGE="YES"
    ):
        a, t = merge([e[0] for e in entries], bounds=area.buffer(0.022).bounds)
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
            yield ds, {k: t[1] for k, t in zip(keys, entries)}


def inventory(s, audit):
    """Collapse cross-cell duplicates, retaining conflicting pieces for exclusion."""
    rows = defaultdict(dict)
    # Match the original Montana cache traversal for parcels on cell boundaries.
    for r in sorted(selected(s), key=lambda r: str(r["cell"])):
        key = r["cell"]
        data = json.loads((s.work / f"{s.prefix}-{key}.json").read_bytes())
        if len(data["features"]) > sum(data["counts"]) or len(data["features"]) < max(
            data["counts"], default=0
        ):
            raise ValueError("Cached batch count mismatch")
        if s != MT:
            audit[key].update(features=len(data["features"]), invalid_ids=0, fragmented=0, off_mask=0)
            # Hosted spatial indexes can return features just outside a request.
            # Test their delivered geometry against unsimplified pixel polygons.
            a = np.load(s.work / f"{key}.npz")["candidate"]
            t = Affine(*json.loads((s.work / f"{key}.json").read_bytes())["affine"])
            polygons = sh.STRtree(
                [
                    sh.make_valid(sh.geometry.shape(g))
                    for g, _ in shapes(a.astype("uint8"), mask=a, transform=t)
                ]
            )
        for f in data["features"]:
            if set(f) != {"geometry", "properties"} or set(f["properties"]) != set(s.allow_fields.split(",")):
                raise ValueError("Unexpected cached fields")
            if (
                s != MT
                and f["geometry"]
                and not len(polygons.query(sh.geometry.shape(f["geometry"]), predicate="intersects"))
            ):
                audit[key]["off_mask"] += 1
                continue
            pid = f["properties"][s.allow_fields.split(",")[0]]
            pattern = {"MT": "[0-9]{17}", "WY": "[0-9]{14}", "ID": "[A-Z0-9.-]{5,24}"}[s.code]
            if re.fullmatch(pattern, pid or ""):
                rows[pid].setdefault(json.dumps(f, sort_keys=True), (key, f))
            elif s != MT:
                audit[key]["invalid_ids"] += 1
    return rows


def screen(s):
    old = existing(s)
    land = state(s)
    area = sh.box(-116.4, 44, -109, 49.2) if s == MT else land.envelope
    counties = [
        (a["GEOID"], a["NAME"], p)
        for a, p in belt.tiger("tl_2025_us_county.zip", area)
        if a["STATEFP"] == s.state_fips
    ]
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, area)])
    audit = {r["cell"]: counts() for r in selected(s)}
    records = inventory(s, audit)
    public, usfs = fee(s)
    groups = defaultdict(dict)
    names = {}
    shapes = []
    prior = {}
    for pid, parts in sorted(records.items()):
        key, f = next(iter(parts.values()))
        stats = audit[key]
        stats["records"] += 1
        refs = old.get(pid, set())
        if s == WY:
            refs = refs | old.get(pid[:12], set())
        if refs:
            stats["prior"] += 1
            prior[pid] = sorted(refs)
            continue
        stats["new_ids"] += 1
        if len(parts) != 1:
            if s != MT:
                stats["fragmented"] += 1
            continue
        if not f["geometry"]:
            continue
        g = sh.geometry.shape(f["geometry"])
        if g.geom_type != "Polygon" or g.is_empty or not g.is_valid:
            if s != MT and g.geom_type == "MultiPolygon":
                stats["fragmented"] += 1
            continue
        p = swan.project(g)
        shapes.append((pid, p))
        county = next((name for _, name, h in counties if h.covers(p.centroid)), None)
        if not county or (s.counties and county not in s.counties):
            continue
        stats["screened"] += 1
        attrs = f["properties"]
        kind = attrs.get("PropType")
        if kind == "Tribal Property" or len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif any(not p.touches(public.geometries[i]) for i in public.query(p, predicate="intersects")):
            stats["public"] += 1
        elif (
            (
                s == MT
                and kind
                in (
                    "Exempt Property",
                    "Partial Exempt Property",
                    "Non-Valued Property",
                    "Non-Valued with Specials",
                    None,
                )
            )
            or (s == ID and (attrs["PUBLIC_STD"] or attrs["County"] != county))
            or (s == WY and (attrs["jurisdicti"] or "").upper() != county.upper())
        ):
            stats["ambiguous"] += 1
        else:
            groups[key][pid] = p
            names[pid] = county
            stats["private"] += 1
            stats["in_mask"] += 1
    rows = []
    hashes = {}
    manifest = {
        k: v
        for cell in audit
        for k, v in json.loads((s.work / f"{cell}.json").read_bytes()).get("dem", {}).items()
    }
    print(s.code, len(records), len(prior), sum(map(len, groups.values())), flush=True)
    for key, lots in groups.items():
        stats = audit[key]
        box = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
        region = transform(mt.project, box.buffer(0.025))
        codes = [code for code, _, p in counties if p.intersects(region)]
        region = transform(mt.project, box.buffer(0.01))
        nearby = [(pid, p) for pid, p in shapes if p.intersects(region)]
        with terrain(box, manifest) as (ds, digests):
            hashes.update(digests)
            cards = route(
                ds,
                lots,
                names,
                nearby,
                roads(box, codes),
                public,
                usfs,
                "montana" if s == MT else f"{s.code}-{key}",
                stats,
                s.code,
            )
            rows.extend(cards)
        print(key, stats, flush=True)
    result = dict(rows=rows, audit=audit, dem=hashes, also_in=prior)
    mt.save(s.folder / "screen.json" if s == MT else s.work / "screen.json", result)
    return result


def summary(stats, rows):
    stats = Counter(stats)
    stats.pop("above_floor", None)
    for k in ("prior", "new_ids", "ambiguous"):
        stats.setdefault(k, 0)
    stats.update({"binding_" + k[5:]: v for k, v in stats.items() if k.startswith("bind_")})
    for r in rows:
        if r["tier"] not in {"pass", "fail"}:
            stats["binding_" + r["binding_gate"]] += 1
    return dict(stats, passes=stats["pass"], distinct_pass_sites=len(swan.pass_sites(rows)))


def report(s):
    raw = json.loads(((s.folder if s == MT else s.work) / "screen.json").read_bytes())
    if s == ID:
        # Recheck a cached screen against later publications without remodelling
        # its terrain. Only previously rejected examples may be retired this way.
        old = existing(s)
        records = inventory(s, {r["cell"]: counts() for r in selected(s)})
        overlap = (records.keys() & old.keys()) - raw["also_in"].keys()
        if overlap:
            rejected = {pid for row in raw["rows"] if row["tier"] == "fail"
                        for pid in row["parcel"].split("+")}
            if not overlap <= rejected:
                raise ValueError("Idaho inventory changed, rebuild the screen")
            for pid in sorted(overlap):
                cell, _ = next(iter(records[pid].values()))
                stats = raw["audit"][str(cell)]
                stats["new_ids"] -= 1
                stats["prior"] = stats.get("prior", 0) + 1
                stats["prior_after_screen"] = stats.get("prior_after_screen", 0) + 1
                raw["also_in"][pid] = sorted(old[pid])
            raw["rows"] = [r for r in raw["rows"] if not overlap.intersection(r["parcel"].split("+"))]
    rows = raw["rows"]
    fits = json.loads((s.folder / "fits.json").read_bytes())["rows"]
    cells = []
    dem = raw["dem"]
    totals = Counter()
    for r in fits:
        if not r["inside"] or r["floor_m"] is None:
            continue
        k = r["cell"]
        stats = raw["audit"][str(k)]
        totals.update(stats)
        if s == MT:
            continue
        mask = json.loads((s.work / f"{k}.json").read_bytes())
        for tilekey, sha in mask.pop("dem").items():
            if dem.setdefault(tilekey, sha) != sha:
                raise ValueError("Terrain input changed")
        group = [row for row in rows if row["zone"] == f"{s.code}-{k}"]
        cells.append(dict(mask, **summary(stats, group)))
    results = summary(totals, rows)
    if s == MT:
        return results, swan.pass_sites(rows)
    mt.save(
        s.folder / "report.json",
        dict(
            cells=cells,
            totals=results,
            sites=swan.pass_sites(rows),
            unverified_cells=[r["cell"] for r in fits if r["floor_m"] is None],
            outside_cells=[r["cell"] for r in fits if not r["inside"]],
            also_in=raw["also_in"],
            dem=dict(sorted(dem.items())),
            pad=s.digest,
        ),
    )
    return results, rows


def publish():
    totals = Counter()
    rows = []
    for s in (WY, ID):
        stats, cards = report(s)
        print(s.code, stats)
        totals.update(stats)
        rows.extend(cards)
    rows.sort(
        key=lambda r: (swan.TIERS.index(r["tier"]), r["zone"].startswith("ID"), -r["score"], r["parcel"])
    )
    check_geometry(rows)
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, sh.box(-118, 40, -104, 47.5))])
    if any(len(tribes.query(swan.project(r["geometry"]), predicate="intersects")) for r in rows):
        raise ValueError("Tribal intersection")
    mt.save(
        OUT / "index.json",
        stamped(
            PRODUCT,
            dict(
                rows=rows,
                screened=totals["screened"],
                passes=totals["passes"],
                distinct_pass_sites=totals["distinct_pass_sites"],
                routed=totals["routed"],
                tiers={k: totals[k] for k in swan.TIERS},
            ),
        ),
    )


def check_geometry(rows):
    seen = set()
    for r in rows:
        g = sh.geometry.shape(r["geometry"])
        p = swan.project(g)
        lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
        if (
            g.geom_type != "Polygon"
            or not g.is_valid
            or not sh.geometry.shape(r["neighbors"]).is_valid
            or abs(p.area - r["m2"]) > 0.01
            or abs(lat - r["lat"]) > 1e-8
            or abs(lon - r["lon"]) > 1e-8
            or r["snowrecon_id"] in seen
        ):
            raise ValueError("Invalid sweep geometry")
        seen.add(r["snowrecon_id"])
    print("Checked high-ground sweep outlines", len(rows))


def check_privacy(folder, check_us_metrics):
    """Validate each public field, the packed masks and the shared gate decisions."""
    from snowrecon_inputs import payload

    def require(condition):
        if not condition:
            raise ValueError("Invalid public sweep data")

    def read(path):
        raw = path.read_text()
        require(
            not re.search(
                "ownername|mailaddres|mailcity|mailstate|mailzipcod|locationad|legal|actualvalu|assessedva|DEFAULTTAX",
                raw,
                re.I,
            )
        )
        return json.loads(raw)

    def numeric(v):
        return v is None or isinstance(v, (float, int)) and math.isfinite(v)

    data = payload(PRODUCT, read(folder / "index.json"))
    require(set(data) == {"rows", "passes", "screened", "routed", "distinct_pass_sites", "tiers"})
    tiers = Counter()
    screened = 0
    counties = set(ID.counties) | set(
        (
            "Albany|Big Horn|Campbell|Carbon|Converse|Crook|Fremont|Goshen|Hot Springs|Johnson|Laramie|Lincoln|Natrona|Niobrara|Park|Platte|Sheridan|Sublette|Sweetwater|Teton|Uinta|Washakie|Weston"
        ).split("|")
    )
    keys = (
        set(
            """deck zone area parcel snowrecon_id lat lon m2 road_m public_adjacent usfs_adjacent station pilot_storm_days
        view_rays low high drop intermediate return_15_25_m steep_sustained steep_max_run_m lift calibration cat tracked
        gates passed floor_verdict floor_stations vert_above_snowline_m pilot_capacity_days score tier binding_gate
        wilderness scenic roadless geometry neighbors coordinates type feasible km round_trip_m_per_km
        vert_above_floor_m ski_ac_above_floor ski_share models gross_models commercial_cat private_tracked tbar
        ac_per_day days_without_refill floor road steep transport capacity vertical value threshold margin ski_ac
        shortfall gate n r2 floor_m se_m basis winter_status""".split()
        )
        | set(swan.TIERS)
    )
    labels = set(
        "D_star west-us Polygon MultiLineString floor road steep intermediate transport capacity vertical unknown".split()
    ) | set(swan.TIERS)
    labels.update(r["zone"] for r in data["rows"] if re.fullmatch(r"(WY|ID)-[0-9]{1,3}", r["zone"]))

    def visit(item):
        if isinstance(item, dict):
            require(set(item) <= keys)
            for v in item.values():
                visit(v)
        elif isinstance(item, list):
            for v in item:
                visit(v)
        elif isinstance(item, str):
            require(item in labels or re.fullmatch("USS[0-9A-Z]{8}", item))
        else:
            require(numeric(item))

    for s in (WY, ID):
        base = folder if s == WY else folder / "idaho"
        extra = {"README.md", "index.json", "idaho", "deck.js", "rescreen.json", "rescreen"} if s == WY else set()
        if s == WY:
            require({p.name for p in (base / "rescreen").iterdir()} == {"report.json"})
        require({p.name for p in base.iterdir()} == extra | {"masks", "fits.json", "report.json"})
        fits = read(base / "fits.json")
        require(set(fits) == {"rows"} and [(r["lat"], r["lon"]) for r in fits["rows"]] == s.grid)
        for i, r in enumerate(fits["rows"]):
            require(
                set(r) == set("cell lat lon inside n r2 floor_m se_m".split())
                and r["cell"] == i
                and all(map(numeric, r.values()))
            )
        report = read(base / "report.json")
        require(
            set(report) == set("cells totals sites unverified_cells outside_cells also_in dem pad".split())
        )
        require(
            report["pad"] == s.digest
            and all(
                re.fullmatch("n4[0-9]w1[01][0-9]", k) and re.fullmatch("[0-9a-f]{64}", v)
                for k, v in report["dem"].items()
            )
        )
        require(report["unverified_cells"] == [r["cell"] for r in fits["rows"] if r["floor_m"] is None])
        require(report["outside_cells"] == [r["cell"] for r in fits["rows"] if not r["inside"]])
        cells = {r["cell"] for r in fits["rows"] if r["inside"] and r["floor_m"] is not None}
        require({p.name for p in (base / "masks").iterdir()} == {f"{k}.bin" for k in cells})
        metrics = set(counts()) | set(
            "ambiguous prior prior_after_screen new_ids passes distinct_pass_sites features invalid_ids fragmented off_mask".split()
        )
        metrics.update(
            prefix + k
            for prefix in ("bind_", "binding_")
            for k in "floor road steep intermediate transport capacity vertical".split()
        )
        total = Counter()
        for row in report["cells"]:
            cells.remove(row["cell"])
            path = base / "masks" / f"{row['cell']}.bin"
            require(
                us.file_digest(path) == row["sha256"]
                and row["shape"] == [3456, 4320]
                and len(row["affine"]) == 6
                and all(map(numeric, row["affine"]))
            )
            require(
                type(row["query_cells"]) == type(row["high"]) == int
                and 0 <= row["high"] <= np.prod(row["shape"])
            )
            raw = zlib.decompress(path.read_bytes())
            require(
                len(raw) * 8 == np.prod(row["shape"])
                and np.unpackbits(np.frombuffer(raw, "uint8")).sum() == row["query_cells"] <= row["high"]
            )
            for k, v in row.items():
                if k in ("sha256", "shape", "affine", "high", "query_cells", "cell"):
                    continue
                require(k in metrics and type(v) == int and v >= 0)
                total[k] += v
        require(not cells and dict(total) == report["totals"])
        screened += total["screened"]
        tiers.update({k: total[k] for k in swan.TIERS})
        cards = [r for r in data["rows"] if r["zone"].startswith(s.code + "-")]
        require(all(r["zone"] in {f"{s.code}-{c['cell']}" for c in report["cells"]} for r in cards))
        require(
            report["sites"] == swan.pass_sites(cards) and total["passes"] == sum(r["passed"] for r in cards)
        )
        pattern = "[0-9]{14}" if s == WY else "[A-Z0-9.-]{5,24}"
        for pid, refs in report["also_in"].items():
            require(
                re.fullmatch(pattern, pid)
                and set(refs) <= {"wave2", "wyoming", "wy-ranch", "west-us", "bear-river", "panhandle", "id-sweep"}
            )
        for r in cards:
            require(r["area"].endswith(", " + s.code) and set(r["area"][:-4].split(", ")) <= counties)
            ids = r["parcel"].split("+")
            require(
                1 <= len(ids) <= 3
                and all(re.fullmatch(pattern, k) and k not in report["also_in"] for k in ids)
            )
            require(
                r["snowrecon_id"] == "HG-" + s.code + "-" + "-".join(ids) and r["winter_status"] == "unknown"
            )
            visit({k: v for k, v in r.items() if k not in ("area", "parcel", "snowrecon_id")})
            check_us_metrics(r)
            measured = dict(
                r["calibration"],
                road_m=r["road_m"],
                steep_sustained=r["steep_sustained"],
                return_15_25_m=r["return_15_25_m"],
                transport=r["cat"]["feasible"],
            )
            if r["drop"] < us.CFG["minimum_vertical_m"]:
                measured["drop"] = r["drop"]
            decision = us.evaluate(measured)
            require(
                r["vert_above_snowline_m"] == measured["vert_above_floor_m"]
                and r["floor_m"] == measured["floor_m"]
            )
            require(
                decision["tier"] == r["tier"] == r["calibration"]["tier"]
                and decision["binding_gate"] == r["binding_gate"]
                and decision["gates"] == r["calibration"]["gates"]
                and decision.get("shortfall") == r["calibration"].get("shortfall")
            )
    require(all(re.fullmatch(r"(WY|ID)-[0-9]{1,3}", r["zone"]) for r in data["rows"]))
    require(
        data["tiers"] == dict(tiers)
        and data["passes"] == tiers["pass"]
        and data["routed"] == sum(tiers.values())
        and data["screened"] == screened
        and data["distinct_pass_sites"] == len(swan.pass_sites(data["rows"]))
    )
    print("Validated sweep fields and masks", len(data["rows"]))


def main(command):
    if command == "publish":
        publish()
        return
    if command == "replay-mt":
        fits(MT)
        if not all((MT.work / f"dnrc-{r['cell']}.json").exists() for r in selected(MT)):
            masks(MT)
            fetch(MT)
        screen(MT)
        result = json.dumps(report(MT), sort_keys=True, separators=(",", ":"))
        print("MT replay SHA-256", hashlib.sha256(result.encode()).hexdigest())
        print(result)
        return
    for s in (WY, ID):
        for stage in (fits, masks, fetch, screen):
            if stage.__name__ == command or command == "build":
                stage(s)
    if command == "build":
        publish()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("fits", "masks", "fetch", "screen", "publish", "build", "replay-mt")
    )
    main(parser.parse_args().command)
