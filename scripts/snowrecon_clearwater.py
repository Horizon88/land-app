"""Clearwater and Latah R0 timber screen. Run fits before build."""
from collections import Counter
from itertools import combinations
import json
import sys

import shapely as sh
import snowrecon_bigbelt as belt
from snowrecon_bigbelt import mt,swan,us,west
from snowrecon_inputs import stamped

OUT=mt.OUT.parent/"clearwater"
CACHE=mt.CACHE/"clearwater"
WINDOWS={"dworshak-north":(46.78,-115.95),"headquarters":(46.62,-115.80),
         "elk-river":(46.78,-116.15),"pierce":(46.46,-115.80),"bovill":(46.86,-116.35)}
SERVICES={
"Clearwater":("https://services2.arcgis.com/bkAz0G7Qq4dmkYCg/arcgis/rest/services/ParcelOwnership_view/FeatureServer/3","PARCEL_ID,ACRES,ClassCd,PropClsDes"),
"Latah":("https://services6.arcgis.com/MzNRwfxJp71yxjQd/arcgis/rest/services/POL_Parcels/FeatureServer/3","PARCEL_ID")}
COUNTIES={"Clearwater":"16035","Latah":"16057"}


def footprints():
    areas={k:sh.box(*mt.bounds(*p)) for k,p in WINDOWS.items()}
    inventory=json.loads((mt.OUT.parents[2]/"tests/garnet_windows.json").read_bytes())
    prior=[sh.box(*b) for group in inventory.values() for b in group["windows"].values()]
    prior.extend(belt.footprints().values())
    prior.extend(sh.box(*mt.bounds(*v)) for v in belt.garnet.WINDOWS.values())
    # #208 Wyoming ranch windows. #162 Nevada is in the pinned inventory.
    prior.extend(sh.box(*mt.bounds(*p)) for p in [(41.95,-110.85),(44.70,-109.55),(44.45,-109.45)])
    if any(a.intersection(b).area for a,b in combinations(areas.values(),2)) or any(
            a.intersection(b).area for a in areas.values() for b in prior):
        raise ValueError("Overlapping timber windows")
    return areas


def fits():
    areas=footprints()
    table={}
    for k,p in WINDOWS.items():
        f=us.floor(*p)
        table[k]=dict(center=list(p),bounds=list(areas[k].bounds),**{n:f[n] for n in ("n","r2","floor_m","se_m","basis")})
    return table


def parcels(name,county):
    area=footprints()[name]
    url,fields=SERVICES[county]
    params=dict(geometry=",".join(map(str,area.bounds)),geometryType="esriGeometryEnvelope",inSR=4326,outSR=4326,where="1=1")
    path=CACHE/f"{name}-{county}.json"
    if path.exists():
        data=json.loads(path.read_bytes())
    else:
        count=mt.query(url,dict(params,f="json",returnCountOnly="true"))["count"]
        rows=[]
        for offset in range(0,count,2000):
            page=mt.query(url,dict(params,f="geojson",outFields=fields,orderByFields="OBJECTID ASC",resultOffset=offset,resultRecordCount=2000))
            for f in page["features"]:
                if set(f["properties"])!=set(fields.split(",")):raise ValueError("Unexpected parcel fields")
                rows.append(dict(properties=f["properties"],geometry=f["geometry"]))
        data=dict(count=count,features=rows,query=params)
    rows=data["features"]
    if data["query"]!=params or data["count"]!=len(rows) or len({json.dumps(f,sort_keys=True) for f in rows})!=len(rows):
        raise ValueError("Parcel page parity "+name)
    if any(set(f)!={"properties","geometry"} or set(f["properties"])!=set(fields.split(",")) for f in rows):raise ValueError("Unexpected parcel fields")
    if not path.exists():mt.save(path,data)
    return rows
