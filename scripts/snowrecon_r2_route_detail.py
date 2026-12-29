"""Private-route diagnostic. No live decisions. Run with no arguments for catalog, acquire, process and publish."""

import hashlib, json, math, shutil, subprocess, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import requests
import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
from affine import Affine
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.ndimage import map_coordinates
from snowrecon_bitterroot_base2 import TNM, IMAGE
import snowrecon_us_gates as us
import snowrecon_terrain as terrain
from snowrecon_mtid_gaps import mt

ROOT = us.ROOT
OUT = ROOT / "data/snowrecon_us_r2_route_detail.json"
WORK = Path("/tmp/sr207route")
PINS = {
    "MT": "27b4eb8c95b530c3442a0e2322d4c637d82ae0c9",
    "ID": "c85dcc26b1573e11ae66fc1d33b34399abaebb55",
    "WA": "272f24ad74b808e449c4adbda9e8b07ce90848f9",
}


def read(p):
    return json.loads(p.read_bytes())


def save(p, v):
    p.write_text(json.dumps(v, allow_nan=False, separators=(",", ":")) + "\n")


def guard():
    WORK.mkdir(exist_ok=True)
    free = shutil.disk_usage(ROOT).free
    size = sum(p.stat().st_size for p in WORK.iterdir())
    if free <= 4 * 2**30 + 16000000 or size >= 1.5 * 2**30:
        raise RuntimeError("disk guard")
    return free, size


def selection():
    # #285 predates the merged decision table. Reproduce #278's ordering
    # from its two source reports on checkouts without that table.
    table = ROOT / "data/snowrecon_us_r2_decision_table.json"
    if table.exists():
        rows = read(table)["rows"]
    else:
        from snowrecon_swan import pass_sites

        states = read(ROOT / "docs/snowrecon_us/mtid-gaps/shadow.json")["summary"]["states"]
        wa = read(ROOT / "docs/snowrecon_us/or-gaps/shadow.json")
        sites = pass_sites(
            [
                dict(
                    parcel=r["parcel"],
                    passed=any(v["rung"] == "R2" and v["shadow_tier"] == "pass" for v in r["rungs"]),
                )
                for r in wa["sites"] + wa["cards"]
                if r["state"] == "WA"
            ]
        )
        rows = {
            s: dict(
                sites_by_lot_count=sorted(
                    sites if s == "WA" else states[s]["shadow_sites"], key=lambda g: (len(g), g)
                )
            )
            for s in PINS
        }

    groups = [(s, g) for s in PINS for g in rows[s]["sites_by_lot_count"]]
    return sorted(groups, key=lambda item: 0 if item[0] == "MT" else len(item[1]))[:25]


def inputs():
    by = {}
    for state, sha in PINS.items():
        name = f"docs/snowrecon_us/r2-shadow/{state.lower()}.json"
        shard = json.loads(subprocess.check_output(["git", "show", sha + ":" + name], cwd=ROOT))
        for r in shard["rows"]:
            by[state, tuple(r["parcels"])] = r
    return [by[s, tuple(group)] for s, group in selection()]


def project(r):
    epsg = 32631 + math.floor(r["lon"] / 6)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    return epsg, transform(fwd, sh.geometry.shape(r["geometry"])), inv


def get(url, params):
    for i in range(3):
        try:
            res = requests.get(url, params=params, timeout=80)
            res.raise_for_status()
            return res
        except requests.RequestException:
            if i == 2:
                raise
            time.sleep(1 + i)


