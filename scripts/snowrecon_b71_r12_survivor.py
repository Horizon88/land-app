"""Reproduce each qualifying union, mapping the full cadastral perimeter separately."""

from snowrecon_b71_r12_delta import *
from snowrecon_b71_r12_north import exposure
import pickle
from snowrecon_b71_r12_recheck import previous, travel, facilities, fingerprint


def dossier(k, q, lane=12):
    h = q["shape"]
    gs, f, indices, rows, prior, trimmed, changed = inventory(k)
    members = gs[[indices[i] for i in q["group"]]]
    parts = [trimmed[i] if i in trimmed else v.local(gs[indices[i]]) for i in q["group"]]
    site = sh.union_all(parts, grid_size=1e-6)
    g = v.geo(site)
    d = read(T / ("allow" + str(lane) + h))
    with patch.object(parent, "site", lambda _: g):
        assert fingerprint(measure(dict(q, k=k))) == fingerprint(d)
    roads = [dict(n.road.nearest(p), index=i) for i, p in points(d)]
    road = min(roads, key=lambda x: x.get("m", math.inf))
    t = d["votes"][road["index"]]
    raw = sh.union_all(members)
    suffix = "06322" if k == "06322" else ""
    folder = T / ("proof" + h)
    folder.mkdir(exist_ok=True)
    if not (folder / "network").exists():
        (folder / "network").symlink_to(T / ("network" + suffix))
    local = pickle.loads((T / ("local" + suffix)).read_bytes())
    with patch.object(v, "T", folder), patch.object(v, "load", lambda _: local), patch.object(
        v, "resorts", lambda: previous.nearby(raw)
    ):
        v.resort([dict(id=h, members=list(map(mapping, members)))], dest="permitRule")
        check = read(folder / "permitRule")[h]
        write(
            folder / "short",
            [
                dict(
                    id=h,
                    members=[mapping(g)],
                    trial=t,
                    point=road["base"],
                    lift=d["lines"][road["index"]],
                    road=road,
                    keys=q["keys"],
                )
            ],
        )
        v.routes5()
    routed = read(folder / "routed")[0]
    hazard = exposure(routed)
    gate = routed["route"]["gate"]
    for seg in gate.get("segments", []):
        seg["source"] = "Tohoku OSM" if suffix else "Chubu OSM"
    assert not check["inside"] and not check["buildings"][0]
    own = ids(members)
    neighbours = {}
    m = v.local(raw)
    near = sh.STRtree(gs).query(v.geo(m.buffer(5.1).envelope))
    for j, key in zip(near, ids(gs[near])):
        gap = m.distance(v.local(gs[j]))
        if key not in own and gap <= 5:
            item = rows.get(key) or prior.get(key)
            neighbours[key] = dict(
                gap=gap,
                eligibility=(
                    ("remainder" if item["retained_m2"] else "empty") if item else f[j] or "eligible"
                ),
            )
    result = dict(
        k=k,
        shape=h,
        group=q["group"],
        members=own,
        replay=fingerprint(d),
        mapped=check,
        gate=gate,
        hazard=hazard,
        perimeter=neighbours,
        road=road.get("m"),
        exact=road["exact"],
        lift=d["lines"][road["index"]],
        median=t["median"],
        p25=t["p25"],
        votes=t["votes"],
        snow=t["base"],
        travel=travel(road["base"], facilities()),
        retained_m2=site.area,
    )
    print(h, k, result["median"], result["road"], result["lift"], len(neighbours), flush=True)
    return result


if __name__ == "__main__":
    configure()
    k, h = sys.argv[1:]
    q = next(x for x in read(T / ("regrow" + k))["cases"] if x["shape"] == h)
    write(T / ("proofResult" + h), dossier(k, q))


def shrink_north():
    from itertools import combinations

    configure()
    k = "06322"
    gs, _, indices, _, _, trimmed, _ = inventory(k)
    root = next(
        q["group"]
        for q, t in zip(read(T / ("regrow" + k))["cases"], read(T / ("d12" + k)))
        if t["verdict"] == "survey pass"
    )
    queue = []
    results = []
    for size in (1, 2):
        for group in combinations(root, size):
            m = sh.union_all(
                [trimmed[i] if i in trimmed else v.local(gs[indices[i]]) for i in group], grid_size=1e-6
            )
            if m.geom_type != "Polygon":
                results.append(
                    dict(
                        group=group,
                        reason="disconnected",
                        parts=len(sh.get_parts(m)),
                        gap_m=sh.get_parts(m)[0].distance(sh.get_parts(m)[1]),
                    )
                )
                continue
            g = v.geo(m)
            queue.append(dict(shape=v.m.few.c.digest(g), group=group, keys=v.tilekeys(g)))
    for q, r in zip(queue, evaluate(k, 12, tilepath, queue)):
        results.append(dict(q, **r))
    write(T / "subsets12", results)
    return results
