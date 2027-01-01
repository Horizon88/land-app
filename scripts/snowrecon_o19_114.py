"""Confirm six retained MT-O19 footprints on native 1 m centre samples."""

import sys
from snowrecon_ravalli112 import (
    read,
    save,
    base,
    patch,
    r,
    b,
    edge,
    transform,
    sh,
    site,
    prior,
)
import snowrecon_ravalli112 as old
import snowrecon_mtqueue111 as queue
import snowrecon_mtgrid111 as grid
import snowrecon_mtmeasure111 as m
import snowrecon_mtroutes111 as routes

D = old.D.parent / "o19"
W = old.W.parent / "o19_114"
A = base.meter.ROOT / "data"
H = A / "snowrecon_us_queue111a"
rows = sorted(
    [
        (k, v)
        for k, v in read(H / "endpoints.json").items()
        if v.get("block") == "O19-A"
    ],
    key=lambda kv: (len(kv[0]), kv[0]),
)
ids = sorted({lot for k, _ in rows for lot in k.split("+")})
names = dict(zip(ids, ["03a", "03b", "10", "11", "14", "15"]))
pair = ["14", "15"]
xy, inv = site.approach.a.proj(32612)


def stage(name):
    with patch.multiple(old, D=D, W=W):
        return old.stage(name)


def clean(name):
    with patch.multiple(old, D=D, W=W):
        return old.clean(name)


def control():
    (D / "basin").mkdir(parents=True, exist_ok=True)

    def redact(path, v):
        v.pop("references")
        v["lots"] = {names[k]: w for k, w in v["lots"].items()}
        save(path, v)

    with patch.multiple(site, D=D, ids=ids, save=redact, stage=stage, clean=clean):
        site.resort()


def parcels():
    stage("parcels")
    lots = {names[k]: queue.lookup(k) for k in ids}
    assert len({v[0] for v in lots.values()}) == 1 and all(lots["14"][0])
    save(D / "basin/upper-polygons.json", {k: v[1] for k, v in lots.items()})
    clean("parcels")
    with patch.multiple(queue, D=D, stage=stage, clean=clean):
        queue.layers("basin")


def shapes():
    with patch.object(queue, "D", D):
        return queue.shapes("basin")


def fits():
    ps = shapes()
    bounds = read(H / "boundaries.json")
    for k in ids:
        for src, x in read(D / "basin/upper-boundary.json")[names[k]][
            "sources"
        ].items():
            assert abs(x["width_m"] - bounds[k][src]["width_m"]) < 1e-5, (
                names[k],
                src,
                x,
                bounds[k][src],
            )
    out = {}
    for i, (key, h) in enumerate(rows, 1):
        lots = [names[k] for k in key.split("+")]
        p = sh.union_all([ps[k] for k in lots])
        fit = b.prev.fit(p)
        print(i, lots, fit["floor_m"], p.geom_type)
        assert fit["status"] == "qualified" and p.geom_type == "Polygon"
        out[i] = dict(lots=lots, fit=fit, status="eligible", block="O19-A")
    save(D / "basin/fits.json", out)


def acquire():
    folder = stage("basin")
    frame = read(A / "snowrecon_us_mt_o19_alt/ring.json")["grid"]
    area = transform(edge.ll, sh.union_all(list(shapes().values())))
    products = [w["url"] for w in frame["windows"] if w.get("window")]
    print(transform(xy, area).bounds, frame["bounds"], len(products), flush=True)
    save(
        folder / "jobs",
        dict(grid0=dict(grid.f.n.row("grid0", area), preferred=products)),
    )
    save(folder / "grid0.json", products)
    with patch.object(grid.requests, "head", grid.native.size), patch.object(
        grid.f.n.audit, "fetch_range", grid.native.chunk
    ), patch.object(grid.f.n.audit, "metadata", lambda job: None), patch.object(
        b.a.e, "reproject", grid.exact
    ):
        if not (folder / "grid0.identity").exists():
            b.window("grid0")
    info = read(folder / "grid0.info")
    tests = read(folder / "grid0.identity")
    print(info["bounds"], info["missing"], tests)
    assert tests and all(
        v["valid"] and not v["different"] and v["resolution_m"] == 1 for v in tests
    )
    save(D / "basin/native.json", [dict(info=info, tests=tests)])


def replay():
    with patch.object(queue, "D", D), patch.multiple(
        m, D=D, W=W, stage=stage
    ), patch.object(routes, "D", D):
        m.measure("basin")
        for i in range(1, 7):
            if not (D / f"route-{i}.json").exists():
                routes.verify("basin", i)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
