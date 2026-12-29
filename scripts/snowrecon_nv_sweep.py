"""Nevada R0 high ground. Run fits before scan. No statewide DEM downloads."""

from collections import defaultdict
from contextlib import contextmanager
import errno
import json
import shutil
import sys
import zlib
from unittest.mock import patch

import fiona
import numpy as np
import rasterio
import requests
import shapely as sh
from shapely.ops import transform
from scipy.ndimage import binary_erosion

from snowrecon_inputs import stamped
import snowrecon_clearwater_mt as sweep
from snowrecon_clearwater_mt import mt, us, belt, swan, c

PRODUCT = "docs/snowrecon_us/nv-sweep/index.json"
OUT = mt.OUT.parent / "nv-sweep"
WORK = mt.CACHE / "nv-sweep"
GRID = [(round(35 + i * 0.32, 2), round(-120 + j * 0.4, 2)) for i in range(23) for j in range(16)]
FIELDS = "APN,Acres,County,PIN"
SERVICE = "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
IMAGE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
GIB = 2**30
PEAK_BYTES = 0


def state():
    parts = []
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        for f in src:
            if f.properties["STATEFP"] != "32":
                continue
            p = sh.geometry.shape(f.geometry)
            if f.properties["COUNTYFP"] in ("031", "510", "005"):
                p = p.intersection(sh.box(-119.60, 35, -114, 43))
            parts.append(p)
    return sh.union_all(parts)


def fits():
    with patch.multiple(sweep, GRID=GRID, state=state):
        rows = sweep.fit_grid()
    # Retain border cells whose centres fall outside the clip. Mask Nevada pixels only.
    land = state()
    for r in rows:
        r["intersects"] = land.intersection(sh.box(*sweep.bounds(r))).area > 0
    mt.save(OUT / "fits.json", dict(rows=rows))
    cells = [r["cell"] for r in rows if r["intersects"] and r["floor_m"] is not None]
    mt.save(OUT / "plan.json", dict(cells=cells, estimated_dem_bytes_per_cell=4320 * 3456 * 4))
    print(len(rows), cells)


def dem(r):
    b = sweep.bounds(r)
    files = [mt.CACHE / "dem" / f"USGS_13_{k}.tif" for k in sweep.sources(r)]
    if all(p.is_file() for p in files):
        a, grid = sweep.merge(files, bounds=b)
        return a[0], grid, "USGS_13"
    # 1/3 arc second at native 3DEP spacing, under the 8000 x 8000 export limit.
    width, height = 4320, 3456
    grid = rasterio.transform.from_bounds(*b, width, height)
    from concurrent.futures import ThreadPoolExecutor

    def tile(index):
        col, row = index % 4, index // 4
        x, y = col * 1080, row * 864
        fetch_window(x, y, 1080, 864)

    def fetch_window(x, y, w, h):
        left, top = grid * (x, y)
        right, bottom = grid * (x + w, y + h)
        params = dict(
            bbox=",".join(str(round(v, 7)) for v in (left, bottom, right, top)),
            bboxSR=4326,
            imageSR=4326,
            size=f"{w},{h}",
            format="tiff",
            pixelType="F32",
            interpolation="RSP_BilinearInterpolation",
            f="image",
        )
        for attempt in range(2):
            try:
                response = requests.get(IMAGE, params=params, timeout=100)
                response.raise_for_status()
                with rasterio.MemoryFile(response.content) as mem, mem.open() as ds:
                    if ds.shape != (h, w) or not np.allclose(
                        ds.bounds, (left, bottom, right, top), rtol=0, atol=1e-6
                    ):
                        raise ValueError("Unexpected extent")
                    z[y : y + h, x : x + w] = ds.read(1, masked=True).filled(np.nan)
                return
            except (requests.RequestException, rasterio.errors.RasterioIOError):
                if not attempt:
                    continue
                if w <= 540:
                    raise
                # Retry only a failed export at the same resolution and pixel alignment.
                for dx in (0, w // 2):
                    for dy in (0, h // 2):
                        fetch_window(x + dx, y + dy, w // 2, h // 2)

    z = np.empty((height, width), np.float32)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(tile, range(16)))
    if not np.isfinite(z).all():
        raise ValueError("Incomplete elevation")
    return z, grid, "3DEP ImageServer"


def preflight():
    WORK.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(WORK).free
    print("Free GiB", free / GIB, flush=True)
    if free < 5 * GIB:
        raise SystemExit("Fits only below 5 GiB")
    return free


def load(name):
    return json.loads((OUT / name).read_bytes())


def control():
    from pyproj import Transformer
    from rasterio.features import geometry_mask

    rows = json.loads((OUT.parents[1] / "nevada/index.json").read_bytes())["rows"]
    row = next(r for r in rows if r["snowrecon_id"] == "NV-ELKO-7070007-7080091")
    path = mt.CACHE / "truckee" / (row["snowrecon_id"] + "dem")
    with rasterio.open(path) as ds:
        g = transform(
            Transformer.from_crs(4326, ds.crs, always_xy=True).transform, sh.geometry.shape(row["geometry"])
        )
        a = ds.read(1)[geometry_mask([g], ds.shape, ds.transform, invert=True)]
    if abs(a.min() - 1929) > 2 or abs(a.max() - 2946) > 2:
        raise ValueError("Ruby control outside 2 m")
    return dict(
        id=row["snowrecon_id"],
        low=float(a.min()),
        high=float(a.max()),
        sha256=us.file_digest(path),
        source="10 m 3DEP control window from #210",
    )


def exclusions():
    pad = mt.CACHE / "truckee/NV.zip"
    if us.file_digest(pad) != "4b3d3c3226cf4a895011ff4f8a08efba60f0c105bf699940a7d56015d7ea177a":
        raise ValueError("Unexpected Nevada PAD-US archive")
    meta, _, geometry, fields = belt.read(
        f"/vsizip/{pad}/PADUS4_0_StateNV.gdb",
        layer="PADUS4_0Fee_State_NV",
        columns=["Own_Type", "Mang_Name"],
    )
    public, forest = c.fee_trees(meta, geometry, fields)
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, state())])
    return public, forest, tribes


