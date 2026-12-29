"""Nevada R0 high ground. Run fits before scan. No statewide DEM downloads."""
from collections import Counter, defaultdict
from pathlib import Path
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

import snowrecon_clearwater_mt as sweep
from snowrecon_clearwater_mt import mt, us, belt, swan, c

OUT = mt.OUT.parent / "nv-sweep"
WORK = mt.CACHE / "nv-sweep"
GRID = [(round(35 + i*.32, 2), round(-120 + j*.4, 2)) for i in range(23) for j in range(16)]
FIELDS = "APN,Acres,County,PIN"
SERVICE = "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
IMAGE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
GIB = 2**30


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
    mt.save(OUT/"fits.json", dict(rows=rows))
    cells = [r["cell"] for r in rows if r["intersects"] and r["floor_m"] is not None]
    mt.save(OUT/"plan.json", dict(cells=cells, estimated_dem_bytes_per_cell=4320*3456*4))
    print(len(rows), cells)


if __name__ == "__main__" and sys.argv[1:] == ["fits"]:
    fits()
