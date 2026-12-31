from grid66 import *
from ledger66 import trees, edge
import numpy as np
import math, os, sys
from snowrecon_rank_mt58 import distances


def roads(area):
    if not (WORK / "tl_2025_49029_roads.zip").exists():
        (WORK / "tl_2025_49029_roads.zip").symlink_to(
            n.w.CACHE / "tl_2025_49029_roads.zip"
        )
    n.county_shapes()
    with (
        patch.object(n.w, "CACHE", WORK)
        if area.centroid.x > -112
        else patch.object(n.w, "CACHE", n.w.CACHE)
    ):
        lines = n.roads(area, area.centroid.x)
    assert lines is not None
    return lines


def high(r, raw, z, t):
    _, nf, _ = trees(r in MT)
    fwd = n.w.projector(next(iter(raw.values())).centroid.x)[0]
    extent = transform(edge.xy, sh.union_all(list(raw.values()))).envelope.buffer(100)
    forest = transform(fwd, transform(edge.ll, edge.clip(nf, extent)))
    forest = sh.union_all(
        [forest]
        + [
            transform(fwd, sh.geometry.shape(x["geometry"]))
            for x in read(WORK / f"{r}.state")
            if x["forest"]
        ]
    )
    out = {}
    for i, g in raw.items():
        p = transform(fwd, g)
        if forest.is_empty or p.distance(forest) > 5:
            continue
        band = e.a.geometry_mask(
            [p.intersection(forest.buffer(5.05))], z.shape, t, invert=True
        )
        ix = np.flatnonzero(band & np.isfinite(z))
        for j in ix[np.argsort(-z.flat[ix], kind="stable")]:
            y, x = divmod(int(j), z.shape[1])
            point = sh.Point(t * (x + 0.5, y + 0.5))
            if p.covers(point) and point.distance(forest) <= 5:
                out[i] = dict(
                    elevation_m=float(z.flat[j]), distance_m=point.distance(forest)
                )
                break
    return out


def run(r):
    k = f"dem{r}"
    raw = private(r)
    approved(r)
    data = read(D / f"{r}.json")
    folder = WORK / f"compare{r}"
    folder.mkdir(exist_ok=True)
    for ext in ["info", "npy"]:
        dst = folder / f"block.{ext}"
        if not dst.exists():
            dst.symlink_to(WORK / f"{k}.{ext}")
    meta = read(folder / "block.info")
    z = np.load(folder / "block.npy", mmap_mode="r")
    x, _, _, y = meta["bounds"]
    t = e.a.Affine(1, 0, x, 0, -1, y)
    road = roads(sh.union_all(list(raw.values())))
    save(D / f"{r}-grid.json", dict(meta=meta, high=high(r, raw, z, t)))
    ordered = sorted(
        data["layouts"], key=lambda a: (a != "+".join(data["roots"]), a.count("+"), a)
    )
    for key in ordered:
        path = folder / key
        if (
            path.exists()
            or key.count("+") >= 3
            or data["layouts"][key]["status"] != "eligible_for_lidar"
        ):
            continue
        g = sh.union_all([raw[i] for i in key.split("+")])
        epsg, p, _ = e.a.route.project(n.row(key, g))
        assert epsg == meta["epsg"]
        l, b, h, j = p.buffer(15).bounds
        col = max(0, 3 * math.floor((l - x) / 3))
        row = max(0, 3 * math.floor((y - j) / 3))
        sub = z[row : 3 * math.ceil((y - b) / 3), col : 3 * math.ceil((h - x) / 3)]
        out = nw.measure(
            folder, key, g, sub, t * e.a.Affine.translation(col, row), road
        )
        assert out["fit"] == data["layouts"][key]["fit"]
        save(path, out)
        print(
            key, out["status"], out.get("assessment"), out.get("return_m"), flush=True
        )


def travel():
    jobs = []
    for r in ORDER:
        raw = private(r)
        for k in read(D / f"{r}.json")["layouts"]:
            jobs.append(
                [
                    k,
                    None,
                    None,
                    sh.geometry.mapping(sh.union_all([raw[i] for i in k.split("+")])),
                ]
            )
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    save(D / "travel.json", {k: n.travel(data, k) for k, *_ in jobs})


if __name__ == "__main__":
    if sys.argv[1] == "travel":
        travel()
    else:
        run(int(sys.argv[1]))
