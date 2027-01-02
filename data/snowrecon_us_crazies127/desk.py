from run import *
from itertools import combinations


def single(parts, line):
    union = sh.union_all(parts)
    return max(sh.get_parts(union), key=lambda p: p.intersection(line).length)


def desk():
    kept = read(W / "new-kept")
    parts = {k: sh.from_wkb(v["retained"]) for k, v in kept.items()}
    raw = e.paths()
    views = {}
    jobs = {}
    forest = e.q.c.forest()
    for k in choose():
        block = blocks[k]
        trace = block["best"]
        line = transform(edge.xy, raw[trace][1])
        rank = ends[trace]["rank"]
        base = k.split("+")
        possible = []
        for count in range(min(2, 5 - len(base)) + 1):
            for extras in combinations(block["adjacent"], count):
                ids = base + list(extras)
                tag = str(rank) + "|" + ("+".join(extras) or "base")
                v = views[tag] = dict(rank=rank, parent=k, lots=ids, trace=trace)
                if reserved.intersection(ids) or e.exclude(ids):
                    v["reason"] = "reserved"
                    continue
                if not set(ids) <= parts.keys():
                    v["reason"] = "missing_geometry"
                    continue
                p = single([parts[i] for i in ids], line)
                if p.is_empty or p.geom_type != "Polygon":
                    v["reason"] = "no polygon"
                    continue
                v["omitted_m2"] = {i: parts[i].difference(p).area for i in ids}
                v["outside_m"] = line.difference(p).length
                v["track10_m"] = {i: line.intersection(parts[i]).length for i in ids}
                v["roles"] = {
                    i: [
                        role
                        for role, test in [
                            ("return", v["track10_m"][i] > 0),
                            ("upper", parts[i].covers(sh.Point(line.coords[0]))),
                            ("lower", parts[i].covers(sh.Point(line.coords[-1]))),
                        ]
                        if test
                    ]
                    for i in ids
                }
                if any(parts[i].intersection(p).area == 0 for i in ids):
                    v["reason"] = "disconnected"
                    continue
                v["fit"] = e.fitted(p)
                v["nf_m"] = p.distance(forest.geometries[forest.nearest(p)])
                v["road_m"] = m.road(p)
                if v["road_m"] is None:
                    g = transform(edge.ll, p)
                    roads = e.q.f.n.roads(g.buffer(0.08), g.centroid.x)
                    if roads is not None and not roads.is_empty:
                        v["road_m"] = transform(
                            e.q.f.n.w.projector(g.centroid.x)[0], g
                        ).distance(roads)
                if not extras:
                    base_road = v["road_m"]
                if extras:
                    if (
                        base_road is not None
                        and base_road > 1000
                        and v["road_m"] is not None
                        and v["road_m"] <= 1000
                        and len(extras) == 1
                    ):
                        v["roles"][extras[0]].append("road proxy")
                    else:
                        v["reason"] = "no required road or demonstrated capacity role"
                        continue
                if v["outside_m"] > 1e-6:
                    v["reason"] = "outside retained part"
                elif v["fit"]["status"] != "qualified":
                    v["reason"] = v["fit"]["status"]
                elif v["road_m"] is None:
                    v["reason"] = "road coverage unknown"
                elif v["road_m"] > 1000:
                    v["reason"] = "road_reach_short"
                else:
                    possible.append((len(ids), v["nf_m"], tag, p))
                    v["reason"] = "alternative"
        if possible:
            _, _, tag, p = min(possible)
            jobs[tag] = sh.geometry.mapping(transform(edge.ll, p))
            views[tag]["reason"] = "shortlisted"
        v = views[str(rank) + "|base"]
        print(rank, v["reason"], v.get("road_m"), v.get("outside_m"), flush=True)
    save(W / "variants", views)
    save(W / "shapes", jobs)
    print("jobs", list(jobs), flush=True)
    import snowrecon_mtmeasure111 as mt

    mt.b.W = W
    mt.b.travel()
    e.indexed()
    e.products()


if __name__ == "__main__":
    desk()
