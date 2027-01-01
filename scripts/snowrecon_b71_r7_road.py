"""Expand z16 rings by distance. Unseen tile edges bound the nearest public road."""

from snowrecon_b71_r7_tiles import *
import math
from shapely.ops import nearest_points


@lru_cache(None)
def bounds(k):
    _, x, y = map(int, k.split("/"))

    def ll(i, j):
        return (360 * i / 65536 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - j / 32768)))))

    return sh.box(*ll(x, y + 1), *ll(x + 1, y))


@lru_cache(None)
def features(k, crs):
    p = locate(k)
    if not p.stat().st_size:
        return []
    return [
        (core.to_metres(shape(t["geometry"]), crs), t["properties"]["rdCtg"])
        for t in read(p)["features"]
        if t["geometry"]["type"] == "LineString" and scan.public_rdcl(t["properties"])
    ]


@lru_cache(None)
def ring(pt):
    crs = core.local_crs(sh.Point(pt))
    p = core.to_metres(sh.Point(pt), crs)
    x, y = map(int, core.tile_xy(pt[1], pt[0], 16))
    todo = []
    for i in range(x - 6, x + 7):
        for j in range(y - 6, y + 7):
            k = f"16/{i}/{j}"
            todo.append((max(0.0, p.distance(core.to_metres(bounds(k), crs)) - 2), k))
    return p, crs, sorted(todo)


def nearest(pt):
    p, crs, todo = ring(tuple(pt))
    best = float("inf")
    res = dict(base=pt, tested=[], exact=False)
    for low, key in todo:
        if low > best:
            res.update(exact=True, lower=best)
            break
        if not locate(key).exists():
            res.update(lower=low, needed=key)
            break
        res["tested"].append(key)
        for geom, kind in features(key, crs):
            distance = p.distance(geom)
            if distance < best:
                best = distance
                w = nearest_points(p, geom)[1]
                res.update(
                    m=best,
                    kind=kind,
                    key=key,
                    point=list(core.from_metres(w, crs).coords[0]),
                    geometry=mapping(core.from_metres(geom, crs)),
                )
    else:
        res["lower"] = min(best, 2000.0)
    return res


def bases(d):
    trials = d.get("votes", [])
    good = [t for t in trials if t["status"] == "road pending"]
    if good:
        return [(t["index"], t["base"]["point"]) for t in good]
    if trials:
        i = d.get(
            "selected",
            max(trials, key=lambda t: (not t["status"].startswith("unresolved"), t["median"], t["p25"]))[
                "index"
            ],
        )
        return [(i, trials[i]["base"]["point"])]
    return [(None, d["reference"]["point"])]


def roads(rows):
    init()
    selected = {d["id"]: bases(d) for d in rows}
    points = list(dict.fromkeys(tuple(pt) for row in selected.values() for i, pt in row))
    # Reserve one centre tile per seed before expanding for qualifying bases.
    acquire([ring(tuple(v[0][1]))[2][0][1] for v in selected.values()])
    for group in [
        [tuple(p) for d in rows if d["verdict"] == "road pending" for i, p in selected[d["id"]]],
        points,
    ]:
        while len(list(D.glob("16-*"))) < 300:
            needed = [r["needed"] for p in group for r in [nearest(p)] if "needed" in r]
            if not needed:
                break
            n = len(list(D.glob("16-*")))
            acquire(needed)
            if len(list(D.glob("16-*"))) == n:
                break
    report = {k: [dict(nearest(p), index=i) for i, p in vv] for k, vv in selected.items()}
    write(T / "roads", report)
    print(len(points), len(list(D.glob("16-*"))), sum(r[0]["exact"] for r in report.values()))


if __name__ == "__main__":
    roads([read(T / x["id"]) for x in seeds()])
