"""Private Montana search on the same 10 m 5070 grid as #567."""

from snowrecon_mt_private91 import *
import ctypes, subprocess
from affine import Affine
from pathlib import Path
import rasterio as rio
from rasterio.warp import reproject, Resampling
from rasterio.features import geometry_mask
from scipy.spatial import cKDTree

W = BASE / "search"
rows = read(OUT / "union.json")["windows"]
ratio = l.v.r.CAL["corridor"]["calibration"]
threshold = 150 / ratio["p90"]


def inputs():
    global engine, tree, floors
    engine = ctypes.CDLL(str(W / "bound.so"))
    engine.bound.argtypes = [ctypes.c_int] * 2 + [ctypes.c_void_p] * 3
    engine.bound.restype = None
    engine.upper74.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 3 + [ctypes.c_void_p]
    engine.upper74.restype = None
    loc = []
    floors = []
    for st in ["MT", "WY"]:
        d = read(a.OUT / (st + ".json"))
        for i, j, k in d["nodes"]:
            val = d["fits"][k]["floor_m"]
            if val is not None:
                loc.append((i * 2000, j * 2000))
                floors.append(val)
    tree = cKDTree(loc)


def source(t):
    name = "USGS_13_" + t + ".tif"
    path = edge.mt.CACHE / "dem" / name
    return path if path.exists() else next(BASE.glob("*/dem/" + name), None)


