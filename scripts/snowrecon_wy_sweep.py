"""State-configured high-ground sweep. Run fits, masks, fetch, screen, publish in order."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sys
import time
import zlib

from affine import Affine
import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window, shapes
from rasterio.merge import merge
import requests
import shapely as sh
from shapely.ops import transform

import snowrecon_bigbelt as belt
from snowrecon_bigbelt import mt, swan, us, west
from snowrecon_inputs import stamped
import snowrecon_wy_ranch as ranch

OUT=mt.OUT.parent/"wy-sweep"
PRODUCT="docs/snowrecon_us/wy-sweep/index.json"

@dataclass(frozen=True)
class State:
    code:str
    state_fips:str
    grid:list
    source:str
    allow_fields:str
    decks_to_dedupe:tuple
    archive:Path
    url:str
    digest:str
    counties:tuple=()

    @property
    def work(self):
        return mt.CACHE/"clearwater/montana" if self.code=="MT" else mt.CACHE/"parcels"/self.code

    @property
    def folder(self):
        return self.work/"replay" if self.code=="MT" else OUT if self.code=="WY" else OUT/"idaho"

    @property
    def prefix(self):
        return "dnrc" if self.code=="MT" else "parcels"


def grid(y,x,n,m):
    return [(round(y+i*.32,2),round(x+j*.40,2)) for i in range(n) for j in range(m)]


COMMON=("wave2/plots","wyoming/screen","../snowrecon_inholdings")
WY=State("WY","56",grid(41,-111,13,17),ranch.wy.WY,"parcelnb,accountno,jurisdicti,landgrossa,taxyear",COMMON+("wy-ranch/index",),ranch.CACHE/"PADUS4_0_State_WY_GDB.zip",ranch.PAD_URL,ranch.PAD_HASH)
ID=State("ID","16",grid(42,-117.2,16,17),west.PARCELS["ID"][0],"PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS",COMMON+("bear-river/plots","panhandle/index"),mt.CACHE/"clearwater/id.zip",
"https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__c1%2Fb6%2F23%2Fc1b623d4bbfb5653a3ae1e0968cc5176f6a8e322",
"955f4e2d388a6869223eddfb9a0dea8a5207a6dc4139be494bd6adaf2495a2ad",
("Bear Lake","Camas","Oneida","Teton","Nez Perce","Gooding","Lincoln","Jerome","Minidoka","Ada"))
MT=State("MT","30",grid(44.4,-116,15,17),swan.DNRC,"PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres",("swmt/index","garnet/index","swan-bigbelt/index","bigbelt-seam/index","wave2/plots","panhandle/index","colorado/montana-index","../snowrecon_inholdings","../bitterroot/index"),belt.CACHE/"mt.zip",belt.PAD_URL,belt.PAD_SHA)
STATES={s.code:s for s in (WY,ID,MT)}

def state(s):
    with fiona.open("zip://"+str(mt.CACHE/"tl_2025_us_county.zip")) as src:
        return sh.union_all([sh.geometry.shape(f.geometry) for f in src if f.properties["STATEFP"]==s.state_fips and (not s.counties or f.properties["NAME"] in s.counties)])

def fit_grid(s):
    land = state(s)
    sh.prepare(land)
    rows = []
    for i, (lat, lon) in enumerate(s.grid):
        f = us.floor(lat, lon)
        rows.append(
            dict(
                cell=i,
                lat=lat,
                lon=lon,
                inside=bool(land.contains(sh.Point(lon, lat))),
                **{k: f[k] for k in ("n", "r2", "floor_m", "se_m")},
            )
        )
    if s!=MT:
        for r in rows:r["inside"]=land.intersection(sh.box(*bounds(r))).area>0
    return rows


def bounds(r):
    a, b = r["lat"], r["lon"]
    return tuple(round(x, 5) for x in (b - 0.20, a - 0.16, b + 0.20, a + 0.16))


def sources(r):
    x, y, X, Y = bounds(r)

    return [
        f"n{j+1}w{-i}" for i in range(math.floor(x), math.ceil(X)) for j in range(math.floor(y), math.ceil(Y))
    ]


def raster(geoms, shape, grid):
    return geometry_mask(geoms, shape, grid, invert=True) if len(geoms) else np.zeros(shape, bool)



def fits(s):
    for file,sub in [(swan.TRIBES,"AIANNH"),("tl_2025_us_county.zip","COUNTY")]:
        mt.fetch((mt.CACHE/file,swan.TIGER+sub+"/"+file))
    rows=fit_grid(s)
    mt.save(s.folder/"fits.json",dict(rows=rows))
    print(s.code,len(rows),sum(r["floor_m"] is not None for r in rows),len(selected(s)),flush=True)

def selected(s):
    return [r for r in json.loads((s.folder/"fits.json").read_bytes())["rows"] if r["inside"] and r["floor_m"] is not None]
