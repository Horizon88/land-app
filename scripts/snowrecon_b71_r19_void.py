"""Run 165 re-search on each connected island of valid native pixels."""

from snowrecon_b71_r19_queue import *
from rasterio.features import shapes, geometry_mask


def search(q):
    h = q["shape"]
    if not any(locate19(u).stat().st_size for u in q["keys"]):
        return dict(share=0, reason="no DEM1A tiles", parts=[])
    g = geom15(q["k"], q)
    src = v.source(g, q["keys"])
    a, tf = src[:2]
    mask = geometry_mask([core.to_metres(g, 3857)], a.shape, tf, invert=True, all_touched=True)
    bad = ~np.isfinite(a)
    total = int(mask.sum())
    count = int((mask & ~bad).sum())
    record = dict(pixels=total, valid=count, share=count / total, parts=[])
    if not count:
        return dict(record, reason="no valid pixels")
    holes = sh.union_all(
        [sh.geometry.shape(p) for p, val in shapes(bad.astype("uint8"), mask=bad, transform=tf) if val]
    )
    valid = v.local(g).difference(core.to_metres(holes, 32654, 3857).buffer(0.001))
    for j, part in enumerate(sh.get_parts(valid)):
        if not part.area:
            continue
        span = math.dist(part.bounds[:2], part.bounds[2:])
        t = dict(piece=j, area=part.area, span=span)
        record["parts"].append(t)
        if span < 300 or part.area < 6000 + 100 * math.pi:
            t.update(reason="span or corridor area bound")
            continue
        site = v.geo(part)
        with patch.object(v, "source", lambda *args: src):
            d = native(q, site)
        t.update(compact(d), verdict=d["verdict"], shape=v.m.few.c.digest(site))
        if d["verdict"] == "road pending":
            safe = [
                i
                for i, r in enumerate(d["votes"])
                if r["status"] == "road pending"
                and not any(r[k] for k in ("lineVoid", "corridorVoid", "baseVoid"))
                and r["tracks"] == [0] * 16
            ]
            t["safe"] = safe
            write(C / ("route" + t["shape"]), dict(trial=d, geometry=mapping(site)))
            print("candidate", h, j, safe, flush=True)
    return record


def run(q):
    f = C / ("void" + q["shape"])
    if not f.exists():
        data = search(q)
        write(f.with_suffix(".part"), data)
        f.with_suffix(".part").replace(f)
    return len(read(f)["parts"])


if __name__ == "__main__":
    setup19()
    jobs = list(cases("unresolved (void)"))
    write(C / "voidJobs", jobs)
    with mp.get_context("fork").Pool(4) as pool:
        for i, a in enumerate(pool.imap_unordered(run, jobs, chunksize=2)):
            if i % 100 == 0:
                disk()
                print(i, flush=True)
