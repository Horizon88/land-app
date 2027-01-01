"""Gallatin endpoint audit. Use the exact #683 product windows and boundary policy."""

import sys, requests, hashlib
from snowrecon_mt96 import (
    D as prior,
    base,
    read,
    save,
    ids,
    key,
    site,
    f,
    b,
    sh,
    edge,
    transform,
    native,
    patch,
    r,
    query,
    c,
)
import snowrecon_mt96_extension as ext
import numpy as np

D = prior.parent / "reach109"
W = base.meter.ROOT / ".west/reach109"
options = {**read(prior / "options.json"), **read(prior / "upper-options.json")}


def stage(name):
    base.D = D
    base.W = W
    return base.stage(name)


def inventory():
    stage("extra")
    with patch.multiple(ext, D=D, stage=stage, links={}):
        ext.inventory()
        assert read(D / "upper-neighbours.json") == read(
            prior / "upper-neighbours.json"
        )
        assert read(D / "upper-polygons.json") == read(prior / "upper-polygons.json")
        ext.layers()
    boundary = read(D / "upper-boundary.json")
    assert len(boundary) == 6 and all(
        base.a.m.permitted(x["sources"]) for x in boundary.values()
    )
    url, *cols = r.idaho.SOURCE["MT"]
    rows = query(
        "DNRC same record",
        url + "/query",
        "POST",
        where="PARCELID IN (" + ",".join(map(repr, boundary)) + ")",
        returnGeometry="false",
        outFields=",".join(" ".join(cols).split())
        + ",PARCELID,Subdivision,PropType,TotalValue,TotalBuildingValue",
    )
    records = {v["attributes"]["PARCELID"]: v["attributes"] for v in rows["features"]}
    group = {r.idaho.identity("MT", v) for v in records.values()}
    assert (
        records.keys() == boundary.keys() and len(group) == 1 and all(next(iter(group)))
    )
    save(
        D / "record.json",
        {
            k: dict(
                same_full_tuple=True,
                built=v["PropType"] == "Improved Property"
                or (v["TotalBuildingValue"] or 0) > 0,
                high_value=(v["TotalValue"] or 0) >= 1000000
                or (v["TotalBuildingValue"] or 0) >= 500000,
                subdivision=bool(v["Subdivision"]),
            )
            for k, v in records.items()
        },
    )


def shapes():
    return {
        k: c.geometry(dict(geometry=g))
        for k, g in read(D / "upper-polygons.json").items()
    }


def job(k, lots):
    p = sh.union_all([lots[i] for i in k.split("+")])
    if k in options:
        assert b.prev.fit(p) == options[k]["fit"]
    return f.n.row(k, transform(edge.ll, p))


def acquire():
    folder = stage("native")
    lots = shapes()
    jobs = {"full": job("+".join(sorted(lots)), lots)}
    jobs.update({str(i): job(k, lots) for i, k in enumerate(options)})
    jobs["full"]["snowrecon_id"] = "full"
    save(folder / "jobs", jobs)
    products = max([x.get("products", []) for x in options.values()], key=len)
    save(folder / "full.json", products)
    with patch.object(requests, "head", native.size), patch.object(
        f.n.audit, "fetch_range", native.chunk
    ):
        b.window("full")
    assert not read(folder / "full.info")["missing"]


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        globals()[arg]()