def window(k):
    out = W / k
    if out.exists():
        return
    x, y = map(int, k.split("_"))
    t = Affine(10, 0, x * 12000 - 3000, 0, -10, y * 12000 + 15000)
    z = np.full((1800, 1800), np.nan, np.float32)
    for tile in sorted(rows[k]["tiles"]):
        with rio.open(source(tile)) as src:
            reproject(
                rio.band(src, 1),
                z,
                dst_crs=5070,
                dst_transform=t,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
                init_dest_nodata=False,
            )
    boundary = sh.box(t.c, t.f - 18000, t.c + 18000, t.f)
    polygons = []
    for i in range(x - 1, x + 2):
        for j in range(y - 1, y + 2):
            cell = f"{i}_{j}"
            if cell in rows and rows[cell]["area_m2"]:
                g = sh.from_wkb((BASE / "union" / cell).read_bytes())
                assert sp.source_hash(g) == rows[cell]["sha256"]
                polygons.extend(u.polygons(g.intersection(boundary)))
    polygons = [p for p in polygons if not p.is_empty]
    result = dict(
        paths=[], cells=int(np.isfinite(z[300:-300, 300:-300]).sum()), potential=0
    )
    if not polygons:
        save(out, result)
        return
    mask = geometry_mask(polygons, z.shape, t, invert=True).astype("uint8")
    mask[~np.isfinite(z)] = 0
    mask[[0, -1], :] = 0
    mask[:, [0, -1]] = 0
    low = np.full_like(z, np.nan)
    engine.bound(1800, z.size, z.ctypes.data, mask.ctypes.data, low.ctypes.data)
    starts = np.flatnonzero((z - low) >= threshold - 0.01)
    peaks = np.empty(2)
    good = {}
    for i in starts:
        iy, ix = divmod(int(i), 1800)
        if not (300 <= ix < 1500 and 300 <= iy < 1500):
            continue
        engine.upper74(z.ctypes.data, 1800, 1800, int(i), peaks.ctypes.data)
        if peaks[1] < 50:
            continue
        point = t * (ix + 0.5, iy + 0.5)
        floor = floors[tree.query(point)[1]]
        if peaks[0] - floor >= 150:
            good[int(i)] = (floor, float(peaks[0]), float(peaks[1]))
    result["potential"] = len(good)
    if not good:
        save(out, result)
        return
    # Any directed descent from a viable start stays within its maximum
    # possible drop divided by tan(15 degrees). Include extra edge cells.
    ids = np.array(list(good))
    yy, xx = np.divmod(ids, 1800)
    r = np.ceil((z.flat[ids] - low.flat[ids]) / 2.67949).astype(int) + 4
    x0, y0 = max(0, min(xx - r)), max(0, min(yy - r))
    x1, y1 = min(1800, max(xx + r)), min(1800, max(yy + r))
    p = sh.box(*(t * (x0, y1)), *(t * (x1, y0)))
    g = sh.union_all(u.polygons(sh.intersection(polygons, p)))
    digest = sp.source_hash(g)
    result["source_sha256"] = digest
    retained = {}
    for path in sp.paths(z, t, private=g, source_sha256=digest, min_drop=threshold):
        start = path["cells"][0]
        if start not in good:
            continue
        end = path["cells"][-1]
        if end in retained:
            continue
        point = t * (end % 1800 + 0.5, end // 1800 + 0.5)
        cell = f"{int(point[0]//12000)}_{int(point[1]//12000)}"
        if cell not in rows:
            continue
        retained[end] = dict(
            id=f"{k}.{end}",
            state="MT",
            line=path["cells"],
            drop_m=path["drop_m"],
            rank_m=path["drop_m"] * ratio["median"],
            floor_m=good[start][0],
            top_m=path["top_m"],
            bottom_m=path["bottom_m"],
            high_m=good[start][1],
            upper_m=good[start][2],
            group=rows[cell]["group"],
        )
    result["paths"] = list(retained.values())
    save(out, result)


def scan():
    W.mkdir(exist_ok=True)
    if not (W / "bound.so").exists():
        subprocess.run(
            [
                "clang++",
                "-std=c++17",
                "-O3",
                "-shared",
                "-fPIC",
                "-isysroot",
                "/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk",
                "scripts/snowrecon_gate74.cpp",
                "scripts/snowrecon_site91_bound.cpp",
                "-o",
                str(W / "bound.so"),
            ],
            check=True,
        )
    inputs()
    keys = sorted(
        [
            k
            for k, x in rows.items()
            if x["status"] == "full scan"
            and not (W / k).exists()
            and not set(sys.argv[2:]).intersection(x["tiles"])
            and all(source(t) for t in x["tiles"])
        ],
        key=lambda k: (rows[k]["group"] != "Crazies", -rows[k]["prior"]),
    )
    print(len(keys), flush=True)
    with ThreadPoolExecutor(3) as ex:
        for i, _ in enumerate(ex.map(window, keys)):
            if i % 25 == 0:
                print(i, flush=True)


def trim(tile, path):
    """Retain the original COG blocks for unprocessed seams, in scratch only."""
    import os
    from rasterio.warp import transform_bounds

    assert BASE in path.parents
    needed = [
        k
        for k, x in rows.items()
        if x["status"] == "full scan" and tile in x["tiles"] and not (W / k).exists()
    ]
    if not needed:
        path.unlink()
        return
    tmp = path.with_suffix(".trim")
    with rio.open(path) as ds:
        bounds = [
            ds.window(*transform_bounds(5070, ds.crs, *box(k).buffer(3200).bounds))
            for k in needed
        ]
        chunks = []
        for (j, i), block in ds.block_windows(1):
            if any(rio.windows.intersect(w, block) for w in bounds):
                offset = int(ds.get_tag_item(f"BLOCK_OFFSET_{i}_{j}", "TIFF", 1) or 0)
                size = int(ds.get_tag_item(f"BLOCK_SIZE_{i}_{j}", "TIFF", 1) or 0)
                if size:
                    chunks.append((offset, size))
    if sum(s for _, s in chunks) > path.stat().st_blocks * 512 * 0.82:
        return
    with tmp.open("wb") as dst, path.open("rb") as src:
        dst.truncate(path.stat().st_size)
        dst.write(src.read(524288))
        for off, size in chunks:
            src.seek(off)
            dst.seek(off)
            dst.write(src.read(size))
    tmp.replace(path)


def acquire(tile, w):
    """Download only original COG blocks intersecting outstanding buffered windows."""
    import os, requests
    from rasterio.warp import transform_bounds

    keys = [
        k
        for k, x in rows.items()
        if x["status"] == "full scan" and tile in x["tiles"] and not (W / k).exists()
    ]
    if not keys:
        return
    file = w / "dem" / ("USGS_13_" + tile + ".tif")
    tmp = file.with_suffix(".part")
    url = edge.mt.AWS + tile + "/" + file.name
    l.guard()
    h = requests.head(url, timeout=30)
    if h.status_code == 404:
        save(w / (tile + ".missing"), dict(url=url, status=404, date=l.day))
        return
    h.raise_for_status()
    size = int(h.headers["Content-Length"])
    stamps = w / (tile + ".ranges")
    have = (
        set(stamps.read_text().splitlines())
        if stamps.exists() and tmp.exists()
        else set()
    )
    with tmp.open("a+b") as f:
        f.truncate(size)
    with tmp.open("r+b") as f:

        def part(pair):
            start, end = pair
            key = f"{start}-{end}"
            if key in have:
                return
            for i in range(3):
                l.guard()
                l.n.locked_reserve(end - start)
                try:
                    with requests.get(
                        url,
                        headers={"Range": f"bytes={start}-{end-1}"},
                        timeout=65,
                        stream=True,
                    ) as res:
                        assert (
                            res.status_code == 206
                            and res.headers["Content-Range"]
                            == f"bytes {start}-{end-1}/{size}"
                        )
                        assert os.pwrite(f.fileno(), res.content, start) == end - start
                    with stamps.open("a") as log:
                        print(key, file=log)
                    return
                except requests.RequestException:
                    if i == 2:
                        raise

        part((0, 524288))
        spans = []
        with rio.open(tmp) as ds:
            assert ds.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
            bounds = [
                ds.window(*transform_bounds(5070, ds.crs, *box(k).buffer(3200).bounds))
                for k in keys
            ]
            for (j, i), block in ds.block_windows(1):
                if any(rio.windows.intersect(q, block) for q in bounds):
                    off = int(ds.get_tag_item(f"BLOCK_OFFSET_{i}_{j}", "TIFF", 1) or 0)
                    length = int(ds.get_tag_item(f"BLOCK_SIZE_{i}_{j}", "TIFF", 1) or 0)
                    if length:
                        spans.append((off, off + length))
        chunks = []
        for start, end in sorted(spans):
            if (
                chunks
                and start - chunks[-1][1] < 25000
                and end - chunks[-1][0] < 12 * 2**20
            ):
                chunks[-1] = (chunks[-1][0], end)
            else:
                chunks.append((start, end))
        print(tile, len(keys), len(chunks), sum(b - a for a, b in chunks), flush=True)
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(part, chunks))
    tmp.replace(file)


