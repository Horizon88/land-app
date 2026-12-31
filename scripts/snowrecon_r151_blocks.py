from snowrecon_r151_screen import *
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import snowrecon_hok_b71_r3 as r3
from snowrecon_hok_b71_r2 import local, geo, old


def graph():
    counts, pool = load("filtered")
    ids = sorted(i for i, (g, x) in pool.items() if "stop" not in x)
    gs = np.array([pool[i][0] for i in ids])
    a, b = sh.STRtree(gs).query(gs, predicate="intersects")
    m = a < b
    u, v = a[m], b[m]
    shared = sh.intersection(gs[u], gs[v])
    ok = sh.length(shared) > 0
    for j in np.flatnonzero(sh.area(shared) > 0):
        cut = local(shared[j])
        if not cut.buffer(-2.5).is_empty:
            ok[j] = False
    edges = np.array([u[ok], v[ok]])
    n, lab = connected_components(
        coo_matrix((np.ones(ok.sum()), edges), shape=(len(ids), len(ids))),
        directed=False,
    )
    groups = [[] for i in range(n)]
    for i, j in zip(ids, lab):
        groups[j].append(i)
    shapes = []
    rows = []
    for members in groups:
        g = sh.union_all([pool[i][0] for i in members])
        shapes.append(g)
        z = local(g)
        if not z.is_valid:
            z = z.buffer(0)
        dist = min(pool[i][1]["m"] for i in members)
        row = dict(
            members=members,
            area=z.area,
            tier=min(pool[i][1]["tier"] for i in members),
            m=dist,
        )
        if z.area < 30000:
            row.update(reason="area", limit=30000, margin=30000 - z.area)
        else:
            inner = z.buffer(-10)
            length = max(
                (
                    math.hypot(c - a, d - b)
                    for a, b, c, d in sh.bounds(sh.get_parts(inner))
                ),
                default=0.0,
            )
            row["diagonal"] = length
            if length < 300:
                row.update(reason="inset diagonal", limit=300, margin=300 - length)
        rows.append(row)
    print(n, collections.Counter(x.get("reason") for x in rows), flush=True)
    print(
        sorted(
            [(x["area"], i, len(x["members"])) for i, x in enumerate(rows)],
            reverse=True,
        )[:15]
    )
    save("blocks", shapes)
    dump(T / "graph151", dict(rows=rows, edges=edges.T.tolist(), ids=ids))


if __name__ == "__main__":
    graph()
