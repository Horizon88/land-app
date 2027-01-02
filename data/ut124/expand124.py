from refresh124 import *
from blocks121 import by_id
from itertools import combinations


def run():
    anchor = ids[0]
    current = m.load("ownership")["lots"]
    seeds = [i for i, v in current.items() if v["block"] == current[anchor]["block"]]
    g = by_id("Iron", seeds)
    bank = f.query("Iron", sh.union_all(list(g.values())).buffer(100))
    for i in seeds:
        assert g[i].equals(bank[i, "Private"])
    neighbours = {
        i: [
            dict(
                lot=j,
                edge_m=p.boundary.intersection(q.boundary).length,
                gap_m=p.distance(q),
                private=t == "Private",
            )
            for (j, t), q in bank.items()
            if i != j and p.distance(q) <= 5
        ]
        for i, p in g.items()
    }
    m.save("extensions", neighbours)
    keys = sorted(
        {x["lot"] for items in neighbours.values() for x in items if x["private"]}
        | set(seeds)
    )
    rows = query(
        tax,
        where="Parcel IN (" + ",".join(map(repr, keys)) + ")",
        outFields=columns,
        returnGeometry="false",
    )

    def tokens(i):
        return {taxkey(x["attributes"]) for x in rows if x["attributes"]["Parcel"] == i}

    t = tokens(anchor)
    assert len(t) == 1 and all(next(iter(t)))
    for ring in neighbours.values():
        for r in ring:
            v = tokens(r["lot"])
            r["comparison"] = (
                "same"
                if v == t
                else "different" if len(v) == 1 and all(next(iter(v))) else "unknown"
            )
    m.save("extensions", neighbours)
    print(
        "extra",
        [
            (i, r["lot"])
            for i, rs in neighbours.items()
            for r in rs
            if r["edge_m"] and r["comparison"] == "same" and r["lot"] not in seeds
        ],
        flush=True,
    )
    cuts = {}
    for i, p in g.items():
        q, c = f.clip(p)
        cuts[i] = dict(geometry=sh.geometry.mapping(q), checks=c, area_m2=q.area)
        g[i] = q
    m.save("cuts", cuts)
    m.save("flags", f.flags("Iron", g))
    out = []
    for n in range(5):
        for more in combinations(sorted(set(g) - {anchor}), n):
            members = [anchor, *more]
            reach = {anchor}
            for _ in members:
                reach |= {
                    j
                    for j in members
                    if any(
                        i != j and g[i].boundary.intersection(g[j].boundary).length > 0
                        for i in reach
                    )
                }
            if len(reach) != len(members):
                continue
            p = sh.union_all([g[i] for i in members])
            out.append(
                dict(
                    key="IR%02d" % (len(out) + 1),
                    lots=members,
                    geometry=sh.geometry.mapping(p),
                    fit=f.n.nw.snow(f.transform(f.grid.inv, p)),
                    ski=screen(p),
                    shortlist=len(out) < 8,
                )
            )
    print([(a["key"], a["lots"], a["fit"]["n"]) for a in out], flush=True)
    m.save("layouts", out)


if __name__ == "__main__":
    with live():
        run()
