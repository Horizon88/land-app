"""Follow passing components to their smallest viable subsets and map whole-lot context."""

from snowrecon_b71_r15_context import *
from snowrecon_b71_r15_audit import *
import snowrecon_b71_r12_north as north15


def replay15(q, d):
    if q.get("yuzawa"):
        z = native(q, geom(q))
    else:
        z = test15(q["k"], q)
    assert fingerprint(d) == fingerprint(z), q["shape"]
    return fingerprint(z)


@lru_cache(1)
def surroundings(k):
    gs = all_lots(k)
    suffix = k if k[:2] in ("02", "03", "05", "06") else ""
    if suffix:
        network15(k)
    return (
        gs,
        sh.STRtree(gs),
        dict(zip(ids(gs), range(len(gs)))),
        suffix,
        pickle.loads((T / ("local" + suffix)).read_bytes()),
    )


def details15(q, d, rd):
    k = q["k"]
    h = q["shape"]
    g = geom(q) if q.get("yuzawa") else geom15(k, q)
    assert v.m.few.c.digest(g) == h
    lookup = members(k) if q.get("yuzawa") else ledger15(k)["members"]
    hs = [lookup[str(i)] for i in q["retained"]]
    gs, tree, ix, suffix, local = surroundings(k)
    blocks = gs[[ix[a] for a in hs]]
    raw = sh.union_all(blocks)
    m = v.local(raw)
    near = tree.query(v.geo(m.buffer(5.1).envelope))
    gaps = {int(i): m.distance(v.local(gs[i])) for i in near}
    around = gs[[i for i, gap in gaps.items() if gap <= 5]]
    neighbours = {}
    for a, p, (record, cut) in zip(ids(around), around, measure_lots(k, around)):
        if a not in hs:
            neighbours[a] = dict(record, gap=m.distance(v.local(p)))
    road = next(r for r in rd["roads"] if r["index"] == rd["best"])
    t = d["votes"][rd["best"]]
    x = dict(
        id=h,
        members=[mapping(g)],
        trial=t,
        point=road["base"],
        lift=d["lines"][rd["best"]],
        road=road,
        keys=q["keys"],
    )
    dest = W / ("risk" + h)
    dest.mkdir(exist_ok=True)
    if not (dest / "network").exists():
        (dest / "network").symlink_to(T / ("network" + suffix))
    with patch.object(v, "T", dest), patch.object(v, "load", lambda _: local), patch.object(
        v, "resorts", lambda: north15.previous.nearby(raw)
    ):
        v.resort([dict(id=h, members=list(map(mapping, blocks)))], dest="map")
        mapped = read(dest / "map")[h]
        write(dest / "short", [x])
        v.routes5()
    routed = read(dest / "routed")[0]
    with patch.object(north15, "tilepath", locate15):
        hazard = north15.exposure(routed)
    mapped.pop("nearestGeometry", None)
    return dict(
        hashes=hs,
        perimeter=neighbours,
        route=routed["route"]["gate"],
        mapped=mapped,
        hazard=hazard,
        area=v.local(g).area,
        registry=dict(count=len(hs), cost="not requested", grouping="unresolved"),
        winter="unresolved",
        assessedValue="unresolved",
        sale="unresolved",
        easement="unresolved",
    )


def dossiers():
    configure15()
    roads = read(W / "roads15")
    rows = candidates()
    pools = facilities()
    for h, q in sorted(rows.items(), key=lambda x: (x[1]["k"], len(x[1]["retained"]), x[0])):
        r = roads[h]
        if r["verdict"] not in ("survey pass", "road review"):
            continue
        path15 = W / ("survey" + h)
        if path15.exists():
            continue
        d = read(W / ("test" + h))
        replay = replay15(q, d)
        strict = r["verdict"] == "survey pass"
        choices = [
            a
            for a, w in rows.items()
            if w["k"] == q["k"]
            and set(w["retained"]) < set(q["retained"])
            and roads[a]["verdict"] in (["survey pass"] if strict else ["survey pass", "road review"])
        ]
        best = (
            min(choices, key=lambda a: (len(rows[a]["retained"]), roads[a]["distance"], a))
            if choices
            else h
        )
        t = d["votes"][r["best"]]
        a = dict(
            k=q["k"],
            retained=q["retained"],
            minimal=best,
            replay=replay,
            verdict=r["verdict"],
            distance=r["distance"],
            excess=r["excess"],
            discretion=r["shortfall"],
            median=t["median"],
            p25=t["p25"],
            votes=t["votes"],
            lift=d["lines"][r["best"]],
            snow=t["base"],
            travel=travel(t["base"]["point"], pools),
        )
        if best == h:
            a.update(details15(q, d, r))
            if a["mapped"]["inside"]:
                a["status"] = "not a lead: resort or club land"
            elif a["mapped"]["buildings"][0]:
                a["status"] = "built on, unresolved"
            else:
                a["status"] = "survey pass, rule-10 registry check pending" if strict else "road review"
        write(path15, a)
        print(q["k"], h[:8], best[:8], a["distance"], a.get("status"), flush=True)


if __name__ == "__main__":
    dossiers()
