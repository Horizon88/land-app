"""Cache grids by exact extent and source keys. Clearance is always checked on the actual inset."""

from snowrecon_b71_r24_rank import *
from collections import OrderedDict


def stage24():
    setup24()
    m.shape22 = ret.shape22 = rep.shape22 = shape24
    c, a = data24()
    order = read(D24 / "order")
    jobs = []
    for k, t in c["towns"].items():
        js = [i for i in order if t["start"] <= i < t["start"] + sum(t["counts"])]
        if js:
            print(k, len(js), flush=True)
            jobs.extend(
                (i, k, [t["ids"][j - 1] for j in a[i]["idx"] if j], a[i]["hash"].tobytes().hex())
                for i in js
            )
    return c, jobs


grids = OrderedDict()


def run24(job):
    i, k, g, h = job
    p = shape24(k, g)

    site = v.geo(p)
    keys = sorted({u for h0 in g for u in tiles[h0]})
    use = tuple(u for u in keys if available(u))
    if not use:
        return i, dict(reason="unknown DEM1A")
    w, s, e, north = v.local(site).bounds
    key = (
        v.m.lidar.tile_bounds(site, 17),
        use,
        math.floor(w / 3),
        math.floor(s / 3),
        math.ceil(e / 3),
        math.ceil(north / 3),
    )
    if key not in grids:
        raw, tf = v.source(site, use)[:2]
        grids[key] = v.r3.masked(site, raw, tf, 3)[:2]
        if len(grids) > 12:
            grids.popitem(last=False)
    grids.move_to_end(key)
    fit.grid, fit.tf = grids[key]
    inner = p.buffer(-10)
    sh.prepare(inner)
    if inner.is_empty:
        return i, dict(reason="inset span", span=0, margin=300)
    pts = v.m.free.lift.lattice(inner)
    if len(pts):
        lines, values = ranked(key, pts.tobytes())
        for j in range(0, len(values), 16):
            ok = np.flatnonzero(sh.covers(inner, lines[j : j + 16]))
            if ok.size:
                value = float(values[j + ok[0]])
                if value > 8:
                    return i, dict(reason="cross", actual=value, margin=value - 8)
                break
    span = m.span(p)
    if span < 300:
        return i, dict(reason="inset span", span=span, margin=300 - span)
    if not len(pts):
        return i, dict(reason="empty lattice")
    _, r = fit.test((h, p))
    r.pop("starts", None)
    return i, r


@lru_cache(None)
def available(u):
    p = locate20(u)
    return p.is_file() and p.stat().st_size > 0


@lru_cache(64)
def ranked(key, raw):
    # Sort every valid pitch profile by cross slope before testing clearance.
    # Only a contained line can establish the minimum. Fall back for other gates.
    pts = np.frombuffer(raw, dtype=float).reshape(-1, 2)
    nodes = sh.points(pts)
    ds = sh.distance(nodes, fit.tree.geometries[fit.tree.nearest(nodes)])

    def height(a):
        x, y = (~fit.tf) * (a[..., 0], a[..., 1])
        return fit.map_coordinates(fit.grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    z = height(pts)
    bases = np.flatnonzero((ds <= 1000) & np.isfinite(z))
    i, j = np.where(np.isfinite(z[None, :] - z[bases, None]))
    i = bases[i]
    length = np.linalg.norm(pts[i] - pts[j], axis=1)
    gain = z[j] - z[i]
    deg = np.degrees(np.arctan2(gain, length))
    ok = (length >= 300) & (length <= 1200) & (gain >= 80) & (deg >= 8) & (deg <= 27)
    if not ok.any():
        return [], []
    a, b = pts[i[ok]], pts[j[ok]]
    length = length[ok]
    n = np.ceil(length / 30)
    xy = a[:, None] + (b - a)[:, None] * np.minimum(np.arange(n.max() + 1) / n[:, None], 1)[..., None]
    pitch = np.degrees(np.arctan(np.diff(height(xy)) * (n / length)[:, None]))
    valid = (pitch.min(1) >= 0) & (pitch.max(1) <= 30)
    a, b, length, xy = a[valid], b[valid], length[valid], xy[valid]
    side = (b - a)[:, ::-1] * [-1, 1] * (10 / length[:, None])
    cross = np.degrees(np.arctan(abs(height(xy + side[:, None]) - height(xy - side[:, None])) / 20)).max(
        1
    )
    order = np.argsort(cross)[: np.isfinite(cross).sum()]
    return sh.linestrings(np.stack([a[order], b[order]], axis=1)), cross[order]


def batch():
    global tiles
    native = read(D24 / "native")
    c, jobs = stage24()
    for k in sorted(set(j[1] for j in jobs)):
        roads24(c["towns"][k])
        lots24(k)
        tiles = {c["towns"][k]["ids"][int(i) - 1]: x["keys"] for i, x in native["lots"][k].items()}
        f = D24 / ("out" + k)
        rows = {int(i): r for i, r in map(json.loads, f.open())} if f.exists() else {}
        todo = [j for j in jobs if j[1] == k and j[0] not in rows]
        todo.sort(key=lambda j: tuple(sorted({u for h in j[2] for u in tiles[h]})))
        counts = Counter(r["reason"] for r in rows.values())
        with mp.get_context("fork").Pool(5) as pool, f.open("a") as out:
            for i, r in pool.imap_unordered(run24, todo, chunksize=40):
                print(json.dumps([i, r]), file=out, flush=True)
                counts[r["reason"]] += 1
                if sum(counts.values()) % 100 == 0:
                    print(sum(counts.values()), counts, flush=True)


if __name__ == "__main__":
    batch()
