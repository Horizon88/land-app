"""Necessary CR-B bound. Same DEM1A resampling window and world-anchored
2 m nodes as Run 165. Allow every node as a station and every in-band
10 m edge even over gaps. This relaxation can reject only, never pass.
"""

from snowrecon_r174_native import *
from rasterio.transform import from_origin
from rasterio.features import rasterize
from scipy.ndimage import map_coordinates
import ctypes, math, multiprocessing as mp


def key(z):
    g = geo(z)
    # GDAL's average warp also depends on exact output grid extent.
    bounds = local(g).bounds
    return tuple(m.lidar.tile_bounds(g, 17)) + tuple(
        int(fn(v / step))
        for step in [2, 3, 4, 5]
        for fn, v in zip((math.floor, math.floor, math.ceil, math.ceil), bounds)
    )


def ceiling(item):
    code, group = item
    j = group[0]
    z = f.shape(j)
    g, src, holes, sample = f.prev.terrain(z)
    # Individually rasterize each union on a common grid to include edge ties.
    w, s, e, n = z.bounds
    x, y = math.floor(w / 2) * 2 - 16, math.ceil(n / 2) * 2 + 16
    tf = from_origin(x - 1, y + 1, 2, 2)
    size = (int((y - s) / 2) + 12, int((e - x) / 2) + 12)
    mask = rasterize([f.shape(i) for i in group], out_shape=size, transform=tf).astype(
        bool
    )
    r, c = np.where(mask)
    assert min(r.min(), c.min(), size[0] - r.max(), size[1] - c.max()) >= 6
    xy = (x + c * 2, y - r * 2)
    bits = np.zeros(size, "uint32")
    for bit, (dx, dy) in enumerate(f.prev.crb.r.VECTORS):
        bits[mask & np.roll(mask, (-dy, -dx), (0, 1))] |= 1 << bit
    drops = []
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            grid, dst, _ = f.prev.native.r3.masked(g, *src[:2], step, off)
            u, v = ~dst * xy
            heights = map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            zz = np.full(size, np.nan)
            zz[r, c] = heights
            run = np.full(size, -1, "int32")
            line = run.copy()
            run[r, c] = -2
            drop = ctypes.c_double()
            f.prev.crb.solver()(
                zz.size,
                zz.shape[1],
                zz.ctypes.data,
                bits.ctypes.data,
                run.ctypes.data,
                line.ctypes.data,
                ctypes.byref(drop),
            )
            drops.append(drop.value)
    return dict(
        key=code,
        sets=group,
        drops=drops,
        median=float(np.median(drops)),
        p25=float(np.percentile(drops, 25)),
    )


def main():
    setup()
    f.prepare()
    f.prev.crb.solver()
    groups = defaultdict(list)
    for j, *_ in load("rank")[1]:
        z = f.shape(j)
        if z.bounds[0] < 500000:
            groups[key(z)].append(j)
    print(len(groups), flush=True)
    results = []
    with mp.get_context("fork").Pool(3) as pool:
        for row in pool.imap(ceiling, groups.items()):
            results.append(row)
            if len(results) % 30 == 0:
                save("partial", results)
            if len(results) % 30 == 0:
                print(
                    len(results),
                    sum(len(v["sets"]) for v in results if v["median"] >= 145),
                    max(v["median"] for v in results),
                    flush=True,
                )
    save("ceiling", results)


if __name__ == "__main__":
    main()
