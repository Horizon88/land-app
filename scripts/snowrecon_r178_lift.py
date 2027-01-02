"""Run 167 lattice with separate corridor and side-sample rejection counts.
Review mode only diagnoses other failures when all bases miss the road gate.
"""

from snowrecon_r177_native import *


def search(k, review=False):
    import snowrecon_r167_bounds as source

    z = f.shape(k)
    inner = z.buffer(-10)
    holes, sample, guard = f.window(*m.lidar.tile_bounds(geo(z), 17))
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
    pts = f.lift.lattice(inner)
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
    if not review and not out["roadBases"]:
        return stop("corridor", ds[use].min(), 1000)
    snow = np.array(
        [
            source.depths.get(m.opp.snow.mesh_code(lat, lon)) or 0
            for lon, lat in zip(*m.core.transformer(32654, 4326)(*pts.T))
        ]
    )
    bases = use & ((ds > 1000) if review else (ds <= 1000))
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
    out.update(
        pairs=len(order), inside=0, invalid=0, sampled=0, corridorVoids=0, sampleVoids=0
    )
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
        safe = ~sh.intersects(guard, lines)
        safe[~safe] = sh.distance(lines[~safe], holes) > 10
        out["inside"] += len(ix)
        out["invalid"] += int((~safe).sum())
        out["corridorVoids"] += int((~safe).sum())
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
        good = np.isfinite(pitch).all(axis=1) & np.isfinite(cross).all(axis=1)
        out["invalid"] += int((~good).sum())
        out["sampleVoids"] += int((~good).sum())
        out["sampled"] += int(good.sum())
        low = np.where(np.arange(n.max())[None, :] < n[:, None], pitch, np.inf).min(
            axis=1
        )
        high = pitch.max(axis=1)
        sides = cross.max(axis=1)
        margins = np.maximum.reduce([-low, high - 30, sides - 8, np.zeros(len(n))])
        # Stable ordering preserves the gain/road tie break within a block.
        for r in np.argsort(np.where(good, margins, np.inf), kind="stable"):
            if not good[r]:
                break
            u = ix[r]
            margin = float(margins[r])
            if margin and best and margin >= best["excess"]:
                break
            lo, hi, across = map(float, (low[r], high[r], sides[r]))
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
    sh.prepare(z)
    lines = sh.linestrings(np.stack([pts[i[order]], pts[j[order]]], axis=1))
    # Only valid corridors can contribute a measured clearance.
    lines = lines[sh.covers(z, lines)]
    if len(lines):
        good = ~sh.intersects(guard, lines)
        good[~good] = sh.distance(lines[~good], holes) > 10
        clearance = max(
            clearance, float(sh.distance(z.boundary, lines[good]).max(initial=0))
        )
    return stop("clearance", clearance, 10)
