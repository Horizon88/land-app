"""Replay the one newly qualifying five-lot expansion on the identical native grid."""

from snowrecon_b71_r12_dossier import *
from snowrecon_b71_r12_edges import width
from snowrecon_b71_r10_land import layers


def replay_growth():
    configure()
    k = "15225"
    base = read(inp.B71_R10)["rows"][0]
    gs = whole(k)
    flags = read(T / ("land" + k))["flags"]
    new = [t["index"] for t in read(T / ("forest" + k)).values() if t["admitted"]]
    idx = np.r_[np.flatnonzero(np.asarray(flags) == ""), new]
    qlist = read(T / "swaps")
    members = {
        i: h
        for i, h in zip(
            sorted({j for q in qlist for j in q["group"]}),
            ids(gs[idx[sorted({j for q in qlist for j in q["group"]})]]),
        )
    }
    write(T / "swapmembers", members)
    for q in qlist:
        d = read(T / ("trial" + q["shape"]))
        if d["verdict"] != "road pending":
            continue
        assert set(base["group"]) < set(q["group"])
        own = idx[q["group"]]
        g = sh.union_all(gs[own])
        with patch.object(parent, "site", lambda _: g):
            assert fingerprint(measure(q)) == fingerprint(d)
        roads = [dict(n.road.nearest(p), index=i) for i, p in points(d)]
        road = min(roads, key=lambda t: t.get("m", math.inf))
        assert road["exact"] and road["m"] <= 1000
        t = d["votes"][road["index"]]
        with patch.object(v, "resorts", lambda: previous.nearby(g)):
            v.resort([dict(id=q["shape"], members=list(map(mapping, gs[own])))], dest="growthrule")
        mapped = read(T / "growthrule")[q["shape"]]
        assert not mapped["inside"] and not mapped["buildings"][0]
        edges = {}
        for name, tree in layers("15", g.envelope.buffer(0.001)):
            cut = v.local(sh.union_all(sh.intersection(tree.geometries[tree.query(g)], g)))
            edges[name] = dict(m2=cut.area, width=width(cut))
            assert edges[name]["width"] <= 5
        m = v.local(g)
        near = sh.STRtree(gs).query(v.geo(m.buffer(5.1).envelope))
        gaps = {h: v.local(gs[i]).distance(m) for h, i in zip(ids(gs[near]), near) if i not in own}
        a = dict(
            verdict="pass",
            reason="redundant expansion of original trio, registry check pending",
            minimal=base["shape"],
            replay=fingerprint(d),
            road=road["m"],
            tested=road["tested"],
            boundary=edges,
            perimeter={h: gap for h, gap in gaps.items() if gap <= 5},
            mapped=mapped,
            median=t["median"],
            p25=t["p25"],
            votes=t["votes"],
            snow=t["base"]["cm"],
            lift=d["lines"][road["index"]],
            travel=travel(road["base"], facilities()),
        )
        write(T / ("swap" + q["shape"]), a)
        print(q["shape"], a["road"], a["median"], edges, flush=True)


if __name__ == "__main__":
    replay_growth()
