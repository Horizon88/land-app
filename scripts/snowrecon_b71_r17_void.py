"""Re-search pieces with previously observed route or profile holes. Never fill a cell."""

from snowrecon_b71_r17_roads import *
from rasterio.features import shapes


def void17(q):
    g = geom15(q["k"], q)
    src = v.source(g, q["keys"])
    raw, tf = src[:2]
    bad = ~np.isfinite(raw)
    holes = sh.union_all(
        [sh.geometry.shape(p) for p, val in shapes(bad.astype("uint8"), mask=bad, transform=tf) if val]
    )
    valid = v.local(g).difference(core.to_metres(holes, 32654, 3857).buffer(0.001))
    result = []
    for part in sh.get_parts(valid):
        if not part.area:
            continue
        diag = math.dist(part.bounds[:2], part.bounds[2:])
        if diag < 300 or part.area < 6000 + 100 * math.pi:
            result.append(dict(area=part.area, span=diag))
            continue
        site = v.geo(part)
        # Keep original unfilled native surface. No new downloads or substituted pixels.
        with patch.object(v, "source", lambda *args: src):
            d = native(q, site)
        item = dict(compact(d), verdict=d["verdict"], area=part.area, span=diag)
        if d["verdict"] == "road pending":
            item["trials"] = [
                dict(
                    snow=t["base"],
                    median=t["median"],
                    p25=t["p25"],
                    votes=t["votes"],
                    road=n.road.nearest(t["base"]["point"]),
                )
                for t in d["votes"]
                if t["status"] == "road pending"
                and not (t["corridorVoid"] or t["lineVoid"] or t["baseVoid"] or any(t["tracks"]))
            ]
        result.append(item)
    write(R / ("void" + q["shape"]), result)
    print(q["k"], q["shape"][:8], len(result), flush=True)


if __name__ == "__main__":
    setup17()
    jobs = []
    for k, a in prior()["towns"].items():
        g = prior15()["towns"][k]
        wanted = {
            g["pool"][int(j)][0]
            for j, (_, s, d) in a["pool"].items()
            if s == "unresolved (void)"
            and d["reason"] in ("profile void", "partial coverage or unresolved route")
        }
        if not wanted:
            continue
        for q in read(W / ("cases" + k))["queue"]:
            if q["shape"] in wanted:
                wanted.remove(q["shape"])
                jobs.append(dict(q, k=k))
    assert len(jobs) == 30
    for q in jobs:
        if not (R / ("void" + q["shape"])).exists():
            void17(q)
