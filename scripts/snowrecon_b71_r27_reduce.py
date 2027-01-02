"""Reduce fresh return witnesses to route-carrying lots, preserving all parent outcomes."""

from snowrecon_b71_r27_replay import *
from snowrecon_b71_r25_pair import grade
import snowrecon_b71_r13_flow as risk
from snowrecon_b71_r7_measure import profile


def roles(group, lift, descent):
    lines = [v.local(sh.LineString(points)) for points in [lift, descent] if len(points) > 1]
    return {h: [line.intersection(lots24(K)[h]).length for line in lines] for h in group}


def active(role):
    return sorted(h for h, lens in role.items() if sum(lens) > 1e-6)


def token(group, line):
    return sha(json.dumps([group, line], separators=(",", ":")).encode())


def road(pt):
    point = v.local(sh.Point(pt))
    d = point.distance(fit.tree.geometries[fit.tree.nearest(point)])
    assert d <= 1000 + 1e-6
    result, best = proof(pt, d)
    result["upperM"] = best
    return result


def shrink(g, line):
    frozen = sorted(lane(24)["members"].values())
    trail = []
    while True:
        if g == frozen:
            return dict(status="frozen pair", group=g, trail=trail)
        p = shape24(K, g)
        site = v.geo(p)
        h = v.m.few.c.digest(site)
        keys = v.tilekeys(site)
        use = [u for u in keys if locate20(u).is_file() and locate20(u).stat().st_size]
        src = v.source(site, use)
        grid, tf, inside = v.r3.masked(site, *src[:2], 3)
        l = profile(dict(id=h, geometry=mapping(sh.LineString(line))), p, grid, tf, 32654)
        row = dict(group=g, shape=h, lift=l, keys=keys, missing=sorted(set(keys) - set(use)))
        trail.append(row)
        if l["reason"]:
            return dict(status="reduced lift · " + l["reason"], group=g, trail=trail)
        t = ret.trial(site, src, [l], False, 32654)[0]
        row.update(trial=t, roles=roles(g, l["line"], t["reference"]))
        if t["status"] != "road pending":
            return dict(status="reduced " + t["status"], group=g, trail=trail)
        keep = active(row["roles"])
        if keep == g:
            break
        g = keep
    lift = v.local(sh.LineString(l["line"]))
    descent = v.local(sh.LineString(t["reference"]))
    cat = risk.a.route(np.where(inside, grid, np.nan), tf, l["line"][1], t["reference"][0])
    row.update(
        cat=cat,
        endGap=sh.Point(lift.coords[0]).distance(sh.Point(descent.coords[-1])),
        topGap=sh.Point(lift.coords[-1]).distance(sh.Point(descent.coords[0])),
        outside=descent.difference(p).length,
        road=road(l["line"][0]),
    )
    status = "upper connection unresolved"
    if cat.get("feasible"):
        path = [l["line"][1], *cat["path"], t["reference"][0]]
        cat["outside"] = v.local(sh.LineString(path)).difference(p).length
        cat["native"] = grade(*src[:2], path)
        cat["links"] = [grade(*src[:2], segment) for segment in [path[:2], path[-2:]]]
        if (
            not cat["native"]["void"]
            and max(cat["outside"], row["outside"], row["endGap"]) <= 1e-6
            and all(x["peak"] != None and x["peak"] <= 25 for x in cat["links"])
        ):
            status = "terrain witness · pre-report checks open"
    return dict(group=g, trail=trail, status=status)


def reduce27():
    prepare()

    def cached(u):
        path = road25(u)
        return path if path.is_file() else D.parent / "lane26" / path.name

    n.road.locate = cached
    n.road.features.cache_clear()
    exact.crb.solver()
    pool = replay.facilities()
    for file in sorted(D.glob("replay[0-9]*")):
        x = read(file)
        if "votes" not in x:
            continue
        for l, t in zip(x["lines"], x["votes"]):
            if t["status"] != "road pending":
                continue
            g = active(roles(x["group"], l["line"], t["reference"]))
            key = token(g, l["line"])
            f = D / ("shrink" + key)
            if f.exists():
                continue
            y = shrink(g, l["line"])
            y.update(travel=replay.travel(l["line"][0], pool), road=road(l["line"][0]))
            write(f, y)
            print(key[:8], len(g), y["status"], flush=True)


if __name__ == "__main__":
    reduce27()
