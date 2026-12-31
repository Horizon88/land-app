"""Private footprint and route replay adapted from rank_nw at 4d88e223."""

from windows import *
import numpy as np
import snowrecon_us_gates as us
import sys


def private(w, geo, z, t):
    fwd, inv, _ = n.w.projector(next(iter(geo.values())).centroid.x)
    entries = w
    forest = sh.union_all(
        [transform(fwd, sh.geometry.shape(x["geom"])) for x in entries if x["forest"]]
    )
    public = sh.union_all([sh.geometry.shape(x["geom"]) for x in entries])
    clipped = {}
    info = {}
    for k, p in geo.items():
        full = transform(fwd, p)
        cut = transform(fwd, p.intersection(public))
        overlap = n.ob.overlap(full, cut)
        clipped[k] = p.difference(public)
        q = transform(fwd, clipped[k])
        high = None
        if not forest.is_empty and q.distance(forest) <= 5:
            band = a.geometry_mask(
                [q.intersection(forest.buffer(5.05))], z.shape, t, invert=True
            )
            ix = np.flatnonzero(band & np.isfinite(z))
            for j in ix[np.argsort(-z.flat[ix], kind="stable")]:
                y, x = divmod(int(j), z.shape[1])
                pt = sh.Point(t * (x + 0.5, y + 0.5))
                if q.covers(pt) and pt.distance(forest) <= 5:
                    lon, lat = inv(pt.x, pt.y)
                    high = dict(
                        lot=k,
                        lon=lon,
                        lat=lat,
                        elevation_m=float(z.flat[j]),
                        distance_m=pt.distance(forest),
                    )
                    break
        info[k] = dict(
            public_m2=cut.area,
            depth_m=overlap["max_depth_m"] if overlap else 0,
            forest_m=(
                q.distance(forest) if not forest.is_empty and not q.is_empty else None
            ),
            high=high,
        )
    return clipped, info


def snow(g):
    from unittest.mock import patch

    def cached(name, url):
        return (us.sl.CACHE / name).read_text()

    with patch.object(us.sl, "fetch", cached):
        fit = us.floor(g.centroid.y, g.centroid.x)
    return dict(
        floor_m=fit["floor_m"],
        n=fit["n"],
        r2=fit["r2"],
        stations=[x["id"] for x in fit["stations"]],
    )


