"""WY terrain-only screening and a read-only US snow ladder decision table."""

from collections import Counter, defaultdict
from pathlib import Path
import json, os, math, sys, subprocess, shutil, hashlib
import threading, functools
import numpy as np
import shapely as sh
from shapely.ops import transform
import rasterio as rio
from rasterio.warp import reproject, Resampling
from rasterio.features import geometry_mask, rasterize, geometry_window
from affine import Affine
from scipy import ndimage
import snowrecon_ak_kenai as ak
import snowrecon_mtid_gaps as gaps
import snowrecon_wy_sweep as wy
from snowrecon_wy_sweep import us, mt, swan
from snowrecon_ak_kenai import save, load

ROOT = ak.ROOT
BASE = "046dad671b8c9defeebc775f9df9bd92d194c3d8"
WORK = Path(os.environ.get("WY_LEVER_WORK", "/tmp/wy20"))
OUT = ROOT / "data/snowrecon_us_wy_terrain_first.json"
REPORT = OUT.with_suffix("") / "report.json"
TABLE = ROOT / "data/snowrecon_us_r2_decision_table.json"
DOC = ROOT / "docs/snowrecon_us"
FIELDS = ["parcelnb", "jurisdicti", "landgrossa", "taxyear"]
if wy.WY.allow_fields != ",".join(FIELDS):
    raise ValueError("Recheck Wyoming fields before downloading")
lock = threading.RLock()


def guard(extra=0):
    with lock:
        return _guard(extra)


def _guard(extra):
    WORK.mkdir(exist_ok=True)
    used = sum(x.stat().st_size for x in WORK.iterdir() if x.is_file())
    free = shutil.disk_usage(WORK).free
    if free - extra < 5 * 2**30 or used + extra > 1500000000:
        raise RuntimeError("disk guard")
    f = WORK / "disk.json"
    d = load(f) if f.exists() else dict(before=free, peak=0)
    if used > d["peak"] or not f.exists():
        save(f, dict(d, peak=used))
    return free


def cells():
    unknown = set(load(DOC / "wy-sweep/report.json")["unverified_cells"])
    rows = [r for r in load(DOC / "mtid-gaps/shadow.json")["cells"] if r["grid"] == "wy"]
    assert len(rows) == 158 and {r["cell"] for r in rows} == unknown
    assert all(r["evidence"]["R0"]["floor_m"] is None for r in rows)
    todo = [r for r in rows if r["evidence"]["R2"]["floor_m"] is None]
    assert len(todo) == 123 and all("sites" not in r or not r["sites"] for r in todo)
    return todo


def fetch(url, path, size=80000000):
    guard(size)
    target = path.with_suffix(".part")
    subprocess.run(
        [
            "curl",
            "-fsSL",
            "--retry",
            "3",
            "--max-time",
            "200",
            "--max-filesize",
            str(size),
            url,
            "-o",
            str(target),
        ],
        check=True,
    )
    target.replace(path)
    guard()


def prepare():
    guard()
    area = wy.state(wy.WY)
    keys = sorted(
        {
            k
            for r in cells()
            for k in mt.tiles(sh.box(*wy.bounds(r)).intersection(area).buffer(0.025).bounds)
        }
    )
    print("tiles", len(keys), keys, flush=True)
    manifest = WORK / "dem.json"
    tiles = load(manifest) if manifest.exists() else {}
    # A sparse geographic mosaic preserves native 1 arc-second values for the relief screen.
    path = WORK / "wy.tif"
    if not path.exists():
        tiles = {}
        with rio.open(
            path,
            "w",
            driver="GTiff",
            width=24600,
            height=15200,
            crs=4269,
            count=1,
            dtype="float32",
            nodata=np.nan,
            transform=Affine(1 / 3600, 0, -111.15, 0, -1 / 3600, 45.1),
            tiled=True,
            compress="deflate",
            predictor=3,
            sparse_ok=True,
        ):
            pass
    for k in keys:
        if k in tiles:
            continue
        tmp = WORK / "one.tif"
        url = ak.DEM.format(k=k)
        print(k, guard(), flush=True)
        fetch(url, tmp)
        with rio.open(tmp) as src, rio.open(path, "r+") as dst:
            w = (
                rio.windows.from_bounds(*src.bounds, dst.transform)
                .round_offsets()
                .round_lengths()
                .intersection(rio.windows.Window(0, 0, dst.width, dst.height))
            )
            a = src.read(
                1,
                window=rio.windows.from_bounds(*dst.window_bounds(w), src.transform)
                .round_offsets()
                .round_lengths(),
                masked=True,
            )
            guard(a.nbytes + 10000000)
            dst.write(a.filled(np.nan), 1, window=w)
        guard()
        tiles[k] = us.file_digest(tmp)
        save(manifest, tiles)
        tmp.unlink()


