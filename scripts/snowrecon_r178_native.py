"""Offline native bounds and ordered void-avoiding lift search."""

from snowrecon_r177_native import *
from rasterio.features import rasterize
from rasterio.transform import from_origin
import math, subprocess, shutil


def guard():
    subprocess.run(["df", "-h", "/"], check=True)
    assert shutil.disk_usage("/").free >= 5 * 2**30


def setup178():
    init(4)
    f.window = lru_cache(14)(f.window.__wrapped__)
    return {int(k): v for k, v in ledger("r178_plan")["pending"].items()}


@lru_cache(14)
def raster(l, t, r, s):
    size = 2 * math.pi * 6378137
    tf = from_origin(
        size * (l / 2**17 - 0.5), size * (0.5 - t / 2**17), size / 2**25, size / 2**25
    )
    bad = np.ones(((s - t + 1) * 256, (r - l + 1) * 256), bool)
    for y in range(t, s + 1):
        for x in range(l, r + 1):
            tile = m.load(x, y, 17)
            if tile is not None:
                i, j = (y - t) * 256, (x - l) * 256
                bad[i : i + 256, j : j + 256] = ~np.isfinite(tile)
    return tf, bad


def span(z):
    return max(
        (
            float(pdist(sh.get_coordinates(g.convex_hull)).max(initial=0))
            for g in sh.get_parts(z)
        ),
        default=0.0,
    )


def bound(j):
    z = f.shape(j)
    inner = z.buffer(-10)
    keys = m.lidar.tile_bounds(geo(z), 17)
    tf, bad = raster(*keys)
    poly = m.core.to_metres(inner, 3857, 32654)
    mask = rasterize([poly], out_shape=bad.shape, transform=tf)
    total = int(mask.sum(dtype=np.int64))
    void = int(np.count_nonzero(mask & bad))
    holes = f.window(*keys)[0]
    safe = inner.difference(holes) if holes.intersects(inner) else inner
    return dict(
        total=total,
        void=void,
        share=(total - void) / total if total else 0,
        span=span(safe),
    )


def bounds():
    p = setup178()
    for band in sorted({v["band"] for v in p.values()}):
        guard()
        jobs = sorted(j for j, x in p.items() if x["band"] == band)
        with mp.get_context("fork").Pool(4) as pool:
            for i in range(0, len(jobs), 1000):
                k = f"mask{band}_{i}"
                if (T / k).exists():
                    continue
                js = jobs[i : i + 1000]
                out = dict(zip(js, pool.imap(bound, js, chunksize=25)))
                save(k, out)
                print(
                    band,
                    i,
                    len(out),
                    sum(x["void"] > 0 for x in out.values()),
                    flush=True,
                )


def masks():
    return {
        j: v for path in sorted(T.glob("mask*_*")) for j, v in load(path.name).items()
    }


def ranked(p, d, band):
    js = [j for j, x in p.items() if x["band"] == band]
    return sorted(
        js, key=lambda j: (-d[j]["share"], not p[j]["clear"], -p[j]["relief"], j)
    )


def measure(j):
    from snowrecon_r178_lift import search

    t = search(j)
    if t["stage"] == "corridor":
        t["outside"] = search(j, review=True)
    t["roles"] = roles(j, t["closest"])
    return t


def sweep(*bands):
    p = setup178()
    for band in bands:
        guard()
        d = masks()
        jobs = ranked(p, d, band)
        todo = [j for j in jobs if d[j]["span"] >= 300 and p[j]["relief"] >= 140]
        print(band, len(jobs), len(todo), flush=True)
        with mp.get_context("fork").Pool(7) as pool:
            for i in range(0, len(todo), 500):
                k = f"lift{band}_{i}"
                if (T / k).exists():
                    continue
                js = todo[i : i + 500]
                out = dict(zip(js, pool.imap(measure, js, chunksize=6)))
                save(k, out)
                print(
                    band,
                    i,
                    Counter(x["stage"] for x in out.values()),
                    sum(len(x["validLines"]) for x in out.values()),
                    flush=True,
                )


if __name__ == "__main__":
    globals()[sys.argv[1]](*map(int, sys.argv[2:]))
