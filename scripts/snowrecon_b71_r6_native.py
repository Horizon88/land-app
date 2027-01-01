"""Native Run 140 and CR-B on complete components, with a shared tile allowance."""

from snowrecon_b71_r6_land import *
import snowrecon_hok_b71_r5 as v
from unittest.mock import patch

D = Path.home() / ".cache/snowrecon/hok-b71-r6"
D.mkdir(exist_ok=True)


@lru_cache(None)
def locate(key):
    p = v.location5(key)
    for folder in (s.ROOT, s.c.CACHE, s.D, s.ROOT.parent / "honshu-amx", s.ROOT.parent / "honshu-retry"):
        if p.is_file():
            return p
        f = folder / p.name
        if f.is_file():
            return f
    return D / p.name


def fetch(keys):
    # Resolve existing keys before swapping in the lane-specific cache.
    for k in keys:
        locate(k)
    with patch.object(v, "D5", D), patch.object(v, "location5", locate):
        v.fetch5(keys)


def begin():
    v.h.location = locate
    v.h.init()


def pilot():
    begin()
    x = next(x for x in read(T / "hits").values() if x["code"] == "05207" and x["rows"])
    g = sh.union_all([sh.geometry.shape(t["geometry"]) for t in x["rows"].values() if t["member"]])
    keys = v.tilekeys(g)
    fetch(keys)
    fit = v.fit4(g, keys)
    print(str(fit)[:230])
    write(T / "pilot", dict(fit=fit, pins=v.h.pins2))


def replay(pool):
    """Re-run the unchanged profile selector, removing one recorded line per iteration."""
    begin()
    site = sh.union_all(pool)
    keys = v.tilekeys(site)
    assert all(locate(k).exists() for k in keys)
    lift = v.m.free.lift
    search = lift.search
    crs = s.core.local_crs(site)
    removed = set()

    def key(xy):
        return tuple(np.round(np.array(xy).flatten(), 5))

    def filtered(*args, **kwargs):
        best, d = search(*args, **kwargs)
        d["pairs"] = [p for p in d["pairs"] if key(p[1:3]) not in removed]
        return best, d

    attempts = []
    with patch.object(lift, "search", filtered):
        for i in range(20):
            fit = v.fit4(site, keys)
            if not i:
                original = fit
                assert v.fit4(site, keys) == fit
            if fit.get("reason") != "cross":
                break
            xy = s.core.to_metres(sh.LineString(fit["attempt"]["line"]), crs)
            removed.add(key(xy.coords))
            assert len(removed) == i + 1 and fit["profiled"] == original["profiled"] - i
            attempts.append(fit["attempt"])
    return dict(fit=original, pins=v.h.pins2, attempts=attempts)