def mask(r, z, grid, land, public, tribes):
    cell = sh.box(*sweep.bounds(r))
    high = (z >= r["floor_m"] + us.CFG["minimum_vertical_m"]) & sweep.raster(
        [land.intersection(cell)], z.shape, grid
    )
    blocked = np.zeros_like(high)
    for tree in (public, tribes):
        for i in tree.query(transform(mt.project, cell)):
            piece = transform(mt.inverse, tree.geometries[i]).intersection(cell)
            if piece.area:
                blocked |= sweep.raster([piece], z.shape, grid)
    candidate = high & ~binary_erosion(blocked, iterations=2)
    path = OUT / "masks" / f"{r['cell']}.bin"
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(zlib.compress(np.packbits(candidate).tobytes(), 9))
    tmp.replace(path)
    return dict(
        high=int(high.sum()),
        query_cells=int(candidate.sum()),
        shape=list(z.shape),
        affine=list(grid)[:6],
        sha256=us.file_digest(path),
    )


def acquire(r, info):
    key = str(r["cell"])
    path = WORK / (key + ".json")
    dest = WORK / ("dnrc-" + key + ".json")
    if not path.exists() or json.loads(path.read_bytes()) != info:
        dest.unlink(missing_ok=True)
    mt.save(path, info)
    raw = zlib.decompress((OUT / "masks" / (key + ".bin")).read_bytes())
    a = (
        np.unpackbits(np.frombuffer(raw, dtype=np.uint8), count=int(np.prod(info["shape"])))
        .reshape(info["shape"])
        .astype(bool)
    )
    tmp = path.with_suffix(".npz")

    def limited_save(target, data):
        size = len(json.dumps(data, separators=(",", ":")).encode()) + 1
        if budget() + size >= 2 * GIB:
            raise SystemExit("Scratch limit")
        save(target, data)
        budget()

    save = mt.save
    try:
        if budget() + a.nbytes + 4096 >= 2 * GIB:
            raise SystemExit("Scratch limit")
        np.savez_compressed(tmp, candidate=a)
        budget()
        with patch.multiple(sweep, WORK=WORK, FIELDS=FIELDS), patch.object(swan, "DNRC", SERVICE):
            with patch.object(mt, "save", limited_save):
                sweep.acquire(path)
        return json.loads(dest.read_bytes())
    finally:
        tmp.unlink(missing_ok=True)


def budget():
    global PEAK_BYTES
    used = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    PEAK_BYTES = max(PEAK_BYTES, used)
    if used >= 2 * GIB:
        raise SystemExit("Scratch limit")
    return used


def verify_mask(path, row, info):
    """Accept packed masks only at their original resolution and geographic extent."""
    h, w = info["shape"]
    grid = sweep.Affine(*info["affine"])
    raw = zlib.decompress(path.read_bytes())
    if (
        info["dem_source"] not in ("USGS_13", "3DEP ImageServer")
        or (h, w) != (3456, 4320)
        or len(raw) != h * w // 8
        or us.file_digest(path) != info["sha256"]
        or not np.allclose(
            rasterio.transform.array_bounds(h, w, grid), sweep.bounds(row), rtol=0, atol=1e-7
        )
        or np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).sum() != info["query_cells"]
        or not 0 <= info["query_cells"] <= info["high"] <= h * w
    ):
        raise ValueError("Invalid Nevada mask")


