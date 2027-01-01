"""Screen all contacts, including gap strips and two-step additions."""

from snowrecon_r156 import *
from shapely.ops import polylabel


def keys(g):
    w, t, e, b = m.lidar.tile_bounds(g, 17)
    return [f"17/{i}/{j}" for i in range(w, e + 1) for j in range(t, b + 1)]


def census():
    layers0 = {k: sh.STRtree(v) for k, v in load("masks").items()}
    zone, blocked = lane8()
    names = list(gs)
    metric = {k: local(g).buffer(0) for k, g in gs.items()}
    tree = sh.STRtree(list(metric.values()))
    edges = defaultdict(set)
    for i, j in few.b.graph(list(gs.values()), layers0["strip"]):
        edges[names[i]].add(names[j])
        edges[names[j]].add(names[i])
    # Include even point contacts in the survey. The actual lift still
    # needs continuous clearance inside the union. Never bridge open gaps.
    for i, j in tree.query(list(metric.values()), predicate="intersects").T:
        if i != j:
            edges[names[i]].add(names[j])
    parcels = {}

    def register(k):
        if k in parcels:
            return not parcels[k]["stops"]
        g = gs[k]
        stops = {}
        if k in blocked or zone.query(metric[k], predicate="intersects").size:
            stops["reserved"] = True
        for label, tree0 in layers0.items():
            if label == "strip":
                continue
            hits = tree0.query(g, predicate="intersects")
            if len(hits):
                cut = local(
                    sh.union_all(
                        [g.intersection(x) for x in tree0.geometries.take(hits)]
                    )
                )
                if cut.area or label == "piste":
                    stops[label] = dict(area=cut.area, length=cut.length)
                if cut.area:
                    width = max(
                        2 * polylabel(v, tolerance=0.0005).distance(v.boundary)
                        for v in sh.get_parts(cut)
                        if v.area
                    )
                    stops[label].update(
                        width=width,
                        pct=100 * cut.area / metric[k].area,
                        review=width <= 5,
                    )
        parcels[k] = dict(
            stops=stops, area=metric[k].area, geometry=sh.geometry.mapping(g)
        )
        return not stops

    prior_sets = {
        tuple(sorted(ids[j] for j in x[0])): i for i, x in enumerate(b["ledger"])
    }
    seen = {}
    rows = {}
    for h, x in seeds.items():
        lots = set(x["lots"])
        assert all(register(k) for k in lots)
        g = local(shapes[h]).buffer(0)
        contacts = {}
        for j in tree.query(g, predicate="dwithin", distance=5):
            k = names[j]
            if k in lots:
                continue
            v = metric[k]
            gap = g.distance(v)
            link = gap == 0 or bool(edges[k] & lots)
            contacts[k] = dict(
                gap=gap,
                edge=few.b.shared_edge(g, v),
                overlap=g.intersection(v).area,
                connected=link,
                eligible=register(k),
            )
        growth = {}
        for i, t in contacts.items():
            if not (t["connected"] and t["eligible"]):
                continue
            options = [(i,)]
            if len(lots) == 3:
                for k in sorted((set(contacts) | edges[i]) - lots - {i}):
                    if not (
                        edges[k] & (lots | {i}) or contacts.get(k, {}).get("connected")
                    ):
                        continue
                    if k not in contacts and metric[i].distance(metric[k]) > 5:
                        continue
                    if register(k):
                        options.append(tuple(sorted((i, k))))
            for add in options:
                members = tuple(sorted(lots | set(add)))
                key = few.c.digest(sh.union_all([gs[k] for k in members]))
                seen.setdefault(
                    key, dict(lots=members, previous=prior_sets.get(members))
                )
                growth[key] = add
        rows[h] = dict(contacts=contacts, growth=growth)
    d = dict(parcels=parcels, rows=rows, sets=seen)
    print(
        len(parcels),
        len(seen),
        sum(len(x["growth"]) for x in rows.values()),
        Counter(
            "new" if t["previous"] is None else b["ledger"][t["previous"]][4]
            for t in seen.values()
        ),
        flush=True,
    )
    dump(T / "census", d)
    need = {k for i in parcels for k in keys(gs[i])}
    print(len(need), sum(not path(k).exists() for k in need))


if __name__ == "__main__":
    census()
