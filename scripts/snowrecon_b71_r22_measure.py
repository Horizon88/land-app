"""Replay the parent corridor lattice on each distinct fresh footprint."""

from snowrecon_b71_r22_census import *
from snowrecon_b71_r7_snow import snow
import snowrecon_b71_r21_fit as fit
from scipy.spatial.distance import pdist


def shape22(k, group):
    return sh.union_all([pieces(k)[i] for i in group], grid_size=1e-6)


def span(p):
    return max(
        [0.0]
        + [
            float(pdist(sh.get_coordinates(t.convex_hull)).max())
            for t in sh.get_parts(p.buffer(-10))
            if t.area
        ]
    )


def run(item):
    k, group, h = item
    p = shape22(k, group)
    site = v.geo(p)
    assert v.m.few.c.digest(site) == h
    s = span(p)
    r = dict(k=k, area=p.area, span=s)
    if s < 300:
        return h, dict(r, reason="inset span", margin=300 - s)
    keys = v.tilekeys(site)
    use = [u for u in keys if locate20(u).is_file() and locate20(u).stat().st_size]
    r.update(keys=keys, unavailable=len(keys) - len(use))
    if not use:
        return h, dict(r, reason="unknown DEM1A")
    a, tf = v.source(site, use)[:2]
    mask = v.r3.geometry_mask(
        [core.to_metres(v.geo(p.buffer(18)), 3857)], a.shape, tf, invert=True, all_touched=True
    )
    z = a[mask]
    r.update(voidPixels=int((~np.isfinite(z)).sum()), pixels=len(z))
    if np.isfinite(z).all():
        r["relief"] = float(np.ptp(z))
        if r["relief"] < 140:
            return h, dict(r, reason="native relief ceiling", margin=140 - r["relief"])
    if not np.isfinite(z).any():
        return h, dict(r, reason="unknown DEM1A")
    fit.grid, fit.tf, _ = v.r3.masked(site, a, tf, 3)
    if not len(v.m.free.lift.lattice(p.buffer(-10))):
        return h, dict(r, reason="empty lattice")
    _, trial = fit.test((h, p))
    starts = trial.pop("starts", [])
    if starts:
        pts = np.asarray(starts)
        x, y = (~fit.tf) * (pts[:, 0], pts[:, 1])
        heights = fit.map_coordinates(fit.grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)
        j = int(np.argmin(heights))
        trial["lowest"] = snow(list(v.geo(sh.Point(pts[j])).coords[0]), float(heights[j]), False)
    return h, dict(r, **trial)


def roads(t):
    assert all(hashfile(locate20(k)) == pin for k, pin in t["road"].items())
    fit.tree = sh.STRtree([g for k in t["road"] for g, _ in n.road.features(k, 32654)])


def main():
    setup20()
    z = read(Path(P22 + "_census.json"))
    for k, t in z["towns"].items():
        if not t["sets"]:
            continue
        roads(t)
        todo = [(k, g, h) for g, h in t["sets"] if h not in z["prior"]]
        with mp.get_context("fork").Pool(3) as pool:
            rows = dict(pool.imap(run, todo, chunksize=4))
        print(k, Counter(r["reason"] for r in rows.values()), flush=True)
        write(D22 / ("results" + k), rows)


if __name__ == "__main__":
    main()
