"""Native replay of the published queue. Only the explicit fetch and roads stages go online."""

from snowrecon_hok_b71_r4 import *
from concurrent.futures import ThreadPoolExecutor

h = r3.h
cache4 = r3.CACHE.parent / "hok-b71-r4"
cache4.mkdir(exist_ok=True)


@lru_cache(None)
def locate(k):
    file = r3.location(k)
    for f in (file, cache4.parent / "r149" / file.name):
        if f.exists() or f.with_suffix(".error").exists():
            return f
    return cache4 / file.name


def acquire(keys, online):
    keys = list(dict.fromkeys(keys))
    if keys and online:
        dem = keys[0].startswith("17/")
        assert all(k.startswith("17/" if dem else "16/") for k in keys)
        todo = [
            k for k in keys if not locate(k).exists() and not locate(k).with_suffix(".error").exists()
        ]
        room = (3000 if dem else 300) - len(list(cache4.glob("dem1a*" if dem else "16-*")))
        assert room >= 0
        if room and todo:
            with m.r.guard(), ThreadPoolExecutor(2) as pool:
                list(pool.map(h.get, todo[:room]))
    return r3.ensure_cached(keys, False)


def init4():
    h.location = locate
    h.ensure = r3.acquire = acquire
    h.init()
    d = read(C4)
    assert not set(d["ids"]) & frozen.excluded()
    return d


def fetch():
    d = init4()
    for i in d["queue"]:
        keys = d["rows"][i]["keys"]
        print(i, len(keys), len(list(cache4.glob("dem1a*"))), flush=True)
        acquire(keys, True)
        if len(list(cache4.glob("dem1a*"))) >= 3000:
            break


def source(site, keys):
    assert acquire(keys, False)
    m.load.cache_clear()
    old.batch.raw.cache_clear()
    allowed = set(keys)
    with patch.object(
        old.batch, "load", lambda x, y, z: m.load(x, y, z) if f"{z}/{x}/{y}" in allowed else None
    ):
        return old.batch.raw(m.lidar.tile_bounds(site, 17))


def fit4(site, keys):
    src = source(site, keys)
    a, tf = src[:2]
    if not np.isfinite(a).any():
        return dict(pending="no DEM1A", coverage=0)
    inside = r3.geometry_mask([core.to_metres(site, 3857)], a.shape, tf, invert=True, all_touched=True)
    valid = np.isfinite(a)
    coverage = int((valid & inside).sum()) / int(inside.sum())
    if not coverage:
        return dict(pending="no DEM1A", coverage=0)
    halo = r3.geometry_mask(
        [core.to_metres(geo(local(site).buffer(18)), 3857)], a.shape, tf, invert=True, all_touched=True
    )
    heights = a[halo]
    span = float(np.ptp(heights)) if np.isfinite(heights).all() else None
    if span is not None and span < 145:
        return dict(
            reason="native relief ceiling", actual=span, limit=145, margin=145 - span, coverage=coverage
        )
    lattice = m.free.lift.lattice

    def prepared(poly):
        sh.prepare(poly)
        return lattice(poly)

    try:
        with patch.object(m.lidar, "resample", r3.masked), patch.object(
            m.free.lift, "lattice", prepared
        ), patch.object(m.free, "CAP", 1000):
            fit = m.fit(site, src)
    except ValueError as e:
        if "All-NaN" not in str(e):
            raise
        fit = dict(pending="void in profile")
    if "lines" not in fit and coverage < 1:
        fit["pending"] = "incomplete DEM1A"
    return dict(fit, coverage=coverage, span=span)


def prefix(d):
    known = set(d["cached"])
    for i in d["queue"]:
        known.update(d["rows"][i]["keys"])
        if len(known) - len(d["cached"]) > 3000:
            return
        yield i


def fits(extra=False):
    d = init4()
    blocks = load("blocks")
    for i in read(OUT4.replace(".json", "_ledger.json"))["cacheOnlyFits"] if extra else prefix(d):
        p = T / ("fit4-" + i)
        if p.exists():
            continue
        keys = d["rows"][i]["keys"]
        if not acquire(keys, False):
            continue
        print(i, len(keys), flush=True)
        result = fit4(blocks[int(i)], keys)
        print(result.get("pending") or result.get("reason") or len(result["lines"]), flush=True)
        dump(p, result)