def scan(cached_only):
    free = preflight()
    budget()
    land = state()
    public, _, tribes = exclusions()
    completed = {}
    rows = load("fits.json")["rows"]
    cells = sorted(load("plan.json")["cells"], key=lambda i: (i != 299, i < 284, i))
    for i in cells:
        r = rows[i]
        if cached_only and not all(
            (mt.CACHE / "dem" / f"USGS_13_{k}.tif").is_file() for k in sweep.sources(r)
        ):
            continue
        print("Requesting", i, flush=True)
        try:
            z, grid, source = dem(r)
        except (requests.RequestException, rasterio.errors.RasterioIOError) as e:
            print("DEM gap", i, type(e).__name__, flush=True)
            continue
        info = dict(dem_source=source, **mask(r, z, grid, land, public, tribes))
        del z
        print("Mask", i, info, flush=True)
        verify_mask(OUT / "masks" / f"{i}.bin", r, info)
        data = acquire(r, info)
        completed[i] = dict(**info, batches=len(data["counts"]), hits=len(data["features"]), peak=budget())
    publish(rows, cells, completed, free, cached_only)


def existing():
    prior = defaultdict(set)
    ruby = {}
    for file in (
        "../nevada/index.json",
        "carson/index.json",
        "snake-schell/plots.json",
        "truckee/plots.json",
    ):
        path = OUT.parent / file
        for row in json.loads(path.read_bytes())["rows"]:
            if row["area"].endswith(", NV"):
                for pid in row["parcel"].split("+"):
                    prior[pid.strip()].add(row["snowrecon_id"])
    ids = {r["snowrecon_id"] for r in us.V2 if r["deck"] == "ruby"}
    for f in json.loads((OUT.parents[1] / "snowrecon_plots.geojson").read_bytes())["features"]:
        if f["properties"]["id"] in ids:
            ruby[f["properties"]["id"]] = sh.geometry.shape(f["geometry"])
    if ids != set(ruby):
        raise ValueError("Ruby inventory incomplete")
    return prior, ruby


def screen(cells, cached_only):
    import re

    prior, ruby = existing()
    records = defaultdict(dict)
    groups = defaultdict(dict)
    cross = defaultdict(set)
    if not cells:
        return [], {}
    public, forest, tribes = exclusions()
    land = state()
    for i, stats in cells.items():
        data = json.loads((WORK / f"dnrc-{i}.json").read_bytes())
        for f in data["features"]:
            if set(f) != {"geometry", "properties"} or set(f["properties"]) != set(FIELDS.split(",")):
                raise ValueError("Parcel schema")
            pid = str(f["properties"]["APN"] or "")
            records[pid].setdefault(json.dumps(f, sort_keys=True), (i, f))
    names = {}
    for pid, parts in records.items():
        i, f = next(iter(parts.values()))
        stats = cells[i]
        stats["records"] += 1
        if not re.fullmatch(r"[0-9A-Z-]{4,20}", pid) or len(parts) != 1 or not f["geometry"]:
            stats["ambiguous"] += 1
            continue
        g = sh.geometry.shape(f["geometry"])
        if g.geom_type != "Polygon" or not g.is_valid or not land.covers(g):
            stats["ambiguous"] += 1
            continue
        old = prior.get(pid, set()) | {k for k, p in ruby.items() if p.intersection(g).area > g.area * 0.01}
        if old:
            cross[pid].update(old)
            stats["prior"] += 1
            continue
        stats["new_ids"] += 1
        stats["screened"] += 1
        p = swan.project(g)
        if len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif any(not p.touches(public.geometries[j]) for j in public.query(p, predicate="intersects")):
            stats["public"] += 1
        else:
            stats["private"] += 1
            stats["in_mask"] += 1
            groups[i][pid] = p
            names[pid] = f["properties"]["County"]
    cards = []
    for i, lots in groups.items():
        area = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
        codes = [a["GEOID"] for a, g in belt.tiger("tl_2025_us_county.zip", area) if a["STATEFP"] == "32"]
        roads = c.roads(area, codes)
        # Obtain only the private parcel footprint plus a sightline buffer.
        with local_terrain(area, cached_only) as ds:
            rows = c.route(
                ds, lots, names, list(lots.items()), roads, public, forest, f"nv-{i}", cells[i], "NV"
            )
        for r in rows:
            r["snowrecon_id"] = "NV-SWEEP-" + r["parcel"].replace("+", "-")
            if r["tier"] != "fail" and r["binding_gate"]:
                cells[i]["bind_" + r["binding_gate"]] += 1
            cards.append(r)
    return cards, {k: sorted(v) for k, v in cross.items()}


