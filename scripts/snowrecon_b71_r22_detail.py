"""Inspect the short-gain profile, and steep ground around the two-lot return."""

from snowrecon_b71_r22_measure import *
from snowrecon_b71_r13_gain import profile, sampler


def detail():
    setup20()
    t = read(Path(P22 + "_census.json"))["towns"]
    k = "02321"
    rows = read(D22 / ("results" + k))
    (h,) = [h for h, r in rows.items() if r["reason"] == "gain" and r["margin"] <= 5]
    (g,) = [g for g, j in t[k]["sets"] if h == j]
    p = shape22(k, g)
    site = v.geo(p)
    roads(t[k])
    src = v.source(
        site, [u for u in rows[h]["keys"] if locate20(u).exists() and locate20(u).stat().st_size]
    )
    height = sampler(site, src)
    pts = v.m.free.lift.lattice(p.buffer(-10))
    z = height(pts)
    nodes = sh.points(pts)
    ds = sh.distance(nodes, fit.tree.geometries[fit.tree.nearest(nodes)])
    i, j = np.where((z[None, :] - z[:, None] >= 75) & (ds[:, None] <= 1000))
    checks = []
    for a, b in zip(i, j):
        if not 300 <= np.linalg.norm(pts[b] - pts[a]) <= 1200:
            continue
        x = profile(p, height, pts[[a, b]])
        checks.append(
            dict(
                gain=float(z[b] - z[a]),
                snow=snow(list(v.geo(nodes[a]).coords[0]), float(z[a]), False),
                known=float(ds[a]),
                profile={k: y for k, y in x.items() if k not in ["profile", "sides"]},
            )
        )
    assert max(x["gain"] for x in checks) == rows[h]["actual"]
    print(len(checks), str(checks[0])[:650], flush=True)
    p = shape22("15225", [77706, 215897])
    site = v.geo(p)
    keys = v.tilekeys(site)
    src = v.source(site, [u for u in keys if locate20(u).exists() and locate20(u).stat().st_size])
    grid, tf, _ = v.r3.masked(site, *src[:2], 3)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, 3))))

    def mask(geom):
        return v.r3.geometry_mask([geom], grid.shape, tf, invert=True)

    inside = mask(p)
    steep = slope > 35
    route = v.local(sh.LineString(read(D22 / "pair")[1]["returnTrial"]["reference"]))
    # Cross sections at one-metre intervals along the measured return.
    dist = np.linspace(0, route.length, math.ceil(route.length) + 1)
    samples = sh.get_coordinates(sh.line_interpolate_point(route, dist))
    x, y = (~tf) * (samples[:, 0], samples[:, 1])
    angle = fit.map_coordinates(slope, [y - 0.5, x - 0.5], order=0, cval=np.nan)
    changes = np.flatnonzero(np.diff(np.r_[False, angle > 35, False].astype(int)))
    longest = float(max([0] + [dist[b - 1] - dist[a] for a, b in changes.reshape(-1, 2)]))
    valid = inside & np.isfinite(slope)
    high = mask(route.buffer(100)) & steep
    ys, xs = np.where(high)
    pts = sh.points(np.column_stack(tf * (xs + 0.5, ys + 0.5)))
    closest = sh.get_coordinates(sh.line_interpolate_point(route, sh.line_locate_point(route, pts)))
    x, y = (~tf) * (closest[:, 0], closest[:, 1])
    heights = fit.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)
    risk = dict(
        share=float((steep & valid).sum() / valid.sum()),
        missing=int((inside & ~valid).sum()),
        valid=int(valid.sum()),
        longest=longest,
        missingSamples=int(np.isnan(angle).sum()),
        higherSteepWithin100m2=int((grid[ys, xs] > heights).sum()) * 9,
        routeLength=route.length,
    )
    print(risk)
    write(D22 / "detail", dict(gainChecks=checks, risk=risk))


if __name__ == "__main__":
    detail()
