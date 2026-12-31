"""Run 149. Replay only subsets of the Run 148 configurations."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr149")
from snowrecon_r148 import *
from itertools import combinations
from scipy.spatial import cKDTree


def universe():
    d = read(inp.R147)
    a = read(inp.R148)
    groups = {
        x["id"]: tuple(
            sorted(d["graph"]["ids"][i] for i in d["cases"][x["id"]]["group"])
        )
        for x in a["rows"]
    }
    sets = sorted(
        {s for g in groups.values() for n in [1, 2, 3] for s in combinations(g, n)}
    )
    return a, groups, sets


def cluster(a, groups):
    coords = sh.get_coordinates(project(sh.points([s["point"] for s in a["stations"]])))
    ids = {x["id"]: sorted({y[0] for y in x["pairs"]}) for x in a["rows"]}
    trees = {k: cKDTree(coords[v]) for k, v in ids.items()}
    comp = {k: k for k in ids}
    for k, l in combinations(ids, 2):
        if comp[k] == comp[l]:
            continue
        if (
            len(set(groups[k]) & set(groups[l])) >= 2
            or trees[k].query(coords[ids[l]])[0].min() <= 50
        ):
            old, new = sorted((comp[k], comp[l]), reverse=True)
            comp = {i: new if v == old else v for i, v in comp.items()}
    return comp


def init():
    global pp
    core.transformer = lru_cache(96)(core.transformer)
    pp = {few.c.digest(g): g for g, _ in pickle.loads((T / "whole-01409").read_bytes())}
    lidar.load = load


def trial(job):
    i, keys = job
    f = T / f"trial{i}"
    if f.exists():
        return read(f)
    g = sh.union_all([pp[k] for k in keys])
    src = raw(lidar.tile_bounds(g, 17))
    with patch.object(free, "CAP", 1000000):
        x = prev.cross_bound(g, src) or fit(g, src)
    if "lines" in x:
        lines = x.pop("lines")
        assert len(lines) == x["fit_count"]
        pts = {}
        for j, l in enumerate(lines):
            pts.setdefault(tuple(l["line"][0]), j)
        vals, sel, slope = batch.batched(g, src, list(pts))
        med = np.median(vals, axis=1)
        q = np.percentile(vals, 25, axis=1)
        n = (vals > 0).sum(1)
        x.update(
            best=float(med.max()),
            median=float(med[sel]),
            p25=float(q[sel]),
            votes=int(n[sel]),
            grade=slope,
            stations=len(pts),
            reason=(
                "return shortfall"
                if med[sel] < 150 or q[sel] < 135 or n[sel] < 12
                else "snow check pending"
            ),
        )
        review = []
        for j in np.flatnonzero((med >= 145) & (q >= 130) & (n >= 12)):
            l = list(pts.values())[j]
            review.append([l, float(med[j]), float(q[j]), int(n[j]), lines[l]])
        if review:
            dump(T / f"qual{i}", review)
            x["review"] = len(review)
    dump(f, x)
    return x


def run():
    belt.guard()
    a, groups, sets = universe()
    print(collections.Counter(cluster(a, groups).values()), flush=True)
    with ProcessPoolExecutor(4, initializer=init) as pool:
        trials = list(pool.map(trial, enumerate(sets), chunksize=3))
    dump(T / "trials", trials)
    print([(i, x["review"]) for i, x in enumerate(trials) if "review" in x])


def select():
    a, groups, sets = universe()
    init()
    trials = read(T / "trials")
    stations = a["stations"]
    values = depths(read(CENSUS)["rows"])
    rows = {x["id"]: x for x in a["rows"]}
    comps = cluster(a, groups)
    assert len(set(comps.values())) == 1
    pool = []
    for j, x in enumerate(trials):
        if not x.get("review"):
            continue
        for k, m, q, v, line in read(T / f"qual{j}"):
            st = snow(line["line"][0], line["base_m"], "Shiribeshi", values)
            if m >= 150 and q >= 135 and v >= 12 and st["strict"]:
                key = next(i for i, g in groups.items() if g == sets[j])
                n = next(
                    i
                    for i, m1, q1, v1, k1 in rows[key]["pairs"]
                    if k == k1 and (m, q, v) == (m1, q1, v1)
                )
                assert stations[n]["point"] == line["line"][0]
                assert all(
                    stations[n][z] == st[z] for z in ("lower", "lapse", "difference")
                )
                pool.append((n, m, q, v, k, key, line))
                x["reason"] = "road review"
            else:
                x.setdefault("near", []).append([k, m, q, v, st["strict"]])
    assert len(pool) == 36 and len(set(x[5] for x in pool)) == 1
    key = pool[0][5]
    g = sh.union_all([pp[i] for i in groups[key]])
    src = lidar.surface(g)
    assert src[2] == 1
    measure = belt.station_measurer(g, src)
    refs = {}
    for n, m, q, v, k, _, line in pool:
        ref = measure(line["line"][0])
        assert (
            np.median(ref["estimates"]) == m
            and np.percentile(ref["estimates"], 25) == q
        )
        refs[n] = dict(ref, grade=grade(ref["reference"]))
    points = project(sh.points([s["point"] for s in stations]))
    byway = {}
    for w, way in a["ways"].items():
        line = project(sh.LineString(way["line"]))
        distance = sh.distance(line, points)

        def best(seq):
            n, m, q, v, k, i, *_ = min(
                seq, key=lambda x: (distance[x[0]], -x[1], len(groups[x[5]]), x[5])
            )
            return dict(id=i, station=n, median=m, p25=q, m=float(distance[n]))

        overall = best([(*p, i) for i, x in rows.items() for p in x["pairs"]])
        small = best(pool)
        byway[w] = dict(
            overall=overall,
            deltaReturn=small["median"] - overall["median"],
            within=small["m"] <= 1000,
            small=small,
            delta=small["m"] - overall["m"],
            status=way["status"],
            winter=way["winter"],
            line=way["line"],
            highway=way["tags"]["highway"],
        )
    w = min(byway, key=lambda k: byway[k]["small"]["m"])
    public = min(pool, key=lambda x: (stations[x[0]]["road"]["m"], -x[1]))
    choices = {}
    for label, n in [("c", public[0]), ("b", byway[w]["small"]["station"])]:
        _, m, q, v, k, _, line = next(x for x in pool if x[0] == n)
        st = stations[n]
        pt = points[n]
        if label == "c":
            keys = tuple(road_keys(st["point"], st["road"]["radius"]))
            kinds, tree = rd.public_index(keys)
            route = tree.geometries[tree.nearest(pt)]
            assert route.distance(pt) == st["road"]["m"]
        else:
            route = project(sh.LineString(byway[w]["line"]))
        end = sh.shortest_line(pt, route)
        ref = refs[n]
        paths = dict(
            lift=line["line"],
            descent=[p[:2] for p in ref["reference"]["path"]],
            runout=[p[:2] for p in ref["reference"]["runout"]],
            approach=sh.get_coordinates(geo(end)).tolist(),
            road=sh.get_coordinates(geo(route)).tolist(),
        )
        choices[label] = dict(
            base=n,
            point=st["point"],
            pair=k,
            line=line,
            paths=paths,
            grade=ref["grade"],
            values=ref["estimates"],
            median=m,
            p25=q,
            votes=v,
            snow=[st[z] for z in ("difference", "lower", "lapse")],
            road=st["road"],
            distance=route.distance(pt),
            way=w if label == "b" else None,
        )
    primary = rows[key]
    config = {}
    for i, x in rows.items():
        n, m, q, v, k = min(
            x["pairs"], key=lambda p: (stations[p[0]]["road"]["m"], -p[1])
        )
        config[i] = dict(
            group=groups[i],
            site=comps[i],
            base=n,
            public=stations[n]["road"]["m"],
            median=m,
            p25=q,
            deltaM=stations[n]["road"]["m"] - public_distance(choices),
            deltaReturn=m - public[1],
            gate="fail",
            status="road review",
        )
    result = dict(
        id=r.gid(g),
        config=key,
        lots=groups[key],
        choices=choices,
        ways=byway,
        configurations=config,
        trials=[dict(x, lots=s) for x, s in zip(trials, sets)],
        **{k: primary[k] for k in ["km", "view", "travel", "resorts"]},
    )
    dump(T / "selected", result)


def public_distance(choices):
    return choices["c"]["distance"]


if __name__ == "__main__":
    T.mkdir(exist_ok=True)
    parse("01409")
    batch.compile_solver()
    run()
    select()
