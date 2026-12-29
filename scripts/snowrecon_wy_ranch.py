"""R0-only Wyoming ranch screen. Publish fits before running build."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
import json
import re
import sys

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
import shapely as sh

import snowrecon_bear_river as bear
import snowrecon_garnet as gn
import snowrecon_inholdings as west
import snowrecon_rich as rich
import snowrecon_swmt as mt
import snowrecon_us_gates as us
import snowrecon_wave2 as wave
import snowrecon_wyoming as wy
from snowrecon_core import to_metres, from_metres

OUT = mt.OUT.parent / "wy-ranch"
CACHE = mt.CACHE / "wy-ranch"
WINDOWS = {
    "bear-river-divide": (41.95, -110.85),
    "absaroka-sunlight": (44.70, -109.55),
    "absaroka-wapiti": (44.45, -109.45),
}
COUNTIES = {"Lincoln": "023", "Uinta": "041", "Park": "029"}


def guard():
    prior = [v[-1] for zones in (wave.ZONES, wy.ZONES, bear.ZONES) for v in zones.values()]
    prior.extend(rich.WINDOWS.values())
    for name, point in WINDOWS.items():
        b = mt.bounds(*point)
        if b[0] <= -111.05 or (name == "bear-river-divide" and b[3] >= 42.40):
            raise ValueError(name)
        if any(sh.box(*b).intersection(sh.box(*p)).area for p in prior):
            raise ValueError("Overlapping window " + name)
        prior.append(b)


def fits():
    guard()
    table = {}
    for name, point in WINDOWS.items():
        fit = us.floor(*point)
        table[name] = dict(center=list(point), bounds=list(mt.bounds(*point)), radius_km=us.CFG["radius_km"],
                           **{k:fit[k] for k in ("n","r2","floor_m","se_m","basis")})
    return table


if __name__ == "__main__" and sys.argv[1:] == ["fits"]:
    mt.save(OUT / "fits.json", fits())
    sys.exit()
