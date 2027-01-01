"""Run 150 sensitivity on the Run 143 D8 catchment."""

from snowrecon_hok_b71_r5_snow import *


def profile(line, z, tf):
    chain = np.linspace(0, line.length, math.ceil(line.length / 3) + 1)
    xy = sh.get_coordinates(sh.line_interpolate_point(line, chain))
    i, j = ~tf * tuple(xy.T)
    h = map_coordinates(z, [j - 0.5, i - 0.5], order=1)
    angle = np.degrees(np.arctan2(np.diff(h), np.diff(chain)))
    return dict(
        m=line.length,
        spacing=float(chain[1]),
        elevations=[float(v) if np.isfinite(v) else None for v in h],
        missing=int((~np.isfinite(h)).sum()),
        maxDegrees=float(np.nanmax(abs(angle))),
    )


def exposure(line, z, tf, slope, dest, rev):
    target = rasterize([line], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
    original, cells, trace = a4.upstream(target, z, slope, dest, rev)

    def xy(nodes):
        if not len(nodes):
            return []
        r, c = np.unravel_index(nodes, z.shape)
        return (
            sh.get_coordinates(geo(sh.points(*(tf * (c + 0.5, r + 0.5))))).tolist() if len(nodes) else []
        )

    ll = xy(cells)
    classes, pin = cover(ll)
    trees = classes == 10
    # Follow the exact A4 D8 pointers to the first touched target cell.
    hits = []
    for j, i in enumerate(cells):
        n = i
        length = 0.0
        while not target.flat[n]:
            nxt = dest[n]
            assert nxt >= 0
            length += 3 if abs(nxt - n) in (1, z.shape[1]) else 3 * math.sqrt(2)
            n = nxt
        if length and z.flat[i] - z.flat[n] >= math.tan(math.radians(20)) * length:
            hits.append((j, n, length))
    assert len(hits) == len(original["lengths"])

    def summary(keep):
        active = [t for j, t, m in hits if keep[j]]
        r, c = np.unravel_index(np.array(sorted(set(active)), dtype=int), z.shape)
        x, y = tf * (c, r)
        geom = sh.union_all(sh.box(x, y - 3, x + 3, y))
        v = slope.ravel()[cells[keep]]
        return dict(
            releaseM2=len(v) * 9,
            maxSlope=float(v.max()) if len(v) else None,
            reachingCells=len(active),
            reachedM=line.intersection(geom).length,
            targets=xy(sorted(set(active))),
        )

    raw = summary(np.ones(len(cells), bool))
    assert raw["releaseM2"] == original["release_m2"] and raw["maxSlope"] == original["max_slope"]
    return dict(
        raw=raw,
        forestPin=pin,
        open=summary(~trees),
        trees=int(trees.sum()),
        longest=xy(trace),
        edge=original["edge"],
        void=original["void_contact"],
        catchment=original["catchment_m2"],
        onRoute=original["on_route_m2"],
    )


def execute():
    start5()
    for x in read(T / "routed")[:3]:
        destfile = T / ("haz-" + x["id"])
        if destfile.exists():
            continue
        h.pins2.clear()
        g = shape5(x)
        src = source(g, x["keys"])
        stats = []
        for step in (2, 3, 4, 5):
            for off in m.lidar.OFFSETS:
                z, tf, inside = r3.masked(g, *src[:2], step, off)
                slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
                steep = inside & (slope > 35)
                longest, _ = terrain.steep_runs(z, steep, step)
                stats.append(
                    dict(
                        longest=longest,
                        share=int(steep.sum()) / int(inside.sum()),
                        missing=int((inside & ~np.isfinite(slope)).sum()),
                    )
                )
        z, tf, inside = r3.masked(g, *src[:2], 3)
        z[~inside] = np.nan
        cat = route(z, tf, *x["lift"]["line"])
        print(x["id"][:8], cat["feasible"], flush=True)
        assert cat["feasible"]
        paths = paths5(x)
        paths["cat"] = local(sh.LineString(cat["path"]))
        cat["outside"] = paths["cat"].difference(local(g)).length
        for radius in (500, 1000, 1600, 2200):
            window0 = box5(x, radius)
            keys = tilekeys(window0)
            fetch5(keys)
            assert acquire(keys, False)
            raw = source(window0, keys)
            z, tf, _ = r3.masked(window0, *raw[:2], 3)
            del raw
            old.batch.raw.cache_clear()
            slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
            dest, rev = a4.flow(z)
            segments = {}
            _, sustained = terrain.steep_runs(z, slope > 35, 3)
            for k, line in paths.items():
                metrics = exposure(line, z, tf, slope, dest, rev)
                hit = rasterize([line], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
                metrics.update(
                    sustained=int((sustained & hit).sum()), missing=int((hit & ~np.isfinite(z)).sum())
                )
                if k != "base":
                    metrics["profile"] = profile(line, z, tf)
                segments[k] = metrics
                print(k, metrics["edge"], metrics["void"], metrics["raw"]["reachedM"], flush=True)
            del z, rev, dest, slope
            if not any(r["edge"] for r in segments.values()):
                break
        dump(destfile, dict(cat=cat, stats=stats, radius=radius, segments=segments, pins=h.pins2))


if __name__ == "__main__":
    execute()
