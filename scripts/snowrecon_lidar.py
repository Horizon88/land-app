"""Native GSI DEM1A coverage and relief, metric grids for terrain and tracks."""
import hashlib
import math
import os
from pathlib import Path
from urllib.error import HTTPError

import numpy as np
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
import shapely as sh

import snowrecon_core as core
import snowrecon_dem as dem
import snowrecon_terrain as terrain


def load(x, y, z):
    # The shared loader reads the offline cache but does not populate it.
    folder = os.environ.get("SNOWRECON_DEM_CACHE")
    path = Path(folder) / f"dem1a_png-{z}-{x}-{y}.png" if folder else None
    url = dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y)
    tile = core.dem_tile(x, y, z, layer="dem1a_png")
    if tile is None:
        if path and path.exists() and not path.stat().st_size:
            return None
        try:
            dem.fetch(url)
        except HTTPError as exc:
            if exc.code != 404:
                raise
        else:
            raise ValueError(f"unreadable DEM1A tile {x}/{y}")
    if path and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(dem.raw_tile(url) if tile is not None else b"")
    return tile


def tile_bounds(g, z):
    # Include the gradient halo in both prefetch and verification.
    west, south, east, north = g.buffer(.0004).bounds
    left, top = map(int, core.tile_xy(north, west, z))
    right, bottom = map(int, core.tile_xy(south, east, z))
    return left, top, right, bottom


def prefetch(g):
    """Warm the shared tile cache before serial surface assembly."""
    from concurrent.futures import ThreadPoolExecutor
    left, top, right, bottom = tile_bounds(g, 17)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda xy: load(*xy, 17) is not None,
                      ((x, y) for y in range(top, bottom+1) for x in range(left, right+1))))


def surface(g):
    z = 17
    left, top, right, bottom = tile_bounds(g, z)
    raw = np.full(((bottom-top+1)*256, (right-left+1)*256), np.nan)
    digest = hashlib.sha256()
    total = count = 0
    low, high = np.inf, -np.inf
    offset = (np.arange(256) + .5) / 256
    sh.prepare(g)
    for y in range(top, bottom+1):
        for x in range(left, right+1):
            tile = load(x, y, z)
            digest.update(f"{z}/{x}/{y}:".encode())
            digest.update(b"404" if tile is None else tile.astype("<f8", copy=False).tobytes())
            lon = (x + offset) * 360 / 2**z - 180
            lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + offset) / 2**z))))
            mask = sh.contains_xy(g, lon[None, :], lat[:, None])
            total += int(mask.sum())
            if tile is not None:
                values = tile[mask & np.isfinite(tile)]
                if values.size:
                    count += values.size
                    low, high = min(low, values.min()), max(high, values.max())
                i, j = (y-top)*256, (x-left)*256
                raw[i:i+256, j:j+256] = tile
    size = 2 * math.pi * 6378137
    pixel = size / 2**(z+8)
    src = from_origin(size*(left/2**z-.5), size*(.5-top/2**z), pixel, pixel)
    relief = round(float(high-low), 2) if count else None
    return raw, src, count / total if total else 0, relief, digest.hexdigest()


def resample(g, raw, src, step):
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    w, s, e, n = local.bounds
    x, y = math.floor(w/step)-1, math.ceil(n/step)+1
    dst = from_origin(x*step, y*step, step, step)
    grid = np.full((y-math.floor(s/step)+1, math.ceil(e/step)-x+1), np.nan)
    reproject(raw, grid, src_transform=src, src_crs=3857, dst_transform=dst, dst_crs=crs,
              src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
    inside = rasterize([local], out_shape=grid.shape, transform=dst).astype(bool)
    return grid, dst, inside


def dem1a_grid(geom, res_m=3):
    raw, src, ratio, _, _ = surface(geom)
    grid, transform, _ = resample(geom, raw, src, res_m)
    return grid, transform, ratio


def diagnose(grid, inside, step, *, evidence=None):
    metrics, masks = terrain.diagnose(grid, inside, step, "DEM1A")
    if not metrics:
        return None, None
    if evidence is not None:
        evidence["return_mask"] = masks["return"]
    heights = grid[masks["return"]]
    return metrics, float(np.ptp(heights)) if heights.size else 0.0


def verify(geom, *, graded=None, graded_within=None, evidence=None):
    raw, src, ratio, relief, digest = surface(geom)
    result = dict(coverage_ratio=ratio, terrain_basis="dem5a (no lidar)", dem1a_sha256=digest,
                  relief_1a=relief, return_1a=None, steep_1a=None, sustained_1a=None, graded_1a=None)
    if ratio != 1:
        return result
    grid, dst, inside = resample(geom, raw, src, 3)
    metrics, span = diagnose(grid, inside, 3, evidence=evidence)
    if not metrics:
        return result
    result.update(terrain_basis="dem1a", return_1a=span,
                  steep_1a=metrics["steep_max_run_m"], sustained_1a=bool(metrics["steep_sustained"]))
    if evidence is not None:
        evidence.update(grid=grid, dst=dst, inside=inside, metrics=metrics)
    if graded:
        def inverse(coords):
            xy = dst * tuple(coords.T)
            return np.column_stack(core.transformer(core.local_crs(geom), 4326)(*xy))
        domain = geom if graded_within is None else graded_within
        mask = inside
        if graded_within is not None:
            if not geom.covers(domain):
                raise ValueError("grading outside assembly")
            local = core.to_metres(domain, core.local_crs(geom))
            mask = inside & rasterize([local], out_shape=grid.shape, transform=dst).astype(bool)
            if evidence is not None:
                evidence["grade_mask"] = mask
            if not mask.any() or np.ptp(grid[mask]) < 150 or span >= 150:
                return result
        track = graded(domain, samples=(grid, mask, 3, "DEM1A", None, inverse))
        if evidence is not None:
            evidence.update(track)
        result["graded_1a"] = track.get("return_graded_m")
    return result


def lidar_grids(g):
    """Retain the earlier 5/10 m cross-checks and native tie bounds."""
    raw, src, *_ = surface(g)
    results = []
    for step in (5, 10):
        grid, _, inside = resample(g, raw, src, step)
        # Missing pixels outside the outline matter only where needed for
        # the gradient. Keep partial-grid diagnostics separate from coverage.
        gy, gx = np.gradient(grid, step)
        valid = inside & np.isfinite(grid) & np.isfinite(gx) & np.isfinite(gy)
        metrics, span = diagnose(grid, valid, step)
        results.append(dict(step_m=step, cells=int(inside.sum()), valid=int(valid.sum()), covered=int((inside & np.isfinite(grid)).sum()),
                            return_m=span or 0.0,
                            steep_m=metrics["steep_max_run_m"] if metrics else None))

    def sample(lonlat):
        mx, my = core.transformer(4326, 3857)(*lonlat.T)
        col, row = (~src) * (mx, my)
        # DEM5A centres fall at four-way native pixel ties. Bound every
        # possible nearest sample, including rounding on either axis.
        i, j = np.rint(row).astype(int), np.rint(col).astype(int)
        corners = np.stack([raw[i + dy, j + dx] for dy in (-1, 0) for dx in (-1, 0)])
        return corners.mean(axis=0), corners.min(axis=0), corners.max(axis=0)

    return results, sample
