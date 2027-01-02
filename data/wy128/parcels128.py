from source128 import *
from snowrecon_wy103 import batches, b, edge, transform, old, wy, gate, sp, u
from collections import defaultdict
from itertools import combinations
import gzip
from snowrecon_field102 import permitted_footprint


def ends():
    return [
        x
        for x in map(
            json.loads, gzip.open("data/snowrecon_us_private90/WY-paths.jsonl.gz")
        )
        if x["region"] in ("Absaroka", "Wyoming and Salt River")
        and x["reason"] == "below top 40"
    ]


def route(x):
    g = b.route(x["id"].split(".")[0], x["line"])
    assert g.coords[-1] == tuple(x["terminal"])
    return g


def records(key, where="1=1", bounds=None):
    args = dict(
        f="geojson",
        outFields=b.FIELDS,
        where=where,
        geometryPrecision=9,
        outSR=4326,
        returnM="false",
        returnZ="false",
    )
    if bounds:
        args.update(
            inSR=4326,
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
        )
    args.update(orderByFields="FID", resultRecordCount=1000)
    r = query("paged" + key, b.URL + "/query", args)
    assert r
    d = r.json()
    rows = d["features"]
    while d.get("exceededTransferLimit") or d.get("properties", {}).get(
        "exceededTransferLimit"
    ):
        assert d["features"]
        args["resultOffset"] = len(rows)
        d = query("paged" + key + "-" + str(len(rows)), b.URL + "/query", args).json()
        rows.extend(d["features"])
    return rows


def collect():
    batch = list(batches())[2]
    ids = sorted({i for x in batch for i in x["lots"]})
    feats = records(
        "batch3", "parcelnb IN (" + ",".join("'" + i + "'" for i in ids) + ")"
    )
    print("corners", len(feats), flush=True)
    paths = ends()
    groups = defaultdict(list)
    for x in paths:
        groups[x["id"].split(".")[0]].append(route(x))
    for key, lines in groups.items():
        feats.extend(
            records(
                "trace" + key,
                bounds=transform(edge.ll, sh.union_all(lines).buffer(6)).bounds,
            )
        )
    print("features", len(feats), flush=True)
    tokens = {}

    def encode(features):
        out = {}
        for v in features:
            a = v["properties"]
            if not v["geometry"]:
                continue
            pid = b.pid(a) or "object-" + str(a["FID"])
            name, mail = b.identity(a)
            k = (
                tokens.setdefault((name, mail), len(tokens) + 1)
                if name and mail
                else None
            )
            out[a["FID"]] = dict(
                pid=pid,
                block=k,
                public=any(b.PUBLIC.search(i) for i in name),
                geometry=v["geometry"],
            )
        return out

    rows = encode(feats)

    def polygon(v):
        return edge.polygon(transform(edge.xy, sh.geometry.shape(v["geometry"])))

    lines = sh.union_all([route(v) for v in paths])
    focus = {
        v["pid"]
        for v in rows.values()
        if v["pid"] in ids or polygon(v).intersection(lines).length > 0
    }
    (m.W / "rows").write_text(json.dumps(list(rows.values())))
    print("focus", len(focus), flush=True)
    groups = defaultdict(list)
    for v in rows.values():
        if v["pid"] in focus:
            g = polygon(v)
            groups[tuple(int(i / 20000) for i in g.centroid.coords[0])].append(g)
    for n, gs in enumerate(groups.values()):
        hits = records(
            "ring" + str(n),
            bounds=transform(edge.ll, sh.union_all(gs).buffer(6)).bounds,
        )
        rows.update(encode(hits))
        (m.W / "rings").write_text(json.dumps(list(rows.values())))
        print("ring", n, len(hits), flush=True)
    (m.W / "rows").write_text(json.dumps(list(rows.values())))


if __name__ == "__main__":
    collect()
