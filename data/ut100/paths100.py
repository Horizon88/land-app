"""Every intermediate node can be a return endpoint. Search downhill from all tops."""

import numpy as np
import shapely as sh
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from snowrecon_r2_route_detail import coords, follow


def sweep(edges, z, slope, floor, t, roads):
    a, b, length, grade = edges
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[a] & band.flat[b] & (np.abs(grade) >= 15) & (np.abs(grade) <= 25)
    low = np.where(grade[ok] > 0, a[ok], b[ok])
    high = np.where(grade[ok] > 0, b[ok], a[ok])
    tops = np.setdiff1d(high, low)
    if not len(tops):
        return [], {}
    # D8 strictly downhill. A higher source outranks every possible distance tie.
    heights, ranks = np.unique(-z.flat[tops], return_inverse=True)
    weight = (length[ok].max() + 1) * z.size
    graph = csr_matrix(
        (
            np.r_[length[ok], ranks * weight],
            (np.r_[high, np.full(len(tops), z.size)], np.r_[low, tops]),
        ),
        shape=(z.size + 1, z.size + 1),
    )
    dist, prev = dijkstra(graph, indices=z.size, return_predecessors=True)
    ends = np.unique(low)
    h = -heights[np.floor(dist[ends] / weight).astype(int)]
    drop = h - z.flat[ends]
    points = sh.points(coords(t, ends, z.shape))
    # query_nearest may reorder inputs.
    indices, gaps = roads.query_nearest(points, return_distance=True, all_matches=False)
    gaps = gaps[np.argsort(indices[0])]
    assert len(gaps) == len(ends)
    good = (h >= floor) & (drop >= 150)
    near = gaps <= 1000

    def select(mask, first, second):
        i = np.flatnonzero(mask)
        if not len(i):
            return None
        return i[np.lexsort((ends[i], second[i], first[i]))[0]]

    best = select(near & (h >= floor), -drop, gaps)
    closest = select(good, gaps, -drop)
    longest = select(good, -drop, gaps)

    def point(i):
        if i is None:
            return None
        return dict(return_m=float(drop[i]), road_m=float(gaps[i]), cell=int(ends[i]))

    audit = dict(
        ends=len(ends),
        qualified=int(good.sum()),
        reachable=int((good & near).sum()),
        longest=point(longest),
        closest=point(closest),
        road_best=point(best),
    )
    if best is None:
        best = closest
    if best is None:
        best = select(np.ones_like(near), -drop, gaps)
    audit["selected"] = point(best)
    return follow(prev, ends[best])[:-1][::-1], audit
