"""Use only native elevations. Missing samples cannot contribute to a lift or vote."""

from snowrecon_r148 import *
from rasterio.features import geometry_mask
from scipy.ndimage import map_coordinates


def init148():
    global parts
    prev.setup()
    lots = read(CENSUS)["lots"]
    parts = [
        prev.pp.get(i) for i in sorted(i for i, x in lots.items() if not x["stop"])
    ]


def extrema(i):
    p = parts[i]
    g = geo(project(p).buffer(18))
    a, tf, _, _, _, mask, void = lidar.surface(g, masks=True)
    inside = geometry_mask(
        [core.to_metres(p, 3857)], a.shape, tf, invert=True, all_touched=True
    )
    z = a[mask & np.isfinite(a)]
    return [
        float(z.min()) if len(z) else None,
        float(z.max()) if len(z) else None,
        int((inside & ~np.isfinite(a)).sum()),
        int(void.sum()),
        *project(p).bounds,
    ]


def inventory():
    belt.guard()
    q = np.load(T / "stage.npz")["q"]
    idx = sorted(set(map(int, q[np.load(T / "status.npy") == 0].flat)) - {-1})
    with ProcessPoolExecutor(4, initializer=init148) as pool:
        stats = dict(zip(idx, pool.map(extrema, idx, chunksize=12)))
    dump(T / "extrema", stats)
    select()


def select():
    t = np.load(T / "stage.npz")
    q = t["q"]
    stage = np.load(T / "status.npy")
    z = np.full(
        (len([x for x in read(CENSUS)["lots"].values() if not x["stop"]]) + 1, 8),
        [np.inf, -np.inf, 0, 0, np.inf, np.inf, -np.inf, -np.inf],
    )
    for i, x in read(T / "extrema").items():
        if x[0] is not None:
            z[int(i)] = x
        else:
            z[int(i), 2:] = x[2:]
    span = z[q, 1].max(1) - z[q, 0].min(1)
    length = np.linalg.norm(
        np.maximum(0, z[q, 6:].max(1) - z[q, 4:6].min(1) - 20), axis=1
    )
    code = np.where(stage == 1, 1, np.where(length < 300, 2, np.where(span < 80, 3, 4)))
    order = t["order"]
    jobs = order[code[order] == 4]
    print(
        collections.Counter(code),
        np.max(span[stage == 0]),
        (span[stage == 0] >= 145).sum(),
        flush=True,
    )
    np.savez(T / "plan", jobs=jobs, code=code, length=length, span=span)


resample0 = lidar.resample


def masked(g, a, tf, step, off=(0, 0)):
    z, dst, inside = resample0(g, a, tf, step, off)
    missing = resample0(g, (~np.isfinite(a)).astype(float), tf, step, off)[0]
    z[missing > 0] = np.nan
    return z, dst, inside


def solve(job):
    j, group = job
    f = T / f"fit148-{j}"
    if f.exists():
        return read(f)
    g = sh.union_all([parts[i] for i in group])
    src = raw(lidar.tile_bounds(g, 17))
    with patch.object(lidar, "resample", masked), patch.object(free, "CAP", 1000):
        result = fit(g, src)
    result = json.loads(json.dumps(result).replace("NaN", "null"))
    dump(f, result)
    return result


def run():
    belt.guard()
    q = np.load(T / "stage.npz")["q"]
    jobs = [(int(j), q[j][q[j] >= 0]) for j in np.load(T / "plan.npz")["jobs"]]
    with ProcessPoolExecutor(4, initializer=init148) as pool:
        results = {j: x for (j, _), x in zip(jobs, pool.map(solve, jobs, chunksize=4))}
    dump(T / "fits148", results)
    print(
        collections.Counter(
            x.get("reason", x.get("pending", "lift")) for x in results.values()
        )
    )


from snowrecon_r146_batch import cKDTree, crb, library


def contacts148(g, src, line, tracks):
    a, tf = src[:2]

    def count(locals):
        if not locals:
            return None
        gs = [core.to_metres(geo(z), 3857) for z in locals]
        mask = geometry_mask(gs, a.shape, tf, invert=True, all_touched=True)
        return int((mask & ~np.isfinite(a)).sum())

    lift = project(sh.LineString(line["line"]))
    base = sh.Point(lift.coords[0])
    return dict(
        base=count([base]),
        line=count([lift]),
        corridor=count([lift.buffer(10)]),
        reference=count(tracks[4:5] if tracks[4] is not None else []),
        votes=count([x for x in tracks if x is not None]),
    )


