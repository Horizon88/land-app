"""Fail closed on prior native, road, and independent forest measurements."""

from snowrecon_b71_r13_native import *
import snowrecon_b71_r12_edges as edges
import snowrecon_b71_r12_evidence as evidence

if __name__ == "__main__":
    init()
    base = read(inp.B71_R10)["rows"][0]
    x = read(OLD + ".json")["forest"]["expansions"][0]
    k = "15225"
    q = dict(x, k=k)

    class Group:
        def __getitem__(self, key):
            return [parts(k)[i] for i in key]

    with patch.object(edges, "lots", lambda _: Group()):
        cuts = edges.overlaps(k, [q])[x["shape"]]
    print(cuts, flush=True)
    assert any(b["width"] == 2.837257811503391 for b in cuts.values())
    out = []
    for g, r, median, m in [
        (shape(base["geometry"]), base, 167.80808415296764, 739.0042026762428),
        (geom(q), x, 193.4740179638953, 741.1037581603414),
    ]:
        assert v.m.few.c.digest(g) == r["shape"]
        t = n.native.trial(g, v.source(g, v.tilekeys(g)), [r["lift"]], False, core.local_crs(g))[0]
        assert t["median"] == median
        assert n.road.nearest(t["base"]["point"])["m"] == m
        out.append([median, m])
        if r is base:
            with patch.object(parent, "site", lambda _: g):
                write(
                    T / ("trial" + r["shape"]), measure(dict(k=k, shape=r["shape"], keys=v.tilekeys(g)))
                )
    evidence.controls()
    write(T / "controls13", dict(legacy=read(T / "controls12"), uonuma=out, cuts=cuts))