def batched(site, src, points):
    """Run 146 downhill DP with missing nodes excluded. Trace finalists independently."""
    import subprocess
    from scipy.spatial import cKDTree

    if not (T / "drops.so").exists():
        subprocess.run(
            [
                "c++",
                "-O3",
                "-std=c++17",
                "-shared",
                "-fPIC",
                "scripts/snowrecon_r146.cpp",
                "-o",
                str(T / "drops.so"),
            ],
            check=True,
        )
    g = local(site)
    if not g.is_valid:
        g = g.buffer(0)
    bits, xy, a, b, *_ = m.belt.crb.prepare(g, g.bounds[:2])
    bases = np.array(local(sh.points(points)).tolist(), object)
    bases = sh.get_coordinates(bases)
    nearby = cKDTree(xy).query_ball_point(bases, 10)
    dest = np.repeat(np.arange(len(bases)), [len(v) for v in nearby])
    near = np.array([i for v in nearby for i in v], int)
    dist = np.linalg.norm(xy[near] - bases[dest], axis=1)
    good = (dist <= 10) & sh.covers(g, sh.linestrings(np.stack([xy[near], bases[dest]], axis=1)))
    near, dest, dist = near[good], dest[good], dist[good]
    idx = (a * bits.shape[1] + b).astype("int32")
    estimates = []
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            grid, tf, _ = r3.masked(site, *src[:2], step, off)
            u, v = ~tf * tuple(np.vstack((xy, bases)).T)
            z = map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            elev = np.full(bits.shape, np.nan)
            elev[a, b] = z[: len(xy)]
            keep = np.flatnonzero(np.isfinite(z[: len(xy)]))
            nodes = idx[keep[np.argsort(-z[keep])]]
            drop = np.zeros_like(elev)
            old.batch.library()(
                elev.size,
                elev.shape[1],
                elev.ctypes.data,
                bits.ctypes.data,
                nodes.ctypes.data,
                len(nodes),
                drop.ctypes.data,
            )
            rise = z[near] - z[len(xy) + dest]
            ok = (rise >= 0) & ((rise < dist * math.tan(math.radians(35))) | ((dist == 0) & (rise == 0)))
            vals = np.zeros(len(bases))
            np.maximum.at(vals, dest[ok], drop.ravel()[idx[near[ok]]])
            estimates.append(vals)
            del elev, drop, grid, u, v, z, keep, nodes
    return np.array(estimates).T


def evaluate(site, keys, fit):
    lines = fit["lines"]
    by = {}
    for j, l in enumerate(lines):
        by.setdefault(tuple(l["line"][0]), []).append(j)
    vals = batched(site, source(site, keys), list(by))
    trials = []
    for indices, drops in zip(by.values(), vals):
        stats = m.lidar.summary(drops.tolist())
        median, p25 = stats["median"], stats["p25"]
        votes = m.free.s.crb_station_votes(stats)
        trials.append(
            dict(
                indices=indices,
                drops=drops.tolist(),
                median=median,
                p25=p25,
                votes=votes,
                status=old.check_return(median, p25, votes),
                margin=min(median - 150, p25 - 135),
            )
        )
    return sorted(trials, key=lambda t: (t["status"] != "return", t["margin"], t["votes"]), reverse=True)


def votes4(start=0):
    d = init4()
    blocks = load("blocks")
    for i in list(prefix(d))[start:]:
        p = T / ("fit4-" + i)
        out = T / ("vote4-" + i)
        if out.exists() or not p.exists():
            continue
        fit = read(p)
        if "lines" not in fit:
            continue
        print(i, len(fit["lines"]), flush=True)
        trials = evaluate(blocks[int(i)], d["rows"][i]["keys"], fit)
        dump(out, trials)
        print(trials[0]["status"], trials[0]["median"], flush=True)


def snow4(pt, z):
    return m.snow(pt, z, "Kamikawa" if pt[0] > 141.6 else "Shiribeshi", old.snow_values())


def snow_setup(d):
    points = [v["point"] for v in d["rows"].values() if "point" in v]
    for i in prefix(d):
        p = T / ("fit4-" + i)
        if p.exists():
            points.extend(line["line"][0] for line in read(p).get("lines", []))
    old.d["cells"] = set(old.d["cells"]) | {m.opp.snow.mesh_code(*p[::-1]) for p in points}
    old.snow_values.cache_clear()