def stage():
    import os

    folder = sys.argv[2]
    w = setup(folder)
    inputs()
    l.v.r.W = w
    for tile in sys.argv[3:]:
        if source(tile) is None:
            l.guard()
            acquire(tile, w)
            if not source(tile):
                continue
        keys = [
            k
            for k, x in rows.items()
            if tile in x["tiles"]
            and x["status"] == "full scan"
            and not (W / k).exists()
            and all(source(t) for t in x["tiles"])
        ]
        print(tile, len(keys), flush=True)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(window, keys))
        for path in BASE.glob("*/dem/USGS_13_*.tif"):
            t = path.stem.split("_")[-1]
            if t == tile or any(t in rows[k]["tiles"] for k in keys):
                trim(t, path)
        print(tile, l.free(), flush=True)


def shortlist():
    from collections import defaultdict
    from snowrecon_gate2_private import feature

    groups = defaultdict(Counter)
    windows = {}
    bygroup = defaultdict(dict)
    for k, x in rows.items():
        c = groups[x["group"]]
        c["prior"] += x["prior"]
        path = W / k
        if not path.exists():
            c[x["status"] if x["status"] != "full scan" else "pending DEM"] += 1
            continue
        data = read(path)
        c["traversed"] += 1
        windows[k] = {
            **{a: b for a, b in data.items() if a != "paths"},
            "paths": len(data["paths"]),
        }
        for v in data["paths"]:
            group = bygroup[v["group"]]
            i, j = map(int, k.split("_"))
            ey, ex = divmod(v["line"][-1], 1800)
            endpoint = (i * 1200 + ex, j * 1200 + ey)
            if endpoint not in group or group[endpoint]["drop_m"] < v["drop_m"]:
                group[endpoint] = v
    queue = []
    sg = read(l.US / "sweetgrass/sweetgrass.json")["card"]
    p = transform(edge.xy, sh.geometry.shape(sg["geometry"]))
    control = None
    with gzip.GzipFile(str(OUT / "paths.jsonl.gz"), "wb", mtime=0) as archive:
        for g, points in sorted(bygroup.items()):
            groups[g]["s2p"] = len(points)
            for rank, v in enumerate(
                sorted(points.values(), key=lambda x: (-x["rank_m"], x["id"])), 1
            ):
                v["rank"] = rank
                if g == "Crazies" and not control:
                    check = feature(v.copy())
                    if p.covers(
                        transform(edge.xy, sh.geometry.shape(check["geometry"]))
                    ):
                        control = dict(
                            path=v["id"],
                            rank=rank,
                            lots=sg["parcel"].split("+"),
                            source="docs/snowrecon_us/sweetgrass/sweetgrass.json",
                            drop_m=v["drop_m"],
                            native_m=482.558837890625,
                            terrain="steep terrain review",
                        )
                v["selection"] = (
                    "top 40"
                    if rank <= 40 and g != "Other MT"
                    else "outside group shortlist"
                )
                if v["selection"] == "top 40":
                    groups[g]["selected"] += 1
                    queue.append(feature(v.copy()))
                archive.write((json.dumps(v, separators=(",", ":")) + "\n").encode())
    assert control
    save(OUT / "regional.json", dict(control=control, groups=groups, windows=windows))
    save(OUT / "queue.geojson", dict(type="FeatureCollection", features=queue))
    print(groups, control, flush=True)


def fetch():
    w = setup(sys.argv[2])
    for tile in sys.argv[3:]:
        if not source(tile):
            acquire(tile, w)


if __name__ == "__main__":
    globals()[sys.argv[1]]()
