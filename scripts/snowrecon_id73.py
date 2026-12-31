"""Idaho terrain-first search on the published R0 mask. No promotion."""

import ctypes
import json
import os
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import rasterio as rio
import requests
import snowrecon_us70 as m
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window
from scipy import ndimage
from snowrecon_us70 import W, n, read, save, sh, transform

OUT = m.OUT.parent / "id73"


def init():
    W.mkdir(exist_ok=True)
    m.init()
    OUT.mkdir(exist_ok=True)
    src = Path(__file__).with_suffix(".cpp")
    lib = W / "paths.so"
    if not lib.exists() or lib.stat().st_mtime < src.stat().st_mtime:
        env = os.environ.copy()
        # Older Apple linkers cannot parse the SDK 27 arm64e.x1 stubs.
        sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk")
        if sdk.is_dir():
            env.setdefault("SDKROOT", str(sdk))
        subprocess.run(
            ["c++", "-std=c++17", "-shared", "-fPIC", "-O3", str(src), "-o", str(lib)],
            env=env,
            check=True,
        )
    global paths
    paths = ctypes.CDLL(str(lib)).paths
    paths.argtypes = [ctypes.c_int] * 2 + [ctypes.c_void_p] * 7
    paths.restype = None


def grid(src, p, crs):
    x, y, X, Y = [round(v / 10) * 10 for v in p.envelope.buffer(40).bounds]
    t = rio.transform.from_origin(x, Y, 10, 10)
    z = np.full(((Y - y) // 10, (X - x) // 10), np.nan, np.float32)
    reproject(
        rio.band(src, 1),
        z,
        dst_transform=t,
        dst_crs=crs,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return z, t


def search(z, t, floors):
    if z.ndim != 2 or z.shape != floors.shape:
        raise ValueError("Expected matching elevation and floor grids")
    z, floors = (np.ascontiguousarray(v, dtype=np.float32) for v in (z, floors))
    nxt, end, up, join = [np.full(z.shape, -1, "i4") for _ in range(4)]
    dist = np.full(z.shape, np.inf, "f4")
    paths(*z.shape, *[v.ctypes.data for v in [z, floors, nxt, end, up, join, dist]])
    ids = np.flatnonzero(nxt.ravel() != end.ravel())
    bottom = end.flat[ids]
    drops = z.flat[ids].astype(float) - z.flat[bottom]
    gain = join.flat[ids]
    valid = (drops >= 150) & (gain >= 0)
    return nxt, end, up, join, dist, ids[valid], float(drops.max(initial=0))


def line(i, nxt, t):
    points = [i]
    while nxt.flat[i] != i:
        i = nxt.flat[i]
        points.append(i)
    return n.audit.route.coords(t, np.asarray(points), nxt.shape)


def calibrate():
    sg = read(m.a.D / "sweetgrass/sweetgrass.json")
    west = {
        r["id"]: r for r in read(n.ROOT / "data/snowrecon_us_lidar_west.json")["rows"]
    }
    ref = sg["rows"]["base-north-west"]
    jobs = [(sg["card"], ref["floor_m"], ref["return_m"])]
    for r in read(m.a.D / "panhandle/index.json")["rows"]:
        k = r["snowrecon_id"]
        if k in west and k in [
            "NW-ID-RP57N03W030001A",
            "NW-ID-RP60N01E130000A",
            "NW-ID-47N01E260200-47N01E261300",
            "NW-ID-47N02E290200",
        ]:
            jobs.append((r, west[k]["floor_m"], west[k]["metrics"]["return_m"]))
    out = []
    for row, floor, lidar in jobs:
        g = sh.geometry.shape(row["geometry"])
        (tile,) = m.edge.terrain_files(g)
        crs = 32600 + int((g.centroid.x + 180) // 6) + 1
        p = transform(m.a.project(4326, crs), g)
        m.u.disk_sample()
        with rio.open(m.CACHE / "dem" / ("USGS_13_" + tile + ".tif")) as src:
            assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
            z, t = grid(src, p, crs)
        f = np.full(z.shape, np.inf, "f4")
        f[m.nw.a.geometry_mask([p], z.shape, t, invert=True)] = floor
        nxt, end, up, join, dist, ids, best = search(z, t, f)
        item = {
            "site": row["snowrecon_id"],
            "tile": tile,
            "floor_m": floor,
            "lidar_m": lidar,
            "coarse_m": best,
            "ratio": lidar / best if best else None,
            "eligible": len(ids),
        }
        if len(ids):
            i = ids[np.argmax(z.flat[ids] - z.flat[end.flat[ids]])]
            item.update(
                qualified_m=float(z.flat[i] - z.flat[end.flat[i]]),
                upper_m=float(z.flat[up.flat[join.flat[i]]] - z.flat[join.flat[i]]),
                upslope_m=float(dist.flat[i]),
            )
            if row == sg["card"]:
                l = transform(m.a.project(crs, 4326), sh.LineString(line(i, nxt, t)))
                target = sh.LineString(ref["return_line"]["polyline"])
                item.update(
                    lots=row["parcel"].split("+"),
                    distance_m=transform(m.a.project(4326, crs), l).distance(
                        transform(m.a.project(4326, crs), target)
                    ),
                    geometry=sh.geometry.mapping(l),
                )
        out.append(item)
        print(str(item)[:300], flush=True)
    save(OUT / "calibration.json", out)


@lru_cache(None)
def mask():
    return m.idmask()


@lru_cache(None)
def nodes():
    return {
        (x, y): (n, r, f)
        for x, y, n, r, f, _ in read(m.OUT / "nodes.json")["nodes"]
        if f is not None and n >= 6 and r >= 0.4
    }


def tiles():
    for k in m.edge.terrain_files(transform(m.edge.ll, mask())):
        lat, lon = map(int, k[1:].split("w"))
        if mask().intersects(
            transform(
                m.edge.xy, sh.segmentize(sh.box(-lon, lat - 1, 1 - lon, lat), 0.02)
            )
        ):
            yield k


def native(k):
    return m.CACHE / "dem" / ("USGS_13_" + k + ".tif")


def local(k):
    return native(k) if native(k).exists() else W / (k + ".tif")


def get(k, start, size):
    n.guard()
    n.locked_reserve(size)
    url = m.edge.mt.AWS + k + "/" + native(k).name
    with requests.get(
        url,
        headers={
            "Range": f"bytes={start}-{start + size - 1}",
            "Accept-Encoding": "identity",
        },
        timeout=65,
        stream=True,
    ) as r:
        r.raise_for_status()
        assert r.status_code == 206 and r.headers["Content-Range"].startswith(
            f"bytes {start}-{start + size - 1}/"
        )
        data = r.raw.read(size)
        assert len(data) == size
        with local(k).open("r+b") as f:
            f.seek(start)
            f.write(data)


def chunks(src):
    for (y, x), w in src.block_windows(1):

        def tag(key, x=x, y=y):
            return int(src.get_tag_item(f"BLOCK_{key}_{x}_{y}", "TIFF", 1) or 0)

        yield w, tag("OFFSET"), tag("SIZE")


def overview(k):
    path = W / (k + ".jobs")
    if path.exists():
        return
    m.u.disk_sample()
    try:
        if not native(k).exists():
            local(k).touch()
            get(k, 0, 65536)
            with rio.open(local(k), overview_level=2) as src:
                intervals = [(a, b) for _, a, b in chunks(src) if b]
                lo = min(a for a, b in intervals)
                hi = max(a + b for a, b in intervals)
                assert hi - lo < 12 * 2**20
            get(k, lo, hi - lo)
        with rio.open(local(k), overview_level=2) as s:
            overview_z = s.read(1, masked=True).filled(np.nan)
            # A conservative coarse envelope for local relief and elevation. Exact
            # node floors and 2 km relief are applied again on the native windows.
            dy, dx = overview_z.shape
            y, x = np.mgrid[:dy, :dx]
            xx, yy = m.edge.xy(*(s.transform * (x + 0.5, y + 0.5)))
            t = s.transform
            top = ndimage.maximum_filter(overview_z, 31)
            low = ndimage.minimum_filter(overview_z, 31)
            lut = np.full((500, 500), np.inf)
            for (a, b), (_, _, f) in nodes().items():
                lut[(b - 2300000) // 2000, (a + 1800000) // 2000] = f
            floor = lut[
                np.rint((yy - 2300000) / 2000).astype(int),
                np.rint((xx + 1800000) / 2000).astype(int),
            ]
            possible = ndimage.maximum_filter(
                (top - low >= 100) & (top >= floor + 80) & np.isfinite(floor), 7
            )
        with rio.open(local(k)) as s:
            assert s.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
            jobs = []
            for win, offset, size in chunks(s):
                x, y, X, Y = (
                    rio.windows.from_bounds(
                        *s.window_bounds(win), transform=t
                    ).toranges()[1]
                    + rio.windows.from_bounds(
                        *s.window_bounds(win), transform=t
                    ).toranges()[0]
                )
                if (
                    possible[
                        max(0, int(X)) : int(Y) + 1, max(0, int(x)) : int(y) + 1
                    ].any()
                    and size
                ):
                    jobs.append([list(win.flatten()), offset, size])
            save(path, jobs)
            print(
                k,
                len(jobs),
                sum(j[2] for j in jobs) if not native(k).exists() else 0,
                flush=True,
            )
    except (
        OSError,
        ValueError,
        AssertionError,
        RuntimeError,
        requests.RequestException,
    ) as ex:
        print(k, type(ex).__name__, str(ex)[:100], flush=True)
        save(W / (k + ".unavailable"), m.reason(ex))


def prepare():
    bench, *idaho = read(OUT / "calibration.json")
    assert (
        bench["distance_m"] == 0
        and bench["lidar_m"] == 482.558837890625
        and bench["qualified_m"] >= 150
        and bench["upper_m"] >= 50
    )
    assert len(idaho) == 4 and all(r["ratio"] for r in idaho)
    mask()
    nodes()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(overview, sorted(tiles())))


def ranges(k):
    pairs = []
    for _, a, b in sorted(read(W / (k + ".jobs")), key=lambda j: j[1]):
        if pairs and a - pairs[-1][1] < 1024 and a + b - pairs[-1][0] < 6 * 2**20:
            pairs[-1][1] = a + b
        else:
            pairs.append([a, a + b])
    return pairs


def download():
    jobs = []
    for p in sorted(W.glob("*.jobs")):
        k = p.stem
        if native(k).exists():
            continue
        m.u.disk_sample()
        jobs.extend((k, a, b - a) for a, b in ranges(k))
    print("planned", len(jobs), sum(j[2] for j in jobs), flush=True)
    assert sum(j[2] for j in jobs) + int((W / "bytes").read_text()) < 2**31

    def one(job):
        k, a, size = job
        mark = W / f"{k}-{a}.done"
        if mark.exists() or (W / (k + ".unavailable")).exists():
            return
        try:
            get(k, a, size)
            mark.touch()
        except (OSError, AssertionError, requests.RequestException) as ex:
            print(k, a, m.reason(ex), flush=True)
            save(W / f"{k}-{a}.error", m.reason(ex))
            if isinstance(ex, (requests.HTTPError, requests.exceptions.SSLError)):
                save(W / (k + ".unavailable"), m.reason(ex))

    with ThreadPoolExecutor(12) as pool:
        for i, _ in enumerate(pool.map(one, jobs)):
            if i % 30 == 0:
                print(i, (W / "bytes").read_text(), flush=True)


def patchxy(x, y):
    return (x + 1000) // 10000 * 10000 - 1000, (y + 1000) // 10000 * 10000 - 1000


def patches():
    return sorted({patchxy(x, y) for x, y in nodes()})


def patchfile(x, y):
    return W / f"{x}_{y}.npy"


def project_tile(k):
    done = W / (k + ".projected")
    if done.exists():
        return
    fn = W / (k + ".jobs")
    if not fn.exists() or (W / (k + ".unavailable")).exists():
        return
    jobs = read(fn)
    if not native(k).exists() and not all(
        (W / f"{k}-{a}.done").exists() for a, b in ranges(k)
    ):
        return
    m.u.disk_sample()
    with rio.open(local(k)) as src:
        z = np.full(src.shape, np.nan, "f4")
        for win, _, _ in jobs:
            w = Window(*win)
            z[w.toslices()] = src.read(1, window=w, masked=True).filled(np.nan)
        bbox = sh.box(*transform_bounds(src.crs, 5070, *src.bounds))
        for x, y in patches():
            if not bbox.intersects(sh.box(x, y, x + 10000, y + 10000)):
                continue
            out = np.full((1000, 1000), np.nan, "f4")
            t = rio.transform.from_origin(x, y + 10000, 10, 10)
            reproject(
                z,
                out,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=np.nan,
                dst_transform=t,
                dst_crs=5070,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            if not np.isfinite(out).any():
                continue
            p = patchfile(x, y)
            if p.exists():
                old = np.load(p)
                out = np.where(np.isfinite(old), old, out)
            np.save(p, out)
    done.touch()
    if not native(k).exists():
        local(k).unlink()
    print("projected", k, flush=True)


def window(x, y):
    z = np.full((1600, 1600), np.nan, "f4")
    for dx in (-10000, 0, 10000):
        for dy in (-10000, 0, 10000):
            p = patchfile(x + dx, y + dy)
            if not p.exists():
                continue
            r, c = 300 - dy // 10, 300 + dx // 10
            z[max(r, 0) : r + 1000, max(c, 0) : c + 1000] = np.load(p, mmap_mode="r")[
                max(0, -r) : 1600 - r, max(0, -c) : 1600 - c
            ]
    t = rio.transform.from_origin(x - 3000, y + 13000, 10, 10)
    cells = nodes()
    f = np.full(z.shape, np.inf, "f4")
    for i in range(16):
        for j in range(16):
            # The 3 km halo offsets the 2 km lattice by half a cell.
            key = x - 3000 + 2000 * ((j + 1) // 2), y + 13000 - 2000 * ((i + 1) // 2)
            if key in cells:
                f[i * 100 : i * 100 + 100, j * 100 : j * 100 + 100] = cells[key][2]
    area = sh.box(x - 3000, y - 3000, x + 13000, y + 13000)
    if not mask().covers(area):
        f[~m.nw.a.geometry_mask([mask()], z.shape, t, invert=True)] = np.inf
    return z, t, f


def scan(job):
    x, y = job
    path = W / f"{x}_{y}.hits"
    if path.exists() or not patchfile(x, y).exists():
        return
    z, t, f = window(x, y)
    if not (z >= f).any():
        return
    nxt, end, up, join, dist, ids, _ = search(z, t, f)
    yy, xx = np.divmod(ids, z.shape[1])
    ids = ids[(yy >= 300) & (yy < 1300) & (xx >= 300) & (xx < 1300)]
    if not len(ids):
        save(path, [])
        return
    bottom = end.flat[ids]
    gains = z.flat[up.flat[join.flat[ids]]] - z.flat[join.flat[ids]]
    drops = z.flat[ids] - z.flat[bottom]
    order = np.lexsort((-gains, -drops))
    _, indices = np.unique(bottom[order], return_index=True)
    results = []
    for i in ids[order[indices]]:
        j = end.flat[i]
        if z.flat[j] < f.flat[j]:
            continue
        coords = line(i, nxt, t)
        if not mask().covers(sh.LineString(coords)):
            continue
        # The 2 km local relief is measured at the corridor start.
        r, c = divmod(i, z.shape[1])
        around = z[r - 100 : r + 101, c - 100 : c + 101]
        relief = float(np.nanmax(around) - np.nanmin(around))
        if relief < 150:
            continue
        a = join.flat[i]
        b = up.flat[a]
        sx, sy = coords[-1]
        node = round(sx / 2000) * 2000, round(sy / 2000) * 2000
        st, r2, floor = nodes()[node]
        assert z.flat[j] >= floor
        upper = n.audit.route.coords(t, np.asarray([a, b]), z.shape)
        window_z = z[r - 50 : r + 51, c - 50 : c + 51]
        slope = m.nw.e.slope(window_z.astype(float), 10)
        above = (
            np.isfinite(slope)
            & (window_z >= z.flat[i])
            & (np.hypot(*np.mgrid[-50:51, -50:51]) <= 50)
        )
        results.append(
            {
                "node": node,
                "n": st,
                "r2": r2,
                "floor_m": floor,
                "return_m": float(z.flat[i]) - float(z.flat[j]),
                "bottom_m": float(z.flat[j]),
                "top_m": float(z.flat[i]),
                "upper_m": float(z.flat[b]) - float(z.flat[a]),
                "upslope_m": float(dist.flat[i]),
                "upper_xy": upper.tolist(),
                "steep_pct": float(100 * (slope[above] > 35).mean()),
                "relief_m": relief,
                "xy": coords.tolist(),
            }
        )
    save(path, results)


def sweep():
    from concurrent.futures import ProcessPoolExecutor

    assert all(
        (W / (k + ".projected")).exists() or (W / (k + ".unavailable")).exists()
        for k in tiles()
    )
    with ProcessPoolExecutor(4, initializer=init) as pool:
        for i, _ in enumerate(pool.map(scan, patches())):
            if i % 50 == 0:
                print(i, len(patches()), flush=True)


def old_land():
    files = [
        "panhandle/index",
        "clearwater/index",
        "id-sweep/index",
        "idwy-assemblies-2/index",
        "idwy-assemblies-3/index",
        "idwy-newsites/index",
        "mtid-gaps/index",
        "mtidwy-assemblies/index",
        "mtidwy-recovery/index",
        "fs-edge/id",
        "fs-edge/id-counties",
        "owner-blocks/west/id/layouts",
    ]
    known = {r["id"] for r in read(n.CLAIMS).values()}
    known.update(
        r["id"] for r in read(n.ROOT / "data/snowrecon_us_lidar_west.json")["rows"]
    )
    parcels = []
    sources = []
    for f in files:
        for row in read(m.a.D / (f + ".json"))["rows"]:
            key = row["snowrecon_id"]
            if not row.get("geometry") or not (
                key in known
                or row.get("lidar_class")
                or row.get("return_m") is not None
                or row.get("return_15_25_m") is not None
            ):
                continue
            g = sh.make_valid(sh.geometry.shape(row["geometry"]))
            if g.bounds[0] > -111:
                continue
            parcels.append(transform(m.edge.xy, g))
            sources.append([f, key])
    return sh.STRtree(parcels), sources


def rank():
    assert all(
        (W / (k + ".projected")).exists() or (W / (k + ".unavailable")).exists()
        for k in tiles()
    )
    inventory, sources = old_land()
    allrows = []
    for p in sorted(W.glob("*.hits")):
        allrows.extend(read(p))
    seen = set()
    ranked = []
    features = []
    for v in sorted(allrows, key=lambda d: (-d["return_m"], -d["upper_m"])):
        xy = v.pop("xy")
        key = tuple(xy[-1])
        if key in seen:
            continue
        seen.add(key)
        g = sh.LineString(xy)
        prior = [sources[i] for i in inventory.query(g, predicate="covered_by")]
        geom = sh.geometry.mapping(transform(m.edge.ll, g))
        v["status"] = "cited" if prior else "terrain shortlist"
        if prior:
            v["sources"] = prior
        elif len(ranked) < 40:
            v["rank"] = len(ranked) + 1
            ranked.append(dict(v, xy=xy))
        features.append({"type": "Feature", "properties": v, "geometry": geom})
    save(OUT / "corridors.geojson", {"type": "FeatureCollection", "features": features})
    save(W / "ranked", ranked)
    print(
        "corridors",
        len(features),
        "cited",
        sum("sources" in v["properties"] for v in features),
        "max",
        ranked[0]["return_m"] if ranked else None,
    )


def parcel_check(c, xy):
    ids = m.post(
        m.source(c)[0],
        geometry=json.dumps({"paths": [xy], "spatialReference": {"wkid": 5070}}),
        geometryType="esriGeometryPolyline",
        inSR=5070,
        spatialRel="esriSpatialRelIntersects",
        returnIdsOnly="true",
    )["objectIds"]
    return [v for v, _ in m.object_rows(c, sorted(ids or []))]


def land():
    ranked = read(W / "ranked")
    assert [r["rank"] for r in ranked] == [
        f["properties"]["rank"]
        for f in read(OUT / "corridors.geojson")["features"]
        if "rank" in f["properties"]
    ]
    g, own, mgr = m.edge.pad("id")
    fee = sh.STRtree(sh.get_parts(g[own != "PVT"]))
    forest = sh.STRtree(sh.get_parts(g[np.isin(mgr, ["USFS", "BLM"])]))
    counties = {c: transform(m.edge.xy, p) for c, p in m.counties().items()}
    safe = defaultdict(list)

    def check(v):
        xy = v["xy"]
        path = W / f"land{v['rank']}.json"
        if path.exists():
            return read(path)
        line = sh.LineString(xy)
        base = sh.Point(xy[-1])
        public = m.edge.clip(fee, line.envelope.buffer(5))
        row = {
            "length_m": line.length,
            "outside_public_m": line.difference(public).length,
            "public_base": public.covers(base),
            "services": {},
            "lots": [],
        }
        parts = defaultdict(list)
        for c, p in counties.items():
            if not p.intersects(line):
                continue
            s = row["services"][c] = {"host": m.source(c)[0]}
            try:
                records = parcel_check(c, xy)
                s.update(
                    records=len(records), public=sum(bool(r["public"]) for r in records)
                )
                for r in records:
                    if not r["public"] and r["geometry"]:
                        parts[c, r["pid"]].append(r)
            except m.SOURCE_ERRORS as ex:
                s["error"] = m.reason(ex)
        candidates = []
        for (c, k), records in parts.items():
            p = transform(
                m.edge.xy,
                sh.union_all(
                    [sh.make_valid(sh.geometry.shape(r["geometry"])) for r in records]
                ),
            )
            length = p.intersection(line).length
            near = m.edge.clip(forest, p.envelope.buffer(100))
            gap = p.distance(near) if not near.is_empty else None
            lot = {
                "county": c,
                "parcel": k,
                "length_m": length,
                "base": p.covers(base),
                "pad_forest_m": gap,
                "overlap": m.u.stats(p, m.edge.clip(fee, p.envelope.buffer(5))),
            }
            if length < line.length / 2 and not lot["base"]:
                lot["reason"] = "below half without base"
            elif not k:
                lot["reason"] = "unkeyed"
            elif lot["overlap"]["status"] == "boundary_review":
                lot["reason"] = "boundary review"
            else:
                lot["reason"] = "check"
                candidates.extend((c, r) for r in records)
            row["lots"].append(lot)
        if any("error" in s for s in row["services"].values()):
            row["land"] = "pending_retry"
        elif candidates:
            row["land"] = "private candidate"
        elif parts:
            row["land"] = "no qualifying private lot"
        elif not row["outside_public_m"] and row["public_base"]:
            row["land"] = "public_corridor (no private lot)"
        else:
            row["land"] = "unverified land gap"
        print(v["rank"], row["land"], list(row["services"]), len(parts), flush=True)
        save(path, [row, candidates])
        return row, candidates

    with ThreadPoolExecutor(4) as pool:
        for v, (row, records) in zip(ranked, pool.map(check, ranked)):
            v.pop("xy")
            v.update(row)
            for c, r in records:
                safe[c].append(r)
    for c, records in safe.items():
        save(W / (c + ".safe"), {"rows": records})
    save(W / "land", ranked)


def blocks():
    # A previously inventoried lot isn't a measured corridor. Keep it in
    # adjacency even if an earlier layout used a subset of this block.
    m.dedupe()
    save(W / "references", read(W / "seen"))
    save(W / "seen", {})
    jobs = []
    for r in read(W / "land"):
        for lot in r["lots"]:
            if lot["reason"] == "check":
                jobs.append((lot["county"], lot["parcel"], len(jobs) + 1))
    assert len(jobs) <= 15
    save(W / "jobs", jobs)
    if not jobs:
        return
    if not (W / "shapes").exists():
        m.footprints()
    run_plans(jobs)


def stats(p, public):
    result = original_stats(p, public)
    if (
        result["status"] == "boundary_review"
        and result["depth_m"] <= 5
        and p.area > result["area_m2"]
        and p.buffer(-5, quad_segs=128).intersection(public).area == 0
    ):
        result["status"] = "strip"
    return result


original_stats = m.u.stats


def run_plans(jobs):
    with (
        m.patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}),
        m.patch.object(m.u, "stats", stats),
        m.patch.object(m, "picks", lambda: jobs),
    ):
        m.idplans()


def extension():
    # Distinguish an individual inholding from a same-record assembly
    # whose adjacent parcel supplies the forest contact.
    key = "UTIDKootenai2"
    path = W / (key + ".plan")
    if not path.exists():
        return
    d = read(path)
    root = d["root"]
    if (
        root != "48N01E338600"
        or d["reason"] != "forest edge not confirmed on every layer"
    ):
        return
    table = d["contacts"]
    adj = read(path.with_suffix(".adj"))
    geo = {
        j: sh.geometry.shape(r["geometry"])
        for j, r in adj.items()
        if "geometry" in r
        and (j == root or table[j]["reason"] == "eligible for measurement")
    }
    area = sh.union_all(list(geo.values()))
    g, own, mgr = m.edge.pad("id")
    forests = sh.STRtree(sh.get_parts(g[np.isin(mgr, ["USFS", "BLM"])]))
    seed = transform(m.edge.xy, geo[root])
    box = seed.envelope.buffer(10000).envelope
    nf = m.edge.clip(forests, box)
    region = next(
        q
        for q in sh.get_parts(box.difference(nf))
        if q.covers(seed.representative_point())
    )
    d["enclosure"] = {
        "reaches_window_edge": region.intersects(box.boundary),
        "margin_m": 10000,
        "open_area_m2": region.area,
    }
    near = transform(m.edge.xy, area).envelope.buffer(50)
    fee = sh.STRtree(sh.get_parts(g[own != "PVT"]))
    cuts = [m.edge.clip(fee, near)]
    for url, field in [(m.u.IDL, "MGMT_AGNCY"), (m.u.dd.top.SMA, "ADMIN_AGENCY_CODE")]:
        cuts.append(m.boundary(url, field, area)[0])
    public = sh.union_all(cuts)
    lots = {
        j: m.edge.polygon(transform(m.edge.xy, p).difference(public))
        for j, p in geo.items()
    }
    prior = read(n.ROOT / "data/snowrecon_us_lidar_id_north.json")["rows"][
        "OBW-ID-163D7DDA6DF63F1C"
    ]
    assert prior["lots"] == [root]
    d["prior"] = {
        "source": "data/snowrecon_us_lidar_id_north.json#" + prior["id"],
        "floor_m": prior["floor_m"],
        "return_m": prior["metrics"]["return_m"],
        "check": prior["lidar_check"],
    }
    for j, v in m.ut.b.connected(lots, table, [root]).items():
        ids = j.split("+")
        if root not in ids or len(ids) == 1:
            continue
        v["fit"] = m.nw.snow(sh.union_all([geo[i] for i in ids]))
        v["edge"] = all(
            any(
                table[i]["forest_m"][s] is not None and table[i]["forest_m"][s] <= 5
                for i in ids
            )
            for s in ("pad", "idl", "sma")
        )
        v["status"] = (
            "disconnected"
            if not v["connected"]
            else "no_floor"
            if not m.qualifies(v["fit"])
            else "pending_lidar"
            if v["edge"]
            else "no forest contact"
        )
        d["layouts"][j] = v
    save(
        path.with_suffix(".geo"),
        {
            "lots": {j: p.wkb_hex for j, p in lots.items()},
            "nf": m.edge.clip(forests, near).wkb_hex,
        },
    )
    save(path, d)
    m.catalog(key, area)


def ring():
    out = {}
    with m.patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}):
        c = "Kootenai"
        for path in sorted(W.glob("UTIDKootenai*.adj")):
            rows = read(path)
            records = [
                {"pid": j, "geometry": v["geometry"]}
                for j, v in rows.items()
                if v.get("geometry")
            ]
            save(W / "Kootenai.safe", {"rows": records})
            for record in records:
                j = record["pid"]
                if j == read(path.with_suffix(".plan"))["root"]:
                    continue
                try:
                    table = m.neighbours(c, j, rows[j]["block"])
                    for v in table.values():
                        v.pop("geometry", None)
                        v["adjacency"] = v.pop("contact")
                        if v["reason"] == "check":
                            v["reason"] = "same record in extended ring"
                    out[j] = table
                except m.SOURCE_ERRORS as ex:
                    out[j] = {"pending_retry": m.reason(ex)}
        allrows = [read(p) for p in sorted(W.glob("UTIDKootenai*.adj"))]
        ids = [k for rows in allrows for k, v in rows.items() if v.get("geometry")]
        save(
            W / "Kootenai.safe",
            {
                "rows": [
                    {"pid": j, "geometry": v["geometry"]}
                    for rows in allrows
                    for j, v in rows.items()
                    if v.get("geometry")
                ]
            },
        )
        result = m.post(
            m.source(c)[0],
            where="PIN IN (" + ",".join("'" + j + "'" for j in ids) + ")",
            outFields="PIN,Gross_Val",
            returnGeometry="false",
        )
        save(
            W / "values",
            {
                r["attributes"]["PIN"]: r["attributes"]["Gross_Val"]
                for r in result["features"]
            },
        )
    save(W / "ring", out)


def extra():
    c = "Kootenai"
    j = "47N01E033599"
    refs = read(W / "ring")
    if not refs["47N01E041500"].get(j, {}).get("same"):
        return
    ids = m.post(m.source(c)[0], where="PIN='" + j + "'", returnIdsOnly="true")[
        "objectIds"
    ]
    with m.patch.dict(m.adapter.COMPARE, {c: "Name"}):
        rows = [v for v, t in m.object_rows(c, ids)]
    save(W / "Kootenai.safe", {"rows": read(W / "Kootenai.safe")["rows"] + rows})
    run_plans([(c, j, 4)])


def combine():
    path = W / "UTIDKootenai2.plan"
    d = read(path)
    extension = W / "UTIDKootenai4.plan"
    if not extension.exists():
        return
    more = read(extension)
    k = more["root"]
    rec = more["contacts"][k]
    rec.pop("contact")
    rec.update(block=d["block"], via="47N01E041500")
    d["contacts"][k] = rec
    d["outer_ring"] = {}
    for j, row in more["contacts"].items():
        if j == k:
            continue
        if row["same"]:
            row["block"] = d["block"]
        row["adjacency"] = row.pop("contact")
        d["outer_ring"][j] = row
    if rec["reason"] == "eligible for measurement":
        g = read(path.with_suffix(".geo"))
        other = read(extension.with_suffix(".geo"))
        g["lots"][k] = other["lots"][k]
        g["nf"] = sh.union_all(
            [sh.from_wkb(bytes.fromhex(v["nf"])) for v in [g, other]]
        ).wkb_hex
        lots = {j: sh.from_wkb(bytes.fromhex(v)) for j, v in g["lots"].items()}
        geo = {
            j: sh.geometry.shape(v["geometry"])
            for p in (path, extension)
            for j, v in read(p.with_suffix(".adj")).items()
            if "geometry" in v
        }
        for j, v in m.ut.b.connected(lots, d["contacts"], [d["root"]]).items():
            ids = j.split("+")
            if d["root"] not in ids or k not in ids:
                continue
            v["fit"] = m.nw.snow(sh.union_all([geo[i] for i in ids]))
            v["edge"] = True
            v["status"] = (
                "disconnected"
                if not v["connected"]
                else "no_floor"
                if not m.qualifies(v["fit"])
                else "reserve"
                if len(ids) > 3
                else "pending_lidar"
            )
            d["layouts"][j] = v
        save(path.with_suffix(".geo"), g)
        save(
            path.with_suffix(".json"),
            sorted(
                set(
                    read(path.with_suffix(".json"))
                    + read(extension.with_suffix(".json"))
                )
            ),
        )
    save(path, d)
    extension.rename(extension.with_suffix(".ring"))


def reserve():
    key = "UTIDKootenai2"
    p = W / (key + ".plan")
    if not p.exists():
        return
    d = read(p)
    covered = {
        i
        for j, v in d["layouts"].items()
        if v["status"] == "pending_lidar"
        for i in j.split("+")
    }
    for j, v in d["layouts"].items():
        if v["status"] == "reserve" and set(j.split("+")) <= covered:
            v.update(status="pending_lidar", reserve=True)
    save(p, d)


def values():
    j = "47N01E033599"
    data = read(W / "values")
    records = m.post(
        m.source("Kootenai")[0],
        where="PIN='" + j + "'",
        outFields="PIN,Gross_Val",
        returnGeometry="false",
    )["features"]
    for r in records:
        data[r["attributes"]["PIN"]] = r["attributes"]["Gross_Val"]
    save(W / "values", data)


def publish():
    travel = read(W / "distances")
    values = read(W / "values")
    refs = read(W / "references")
    plans = []
    for path in sorted(W.glob("UTID*.plan")):
        with m.patch.object(m, "OUT", OUT):
            d = m.details(path.stem, read(path), travel, {})
        d["travel_km"] = travel[path.stem]
        d["source"] = refs.get(d["root"])
        for j, r in d.get("contacts", {}).items():
            if j in values:
                r.update(market=values[j], high_value=values[j] >= 1_000_000)
        for j, v in d["layouts"].items():
            if "return_m" in v:
                assert v["missing"] == 0 and v["status"] == "terrain short"
                assert all(
                    d["contacts"][i]["same"] and d["contacts"][i]["block"] == d["block"]
                    for i in j.split("+")
                )
        plans.append(d)
    rows = read(W / "land")
    for r in rows:
        for lot in r["lots"]:
            if lot["reason"] == "check":
                plan = next(d for d in plans if d["root"] == lot["parcel"])
                lot.update(block=plan["block"], reason=plan["reason"])
    features = read(OUT / "corridors.geojson")["features"]
    counts = Counter(v["land"] for v in rows)
    counts.update(
        {
            "nodes": len(nodes()),
            "corridors": len(features),
            "cited": sum("sources" in v["properties"] for v in features),
            "measured": sum(
                "return_m" in v for d in plans for v in d["layouts"].values()
            ),
        }
    )
    save(
        OUT / "index.json",
        {
            "regional_verdict": "SEARCH-GATE-2 (partial coverage)",
            "counts": counts,
            "top": rows,
            "blocks": plans,
            "ring": read(W / "ring"),
            "ski": read(W / "pins"),
            "idl": m.u.IDL,
            "sma": m.u.dd.top.SMA,
        },
    )
    save(OUT / "handoff.json", {})
    m.u.disk_sample()
    free = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    records = {
        k: {
            "url": m.edge.mt.AWS + k + "/" + native(k).name,
            "blocks": len(read(W / (k + ".jobs")))
            if (W / (k + ".jobs")).exists()
            else 0,
            "status": "projected"
            if (W / (k + ".projected")).exists()
            else "no_10m_window",
        }
        for k in sorted(tiles())
    }
    save(
        OUT / "meter.json",
        {
            "bytes": int((W / "bytes").read_text()),
            "minimum_free": min(free),
            "free_bytes": free,
            "tiles": records,
        },
    )
    print(counts)


def run():
    if not os.environ.get("SNOW_NEIGHBOUR_WORK") or (W.exists() and any(W.iterdir())):
        raise ValueError(
            "Set SNOW_NEIGHBOUR_WORK to a fresh dedicated scratch directory"
        )
    init()
    calibrate()
    prepare()
    download()
    for k in tiles():
        project_tile(k)
        if not (W / (k + ".projected")).exists():
            save(W / (k + ".unavailable"), "no_10m_window")
    sweep()
    rank()
    for x, y in patches():
        patchfile(x, y).unlink(missing_ok=True)
    land()
    blocks()
    ring()
    extra()
    extension()
    combine()
    reserve()
    values()
    m.distances()
    for p in sorted(W.glob("UTID*.plan")):
        m.gridjob(p.stem)
        m.measurements([p.stem])
    publish()


if __name__ == "__main__":
    run()
