"""Replay the published queue with Run 140 defaults. Only fetch and roads can go online."""

from snowrecon_b71_r10_census import *
from snowrecon_b71_r9_native import n, forest
from unittest.mock import patch

STORE = CACHE / "hok-b71-r10"
STORE.mkdir(exist_ok=True)


@lru_cache(None)
def locate(k):
    p = here(k)
    return p if p.exists() else STORE / p.name


def setup():
    forest.guard = disk
    n.tiles.D = n.road.D = STORE
    n.tiles.locate = n.road.locate = n.native.locate = locate
    v.h.location = locate
    v.h.init()


@lru_cache(2)
def lots(k):
    return whole(k)[np.flatnonzero(np.asarray(read(T / ("land" + k))["flags"]) == "")]


def site(q):
    return sh.union_all(lots(q["k"])[q["group"]])


def fetch(rows):
    disk()
    keys = list(dict.fromkeys(key for q in rows for key in q["keys"]))
    print("keys", len(keys), "new", sum(not locate(k).exists() for k in keys), flush=True)
    n.tiles.acquire(keys)


def measure(q):
    h = q["shape"]
    missing = [t for t in q["keys"] if not locate(t).is_file()]
    if missing:
        return dict(id=h, verdict="deferred", reason="tile budget or unavailable", missing=missing)
    g = site(q)
    assert v.m.few.c.digest(g) == h and h not in excluded()[0]
    if not any(locate(t).stat().st_size for t in q["keys"]):
        return dict(id=h, verdict=n.native.VOID, reason="no DEM1A tiles")
    base = list(g.representative_point().coords[0])
    x = dict(id=h, pref=q["k"][:2], point=base, lifts=[], window=mapping(g))
    source = lru_cache(1)(lambda p: vsource(p, q["keys"]))
    vsource = v.source
    # The shared diagnostic assumes that a nonempty candidate list
    # includes a finite profile. Preserve the all-void case as pending.
    search = v.m.free.lift.search

    def checked(*args, **kwargs):
        res = search(*args, **kwargs)
        if kwargs.get("diagnose") == "pairs":
            pairs = res[1]["pairs"]
            if pairs and all(row[-1] == "no_pair" for row in pairs):
                raise ValueError("All-NaN profile set")
        return res

    with patch.object(v.m.free.lift, "search", checked), patch.object(
        v, "source", lambda p, keys: source(p)
    ):
        d = n.native.measure(x, dict(geometry=x["window"]))
    d["basis"] = "interior reference only"
    if d.get("fit", {}).get("capped") and d["verdict"] != "road pending":
        d.update(verdict="unresolved (search cap)", reason="default lattice cap")
    return d


def one(q):
    path = T / ("result" + q["shape"])
    if not path.exists():
        d = measure(q)
        write(path.with_suffix(".part"), d)
        path.with_suffix(".part").replace(path)
    else:
        d = read(path)
    return d["verdict"], d.get("reason")


def run(rows):
    count = collections.Counter()
    with mp.get_context("fork").Pool(3) as pool:
        for i, t in enumerate(pool.imap(one, rows, chunksize=5)):
            count[t] += 1
            if i % 250 == 0:
                disk()
                print(i, count, flush=True)
    print(count)


def growth(rows):
    seen = {q["shape"] for q in rows}
    pending = collections.defaultdict(set)
    for q in rows:
        d = read(T / ("result" + q["shape"]))
        if any(
            t["status"] == "return" and t["median"] >= 120 and t["p25"] >= 105
            for t in d.get("votes", [])
        ):
            pending[q["k"]].add(tuple(q["group"]))
    added = []
    for k, groups in pending.items():
        gs = lots(k)
        crs = core.local_crs(sh.box(*sh.total_bounds(gs)))
        ms = core.to_metres(gs, crs)
        tree = sh.STRtree(ms)
        hs = ids(gs)
        for group in sorted(groups):
            frontier = {group}
            for i in range(2):
                more = set()
                for sub in sorted(frontier):
                    a = sh.union_all(ms[list(sub)])
                    for j in sorted(tree.query(a, predicate="intersects").tolist()):
                        if j in sub:
                            continue
                        cut = a.intersection(ms[j])
                        if not cut.length or not cut.buffer(-2.5).is_empty:
                            continue
                        g = sorted((*sub, j))
                        if tuple(hs[i] for i in sorted(g, key=lambda i: hs[i])) in excluded()[1]:
                            continue
                        new = sh.union_all(gs[g])
                        h = v.m.few.c.digest(new)
                        if h in excluded()[0] or v.m.r.gid(new) in excluded()[0]:
                            continue
                        more.add(tuple(g))
                        if h not in seen:
                            seen.add(h)
                            added.append(dict(k=k, shape=h, group=g, parent=group, keys=v.tilekeys(new)))
                frontier = more
    write(T / "growth", added)
    return added


def nearest(rows):
    top = []
    good = []
    for q in rows:
        d = read(T / ("result" + q["shape"]))
        if d["verdict"] == "road pending":
            good.append(q)
        elif d["verdict"] == "fail":
            top.append((d["relative"], q["shape"], q))
    return good, [t[-1] for t in sorted(top)[:20]]


def road_input(q):
    d = read(T / ("result" + q["shape"]))
    attempt = d.get("fit", {}).get("attempt")
    if attempt and not d.get("votes"):
        d["reference"] = snow(attempt["line"][0], attempt["base_m"], q["k"].startswith("01"))
        d["basis"] = "failed lift start"
    return d


def replay(rows):
    good, top = nearest(rows)
    checks = {}
    for q in good + top[:10]:
        h = q["shape"]
        checks[h] = fingerprint(measure(q))
        assert checks[h] == fingerprint(read(T / ("result" + h)))
    write(T / "checked", checks)
    n.road.roads([road_input(q) for q in good + top])


if __name__ == "__main__":
    setup()
    rows = read(CENSUS)["order"]
    for mode in sys.argv[1:]:
        if mode == "fetch":
            fetch(rows)
        elif mode == "run":
            run(rows)
        elif mode == "grow":
            more = growth(rows)
            if more:
                fetch(more)
                run(more)
        elif mode == "roads":
            replay(rows + read(T / "growth"))
        else:
            raise ValueError(mode)
