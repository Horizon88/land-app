"""Lot-level conservative 18 m DEM1A halos, combined without claiming coverage across voids."""

from snowrecon_b71_r24_census import *
from scipy.ndimage import map_coordinates
import math

DT = np.dtype([("idx", "<u2", (5,)), ("hash", "V32"), ("prior", "u1")])


def data24():
    assert RECORD.size == DT.itemsize
    return json.load(gzip.open(META)), np.frombuffer(gzip.decompress(FILE.read_bytes()), dtype=DT)


def getlot(job):
    k, h = job
    p = lots24(k)[h]
    site = v.geo(p)
    keys = v.tilekeys(site)
    use = [u for u in keys if locate20(u).is_file() and locate20(u).stat().st_size]
    out = dict(keys=keys, area=p.area, box=list(p.bounds))
    if not use:
        return out
    a, tf = v.source(site, use)[:2]
    mask = v.r3.geometry_mask(
        [core.to_metres(v.geo(p.buffer(18)), 3857)], a.shape, tf, invert=True, all_touched=True
    )
    good = np.isfinite(a)
    out["void"] = int((mask & ~good).sum())
    z = a[mask & good]
    if z.size:
        out.update(lo=float(z.min()), hi=float(z.max()))
    if not z.size or p.distance(fit.tree.geometries[fit.tree.nearest(p)]) > 1000:
        return out
    inside = v.r3.geometry_mask([core.to_metres(site, 3857)], a.shape, tf, invert=True)
    y, x = np.where(inside & good)
    order = np.argsort(a[y, x], kind="stable")
    for i in range(0, len(order), 1024):
        ix = order[i : i + 1024]
        xy = core.transformer(3857, 32654)(*(tf * (x[ix] + 0.5, y[ix] + 0.5)))
        pts = sh.points(*xy)
        near, dist = fit.tree.query_nearest(
            pts, max_distance=1000, return_distance=True, all_matches=False
        )
        if len(dist):
            j = near[0].argmin()
            m0 = near[0, j]
            pt = list(v.geo(pts[m0]).coords[0])
            out.update(lowest=snow(pt, float(a[y[ix[m0]], x[ix[m0]]]), False), road=float(dist[j]))
            break
    return out


def roads24(t):
    assert all(hashfile(locate24(u)) == h for u, h in t["road"].items())
    fit.tree = sh.STRtree([g for u in t["road"] for g, _ in n.road.features(u, 32654)])


def mask24(t, a):
    rows = np.flatnonzero(a["prior"] == 0)
    group = a["idx"][rows]
    ps = lots24(t["code"])
    bs = sh.bounds([ps[h] for h in t["ids"]])
    ar = np.r_[0, [ps[h].area for h in t["ids"]]]
    area = ar[group].sum(1)
    span = np.zeros(len(rows))
    for j in range(0, len(rows), 50000):
        g = group[j : j + 50000]
        low = np.vstack(([np.inf, np.inf], bs[:, :2]))[g].min(1)
        high = np.vstack(([-np.inf, -np.inf], bs[:, 2:]))[g].max(1)
        span[j : j + len(g)] = np.linalg.norm(np.maximum(high - low - 20, 0), axis=1)
    return rows, group, area, span


def native():
    setup24()
    c, a = data24()
    pins = {}
    detail = {}
    bounds = {}
    for k, t in c["towns"].items():
        if not t["counts"][0]:
            continue
        t["code"] = k
        roads24(t)
        bounds[k] = [[lots24(k)[h].area, *lots24(k)[h].bounds] for h in t["ids"]]
        rows, g, area, span = mask24(t, a[t["start"] : t["start"] + sum(t["counts"])])
        ix = np.unique(g[(area >= 6000 + 100 * math.pi - 1e-4) & (span >= 300 - 1e-6)])
        jobs = [(k, t["ids"][i - 1]) for i in ix if i]
        f = D24 / ("native" + k)
        if not f.exists():
            with mp.get_context("fork").Pool(5) as pool:
                write(f, {str(i): r for i, r in zip(ix[ix > 0], pool.imap(getlot, jobs, chunksize=10))})
        detail[k] = read(f)
        print(k, len(rows), len(jobs), sum("lo" in x for x in detail[k].values()), flush=True)
        for u in {u for x in detail[k].values() for u in x["keys"]}:
            p = locate20(u)
            pins[u] = hashfile(p) if p.is_file() and p.stat().st_size else None
    write(D24 / "native", dict(pins=pins, lots=detail, bounds=bounds))


if __name__ == "__main__":
    native()
