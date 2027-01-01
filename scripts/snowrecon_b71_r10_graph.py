"""Enumerate adjoining large-lot sets without a seed or combination cap."""

from snowrecon_b71_r10_land import *
import itertools, pickle, sys


def graph(code):
    land = read(T / ("land" + code))
    idx = np.flatnonzero(np.asarray(land["flags"]) == "")
    gs = whole(code)[idx]
    if not len(gs):
        return gs, [], [], [], 0
    crs = core.local_crs(sh.box(*sh.total_bounds(gs)))
    m = core.to_metres(gs, crs)
    box = sh.bounds(m)
    span = np.hypot(*(box[:, 2:] - box[:, :2]).T)
    big = np.flatnonzero(span >= 150)
    tree = sh.STRtree(gs)
    adj = collections.defaultdict(set)
    todo = big
    for _ in range(2):
        i, j = tree.query(gs[todo], predicate="intersects")
        a = todo[i]
        keep = a != j
        a, b = a[keep], j[keep]
        for t in range(0, len(a), 15000):
            x, y = a[t : t + 15000], b[t : t + 15000]
            cut = sh.intersection(gs[x], gs[y])
            ok = sh.length(cut) > 0
            z = np.flatnonzero(sh.area(cut) > 0)
            if len(z):
                ok[z] = sh.is_empty(sh.buffer(core.to_metres(cut[z], crs), -2.5))
            for p, q in zip(x[ok].tolist(), y[ok].tolist()):
                adj[p].add(q)
                adj[q].add(p)
        todo = np.array(list(set(adj) - set(big)), int)
    return gs, box, big, adj, crs


def sets(big, adj):
    seen = set(big)
    for a in big.tolist():
        yield (a,)
        for b in adj[a]:
            if b in seen and b < a:
                continue
            yield tuple(sorted((a, b)))
        for b in adj[a]:
            if b in seen and b < a:
                continue
            for c in adj[b] | adj[a]:
                if c == a or c == b or c in seen and c < a or c in adj[a] and c < b:
                    continue
                yield tuple(sorted((a, b, c)))


def run(k):
    disk()
    gs, box, big, adj, crs = graph(k)
    tally = collections.Counter()
    todo = []
    areas = sh.area(core.to_metres(gs, crs)) if len(gs) else []
    from math import hypot

    for group in sets(big, adj):
        n = len(group)
        if sum(areas[i] for i in group) < 6000 + 100 * np.pi:
            tally["area" + str(n)] += 1
            continue
        b = [box[i] for i in group]
        if (
            hypot(
                max(t[2] for t in b) - min(t[0] for t in b) - 20,
                max(t[3] for t in b) - min(t[1] for t in b) - 20,
            )
            < 300
        ):
            tally["span" + str(n)] += 1
            continue
        todo.append(group)
    print(k, len(gs), len(big), len(todo), tally, flush=True)
    path = T / ("graph" + k)
    path.write_bytes(pickle.dumps((crs, dict(adj), todo, tally)))


if __name__ == "__main__":
    for k in sys.argv[1:]:
        run(k)
