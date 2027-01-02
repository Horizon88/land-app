"""Allocate residual keys to large permitted lots near roads, alternating towns."""

from snowrecon_b71_r28_census import *
import snowrecon_b71_r24_bounds as b
from itertools import zip_longest


@lru_cache(2)
def parts(k):
    return pickle.loads((D / ("parts" + k)).read_bytes())


def setup(k, t):
    init()
    fit.tree = sh.STRtree([g for u in t["road"] for g, _ in n.road.features(u, 32654)])
    b.locate20 = tile
    b.lots24 = parts if k in TOWNS else lots24


def priority(k):
    t = read(D / ("graph" + k))

    def rank(i):
        ar, w, s, e, north = t["bounds"][i]
        return (t["dist"][i] > 1000, math.hypot(e - w, north - s) < 320, t["dist"][i] // 100, -ar, i)

    for i in sorted(range(len(t["ids"])), key=rank):
        yield v.tilekeys(v.geo(parts(k)[t["ids"][i]]))


def warm():
    init()
    events = read(D / "requests")
    old = history()
    session = requests.Session()
    for batches in zip_longest(*map(priority, TOWNS)):
        for batch in batches:
            for u in batch or []:
                if sum(j.startswith("17/") for j in events) >= 500:
                    return
                if u in old or u in events or tile(u).exists() or tile(u).with_suffix(".error").exists():
                    continue
                if not fetch(u, events, session, stage="released"):
                    return


def bounds(k):
    t = read(D / ("graph" + k))
    setup(k, t)
    # Keep only available native samples. Every absent key is recorded separately.
    jobs = [(k, h) for h in t["ids"]]
    with mp.get_context("fork").Pool(3) as pool:
        detail = list(pool.imap(b.getlot, jobs, chunksize=40))
    print(k, len(detail), sum("lo" in r for r in detail), sum("lowest" in r for r in detail), flush=True)
    write(D / ("detail" + k), detail)


if __name__ == "__main__":
    warm()
    for k in reversed(TOWNS):
        if not (D / ("detail" + k)).exists():
            bounds(k)
