"""Reuse the two observed lines on their original one-lot control."""

from snowrecon_b71_r22_returns import *


def build(group, dest):
    setup20()
    k = "15225"
    t = read(Path(P22 + "_census.json"))["towns"][k]
    roads(t)
    (h,) = [h for g, h in t["sets"] if g == group]
    p = shape22(k, group)
    site = v.geo(p)
    assert h == v.m.few.c.digest(site)
    keys = v.tilekeys(site)
    src = v.source(site, [u for u in keys if locate20(u).is_file() and locate20(u).stat().st_size])
    grid, tf, _ = v.r3.masked(site, *src[:2], 3)
    out = []
    for endpoints in sorted(
        {tuple(map(tuple, x["lines"][0]["line"])) for x in read(D22 / "returns").values()}
    ):
        m = profile(dict(id=h, geometry=mapping(sh.LineString(endpoints))), p, grid, tf, 32654)
        print(m, flush=True)
        if not m["reason"]:
            vote = trial(site, src, [m], False, 32654)[0]
            print(vote["median"], vote["p25"], vote["votes"], flush=True)
            m["returnTrial"] = vote
        point = v.local(sh.Point(endpoints[0]))
        m["road"] = n.road.nearest(endpoints[0])
        m["upper"] = point.distance(fit.tree.geometries[fit.tree.nearest(point)])
        m["travel"] = travel(endpoints[0], facilities())
        out.append(m)
    write(D22 / dest, out)


if __name__ == "__main__":
    build([215897], "shrink")
    build([77706, 215897], "pair")
