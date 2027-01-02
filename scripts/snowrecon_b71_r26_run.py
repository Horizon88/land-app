"""Run the native corridor search on only the published additions."""

from snowrecon_b71_r26_census import *

K = "15226"


def local(u):
    p = lookup(u)
    return p if p.is_file() else D / p.name


def prepare():
    init()
    for module in (m, ret, exact):
        module.locate20 = local
    v.h.location = q20.parent.locate = n.native.locate = local
    c = json.load(gzip.open(ROOT))
    t = json.load(gzip.open(META))["towns"][K]
    roads = {**t["road"], **c["towns"][K]["extra"]}
    assert all(hashfile(road25(u)) == h for u, h in roads.items())
    fit.tree = sh.STRtree([g for u in roads for g, _ in n.road.features(u, 32654)])
    lots24(K)
    q = c["queue"]
    assert len(q) <= 80000 and all(x["k"] == K for x in q.values())
    native = json.load(gzip.open(P24 + "_native.json.gz"))
    ix = {h: i for i, h in enumerate(t["ids"])}

    def rank(j):
        g = [ix[h] for h in q[j]["group"]]
        rows = [native["lots"][K].get(str(i + 1), {}) for i in g]
        drop = max(x.get("hi", -np.inf) for x in rows) - min(x.get("lo", np.inf) for x in rows)
        bounds = sh.total_bounds([lots24(K)[t["ids"][i]] for i in g])
        angle = math.degrees(
            math.atan2(drop, np.linalg.norm(np.maximum(bounds[2:] - bounds[:2] - 20, 0)))
        )
        return -drop, not 15 <= angle <= 25, len(g), int(j)

    return {j: q[j] for j in sorted(q, key=rank)}


def run():
    q = prepare()
    f = D / ("final" if (D / "acquired").exists() else "out")
    done = dict(map(json.loads, f.open())) if f.exists() else {}
    initial = dict(map(json.loads, (D / "out").open())) if f.name == "final" else {}
    todo = [
        (j, x)
        for j, x in q.items()
        if j not in done and (f.name == "out" or initial[j].get("unavailable"))
    ]
    with mp.get_context("fork").Pool(4) as pool, f.open("a") as out:
        for j, r in pool.imap_unordered(search, todo, chunksize=4):
            print(json.dumps([j, r]), file=out, flush=True)
            done[j] = r
    print(Counter(x["reason"] for x in done.values()))
    print(Counter(u for x in done.values() for u in x.get("keys", []) if not local(u).exists()))


if __name__ == "__main__":
    run()
