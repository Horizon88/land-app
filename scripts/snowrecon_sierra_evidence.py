"""Evidence on the three existing Nevada passes. Never promotes public terrain."""

from collections import Counter
import json
import re
import subprocess

import numpy as np
import rasterio
import requests
import shapely as sh
from shapely.geometry import shape, box

import snowrecon_truckee as t
import snowrecon_bitterroot_evidence as evidence
from snowrecon_truckee import CACHE, OUT, west, us, carson

NV_REV = "bf70296fc3494fa0d18ba1028727176d0f079d49"


def bases():
    ruby = json.loads(subprocess.check_output(["git", "show", NV_REV + ":docs/nevada/index.json"]))
    car = json.loads((OUT.parent / "carson/index.json").read_bytes())
    return [v for d in (ruby, car) for v in d["rows"] if v["passed"]]


def acquire():
    west.CACHE = CACHE
    for v in bases():
        key = v["snowrecon_id"]
        g = shape(v["geometry"])
        crs = west.local_crs(g)
        p = west.to_metres(g, crs)
        # Include opposite-county edges, especially the Douglas line near Spooner.
        ring = key + "-all"
        west.ZONES[ring] = west.from_metres(p.buffer(100), crs).bounds
        west.PARCELS[ring] = carson.NV, t.FIELDS["NV"], "1=1"
        path = west.download(ring, "lots")
        print(key, path.stat().st_size, flush=True)
        # A separate 10 m grid for the #199 public corridor method.
        path = CACHE / (key + "dem")
        if path.exists():
            continue
        l, b, r, top = p.buffer(3150).bounds
        w, h = int((r - l) / 10) + 1, int((top - b) / 10) + 1
        params = dict(
            bbox=f"{l},{top-h*10},{l+w*10},{top}",
            bboxSR=crs,
            imageSR=crs,
            size=f"{w},{h}",
            format="tiff",
            pixelType="F32",
            f="image",
        )
        response = requests.get(west.DEM, params=params, timeout=180)
        response.raise_for_status()
        if response.content[:2] not in (b"II", b"MM"):
            raise ValueError("DEM unavailable")
        path.write_bytes(response.content)


def decision(v):
    days = v["private_days"]
    return us.evaluate(
        dict(
            drop=v["drop"],
            vert_above_floor_m=v["vert_above_snowline_m"],
            ski_ac_above_floor=v["ski_ac_above_floor"],
            road_m=v["road_m"],
            steep_sustained=v["steep_sustained"],
            return_15_25_m=v["return_15_25_m"],
            transport=v["cat"]["feasible"],
            models={us.CFG["active"]: dict(days_without_refill=days)},
        )
    )


def public(v, p, ds, ctx):
    area = p.buffer(3000, quad_segs=64)
    wild = list(t.pad("NV", west.from_metres(area.buffer(7000), 32611), 32611, True))
    names = sorted({a["Unit_Nm"] for a, g in wild if g.intersects(area)})
    if v["zone"] == "Ruby" and not any(a["Unit_Nm"] == "Ruby Mountains Wilderness" for a, g in wild):
        raise ValueError("Missing wilderness exclusion")
    woods = [(a["Unit_Nm"], g) for a, g in ctx[0] if a["Own_Name"] == "USFS" and g.intersects(area)]
    if not woods or ds.res != (10, 10) or not box(*ds.bounds).contains(area.buffer(30)):
        raise ValueError("Missing public coverage")
    mask = evidence.eligible(
        [g for _, g in woods], [g for _, g in wild], list(ctx[2].geometries), ds.shape, ds.transform
    )
    mask &= evidence.pixels([area], ds.shape, ds.transform)
    z = ds.read(1, masked=True).filled(np.nan)
    stats = evidence.measure(z, mask, evidence.pixels([p], ds.shape, ds.transform), v["floor_m"])
    return dict(
        tier="base-usfs",
        passed=False,
        osv_status="unknown",
        radius_m=3000,
        units=sorted(set(k for k, _ in woods)),
        excluded_wilderness=names,
        wilderness_m=min((p.distance(g) for a, g in wild), default=None),
        **stats,
    )


