"""Bound possible station counts for any retained subset of a connected edge group.
The bounding rectangle contains all area-weighted centroids. One degree on either
axis is less than 112 km here. This is an upper bound only, never a snow fit.
"""

from lane123 import *
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from collections import Counter


def run():
    data = m.load("inventory")
    result = []
    for c in counties:
        bank = f.load(c)
        ids = [x["lot"] for x in data if x["county"] == c and x["gap_m"] <= 5]
        tree = f.sh.STRtree([bank[i] for i in ids])
        i, j = tree.query(tree.geometries, predicate="intersects")
        count, labels = connected_components(
            coo_matrix(([1] * len(i), (i, j)), shape=(len(ids), len(ids))),
            directed=False,
        )
        for label in range(count):
            group = [k for k, a in zip(ids, labels) if a == label]
            box = f.sh.total_bounds([f.transform(f.grid.inv, bank[i]) for i in group])
            x, y, r, t = box
            point = ((y + t) / 2, (x + r) / 2)
            radius = 60 + 112 * ((r - x) + (t - y)) / 2
            g = replay.gates
            candidates = [
                k
                for k, (_, _, pos) in g.inventory().items()
                if g.sl.distance(point, pos) <= radius and g.annual(k)
            ]
            result.append(
                dict(
                    county=c,
                    lots=sorted(group),
                    bounds=box.tolist(),
                    radius_km=radius,
                    upper_n=len(candidates),
                )
            )
    print(Counter((v["county"], v["upper_n"]) for v in result))
    m.save("station-bounds", result)


if __name__ == "__main__":
    with live():
        run()
