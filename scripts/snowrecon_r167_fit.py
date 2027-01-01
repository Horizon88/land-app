"""Component span, corridor snow and native line replay."""

import snowrecon_r167_bounds as b
from snowrecon_r167_bounds import *
from scipy.spatial.distance import pdist


def mesh(k):
    x = 100 + int(k[2:4]) + int(k[5]) / 8 + int(k[7]) / 80
    y = int(k[:2]) * 2 / 3 + int(k[4]) / 12 + int(k[6]) / 120
    return sh.box(x, y, x + 1 / 80, y + 1 / 120)


def prepare():
    global a, rows, cells, initial
    b.setup()
    rows = read(T / "native167")
    a = np.memmap(T / "sets.bin", "<u2", "r").reshape(-1, 5)
    codes, depth = load("snow167")
    cells = {}
    for i in b.keys:
        ds = {}
        for k in codes[i]:
            g = b.p[i].intersection(local(mesh(k).segmentize(0.0002)))
            if not g.is_empty:
                ds[k] = g.distance(b.tree.geometries[b.tree.nearest(g)])
        cells[i] = ds
    initial = np.fromfile(T / "state", "u1")


def members(j):
    return [int(i) - 1 for i in a[j] if i]


def shape(j):
    return sh.union_all(b.p[members(j)])


def screen(j):
    ids = members(j)
    codes = {k for i in ids for k, d in cells[i].items() if d <= 1000.1}
    snow = max(
        (b.depths.get(k) if b.depths.get(k) != None else np.inf for k in codes),
        default=np.inf,
    )
    if snow < 159.41:
        return ("corridor snow", snow)
    z = shape(j)
    if z.area < 30000:
        return ("union area", z.area)
    inner = z.buffer(-10)
    span = max(
        (pdist(sh.get_coordinates(g.convex_hull)).max() for g in sh.get_parts(inner)),
        default=0,
    )
    return ("inset" if span < 300 else "fit", float(span))


def run():
    prepare()
    todo = np.flatnonzero(initial >= 5).tolist()
    with mp.get_context("fork").Pool(5) as pool:
        out = dict(zip(todo, pool.imap(screen, todo, chunksize=60)))
    save("screen167", out)
    write(T / "mesh167", cells)
    print(Counter((v[0], int(initial[k])) for k, v in out.items()), flush=True)
    print(Counter(v[0] for k, v in out.items() if k in highs), flush=True)


def order():
    from snowrecon_r162 import views

    prepare()
    q = read(CENSUS)
    sc = load("screen167")
    todo = {j: h for h, j, g in load("obs") if h >= 140 and sc[j][0] == "fit"}
    base = {}
    for j in todo:
        choices = [i for i in members(j) if rows[str(i)].get("lowest")]
        base[j] = min(choices, key=lambda i: rows[str(i)]["lowest"]["z"], default=None)
    indices = sorted(set(base.values()) - {None})
    pts = [
        dict(point=rows[str(i)]["lowest"]["point"], lo=rows[str(i)]["lowest"]["z"])
        for i in indices
    ]
    views(pts)
    vis = {i: r["view"] for i, r in zip(indices, pts)}

    def rank(j):
        angle = math.degrees(math.atan2(todo[j], sc[j][1]))
        return (
            min(q["band"][t] for t in a[j]),
            not vis.get(base[j], {}).get("clear"),
            -todo[j],
            not 15 <= angle <= 25,
            len(members(j)),
            j,
        )

    queue = sorted(todo, key=rank)
    write(T / "order167", dict(queue=queue, views=vis, base=base))
    print(len(todo), len(pts), flush=True)


import snowrecon_r165 as prev
from snowrecon_r165 import lift
from rasterio.transform import from_origin
from scipy.ndimage import map_coordinates


@lru_cache(5)
def window(l, t, r, s):
    size = 2 * math.pi * 6378137
    tf = from_origin(
        size * (l / 2**17 - 0.5), size * (0.5 - t / 2**17), size / 2**25, size / 2**25
    )
    raw = np.full(((s - t + 1) * 256, (r - l + 1) * 256), np.nan)
    for y in range(t, s + 1):
        for x in range(l, r + 1):
            if f"17/{x}/{y}" not in files:
                continue
            tile = m.load(x, y, 17)
            if tile is not None:
                i, j = (y - t) * 256, (x - l) * 256
                raw[i : i + 256, j : j + 256] = tile
    bad = ~np.isfinite(raw)
    void = [
        sh.geometry.shape(v)
        for v, w in prev.shapes(bad.astype("uint8"), mask=bad, transform=tf)
        if w
    ]
    holes = (
        m.core.to_metres(sh.union_all(void), 32654, 3857).buffer(0.001)
        if void
        else sh.Polygon()
    )

    def sample(xy):
        u, v = ~tf * m.core.transformer(32654, 3857)(xy[..., 0], xy[..., 1])
        return map_coordinates(raw, [v - 0.5, u - 0.5], order=1, cval=np.nan)

    guard = holes.buffer(11)
    sh.prepare(guard)
    return holes, sample, guard


