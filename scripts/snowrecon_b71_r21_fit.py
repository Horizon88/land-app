"""Corridor endpoint filtering before the Run 140 pair profile."""

from snowrecon_b71_r21_land import *
from scipy.ndimage import map_coordinates


def test(item):
    h, p = item
    inner = p.buffer(-10)
    sh.prepare(inner)
    pts = v.m.free.lift.lattice(inner)
    nodes = sh.points(pts)
    ds = sh.distance(nodes, tree.geometries[tree.nearest(nodes)])

    def height(a):
        x, y = (~tf) * (a[..., 0], a[..., 1])
        return map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    z = height(pts)
    bases = np.flatnonzero((ds <= 1000) & np.isfinite(z))
    r = dict(valid=int(np.isfinite(z).sum()), bases=len(bases))
    if not len(bases):
        return h, dict(r, reason="no valid corridor start")
    r["starts"] = pts[bases].tolist()
    j = bases[ds[bases].argmin()]
    r.update(point=list(v.geo(nodes[j]).coords[0]), distance=float(ds[j]))
    i, j = np.where(np.isfinite(z[None, :] - z[bases, None]))
    i = bases[i]
    length = np.linalg.norm(pts[i] - pts[j], axis=1)
    gain = z[j] - z[i]
    deg = np.degrees(np.arctan2(gain, length))
    ok = length > 0
    if not ok.any():
        return h, dict(r, reason="no pair")
    for name, a, lo, hi in [
        ("length", length, 300, 1200),
        ("gain", gain, 80, np.inf),
        ("average", deg, 8, 27),
    ]:
        good = ok & (a >= lo) & (a <= hi)
        if not good.any():
            gap = np.maximum(lo - a, a - hi)
            k = int(np.argmin(np.where(ok, gap, np.inf)))
            return h, dict(r, reason=name, actual=float(a[k]), margin=float(gap[k]))
        ok = good
    i, j = i[ok], j[ok]
    r["pairs"] = len(i)
    a, b = pts[i], pts[j]
    lines = sh.linestrings(np.stack([a, b], axis=1))
    clear = sh.covers(inner, lines)
    if not clear.any():
        return h, dict(r, reason="clearance", actual=float(np.max(sh.distance(p.boundary, lines))))
    a, b = a[clear], b[clear]
    length = np.linalg.norm(b - a, axis=1)
    n = np.ceil(length / 30)
    xy = a[:, None] + (b - a)[:, None] * np.minimum(np.arange(n.max() + 1) / n[:, None], 1)[..., None]
    side = (b - a)[:, ::-1] * [-1, 1] * (10 / length[:, None])
    pitch = np.degrees(np.arctan(np.diff(height(xy)) * (n / length)[:, None]))
    cross = np.degrees(np.arctan(abs(height(xy + side[:, None]) - height(xy - side[:, None])) / 20))
    valid = np.isfinite(cross).all(1) & np.isfinite(pitch).all(1)
    r["void"] = int((~valid).sum())
    if not valid.any():
        return h, dict(r, reason="profile void")
    delta = np.maximum(-pitch.min(1), pitch.max(1) - 30)
    if np.min(delta[valid]) > 0:
        return h, dict(r, reason="pitch", margin=float(delta[valid].min()))
    best = float(cross[valid & (delta <= 0)].max(1).min())
    if best > 8:
        return h, dict(r, reason="cross", actual=best, margin=best - 8)
    return h, dict(r, reason="fit", count=int((valid & (delta <= 0) & (cross.max(1) <= 8)).sum()))


if __name__ == "__main__":
    setup20()
    data = read(U / "groups")
    tree = sh.STRtree([line for k in data["road"] for line, _ in n.road.features(k, 32654)])
    screen = read(U / "screen")
    parts = pickle.loads((U / "parts").read_bytes())
    todo = [(h, p) for h, p in parts.items() if screen[h].get("reason") == "trial"]
    site = v.geo(sh.box(*sh.total_bounds([p for _, p in todo])))
    keys = v.tilekeys(site)
    use = [u for u in keys if locate20(u).exists() and locate20(u).stat().st_size]
    print(len(keys), len(use), flush=True)
    src = v.source(site, use)
    grid, tf, _ = v.r3.masked(site, *src[:2], 3)
    write(U / "gridpins", {k: hashfile(locate20(k)) for k in use})
    with mp.get_context("fork").Pool(3) as pool:
        rows = {}
        for i, (h, r) in enumerate(pool.imap(test, todo, chunksize=4)):
            rows[h] = r
            if i % 200 == 0:
                print(i, Counter(t["reason"] for t in rows.values()), flush=True)
        starts = sorted({tuple(x) for r in rows.values() for x in r["starts"]})
        index = {pt: i for i, pt in enumerate(starts)}
        for r in rows.values():
            r["starts"] = [index[tuple(x)] for x in r["starts"]]
        write(U / "starts", starts)
        write(U / "fit", rows)
        print(Counter(t["reason"] for t in rows.values()))
