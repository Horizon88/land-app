"""Append newly eligible members after the frozen census indices. Rebuild adjacency offline."""

from snowrecon_b71_r12_readmit import *
import itertools


def growth(k):
    dest = T / ("delta" + k)
    if dest.exists():
        return
    audit = read(T / ("forest" + k))
    admitted = [h for h, t in audit.items() if t["admitted"]]
    if not admitted:
        write(dest, dict(new={}, sets=[], members={}))
        return
    gs = whole(k)
    flags = read(T / ("land" + k))["flags"]
    old = np.flatnonzero(np.asarray(flags) == "")
    idx = np.r_[old, [audit[h]["index"] for h in admitted]]
    active = gs[idx]
    start = len(old)
    labels = ids(active)
    assert labels[start:] == admitted
    tree = sh.STRtree(active)
    alltree = sh.STRtree(gs)
    crs = read(CENSUS)["towns"][k]["crs"]
    m = core.to_metres(active, crs)

    @lru_cache(None)
    def adjacent(i):
        jj = tree.query(active[i], predicate="intersects")
        jj = jj[jj != i]
        cuts = sh.intersection(active[i], active[jj])
        ok = sh.length(cuts) > 0
        z = np.flatnonzero(sh.area(cuts) > 0)
        if len(z):
            ok[z] = sh.is_empty(sh.buffer(core.to_metres(cuts[z], crs), -2.5))
        return set(jj[ok].tolist())

    admitted_indices = {audit[h]["index"] for h in admitted}
    new = {}
    groups = set()
    for i in range(start, len(active)):
        # Include point contacts and already excluded lots in neighbour accounting.
        raw = alltree.query(active[i], predicate="intersects")
        stops = collections.Counter(flags[j] for j in raw if flags[j] and j not in admitted_indices)
        new[i] = dict(edges=sorted(adjacent(i)), touching=len(raw) - 1, otherStops=stops)
        groups.add((i,))
        for j in adjacent(i):
            groups.add(tuple(sorted((i, j))))
            for l in (adjacent(j) | adjacent(i)) - {i, j}:
                groups.add(tuple(sorted((i, j, l))))
    b = sh.bounds(m)
    span = np.hypot(*(b[:, 2:] - b[:, :2]).T)
    areas = sh.area(m)
    todo = []
    counts = collections.Counter()
    for group in sorted(groups, key=lambda a: (len(a), a)):
        if max(span[i] for i in group) < 150:
            counts["no 150 m contributor"] += 1
            continue
        if sum(areas[i] for i in group) < 6000 + 100 * np.pi:
            counts["capsule area"] += 1
            continue
        extent = b[list(group)]
        if math.hypot(*(extent[:, 2:].max(0) - extent[:, :2].min(0) - 20)) < 300:
            counts["inset box"] += 1
            continue
        todo.append(group)
    members = {i: labels[i] for i in sorted({j for group in groups for j in group})}
    write(dest, dict(new=new, sets=todo, members=members, counts=counts))
    print(k, len(new), len(groups), len(todo), flush=True)


if __name__ == "__main__":
    import time

    todo = priority()
    while todo:
        for k in todo[:]:
            if not (T / ("forest" + k)).exists():
                continue
            growth(k)
            todo.remove(k)
        if todo:
            time.sleep(5)