def road_files():
    for code, _ in gaps.counties("WY").values():
        name = f"tl_2025_{code}_roads.zip"
        path = mt.CACHE / name
        if not path.exists():
            path = WORK / name
            if not path.exists():
                fetch(swan.TIGER + "ROADS/" + name, path)
        yield path


def road_tree():
    import fiona

    lines = []
    for path in road_files():
        with fiona.open("zip://" + str(path)) as src:
            for f in src:
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                    lines.append(transform(mt.project, sh.geometry.shape(f.geometry)))
    return sh.STRtree(lines)


STEP = 25


def mask(r, src, land, roads, exclusions):
    study = transform(mt.project, land.intersection(sh.box(*wy.bounds(r))))
    x, y, X, Y = study.bounds
    grid = Affine(STEP, 0, x - 1025, 0, -STEP, Y + 1025)
    dims = (math.ceil((Y - y) / STEP) + 82, math.ceil((X - x) / STEP) + 82)
    z = np.full(dims, np.nan, np.float32)
    reproject(
        rio.band(src, 1),
        z,
        dst_crs=mt.CRS,
        dst_transform=grid,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    region = study.envelope.buffer(2100)
    inside = wy.raster([study], dims, grid)
    lines = roads.geometries[roads.query(region)]
    near = np.zeros_like(inside)
    if len(lines):
        marked = rasterize(lines, out_shape=dims, transform=grid, all_touched=True)
        if marked.any():
            near = ndimage.distance_transform_edt(marked == 0) * STEP <= us.CFG["road_limit_m"]
    valid = near & np.isfinite(z)
    relief = ndimage.maximum_filter(np.where(valid, z, -np.inf), 81) - ndimage.minimum_filter(
        np.where(valid, z, np.inf), 81
    )
    raw = valid & inside & (relief >= us.CFG["minimum_vertical_m"])
    hits = valid & inside & (relief >= us.screening_relief_m())
    blocked = np.zeros_like(inside)
    for tree in exclusions:
        blocked |= wy.raster(tree.geometries[tree.query(region)], dims, grid)
    hits &= ~ndimage.binary_erosion(blocked, iterations=2)
    missing = int((inside & near & ~valid).sum())
    if missing:
        raise ValueError((r["cell"], "DEM gaps", missing))
    path = WORK / f"mask-{r['cell']}.npz"
    np.savez_compressed(path, hits=hits, grid=list(grid)[:6])
    return dict(
        r,
        road_pixels=int((near & inside).sum()),
        relief150=int(raw.sum()),
        query_pixels=int(hits.sum()),
        mask_sha256=us.file_digest(path),
    )


def masks():
    guard()
    public, _, tribal = gaps.context("WY")
    roads = road_tree()
    land = wy.state(wy.WY)
    rows = []
    with rio.open(WORK / "wy.tif") as src:
        for r in cells():
            guard()
            info = mask(r, src, land, roads, (public, tribal))
            print(r["cell"], info["query_pixels"], flush=True)
            rows.append(info)
    save(WORK / "cells.json", rows)


def attrs(feature):
    props = feature["properties"]
    if set(props) != set(FIELDS):
        raise ValueError("unexpected parcel fields")
    return {k: props[k] for k in FIELDS}


def read_mask(key):
    with np.load(WORK / f"mask-{key}.npz") as f:
        return f["hits"], Affine(*f["grid"])


def parcel_ids(r):
    key = r["cell"]
    path = WORK / f"ids-{key}.json"
    if path.exists():
        return load(path)
    a, grid = read_mask(key)
    # Request object IDs in blocks, then test full polygons against exact cells.
    n = 8
    cover = np.pad(a, ((0, -a.shape[0] % n), (0, -a.shape[1] % n)))
    cover = cover.reshape(cover.shape[0] // n, n, -1, n).any(axis=(1, 3))
    ids = set()
    for geom in wy.batches(cover, grid * Affine.scale(n)):
        params = dict(
            geometryType="esriGeometryPolygon",
            geometry=geom,
            inSR=mt.CRS,
            where="1=1",
            returnIdsOnly="true",
            f="json",
        )
        reply = wy.query(wy.WY, params)
        if reply.get("exceededTransferLimit"):
            raise ValueError("incomplete object IDs")
        ids.update(reply["objectIds"] or [])
    print("ids", key, len(ids), flush=True)
    save(path, sorted(ids))
    return sorted(ids)


def page(ids):
    page = wy.query(
        wy.WY,
        dict(
            objectIds=",".join(map(str, ids)),
            outSR=4326,
            f="geojson",
            outFields=",".join(FIELDS),
            geometryPrecision=8,
        ),
    )
    if len(ids) != len(page["features"]) or page.get("exceededTransferLimit"):
        raise ValueError("partial parcel page")
    return [dict(geometry=f["geometry"], properties=attrs(f)) for f in page["features"]]


def inventory():
    from concurrent.futures import ThreadPoolExecutor

    rows = load(WORK / "cells.json")
    with ThreadPoolExecutor(4) as pool:
        lookup = dict(zip((r["cell"] for r in rows), pool.map(parcel_ids, rows)))
    ids = sorted(set().union(*lookup.values()))
    print("unique", len(ids), flush=True)
    features = pages(ids)
    assert len(features) == len(ids)
    index = sh.STRtree([sh.geometry.shape(f["geometry"]) if f["geometry"] else None for f in features])
    exact = {}
    stats = Counter()
    for r in rows:
        k = r["cell"]
        a, grid = read_mask(k)
        polys = [
            sh.make_valid(sh.geometry.shape(g))
            for g, _ in wy.shapes(a.astype("uint8"), mask=a, transform=grid)
        ]
        region = sh.STRtree(polys)
        for fid in index.query(sh.box(*wy.bounds(r)).buffer(0.001)):
            if fid not in exact and len(
                region.query(swan.project(features[fid]["geometry"]), predicate="intersects")
            ):
                exact.setdefault(fid, k)
        r["requested"] = len(lookup[k])
    lots, names, _ = gaps.inventory(
        "WY", (("WY", wy.WY.allow_fields, features[i]) for i in exact), set(), set(), stats
    )
    source = {str(features[i]["properties"]["parcelnb"]).strip(): k for i, k in exact.items()}
    print(stats, flush=True)
    guard(50000000)
    save(
        WORK / "lots.json",
        dict(
            rows=rows,
            stats=stats,
            requested=len(ids),
            lots={k: [names[k], source[k], p.wkb_hex] for k, p in lots.items()},
        ),
    )


def pages(ids):
    import gzip
    from concurrent.futures import ThreadPoolExecutor

    def get(i):
        path = WORK / f"page-{offset+i//300}.gz"
        assert not path.exists()
        guard(12000000)
        request = ids[i : i + 300]
        data = page(request)
        path.write_bytes(gzip.compress(json.dumps([request, data]).encode()))
        return data

    cached = []
    done = set()
    for p in sorted(WORK.glob("page-*.gz")):
        keys, features = json.loads(gzip.decompress(p.read_bytes()))
        assert not done.intersection(keys) and len(keys) == len(features)
        done.update(keys)
        cached.extend(features)
    assert done.issubset(ids)
    ids = sorted(set(ids) - done)
    offset = 1 + max((int(p.stem.split("-")[1]) for p in WORK.glob("page-*.gz")), default=-1)
    with ThreadPoolExecutor(4) as pool:
        return cached + [f for part in pool.map(get, range(0, len(ids), 300)) for f in part]


def ready(gates):
    return all(
        gates[k]["pass"] is True for k in ("road", "steep", "intermediate", "transport", "vertical")
    )


def route(ds, p, road):
    w = geometry_window(ds, [p], pad_x=4, pad_y=4)
    grid = ds.window_transform(w)
    z = ds.read(1, window=w)
    m = geometry_mask([p], z.shape, grid, invert=True)
    low = np.unravel_index(np.where(m, z, np.inf).argmin(), z.shape)
    high = np.unravel_index(np.where(m, z, -np.inf).argmax(), z.shape)
    drop = float(z[high]) - float(z[low])
    steep, _ = ak.diagnose(z, m, STEP, "3DEP")
    ret = ak.segment_return(z, m, STEP, local=p, dst=grid)
    feasible = ak.west.route(z, m, low, high, STEP, 25)["feasible"]
    metrics = dict(
        drop=drop,
        road_m=road,
        steep_sustained=steep["steep_sustained"],
        return_15_25_m=ret,
        transport=feasible,
        vert_above_floor_m=None,
        ski_ac_above_floor=None,
        models=us.capacity(None, None),
    )
    gates = us.evaluate(metrics)["gates"]
    return dict(
        drop_m=drop,
        road_m=road,
        return_m=ret,
        transport=feasible,
        steep_sustained=bool(steep["steep_sustained"]),
        terrain_ready=ready(gates),
        floor=None,
        capacity=None,
    )


def group_jobs(ds, polys, roads, stats):
    # Reuse the Kenai caps, exact shared-edge test and the #251 chord directions.
    limits, missing = ak.spans(ds, polys)
    stats.update(missing)
    valid = {k: polys[k] for k in limits}
    net = ak.graph(valid)
    seen = set()
    starts = []

    def emit(group, mode):
        if group in seen:
            return
        seen.add(group)
        stats[mode] += 1
        if max(limits[k][1] for k in group) - min(limits[k][0] for k in group) < us.screening_relief_m():
            stats["short_relief"] += 1
            return
        p = sh.union_all([valid[k] for k in group])
        if p.geom_type != "Polygon" or not p.is_valid:
            stats["invalid"] += 1
            return
        dist = p.distance(roads.geometries[roads.nearest(p)])
        if dist > us.CFG["road_limit_m"]:
            stats["road_reject"] += 1
            return
        yield group, mode, dist

    for k in sorted(valid):
        yield from emit((k,), "single")
        if not net[k]:
            continue
        area = ak.neighborhood(k, net)
        if max(limits[i][1] for i in area) - min(limits[i][0] for i in area) < us.screening_relief_m():
            continue
        starts.append(dict(id=k, parcels=[k]))
        # One high-point chain per seed. Adjacency is required at every addition.
        group = (k,)
        while len(group) < ak.asm.MAX_PARTS:
            choices = set().union(*(net[i] for i in group)) - set(group)
            if not choices:
                break
            other = min(choices, key=lambda j: (-limits[j][1], j))
            group = tuple(sorted((*group, other)))
            yield from emit(group, "high_point")
    print("groups", stats, "directed seeds", len(starts), flush=True)
    for _, group, _, _ in ak.directed.extensions(ds, valid, dict(edges=net, skipped=[]), starts, roads):
        yield from emit(group, "return_directed")


def vrt():
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import calculate_default_transform
    from contextlib import ExitStack

    with ExitStack() as stack:
        src = stack.enter_context(rio.open(WORK / "wy.tif"))
        t, w, h = calculate_default_transform(
            src.crs, mt.CRS, src.width, src.height, *src.bounds, resolution=STEP
        )
        yield stack.enter_context(
            WarpedVRT(
                src,
                crs=mt.CRS,
                transform=t,
                width=w,
                height=h,
                nodata=np.nan,
                resampling=Resampling.bilinear,
            )
        )


@functools.lru_cache(maxsize=1)
def lots():
    return {k: sh.from_wkb(v[2]) for k, v in load(WORK / "lots.json")["lots"].items()}


def plan():
    stats = Counter()
    guard()
    roads = road_tree()
    for ds in vrt():
        jobs = list(group_jobs(ds, lots(), roads, stats))
    save(WORK / "jobs.json", dict(stats=stats, jobs=jobs))
    print(stats, len(jobs), flush=True)


def batch(items):
    polys = lots()
    out = []
    for ds in vrt():
        for group, mode, road in items:
            p = sh.union_all([polys[k] for k in group])
            out.append(dict(ids=group, method=mode, **route(ds, p, road)))
    return out


def run():
    from concurrent.futures import ProcessPoolExecutor

    jobs = load(WORK / "jobs.json")["jobs"]
    groups = [jobs[i : i + 100] for i in range(0, len(jobs), 100)]
    with ProcessPoolExecutor(4) as pool:
        for n, rows in enumerate(pool.map(batch, groups)):
            guard()
            save(WORK / f"results-{n}.json", rows)
            print(n, len(groups), flush=True)


def sites(groups):
    return swan.pass_sites([dict(passed=True, parcel="+".join(i.strip() for i in g)) for g in groups])


def summary(rows):
    ok = [r for r in rows if r["terrain_ready"]]
    return dict(
        routed=len(rows),
        terrain_ready=len(ok),
        terrain_ready_sites=len(sites([r["ids"] for r in ok])),
        max_nonsteep_return_m=max(
            (r["return_m"] for r in rows if not r["steep_sustained"]), default=None
        ),
    )


def representatives(rows):
    """One measured example per shared-parcel component, preferring fewer lots."""
    ok = [r for r in rows if r["terrain_ready"]]
    for component in sites([r["ids"] for r in ok]):
        group = [r for r in ok if not set(component).isdisjoint(r["ids"])]
        example = min(group, key=lambda r: (len(r["ids"]), -r["return_m"], r["ids"]))
        yield dict(rows=len(group), example=example)


def report():
    raw = load(WORK / "lots.json")
    assert all(us.file_digest(WORK / f"mask-{r['cell']}.npz") == r["mask_sha256"] for r in raw["rows"])
    jobs = load(WORK / "jobs.json")
    rows = [
        r for n in range(math.ceil(len(jobs["jobs"]) / 100)) for r in load(WORK / f"results-{n}.json")
    ]
    assert len(rows) == len(jobs["jobs"])
    assert all((r["ids"], r["method"], r["road_m"]) == tuple(job) for r, job in zip(rows, jobs["jobs"]))
    by = defaultdict(list)
    for r in rows:
        r["shadow_only"] = True
        r["cell"] = min(raw["lots"][k][1] for k in r["ids"])
        r["counties"] = sorted({raw["lots"][k][0] for k in r["ids"]})
        by[r["cell"]].append(r)
    table = [dict(c, **summary(by[c["cell"]])) for c in raw["rows"]]
    free = guard()
    disk = dict(load(WORK / "disk.json"), after=free, limit=1500000000)
    assert all(c["evidence"]["R2"]["floor_m"] is None for c in table)
    return dict(
        diagnostic=True,
        shadow_only=True,
        baseline=BASE,
        **summary(rows),
        site_examples=list(representatives(rows)),
        r2_qualified_cells=0,
        r2_shadow_passes=0,
        distinct_shadow_sites=0,
        qualified_cells={
            k: sum(c["evidence"][k]["floor_m"] is not None for c in table) for k in ["R0", "R1", "R2"]
        },
        cell_sources=[
            "docs/snowrecon_us/wy-sweep/report.json",
            "docs/snowrecon_us/mtid-gaps/shadow.json",
        ],
        sources=dict(
            parcel_ids_sha256=hashlib.sha256(json.dumps(sorted(raw["lots"])).encode()).hexdigest(),
            parcel_service=wy.WY.source,
            fields=FIELDS,
            pad_sha256=wy.WY.digest,
            tribes_sha256=us.file_digest(mt.CACHE / swan.TRIBES),
            dem=ak.DEM,
            tiles=load(WORK / "dem.json"),
            roads={p.name: us.file_digest(p) for p in road_files()},
        ),
        disk=disk,
        requested=raw["requested"],
        inventory=raw["stats"],
        assembly_search=jobs["stats"],
        cells=table,
        rows=rows,
        method="Residual #217 cells minus #226 R2 masks. USGS 1 arc-second on a 25 m grid, 81-pixel local range and TIGER roads within 1000 m. 145 m prefilter. Exact non-snow gates use the shared 150 m thresholds. A parcel belongs to its first intersecting mask and an assembly to its earliest member cell. No centroid refit or snow-based tier.",
    )


def deck_files():
    paths = [
        ROOT / "docs/nevada/index.json",
        ROOT / "docs/bitterroot/index.json",
        ROOT / "docs/snowrecon_inholdings.json",
    ]
    return sorted(
        paths
        + [
            p
            for p in DOC.glob("*/*.json")
            if p.name in ("index.json", "plots.json", "screen.json", "montana-index.json")
        ]
    )


def r0():
    results = defaultdict(list)
    for file in deck_files():
        data = load(file)
        if not isinstance(data, dict):
            continue
        for r in data.get("rows", []):
            if not isinstance(r, dict):
                continue
            if r.get("passed") is True and r.get("tier") == "pass":
                results[r["area"][-2:]].append((str(file.relative_to(ROOT)), r["parcel"].split("+")))
    return results


def non_snow(r):
    return (
        r["drop"] >= us.CFG["minimum_vertical_m"]
        and r["return_15_25_m"] >= us.CFG["minimum_return_m"]
        and r["road_m"] <= us.CFG["road_limit_m"]
        and r["transport"] is True
        and not r["steep_sustained"]
    )


D2 = "ee435ba80a774162ee51bd6272ae67d2281f3efa"
D2_FILE = "data/snowrecon_us_base_usfs_shadow_2.json"


def decision_table(wy_report, d2):
    def read(name):
        return load(ROOT / name)

    live = r0()
    mtid = "docs/snowrecon_us/mtid-gaps/shadow.json"
    pnw = "docs/snowrecon_us/or-gaps/shadow.json"
    eastern = "docs/snowrecon_us/east-or/index.json"
    close = "docs/snowrecon_us/orwa-assemblies-3/report.json"
    control = "data/snowrecon_us_ladder_validation.json"
    bases = "data/snowrecon_us_base_usfs_shadow.json"
    a, b = read(mtid), read(pnw)
    ctl = read(control)
    rows = {}
    east = read(eastern)["rows"]
    east_ready = [
        r
        for r in east
        if all(v is True for k, v in r["gates"].items() if k not in ("floor", "capacity"))
    ]
    for state in ["MT", "ID", "WA", "OR", "WY", "NV"]:
        published = live[state]
        members = [ids for _, ids in published]
        used = {i.strip() for g in members for i in g}
        row = rows[state] = dict(
            r0_pass_rows=len(members),
            r0_sites=len(sites(members)),
            r0_sources=Counter(p for p, _ in published),
        )
        if state == "NV":
            row.update(
                status="pending",
                r2_discretion_rows=None,
                r2_near_rows=None,
                lot_counts=None,
                r2_pass_rows=None,
                r2_sites=None,
                terrain_ready_sites=None,
            )
            continue
        if state in ("MT", "ID", "WY"):
            tested = [r for c in a["cells"] if c["state"] == state for r in c.get("sites", [])]
            ref = a["summary"]["states"][state]
            items = [(r["ids"], r) for r in tested]
            blocked = [
                r["ids"]
                for r in tested
                if r["evidence"]["R0"]["floor_m"] is None
                and r["drop"] >= us.CFG["minimum_vertical_m"]
                and all(r["gates"][k]["pass"] for k in ("steep", "road", "intermediate", "transport"))
            ]
            row["source"] = mtid
            row["r2_pass_rows_without_r0_fit"] = ref["passes_without_r0"]
            row["previously_masked_cells"] = ref["masked"]
            if state == "WY":
                blocked.extend(r["ids"] for r in wy_report["rows"] if r["terrain_ready"])
                row["residual"] = dict(source=str(OUT.relative_to(ROOT)), **summary(wy_report["rows"]))
        else:
            tested = [r for r in b["cards"] + b["sites"] if r["state"] == state]
            ref = next(r for r in b["summary"][state]["rungs"] if r["rung"] == "R2")
            items = [
                (r["parcel"].split("+"), next(v for v in r["rungs"] if v["rung"] == "R2"))
                for r in tested
            ]
            blocked = [
                r["parcel"].split("+")
                for r in b["sites"]
                if r["state"] == state and r["R0"]["fit"]["floor_m"] is None and non_snow(r)
            ]
            row["source"] = pnw
            if state == "OR":
                blocked.extend(r["parcel"].split("+") for r in east_ready)
                row["eastern_oregon"] = dict(
                    source=eastern,
                    cards=Counter(r["area"] for r in east),
                    terrain_ready=Counter(r["area"] for r in east_ready),
                    ready_rows=len(east_ready),
                    shadow_passes=[
                        r["parcel"]
                        for r in b["cards"]
                        if r["state"] == "OR"
                        and any(x["rung"] == "R2" and x["shadow_tier"] == "pass" for x in r["rungs"])
                    ],
                    closure_source=close,
                    closure=read(close)["conclusion"],
                    north_blues=read(close)["areas"]["North Blues / Elkhorns"],
                )
        passed = [ids for ids, r in items if r["shadow_tier"] == "pass"]
        groups = sites(passed)
        assert len(groups) == ref["distinct_shadow_sites"]
        if state == "WY":
            groups = [s["example"]["ids"] for s in wy_report["site_examples"]]
        ordered = sorted(groups, key=lambda g: (len(g), g))
        discretion = [
            dict(ids=ids, **r["shortfall"]) for ids, r in items if r["shadow_tier"] == "discretion"
        ]
        row.update(
            r2_discretion_rows=len(discretion),
            r2_discretion=discretion,
            r2_near_rows=sum(r["shadow_tier"] == "near" for _, r in items),
            lot_basis="terrain_ready_minimum" if state == "WY" else "shadow_pass_component",
            sites_by_lot_count=ordered,
            lot_counts=dict(sorted(Counter(len(g) for g in ordered).items())),
        )
        assert len(passed) == ref["shadow_passes"]
        row.update(
            r2_pass_rows=len(passed),
            r2_sites=ref["distinct_shadow_sites"],
            r2_sites_without_published_parcel_overlap=sum(used.isdisjoint(g) for g in sites(passed)),
            terrain_ready_sites=len(sites(blocked)),
        )
    base = read(bases)["states"]
    rows["E-6-2"] = dict(
        source=bases,
        followup=D2_FILE,
        r0_pass_rows=None,
        r0_sites=None,
        r2_pass_rows=None,
        r2_sites=None,
        terrain_ready_sites=None,
        by_state={
            s: {
                k: v[k] for k in ("shadow_rows", "distinct_sites", "new_sites", "public_dependent_sites")
            }
            for s, v in base.items()
        },
        pending_scan={s: v["distinct_sites"] for s, v in d2["states"].items()},
        lidar_verdicts=Counter(r["verdict"] for r in d2["sites"]),
    )
    return dict(
        diagnostic=True,
        shadow_only=True,
        baseline=BASE,
        control_source=control,
        controls=ctl["summary"],
        caveat=ctl["interpretation"],
        rows=rows,
        other_commits={D2_FILE: D2},
        scope="All source paths use baseline except the separately pinned D2 and the companion Wyoming report in this commit. R0 counts published pass rows and transitive shared-parcel sites. R2 counts are gross source shadow results, not increments. Terrain-ready counts cover tested pools without an R0 fit, before snow-dependent capacity. E-6-2 is a separate public-terrain scenario.",
    )


def publish():
    wy_report = report()
    d2 = json.loads(subprocess.check_output(["git", "show", D2 + ":" + D2_FILE], cwd=ROOT))
    # Refuse to attach the baseline citation to a changed source.
    paths = [str(p.relative_to(ROOT)) for p in deck_files()]
    paths.extend(
        [
            "docs/snowrecon_us/mtid-gaps/shadow.json",
            "docs/snowrecon_us/or-gaps/shadow.json",
            "docs/snowrecon_us/orwa-assemblies-3/report.json",
            "docs/snowrecon_us/wy-sweep/report.json",
            "data/snowrecon_us_ladder_validation.json",
            "data/snowrecon_us_base_usfs_shadow.json",
        ]
    )
    subprocess.run(["git", "diff", "--exit-code", "--quiet", BASE, "--", *paths], cwd=ROOT, check=True)
    table = decision_table(wy_report, d2)
    write_outputs(wy_report, table)


def write_outputs(wy_report, table):
    save(OUT, wy_report)
    save(REPORT, {k: v for k, v in wy_report.items() if k != "rows"})
    save(TABLE, table)


if __name__ == "__main__":
    tasks = dict(prepare=prepare, masks=masks, inventory=inventory, plan=plan, run=run, publish=publish)
    for task in sys.argv[1:] or tasks:
        guard()
        tasks[task]()
