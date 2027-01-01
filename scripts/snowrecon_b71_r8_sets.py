"""Enumerate connected sets in canonical order without dropping singletons."""

from snowrecon_b71_r8_scope import *
from itertools import combinations
from collections import Counter


def graph(geoms):
    tree = sh.STRtree(geoms)
    adj = [set() for _ in geoms]
    for i, g in enumerate(geoms):
        for j in tree.query(g, predicate="intersects"):
            if j <= i:
                continue
            h = g.intersection(geoms[j])
            if h.length > 0 and h.buffer(-2.5).is_empty:
                adj[i].add(int(j))
                adj[j].add(i)
    return adj


def groups(adj):
    def visit(a, front, used):
        yield tuple(sorted(a))
        if len(a) == 5:
            return
        while front:
            j = min(front)
            front.remove(j)
            used.add(j)
            yield from visit(a + [j], front | (adj[j] - used), used.copy())

    for i in range(len(adj)):
        yield from visit([i], {j for j in adj[i] if j > i}, set(range(i + 1)))


def yuzawa():
    lots = read(L7)["cover"]["lots"]
    ids = sorted(k for k, v in lots.items() if v["member"] and not v["stop"])
    assert len(ids) == 274
    g = [shape(lots[k]["geometry"]) for k in ids]
    return ids, g, graph(g)


def census():
    ids, g, adj = yuzawa()
    assert abs(sum(p.area for p in g) - sh.union_all(g).area) < 1e-16 and all(p.area > 0 for p in g)
    print(len(ids), max(map(len, adj)), flush=True)
    c = Counter()
    h = hashlib.sha256()
    for row in groups(adj):
        c[len(row)] += 1
        h.update(np.asarray(row, dtype="<u2").tobytes() + b"\xff\xff")
    print(c, flush=True)
    write(
        T / "sets",
        dict(
            ids=ids,
            edges=[[i, j] for i, a in enumerate(adj) for j in sorted(a) if j > i],
            counts=c,
            digest=h.hexdigest(),
        ),
    )


if __name__ == "__main__":
    census()
