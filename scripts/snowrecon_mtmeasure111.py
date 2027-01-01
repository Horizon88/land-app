"""Pinned stop search plus endpoint-specific connectivity and capacity."""

from snowrecon_mtnative111 import (
    D,
    W,
    read,
    save,
    stage,
    clean,
    sh,
    np,
    transform,
    patch,
    f,
    b,
    order,
    Q,
    group,
    shapes,
    sweep,
    edge,
)
import snowrecon_loop109 as loop
from scipy.sparse.csgraph import connected_components
import sys

rt = sweep.rt


def window(label, i, job):
    epsg, p, inv = rt.project(job)
    meta = read(D / label / "native.json")[0]["info"]
    assert epsg == meta["epsg"]
    x0, y0, x1, y1 = meta["bounds"]
    x, y, X, Y = [
        int(fn(t / 3)) * 3
        for t, fn in zip(p.buffer(55).bounds, [np.floor, np.floor, np.ceil, np.ceil])
    ]
    x, y, X, Y = max(x, x0), max(y, y0), min(X, x1), min(Y, y1)
    assert sh.box(x, y, X, Y).covers(p.buffer(5))
    name = "grid0.npy"
    z = np.load(W / label / name, mmap_mode="r")[y1 - Y : y1 - y, x - x0 : X - x0]
    t = rt.Affine(1, 0, x, 0, -1, Y)
    assert z.shape == (Y - y, X - x)
    required = sweep.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    assert np.isfinite(z[required]).all()
    return z, t, job, p, inv


def trigger(v):
    misses = {
        k: 150 - v[k] for k in ["return_m", "vertical_m", "relief_m"] if v[k] < 150
    }
    if v["road_m"] > 1000:
        misses["road_m"] = v["road_m"] - 1000
    if v["days"] < 3 or not v["peak_reachable"] or len(misses) != 1:
        return None
    k, d = next(iter(misses.items()))
    if (k == "road_m" and d <= 250) or (k != "road_m" and 5 < d <= 10):
        return k


def terrain(win, res):
    z, t, job, p, inv = win
    z, t = loop.smaller(z, t)
    mask = sweep.geometry_mask([p], z.shape, t, invert=True)
    angle = sweep.base_angle(z)
    run, sust = rt.terrain.steep_runs(z, mask & (angle > 35), 3)
    a, d, L, g = rt.links(z, mask, p, t)
    ok = abs(g) <= 25
    graph = rt.csr_matrix((L[ok], (a[ok], d[ok])), shape=(z.size, z.size))
    _, labels = connected_components(graph, directed=False)
    high = int(np.where(mask, z, -np.inf).argmax())
    pick = res["best"] or res["longest"]
    project = f.n.w.projector(job["lon"])[0]
    foot = np.ravel_multi_index(loop.rowcol(t, *project(*pick["bottom"])), z.shape)
    reach = mask & (labels.reshape(z.shape) == labels[foot])
    above = rt.us.above_floor((z, mask, angle, 9), res["fit"])
    acc = rt.us.above_floor((z, reach, angle, 9), res["fit"])
    days = rt.us.capacity(acc["ski_ac_above_floor"], acc["vert_above_floor_m"])[
        "private_tracked"
    ]["days_without_refill"]
    v = dict(
        return_m=pick["drop_m"],
        road_m=pick["road_m"],
        days=days,
        vertical_m=above["vert_above_floor_m"],
        relief_m=float(z[mask].max() - z[mask].min()),
        peak_reachable=bool(reach.flat[high]),
        steep_pct=float(100 * (angle[mask] > 35).mean()),
        sustained_m=float(run),
    )
    v["trigger"] = trigger(v)
    return v


def measure(label, only=None):
    folder = stage(label)
    polys = shapes(label)
    fits = read(D / label / "fits.json")
    jobs = {
        k: f.n.row(k, transform(edge.ll, sh.union_all([polys[i] for i in v["lots"]])))
        for k, v in fits.items()
        if v["status"] == "eligible"
    }
    save(folder / "shapes", {k: job["geometry"] for k, job in jobs.items()})
    b.W = folder
    if not (folder / "travel").exists():
        b.travel()
    trips = read(folder / "travel")
    for k, job in jobs.items():
        if only and int(k) not in only:
            continue
        path = D / f"stop-{k}.json"
        if path.exists():
            continue
        win = window(label, k, job)
        epsg = rt.project(job)[0]

        def local(*args, **kw):
            kw.update(src_crs=epsg, dst_crs=epsg)
            return loop.reproject(*args, **kw)

        options = {k: dict(fits[k], travel_km=trips[k])}
        with patch.multiple(
            sweep, W=W, window=lambda _: win, options=options, reproject=local
        ):
            res = sweep.screen(int(k), k)
        res["terrain"] = terrain(win, res)
        print(k, res["terrain"], flush=True)
        save(path, res)


if __name__ == "__main__":
    for label in sys.argv[1:]:
        name, *ranks = label.split(":")
        measure(name, list(map(int, ranks)))
