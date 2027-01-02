"""Enumerate in size order. Store hashes privately until all municipalities reconcile."""

from snowrecon_b71_r24_land import *


@lru_cache(3)
def lots24(k):
    return pickle.loads((D24 / ("parts" + k)).read_bytes())


def shape24(k, g):
    return sh.union_all([lots24(k)[h] for h in g], grid_size=1e-6)


def key(item):
    k, g = item
    return v.m.few.c.digest(v.geo(shape24(k, g)))


def index24(k):
    t = read(D24 / ("land" + k))
    path = D24 / ("hash" + k)
    if path.exists() or not t["ids"]:
        return
    jobs = ((k, [t["ids"][i] for i in g]) for g in connected(t))
    disk()
    with mp.get_context("fork").Pool(4) as pool, open(path.with_suffix(".part"), "w") as out:
        for i, h in enumerate(pool.imap(key, jobs, chunksize=50)):
            out.write(h + "\n")
            if i % 20000 == 0:
                print(k, i, flush=True)
    path.with_suffix(".part").replace(path)


if __name__ == "__main__":
    import sys

    for k in sys.argv[1:]:
        index24(k)
