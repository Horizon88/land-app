"""Shared SnowRecon Terrarium and GSI tile loading and elevation grids."""
import io
import math
import os
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request

import numpy as np
from PIL import Image

if __package__:
    from .snowrecon_aerial import bbox, tile_xy
else:
    from snowrecon_aerial import bbox, tile_xy

UA = "land-app snowrecon slope"
W_KM, H_KM = 0.35, 0.22
Z = 15
GSI = "https://cyberjapandata.gsi.go.jp/xyz/{layer}/{z}/{x}/{y}.png"
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def fetch(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                raise
            last = e
            time.sleep(0.35 * (i + 1))
    raise last


_raw = {}
_lock = threading.Lock()


def raw_tile(url):
    with _lock:
        if url in _raw:
            return _raw[url]
    # Existing offline cache uses layer-z-x-y.png and empty files for 404s.
    cache = os.environ.get("SNOWRECON_DEM_CACHE")
    path = Path(cache) / "-".join(url.split("/")[-4:]) if cache else None
    if path and path.exists():
        data = path.read_bytes() or None
    else:
        if path:
            print("Fetching missing DEM tile", url, flush=True)
        try:
            data = fetch(url, tries=3)
        except Exception:
            data = None
    with _lock:
        _raw[url] = data
    return data


def png_array(url):
    data = raw_tile(url)
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as tile:
            if tile.size == (256, 256):
                return np.asarray(tile.convert("RGB"))
    except (OSError, ValueError):
        pass
    return None


def decode_gsi(arr):
    r = arr[:, :, 0].astype(np.int32)
    g = arr[:, :, 1].astype(np.int32)
    b = arr[:, :, 2].astype(np.int32)
    x = (r << 16) + (g << 8) + b
    elev = np.where(x >= 8388608, (x - 16777216) * 0.01, x * 0.01).astype(np.float64)
    elev[(r == 128) & (g == 0) & (b == 0)] = np.nan
    return elev


def decode_terrarium(arr):
    r = arr[:, :, 0].astype(np.float64)
    g = arr[:, :, 1].astype(np.float64)
    b = arr[:, :, 2].astype(np.float64)
    return r * 256.0 + g + b / 256.0 - 32768.0


def window(lat, lon, z):
    minlon, minlat, maxlon, maxlat = bbox(lat, lon, W_KM, H_KM)
    x0, y_top = tile_xy(maxlat, minlon, z)
    x1, y_bot = tile_xy(minlat, maxlon, z)
    tx0, ty0 = math.floor(x0) - 1, math.floor(y_top) - 1
    tx1, ty1 = math.floor(x1) + 1, math.floor(y_bot) + 1
    return tx0, ty0, tx1, ty1, x0, y_top, x1, y_bot


def stitch(urls_for_tile, tx0, ty0, tx1, ty1, decode):
    h = (ty1 - ty0 + 1) * 256
    w = (tx1 - tx0 + 1) * 256
    elev = np.full((h, w), np.nan, np.float64)
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            arr = png_array(urls_for_tile(tx, ty))
            if arr is None:
                continue
            block = decode(arr)
            y0, x0 = (ty - ty0) * 256, (tx - tx0) * 256
            elev[y0 : y0 + 256, x0 : x0 + 256] = block
    return elev


def japan_elev(lat, lon):
    tx0, ty0, tx1, ty1, x0, y_top, x1, y_bot = window(lat, lon, Z)
    elev = np.full(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.nan)
    fill_dem10(elev, tx0, ty0, tx1, ty1)
    fine = stitch(
        lambda tx, ty: GSI.format(layer="dem5a_png", z=Z, x=tx, y=ty),
        tx0, ty0, tx1, ty1, decode_gsi,
    )
    use = np.isfinite(fine)
    elev[use] = fine[use]
    return elev, (x0, y_top, x1, y_bot, tx0, ty0)


def quad_from_z14(arr, tx, ty):
    """256px of a z=15 tile from the matching half of a z=14 DEM, nearest."""
    e = decode_gsi(arr)
    r0, c0 = (ty % 2) * 128, (tx % 2) * 128
    src = e[r0 : r0 + 128, c0 : c0 + 128]
    return np.repeat(np.repeat(src, 2, axis=0), 2, axis=1)


def fill_dem10(elev, tx0, ty0, tx1, ty1):
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            arr = png_array(GSI.format(layer="dem_png", z=Z - 1, x=tx // 2, y=ty // 2))
            if arr is None:
                continue
            up = quad_from_z14(arr, tx, ty)
            y0, x0 = (ty - ty0) * 256, (tx - tx0) * 256
            block = elev[y0 : y0 + 256, x0 : x0 + 256]
            miss = ~np.isfinite(block)
            block[miss] = up[miss]
            elev[y0 : y0 + 256, x0 : x0 + 256] = block


def montana_elev(lat, lon):
    tx0, ty0, tx1, ty1, x0, y_top, x1, y_bot = window(lat, lon, Z)
    elev = stitch(
        lambda tx, ty: TERRARIUM.format(z=Z, x=tx, y=ty),
        tx0, ty0, tx1, ty1, decode_terrarium,
    )
    if np.isfinite(elev).mean() < 0.5:
        # Drop a zoom and expand each parent tile into the z=15 grid.
        elev[:] = np.nan
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                arr = png_array(TERRARIUM.format(z=Z - 1, x=tx // 2, y=ty // 2))
                if arr is None:
                    continue
                e = decode_terrarium(arr)
                r0, c0 = (ty % 2) * 128, (tx % 2) * 128
                up = np.repeat(np.repeat(e[r0 : r0 + 128, c0 : c0 + 128], 2, 0), 2, 1)
                y0, x0p = (ty - ty0) * 256, (tx - tx0) * 256
                elev[y0 : y0 + 256, x0p : x0p + 256] = up
    return elev, (x0, y_top, x1, y_bot, tx0, ty0)


def slope_deg(elev, lat, z):
    m = 156543.03392 * math.cos(math.radians(lat)) / (2 ** z)
    gy, gx = np.gradient(elev, m)
    return np.degrees(np.arctan(np.hypot(gx, gy)))