def measure(k):
    import snowrecon_r167_bounds as source

    z = shape(k)
    inner = z.buffer(-10)
    holes, sample, guard = window(*m.lidar.tile_bounds(geo(z), 17))
    tree = source.tree
    out = dict(area=z.area, validLines=[], closest=None)

    def stop(reason, actual=None, limit=None):
        out["stage"] = reason
        if actual is not None:
            out.update(
                actual=float(actual), limit=limit, margin=float(abs(actual - limit))
            )
        return out

    sh.prepare(inner)
    pts = lift.lattice(inner)
    if not len(pts):
        return stop("lattice", 0, 2)
    h = sample(pts)
    ds = sh.distance(sh.points(pts), tree.geometries[tree.nearest(sh.points(pts))])
    use = np.isfinite(h)
    out.update(
        nodes=len(pts), finite=int(use.sum()), roadBases=int((use & (ds <= 1000)).sum())
    )
    if use.sum() < 2:
        return stop("valid endpoints", use.sum(), 2)
    if not out["roadBases"]:
        return stop("corridor", ds[use].min(), 1000)
    snow = np.array(
        [
            source.depths.get(m.opp.snow.mesh_code(lat, lon)) or 0
            for lon, lat in zip(*m.core.transformer(32654, 4326)(*pts.T))
        ]
    )
    bases = use & (ds <= 1000)
    if snow[bases].max() < 159.41:
        return stop("base snow", snow[bases].max(), 159.41)
    i, j = np.where((bases & (snow >= 159.41))[:, None] & use[None, :])
    dist = np.linalg.norm(pts[j] - pts[i], axis=1)
    gain = h[j] - h[i]
    avg = np.degrees(np.arctan2(gain, dist))
    keep = (dist >= 300) & (dist <= 1200)
    if not keep.any():
        gap = np.maximum(300 - dist, dist - 1200)
        q = dist[gap.argmin()]
        return stop("length", q, 300 if q < 300 else 1200)
    if gain[keep].max() < 75:
        return stop("gain", gain[keep].max(), 80)
    keep &= gain >= 75
    if not (keep & (avg >= 8) & (avg <= 27)).any():
        v = avg[keep]
        q = v[np.minimum(abs(v - 8), abs(v - 27)).argmin()]
        return stop("average", q, 8 if q < 8 else 27)
    idx = np.flatnonzero(keep & (avg >= 8) & (avg <= 27))
    order = idx[np.lexsort((ds[i[idx]], -gain[idx]))]
    sh.prepare(inner)
    out.update(pairs=len(order), inside=0, invalid=0, sampled=0)
    best = None
    clearance = 0
    for start in range(0, len(order), 1024):
        ix = order[start : start + 1024]
        lines = sh.linestrings(np.stack([pts[i[ix]], pts[j[ix]]], axis=1))
        mask = sh.covers(inner, lines)
        ix = ix[mask]
        if not len(ix):
            continue
        lines = lines[mask]
        safe = sh.disjoint(guard, lines)
        safe[~safe] = sh.distance(lines[~safe], holes) > 10
        out["inside"] += len(ix)
        out["invalid"] += int((~safe).sum())
        ix = ix[safe]
        if not len(ix):
            continue
        a, b = pts[i[ix]], pts[j[ix]]
        n = np.ceil(dist[ix] / 30).astype(int)
        xy = (
            a[:, None]
            + (b - a)[:, None]
            * np.minimum(1, np.arange(n.max() + 1) / n[:, None])[..., None]
        )
        side = (b - a)[:, ::-1] * [-1, 1] * (10 / dist[ix, None])
        pitch = np.degrees(
            np.arctan(np.diff(sample(xy), axis=1) * n[:, None] / dist[ix, None])
        )
        cross = np.degrees(
            np.arctan(abs(sample(xy + side[:, None]) - sample(xy - side[:, None])) / 20)
        )
        for r, u in enumerate(ix):
            if not np.isfinite(pitch[r]).all() or not np.isfinite(cross[r]).all():
                out["invalid"] += 1
                continue
            out["sampled"] += 1
            lo, hi, across = (
                float(pitch[r, : n[r]].min()),
                float(pitch[r].max()),
                float(cross[r].max()),
            )
            margin = max(-lo, hi - 30, across - 8, 0)
            if margin and best and margin >= best["excess"]:
                continue
            line = sh.LineString([a[r], b[r]])
            clear = line.distance(z.boundary)
            clearance = max(clearance, clear)
            if clear < 10 - 1e-7:
                continue
            v = dict(
                base=int(i[u]),
                top=int(j[u]),
                line=[a[r].tolist(), b[r].tolist()],
                length=float(dist[u]),
                gain=float(gain[u]),
                average=float(avg[u]),
                pitch=[lo, hi],
                cross=across,
                clearance=clear,
                road=float(ds[i[u]]),
                excess=margin,
            )
            if not margin:
                out["validLines"].append(v)
            if best is None or margin < best["excess"]:
                best = v
    out["closest"] = best
    if out["validLines"]:
        return stop("return")
    if best:
        if best["cross"] - 8 == best["excess"]:
            return stop("cross", best["cross"], 8)
        return (
            stop("pitch", best["pitch"][0], 0)
            if -best["pitch"][0] == best["excess"]
            else stop("pitch", best["pitch"][1], 30)
        )
    if out["invalid"]:
        return stop("no void-free route")
    for u in order:
        trial = sh.LineString([pts[i[u]], pts[j[u]]])
        if z.covers(trial):
            clearance = max(clearance, z.boundary.distance(trial))
    return stop("clearance", clearance, 10)


def sweep():
    guard()
    prepare()
    queue = read(T / "order167")["queue"]
    with mp.get_context("fork").Pool(5) as pool:
        for start in range(0, len(queue), 500):
            f = T / f"chunk{start}"
            if f.exists():
                continue
            guard()
            part = queue[start : start + 500]
            out = dict(zip(part, pool.imap(measure, part, chunksize=16)))
            print(start, Counter(v["stage"] for v in out.values()), flush=True)
            write(f, out)


if __name__ == "__main__":
    import sys

    highs = set(j for h, j, g in load("obs") if h >= 140)
    globals()[sys.argv[1]]()
