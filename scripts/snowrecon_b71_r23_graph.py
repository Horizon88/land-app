"""Join only actual permitted edges. Search outward from witnessed corridor lots."""

from snowrecon_b71_r23_corpus import *
from itertools import combinations


def connected(t):
    layer = {(i,) for i, x in enumerate(t["dist"]) if x is not None and x <= 1000}
    for size in range(1, 6):
        yield from sorted(layer)
        if size < 5:
            layer = {
                tuple(sorted((*g, a))) for g in layer for i in g for a in t["edges"][i] if a not in g
            }


def build():
    setup20()
    z = read(D23 / "meta")
    parts = {}
    elig = {}
    for pre in sorted({x["k"][:2] for x in z["lots"].values()}):
        parts.update(pickle.loads((D23 / ("parts" + pre)).read_bytes()))
        elig.update(read(D23 / ("land" + pre)))
    z["towns"] = {}
    for h, x in z["lots"].items():
        x.update(elig[h])
    for k in sorted({x["k"] for x in z["lots"].values()}):
        hs = sorted(h for h in parts if z["lots"][h]["k"] == k)
        ps = [parts[h] for h in hs]
        tree = sh.STRtree(ps)
        edges = [[] for h in hs]
        for i, p in enumerate(ps):
            for j in map(int, tree.query(p, predicate="intersects")):
                if i >= j:
                    continue
                cut = sh.intersection(p, ps[j], grid_size=1e-6)
                if cut.length and cut.buffer(-2.5).is_empty:
                    edges[i].append(j)
                    edges[j].append(i)
        keys = set()
        for p in ps:
            w, s, e, north = v.geo(p.envelope.buffer(1020)).bounds
            a, b = map(int, core.tile_xy(north, w, 16))
            c, d = map(int, core.tile_xy(s, e, 16))
            keys.update(f"16/{x}/{y}" for x in range(a, c + 1) for y in range(b, d + 1))
        road = {u: hashfile(locate20(u)) for u in sorted(keys) if locate20(u).is_file()}
        lines = [g for u in road for g, _ in n.road.features(u, 32654)]
        dist = [None] * len(hs)
        if lines:
            r = sh.STRtree(lines)
            dist = sh.distance(ps, r.geometries[r.nearest(ps)]).tolist()
        t = dict(
            ids=hs,
            edges=[sorted(e) for e in edges],
            dist=dist,
            road=road,
            missing=sorted(keys - set(road)),
        )
        z["towns"][k] = t
        count = Counter(len(g) for g in connected(t))
        print(
            k,
            len(hs),
            len(road),
            sum(x != None and x <= 1000 for x in dist),
            sum(count.values()),
            flush=True,
        )
    write(D23 / "graph", z)


if __name__ == "__main__":
    build()