def metadata(r):
    guard()
    name = r["snowrecon_id"]
    path = WORK / (name + ".meta")
    if path.exists():
        return
    epsg, p, inv = project(r)
    b = p.buffer(3000)
    bounds = ",".join(map(str, transform(inv, b.envelope).bounds))
    try:
        data = get(
            TNM,
            dict(
                bbox=bounds,
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        ).json()
        urls = {a["downloadURL"] for a in data["items"]}
        cat = get(
            IMAGE + "/query",
            dict(
                geometry=bounds,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="Category=1 AND DEM_Type=1",
                outFields="Name,title,URL,DEM_Type",
                outSR=epsg,
                returnGeometry="true",
                f="json",
            ),
        ).json()
        tiles = {}
        for f in cat["features"]:
            a = f["attributes"]
            if a["DEM_Type"] == 1 and a["URL"] in urls:
                rings = f["geometry"]["rings"]
                g = sh.Polygon(rings[0], rings[1:]).buffer(0)
                if b.intersects(g):
                    tiles[a["OBJECTID"]] = (g, a["URL"])
        gap = b.difference(sh.union_all([g for g, _ in tiles.values()])).area
        info = dict(
            bounds=bounds,
            products=len(urls),
            missing_m2=gap,
            tiles={k: url for k, (_, url) in tiles.items()},
        )
    except (ValueError, KeyError, requests.RequestException) as exc:
        info = dict(bounds=bounds, unavailable=type(exc).__name__)
    print(name, info.get("products"), info.get("missing_m2"), info.get("unavailable"), flush=True)
    save(path, info)


def catalog():
    free, _ = guard()
    if not (WORK / "before").exists():
        save(WORK / "before", free)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(metadata, inputs()))


def raster(r, meta, step):
    epsg, p, inv = project(r)
    x, y, X, Y = (
        np.array(
            [
                math.floor(v / step) if i < 2 else math.ceil(v / step)
                for i, v in enumerate(p.buffer(3030).bounds)
            ]
        )
        * step
    ).tolist()
    width, height = (X - x) // step, (Y - y) // step
    grid = Affine(step, 0, x, 0, -step, Y)
    params = dict(
        f="image",
        bbox=f"{x},{y},{X},{Y}",
        bboxSR=epsg,
        imageSR=epsg,
        size=f"{width},{height}",
        pixelType="F32",
        format="tiff",
        interpolation="RSP_BilinearInterpolation",
    )
    if step == 3:
        params["mosaicRule"] = json.dumps(
            dict(mosaicMethod="esriMosaicLockRaster", lockRasterIds=sorted(map(int, meta["tiles"])))
        )
        raw = get(IMAGE + "/exportImage", params).content
        with rio.MemoryFile(raw) as mem, mem.open() as ds:
            if (
                ds.crs.to_epsg() != epsg
                or ds.shape != (height, width)
                or not ds.transform.almost_equals(grid)
            ):
                raise ValueError("grid mismatch")
            z = ds.read(1, masked=True).filled(np.nan)
        info = dict(
            params=params,
            sha256=hashlib.sha256(raw).hexdigest(),
            product="USGS 1 Meter",
            tiles=meta["tiles"],
        )
    else:
        z = np.full((height, width), np.nan, dtype=np.float32)
        tiles = []
        for key in mt.tiles(transform(inv, sh.box(x, y, X, Y)).bounds):
            filename = f"USGS_13_{key}.tif"
            file = mt.CACHE / "dem" / filename
            url = mt.AWS + key + "/" + filename
            with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"), rio.open(
                str(file) if file.exists() else "/vsicurl/" + url
            ) as src:
                if not sh.box(*src.bounds).intersects(transform(inv, sh.box(x, y, X, Y))):
                    continue
                reproject(
                    rio.band(src, 1),
                    z,
                    dst_crs=epsg,
                    dst_transform=grid,
                    dst_nodata=np.nan,
                    init_dest_nodata=False,
                    resampling=Resampling.bilinear,
                )
                tiles.append(url)
        info = dict(
            product="USGS 1/3 arc-second",
            tiles=tiles,
            sha256=hashlib.sha256(z.astype("<f4").tobytes()).hexdigest(),
            bounds=[x, y, X, Y],
            shape=z.shape,
        )
    valid = geometry_mask([p.buffer(3000)], z.shape, grid, invert=True)
    if not np.isfinite(z[valid]).all():
        raise ValueError("incomplete 3 km buffer")
    crop = rio.windows.from_bounds(*p.buffer(step * 5).bounds, grid).round_offsets().round_lengths()
    t = rio.windows.transform(crop, grid)
    return z[crop.toslices()].copy(), t, info


