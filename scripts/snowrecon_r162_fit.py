"""Run 140 lattice and native profile checks restricted to confirmed road bases."""

from snowrecon_r162 import *
from snowrecon_r160_fit import lift, point


def raster(z):
    g = geo(z)
    src = m.lidar.surface(g)
    grid, tf, inside = native.r3.masked(g, *src[:2], 3)
    return grid, tf, src[2], src[3]


def heights(grid, tf, xy):
    u, v = ~tf * (xy[..., 0], xy[..., 1])
    return map_coordinates(grid, [v - 0.5, u - 0.5], order=1, cval=np.nan)


def grids():
    for k, b, arr in trial_blocks():
        z = sh.union_all(arr)
        key = k.replace("/", "-")
        grid, tf, ratio, span = raster(z)
        save("grid" + key, (grid, tf))
        print(k[:14], ratio, span, grid.shape, flush=True)
        if k.isdigit() and len(b) <= 400:
            continue
        inner = z.buffer(-10)
        pts = lift.lattice(inner)
        tree, refs = load("roads")
        p = sh.points(pts)
        nearest = tree.nearest(p)
        ds = sh.distance(p, tree.geometries[nearest])
        h = lambda xy: heights(grid, tf, xy)
        _, diag = lift.search(z, h, np.array(z.centroid.coords[0]), diagnose="pairs")
        rows = [x for x in diag["pairs"] if ds[x[0]] <= 1000]
        print(k[:14], len(rows), Counter(x[-1] for x in rows), flush=True)
        save("pairs" + key, (rows, pts, ds))


def profile_job(job):
    key, g, h = job
    z = sh.union_all(shapes_by_key[key][list(g)])
    p = T / ("fit-" + key + "-" + "-".join(map(str, g)))
    if p.exists():
        return
    if z.buffer(-10).is_empty:
        y = dict(status="empty inset", area=z.area, inset=0)
    else:
        y = test(z, dict(bound=h), roads, refs)
        if (
            y["status"] == "gain"
            and y["margin"] <= 5
            or 140 <= h < 145
            or y["status"] == "return"
        ):
            if "point" in y:
                y = detail(z, roads, refs)
            y["near"] = True
        y["area"] = z.area
    y["group"] = g
    y["bound"] = h
    write(p, y)


def profiles():
    import multiprocessing

    global shapes_by_key, roads, refs
    roads, refs = load("roads")
    shapes_by_key = {}
    jobs = []
    for k, b, arr in trial_blocks():
        if len(b) > 400:
            continue
        key = k.replace("/", "-")
        shapes_by_key[key] = arr
        sub = read(T / ("sub" + key))
        jobs.extend((key, g, h) for g, h in sub["todo"])
    with multiprocessing.get_context("fork").Pool(4) as pool:
        for i, _ in enumerate(pool.imap_unordered(profile_job, jobs)):
            if i % 50 == 0:
                print(i, len(jobs), flush=True)


def continuation():
    result = {}
    for k, b, arr in trial_blocks():
        if k.isdigit() and len(b) <= 400:
            continue
        key = k.replace("/", "-")
        rows, pts, ds = load("pairs" + key)
        grid, tf = load("grid" + key)
        v = result[k] = dict(
            members=b, counts=Counter(), batches=[], pairs=[], fitting=0
        )
        z = sh.union_all(arr)
        inner = z.buffer(-10)
        sh.prepare(z)
        for i in range(0, len(rows), 200):
            batch = rows[i : i + 200]
            for j, a, end, why in batch:
                assert why in ("clearance", "cross", "pitch")
                length = float(np.linalg.norm(end - a))
                line = sh.LineString([a, end])
                xy = np.linspace(a, end, math.ceil(length / 30) + 1)
                side = (end - a)[::-1] * [-1, 1] * 10 / length
                h = heights(grid, tf, xy)
                pitch = np.degrees(np.arctan(np.diff(h) * (len(h) - 1) / length))
                cross = np.degrees(
                    np.arctan(
                        abs(heights(grid, tf, xy + side) - heights(grid, tf, xy - side))
                        / 20
                    )
                )
                if why == "clearance":
                    actual = z.boundary.distance(line) if z.covers(line) else 0
                    limit = 10
                elif why == "pitch":
                    actual, limit = (
                        (pitch.max(), 30)
                        if pitch.max() - 30 > -pitch.min()
                        else (pitch.min(), 0)
                    )
                else:
                    actual, limit = cross.max(), 8
                v["pairs"].append(
                    [
                        int(j),
                        float(end[0]),
                        float(end[1]),
                        why,
                        float(actual),
                        limit,
                        float(ds[j]),
                    ]
                )
                v["counts"][why] += 1
            v["batches"].append(len(batch))
        v["bases"] = {str(int(j)): pts[j].tolist() for j, *_ in rows}
        v["status"] = "exhausted finite pairs · no fitting line for minimal cover"
        v["fields"] = [
            "base index",
            "top E",
            "top N (EPSG 32654)",
            "limit missed",
            "measurement",
            "limit",
            "road m",
        ]
        v["missingEndpoints"] = int((~np.isfinite(heights(grid, tf, pts))).sum())
        print(k[:14], len(rows), v["missingEndpoints"], flush=True)
    write(T / "continued", result)


def atlas():
    d = read(T / "proven")
    gs = load("permitted")
    graph = load("graph")
    codes = load("codes")
    cells, depths = load("climate")
    tree, refs = load("roads")
    snow = local(
        sh.union_all([v for k, v in cells.items() if (depths.get(k) or 0) >= 159.41])
    )
    atlas = {}
    towns = read(inp.R159)["towns"]
    rows = {}
    for k, x in d["rows"].items():
        if not k.isdigit():
            continue
        parts = defaultdict(list)
        for i in graph["blocks"][int(k)]:
            parts[codes[i]].append(gs[i])
        for code, p in parts.items():
            z = sh.union_all(p).intersection(snow)
            tag = code + "/" + str(x["band"])
            u = atlas.setdefault(
                tag, dict(name=towns[code]["name"], inside=[], outside=[], unproven=[])
            )
            h = x["bound"]
            if x["missing"]:
                u["unproven"].append([k, h, z.area / 10000])
                continue
            seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
            near = (
                z.intersection(sh.union_all(sh.buffer(seg, 1000, quad_segs=64)))
                if len(seg)
                else sh.Polygon()
            )
            u["inside"].append([k, h, near.area / 10000])
            u["outside"].append([k, h, z.difference(near).area / 10000])
    for v in atlas.values():
        v["ha"] = {
            k: sum(x[2] for x in v[k]) for k in ("inside", "outside", "unproven")
        }
    print(
        {
            k: sum(v["ha"][k] for v in atlas.values())
            for k in ("inside", "outside", "unproven")
        },
        flush=True,
    )
    write(T / "atlas", atlas)
