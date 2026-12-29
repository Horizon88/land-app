"""Big Belt seam and Bangtail. Run fits, then build, from the repository root."""
from collections import Counter
from itertools import combinations
import json
import sys

import shapely as sh
import snowrecon_colorado as colorado
import snowrecon_garnet as garnet
import snowrecon_swan as swan
import snowrecon_wave2 as wave
from snowrecon_swan import mt, us, west

OUT = west.DOCS / "snowrecon_us/bigbelt-seam"
CACHE = mt.CACHE / "bigbelt-seam"
WINDOWS = {
    "big-belt-east": (46.60, -111.05),
    "big-belt-southeast-south": (46.28, -111.05),
    "big-belt-far-southeast": (46.28, -110.85),
    "bangtail": (45.85, -110.72),
}


def footprints():
    # Two nominal rectangles reach into #163. Remove only that intersection.
    bridger = sh.box(*wave.ZONES["North Bridger"][2])
    areas = {k: sh.box(*mt.bounds(*p)).difference(bridger) for k,p in WINDOWS.items()}
    prior = [sh.box(*mt.bounds(*p)) for windows in (swan.WINDOWS,mt.WINDOWS,garnet.WINDOWS)
             for p in windows.values()]
    prior.extend(sh.box(*colorado.bounds(k)) for k in colorado.BACKUP)
    prior.extend(sh.box(*v[2]) for v in wave.ZONES.values())
    for name, area in areas.items():
        if not area.contains(sh.Point(*WINDOWS[name][::-1])) or any(area.intersection(b).area for b in prior):
            raise ValueError("Invalid or overlapping window " + name)
    if any(a.intersection(b).area for a,b in combinations(areas.values(),2)):
        raise ValueError("Overlapping seam windows")
    return areas


def fits():
    areas=footprints()
    table={}
    for name,center in WINDOWS.items():
        fit=us.floor(*center)
        table[name]=dict(center=list(center),ring=[list(p) for p in areas[name].exterior.coords],
                         **{k:fit[k] for k in ("n","r2","floor_m","se_m","basis")})
    return table


def publish_fits():
    table=fits()
    OUT.mkdir(exist_ok=True,parents=True)
    mt.save(OUT/"fits.json",table)
    for name,row in table.items():
        print(name,row["n"],row["r2"],row["floor_m"],row["se_m"])
