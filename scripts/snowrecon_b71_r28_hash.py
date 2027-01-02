"""Deduplicate before search. Earlier area/box and terrain holds remain indexed by enumeration."""

from snowrecon_b71_r28_filter import *


def groups28(k):
    return np.fromfile(D / ("jobs" + k), "<i4").reshape(-1, 5)


def polygon(k, g):
    return sh.union_all([parts(k)[h] for h in g], grid_size=1e-6) if k in TOWNS else shape24(k, g)


def digest28(g):
    p = polygon(town, [ids[j - 1] for j in g if j])
    return bytes.fromhex(v.m.few.c.digest(v.geo(p)))


def hash28(k):
    global town, ids
    town = k
    ids = read(D / ("graph" + k))["ids"]
    parts(k)
    jobs = groups28(k)
    path = D / ("hash" + k)
    count = path.stat().st_size // 32 if path.exists() else 0
    print(k, len(jobs), count, flush=True)
    with path.open("ab") as f, mp.get_context("fork").Pool(4) as pool:
        for i, h in enumerate(pool.imap(digest28, jobs[count:], chunksize=200), count + 1):
            f.write(h)
            if i % 50000 == 0:
                print(i, flush=True)


if __name__ == "__main__":
    import sys

    for k in sys.argv[1:]:
        hash28(k)