@contextmanager
def local_terrain(area, cached_only):
    from rasterio.warp import reproject

    bounds = area.buffer(0.022).bounds
    x, y, X, Y = bounds
    files = [mt.CACHE / "dem" / f"USGS_13_{k}.tif" for k in mt.tiles(bounds)]
    if all(p.exists() for p in files):
        a, grid = sweep.merge(files, bounds=bounds)
        z = a[0]
    else:
        if cached_only:
            raise ValueError("Missing cached terrain for complete parcel")
        w, h = int((X - x) * 10800) + 1, int((Y - y) * 10800) + 1
        if max(w, h) > 8000:
            raise ValueError("Split terrain region before export")
        params = dict(
            bbox=",".join(map(str, bounds)),
            bboxSR=4326,
            imageSR=4326,
            size=f"{w},{h}",
            format="tiff",
            pixelType="F32",
            f="image",
        )
        res = requests.get(IMAGE, params=params, timeout=120)
        res.raise_for_status()
        with rasterio.MemoryFile(res.content) as mem, mem.open() as ds:
            z, grid = ds.read(1, masked=True).filled(np.nan), ds.transform
    arr, dst = reproject(
        z,
        src_transform=grid,
        src_crs=4326,
        dst_crs=mt.CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=mt.Resampling.bilinear,
    )
    with rasterio.MemoryFile() as mem:
        with mem.open(
            driver="GTiff",
            height=arr.shape[-2],
            width=arr.shape[-1],
            count=1,
            dtype="float32",
            crs=mt.CRS,
            transform=dst,
            nodata=np.nan,
        ) as ds:
            ds.write(arr.squeeze(), 1)
        with mem.open() as ds:
            yield ds


def binding(counts, info):
    if not info["high"]:
        return "elevation"
    if not info["query_cells"]:
        return "land_exclusion"
    if not info["hits"]:
        return "no_records"
    if counts["routed"]:
        return "routed"
    if counts["road_reject"] or counts["relief_reject"]:
        return "road" if counts["road_reject"] >= counts["relief_reject"] else "relief"
    if counts["public"] or counts["tribal"]:
        return "land_exclusion"
    if counts["prior"]:
        return "prior"
    return "ambiguous"


def publish(rows, cells, completed, free, cached_only):
    stats = {i: c.counts() for i in completed}
    cards, cross = screen(stats, cached_only)
    cards.sort(key=lambda r: (swan.TIERS.index(r["tier"]), -r["score"]))
    windows = {}
    totals = c.counts()
    totals.update(prior=0, new_ids=0, ambiguous=0)
    gaps, skipped = [], []
    for i in cells:
        counts = stats.get(i, c.counts())
        counts.update(prior=0, new_ids=0, ambiguous=0)
        totals.update(counts)
        if i not in completed:
            (skipped if cached_only else gaps).append(i)
        windows[str(i)] = dict(
            **counts,
            **completed.get(i, dict(dem_source=None)),
            passes=counts["pass"],
            distinct_pass_sites=len(swan.pass_sites([r for r in cards if r["zone"] == f"nv-{i}"])),
            binding_gate=(
                "not_scanned" if i in skipped else "dem_gap" if i in gaps else binding(counts, completed[i])
            ),
            tiles=sweep.sources(rows[i]),
        )
    summary = dict(
        screened=totals["screened"],
        passes=totals["pass"],
        distinct_pass_sites=len(swan.pass_sites(cards)),
        dem_gap=sorted(gaps),
        not_scanned=sorted(skipped),
        scanned=sorted(completed),
    )
    report = dict(
        **summary,
        windows=windows,
        totals=totals,
        tiers={k: totals[k] for k in swan.TIERS},
        sites=swan.pass_sites(cards),
        also_in=cross,
        control=control(),
        cached_only=cached_only,
        unverified_cells=[
            {k: r[k] for k in ("cell", "n", "r2")} for r in rows if r["intersects"] and r["floor_m"] is None
        ],
        peak_scratch_bytes=max([budget(), PEAK_BYTES] + [v["peak"] for v in completed.values()]),
        free_before=free,
        free_after=shutil.disk_usage(WORK).free,
    )
    budget()
    folder = OUT / "masks"
    folder.mkdir(exist_ok=True)
    for old in folder.glob("*.bin"):
        if old.stem.isdigit() and int(old.stem) in cells and int(old.stem) not in completed:
            old.unlink()
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "index.json", stamped(PRODUCT, dict(**summary, rows=cards)))
    print(summary)


def main(args):
    if args == ["fits"]:
        fits()
    elif args in (["scan"], ["scan", "--cached-only"]):
        scan("--cached-only" in args)
    else:
        raise SystemExit("Usage: snowrecon_nv_sweep.py fits | scan [--cached-only]")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            for folder in (WORK, OUT):
                for tmp in folder.glob("*.tmp"):
                    tmp.unlink(missing_ok=True)
        raise