def acquire():
    for r in inputs():
        free, size = guard()
        k = r["snowrecon_id"]
        path = WORK / (k + ".npz")
        if path.exists():
            continue
        meta = read(WORK / (k + ".meta"))
        reason = "no complete TNM coverage"
        if meta.get("missing_m2") == 0:
            try:
                z, t, info = raster(r, meta, 3)
                reason = None
            except (requests.RequestException, rio.errors.RasterioIOError, ValueError) as e:
                reason = str(e)[:100]
        if reason:
            z, t, info = raster(r, meta, 10)
        guard()
        np.savez_compressed(
            path, z=z, t=list(t)[:6], info=json.dumps(dict(info, fallback=reason, free_bytes=free))
        )
        print(k, t.a, reason, guard(), flush=True)


def links(z, mask, p, t):
    """Undirected D8 edges. Check exact containment near every boundary, including holes."""
    boundary = geometry_mask([p.boundary], z.shape, t, all_touched=True, invert=True)
    sh.prepare(p)
    starts, ends, lengths = [], [], []
    for dy, dx in [(0, 1), (1, 0), (1, 1), (1, -1)]:
        ok = mask & np.roll(mask, (-dy, -dx), (0, 1))
        if dx and dy:
            ok &= np.roll(mask, -dx, 1) & np.roll(mask, -dy, 0)
        a = np.flatnonzero(ok)
        b = a + dy * z.shape[1] + dx
        near = boundary.flat[a] | boundary.flat[b]
        if near.any():
            edges = sh.linestrings(coords(t, np.stack((a[near], b[near]), axis=1), z.shape))
            valid = np.ones(len(a), bool)
            valid[near] = sh.covers(p, edges)
            a, b = a[valid], b[valid]
        starts.append(a)
        ends.append(b)
        lengths.append(np.full(len(a), math.hypot(dx, dy) * t.a))
    a, b, length = map(np.concatenate, (starts, ends, lengths))
    grade = np.degrees(np.arctan((z.flat[b] - z.flat[a]) / length))
    return a, b, length, grade


def coords(t, idx, shape):
    y, x = np.unravel_index(idx, shape)
    return np.stack((t.c + t.a * (x + 0.5), t.f + t.e * (y + 0.5)), axis=-1)


def follow(parent, node):
    path = []
    while node >= 0:
        path.append(int(node))
        node = parent[node]
    return path


def ascent(edges, z, start, end, limit):
    a, b, length, grade = edges
    ok = np.abs(grade) <= limit
    graph = csr_matrix((length[ok], (a[ok], b[ok])), shape=(z.size, z.size))
    distance, prev = dijkstra(graph, indices=start, directed=False, return_predecessors=True)
    return follow(prev, end)[::-1] if np.isfinite(distance[end]) else []


def descent(edges, z, slope, floor):
    """Maximise vertical to a private base, then minimise plan distance for that drop."""
    a, b, length, grade = edges
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[a] & band.flat[b] & (np.abs(grade) >= 15) & (np.abs(grade) <= 25)
    if not ok.any():
        return []
    low = np.where(grade[ok] > 0, a[ok], b[ok])
    high = np.where(grade[ok] > 0, b[ok], a[ok])
    # Strict ascent makes a DAG. A synthetic source connects only to sinks
    # of the downhill graph. One elevation rank costs more than any simple
    # path, so Dijkstra selects the lowest reachable base before distance.
    seeds = np.setdiff1d(low, high)
    rank = np.unique(z.flat[seeds], return_inverse=True)[1]
    weight = (length[ok].max() + 1) * z.size
    graph = csr_matrix(
        (
            np.r_[length[ok], rank * weight],
            (np.r_[low, np.full(len(seeds), z.size)], np.r_[high, seeds]),
        ),
        shape=(z.size + 1, z.size + 1),
    )
    dist, prev = dijkstra(graph, indices=z.size, return_predecessors=True)
    heights = np.unique(z.flat[seeds])
    nodes = np.unique(high)
    ranks = np.floor(dist[nodes] / weight).astype(int)
    drops = z.flat[nodes] - heights[ranks]
    lengths = dist[nodes] - ranks * weight
    best = np.lexsort(
        (
            nodes,
            lengths,
            -drops,
            ((z.flat[nodes] < floor) | (drops < us.CFG["minimum_return_m"])).astype(int),
        )
    )[0]
    return follow(prev, nodes[best])[:-1]


