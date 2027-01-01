"""Spend the remaining coarse allowance on the highest prior ranks in uncovered groups."""

from union92 import *


def tasks():
    pools = defaultdict(list)
    for r in ranks():
        if tile(r).exists() or not read(W / f"union-{r['index']}")["area_m2"]:
            continue
        g = next(k for k, cs in groups.items() if r["area"] in cs)
        pools[g].append(r)
    return [pools[g][i] for i in range(15) for g in groups if len(pools[g]) > i]


def expand():
    rows = tasks()
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        4
    ) as pool:
        list(pool.map(win.fetch, [("UT", r) for r in rows]))


if __name__ == "__main__":
    expand()
