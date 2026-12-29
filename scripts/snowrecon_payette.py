"""Payette and Cuddy Mountains. Publish the 60 km fits before acquisition."""
import json
import re
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from pyogrio.raw import read as read_layer
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.merge import merge
from rasterio.warp import reproject, Resampling
import shapely as sh
import fiona

import snowrecon_garnet as gn
import snowrecon_inholdings as west
import snowrecon_swmt as mt
import snowrecon_us_gates as us
import snowrecon_wave2 as wave
import snowrecon_wyoming as wy
from snowrecon_core import to_metres, from_metres
from snowrecon_inputs import stamped, payload

OUT=mt.OUT.parent/"payette"
CACHE=mt.CACHE/"payette"
PRODUCT="docs/snowrecon_us/payette/index.json"
WINDOWS={
 "crouch":(44.32,-116.10),
 "crouch-east":(44.32,-115.90),
 "smiths-ferry":(44.48,-116.10),
 "cascade-west":(44.48,-116.30),
 "west-mtn-west":(44.65,-116.25),
 "cuddy-north":(44.80,-116.78),
 "cuddy-south":(44.64,-116.78),
}
COUNTIES={"Boise":"015","Valley":"085","Gem":"045","Washington":"087"}
TARGETS=dict(zip(WINDOWS,[("Boise",),("Boise",),("Boise","Valley"),("Valley","Gem"),("Valley",),("Washington",),("Washington",)]))
FIELDS="PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"

@lru_cache(None)
def exclusions():
    plots=json.loads((west.DOCS/"snowrecon_plots.geojson").read_bytes())["features"]
    old={r["properties"]["id"]:sh.geometry.shape(r["geometry"]) for r in plots if r["properties"]["deck"]=="orid"}
    ids=set()
    for fn in ("snowrecon_inholdings.json","snowrecon_v2.json"):
        for r in json.loads((west.DOCS/fn).read_bytes())["rows"]:
            if fn=="snowrecon_v2.json" and r["deck"]!="orid":
                continue
            for k in ("parcel","parcel_id"):
                ids.update((r.get(k) or "").split(" + "))
    if not old or not ids:
        raise ValueError("Missing prior parcel screen")
    return old, ids-{""}


def guard():
    prior=[v[-1] for zones in (wy.ZONES,wave.ZONES) for v in zones.values()]
    prior.append(west.ZONES["ID"])
    outlines,_=exclusions()
    result={}
    for name,pt in WINDOWS.items():
        box=sh.box(*mt.bounds(*pt))
        if box.bounds[3]>=46 or not set(TARGETS[name])<=set(COUNTIES) or any(box.intersection(sh.box(*b)).area for b in prior):
            raise ValueError("Window conflict "+name)
        prior.append(box.bounds)
        # McCall includes polygons within the Smiths Ferry envelope. Cut them
        # out of the study area and reject entire intersecting lots as well.
        hits={k:p for k,p in outlines.items() if p.intersection(box).area}
        region=box.difference(sh.union_all(list(hits.values())))
        if region.is_empty or any(region.intersection(p).area>1e-15 for p in outlines.values()):
            raise ValueError("Prior outline conflict")
        result[name]=(region,sorted(hits))
    return result


def fits():
    regions=guard()
    table={}
    for name,pt in WINDOWS.items():
        fit=us.floor(*pt)
        table[name]=dict(center=list(pt),bounds=list(mt.bounds(*pt)),exclude=regions[name][1],
            radius_km=us.CFG["radius_km"],**{k:fit[k] for k in ("n","r2","floor_m","se_m","basis")})
    return table