def describe(path, z, t, p, inv):
    if len(path) < 2:
        return None
    xy = coords(t, path, z.shape)
    if not p.covers(sh.LineString(xy)):
        raise ValueError("path outside private land")
    distances = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    h = z.flat[path]
    grades = np.degrees(np.arctan(np.diff(h) / distances))
    length = float(distances.sum())
    drop = abs(float(h[0]) - float(h[-1]))
    return dict(
        polyline=[inv(*pt) for pt in xy],
        length_m=length,
        km=length / 1000,
        vertical_m=drop,
        mean_deg=math.degrees(math.atan(drop / length)),
        max_deg=float(np.abs(grades).max()),
        grade_deg=grades.tolist(),
        round_trip_m_per_km=500 * drop / length,
    )


def chord(z, p, t, low, high):
    line = sh.LineString(coords(t, [low, high], z.shape))
    length = line.length
    n = max(2, math.ceil(length / t.a) + 1)
    h = map_coordinates(
        z, np.linspace(np.unravel_index(low, z.shape), np.unravel_index(high, z.shape), n).T, order=1
    )
    grade = np.diff(h) * (n - 1) / max(1, length)
    inside = p.covers(line)
    ok = (
        h[-1] - h[0] >= us.CFG["minimum_vertical_m"]
        and inside
        and ((grade >= 0) & (grade <= math.tan(math.radians(25)))).all()
    )
    return dict(
        feasible=bool(ok),
        inside=bool(inside),
        length_m=length,
        max_deg=float(np.degrees(np.arctan(grade.max()))),
    )


def verdict(drop, ret, road, steep, cat, above):
    result = us.evaluate(
        dict(
            drop=drop,
            road_m=road,
            steep_sustained=steep,
            return_15_25_m=ret,
            transport=cat,
            models=us.capacity(above["ski_ac_above_floor"], above["vert_above_floor_m"]),
            **above,
        )
    )
    return dict(
        shadow_verdict=result["tier"],
        shortfall=result.get("shortfall"),
        failed=[k for k, v in result["gates"].items() if v["pass"] is False],
        days_without_refill=result["gates"]["capacity"]["value"],
    )


def analyse(r):
    guard()
    key = r["snowrecon_id"]
    epsg, p, inv = project(r)
    with np.load(WORK / (key + ".npz")) as f:
        z = f["z"].astype(float)
        t = Affine(*f["t"])
        source = json.loads(str(f["info"]))
    mask = geometry_mask([p], z.shape, t, invert=True)
    assert not (mask[:2].any() or mask[-2:].any() or mask[:, :2].any() or mask[:, -2:].any())
    assert np.isfinite(z).all()
    lo = int(np.where(mask, z, np.inf).argmin())
    hi = int(np.where(mask, z, -np.inf).argmax())
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    steep = mask & (slope > 35)
    run, sustained = terrain.steep_runs(z, steep, t.a)
    edges = links(z, mask, p, t)
    line = descent(edges, z, slope, r["floor_m"])
    ret = describe(line, z, t, p, inv)
    crossed = (
        geometry_mask(
            [sh.LineString(coords(t, line, z.shape))], z.shape, t, invert=True, all_touched=True
        )
        if line
        else None
    )
    base = line[-1] if line else lo
    cat = describe(ascent(edges, z, base, hi, 25), z, t, p, inv)
    tracked = describe(ascent(edges, z, base, hi, 15), z, t, p, inv)
    drop = float(z.flat[hi] - z.flat[lo])
    above = us.above_floor((z, mask, slope, t.a**2), dict(floor_m=r["floor_m"]))
    vertical = ret["vertical_m"] if ret else 0.0
    result = verdict(drop, vertical, r["road_m"], run >= terrain.SUSTAINED_M, cat is not None, above)
    old = r["profile_data"]["terrain"]["steep_max_run_m"]
    assert r["would_pass_if_R2"] == "yes" and r["shadow_only"]
    return dict(
        shadow_only=True,
        id=key,
        state=r["state"],
        parcels=r["parcels"],
        dem="1m" if t.a == 3 else "10m",
        source=source,
        catalog=read(WORK / (key + ".meta")),
        grid_m=t.a,
        epsg=epsg,
        private_geometry=r["geometry"],
        return_line=ret,
        cat=cat,
        tracked=tracked,
        base=inv(*coords(t, base, z.shape)),
        high=inv(*coords(t, hi, z.shape)),
        tbar=chord(z, p, t, lo, hi),
        steep_max_run_m=run,
        pct_35p=100 * int(steep.sum()) / int(mask.sum()),
        steep_sustained=run >= terrain.SUSTAINED_M,
        steep_on_return=bool(steep[crossed].any()) if line else None,
        sustained_on_return=bool(sustained[crossed].any()) if line else None,
        relief_m=drop,
        floor_m=r["floor_m"],
        **above,
        baseline_return_m=r["return_m"],
        baseline_steep_m=old,
        return_delta_m=vertical - r["return_m"],
        steep_delta_m=run - old,
        **result,
        verdict_changed=result["shadow_verdict"] != "pass",
        lidar_flip=(result["shadow_verdict"] != "pass") if t.a == 3 else None,
    )


