"""Grant-only comparison in memory. Other eastern counties lack recorded fields."""

from collections import defaultdict, Counter
import json, re
from snowrecon_front117 import (
    D,
    K,
    US,
    read,
    save,
    stage,
    clean,
    prior,
    r,
    edge,
    sh,
    retry,
)
from snowrecon_fs_edge_id_counties import PUBLIC

E = US / "eor100"


def origins():
    original = read(E / "corners.json")
    rows = [
        dict(
            source="eor100",
            index=i,
            county=x["county"],
            lot=x["lot"],
            excluded=x["status"].startswith("not a lead"),
        )
        for i, x in enumerate(original)
    ]
    rows.extend(
        dict(source="king101", index=i, county=x["code"], lot=x["lot"], excluded=False)
        for i, x in enumerate(read(K / "fill.json"))
        if "corner" in x
    )
    return rows


def grant():
    stage("grant")
    url = read(E / "summary.json")["counties"]["41023"]["source"] + "/query"

    def get(**params):
        blob = retry(
            prior.base.meter.fetch,
            "Grant corner comparison",
            url,
            dict(
                f="geojson",
                outFields="FID,MapTaxlot,MNAM,AIMP,ALND",
                returnGeometry="true",
                outSR=5070,
                geometryPrecision=2,
                **params,
            ),
            method="POST",
        )
        if not blob:
            raise RuntimeError(r.log["requests"][-1]["http"])
        data = json.loads(blob)
        if "features" not in data or data.get("exceededTransferLimit"):
            raise ValueError("incomplete county response")
        return data["features"]

    records = {}
    bylot = defaultdict(set)

    def register(rows):
        for f in rows:
            v = f["properties"]
            k = v["FID"]
            if k in records:
                continue
            lot = str(v["MapTaxlot"] or "").strip()
            token = edge.ob.normalize(v["MNAM"] or "")
            public = bool(token and PUBLIC.search(token))
            geom = (
                sh.make_valid(sh.geometry.shape(f["geometry"]))
                if f.get("geometry")
                else None
            )
            flags = dict(
                public=public,
                built=None if v["AIMP"] is None else v["AIMP"] > 0,
                high_value=(
                    None
                    if None in (v["AIMP"], v["ALND"])
                    else v["AIMP"] + v["ALND"] >= 1000000
                ),
            )
            records[k] = (geom, token if not public else None, flags)
            bylot[lot].add(k)

    keys = sorted(
        set(x["lot"] for x in origins() if x["county"] == "41023" and x["lot"])
    )
    assert all(re.fullmatch("[A-Za-z0-9 ._-]+", x) for x in keys)
    for j in range(0, len(keys), 45):
        register(get(where="MapTaxlot IN ('" + "','".join(keys[j : j + 45]) + "')"))
    roots = [next(iter(bylot[k])) for k in keys if len(bylot[k]) == 1]
    print("Grant keyed", len(roots), flush=True)
    for j in range(0, len(roots), 30):
        boxes = [
            records[k][0].envelope.buffer(1, join_style=2)
            for k in roots[j : j + 30]
            if records[k][0] is not None
        ]
        rings = [
            list(sh.geometry.polygon.orient(p, sign=-1).exterior.coords)
            for p in sh.get_parts(sh.union_all(boxes))
        ]
        if rings:
            register(
                get(
                    geometryType="esriGeometryPolygon",
                    geometry=json.dumps(dict(rings=rings)),
                    inSR=5070,
                    spatialRel="esriSpatialRelIntersects",
                )
            )
    labels = {k: f"G{i:04}" for i, k in enumerate(sorted(records), 1)}
    dup = {i for k, v in bylot.items() if len(v) > 1 or not k for i in v}
    valid = {
        k
        for k, (p, t, flags) in records.items()
        if t and p is not None and k not in dup
    }
    ids = [k for k in records if records[k][0] is not None]
    tree = sh.STRtree([records[k][0] for k in ids])
    graph = {}
    for k in sorted(roots):
        p, t, flags = records[k]
        links = []
        for pos in tree.query(p, predicate="intersects") if p is not None else []:
            a = ids[pos]
            if a == k:
                continue
            q, u, _ = records[a]
            links.append(
                dict(
                    lot=labels[a],
                    shared_m=p.boundary.intersection(q.boundary).length,
                    same_record=t == u if k in valid and a in valid else None,
                )
            )
        graph[labels[k]] = dict(
            flags=flags, links=sorted(links, key=lambda x: x["lot"])
        )
    rows = []
    for entry in origins():
        county = entry["county"]
        lot = entry.pop("lot")
        reason = "ownership_unverified"
        if entry["excluded"]:
            reason = "resort or club land"
        elif county == "41023" and len(bylot[lot]) == 1:
            k = next(iter(bylot[lot]))
            entry["key"] = labels[k]
            if records[k][2]["public"]:
                reason = "public"
            elif k in valid:
                entry["same_edges"] = [
                    x["lot"]
                    for x in graph[labels[k]]["links"]
                    if x["same_record"] and x["shared_m"] > 0
                ]
                reason = (
                    "matching edge"
                    if entry["same_edges"]
                    else "no verified matching edge"
                )
        entry["status"] = reason
        rows.append(entry)
    rows.sort(key=lambda x: x["excluded"])
    save(
        D / "east.json",
        dict(rows=rows, graph=graph, counts=dict(Counter(x["status"] for x in rows))),
    )
    print(Counter(x["status"] for x in rows))
    clean("grant")


if __name__ == "__main__":
    grant()
