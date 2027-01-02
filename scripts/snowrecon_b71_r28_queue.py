"""Only the 778941 capped rows, with updated native bounds for newly cached keys."""

from snowrecon_b71_r28_native import *


def queue():
    c, a, src = prepare()
    old = order27(c, a, src)
    prev = packed("docs/snowrecon_b71_r27_search.json.gz")
    assert list(old[: len(prev)]) == [i for i, _ in prev]
    rows = old[len(prev) :]
    assert len(rows) == 778941
    t = c["towns"][K]
    setup(K, t)
    d = src["lots"][K]
    used = set(map(int, a["idx"][rows].flatten())) - {0}
    changed = {u for u in read(D / "reserve")["events"] if u.startswith("17/") and tile(u).exists()}
    changed = {u: hashfile(tile(u)) for u in sorted(changed)}
    updates = {}
    for j in sorted(used):
        if set(d[str(j)]["keys"]) & changed.keys():
            updates[str(j)] = b.getlot((K, t["ids"][j - 1]))
            d[str(j)] = updates[str(j)]
    print("affected", len(updates), flush=True)
    g = a["idx"][rows]
    lo = np.full(len(t["ids"]) + 1, np.inf)
    hi = -lo
    z = lo.copy()
    good = np.zeros(len(lo), bool)
    for j in used:
        x = d[str(j)]
        if "lo" in x:
            lo[j], hi[j] = x["lo"], x["hi"]
        if "lowest" in x:
            z[j] = x["lowest"]["z"]
            good[j] = x["lowest"]["live"] == "pass"
    relief = hi[g].max(1) - lo[g].min(1)
    assert np.isfinite(relief).all()
    base = g[np.arange(len(rows)), z[g].argmin(1)]
    assert np.isfinite(z[base]).all()
    boxes = np.array(src["bounds"][K])[:, 1:]
    low = np.vstack(([np.inf, np.inf], boxes[:, :2]))[g].min(1)
    high = np.vstack(([-np.inf, -np.inf], boxes[:, 2:]))[g].max(1)
    angle = np.degrees(np.arctan2(relief, np.linalg.norm(np.maximum(0, high - low - 20), axis=1)))
    ix = np.lexsort((rows, (g > 0).sum(1), ~((angle >= 15) & (angle <= 25)), -relief))
    fail = ~good[base[ix]]
    order = rows[ix][~fail].astype("<u4")
    order.tofile(D / "order")
    print(len(order), fail.sum(), flush=True)
    write(
        D / "updated",
        dict(lots=updates, pins=changed, snowHold=rows[ix][fail].tolist(), order=hashfile(D / "order")),
    )


if __name__ == "__main__":
    queue()
