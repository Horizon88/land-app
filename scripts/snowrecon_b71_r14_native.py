"""Native trials on every closed key list. Preserve whole results on deep incursions."""

from snowrecon_b71_r14_land import *
import snowrecon_b71_r13_gain as gain
from snowrecon_b71_r12_results import points


@lru_cache(None)
def masks(k):
    return read(T / ("mask" + k))


def allowed_site(q):
    raw = geom(q)
    cut = [
        sh.from_wkb((T / f"cut{q['k']}-{i}").read_bytes())
        for i in q["group"]
        if not masks(q["k"]).get(str(i), {}).get("whole", True)
    ]
    return v.geo(v.local(raw).difference(sh.union_all(cut))) if cut else raw


def native(q, site):
    h = v.m.few.c.digest(site)
    q = dict(q, shape=h, keys=v.tilekeys(site), source="survey")
    with patch.object(parent, "site", lambda _: site), patch.object(gain, "geom", lambda _: site):
        d = measure(q)
        if d.get("reason") == "gain" and d["margin"] <= 5:
            write(T / ("trial" + h), d)
            gain.examine(q)
            d["review"] = read(T / ("gain" + h))
    return d


def trial(q):
    h = q["shape"]
    p = T / ("native" + h)
    if not p.exists():
        g = geom(q)
        assert h == v.m.few.c.digest(g)
        d = native(q, g)
        a = allowed_site(q)
        if not a.equals(g):
            full = d
            d = native(q, a)
            d["whole"] = full
        write(p, d)
    d = read(p)
    return d["verdict"], d.get("reason")


def ready(d):
    chosen = {x["key"] for x in d["log"]}
    return [
        dict(q, shape=h)
        for h, q in d["rows"].items()
        if all(u in chosen or d["before"][u][0] != "never requested" for u in q["keys"])
    ]


if __name__ == "__main__":
    configure14()
    jobs = ready(read(T / "plan"))
    for k in sorted({x["k"] for x in jobs}):
        touched = [i for i, t in masks(k).items() if not t["whole"]]
        if touched:
            inspect(k, set(map(int, touched)))
    cache = {}
    while jobs:
        todo = []
        for q in jobs:
            if all(u in cache or current(u).is_file() for u in q["keys"]):
                todo.append(q)
                cache.update(dict.fromkeys(q["keys"]))
        if not todo:
            raise RuntimeError("missing response")
        todo.sort(key=lambda q: q["k"])
        with mp.get_context("fork").Pool(3) as pool:
            counts = Counter()
            for i, t in enumerate(pool.imap_unordered(trial, todo, chunksize=3)):
                counts[t] += 1
                if i % 200 == 0:
                    print(i, counts, flush=True)
        done = {x["shape"] for x in todo}
        jobs = [q for q in jobs if q["shape"] not in done]
        print(len(jobs), "left", counts, flush=True)
