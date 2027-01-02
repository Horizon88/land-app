"""Evaluate the native CR-B graph once per footprint, reuse it across bases."""

from snowrecon_r178_native import *
from scipy.ndimage import map_coordinates
from snowrecon_r174_ceiling import key


def verify_track(z, holes, path):
    if len(path) < 2:
        return False
    line = sh.LineString([p[:2] for p in path])
    return bool(z.covers(line) and holes.disjoint(line) and np.isfinite(path).all())


@lru_cache(12)
def window_grids(code):
    # The source rectangle and all four output extents determine every
    # resampled height. Ignore the footprint-specific inside mask.
    z = f.shape(representative[code])
    g, src, holes, sample = f.prev.terrain(z)
    return (
        holes,
        sample,
        {
            (step, tuple(off)): f.prev.native.r3.masked(g, *src[:2], step, off)[:2]
            for step in (2, 3, 4, 5)
            for off in m.lidar.OFFSETS
        },
    )


def vote(j):
    z = f.shape(j)
    holes, sample, grids = window_grids(key(z))
    safe = z.difference(holes)
    sh.prepare(safe)
    trial = trials[j]
    bases = {}
    for line in trial["validLines"]:
        k = line["base"]
        if k not in bases or line["gain"] > bases[k]["gain"]:
            bases[k] = line
    crb = f.prev.crb
    bits, xy, i, col, _, _ = crb.prepare(
        safe, np.array(next(iter(bases.values()))["line"][0])
    )
    out = {}
    connectors = {}
    for k, line in bases.items():
        pt = np.array(line["line"][0])
        assert safe.covers(sh.Point(pt))
        distance = np.linalg.norm(xy - pt, axis=1)
        near = np.where(distance <= 10)[0]
        near = np.array(
            [n for n in near if safe.covers(sh.LineString([xy[n], pt]))], int
        )
        connectors[k] = (pt, near, distance[near])
        point = list(geo(sh.Point(pt)).coords[0])
        snow = m.snow(
            point,
            float(sample(pt[None, :])[0]),
            "Shiribeshi" if point[0] <= 141.6 else "Kamikawa",
            values,
        )
        out[k] = dict(line=line, snow=snow, drops=[], excluded=[], roles=roles(j, line))
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            grid, tf = grids[step, tuple(off)]
            u, v = ~tf * tuple(xy.T)
            keep = np.isfinite(
                map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            )
            graph = bits, xy[keep], i[keep], col[keep]
            ids = np.cumsum(keep) - 1
            for k, (pt, near, dist) in connectors.items():
                good = keep[near]
                gr = (*graph, ids[near[good]], dist[good])
                r = crb.search(gr, pt, grid, tf)
                row = out[k]
                row["excluded"].append(int((~keep).sum()))
                path = r["path"] + r["runout"][1:] if r and r["m"] else []
                if path and not verify_track(z, holes, path):
                    r = None
                row["drops"].append(r["m"] if r else None)
                if r and path:
                    for a, idx in enumerate(f.members(j)):
                        if sh.LineString(path).intersection(b.p[idx]).length:
                            row["roles"][a] = "route"
    for x in out.values():
        drops = x["drops"]
        x["votes"] = sum(bool(d) for d in drops)
        if None in drops or x["votes"] < 12:
            x["status"] = "void on return"
        else:
            x["p25"], x["median"] = map(float, np.percentile(drops, [25, 50]))
            x["misses"] = [
                v
                for v in [80 - x["line"]["gain"], 150 - x["median"], 135 - x["p25"]]
                if v > 0
            ]
            x["status"] = (
                "vertical"
                if len(x["misses"]) > 1 or max(x["misses"], default=0) > 5
                else "snow hold" if not x["snow"]["strict"] else "check dossier"
            )
    save("vote" + str(j), out)
    return (
        j,
        Counter(v["status"] for v in out.values()),
        max((v.get("median", 0) for v in out.values()), default=0),
    )


def main(*bands):
    global trials, values, representative
    guard()
    p = setup178()
    d = masks()
    values = m.depths(set(b.depths))
    f.prev.crb.solver()
    for band in bands:
        trials = {
            j: t.get("outside", t)
            for path in T.glob(f"lift{band}_*")
            for j, t in load(path.name).items()
            if t.get("outside", t)["validLines"]
        }
        todo = [
            j
            for j in ranked(p, d, band)
            if j in trials and not (T / f"vote{j}").exists()
        ]
        representative = {key(f.shape(j)): j for j in todo}
        print(band, len(todo), len(representative), flush=True)
        with mp.get_context("fork").Pool(6) as pool:
            for row in pool.imap(vote, todo):
                print(*row, flush=True)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