def reference(site, keys):
    g = local(site)
    if not g.is_valid:
        g = g.buffer(0)
    crb = m.belt.crb
    raw, tf, _ = source(site, keys)
    z, dst, _ = r3.masked(site, raw, tf, 3, m.lidar.OFFSETS[0])
    bits, xy, a, b, *_ = crb.prepare(g, g.bounds[:2])
    u, v = ~dst * tuple(xy.T)
    ok = np.isfinite(map_coordinates(z, [v - 0.5, u - 0.5], order=1, mode="nearest"))
    xy, a, b = xy[ok], a[ok], b[ok]

    def trace(p):
        pt = local(sh.Point(p)).coords[0]
        ds = np.linalg.norm(xy - pt, axis=1)
        near = np.array([j for j in np.where(ds <= 10)[0] if g.covers(sh.LineString([xy[j], pt]))], int)
        r = crb.search((bits, xy, a, b, near, ds[near]), pt, z, dst)
        return dict(
            drop=r["m"],
            **{k: [list(geo(sh.Point(q[:2])).coords[0]) for q in r[k]] for k in ("path", "runout")},
        )

    return trace


def candidates(i, d, g, arr, edges):
    keys = d["rows"][i]["keys"]
    wins = [t for t in read(T / ("vote4-" + i)) if t["status"] != "return"]
    fit = read(T / ("fit4-" + i))
    ix = d["groups"][int(i)]
    parts = local(arr[ix])
    translate = {v: j for j, v in enumerate(ix)}
    graph = [[translate[v] for v in edges[j]] for j in ix]
    trace = None
    out = []
    for trial in wins:
        first = fit["lines"][trial["indices"][0]]
        pt = first["line"][0]
        snow = snow4(pt, first["base_m"])
        item = dict(base=snow, label=old.label(snow), index=trial["indices"][0], options={})
        out.append(item)
        if snow["live"] != "pass":
            continue
        if trace is None:
            trace = reference(g, keys)
        r = trace(pt)
        assert r["drop"] == trial["drops"][4]
        item["reference"] = r
        if not r["drop"]:
            continue
        track = local(sh.LineString(r["path"] + r["runout"]))
        for j in trial["indices"]:
            line = local(sh.LineString(fit["lines"][j]["line"]))
            target = sh.GeometryCollection(
                [sh.Point(line.coords[0]), line.buffer(10, quad_segs=32), track]
            )
            hits = np.flatnonzero(sh.intersects(parts, target)).tolist()
            # An exclusive piece of the corridor or track forces its lot.
            mandatory = []
            for h0 in hits:
                piece = target.intersection(parts[h0])
                other = sh.union_all(parts[[n for n in hits if n != h0]])
                cut = piece.difference(other)
                if cut.area > 1e-5 or cut.length > 0.0001:
                    mandatory.append(h0)
                if len(mandatory) > 5:
                    break
            choices, n, under, small = (
                ([], 0, 0, 0) if len(mandatory) > 5 else minimal(target, hits, parts, graph)
            )
            item["options"][j] = dict(
                choices=[[ix[k] for k in row] for row in choices],
                found=n,
                under=under,
                largestUnder=small,
                hits=len(hits),
                requiredAtLeast=len(mandatory),
            )
    return out


def covers4():
    d = init4()
    snow_setup(d)
    blocks = load("blocks")
    arr = load("eligible")
    edges = collections.defaultdict(list)
    for a, b in d["edges"]:
        edges[a].append(b)
        edges[b].append(a)
    for i in prefix(d):
        p = T / ("vote4-" + i)
        dest = T / ("covers4-" + i)
        if dest.exists() or not p.exists() or read(p)[0]["status"] == "return":
            continue
        print(i, flush=True)
        result = candidates(i, d, blocks[int(i)], arr, edges)
        dump(dest, result)
        print(
            i,
            len(result),
            collections.Counter(
                len(row) for item in result for v in item["options"].values() for row in v["choices"]
            ),
            flush=True,
        )


