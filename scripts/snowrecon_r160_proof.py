"""Prove corridor absence or report the distance to the unobserved tile frontier."""

from snowrecon_r160_roads import *


@lru_cache(None)
def box(k):
    _, x, y = map(int, k.split("/"))

    def pt(i, j):
        return i * 360 / 65536 - 180, math.degrees(
            math.atan(math.sinh(math.pi * (1 - 2 * j / 65536)))
        )

    return local(sh.box(*pt(x, y + 1), *pt(x + 1, y))).buffer(0.1)


def point(g):
    return list(geo(g).coords[0])


def first():
    a, g, ids, ring, stop, ks = load("first")
    files = load("extraFiles")
    extra = set(ks)
    for i in g:
        extra.update(roadkeys(g[i].envelope.buffer(3100)))
    used = extra.intersection(files)
    tree, refs = network(used, files)
    unseen = sh.STRtree([box(k) for k in sorted(extra - used)])
    baseline = read(inp.R158)
    roads = {}
    for k, v in baseline["rows"].items():
        p = local(sh.Point(v["point"]))
        seg = tree.geometries[tree.nearest(p)]
        roads[k] = p.distance(seg)
        assert abs(roads[k] - v["road"]) < 1e-6, (k, roads[k], v["road"])
    results = {}
    for i, h in g.items():
        b = h.buffer(-10)
        j = tree.nearest(b)
        seg = tree.geometries[j]
        gap = b.distance(seg)
        missing = min(4100.0, b.distance(unseen.geometries[unseen.nearest(b)]))
        lower = min(gap, missing)
        assert lower > 1000
        line = sh.shortest_line(b, seg)
        results[i] = dict(
            status="no corridor",
            limit=1000,
            margin=lower - 1000,
            lowerM=lower,
            exact=gap <= missing,
            observedM=gap,
            edge=point(sh.Point(line.coords[0])),
            road=point(sh.Point(line.coords[-1])),
            segment=sh.geometry.mapping(geo(seg)),
            tile=refs[j][0],
            closestBase=None,
        )
    print(
        len(results),
        sum(x["exact"] for x in results.values()),
        min(x["lowerM"] for x in results.values()),
        len(used),
    )
    write(
        T / "proof",
        dict(
            results=results,
            baseRoads=roads,
            pins={k: sha(files[k].read_bytes()) for k in sorted(used)},
        ),
    )


if __name__ == "__main__":
    first()
