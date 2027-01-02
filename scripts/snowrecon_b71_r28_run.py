"""Release Yamagata by fewest lots first, then resume the former-town priority queue."""

from snowrecon_b71_r28_hash import *
import snowrecon_b71_r27_run as prev


def earlier():
    data = (D24 / "earlier").read_bytes()
    seen = {data[i : i + 32] for i in range(0, len(data), 32)}
    del data
    _, a = data24()
    seen.update(h.tobytes() for h in a["hash"])
    seen.update(
        bytes.fromhex(r["shape"])
        for r in packed("docs/snowrecon_b71_r26_census.json.gz")["queue"].values()
    )
    seen.update(bytes.fromhex(h) for h in lane(27)["newSites"])
    return seen


def dedup(k):
    seen = earlier()
    sig = pickle.loads((D24 / "signatures").read_bytes())
    t = read(D / ("graph" + k))
    ids = t["ids"]
    a = groups28(k)
    h = np.fromfile(D / ("hash" + k), "V32")
    assert len(h) == len(a)
    ix = np.argsort((a > 0).sum(1), kind="stable")
    code = np.zeros(len(a), np.uint8)
    for i in ix:
        key = h[i].tobytes()
        if key in seen:
            code[i] = 1
        elif tuple(ids[j - 1] for j in a[i] if j) in sig:
            code[i] = 2
        seen.add(key)
    code.tofile(D / ("exclude" + k))
    print(k, len(a), np.bincount(code), flush=True)


def configure(k):
    global town, ids, groups, hashes
    town = k
    init()
    m.shape22 = ret.shape22 = rep.shape22 = exact.polygon = replay.polygon = measure27.shape24 = polygon
    for mod in (measure27, m, ret, exact, replay):
        mod.locate20 = tile
    measure27.available.cache_clear()
    if k in TOWNS:
        t = read(D / ("graph" + k))
        setup(k, t)
        ids = t["ids"]
        groups = groups28(k)
        hashes = np.fromfile(D / ("hash" + k), "V32")
        detail = read(D / ("detail" + k))
        measure27.tiles = {h: r["keys"] for h, r in zip(ids, detail)}
        parts(k)
        take = np.flatnonzero(np.fromfile(D / ("exclude" + k), "u1") == 0)
        return take[np.argsort((groups[take] > 0).sum(1), kind="stable")]
    c, a = data24()
    t = c["towns"][K]
    setup(K, t)
    ids = t["ids"]
    groups = a["idx"]
    hashes = a["hash"]
    lots24(K)
    d = packed(P24 + "_native.json.gz")["lots"][K]
    measure27.tiles = {ids[int(j) - 1]: r["keys"] for j, r in d.items()}
    return np.fromfile(D / "order", "<u4")


def job28(i):
    return (int(i), town, [ids[j - 1] for j in groups[i] if j], hashes[i].tobytes().hex())


def trial28(i):
    arg = job28(i)
    p = polygon(town, arg[2])
    span = m.span(p)
    if span < 300:
        return int(i), dict(reason="inset span", span=span, margin=300 - span)
    with patch.object(measure27, "shape24", lambda k, g: p), patch.object(m, "span", lambda g: span):
        j, r = measure27.run24(arg)
    if "distance" in r:
        r["corridorUpperM"] = r.pop("distance")
    if r["reason"] == "clearance":
        r["margin"] = 10 - r["actual"]
    r["span"] = span
    return j, r


def trials(k):
    if k in TOWNS and not (D / ("exclude" + k)).exists():
        dedup(k)
    order = configure(k)
    used = 0
    for town0 in ("06365", "06203", K):
        if town0 == k:
            break
        used += sum(json.loads(s)[1]["reason"] != "inset span" for s in (D / ("trial" + town0)).open())
    path = D / ("trial" + k)
    old = dict(map(json.loads, path.open())) if path.exists() else {}
    assert list(old) == list(order[: len(old)])
    counts = Counter(r["reason"] for r in old.values())
    used += len(old) - counts["inset span"]
    start = len(old)
    with mp.get_context("fork").Pool(5) as pool, path.open("a") as f:
        while start < len(order) and used < CAP:
            todo = order[start : start + min(4000, CAP - used)]
            for i, r in pool.imap(trial28, todo, chunksize=40):
                print(json.dumps([i, r]), file=f)
                counts[r["reason"]] += 1
                used += r["reason"] != "inset span"
            start += len(todo)
            f.flush()
            print(k, start, used, counts, flush=True)


if __name__ == "__main__":
    import sys

    for k in sys.argv[1:]:
        trials(k)
