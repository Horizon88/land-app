from snowrecon_r151 import *


def osm_layers():
    import osmium
    import snowrecon_otaru_r142 as a

    p = T / "osm"
    assert digest(a.OSM) == read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    assert digest(a.SKI) == a.SKI.stem
    if not p.exists():
        stuff = collections.defaultdict(list)
        mask = band().buffer(0.08)
        sh.prepare(mask)
        for w in (
            osmium.FileProcessor(a.OSM)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(
                osmium.filter.KeyFilter(
                    "building",
                    "aerialway",
                    "piste:type",
                    "highway",
                    "waterway",
                    "landuse",
                )
            )
        ):
            if len(w.nodes) < 2:
                continue
            n = w.nodes[0]
            if not (139 < n.lon < 144 and 41.5 < n.lat < 44.6):
                continue
            t = w.tags
            g = sh.LineString([(n.lon, n.lat) for n in w.nodes])
            if not mask.intersects(g):
                continue
            if (
                w.is_closed()
                and t.get("building") not in (None, "no")
                and len(w.nodes) > 3
            ):
                stuff["building"].append(sh.make_valid(sh.Polygon(g)))
            if t.get("highway") in few.b.routes.ROADS | {
                "track",
                "service",
                "living_street",
            } or t.get("waterway") in {"river", "stream", "canal", "drain", "ditch"}:
                stuff["strip"].append(g)
            if t.get("piste:type"):
                stuff["piste"].append(g)
            if t.get("aerialway"):
                stuff["lift"].append(g)
            if (
                w.is_closed()
                and t.get("landuse") == "winter_sports"
                and len(w.nodes) > 3
            ):
                stuff["winter"].append(sh.make_valid(sh.Polygon(g)))
        stuff["resort"] = [
            sh.geometry.shape(f["geometry"])
            for f in read(a.SKI)["features"]
            if f["geometry"]
            and f["properties"].get("status") == "operating"
            and mask.intersects(sh.geometry.shape(f["geometry"]))
        ]
        p.write_bytes(pickle.dumps(stuff))
    return {k: sh.STRtree(v) for k, v in pickle.loads(p.read_bytes()).items()}


TIERS = ["strict", "wide", "live-only"]


def pool(code):
    target = T / ("pool" + code)
    if target.exists() and (T / ("edges" + code)).exists():
        return
    t = scope["towns"][code]
    file, pin = archive(code)
    assert pin["sha256"] == t["sha256"]
    raw = list(few.b.whole_lots(r.v.fringe.stream(file)))
    gs = np.array([g for g, p in raw], dtype=object)
    info = collections.Counter(whole=len(gs))
    keep = {}
    edges = {}
    if len(gs):
        xy = sh.get_coordinates(sh.centroid(gs))
        dist = np.min(
            [
                G.inv(*xy.T, np.full(len(xy), x), np.full(len(xy), y))[2]
                for x, y in CENTRES.values()
            ],
            axis=0,
        )
        ix = np.where((dist > 40000) & (dist <= 80000))[0]
        info["outside"] = len(gs) - len(ix)
        for h in np.where((abs(dist - 40000) <= 5) | (abs(dist - 80000) <= 5))[0]:
            key = few.c.digest(gs[h])
            if key not in banned:
                edges[key] = dict(
                    centroidM=float(dist[h]), inside=bool(40000 < dist[h] <= 80000)
                )
        subset = gs[ix]
        hit = np.unique(tree.query(subset, predicate="intersects")[0])
        info["outsideSnow"] = len(ix) - len(hit)
        for i in ix[hit]:
            g, p = raw[i]
            k = few.c.digest(g)
            if k in banned or k in used or few.bst.parcel_keys(t["name"], [p]) & refs:
                info["excluded"] += 1
                continue
            area = core.to_metres(g, 32654).area
            if not area:
                info["empty"] += 1
                continue
            js = tree.query(g, predicate="intersects")
            j = js[sh.covers(tree.geometries.take(js), g)]
            if len(j):
                share = np.eye(3)[tiers[j[0]]]
            else:
                pieces = sh.intersection(tree.geometries.take(js), g)
                share = (
                    np.bincount(
                        tiers[js],
                        weights=sh.area(core.to_metres(pieces, 32654)),
                        minlength=3,
                    )
                    / area
                )
            if share.sum() < 0.5:
                edges.setdefault(k, {})["snow"] = dict(
                    area=area,
                    share=float(share.sum()),
                    shortfall=0.5 - float(share.sum()),
                )
                info["belowHalf"] += 1
                continue
            assert k not in keep
            keep[k] = (
                g,
                dict(
                    area=area,
                    code=code,
                    m=float(dist[i]),
                    shares=share.tolist(),
                    tier=int(np.argmax(share.cumsum() >= 0.5)),
                ),
            )
    info["screen"] = len(keep)
    print(code, info, flush=True)
    dump(T / ("edges" + code), edges)
    if target.exists():
        prev, old = pickle.loads(target.read_bytes())
        assert prev == info and old.keys() == keep.keys()
    target.write_bytes(pickle.dumps((info, keep)))


def select():
    global scope, tree, tiers, banned, used, refs
    scope = read(SCOPE)
    banned, _, _ = exclusions()
    refs, used = claims()
    rows = read(T / "cells")["rows"]
    passing = {k: v for k, v in rows.items() if v["tier"] in TIERS}
    tree = sh.STRtree([opp.snow.mesh_cell(k) for k in passing])
    tiers = np.array([TIERS.index(x["tier"]) for x in passing.values()])
    core.transformer = lru_cache(96)(core.transformer)
    todo = []
    for code, x in scope["towns"].items():
        counts = collections.Counter(
            v["tier"] for v in rows.values() if code in v["areas"]
        )
        if not x["sha256"] or x["name"] in {n for _, n in few.b.japan.LISTED}:
            continue
        if any(counts[t] for t in TIERS):
            print(code, x["name"], counts, flush=True)
            todo.append(code)
    from multiprocessing import get_context

    with get_context("fork").Pool(3) as p:
        p.map(pool, todo, chunksize=1)


if __name__ == "__main__":
    select()
