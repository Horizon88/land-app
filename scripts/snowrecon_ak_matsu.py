"""Mat-Su. Run 'mask' and publish its output before running 'screen'."""

import hashlib
import json
import shutil
import sys
import time
from functools import lru_cache
from pathlib import Path

import fiona
import numpy as np
import requests
import shapely as sh
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
WORK = Path("/tmp/ak1C")
OUT = ROOT / "docs/snowrecon_us/alaska"
GRID = 25000
STEP = 10
TIGER = "https://www2.census.gov/geo/tiger/TIGER2025/"
ROADS = TIGER + "ROADS/tl_2025_02170_roads.zip"
COUNTY = Path.home() / ".cache/snowrecon/us/tl_2025_us_county.zip"
DEM = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
forward = Transformer.from_crs(4326, 3338, always_xy=True).transform
inverse = Transformer.from_crs(3338, 4326, always_xy=True).transform


def guard():
    WORK.mkdir(exist_ok=True)
    free = min(shutil.disk_usage(p).free for p in [WORK, ROOT])
    size = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if free < 5 * 2**30 or size + 40_000_000 > 1.5 * 2**30:
        raise RuntimeError(("disk guard", free, size))
    return free, size


def save(path, d):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".pending")
    tmp.write_text(json.dumps(d, allow_nan=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def request(url, params=None):
    for attempt in range(5):
        guard()
        try:
            r = requests.get(url, params=params, timeout=100)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(2**attempt)


@lru_cache(None)
def boundary():
    if not COUNTY.exists():
        COUNTY.parent.mkdir(parents=True, exist_ok=True)
        COUNTY.write_bytes(request(TIGER + "COUNTY/tl_2025_us_county.zip").content)
    with fiona.open("zip://" + str(COUNTY)) as src:
        (g,) = [
            sh.geometry.shape(f.geometry)
            for f in src
            if f.properties["GEOID"] == "02170"
        ]
    return transform(forward, g)


@lru_cache(None)
def roads():
    path = WORK / "roads.zip"
    if not path.exists():
        path.write_bytes(request(ROADS).content)
    with fiona.open("zip://" + str(path)) as src:
        return sh.STRtree(
            [
                transform(forward, sh.geometry.shape(f.geometry))
                for f in src
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            ]
        )


@lru_cache(None)
def tiles():
    path = WORK / "tiles"
    if not path.exists():
        params = {
            "where": "Category=1 AND title LIKE 'USGS Alaska 5 Meter%'",
            "geometry": json.dumps(
                {
                    "xmin": -153.5,
                    "xmax": -145,
                    "ymin": 61,
                    "ymax": 64,
                    "spatialReference": {"wkid": 4326},
                }
            ),
            "geometryType": "esriGeometryEnvelope",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "Name,DEM_Type,Category,title,URL",
            "outSR": 3338,
            "returnGeometry": "true",
            "f": "json",
        }
        save(path, request(DEM + "/query", params).json())
    d = read(path)
    if d.get("exceededTransferLimit") or d["spatialReference"]["latestWkid"] != 3338:
        raise ValueError("catalog")
    result = {}
    for f in d["features"]:
        a = f["attributes"]
        if (
            a["Category"] != 1
            or a["DEM_Type"] != 1
            or "DSM" in a["title"].upper()
            or "IFSAR" not in (a["Name"] + a["title"]).upper()
        ):
            continue
        rings = f["geometry"]["rings"]
        result[a["OBJECTID"]] = (sh.Polygon(rings[0]).buffer(0), a)
    return result


def cells():
    tree = roads()
    x, y, X, Y = sh.total_bounds(tree.geometries)
    for i in range(int((x - 1000) // GRID), int((X + 1000) // GRID) + 1):
        for j in range(int((y - 1000) // GRID), int((Y + 1000) // GRID) + 1):
            region = sh.box(i * GRID, j * GRID, (i + 1) * GRID, (j + 1) * GRID)
            if len(
                tree.query(region, predicate="dwithin", distance=1000)
            ) and boundary().intersects(region):
                yield i, j


def heights(region):
    x, y, X, Y = region.bounds
    ids = [i for i, (poly, a) in tiles().items() if region.intersects(poly)]
    if not ids:
        raise ValueError(("No DTM", region))
    w, h = int((X - x) / STEP), int((Y - y) / STEP)
    params = {
        "f": "image",
        "bbox": ",".join(map(str, (x, y, X, Y))),
        "bboxSR": 3338,
        "imageSR": 3338,
        "size": f"{w},{h}",
        "pixelType": "F32",
        "format": "tiff",
        "interpolation": "RSP_BilinearInterpolation",
        "mosaicRule": json.dumps(
            {"mosaicMethod": "esriMosaicLockRaster", "lockRasterIds": ids}
        ),
    }
    data = request(DEM + "/exportImage", params).content
    with MemoryFile(data) as mem, mem.open() as ds:
        if (
            ds.crs.to_epsg() != 3338
            or ds.shape != (h, w)
            or not ds.transform.almost_equals(from_origin(x, Y, STEP, STEP))
        ):
            raise ValueError("alignment")
        z = ds.read(1, masked=True).filled(np.nan)
        z[(z < -50) | (z > 6500)] = np.nan
    return z, ids, sha(data)


def cell(i, j):
    guard()
    key = f"{i}_{j}"
    path = WORK / f"{key}.json"
    if path.exists():
        return read(path)
    region = sh.box(i * GRID, j * GRID, (i + 1) * GRID, (j + 1) * GRID)
    tree = roads()
    lines = tree.geometries[tree.query(region, predicate="dwithin", distance=3000)]
    x, _y, _X, Y = region.bounds
    transform_grid = from_origin(x, Y, STEP, STEP)
    shape = (2500, 2500)
    inside = geometry_mask([boundary()], shape, transform_grid, invert=True)
    near = inside & geometry_mask(
        sh.buffer(lines, 1000, quad_segs=24), shape, transform_grid, invert=True
    )
    if not near.any():
        save(path, {"cell": key, "road_pixels": 0, "blocks": []})
        return read(path)
    # Crop remote TIFF to the road corridor, retaining a margin for route analysis.
    rr, cc = np.where(near)
    a, b = max(0, int(rr.min()) - 180), min(2500, int(rr.max()) + 181)
    c, d = max(0, int(cc.min()) - 180), min(2500, int(cc.max()) + 181)
    window = sh.box(x + c * STEP, Y - b * STEP, x + d * STEP, Y - a * STEP)
    terrain, ids, digest = heights(window)
    z = np.full(shape, np.nan, dtype=np.float32)
    z[a:b, c:d] = terrain
    valid = near & np.isfinite(z)
    if not valid.any():
        raise ValueError(("No elevations", key))
    # Within each 1 km square both extremes must lie in the 1 km road buffer.
    blocks = []
    for row, col in np.argwhere(near.reshape(25, 100, 25, 100).any(axis=(1, 3))):
        sl = np.s_[row * 100 : (row + 1) * 100, col * 100 : (col + 1) * 100]
        v = z[sl][valid[sl]]
        if len(v) and float(v.max()) - float(v.min()) >= 150:
            blocks.append(
                [
                    int(i * 25 + col),
                    int(j * 25 + 24 - row),
                    float(v.min()),
                    float(v.max()),
                ]
            )
    # Cache only a compressed roadside strip. The full remote TIFF is discarded.
    far = geometry_mask(sh.buffer(lines, 2600, quad_segs=8), shape, transform_grid)
    z[far] = np.nan
    np.savez_compressed(WORK / f"{key}.npz", z=z, near=np.packbits(near))
    info = {
        "cell": key,
        "road_pixels": int(near.sum()),
        "missing": int(near.sum() - valid.sum()),
        "bbox": list(window.bounds),
        "tiles": ids,
        "sha256": digest,
        "blocks": blocks,
    }
    save(path, info)
    return info


def mask():
    print(guard(), flush=True)
    jobs = list(cells())
    table = []
    for n, (i, j) in enumerate(jobs):
        try:
            item = cell(i, j)
        except (ValueError, requests.RequestException) as e:
            print("ERROR", i, j, str(e)[:180], flush=True)
            continue
        table.append(item)
        print(
            n + 1,
            len(jobs),
            item["cell"],
            len(item["blocks"]),
            item.get("missing"),
            guard(),
            flush=True,
        )
    if len(table) != len(jobs):
        raise ValueError("incomplete survey")
    selected = [r["cell"] for r in table if r["blocks"]]
    used = sorted({t for r in table for t in r.get("tiles", [])})
    save(
        OUT / "matsu_cells.json",
        {
            "crs": 3338,
            "grid_m": GRID,
            "pixel_m": STEP,
            "local_m": 1000,
            "relief_m": 150,
            "road_limit_m": 1000,
            "roads": ROADS,
            "road_sha256": sha((WORK / "roads.zip").read_bytes()),
            "county_sha256": sha(COUNTY.read_bytes()),
            "road_features": len(roads().geometries),
            "road_classes": ["S1100", "S1200", "S1400"],
            "dem": DEM,
            "tiles": {k: tiles()[k][1]["URL"] for k in used},
            "method": "Cell i_j has southwest corner (25000i,25000j). Blocks are southwest kilometre x,y and min,max DTM metres within the road buffer and borough. USGS Alaska 5 m IfSAR terrain only, bilinear at 10 m. Winter access unknown.",
            "cells": len(table),
            "selected": selected,
            "selected_blocks": sum(len(r["blocks"]) for r in table),
            "rows": table,
        },
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["mask"]:
        raise SystemExit("Use mask first")
    mask()
