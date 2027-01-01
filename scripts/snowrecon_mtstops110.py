"""Rebuild the Madison replay grid once and search each retained union independently."""

from snowrecon_report110 import (
    stage,
    US,
    W,
    D,
    save,
    read,
    patch,
    native,
    sh,
    np,
    sweep,
    b,
    f,
    old,
    base,
    c,
    query,
    edge,
    transform,
)
from pyproj import Transformer
import requests, sys

out = D / "madison"
ref = read(US / "pending89/review.json")
name = "fse"


def meagher():
    global out, ref, name
    name = "meagher"
    out = D / name
    src = read(base.meter.ROOT / "data/snowrecon_us_rank_mt65/294.json")
    rows = sorted(
        ((k, v) for k, v in src["layouts"].items() if 130 <= v["vertical_m"] <= 170),
        key=lambda x: (len(x[1]["lots"]), x[0]),
    )[:10]
    ref = dict(
        grid=src["grid"],
        rows={
            k: dict(v, travel=v["getting_there_km"], measurement=dict(gates=v["gates"]))
            for k, v in rows
        },
    )


def same_grid(info):
    # The rectangular replay counts interim holes outside the old irregular mask.
    def signature(v):
        return (
            v["epsg"],
            v["bounds"],
            v["sha256"],
            v["missing"],
            [(x["url"], x["window"]) for x in v["windows"]],
        )

    return signature(info) == signature(ref["grid"])


def prepare():
    out.mkdir(exist_ok=True)
    stage(name + "land")
    keys = sorted(set(i for v in ref["rows"].values() for i in v["lots"]))
    data = query(
        "MT geometry",
        c.url,
        f="geojson",
        where="PARCELID IN (" + ",".join(map(repr, keys)) + ")",
        outFields="PARCELID",
        outSR=4326,
        geometryPrecision=9,
    )
    geo = {v["properties"]["PARCELID"]: v["geometry"] for v in data["features"]}
    assert sorted(geo) == keys
    save(out / "upper-polygons.json", geo)
    keep = {}
    original = base.permitted_footprint
    lookup = {c.geometry(dict(geometry=g)).wkb: k for k, g in geo.items()}

    def clip(p, m):
        q, d = original(p, m)
        keep[lookup[p.wkb]] = sh.geometry.mapping(q)
        return q, d

    with patch.multiple(
        old.ext, D=out, stage=lambda _: stage(name + "land"), links={}
    ), patch.object(base, "permitted_footprint", clip):
        old.ext.layers()
    save(out / "retained.json", keep)
    for k, v in ref["rows"].items():
        p = sh.union_all([sh.geometry.shape(keep[i]) for i in v["lots"]])
        fit = b.prev.fit(p)
        print(k, fit["floor_m"], v["fit"]["floor_m"])
        assert fit["status"] == "qualified" and fit["floor_m"] == v["fit"]["floor_m"]


def acquire():
    folder = stage(name)
    frame = dict(ref["grid"], products=[w["url"] for w in ref["grid"]["windows"]])
    inv = Transformer.from_crs(frame["epsg"], 4326, always_xy=True).transform
    area = transform(inv, sh.box(*frame["bounds"]).buffer(-61))
    save(
        folder / "jobs",
        {"grid": dict(f.n.row("grid", area), preferred=frame["products"])},
    )
    save(folder / "grid.json", frame["products"])
    with patch.object(requests, "head", native.size), patch.object(
        f.n.audit, "fetch_range", native.chunk
    ), patch.object(f.n.audit, "metadata", lambda job: None):
        if not (folder / "grid.identity").exists():
            b.window("grid")
    info = read(folder / "grid.info")
    print(info.keys(), same_grid(info))
    assert same_grid(info)
    assert all(
        v["valid"] and not v["different"] and v["resolution_m"] == 1
        for v in read(folder / "grid.identity")
    )
    save(out / "identity.json", read(folder / "grid.identity"))


def run():
    folder = stage(name)
    assert same_grid(read(folder / "grid.info"))
    save(out / "identity.json", read(folder / "grid.identity"))
    keep = read(out / "retained.json")
    data = {}
    (W / "native").mkdir(exist_ok=True)
    for i, (k, v) in enumerate(ref["rows"].items()):
        p = sh.union_all([sh.geometry.shape(keep[j]) for j in v["lots"]])
        job = f.n.row(k, transform(edge.ll, p))
        epsg, geom, inv = sweep.rt.project(job)
        X0, _, _, Y0 = ref["grid"]["bounds"]
        x, y, X, Y = [
            int(fn(t / 3)) * 3
            for t, fn in zip(
                geom.buffer(55).bounds, [np.floor, np.floor, np.ceil, np.ceil]
            )
        ]
        z = np.load(folder / "grid.npy", mmap_mode="r")[
            Y0 - Y : Y0 - y, x - X0 : X - X0
        ]
        t = f.n.audit.Affine(1, 0, x, 0, -1, Y)
        assert (
            z.shape == (Y - y, X - x)
            and np.isfinite(
                z[sweep.geometry_mask([geom.buffer(5)], z.shape, t, invert=True)]
            ).all()
        )
        fit = b.prev.fit(p)
        assert fit["floor_m"] == v["fit"]["floor_m"]
        options = {k: dict(lots=v["lots"], fit=fit, travel_km=v["travel"])}
        with patch.multiple(
            sweep, W=W, options=options, window=lambda _: (z, t, job, geom, inv)
        ):
            result = sweep.screen(i, k)
        print(k, result["longest"], result["inside"], flush=True)
        assert (
            result["longest"]["drop_m"]
            >= v["measurement"]["gates"]["intermediate"]["value"]
        )
        data[k] = result
        save(out / "stops.json", data)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
