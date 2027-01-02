from lane124 import *


def fit(p):
    g = f.transform(f.grid.inv, p)
    return dict(
        origin=list(g.centroid.coords[0]),
        sixth=sixth(g.centroid.y, g.centroid.x),
        **f.n.nw.snow(g)
    )


def run():
    bank = f.cached("Iron")
    lots = {}
    for i in ids:
        p = bank[i]
        q, c = f.clip(p)
        lots[i] = dict(
            geometry=f.sh.geometry.mapping(q),
            area_m2=q.area,
            checks=c,
            ring=[
                dict(
                    lot=j,
                    gap_m=p.distance(g),
                    edge_m=p.boundary.intersection(g.boundary).length,
                )
                for j, g in bank.items()
                if j != i and p.distance(g) <= 5
            ],
        )
    m.save("lots", lots)
    rows = {}
    for k in sorted(iron["layouts"], key=len):
        a = old["layouts"][k]
        gs = {i: f.sh.geometry.shape(lots[i]["geometry"]) for i in k.split("+")}
        p = f.sh.union_all(list(gs.values()))
        routes = [
            f.transform(f.grid.xy, f.sh.LineString(ln)) for ln in a["traces"].values()
        ]
        lengths = {i: [r.intersection(g).length for r in routes] for i, g in gs.items()}
        x = ids[1]
        raw = fit(p)
        guarded = raw
        reason = None
        if x in gs:
            pair = k.replace("+" + x, "")
            b = old["layouts"][pair]
            reason = role(
                sum(lengths[x]), b["road_m"], a["road_m"], b["days"], a["days"]
            )
            if reason == "centroid_only":
                guarded = rows[pair]["fit"]
        rows[k] = dict(
            raw=raw,
            fit=guarded,
            margin_m=(
                iron["heights"][0] - guarded["floor_m"] if guarded["floor_m"] else None
            ),
            archived_margin_m=iron["margin_m"],
            role=reason,
            route_m=lengths,
            road_m=a["road_m"],
            days=a["days"],
            return_m=a["return_m"],
            short_m=150 - a["return_m"],
            ski=screen(p),
            edges=[
                dict(pair=[i, j], edge_m=g.boundary.intersection(h.boundary).length)
                for i, g in gs.items()
                for j, h in gs.items()
                if i < j
            ],
        )
        print(
            k,
            raw["n"],
            raw["floor_m"],
            reason,
            rows[k]["margin_m"],
            lengths,
            rows[k]["ski"],
        )
    m.save("floors", rows)


if __name__ == "__main__":
    with live():
        run()