def measure(w, key, g, z, t, roads):
    job = n.row(key, g)
    epsg, p, inv = a.route.project(job)
    fwd = n.w.projector(g.centroid.x)[0]
    need = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    miss = int((need & ~np.isfinite(z)).sum())
    fit = snow(g)
    r = dict(required=int(need.sum()), missing=miss, fit=fit, road_m=p.distance(roads))
    if miss:
        return dict(r, status="pending_lidar")
    small = np.empty((z.shape[0] // 3, z.shape[1] // 3), dtype="float32")
    t3 = t * a.Affine.scale(3)
    e.reproject(
        z,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=e.Resampling.bilinear,
    )
    z3 = small.astype(float)
    mask = a.geometry_mask([p], z3.shape, t3, invert=True)
    slope = e.slope(z3, 3)
    run, sustained = a.route.terrain.steep_runs(z3, mask & (slope > 35), 3)
    # The shared descent maximises drop. Without a fit, report only terrain and routes.
    edges = a.route.links(z3, mask, p, t3)
    line = a.route.descent(
        edges, z3, slope, fit["floor_m"] if fit["floor_m"] is not None else -np.inf
    )
    top = int(np.where(mask, z3, -np.inf).argmax())
    low = int(np.where(mask, z3, np.inf).argmin())
    base = line[-1] if line else low
    routes = {}
    for name, indices in [
        ("return", line),
        ("cat", a.route.ascent(edges, z3, base, top, 25)),
        ("tracked", a.route.ascent(edges, z3, base, top, 15)),
    ]:
        detail = a.route.describe(indices, z3, t3, p, inv)
        if detail:
            detail.pop("grade_deg", None)
        routes[name] = dict(clear=n.clear(detail, sustained, t3, p, fwd), line=detail)
    ret = routes["return"]["line"]
    drop = ret["vertical_m"] if ret else 0.0
    exp = (
        e.measure("block", dict(job, line=ret["polyline"]), w)
        if ret
        else dict(reason="no return")
    )
    r.update(
        routes=routes,
        return_m=drop,
        margin_m=drop - 150,
        relief_m=float(z3.flat[top] - z3.flat[low]),
        steep_pct=float(100 * (slope[mask] > 35).mean()),
        steep_max_run_m=run,
        exposure=exp,
    )
    if fit["floor_m"] is None:
        return dict(r, status="pending_floor")
    raw = a.analyse(
        dict(job, rule="R0", road_m=r["road_m"], floor_m=fit["floor_m"]), (z3, t3)
    )
    assert raw["return_m"] == drop
    decision, short = n.ob.classify(
        raw, routes["cat"]["clear"], routes["return"]["clear"]
    )
    return dict(
        r,
        status="measured",
        assessment=decision,
        shortfall=short,
        gates=raw["gates"],
        days=raw["days"],
        vertical_m=raw["vertical_m"],
    )


def calc(rank):
    r, g = inputs(rank)
    root = n.key(r["parents"])
    pid = str(rank)
    folder = WORK / pid
    folder.mkdir(exist_ok=True)
    for ext in ["info", "npy"]:
        f = folder / ("block." + ext)
        if not f.exists():
            f.symlink_to((WORK / (pid + "." + ext)).resolve())
    meta = read(folder / "block.info")
    z = np.load(folder / "block.npy", mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    t = a.Affine(1, 0, x, 0, -1, Y)
    entries = read(WORK / (pid + ".pad"))
    if rank in (25, 29, 30):
        entries += read(WORK / (pid + ".state"))
    if rank == 21:
        entries += read(WORK / "21.idl") + [
            v for v in read(WORK / "21.sma") if v["agency"] in ("BLM", "USFS", "ST")
        ]
    geo, info = private(entries, g, z, t)
    p = sh.union_all(list(g.values()))
    roads = n.roads(p, p.centroid.x)
    for k, v in info.items():
        v["road_m"] = (
            transform(n.w.projector(p.centroid.x)[0], geo[k]).distance(roads)
            if not geo[k].is_empty
            else None
        )
    graph = {i: set() for i in g}
    for i, j in itertools.combinations(g, 2):
        if (
            r["ledger"][i]["block"] == r["ledger"][j]["block"]
            and connection([i, j], g)["connected"]
        ):
            graph[i].add(j)
            graph[j].add(i)
    groups = sorted(
        {n.key(q) for q in n.ob.groups(graph) if set(q) & set(r["parents"])},
        key=lambda k: (k.count("+"), k),
    )
    prior = read(n.OUT / "layouts.json")
    retry = {
        v["lots"]: v["result"]
        for v in read(Path("data/snowrecon_us_block_meagher/retries.json"))
    }
    rows = {}
    for key in dict.fromkeys([root] + groups):
        ids = key.split("+")
        path = folder / (key + ".result")
        old = prior.get(key, {}).get("fits", {}).get("2099.119466321784", {})
        if rank == 25 and (
            old.get("status") == "measured"
            or retry.get(key, {}).get("status") == "measured"
        ):
            result = old if old.get("status") == "measured" else retry[key]
            rows[key] = dict(
                result,
                source=(
                    "neighbour_evidence/layouts"
                    if result is old
                    else "block_meagher/retries"
                ),
                floor_m=2099.119466321784,
            )
            continue
        if any(info[i]["depth_m"] > 5 for i in ids):
            rows[key] = dict(
                status="public overlap over 5 m",
                depth_m=max(info[i]["depth_m"] for i in ids),
            )
            continue
        if len(ids) > 3 and key != root:
            rows[key] = dict(status="reserve", reason="above preferred 1–3 lots")
            continue
        if not path.exists():
            q = sh.union_all([geo[i] for i in ids])
            result = measure(folder, key, q, z, t, roads)
            save(path, result)
        result = read(path)
        rows[key] = result
        print(
            rank,
            key,
            result.get("assessment", result["status"]),
            result.get("return_m"),
            flush=True,
        )
    save(D / f"{rank}.layouts.json", dict(parent=root, details=info, rows=rows))


if __name__ == "__main__":
    for rank in sys.argv[1:]:
        calc(int(rank))
