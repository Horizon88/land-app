"""Reopen connected swaps if a readmission enters the Uonuma two-hop pool."""

from snowrecon_b71_r12_native import *


def swaps():
    configure()
    k = "15225"
    delta = read(T / ("delta" + k))
    row = read(inp.B71_R10)["rows"][0]
    idx = {h: i for i, h in enumerate(ids(lots(k)))}
    first = {
        idx[h] for h, t in row["land"]["lots"].items() if not t["member"] and t["gap"] <= 5 and h in idx
    }
    root = set(row["group"])
    assert len(first) == 21
    extra = {int(i) for i, r in delta["new"].items() if first.intersection(r["edges"])}
    assert not any(root.intersection(r["edges"]) for r in delta["new"].values())
    gs = whole(k)
    flags = read(T / ("land" + k))["flags"]
    new = [t["index"] for t in read(T / ("forest" + k)).values() if t["admitted"]]
    active = gs[np.r_[np.flatnonzero(np.asarray(flags) == ""), new]]
    pool = set(read(T / "groups")["pool"]) | extra

    @lru_cache(None)
    def adj(i):
        out = set()
        for j in pool - {i}:
            cut = active[i].intersection(active[j])
            if cut.length and core.to_metres(cut, 32654).buffer(-2.5).is_empty:
                out.add(j)
        return out

    frontier = {(i,) for i in root}
    groups = []
    for _ in range(5):
        groups.extend(sorted(t for t in frontier if extra.intersection(t)))
        frontier = {
            tuple(sorted((*t, j))) for t in frontier for j in set.union(*(adj(i) for i in t)) - set(t)
        }
    outcomes = collections.Counter()
    rows = []
    for group in groups:
        g = sh.union_all(active[list(group)])
        q = dict(k=k, group=group, shape=v.m.few.c.digest(g), keys=v.tilekeys(g))
        with patch.object(parent, "site", lambda _: g):
            outcomes[process(q)] += 1
        rows.append(q)
    print(len(extra), len(rows), outcomes, flush=True)
    write(T / "swaps", rows)


if __name__ == "__main__":
    swaps()
