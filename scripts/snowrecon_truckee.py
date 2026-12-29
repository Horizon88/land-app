"""Publish the station table before screening Sierra and backup Elko windows."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import sys
from time import sleep

import numpy as np
import rasterio
import requests
import shapely as sh
from shapely.geometry import shape, box

import snowrecon_carson as carson
import snowrecon_snowline as snow
import snowrecon_us_gates as us
import snowrecon_inholdings as west
import snowrecon_bitterroot as br

OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/truckee"
CACHE = Path.home() / ".cache/snowrecon/us/truckee"
CFG = us.CFG
WINDOWS = {}
for i, names in enumerate([
    ("French Meadows", "Granite Chief", "North Tahoe"),
    ("Emigrant Gap", "Donner Summit", "Truckee"),
    ("Sierra Buttes edge", "Independence Lake", "Sagehen"),
]):
    for j, name in enumerate(names):
        w, s = -120.6 + .2*j, 39.15 + .16*i
        WINDOWS[name] = tuple(round(x, 6) for x in (w, s, min(-120.000001,w+.2), s+.16))
# Clip the middle backup at Jarbidge's eastern boundary.
for lon in (-116.0, -115.2, -114.8):
    WINDOWS[f"Elko {abs(lon)}"] = (round(lon-(.02 if lon==-115.2 else .10), 6),41.84,round(lon+.1,6),41.999999)


@lru_cache(None)
def stations():
    anchor = snow.fit(json.loads(Path("data/snowrecon_snowline.json").read_bytes())["regions"]["McCall"]["stations"])
    return carson.weather(), anchor


def fit_at(lat, lon):
    if lon > -120:
        f = us.floor(lat, lon)
        return {k:f[k] for k in ("n","floor_m","se_m","r2")}
    sites, anchor = stations()
    result = carson.floor_for((lat, lon), sites, anchor)
    sample = [m for _, pt, m, _ in sites if m and snow.distance((lat, lon), pt) <= CFG["radius_km"]]
    return dict(n=len(sample), r2=snow.fit(sample)["r2"], floor_m=result["floor_m"], se_m=result["se_m"])


def fits():
    table = {}
    for name, (w,s,e,n) in WINDOWS.items():
        lat, lon = (s+n)/2, (w+e)/2
        table[name] = dict(bounds=[w,s,e,n], lat=lat, lon=lon, **fit_at(lat,lon))
    return table


def publish_fits():
    OUT.mkdir(parents=True, exist_ok=True)
    table = fits()
    (OUT/"fits.json").write_text(json.dumps(table, indent=2, allow_nan=False)+"\n")
    lines = ["# Truckee and north Elko station fits", "", "Window centres, 60 km radius. Sierra uses the Carson California and Nevada sample. Elko uses the shared US inventory. Parcel centroids are fitted separately.", "", "| Window | n | R² | Floor (m) | SE (m) |", "|---|---:|---:|---:|---:|"]
    for name, v in table.items():
        lines.append("| "+name+" | "+" | ".join(str(round(v[k],4)) if v[k] is not None else "Unverified" for k in ("n","r2","floor_m","se_m"))+" |")
    (OUT/"fits.md").write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["fits"]:
        publish_fits()
