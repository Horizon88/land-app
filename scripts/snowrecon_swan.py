"""Swan/Seeley and Big Belt MT. Publish fits before any parcel requests."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import sys

import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
import shapely as sh
from shapely.ops import transform

import snowrecon_swmt as mt
import snowrecon_inholdings as west
import snowrecon_us_gates as us

CACHE = mt.CACHE / "swan-bigbelt"
OUT = west.DOCS / "snowrecon_us/swan-bigbelt"
WINDOWS = {
    "swan": (47.35, -113.70),
    "swan-west": (47.35, -113.90),
    "swan-north": (47.51, -113.70),
    "mission": (47.51, -113.90),
    "seeley": (47.19, -113.50),
    "seeley-west": (47.19, -113.70),
    "clearwater": (47.03, -113.50),
    "clearwater-west": (47.03, -113.70),
    "big-belt": (46.60, -111.25),
    "big-belt-west": (46.60, -111.45),
    "big-belt-north": (46.76, -111.45),
    "big-belt-northwest": (46.76, -111.65),
    "big-belt-south": (46.44, -111.25),
    "big-belt-southeast": (46.44, -111.05),
}


def fits():
    table = {}
    for name, point in WINDOWS.items():
        fit = us.floor(*point)
        table[name] = dict(bounds=mt.bounds(*point), center=point,
                           **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m", "basis")})
    return table


def publish_fits():
    table = fits()
    mt.save(OUT / "fits.json", table)
    for name, row in table.items():
        print(name, row["n"], row["r2"], row["floor_m"], row["se_m"])


if __name__ == "__main__":
    publish_fits()
