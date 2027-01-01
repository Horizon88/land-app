"""Use scheduled S1 cores. Priority affects order only, never the footprint."""

from geom92 import *
from leaders import paths
import fallback

win.WORK = edges.W = W


def tile(r):
    f = win.dest("UT", r)
    old = Path(".west/d74") / f.name
    return old if old.exists() else f


def ranks():
    scores = defaultdict(float)
    for v in paths("UT"):
        scores[v["tile"]] = max(scores[v["tile"]], v["rank"])
    return sorted(
        jobs,
        key=lambda r: (
            r["area"] not in counties[:10],
            -scores[tile(r).stem],
            -r["priority"],
            r["order"],
        ),
    )


def fetch(r):
    f = tile(r)
    if f.exists() or f.with_suffix(".error").exists() or win.budget() > 1320 * 10**6:
        return
    win.fetch(("UT", r))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        5
    ) as pool:
        list(pool.map(fetch, ranks()))
