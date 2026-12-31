"""One-metre, ground-only control of the 14 missing Jefferson analysis cells."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from snowrecon_rule10_us34 import W, get, read, save

PDAL = Path("~/.cache/snowrecon/pdal-env/bin/pdal").expanduser()
SRC = Path("data/snowrecon_us_nv_mt_lidar")
KEY = "FSE-28-MT-BC5A753D7453A623"


def centers():
    grid = read(SRC / "sources.json")["grids"]["28"]
    assert grid["grid_m"] == 3 and grid["epsg"] == 32612
    a, _, _, d = grid["bounds"]
    return np.array(
        [
            (a + 3 * j + 1.5, d - 3 * i - 1.5)
            for i, j in read(SRC / "results.json")["top"][KEY]["missing_grid_indices"]
        ]
    )


def guard(extra=0):
    import time

    for _ in range(120):
        free = shutil.disk_usage(W).free
        if free >= 5 * 2**30 + extra:
            return free
        time.sleep(5)
    raise RuntimeError("disk guard")


def laz_bytes(r):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock

    import requests

    lock = Lock()
    meter = W / "bytes"
    size = r["sizeInBytes"]

    def fetch(start):
        end = min(start + 2097152, size) - 1
        guard(5000000)
        with requests.get(
            r["downloadURL"],
            headers={"Range": f"bytes={start}-{end}"},
            stream=True,
            timeout=90,
        ) as response:
            if (
                response.status_code != 206
                or response.headers.get("Content-Range")
                != f"bytes {start}-{end}/{size}"
            ):
                raise ValueError("LAZ range unsupported")
            data = response.content
            with lock:
                meter.write_text(str(int(meter.read_text()) + len(data)))
            if len(data) != end - start + 1:
                raise ValueError("LAZ length")
            return data

    with ThreadPoolExecutor(6) as pool:
        return b"".join(pool.map(fetch, range(0, size, 2097152)))


def extract():
    query = read(SRC / "sources.json")["montana"]["28"]["lpc"]["query"]
    guard()
    items = json.loads(get(query["url"], query["params"]))["items"]
    if (
        int((W / "bytes").read_text())
        + sum(
            r["sizeInBytes"]
            for r in items
            if r["title"].split()[-1] in ("w1326000n648000", "w1329000n648000")
        )
        > 350000000
    ):
        raise RuntimeError("point cloud budget")
    for r in items:
        tile = r["title"].split()[-1]
        if tile not in ("w1326000n648000", "w1329000n648000"):
            continue
        target = W / (tile + ".csv")
        if target.exists():
            continue
        free = guard(r["sizeInBytes"] + 5000000)
        path = W / (tile + ".laz")
        data = laz_bytes(r)
        print(tile, len(data), flush=True)
        if len(data) != r["sizeInBytes"]:
            raise ValueError("LAZ size")
        guard(len(data) + 5000000)
        path.write_bytes(data)
        try:
            meta = json.loads(
                subprocess.check_output([PDAL, "info", "--metadata", path])
            )["metadata"]
            print(meta["srs"]["proj4"], meta["minz"], meta["maxz"], flush=True)
            save(
                W / (tile + ".meta"),
                {
                    "url": r["downloadURL"],
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "srs": meta["srs"]["proj4"],
                    "free_bytes": free,
                },
            )
            pipeline = [
                str(path),
                {"type": "filters.expression", "expression": "Classification == 2"},
                {"type": "filters.reprojection", "out_srs": "EPSG:32612"},
                {
                    "type": "filters.crop",
                    "bounds": [
                        f"([{x - 11},{x + 11}],[{y - 11},{y + 11}])"
                        for x, y in centers()
                    ],
                },
                {
                    "type": "writers.text",
                    "filename": str(target.with_suffix(".part")),
                    "order": "X,Y,Z,Classification",
                    "keep_unspecified": False,
                    "precision": 6,
                },
            ]
            subprocess.run(
                [PDAL, "pipeline", "--stdin"],
                input=json.dumps(pipeline).encode(),
                check=True,
            )
            target.with_suffix(".part").replace(target)
        finally:
            path.unlink()


def native():
    import struct
    import zlib
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock

    import rasterio as rio
    import requests
    from rasterio.warp import transform_bounds

    lock = Lock()
    meter = W / "native_bytes"
    if not meter.exists():
        meter.write_text("0")

    def part(start, size):
        for attempt in range(3):
            guard(10000000)
            with requests.get(
                t["url"],
                headers={"Range": f"bytes={start}-{start + size - 1}"},
                stream=True,
                timeout=90,
            ) as r:
                if (
                    r.status_code != 206
                    or r.headers.get("Content-Range")
                    != f"bytes {start}-{start + size - 1}/{t['archive_bytes']}"
                ):
                    continue
                raw = r.content
                with lock:
                    total = int(meter.read_text()) + len(raw)
                    meter.write_text(str(total))
                    if total > 1350000000:
                        raise RuntimeError("transfer budget")
                if len(raw) == size:
                    return raw
        raise ValueError("range")

    for t in read(SRC / "sources.json")["tiles"]:
        if not any(k in t["id"] for k in ["46112a1_", "45112h1_"]):
            continue
        dest = W / Path(t["id"]).name
        if dest.exists():
            continue
        head = part(t["offset"], 1024)
        length, extra = struct.unpack_from("<HH", head, 26)
        assert head[30 : 30 + length].decode() == t["id"]
        offset = t["offset"] + 30 + length + extra
        step = 8388608
        size = t["compressed"]

        def chunk(i, offset=offset, step=step, size=size):
            return part(offset + i, min(step, size - i))

        with rio.io.MemoryFile() as mem, ThreadPoolExecutor(8) as pool:
            dec = zlib.decompressobj(-15)
            crc = 0
            for i, data in enumerate(pool.map(chunk, range(0, size, step))):
                out = dec.decompress(data)
                crc = zlib.crc32(out, crc)
                mem.write(out)
                if i % 10 == 0:
                    print(dest.name, i, flush=True)
            assert dec.eof and crc == t["crc"] and mem.tell() == t["bytes"]
            with mem.open() as src:
                pts = centers()
                bounds = transform_bounds(
                    32612, src.crs, *(pts.min(axis=0) - 25), *(pts.max(axis=0) + 25)
                )
                win = (
                    rio.windows.from_bounds(*bounds, src.transform)
                    .round_offsets()
                    .round_lengths()
                    .intersection(rio.windows.Window(0, 0, src.width, src.height))
                )
                with rio.open(
                    dest,
                    "w",
                    driver="GTiff",
                    width=int(win.width),
                    height=int(win.height),
                    count=1,
                    dtype="float32",
                    crs=src.crs,
                    transform=src.window_transform(win),
                    nodata=src.nodata,
                ) as dst:
                    dst.write(src.read(1, window=win), 1)


def idw(points, xy):
    ground = points[(points[:, 3] == 2) & np.isfinite(points[:, :3]).all(axis=1)]
    heights = np.full(len(xy), np.nan)
    counts = np.zeros(len(xy), int)
    for i, ids in enumerate(cKDTree(ground[:, :2]).query_ball_point(xy, 1.0)):
        counts[i] = len(ids)
        if not ids:
            continue
        d = np.linalg.norm(ground[ids, :2] - xy[i], axis=1)
        z = ground[ids, 2]
        heights[i] = (
            np.mean(z[d == 0]) if np.any(d == 0) else np.average(z, weights=d**-2)
        )
    return heights, counts


def gate(counts, errors):
    return bool(
        len(counts) == 14
        and min(counts) > 0
        and len(errors) > 0
        and np.all(np.abs(errors) <= 0.5)
    )


def control():
    import rasterio as rio
    from pyproj import Transformer
    from rasterio.merge import merge

    assert len(list(W.glob("w*.csv"))) == 2
    pts = np.concatenate(
        [np.loadtxt(p, delimiter=",", skiprows=1) for p in sorted(W.glob("w*.csv"))]
    )
    assert set(pts[:, 3]) == {2}
    sources = [read(p) for p in sorted(W.glob("w*.meta"))]
    assert len(sources) == 2 and all("+vunits=ft" in s["srs"] for s in sources)
    # Horizontal reprojection leaves native international-foot heights unchanged.
    pts[:, 2] *= 0.3048
    xy = centers()
    values, counts = idw(pts, xy)
    with (
        rio.open(W / "46112a1_HFDEM.tif") as north,
        rio.open(W / "45112h1_HFDEM.tif") as south,
    ):
        z, tr = merge([north, south], nodata=np.nan)
        project = Transformer.from_crs(32612, north.crs, always_xy=True)
    offsets = np.array(
        [(x, y) for x in range(-10, 11) for y in range(-10, 11) if x or y]
    )
    detail = []
    errors = []
    aligned_errors = []
    for center, value, count in zip(xy, values, counts):
        sample = offsets + center
        lpc, _ = idw(pts, sample)
        x, y = ~tr * project.transform(*sample.T)
        dem = z[0, np.floor(y).astype(int), np.floor(x).astype(int)]
        # Secondary check at the native pixel centers, avoiding pixel-center offsets.
        pixel_xy = np.array(
            project.transform(
                *(tr * (np.floor(x) + 0.5, np.floor(y) + 0.5)), direction="INVERSE"
            )
        ).T
        # Keep the full 1 m support inside the original 11 m acquisition padding.
        within = np.max(np.abs(pixel_xy - center), axis=1) <= 10
        aligned, _ = idw(pts, pixel_xy[within])
        delta_native = aligned - dem[within]
        delta_native = delta_native[np.isfinite(delta_native)]
        aligned_errors.extend(delta_native)
        ok = np.isfinite(dem) & np.isfinite(lpc)
        diff = (lpc - dem)[ok]
        if not len(diff):
            raise ValueError("empty control")
        errors.extend(diff)
        detail.append(
            {
                "center_utm12_m": center.tolist(),
                "ground_returns": int(count),
                "ground_m": float(value) if count else None,
                "common_controls": len(diff),
                "aligned_count": len(delta_native),
                "aligned_outside_half_m": int(sum(np.abs(delta_native) > 0.5)),
                "native_valid": int(np.isfinite(dem).sum()),
                "lpc_valid": int(np.isfinite(lpc).sum()),
                "max_abs_m": float(np.max(np.abs(diff))),
                "outside_half_m": int(np.sum(np.abs(diff) > 0.5)),
            }
        )
    delta = np.abs(errors)
    result = {
        "id": KEY,
        "gate_passed": gate(counts, errors),
        "missing_ground": int(sum(counts == 0)),
        "common_controls": len(delta),
        "outside_half_m": int(sum(delta > 0.5)),
        "max_abs_m": float(max(delta)),
        "median_abs_m": float(np.median(delta)),
        "aligned_controls": len(aligned_errors),
        "aligned_max_abs_m": float(max(np.abs(aligned_errors))),
        "aligned_outside_half_m": int(sum(np.abs(aligned_errors) > 0.5)),
        "cells": detail,
        "sources": sources,
    }
    print({k: v for k, v in result.items() if k not in ("cells", "sources")})
    save(W / "control", result)


def publish():
    r = read(W / "control")
    if r["gate_passed"]:
        raise ValueError("requires full route evaluation before publication")
    r.update(
        status="pending_final",
        vertical_unit_to_m=0.3048,
        query_date="2026-12-31",
        radius_m=1,
        ring_cells=10,
        grid_epsg=32612,
    )
    save(SRC / "jefferson.json", r)
    ui = Path("docs/snowrecon_us/lidar-ept.json")
    data = read(ui)
    data[KEY] = [
        f"Jefferson · 1 m lidar pending final verification. {r['missing_ground']}/14 seam cells lack ground returns within 1 m.",
        f"Same-project control · {r['outside_half_m']} of {r['common_controls']} comparisons exceed 0.5 m. Maximum absolute difference {r['max_abs_m']} m. No cells filled. No terrain decision.",
    ]
    save(ui, data)


if __name__ == "__main__":
    import sys

    W.mkdir(parents=True, exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    {"points": extract, "native": native, "control": control, "publish": publish}[
        sys.argv[1]
    ]()
