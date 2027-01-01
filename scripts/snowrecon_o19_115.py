"""O19-A private comparison and endpoint approach. Only opaque outcomes persist."""

import json, sys, re, itertools, shutil
from datetime import datetime, timezone
from shapely.ops import substring
import snowrecon_o19_114 as old
from snowrecon_o19_114 import (
    read,
    save,
    patch,
    r,
    sh,
    edge,
    transform,
    xy,
    inv,
    queue,
    base,
    ids,
    names,
    A,
    b,
    m,
    routes,
)

P = old.D
D = P / "block"
W = old.W.parent / "o19_115"


def stage(name):
    D.mkdir(exist_ok=True)
    with patch.multiple(old.old, D=D, W=W):
        folder = old.old.stage(name)
    r.budget -= 2**29
    return folder


def clean(name):
    with patch.multiple(old, D=D, W=W):
        old.clean(name)


def retry(fn, *args, **kwargs):
    for _ in range(2):
        result = fn(*args, **kwargs)
        row = r.log["requests"][-1]
        if row.get("http") != 504 and row.get("error") not in (
            "SSLError",
            "Timeout",
            "ConnectTimeout",
            "ReadTimeout",
        ):
            break
    return result


def request(label, params):
    raw = retry(
        base.meter.fetch,
        label,
        r.idaho.SOURCE["MT"][0] + "/query",
        params,
        method="POST",
    )
    if not raw:
        return []
    v = json.loads(raw)
    if "error" in v:
        print("error", v["error"]["code"])
        return []
    assert not v.get("exceededTransferLimit")
    return v["features"]


def identity(k):
    if k and k != "9" * 17:
        v = retry(queue.lookup, k)
        if v:
            return v[0]


def category(value, ref):
    if not value or not value[0]:
        return "unknown"
    if value == ref:
        return "same_block"
    if re.search(
        r"^(UNITED STATES (OF AMERICA|FOREST SERVICE)|USDA FOREST SERVICE|STATE OF MONTANA|MONTANA STATE OF|RAVALLI COUNTY|US FOREST SERVICE|USA|U S A|USDA|U S FOREST SERVICE)( |$)",
        value[0].upper(),
    ):
        return "public"
    return "other_owner" if all(value) else "unknown"


def lines():
    return [sh.LineString(read(P / "approach/site.json")["connector"])] + [
        sh.LineString(x["line"]) for x in read(P / "approach/roads.json")["segments"]
    ]


def access():
    stage("access")
    ref = identity(ids[-1])
    assert all(ref)
    cache = {}
    data = []
    for j, raw in enumerate(lines()):
        line = transform(xy, raw)
        parts = {}
        for a in range(0, int(line.length) + 1, 1600):
            chunk = transform(inv, substring(line, a, min(line.length, a + 1600)))
            args = dict(
                f="geojson",
                geometry=json.dumps(
                    {"paths": [list(chunk.coords)], "spatialReference": {"wkid": 4326}}
                ),
                geometryType="esriGeometryPolyline",
                spatialRel="esriSpatialRelIntersects",
                inSR=4326,
                outSR=4326,
                outFields="PARCELID",
                returnGeometry="true",
                geometryPrecision=9,
            )
            for f in request("DNRC segment intersections", args):
                g = transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
                k = f["properties"]["PARCELID"]
                if g.intersects(line):
                    parts[g.wkb] = (k, g)
        cuts = {0, line.length}
        for k, g in parts.values():
            cuts.update(
                line.project(sh.Point(p))
                for p in sh.get_coordinates(line.intersection(g.boundary))
            )
        out = []
        for a, z in zip(sorted(cuts), sorted(cuts)[1:]):
            middle = line.interpolate((a + z) / 2)
            hits = []
            for k, g in parts.values():
                if not g.covers(middle):
                    continue
                if k not in cache:
                    state = category(identity(k), ref)
                    cache[k] = dict(
                        lot=names.get(k, "X" + str(len(cache) + 1)),
                        status=state,
                        block="O19-A" if state == "same_block" else None,
                    )
                hits.append(cache[k])
            out.append(
                dict(
                    start_m=a,
                    end_m=z,
                    length_m=z - a,
                    parcels=hits,
                    status=hits[0]["status"] if len(hits) == 1 else "unknown",
                    right="no_record_found",
                )
            )
        data.append(dict(segment=j, length_m=line.length, parts=out))
        print(j, len(parts), len(out), len(cache), flush=True)
        save(D / "walk.json", data)
    clean("access")


def ring():
    stage("ring")
    ref = identity(ids[-1])
    assert all(ref)
    core = old.shapes()
    extra = read(A / "snowrecon_us_mt_o19_alt/ring.json")["lots"]
    chain = read(A / "snowrecon_us_rank_mt63/chain.json")["links"]
    others = set(extra) - set(ids)
    for key, v in chain.items():
        ab = set(key.split("+"))
        if v["shared_m"] > 0 and ab.intersection(ids):
            others.update(ab - set(ids))
    out = {}
    for k in ids + sorted(others):
        result = retry(queue.lookup, k)
        if not result:
            raise ValueError("unresolved neighbour")
        ident, geo, flags = result
        p = transform(edge.xy, sh.geometry.shape(geo))
        lengths = {
            name: p.boundary.intersection(q.boundary).length
            for name, q in core.items()
            if name != names.get(k)
        }
        status = (
            "same_block" if category(ident, ref) == "same_block" else "different_block"
        )
        label = names.get(k, "N" + str(len(out) + 1))
        out[label] = dict(
            status=status,
            edges=lengths,
            flags=flags,
            block="O19-A" if status == "same_block" else None,
        )
        print(label, status, max(lengths.values()))
    save(D / "ring.json", out)
    clean("ring")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
