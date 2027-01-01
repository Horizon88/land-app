"""Gallatin rank 96. Private comparison text never leaves memory."""

import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import snowrecon_remainder104 as base
from snowrecon_remainder104 import (
    US,
    read,
    save,
    c,
    r,
    sh,
    edge,
    transform,
    f,
    native,
    b,
    query,
)
from snowrecon_dd_west import classify

D = US / "mt96"
W = base.meter.ROOT / ".west/mt96"
P = US / "corners104"
layouts = {k: v for k, v in read(P / "layouts.json").items() if 96 in v["ranks"]}
(key,) = [k for k, v in layouts.items() if "grid" in v]
site = layouts[key]
ids = site["lots"]
links = read(P / "neighbours.json")[ids[0]]


def stage(name):
    base.W = W
    base.D = D
    return base.stage(name)


def control():
    folder = stage("control")
    prior = read(P / "land.json")
    refs = {i for x in base.field.controls()[:2] for i in x["lots"]}
    url, *cols = r.idaho.SOURCE["MT"]
    fields = ",".join(" ".join(cols).split())

    def parcel(where, extra=""):
        v = query(
            "DNRC comparison",
            url + "/query",
            "POST",
            where=where,
            outFields=fields + extra,
            returnGeometry="false",
        )
        assert not v.get("exceededTransferLimit")
        return [x["attributes"] for x in v["features"]]

    data = parcel(
        "PARCELID IN (" + ",".join(map(repr, sorted(set(links) | refs))) + ")",
        ",PARCELID,Subdivision",
    )
    records = {x["PARCELID"]: x for x in data}
    assert set(records) == set(links) | refs
    ident = lambda v: r.idaho.identity("MT", v)
    controls = {ident(records[i]) for i in refs}
    controls.update(
        ident(z) for z in parcel("UPPER(Subdivision) LIKE '%MOONLIGHT BASIN%'")
    )
    state = base.a.state("MT")
    sh.prepare(state)
    areas = [
        (label, p) for label, p in r.idaho.maps() if p.area and state.intersects(p)
    ]

    def compare(item):
        label, p = item
        data = r.spatial(
            "Operating reference", url, fields, transform(edge.ll, p).bounds
        )
        if data is None:
            return []
        return [
            ident(z) for g, z in data if p.intersection(transform(edge.xy, g)).area > 0
        ]

    with ThreadPoolExecutor(3) as pool:
        for row in pool.map(compare, areas):
            controls.update(row)
    full = {x for x in controls if all(x)}
    index = r.idaho.index(controls)
    out = {}
    for i in links:
        t = ident(records[i])
        entity, mail = r.idaho.match(t, index)
        kind = classify(records[i]["OwnerName"] or "")
        out[i] = dict(
            recorded_class=kind,
            complete=all(t),
            entity_match=entity,
            mail_match=mail,
            tuple_match=t in full,
            subdivision_present=bool(records[i].get("Subdivision")),
            same_record=bool(t[0] and t[0] == ident(records[ids[0]])[0]),
            same_full_tuple=all(t) and t == ident(records[ids[0]]),
            prior=prior[i],
        )
    save(
        D / "control.json",
        dict(
            complete_references=len(full),
            lots=out,
            excluded_controls=len(refs),
            indirect_control="unresolved",
        ),
    )
    print(len(full), out, flush=True)


def geometry():
    folder = stage("geometry")
    v = query(
        "DNRC parcel shapes",
        c.url,
        f="geojson",
        where="PARCELID IN (" + ",".join(map(repr, sorted(links))) + ")",
        outFields="PARCELID",
        outSR=4326,
        geometryPrecision=9,
    )
    polygons = {x["properties"]["PARCELID"]: x["geometry"] for x in v["features"]}
    assert polygons.keys() == links.keys()
    save(D / "polygons.json", polygons)


def lots():
    return {
        i: c.geometry(dict(geometry=g)) for i, g in read(D / "polygons.json").items()
    }


def replay():
    folder = stage("native")
    polygons = lots()
    p = sh.union_all([polygons[i] for i in ids])
    ll = transform(edge.ll, p)
    assert b.prev.fit(p) == site["fit"]
    grid = site["grid"]
    job = f.n.row(grid, ll)
    save(folder / (grid + ".json"), site["products"])
    save(folder / "jobs", {grid: job})
    save(
        folder / "layouts", {key: {k: site[k] for k in ["lots", "fit", "grid", "land"]}}
    )
    save(
        D / "boundary.json",
        {i: x for i, x in read(P / "boundary.json").items() if i in links},
    )
    original = f.n.audit.analyse

    def capture(*args, **kw):
        z = original(*args, **kw)
        save(folder / "capture", {i: z[i] for i in ["cat", "return_line"]})
        return z

    with patch.object(f.n.audit, "analyse", capture):
        native.run()
    row = read(folder / "measured")[key]
    assert (
        row["measurement"] == site["measurement"]
        and row["native"]["sha256"] == site["native"]["sha256"]
    )
    save(D / "routes.json", read(folder / "capture"))


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
