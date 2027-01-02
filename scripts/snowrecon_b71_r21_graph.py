"""Reachability for all starts. Project onto original edges before removing ski hits."""

from snowrecon_b71_r21_land import *


def run():
    setup20()
    starts = sh.points(read(U / "starts"))
    roads = sh.STRtree(
        [line for k in read(U / "groups")["road"] for line, _ in n.road.features(k, 32654)]
    )
    near = roads.geometries[roads.nearest(starts)]
    gates = sh.line_interpolate_point(near, sh.line_locate_point(near, starts))
    area = sh.box(*sh.total_bounds(v.geo(starts))).buffer(0.08)
    ways = pickle.loads((C / "chubu/network").read_bytes())
    edges = []
    nodes = {}
    for _, _, direct, pts in ways:
        if not any(area.contains(sh.Point(x, y)) for _, x, y in pts):
            continue
        for i, x, y in pts:
            nodes[i] = (x, y)
        edges.extend((a[0], b[0], direct) for a, b in zip(pts, pts[1:]) if a[0] != b[0])
    index = {k: i for i, k in enumerate(nodes)}
    coords = sh.get_coordinates(v.local(sh.points(list(nodes.values()))))
    lines = sh.linestrings([[coords[index[a]], coords[index[b]]] for a, b, d in edges])
    tree = sh.STRtree(lines)
    raw = all_lots("15225")
    mask = set(read(U / "routes")["screened"])
    avoid = list(v.local(raw[[i for i, k in enumerate(ids(raw)) if k in mask]]))
    avoid += [
        v.local(g)
        for i, t, g in pickle.loads((C / "chubu/local").read_bytes())
        if "piste:type" in t or "aerialway" in t
    ]
    blocked = set(tree.query(avoid, predicate="intersects")[1])
    graph = defaultdict(set)
    for i, (a, b, d) in enumerate(edges):
        if i in blocked:
            continue
        if d >= 0:
            graph[a].add(b)
        if d <= 0:
            graph[b].add(a)

    @lru_cache(None)
    def reachable(a):
        seen = {a}
        stack = [a]
        while stack:
            for nxt in graph[stack.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    def ends(i, u, out):
        a, b, d = edges[i]
        p = lines[i].interpolate(u)
        options = []
        for key, ok in [(a, d <= 0 if out else d >= 0), (b, d >= 0 if out else d <= 0)]:
            vertex = coords[index[key]]
            leg = sh.LineString([p.coords[0], vertex])
            if (
                leg.length < 1e-7
                or ok
                and (i not in blocked or not any(leg.intersects(g) for g in avoid))
            ):
                options.append(key)
        return options

    base = tree.nearest(starts)
    gate = tree.nearest(gates)
    rows = []
    for s, t, i, j in zip(starts, gates, base, gate):
        u = lines[i].project(s)
        w = lines[j].project(t)
        same = i == j and i not in blocked and (w - u) * edges[i][2] >= 0
        ok = same or any(b in reachable(a) for a in ends(i, u, True) for b in ends(j, w, False))
        rows.append(
            [*v.geo(s).coords[0], s.distance(t), s.distance(lines[i]), t.distance(lines[j]), bool(ok)]
        )
    print(len(rows), sum(t[-1] for t in rows), len(blocked), flush=True)
    write(U / "reach", rows)


if __name__ == "__main__":
    run()
