"""Reproducible aspect measurements from complete GSI and USGS elevation grids."""

import hashlib, json, math
from functools import lru_cache
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
import shapely as sh
from shapely.geometry import shape
import snowrecon_core as core
from snowrecon_dem import GSI
from snowrecon_snodas import DEM
from snowrecon_inputs import ROOT

CACHE = Path.home() / ".cache/snowrecon/story"
SCALE = math.pi * 6378137
JP_STEP = SCALE * 2 / (256 * 2**15)
US_STEP = 1 / 3600
SIZE = 480


def geometries(rows):
    base = {}
    for f in ("data/snowrecon_outlines.geojson", "docs/snowrecon_plots.geojson"):
        base.update(
            {
                x["properties"]["id"]: x["geometry"]
                for x in json.loads((ROOT / f).read_bytes())["features"]
            }
        )
    for tab, deck in rows:
        for pid, lat, lon, g, *_ in deck:
            if tab == "bitterroot":
                g = json.loads((ROOT / "docs/bitterroot" / (pid + ".json")).read_bytes())["plot"]
            g = g or base.get(pid)
            yield pid, tab, sh.make_valid(shape(g)) if g else None


def keys(g, zoom=15):
    if g is None:
        return []
    left, bottom, right, top = g.bounds
    if left > 0:
        x, y = core.tile_xy(top, left, zoom)
        X, Y = core.tile_xy(bottom, right, zoom)
        return [
            ("jp" if zoom == 15 else "fine", i, j)
            for i in range(math.floor(x - 1 / 256), math.floor(X + 1 / 256) + 1)
            for j in range(math.floor(y - 1 / 256), math.floor(Y + 1 / 256) + 1)
        ]
    step = US_STEP * SIZE
    return [
        ("us", i, j)
        for i in range(math.floor((left - US_STEP) / step), math.floor((right + US_STEP) / step) + 1)
        for j in range(math.floor((-top - US_STEP) / step), math.floor((-bottom + US_STEP) / step) + 1)
    ]


def source(k):
    region, i, j = k
    if region == "jp":
        return GSI.format(layer="dem5a_png", z=15, x=i, y=j)
    if region == "fine":
        return GSI.format(layer="dem1a_png", z=17, x=i, y=j)
    bounds = [x * US_STEP * SIZE for x in (i, -j - 1, i + 1, -j)]
    return (
        DEM
        + "?"
        + urlencode(
            dict(
                bbox=",".join(map(str, bounds)),
                bboxSR=4326,
                imageSR=4326,
                size=f"{SIZE},{SIZE}",
                format="tiff",
                pixelType="F32",
                f="image",
                interpolation="RSP_BilinearInterpolation",
            )
        )
    )


def path(k):
    return CACHE / ("-".join(map(str, k)) + (".png" if k[0] != "us" else ".tif"))


def acquire(k):
    p = path(k)
    if p.exists():
        return
    try:
        with urlopen(source(k), timeout=35) as f:
            data = f.read()
        if data[:2] not in (b"II", b"MM", b"\x89P"):
            raise ValueError(data[:40])
        p.write_bytes(data)
    except HTTPError as e:
        if e.code == 404:
            p.write_bytes(b"")
        else:
            print(k, e.code, flush=True)
    except Exception as e:
        print(k, str(e)[:80], flush=True)


def fetch(rows):
    pending = {}
    for pid, tab, g in sorted(
        geometries(rows),
        key=lambda x: (
            x[0] not in ("HON-010", "MT-4794AFC2C63919B1", "HB-001"),
            not x[0].startswith("HON-"),
            x[2] is None or x[2].centroid.x < 0,
        ),
    ):
        pending.update(dict.fromkeys(keys(g)))
    print("tiles", len(pending), flush=True)
    with ThreadPoolExecutor(5) as pool:
        for i, _ in enumerate(pool.map(acquire, pending)):
            if i % 100 == 0:
                print(i, flush=True)


@lru_cache(96)
def grid(k):
    p = path(k)
    if not p.exists() or not p.stat().st_size:
        return None
    if k[0] != "us":
        return core.read_tile(p, japan=True)
    with rasterio.open(p) as src:
        x, y = k[1:]
        if src.crs.to_epsg() != 4326 or not src.transform.almost_equals(
            from_origin(x * US_STEP * SIZE, -y * US_STEP * SIZE, US_STEP, US_STEP), precision=1e-9
        ):
            raise ValueError(k)
        return src.read(1, masked=True).filled(np.nan)


def stats(z, mask, dx, dy):
    if not mask.any():
        return None
    gy, gx = np.gradient(z, dy, dx)
    if not np.isfinite((gx + gy + z)[mask]).all():
        return None
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    usable = mask & (slope >= 15) & (slope <= 35)
    if not usable.any():
        return None
    theta = np.arctan2(-gx[usable], gy[usable])
    mean = np.exp(1j * theta).mean()
    if abs(mean) < 1e-10:
        return None
    deg = round(float(np.degrees(np.angle(mean))) % 360, 1) % 360
    idx = int((deg + 22.5) // 45) % 8
    cells = (np.degrees(theta) + 22.5) % 360 // 45
    return dict(
        degrees=deg,
        octant="N NE E SE S SW W NW".split()[idx],
        share=round(float((cells == idx).mean()) * 100, 1),
        cells=len(theta),
    )


def aspect(g, zoom=15):
    tiles = keys(g, zoom)
    if not tiles or any(grid(k) is None for k in tiles):
        return None
    region, i, j = tiles[0]
    n = 256 if region != "us" else SIZE
    z = np.full(((tiles[-1][2] - j + 1) * n, (tiles[-1][1] - i + 1) * n), np.nan)
    for k in tiles:
        x, y = (k[1] - i) * n, (k[2] - j) * n
        z[y : y + n, x : x + n] = grid(k)
    lat = g.centroid.y
    if region != "us":
        step = JP_STEP / (2 ** (zoom - 15))
        tx = from_origin(i * n * step - SCALE, SCALE - j * n * step, step, step)
        g = core.to_metres(g, 3857)
        factor = 16 if zoom == 17 else 4
        block = z.reshape(z.shape[0] // factor, factor, z.shape[1] // factor, factor)
        count = np.isfinite(block).sum(axis=(1, 3))
        z = np.divide(
            np.nansum(block, axis=(1, 3)), count, out=np.full(count.shape, np.nan), where=count > 0
        )
        tx = tx * tx.scale(factor, factor)
        dx = dy = step * factor * math.cos(math.radians(lat))
    else:
        tx = from_origin(i * n * US_STEP, -j * n * US_STEP, US_STEP, US_STEP)
        from snowrecon_access import GEOD

        dx = GEOD.inv(0, lat, US_STEP, lat)[2]
        dy = GEOD.inv(0, lat, 0, lat + US_STEP)[2]
    mask = geometry_mask([g], z.shape, tx, invert=True)
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        return None
    result = stats(z, mask, dx, dy)
    if result:
        result.update(
            source={"jp": "DEM5A", "fine": "DEM1A", "us": "3DEP"}[region],
            dx=round(dx, 2),
            dy=round(dy, 2),
        )
        if region != "us":
            result["partial_blocks"] = int((count[mask] < factor**2).sum())
    return result