def vote(j, group, result):
    g = sh.union_all([parts[i] for i in group if i >= 0])
    src = raw(lidar.tile_bounds(g, 17))
    lines = result["lines"]
    pts = {}
    for i, l in enumerate(lines):
        pts.setdefault(tuple(l["line"][0]), i)
    points = list(pts)
    local = core.to_metres(g, 32654)
    if not local.is_valid:
        local = sh.union_all([p for p in sh.get_parts(sh.make_valid(local)) if p.area])
    bits, xy, a, b, *_ = crb.prepare(local, local.bounds[:2])
    bases = np.column_stack(core.transformer(4326, 32654)(*np.array(points).T))
    assert sh.covers(local, sh.points(bases)).all()
    nearby = cKDTree(xy).query_ball_point(bases, 10)
    dest = np.repeat(np.arange(len(bases)), [len(v) for v in nearby])
    near = np.array([i for v in nearby for i in v], int)
    dist = np.linalg.norm(xy[near] - bases[dest], axis=1)
    good = (dist <= 10) & sh.covers(
        local, sh.linestrings(np.stack([xy[near], bases[dest]], axis=1))
    )
    near, dest, dist = near[good], dest[good], dist[good]
    idx = (a * bits.shape[1] + b).astype("int32")
    estimates = []
    grids = []
    for step in (2, 3, 4, 5):
        for off in lidar.OFFSETS:
            grid, tf, _ = masked(g, *src[:2], step, off)
            u, v = ~tf * tuple(np.vstack((xy, bases)).T)
            h = map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            finite = np.isfinite(h[: len(xy)])
            grids.append((grid, tf, finite, np.isfinite(h[len(xy) :])))
            # Same CR-B edges. NaN comparisons cannot propagate a peak.
            z = np.full(bits.shape, np.nan)
            z[a, b] = h[: len(xy)]
            nodes = idx[finite][np.argsort(-h[: len(xy)][finite])]
            drop = np.zeros_like(z)
            library()(
                z.size,
                z.shape[1],
                z.ctypes.data,
                bits.ctypes.data,
                nodes.ctypes.data,
                len(nodes),
                drop.ctypes.data,
            )
            rise = h[near] - h[len(xy) + dest]
            ok = (rise >= 0) & (
                (rise < dist * math.tan(math.radians(35))) | ((dist == 0) & (rise == 0))
            )
            vals = np.zeros(len(bases))
            np.maximum.at(vals, dest[ok], drop.ravel()[idx[near[ok]]])
            estimates.append(vals)
    vals = np.array(estimates).T
    med = np.median(vals, axis=1)
    p25 = np.percentile(vals, 25, axis=1)
    votes = (vals > 0).sum(axis=1)
    sel = min(
        range(len(points)),
        key=lambda i: (-min(med[i] - 150, p25[i] - 135), -med[i], -votes[i], i),
    )
    tracks = []
    for k, (grid, tf, ok, valid) in enumerate(grids):
        tr = None
        if valid[sel] and ok.any():
            use = (dest == sel) & ok[near]
            graph = bits, xy[ok], a[ok], b[ok], (ok.cumsum() - 1)[near[use]], dist[use]
            res = crb.search(graph, bases[sel], grid, tf)
            assert res["m"] == vals[sel, k]
            if res["m"]:
                tr = sh.LineString([p[:2] for p in res["path"] + res["runout"]])
        tracks.append(tr)
    chosen = lines[pts[points[sel]]]
    void = contacts148(g, src, chosen, tracks)
    return dict(
        line=chosen,
        void=void,
        baseUnavailable=sum(int(not x[3][sel]) for x in grids),
        reference=(
            sh.get_coordinates(geo(tracks[4])).tolist() if tracks[4] is not None else []
        ),
        median=float(med[sel]),
        p25=float(p25[sel]),
        votes=int(votes[sel]),
        drops=vals[sel].tolist(),
        best=float(med.max()),
        tested=len(lines),
        stations=len(points),
    )


def returns():
    batch.compile_solver()
    init148()
    q = np.load(T / "stage.npz")["q"]
    out = {}
    for j, x in read(T / "fits148").items():
        if "lines" not in x:
            continue
        f = T / ("return148-" + j)
        if not f.exists():
            dump(f, vote(j, q[int(j)], x))
        out[j] = read(f)
    dump(T / "returns148", out)
    print(
        max(x["best"] for x in out.values()),
        collections.Counter(
            (any(x["void"].values()), x["baseUnavailable"], x["votes"])
            for x in out.values()
        ),
    )


def replay():
    init148()
    batch.compile_solver()
    q = np.load(T / "stage.npz")["q"]
    for j, expected in sorted(
        read(T / "returns148").items(), key=lambda p: -p[1]["best"]
    )[:10]:
        group = q[int(j)]
        g = sh.union_all([parts[i] for i in group if i >= 0])
        src = raw(lidar.tile_bounds(g, 17))
        with patch.object(lidar, "resample", masked), patch.object(free, "CAP", 1000):
            fresh = fit(g, src)
        assert vote(j, group, fresh) == expected
        print(j, expected["best"], flush=True)


if __name__ == "__main__":
    inventory()
    run()
    returns()
    replay()