def follow(v):
    key = v["snowrecon_id"]
    g = shape(v["geometry"])
    ctx = t.context("NV", g.envelope, 32611)
    fs = json.loads((CACHE / (key + "-alllots")).read_bytes())
    ids = v["parcel"].split(" + ")
    lots = {}
    county = v["area"].split(" · ")[1].split(",")[0]
    for f in fs:
        a = f["properties"]
        if set(a) - set(t.FIELDS["NV"].split(",")):
            raise ValueError("Unexpected fields")
        if f["geometry"]:
            lots.setdefault((a["County"], a["APN"]), []).append(west.to_metres(shape(f["geometry"]), 32611))
    if any(len(lots[county, k]) != 1 for k in ids):
        raise ValueError("Base identity")
    p = sh.union_all([lots[county, k][0] for k in ids])
    if p.symmetric_difference(west.to_metres(g, 32611)).area > p.area * 0.0001:
        raise ValueError("Base geometry")
    current = decision(v)
    expected = us.capacity(v["ski_ac_above_floor"], v["vert_above_snowline_m"])[us.CFG["active"]][
        "days_without_refill"
    ]
    if current["tier"] != "pass" or expected != v["private_days"] or v["gates"]["capacity"] is not True:
        raise ValueError("Capacity mismatch")
    v = dict(v, zone=v["area"].split(" · ")[0])
    results = []
    excluded = Counter()
    with rasterio.open(CACHE / (key + "dem")) as ds:
        if ds.crs.to_epsg() != 32611:
            raise ValueError("DEM projection")
        base = public(v, p, ds, ctx)
        print(key, base, flush=True)
        for (neighbor_county, pid), parts in sorted(lots.items(), key=lambda x: str(x[0])):
            if neighbor_county == county and pid in ids:
                continue
            q = sh.make_valid(sh.union_all(parts))
            shared = p.boundary.intersection(q.boundary).length
            if shared < 20:
                continue
            reason = t.exclude(q, ctx)
            if not reason and (not pid or not re.fullmatch("[A-Z0-9-]{5,18}", pid) or len(parts) != 1):
                reason = "ambiguous"
            if not reason and (not p.touches(q) or not box(*ds.bounds).contains(q.buffer(50))):
                reason = "overlap_or_incomplete"
            if reason:
                excluded[reason] += 1
                continue
            if neighbor_county not in t.FIPS:
                raise ValueError("Unverified adjoining county")
            union = p.union(q)
            fit = None
            if v["deck"] == "carson":
                c = west.from_metres(union.centroid, 32611)
                local = carson.floor_for((c.y, c.x), *t.stations())
                fit = dict(n=local["floor_stations"], floor_m=local["floor_m"], se_m=local["se_m"])
            data = t.measure(ds, union, ctx, fit=fit)
            cal = data["calibration"]
            row = dict(
                vert_above_snowline_m=cal["vert_above_floor_m"],
                ski_ac_above_floor=cal["ski_ac_above_floor"],
                n=cal["n"],
                se_m=cal["se_m"],
                private_days=cal["models"][us.CFG["active"]]["days_without_refill"],
                floor_m=cal["floor_m"],
                **{
                    k: data[k]
                    for k in (
                        "lat",
                        "lon",
                        "m2",
                        "drop",
                        "road_m",
                        "steep_sustained",
                        "return_15_25_m",
                        "cat",
                        "tracked",
                        "lift",
                    )
                },
            )
            results.append(dict(county=neighbor_county, apn=pid, shared_m=shared, **row, **decision(row)))
    # Reject split identifiers even if only one fragment intersects the ring.
    for label in {county, *(x["county"] for x in results)}:
        batch = (ids if label == county else []) + [x["apn"] for x in results if x["county"] == label]
        if not all(re.fullmatch("[A-Z0-9-]{5,18}", pid) for pid in batch):
            raise ValueError("Invalid APN")
        params = dict(
            where=f"County='{label}' AND APN IN ('" + "','".join(batch) + "')",
            outFields="APN",
            returnGeometry="false",
            f="json",
        )
        response = requests.get(carson.NV + "/query", params=params, timeout=90)
        response.raise_for_status()
        data = response.json()
        if data.get("exceededTransferLimit") or Counter(
            f["attributes"]["APN"] for f in data["features"]
        ) != Counter(batch):
            raise ValueError("Non-unique APN")
    return dict(
        zone=v["zone"],
        parcel=v["parcel"],
        active_field="private_days",
        private_days=expected,
        threshold_days=us.CFG["capacity_target_days"],
        resort_control=v.get("resort_control", False),
        **current,
        base_usfs=base,
        also_in=results,
        excluded=excluded,
    )


def publish():
    data = {}
    for v in bases():
        row = follow(v)
        data[v["snowrecon_id"]] = row
        print(row["zone"], len(row["also_in"]), row["excluded"], flush=True)
    (OUT / "evidence.json").write_text(json.dumps(data, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    acquire()
    publish()
