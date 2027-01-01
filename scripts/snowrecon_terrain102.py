"""Native 1/3 arc-second cell footprints for the NF strips. One COG per run."""

from snowrecon_strips102 import parts
from snowrecon_edge102 import P, W, edge, r, read, save, setup, sh
from snowrecon_park102 import d
from collections import defaultdict
import math, pickle, sys, numpy as np
import snowrecon_fill100 as fill
import snowrecon_sweep100 as s
from rasterio.mask import mask
from shapely.ops import transform

B = "40111708101010000"
N = "40111705101010000"
WEST = "40111707101010000"


def load():
    with (P / "private").open("rb") as inp:
        return pickle.load(inp)


def nf():
    return sh.STRtree(list(parts(sh.from_wkb((P / "nf").read_bytes()))))


def tiles(data):
    plan = defaultdict(list)
    for i, x in data.items():
        if x["nf_m"] is None or x["nf_m"] > 12:
            continue
        l, b, h, u = transform(edge.ll, x["q"]).bounds
        for y in range(math.floor(b), math.ceil(u)):
            for lon in range(math.floor(l), math.ceil(h)):
                plan[f"n{y+1}w{-lon}"].append(i)
    return plan


def inspect():
    data = load()
    plan = tiles(data)
    save(P / "plan", plan)
    print(
        len(plan),
        sum(map(len, plan.values())),
        [(k, len(v)) for k, v in sorted(plan.items())],
        flush=True,
    )
    print(
        "trio",
        [
            (i, data[i]["nf_m"], data[i]["dist"], data[i]["q"].area)
            for i in [WEST, B, N]
        ],
        flush=True,
    )


def measure(ds, p, tree):
    z, t = mask(ds, [p], crop=True, filled=False, indexes=1)
    if not z.count():
        return
    y, x = np.unravel_index(z.argmax(), z.shape)
    point = sh.Point(t * (x + 0.5, y + 0.5))
    center = transform(edge.xy, point)
    cell = transform(edge.xy, sh.box(*(t * (x, y + 1)), *(t * (x + 1, y))))
    return dict(
        high_m=float(z.max()),
        lat=point.y,
        lon=point.x,
        cell_gap_m=cell.distance(tree.geometries[tree.nearest(cell)]),
        center_gap_m=center.distance(tree.geometries[tree.nearest(center)]),
    )


def terrain():
    data = load()
    tree = nf()
    plan = read(P / "plan")
    import os

    for tile, ids in sorted(
        plan.items(), key=lambda kv: (WEST not in kv[1], -len(kv[1]))
    )[int(os.environ.get("SPLIT", 0)) :: int(os.environ.get("WORKERS", 1))]:
        dest = P / (tile + ".max")
        if dest.exists():
            continue
        setup(tile)
        s.W = W / tile
        geos = {i: transform(edge.ll, data[i]["q"]) for i in ids}
        print("tile", tile, len(ids), flush=True)
        try:
            file = fill.source(tile, geos.values())
        except OSError as exc:
            print(tile, str(exc), flush=True)
            if str(exc) == "404":
                save(dest, dict(unavailable=404))
                d.clean(tile)
                continue
            raise
        with edge.rio.open(file) as ds:
            out = {i: measure(ds, g, tree) for i, g in geos.items()}
            if WEST in out:
                print("West", out[WEST], flush=True)
        save(dest, out)
        print("measured", tile, len(out), r.log["reserved"], flush=True)
        save(
            P / (tile + ".meter"),
            dict(
                reserved=r.log["reserved"],
                requests=len(r.log["requests"]),
                min_free=min(
                    (x["free_bytes"] for x in r.log["requests"]), default=r.guard()
                ),
                cached=file.parent != s.W,
            ),
        )
        d.clean(tile)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
