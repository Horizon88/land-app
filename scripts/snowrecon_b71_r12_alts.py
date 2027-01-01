"""All connected swaps and additions retaining at least one member, plus shrink tests."""

from snowrecon_b71_r10_native import *
import snowrecon_inputs as inp

K = "15225"


def assemble():
    row = read(inp.B71_R10)["rows"][0]
    gs = lots(K)
    tree = sh.STRtree(gs)
    root = set(row["group"])
    index = {h: i for i, h in enumerate(ids(gs))}
    first = {
        index[h]
        for h, t in row["land"]["lots"].items()
        if not t["member"] and t["gap"] <= 5 and h in index
    }
    assert len(first) == 21
    assert set(index[h] for h, t in row["land"]["lots"].items() if t["member"]) == root

    @lru_cache(None)
    def adj(i):
        result = set()
        for j in tree.query(gs[i], predicate="intersects").tolist():
            if i == j:
                continue
            cut = gs[i].intersection(gs[j])
            if cut.length and core.to_metres(cut, 32654).buffer(-2.5).is_empty:
                result.add(j)
        return result

    pool = root | first | set.union(*(adj(i) for i in first))
    frontier = {(j,) for j in root}
    groups = []
    for _ in range(5):
        groups.extend(sorted(frontier))
        frontier = {
            tuple(sorted((*a, j)))
            for a in frontier
            for j in (set.union(*(adj(i) for i in a)) & pool) - set(a)
        }
    print("pool", len(pool), "connected", len(groups), flush=True)
    write(T / "groups", dict(pool=sorted(pool), groups=groups))
    return groups


def makequeue():
    gs = lots(K)
    groups = read(T / "groups")["groups"]
    root = read(inp.B71_R10)["rows"][0]
    queue = []
    for group in groups:
        g = sh.union_all(gs[group])
        h = v.m.few.c.digest(g)
        queue.append(dict(k=K, group=group, shape=h, keys=v.tilekeys(g)))
    write(T / "altqueue", queue)
    print(len(queue), len(set(q["shape"] for q in queue)), len(set(k for q in queue for k in q["keys"])))


if __name__ == "__main__":
    assemble()
    makequeue()
