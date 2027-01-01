"""Replay pinned stop propagation using the two original reference grids."""

from source102 import (
    W,
    edges,
    guard102,
    patch,
    read,
    write,
    ThreadPoolExecutor,
    Path,
    sh,
)
import snowrecon_sweep109 as sweep
import snowrecon_cal74 as cal
import numpy as np, hashlib
import native102 as n
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
import rasterio

D = Path("data/ut110")
pin = Path("docs/snowrecon_us/reach109")
rt = sweep.rt


def stops(z, t, p, roads=None, floor=None):
    mask = geometry_mask([p], z.shape, t, invert=True)
    assert np.isfinite(z[mask]).all()
    angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    a, b, _, grade = rt.links(z, mask, p, t)
    band = (angle >= 15) & (angle <= 25)
    ok = band.flat[a] & band.flat[b] & (abs(grade) >= 15) & (abs(grade) <= 25)
    high = np.where(grade[ok] > 0, b[ok], a[ok])
    low = np.where(grade[ok] > 0, a[ok], b[ok])
    start, parent = sweep.highest(z, high, low)
    ends = np.unique(low)
    top = start[ends]
    drops = z.flat[top] - z.flat[ends]
    out = dict(
        endpoints=len(ends),
        qualifying=int((drops >= 150).sum()),
        longest_m=float(drops.max()),
    )
    if roads is None:
        return out
    xy = rt.coords(t, ends, z.shape)
    idx, dist = sh.STRtree(sh.get_parts(roads)).query_nearest(
        sh.points(xy), all_matches=False, return_distance=True
    )
    assert np.array_equal(idx[0], np.arange(len(ends)))
    allowed = sweep.gate(drops, dist)

    def best(test, order):
        if not test.any():
            return None
        j = np.flatnonzero(test)[np.argmin(order[test])]
        return dict(
            return_m=float(drops[j]),
            road_m=float(dist[j]),
            start_m=float(z.flat[top[j]]),
            cell=int(ends[j]),
            short_m=150 - float(drops[j]),
        )

    supported = z.flat[top] >= floor
    out.update(
        within=int(allowed.sum()),
        above_within=int((allowed & supported).sum()),
        best=best(allowed, -drops),
        inside=best(dist <= 1000, -drops),
        closest=best(drops >= 150, dist),
        supported=best(allowed & supported, -drops),
        longest=best(drops > 0, -drops),
        near=[
            dict(
                cell=int(ends[j]), short_m=150 - float(drops[j]), road_m=float(dist[j])
            )
            for j in np.flatnonzero((dist <= 1000) & (drops >= 145) & (drops < 150))
        ],
    )
    for item in (out["supported"], out["longest"], out["inside"]):
        if item:
            line = sh.shortest_line(
                sh.Point(*rt.coords(t, item["cell"], z.shape)), roads
            )
            item["outside_m"] = line.difference(p).length
            item["connector"] = list(line.coords)

    return out


def mt():
    import snowrecon_reach109 as reach

    reach.D = pin
    info = sweep.site["native"]
    x, b, r, y = info["bounds"]
    z = np.full((y - b, r - x), np.nan, dtype="float32")
    t = n.from_origin(x, y, 1, 1)
    with ThreadPoolExecutor(5) as pool:
        for w in info["windows"]:
            if "window" not in w:
                continue
            u = w["url"]
            path = n.lidar.window(u, 0, 131071)
            l, h, width, height = w["window"]
            with rasterio.open(path) as ds:
                bh, bw = ds.block_shapes[0]
                todo = [
                    n.mosaic.span(ds, i, j)
                    for i in range(l // bw, (l + width - 1) // bw + 1)
                    for j in range(h // bh, (h + height - 1) // bh + 1)
                ]
            list(pool.map(lambda ab: n.lidar.window(u, *ab), todo))
            with rasterio.open(path) as ds:
                win = rasterio.windows.Window(*w["window"])
                src = ds.read(1, window=win, masked=True).filled(np.nan)
                tmp = np.empty_like(z)
                reproject(
                    src,
                    tmp,
                    src_transform=ds.window_transform(win),
                    src_crs=ds.crs,
                    dst_transform=t,
                    dst_crs=32612,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                    resampling=Resampling.nearest,
                )
                np.copyto(z, tmp, where=np.isnan(z))
    assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
    job = reach.job(sweep.key, reach.shapes())
    _, p, inv = rt.project(job)
    with patch.object(sweep, "window", lambda i: (z, t, job, p, inv)), patch.object(
        sweep, "save", lambda *a: None
    ):
        result = sweep.screen(0, sweep.key)
    import json

    assert (
        json.loads(json.dumps(result["best"]))
        == read(pin / "layouts.json")[sweep.key]["best"]
    )
    return {k: result[k] for k in ["best", "qualifying", "within", "sha256"]}


def sg():
    cal.init()
    sg = cal.sg
    z, t = sg.grid()
    p = sh.union_all([sg.eligible()[k] for k in ("base", "north", "west")])
    x, y, r, h = p.buffer(15).bounds
    a, b = map(int, ~t * (x, h))
    c, d = map(int, ~t * (r, y))
    return stops(
        z[b : d + 1, a : c + 1].astype(float), t * rt.Affine.translation(a, b), p
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for name, func in [("mt", mt), ("sg", sg)]:
            result = func()
            print(name, result, flush=True)
            write(D / (name + ".json"), result)
