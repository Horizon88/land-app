"""Replay fixed witnesses on the smallest footprint and check whole neighbours."""

from snowrecon_b71_r22_returns import *
from snowrecon_b71_r10_land import whole


def context():
    k = "15225"
    town = read(Path(P22 + "_census.json"))["towns"][k]
    raw = whole(k)
    lookup = {h: i for i, h in enumerate(ids(raw))}
    tree = sh.STRtree(raw)
    roots = {i: lookup[x["hash"]] for i, x in town["lots"].items()}
    neigh = {
        i: sorted(
            int(j)
            for j in tree.query(v.geo(v.local(raw[a]).buffer(5)), predicate="intersects")
            if j != a
        )
        for i, a in roots.items()
    }
    ix = sorted(set(roots.values()) | {j for row in neigh.values() for j in row})
    gs = raw[ix]
    hashes = dict(zip(ix, ids(gs)))
    ways = pickle.loads((C / "chubu/local").read_bytes())
    context18(
        [dict(id=hashes[i], members=[mapping(raw[i])]) for i in ix],
        ways,
        north15.previous.nearby(sh.union_all(gs)),
        D22,
    )
    ctx = read(D22 / "context")
    for i, (info, allowed) in zip(ix, measure_lots(k, gs)):
        ctx[hashes[i]]["land"] = info
        if i in roots.values():
            j = next(int(a) for a, b in roots.items() if b == i)
            assert allowed.symmetric_difference(pieces(k)[j]).area < 0.01
            print(j, ctx[hashes[i]]["inside"], ctx[hashes[i]]["buildings"], flush=True)
    write(
        D22 / "neighbours",
        dict(
            plots=ctx,
            adj={i: [hashes[j] for j in row] for i, row in neigh.items()},
            local=hashfile(C / "chubu/local"),
            parcelCache=hashfile(T / "whole15225"),
        ),
    )


if __name__ == "__main__":
    context()
