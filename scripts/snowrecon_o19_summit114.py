"""Distinguish the ascent to the return head from a longer lift to the site high point."""

from snowrecon_o19_114 import (
    D,
    W,
    shapes,
    read,
    save,
    transform,
    edge,
    xy,
    sh,
    m,
    patch,
)
from snowrecon_mtroutes111 import loop, rt, np, sweep, f
from scipy.sparse.csgraph import connected_components


def measure(i):
    v = read(D / f"stop-{i}.json")
    ps = shapes()
    p = sh.union_all([ps[k] for k in v["lots"]])
    job = f.n.row(str(i), transform(edge.ll, p))
    with patch.multiple(m, D=D, W=W):
        raw, t, _, p, inv = m.window("basin", i, job)
    z, t = loop.smaller(raw, t)
    mask = sweep.geometry_mask([p], z.shape, t, invert=True)
    slope = sweep.base_angle(z)
    _, steep = rt.terrain.steep_runs(z, mask & (slope > 35), 3)
    high = int(np.where(mask, z, -np.inf).argmax())
    foot = np.ravel_multi_index(loop.rowcol(t, *xy(*v["best"]["bottom"])), z.shape)
    edges = rt.links(z, mask & ~steep, p, t)
    ascent = rt.ascent(edges, z, foot, high, 25)
    summit = rt.describe(ascent, z, t, p, inv)
    if summit:
        assert f.n.clear(summit, steep, t, p, xy)
    a, d, L, g = edges
    ok = abs(g) <= 25
    graph = rt.csr_matrix((L[ok], (a[ok], d[ok])), shape=(z.size, z.size))
    _, cc = connected_components(graph, directed=False)
    reach = mask & ~steep & (cc.reshape(z.shape) == cc[foot])
    acc = rt.us.above_floor((z, reach, slope, 9), v["fit"])
    days = rt.us.capacity(acc["ski_ac_above_floor"], acc["vert_above_floor_m"])[
        "private_tracked"
    ]["days_without_refill"]
    route = read(D / f"route-{i}.json")
    sections = {}
    for k in v["lots"]:
        geom = transform(xy, transform(edge.ll, ps[k]))
        local = sweep.geometry_mask([geom], z.shape, t, invert=True)
        sections[k] = dict(
            gentle_pct=float(100 * (slope[local] < 15).mean()),
            high=bool(local.flat[high]),
            **{
                name: transform(xy, sh.LineString(path["polyline"]))
                .intersection(geom)
                .length
                for name, path in route["paths"].items()
            },
        )
    print(i, bool(summit), days, acc, flush=True)
    return dict(summit=summit, sections=sections, days=days, **acc)


if __name__ == "__main__":
    save(D / "summits.json", {i: measure(i) for i in range(1, 7)})
