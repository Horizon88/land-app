"""Regrow sets touching a changed lot. Historical ordinals stay fixed even if emptied."""

from snowrecon_b71_r12_permit import *
from snowrecon_b71_r10_grain import chord
from snowrecon_b71_r12_recheck import points


def inventory(k):
    gs = whole(k)
    f = np.asarray(read(T / ("land" + k))["flags"])
    rows = read(T / ("permit" + k))
    cuts = read(T / ("kept" + k))
    prior = read(T / ("priorLot" + k))
    trimmed = {int(i): sh.from_wkb(w) for i, w in read(T / ("saved" + k)).items()}
    indices = np.flatnonzero(f == "").tolist()
    assert len(indices) == read(CENSUS)["towns"][k]["eligible"]
    changed = set(trimmed)
    for was in (True, False):
        for h, d in rows.items():
            if d["wasAdmitted"] != was:
                continue
            i = len(indices)
            indices.append(d["index"])
            d["ordinal"] = i
            if d["trimmed"]:
                trimmed[i] = sh.from_wkb(cuts[str(d["index"])])
            if d["trimmed"] or not was:
                changed.add(i)
    return gs, f, indices, rows, prior, trimmed, changed


def rebuild(k):
    disk()
    gs, f, indices, rows, prior, trimmed, changed = inventory(k)
    active = gs[indices]
    rawtree = sh.STRtree(gs)
    lookup = dict(zip(indices, range(len(indices))))

    @lru_cache(None)
    def part(i):
        return trimmed[i] if i in trimmed else v.local(active[i])

    @lru_cache(None)
    def adj(i):
        result = set()
        if not part(i).area:
            return result
        for a in rawtree.query(active[i], predicate="intersects").tolist():
            j = lookup.get(a)
            if j is None or j == i:
                continue
            cut = sh.intersection(part(i), part(j), grid_size=1e-6)
            if cut.length and cut.buffer(-2.5).is_empty:
                result.add(j)
        return result

    edges = {}
    groups = set()
    for i in sorted(changed):
        if not part(i).area:
            continue
        raw = rawtree.query(active[i], predicate="intersects")
        edges[i] = dict(
            edges=sorted(adj(i)),
            touching=len(raw) - 1,
            stops=collections.Counter(f[j] for j in raw if j not in lookup),
        )
        groups.add((i,))
        for j in adj(i):
            groups.add(tuple(sorted((i, j))))
            for l in (adj(i) | adj(j)) - {i, j}:
                groups.add(tuple(sorted((i, j, l))))
    if k == "15225":
        row = read(inp.B71_R10)["rows"][0]
        root = set(row["group"])
        around = rawtree.query(v.geo(v.local(sh.union_all(active[list(root)])).buffer(5.1).envelope))
        first = {
            lookup[j]
            for j, h in zip(around, ids(gs[around]))
            if j in lookup and row["land"]["lots"].get(h, {}).get("gap", 99) <= 5
        } - root
        pool = root | first | set.union(*(adj(i) for i in root | first))
        frontier = {(i,) for i in root}
        print("swaps", len(first), len(pool), len(pool & changed), flush=True)
        for _ in range(5):
            groups.update(t for t in frontier if changed.intersection(t))
            frontier = {
                tuple(sorted((*a, j)))
                for a in frontier
                for j in (set.union(*(adj(i) for i in a)) & pool) - set(a)
            }
    members = sorted(set(edges) | {i for t in groups for i in t})
    hashes = dict(zip(members, ids(active[members])))
    print(k, "sets", len(groups), flush=True)
    bounds = {i: part(i).bounds for i in members}
    areas = {i: part(i).area for i in members}
    spans = {i: math.dist(b[:2], b[2:]) for i, b in bounds.items()}
    banned, blocks = excluded()
    cases = []
    stops = []
    for t in sorted(groups, key=lambda x: (len(x), x)):
        span = max(spans[i] for i in t)
        if span < 150:
            stops.append([t, "contributor", span])
            continue
        area = sum(areas[i] for i in t)
        if area < 6000 + 100 * math.pi:
            stops.append([t, "area", area])
            continue
        x, y, a, b = zip(*(bounds[i] for i in t))
        diagonal = math.hypot(max(a) - min(x) - 20, max(b) - min(y) - 20)
        if diagonal < 300:
            stops.append([t, "box", diagonal])
            continue
        pieces = np.array([part(i) for i in t])
        m = sh.union_all(pieces, grid_size=1e-6)
        if m.geom_type != "Polygon":
            stops.append([t, "unresolved disconnected parts", len(sh.get_parts(m))])
            continue
        g = v.geo(m)
        h = v.m.few.c.digest(g)
        if h in banned or v.m.r.gid(g) in banned or tuple(sorted(hashes[i] for i in t)) in blocks:
            stops.append([t, "previous scope", h])
            continue
        span, line = chord(pieces)
        if not line:
            stops.append([t, "span" if span < 300 else "unresolved chord", span])
            continue
        cases.append(dict(group=t, shape=h, keys=v.tilekeys(g)))
    print(k, "native queue", len(cases), flush=True)
    write(T / ("regrow" + k), dict(edges=edges, members=hashes, stops=stops, cases=cases))


if __name__ == "__main__":
    follow(rebuild, "regrow", lambda k: all((T / (s + k)).exists() for s in ["permit", "priorLot"]), 3)
