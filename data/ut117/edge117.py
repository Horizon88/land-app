from forest117 import *
import bound
from functools import lru_cache


@lru_cache(None)
def padtrees():
    return [sh.STRtree(v) for v in edges.pad()]


def pad(p):
    fwd = s.project(32612, 5070)
    back = s.project(5070, 32612)
    rect = transform(fwd, p).envelope.buffer(100)
    return [transform(back, bound.clipped(t, rect)) for t in padtrees()]


def run():
    data = read(W / "inventory")
    out = []
    for region, cs in regions.items():
        for c in cs:
            lots = cached(c)
            top = sorted(
                [v for v in data if v["county"] == c and "proxy_m" in v],
                key=lambda r: -r["proxy_m"],
            )[:10]
            for r in top:
                p = lots[r["lot"]]
                edge, pub = pad(p)
                fit = n.nw.snow(transform(grid.inv, p))
                gap = edge.distance(p) if not edge.is_empty else None
                r.update(fit=fit, gap_m=gap)
                out.append(r)
            print(
                c,
                [
                    (
                        r["lot"],
                        None if r["gap_m"] is None else round(r["gap_m"], 2),
                        r["fit"]["n"],
                        round(r["fit"]["r2"] or 0, 2),
                    )
                    for r in top[:5]
                ],
                flush=True,
            )
            write(W / "seeds", out)


if __name__ == "__main__":
    run()