def replay_covers():
    d = init4()
    snow_setup(d)
    arr = load("eligible")
    for i in prefix(d):
        path = T / ("covers4-" + i)
        if not path.exists():
            continue
        fit = read(T / ("fit4-" + i))
        sites = collections.defaultdict(set)
        for x in read(path):
            for j, opt in x["options"].items():
                for row in opt["choices"]:
                    sites[tuple(row)].add(int(j))
        for row, ix in sorted(sites.items(), key=lambda v: len(v[0])):
            site = sh.union_all(arr[list(row)])
            k = m.r.gid(site)
            p = T / ("verify4-" + k)
            if p.exists():
                continue
            keys = tilekeys(site)
            assert acquire(keys, False)
            seq = sorted(ix)
            lines = [fit["lines"][j] for j in seq]
            print(i, k[:8], len(row), len(seq), flush=True)
            result = evaluate(site, keys, dict(lines=lines))
            for t in result:
                t["indices"] = [seq[j] for j in t["indices"]]
            dump(p, dict(id=k, block=i, group=row, area=local(site).area, trials=result, keys=keys))
            print(result[0]["status"], result[0]["median"], flush=True)


def native4():
    d = init4()
    snow_setup(d)
    arr = load("eligible")
    for f in sorted(T.glob("verify4-*")):
        r = read(f)
        out = T / ("native4-" + r["id"])
        if out.exists():
            continue
        g = sh.union_all(arr[r["group"]])
        lines = read(T / ("fit4-" + r["block"]))["lines"]
        ix = [j for t in r["trials"] for j in t["indices"]]
        src = source(g, r["keys"])
        with patch.object(old.batch, "raw", lambda bounds: src):
            traces = r3.vote(g, dict(lines=[lines[j] for j in ix]))
        for t in traces:
            j = t["index"] = ix[t["index"]]
            trial = next(a for a in r["trials"] if j in a["indices"])
            assert t["drops"] == trial["drops"]
            t["gate"] = trial["status"]
        print(r["id"][:8], collections.Counter(t["status"] for t in traces), flush=True)
        dump(out, traces)


def roads4(online=False):
    d = init4()
    result = {}
    for p in sorted(T.glob("native4-*")):
        for t in read(p):
            if t["status"] != "road pending":
                continue
            pt = t["base"]["point"]
            key = str(pt)
            if key not in result:
                road = r3.nearest(pt, online)
                result[key] = road
                print(p.name[8:16], road["m"], road["exact"], len(road["missing"]), flush=True)
    dump(T / "roads4", dict(data=result, pins=h.pins2, errors=h.requests))


def replay4():
    d = init4()
    blocks = load("blocks")
    misses = []
    lifts = []
    for i in prefix(d):
        f = T / ("fit4-" + i)
        if not f.exists():
            continue
        fit = read(f)
        path = T / ("vote4-" + i)
        if path.exists():
            t = read(path)[0]
            if t["status"] == "return":
                misses.append((-t["margin"], i, t))
        elif "margin" in fit and "pending" not in fit:
            lifts.append((fit["margin"], i))
    for gap, i, t in sorted(misses)[:10]:
        f = T / ("direct-" + i)
        if f.exists():
            continue
        print(i, gap, flush=True)
        site = blocks[int(i)]
        keys = d["rows"][i]["keys"]
        j = t["indices"][0]
        fit = fit4(site, keys)
        assert fit == read(T / ("fit4-" + i))
        pt = fit["lines"][j]["line"][0]
        raw = source(site, keys)
        g = local(site)
        if not g.is_valid:
            g = g.buffer(0)
        bits, xy, a, b, *_ = m.belt.crb.prepare(g, g.bounds[:2])
        base = local(sh.Point(pt)).coords[0]
        vals = []
        for step in (2, 3, 4, 5):
            for off in m.lidar.OFFSETS:
                z, tf, _ = r3.masked(site, *raw[:2], step, off)
                u, v = ~tf * tuple(xy.T)
                ok = np.isfinite(map_coordinates(z, [v - 0.5, u - 0.5], order=1, mode="nearest"))
                nodes = xy[ok]
                ds = np.linalg.norm(nodes - base, axis=1)
                near = np.array(
                    [n for n in np.where(ds <= 10)[0] if g.covers(sh.LineString([nodes[n], base]))], int
                )
                result = m.belt.crb.search((bits, nodes, a[ok], b[ok], near, ds[near]), base, z, tf)
                vals.append(result["m"] if result else 0)
        assert vals == t["drops"]
        dump(f, vals)
    result = {}
    for gap, i in sorted(lifts)[:10]:
        f = fit4(blocks[int(i)], d["rows"][i]["keys"])
        assert f == read(T / ("fit4-" + i))
        result[i] = gap
    dump(
        T / "direct4",
        dict(lift=result, returns={i: read(T / ("direct-" + i)) for _, i, _ in sorted(misses)[:10]}),
    )
