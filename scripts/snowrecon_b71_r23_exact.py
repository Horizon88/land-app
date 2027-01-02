"""Full sixteen-frame native votes where the relaxed return bound is inconclusive."""

from snowrecon_b71_r23_returns import *


def triple(t):
    d = doc("b71_r12_ledger")
    k = "06322"
    pairs = list(subsets(t))
    for h, x in d["results"].items():
        if x["k"] == k and x["verdict"] == "pass":
            g = sorted(d["members"][k][str(i)] for i in x["group"])
            if len(g) == 3 and set(g) <= set(t["ids"]) and not any(set(s) <= set(g) for j, s in pairs):
                yield h, g


def projected(item):
    k, g, h, r = item
    p = polygon(k, g)
    site = v.geo(p)
    src = v.source(site, [u for u in r["keys"] if locate20(u).is_file() and locate20(u).stat().st_size])
    grid, tf, _ = v.r3.masked(site, *src[:2], 3)

    def height(pts):
        x, y = (~tf) * (pts[..., 0], pts[..., 1])
        return fit.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    pairs = []
    v.m.free.lift._search(p, height, pairs=pairs)
    lines = []
    for _, a, b, why in pairs:
        if why is not None:
            continue
        point = sh.Point(a)
        d = point.distance(fit.tree.geometries[fit.tree.nearest(point)])
        if d > 1000:
            continue
        line = sh.LineString([a, b])
        with patch.object(
            core,
            "to_metres",
            lambda line, crs, original=core.to_metres, **kw: original(line, crs, **kw) if kw else line,
        ):
            m = ret.profile(dict(id=h, geometry=mapping(line)), p, grid, tf, 32654)
        assert not m["reason"]
        lines.append(m)
    assert len(lines) == r["count"]
    votes = ret.trial(site, src, lines, False, 32654)
    for t in votes:
        t["road"] = n.road.nearest(tuple(t["base"]["point"]))
    return dict(lines=lines, votes=votes)


def exact(job):
    k, g, h = job
    dest = D23 / ("vote" + h)
    if not dest.exists():
        _, r = m.run(job)
        assert r["reason"] == "fit"
        x = projected((*job, r))
        write(dest, dict(group=g, trial=r, **x))
    return h


def more(t, upper):
    ((prior, group),) = triple(t)
    return {h: prior for k, g, h in jobs23("06322", t) if h in upper and set(group) <= set(g)}


def run_exact():
    c = start()
    k = "06322"
    t = c["towns"][k]
    m.roads(t)
    ((_, group),) = triple(t)
    jobs = [(k, group, digest23((k, group)))]
    upper = read(D23 / "ceilings")
    shrunk = more(t, upper)
    for job in jobs23(k, t):
        h = job[2]
        if h in upper and h not in shrunk and np.median(upper[h]) >= 145:
            jobs.append(job)
    print(len(jobs), flush=True)
    crb.solver()
    with mp.get_context("fork").Pool(4) as pool:
        list(pool.imap(exact, jobs))


if __name__ == "__main__":
    run_exact()
