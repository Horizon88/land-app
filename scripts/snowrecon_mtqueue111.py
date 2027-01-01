"""Immutable #696 rank split. Refit on allowed lot unions, never on cache rectangles."""

import hashlib, sys, json
from snowrecon_mtaccess111 import (
    prev,
    D,
    W,
    base,
    r,
    read,
    save,
    stage,
    lookup,
    clean,
    c,
    patch,
    old,
    sweep,
)
from snowrecon_report110 import sh, b, f, edge, transform, native, np

ROOT = base.meter.ROOT
DATA = ROOT / "data"
US = D.parent
PIN = "a1c1767c780bfb32f5b488efdc30831a3375c76fea494d9bf7d6e775d61db66a"


def queue():
    raw = (prev / "inventory.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PIN
    sets = [
        (k, v)
        for k, v in json.loads(raw).items()
        if v["status"] == "pending · 15-layout limit"
    ]
    assert len(sets) == 165
    result = {}
    for rank, (k, x) in enumerate(sets[:90], 1):
        m = [v for v in x["measurements"] if v["bands"] and not v["hold"]]
        gap = min(
            abs(v[g] - 150)
            for v in m
            for g in ["return_m", "vertical_m", "relief_m"]
            if v[g] is not None
        )
        result[rank] = dict(
            rank=rank, lots=k.split("+"), gap=gap, prior=m, status="queued · 30-set cap"
        )
    return result


Q = queue()
order = sorted(Q, key=lambda i: Q[i]["gap"])


def group(i):
    if i in [2, 3]:
        return "south"
    if i in range(18, 29):
        return "north"
    if i == 34:
        return "small"
    if i == 1:
        return "single"
    if i >= 76:
        return "chain"
    if i in range(49, 76):
        return "east"
    return "other"


def prepare():
    ids = order[:33]
    stage("individual")
    keys = list(dict.fromkeys(k for i in ids for k in Q[i]["lots"]))
    records = {}
    for k in keys:
        rec = lookup(k)
        if rec:
            records[k] = rec
        print(k, bool(rec), flush=True)
    groups = {}
    flags = {}
    for k, (ident, g, signal) in records.items():
        flags[k] = dict(
            signal,
            block=(
                groups.setdefault(ident, "Q" + str(1 + len(groups)))
                if all(ident)
                else None
            ),
        )
    save(D / "flags.json", flags)
    for label in dict.fromkeys(map(group, ids)):
        lots = {
            k: records[k][1]
            for i in ids
            if group(i) == label
            for k in Q[i]["lots"]
            if k in records
        }
        sub = D / label
        sub.mkdir(exist_ok=True)
        save(sub / "upper-polygons.json", lots)
    clean("individual")


def layers(label):
    sub = D / label
    geos = read(sub / "upper-polygons.json")
    keep = {}
    original = base.permitted_footprint
    lookup = {c.geometry(dict(geometry=g)).wkb: k for k, g in geos.items()}

    def clip(p, m):
        q, d = original(p, m)
        keep[lookup[p.wkb]] = sh.geometry.mapping(q)
        return q, d

    source_query = old.ext.query

    def spatial(key, *args, **kwargs):
        result = source_query(key, *args, **kwargs)
        if (
            key == "SMA public"
            and result["objectIds"] is None
            and "error" not in result
        ):
            return dict(result, objectIds=[])
        return result

    name = "mask" + label
    with patch.multiple(
        old.ext, query=spatial, D=sub, stage=lambda _: stage(name), links={}
    ), patch.object(base, "permitted_footprint", clip):
        old.ext.layers()
    save(sub / "retained.json", keep)
    clean(name)


def shapes(label):
    return {
        k: sh.geometry.shape(v) for k, v in read(D / label / "retained.json").items()
    }


def assess(label):
    polys = shapes(label)
    flags = read(D / "flags.json")
    data = {}
    for i in order[:33]:
        if group(i) != label:
            continue
        lots = Q[i]["lots"]
        groups = {flags.get(k, {}).get("block") for k in lots}
        if len(groups) != 1 or None in groups:
            data[i] = dict(status="ownership_unverified")
            continue
        p = sh.union_all([polys[k] for k in lots])
        fit = b.prev.fit(p)
        status = "eligible" if fit["status"] == "qualified" else fit["status"]
        if p.geom_type != "Polygon":
            status = "disconnected · inspect parts"
        data[i] = dict(status=status, fit=fit, block=next(iter(groups)), lots=lots)
        print(i, status, fit.get("floor_m"), flush=True)
    save(D / label / "fits.json", data)


def masks():
    for label in dict.fromkeys(map(group, order[:33])):
        if not (D / label / "retained.json").exists():
            layers(label)
        assess(label)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
