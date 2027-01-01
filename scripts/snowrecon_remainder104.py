"""Batch the published Montana ranking. Do not persist comparison fields."""

import json, sys, hashlib, subprocess, ctypes, shutil, re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import snowrecon_edge102 as inv
import snowrecon_park102 as meter
import snowrecon_field102 as prev
from snowrecon_field102 import (
    a,
    c,
    d,
    f,
    field,
    native,
    paths,
    query,
    r,
    s,
    sh,
    sp,
    transform,
    edge,
    read,
    save,
    US,
    u,
    permitted_footprint,
)
from snowrecon_sweep100 import b
from unittest.mock import patch

D = US / "corners104"
W = meter.ROOT / ".west/corners104"
OLD = US / "edge102"
WEST = "40111707101010000"


def stage(name):
    meter.D = inv.D = s.D = D
    meter.W = inv.W = s.ROOT = W
    inv.P = W / "strip"
    D.mkdir(exist_ok=True)
    s.setup(name)
    meter.setup(name)
    return s.W


def prepare():
    stage("strip")
    inv.sma()
    inv.forest()


def rank_key(x, peak):
    fit = peak["fit"]
    if fit["provisional_m"] is None or (
        fit["n"] == 5 and fit["provisional_m"] < 0 and fit["r2"] < 0.0001
    ):
        return None
    return x["area_m2"] * (peak["high_m"] - fit["provisional_m"])


def rerank():
    stage("ranking")
    old = read(OLD / "blocks.json")
    peaks = read(OLD / "peaks.json")
    ranked = []
    excluded = {}
    for x in old:
        i = x["corner"]
        score = rank_key(x, peaks[i])
        if score is None or x["rank"] <= 20:
            excluded[i] = dict(
                **x,
                reason="implausible extrapolation" if score is None else "prior top 20"
            )
            continue
        assert score == x["product"]
        ranked.append(x)
    print(len(ranked), len(excluded), flush=True)
    save(
        D / "ranking.json",
        dict(
            source=read(OLD / "strips.json"),
            excluded=excluded,
            order=[x["corner"] for x in ranked],
            benchmark=dict(
                **read(OLD / "benchmark.json"),
                peak=peaks[WEST],
                status="cited · previously measured",
                layout="corners97/layouts.json#40111705101010000+40111707101010000+40111708101010000"
            ),
        ),
    )
    save(W / "queue", ranked)
    d.clean("ranking")


def window(url, area, fields, tag):
    params = dict(
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, area.bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    data = query(
        tag,
        url,
        f="geojson",
        outFields=fields,
        outSR=4326,
        geometryPrecision=9,
        **params
    )
    if data.get("exceededTransferLimit") or data.get("properties", {}).get(
        "exceededTransferLimit"
    ):
        ids = query(tag, url, returnIdsOnly="true", **params)["objectIds"]
        rows = []
        for batch in a.chunks(ids, 300):
            rows.extend(
                query(
                    tag,
                    url,
                    "POST",
                    f="geojson",
                    objectIds=",".join(map(str, batch)),
                    outFields=fields,
                    outSR=4326,
                    geometryPrecision=9,
                )["features"]
            )
        assert len(rows) == len(ids)
        return rows
    return data["features"]


def ring(root, first):
    file = s.W / ("ring" + root)
    if file.exists():
        return
    records = {root: first}
    links = {}
    for depth in range(3):
        todo = sorted(set(records) - set(links))
        if not todo:
            break
        box = sh.box(
            *sh.total_bounds([sh.geometry.shape(records[i]["geometry"]) for i in todo])
        ).buffer(0.00009)
        rows = {}
        for v in window(
            c.url, box, "OBJECTID,PARCELID,PropType,OwnerName", "DNRC neighbours"
        ):
            if not v["geometry"]:
                continue
            z = v["properties"]
            i = z["PARCELID"] or "object-" + str(z["OBJECTID"])
            rows[i] = (
                c.comparable(z["OwnerName"]),
                z["PropType"],
                v["geometry"],
                c.geometry(v),
            )
        for i in todo:
            own, kind, _, p = rows[i]
            links[i] = {}
            for j, (other, typ, g, q) in rows.items():
                if j == i or p.distance(q) > 5:
                    continue
                contact = c.contact(p, q)
                reason = "same group"
                if not own or own != other:
                    reason = "other or unknown group"
                elif typ not in ("Improved Property", "Vacant Land"):
                    reason = "public or nonprivate class"
                elif not contact["connected"]:
                    reason = "no shared edge or permissible overlap"
                elif j not in records:
                    if depth == 2:
                        reason = "outside three-lot reach"
                    else:
                        records[j] = dict(geometry=g)
                links[i][j] = dict(reason=reason, **contact)
    save(file, dict(records=records, links=links))
    print(root, len(links), flush=True)


def acquire(n):
    folder = stage("mt%03d" % n)
    top = read(W / "queue")[(n - 1) * 25 : n * 25]
    save(folder / "top", top)
    keys = [x["corner"] for x in top]
    data = query(
        "DNRC roots",
        c.url,
        f="geojson",
        where="PARCELID IN (" + ",".join(map(repr, keys)) + ")",
        outFields="PARCELID",
        outSR=4326,
        geometryPrecision=9,
    )
    first = {
        x["properties"]["PARCELID"]: dict(geometry=x["geometry"])
        for x in data["features"]
    }
    assert first.keys() == set(keys)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda i: ring(i, first[i]), keys))

    def state(block):
        i = block["corner"]
        dst = folder / ("state" + i)
        if dst.exists():
            return
        data = read(folder / ("ring" + i))
        box = sh.box(
            *sh.total_bounds(
                [sh.geometry.shape(x["geometry"]) for x in data["records"].values()]
            )
        ).buffer(0.0003)
        rows = window(a.b.STATE + "/query", box, "OBJECTID", "State land")
        dst.write_bytes(
            sh.union_all([c.geometry(x) for x in rows if x["geometry"]]).wkb
        )

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(state, top))
    print("acquired", n, r.log["reserved"], flush=True)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        if op.isdigit():
            acquire(int(op))
        else:
            globals()[op]()
