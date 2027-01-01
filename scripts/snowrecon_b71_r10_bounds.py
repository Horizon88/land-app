"""Compare exact straight-line witnesses with 18 m coarse relief evidence, without promoting coarse data."""

from snowrecon_b71_r10_graph import *
from snowrecon_b71_r9_scope import path
from snowrecon_b71_r7_snow import snow, table
from snowrecon_hok_b71_measure import label
from snowrecon_hok_b71 import dsm, pins
from rasterio.transform import from_origin
from rasterio.features import geometry_mask
import math


@lru_cache(96)
def tile(x, y):
    p = path((x, y))
    if not p.exists() or not p.stat().st_size:
        return None
    pins[p.name] = hashfile(p)
    s = 2 * math.pi * 6378137
    return core.read_tile(p, True), from_origin(
        s * (x / 16384 - 0.5), s * (0.5 - y / 16384), s / 2**22, s / 2**22
    )


def sample(g, crs, hok):
    src = 4326 if hok else 3857
    geo = core.from_metres(g, crs)
    h = core.from_metres(g.buffer(18), crs)
    w, s, e, n = h.bounds
    if hok:
        tiles = (dsm(i, j) for i in range(int(w), int(e) + 1) for j in range(int(s), int(n) + 1))
    else:
        a, b = map(int, core.tile_xy(n, w, 14))
        c, d = map(int, core.tile_xy(s, e, 14))
        tiles = (tile(i, j) for i in range(a, c + 1) for j in range(b, d + 1))
        geo = core.to_metres(geo, 3857)
        h = core.to_metres(h, 3857)
    limits = []
    low = []
    for t in tiles:
        if t is None:
            return None
        z, tf = t
        x, y, u, v = h.bounds
        i, j = map(math.floor, ~tf * (x, v))
        i, j = max(i, 0), max(j, 0)
        a, b = map(math.ceil, ~tf * (u, y))
        data = z[j:b, i:a]
        if not data.size:
            continue
        tf = tf * tf.translation(i, j)
        band = data[geometry_mask([h], data.shape, tf, all_touched=True, invert=True)]
        if not len(band):
            continue
        if not np.isfinite(band).all():
            return None
        limits.extend((float(band.min()), float(band.max())))
        mask = geometry_mask([geo], data.shape, tf, all_touched=True, invert=True)
        if not mask.any():
            continue
        row, col = np.unravel_index(np.where(mask, data, np.inf).argmin(), mask.shape)
        p = sh.Point(tf * (col + 0.5, row + 0.5))
        if not geo.covers(p):
            p = sh.ops.nearest_points(geo, p)[0]
        if not hok:
            p = core.from_metres(p, 3857)
        low.append([float(data[row, col]), p.x, p.y])
    if not low:
        return None
    z, x, y = min(low)
    q = snow([x, y], z, hok)
    return [min(limits), max(limits), z, x, y, q["cm"], q["live"], label(q) if hok else "G02-22 v2"]


def terrain(k):
    if (T / ("bound" + k)).exists():
        return
    disk()
    grain = read(T / ("grain" + k))
    land = read(T / ("land" + k))
    crs, adj, _, _ = pickle.loads((T / ("graph" + k)).read_bytes())
    active = np.flatnonzero(np.array(land["flags"]) == "")
    gs = whole(k)[active]
    hk = k.startswith("01")
    ix = sorted({j for group, why, w in grain if why == "room" for j in group})
    ms = core.to_metres(gs[ix], crs) if ix else []
    d = {j: sample(g, crs, hk) for j, g in zip(ix, ms)}
    write(T / ("bound" + k), dict(data=d, pins=pins))
    print(k, len(d), sum(q is None for q in d.values()), flush=True)


def limits(group, d):
    q = [d[str(i)] for i in group]
    if not all(q):
        return "coarse gap", None, None
    lo = min(q, key=lambda t: t[2])
    span = max(t[1] for t in q) - min(t[0] for t in q)
    if lo[6] != "pass":
        return "snow" if lo[5] != None else "snow unknown", span, lo
    return ("queue" if span >= 145 else "coarse near miss" if span >= 140 else "coarse only"), span, lo


if __name__ == "__main__":
    for k in sys.argv[1:]:
        terrain(k)
