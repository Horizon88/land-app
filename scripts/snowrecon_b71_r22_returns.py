"""All corridor fits get the unchanged masked CR-B vote at the actual base."""

from snowrecon_b71_r22_measure import *
from snowrecon_b71_r7_measure import trial, profile


def returns(item):
    k, g, h, r = item
    p = shape22(k, g)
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
        line = v.geo(sh.LineString([a, b]))
        m = profile(dict(id=h, geometry=mapping(line)), p, grid, tf, 32654)
        assert not m["reason"]
        lines.append(m)
    assert len(lines) == r["count"]
    votes = trial(site, src, lines, False, 32654)
    for t in votes:
        t["road"] = n.road.nearest(tuple(t["base"]["point"]))
    print(
        h[:8],
        [(t["status"], t.get("median"), t.get("p25"), t["road"].get("m")) for t in votes],
        flush=True,
    )
    return h, dict(lines=lines, votes=votes)


if __name__ == "__main__":
    setup20()
    k = "15225"
    t = read(Path(P22 + "_census.json"))["towns"][k]
    roads(t)
    rows = read(D22 / ("results" + k))
    jobs = [(k, g, h, rows[h]) for g, h in t["sets"] if rows.get(h, {}).get("reason") == "fit"]
    with mp.get_context("fork").Pool(2) as pool:
        write(D22 / "returns", dict(pool.imap(returns, jobs)))
