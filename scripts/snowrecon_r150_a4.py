"""Native A4 and a separate sensitivity excluding WorldCover class 10 releases."""

from snowrecon_r150 import *
import snowrecon_r144_melt as melt
from scipy.ndimage import map_coordinates


def lines(d):
    routes = read(T / "routes")["routes"]
    cats = read(T / "cat")
    out = {}
    for k, x in d["choices"].items():
        end = d["choices"]["c"]["paths"]["approach"][-1]
        road = routes[k]["gate"]["line"]
        out[k] = {n: l for n, l in paths(x).items() if n not in ("approach", "road")}
        out[k].update(
            cat=project(sh.LineString(cats[k]["path"])),
            access=project(sh.LineString([x["point"], *road, end])),
        )
    return out


def cover(ll):
    pin = read(inp.R144)["snow"]["cover"][0]
    asset = {
        "href": pin["url"],
        "header": 262144,
        "proj:transform": [1 / 12000, 0, 138, 0, -1 / 12000, 45],
        "raster:bands": [{}],
    }
    assert (
        hashlib.sha256(
            b"".join(
                melt.window(asset, start, size, False) for start, size in pin["ranges"]
            )
        ).hexdigest()
        == pin["sha256"]
    )
    if not len(ll):
        return np.array([])
    with patch.object(melt.Image, "MAX_IMAGE_PIXELS", 1400000000):
        z, used = melt.pixels(asset, np.array(ll), False)
    assert all(v in pin["ranges"] for v in used["ranges"])
    return z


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
    target = rasterize(
        [line], out_shape=z.shape, transform=tf, all_touched=True
    ).astype(bool)
    original, cells, trace = old.u.upstream(target, z, slope, dest, rev)

    def xy(nodes):
        if not len(nodes):
            return []
        r, c = np.unravel_index(nodes, z.shape)
        return (
            sh.get_coordinates(geo(sh.points(*(tf * (c + 0.5, r + 0.5))))).tolist()
            if len(nodes)
            else []
        )

    ll = xy(cells)
    trees = cover(ll) == 10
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
    assert (
        raw["releaseM2"] == original["release_m2"]
        and raw["maxSlope"] == original["max_slope"]
    )
    return dict(
        raw=raw,
        open=summary(~trees),
        trees=int(trees.sum()),
        cells=ll,
        longest=xy(trace),
        edge=original["edge"],
        void=original["void_contact"],
        catchment=original["catchment_m2"],
        onRoute=original["on_route_m2"],
    )


def measure(choices=None):
    belt.guard()
    d = data()
    if choices is None:
        group = lines(d)
    else:
        # Native replay can start from the published geometry alone.
        group = {}
        for k, row in choices.items():
            road = row["access"]
            group[k] = paths(row)
            group[k].update(
                cat=project(sh.LineString(row["cat"]["path"])),
                access=project(
                    sh.LineString([row["point"], *road["line"], road["target"]])
                ),
            )
    lidar.load = loader
    pins = {}
    for rad in (500, 1000, 1600, 2200):
        area = geo(
            sh.union_all([v for g in group.values() for v in g.values()])
            .buffer(rad)
            .envelope
        )
        keys = sorted(r.keys(area, 17))
        with belt.ThreadPoolExecutor(2) as pool:
            list(pool.map(acquire149, keys))
        pins.update({"/".join(map(str, k)): digest(file149(k)) for k in keys})
        src = lidar.surface(area)
        z, tf, _ = lidar.resample(area, *src[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        dest, rev = old.u.flow(z)
        _, sustained = lidar.terrain.steep_runs(z, slope > 35, 3)
        out = {}
        for k, paths0 in group.items():
            out[k] = {}
            for n, l in paths0.items():
                a = exposure(l, z, tf, slope, dest, rev)
                hit = rasterize(
                    [l], out_shape=z.shape, transform=tf, all_touched=True
                ).astype(bool)
                a.update(
                    steep=int((hit & (slope > 35)).sum()),
                    sustained=int((hit & sustained).sum()),
                    missing=int((hit & ~np.isfinite(z)).sum()),
                )
                if n == "access":
                    a["grade"] = profile(l, z, tf)
                out[k][n] = a
                print(
                    k,
                    n,
                    a["raw"]["reachedM"],
                    a["open"]["reachedM"],
                    a["sustained"],
                    a["void"],
                    flush=True,
                )
        if not any(x["edge"] for a in out.values() for x in a.values()):
            break
    return dict(
        buffer=rad,
        pins=pins,
        surface=src[4],
        coverage=src[2],
        exposure=out,
        forest=read(inp.R144)["snow"]["cover"][0],
    )


if __name__ == "__main__":
    dump(T / "a4", measure())
