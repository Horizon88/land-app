"""California west slope. Publish Sierra fits before any high-ground search."""
import json
import math
import shutil
from pathlib import Path
import fiona
import shapely as sh
import snowrecon_truckee as t
from snowrecon_truckee import carson, snow, us
import snowrecon_clearwater_mt as sweep

OUT=t.OUT.parent/"sierra-west"
WORK=sweep.mt.CACHE/"sierra-west"
COUNTIES={"06017":"El Dorado","06005":"Amador","06003":"Alpine","06009":"Calaveras","06109":"Tuolumne"}
GIB=2**30

def save(name,data):
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/name).write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")

def land():
    with fiona.open("zip://"+str(sweep.mt.CACHE/"tl_2025_us_county.zip")) as src:
        parts=[sh.geometry.shape(f.geometry) for f in src if f.properties["GEOID"] in COUNTIES]
    assert len(parts)==len(COUNTIES)
    previous=[sh.box(*b) for b in t.WINDOWS.values()]+[sh.box(*b) for _,b in carson.WINDOWS.values()]
    return sh.union_all(parts).difference(sh.union_all(previous)).intersection(sh.box(-120.8,38,-119.8,39.1))

def fit(lat,lon):
    sites,anchor=t.stations()
    f=carson.floor_for((lat,lon),sites,anchor)
    sample=[m for _,pt,m,_ in sites if m and snow.distance((lat,lon),pt)<=us.CFG["radius_km"]]
    return dict(n=len(sample),r2=snow.fit(sample)["r2"],floor_m=f["floor_m"],se_m=f["se_m"])

def fits():
    clip=land()
    rows=[]
    for i in range(4):
        for j in range(3):
            bounds=[round(v,4) for v in (-120.8+.4*j,38+.32*i,min(-119.8,-120.4+.4*j),min(39.1,38.32+.32*i))]
            area=clip.intersection(sh.box(*bounds))
            if not area.area:continue
            w,s,e,n=bounds
            lat,lon=(n+s)/2,(e+w)/2
            tiles=[f"n{y+1}w{-x}" for x in range(math.floor(w),math.ceil(e)) for y in range(math.floor(s),math.ceil(n)) if area.intersection(sh.box(x,y,x+1,y+1)).area]
            rows.append(dict(cell=3*i+j,bounds=bounds,lat=lat,lon=lon,tiles=tiles,**fit(lat,lon)))
    save("fits.json",dict(rows=rows))
    good=[r for r in rows if r["floor_m"] is not None]
    tiles=sorted({k for r in good for k in r["tiles"]})
    save("plan.json",dict(cells=[r["cell"] for r in good],tiles=tiles,estimated_bytes_per_tile=10812**2*4))
    print(len(rows),len(good),tiles)

if __name__=="__main__":
    fits()