def process():
    for r in inputs():
        name = r["snowrecon_id"]
        path = WORK / (name + ".result")
        if not (WORK / (name + ".npz")).exists():
            continue
        result = analyse(r)
        save(path, result)
        print(
            name,
            result["dem"],
            result["return_line"]["vertical_m"] if result["return_line"] else None,
            result["steep_max_run_m"],
            result["shadow_verdict"],
            result["failed"],
            flush=True,
        )


def publish():
    rows = [read(WORK / (r["snowrecon_id"] + ".result")) for r in inputs()]
    after, used = guard()
    save(
        OUT,
        dict(
            diagnostic=True,
            shadow_only=True,
            rows=rows,
            baseline_commits=PINS,
            decision_table="https://github.com/Horizon88/land-app/blob/867532c62a34c2a40fd5d2b26456f3123dc0d902/data/snowrecon_us_r2_decision_table.json",
            sources=dict(
                catalog=TNM,
                lidar=IMAGE,
                baseline="Pinned docs/snowrecon_us/r2-shadow/{state}.json from #285–287. Returns from #226 (MT/ID) and #225 (WA). Steep baseline from dossier replay. R2 floor and road held fixed.",
                gates="scripts/snowrecon_us_gates.json and evaluate(). No live decision updates.",
                sha256="1 m: raw locked export bytes. 10 m fallback: full resampled grid, row-major little-endian float32.",
            ),
            method="Require 3 km lidar coverage. Bilinear 3 m grid where available. D8 on private land, no diagonal corner cuts. Both terrain and step pitch 15–25 degrees. Prefer qualifying drops starting above R2, then largest drop and shortest horizontal path. Base is the private foot of that corridor, not a verified access point. Vehicle paths minimise length from base to highest private grid centre under absolute 25/15 degree caps. T-bar uses low to high chord. Steep intersections use all cells touched. Deltas include a change from the original 30 m fall-line method and cannot isolate resolution alone.",
            units=dict(
                polyline="WGS84 longitude, latitude",
                base="WGS84 longitude, latitude",
                high="WGS84 longitude, latitude",
                suffix_m="metres",
                km="kilometres",
                suffix_deg="degrees",
                grade_deg="signed angle per segment in polyline order",
                pct_35p="percent of private grid centres",
                round_trip_m_per_km="vertical metres per round-trip kilometre",
                mean_deg="net vertical over plan length, absolute angle",
                max_deg="maximum absolute step angle",
                ski_ac_above_floor="acres",
                days_without_refill="days",
                ski_share="fraction of above-floor cells",
            ),
            disk_bytes=dict(
                before=read(WORK / "before"),
                after=after,
                lowest_observed=min(
                    after, read(WORK / "before"), *(r["source"]["free_bytes"] for r in rows)
                ),
                scratch=used,
            ),
        ),
    )


if __name__ == "__main__":
    stages = dict(catalog=catalog, acquire=acquire, process=process, publish=publish)
    for task in sys.argv[1:] or stages:
        stages[task]()
