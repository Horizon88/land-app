"""Native Run 140 and CR-B survey in the published order."""

from snowrecon_r151_bounds import *
from snowrecon_r151_census import OUT
from snowrecon_r151_cells import acquire as fetch_tile
from concurrent.futures import ThreadPoolExecutor


@lru_cache(None)
def locate(k):
    f = r3.location(k)
    for path in [
        f,
        r3.CACHE.parent / "hok-b71-r4" / f.name,
        r3.CACHE.parent / "r149" / f.name,
    ]:
        if path.exists():
            return path
    return CACHE / (k.replace("/", "-") + ".png")


def fetch():
    d = read(OUT)
    keys = list(dict.fromkeys(k for i in d["queue"] for k in d["rows"][i]["keys"]))
    missing = [k for k in keys if not locate(k).exists()]
    print(len(keys), len(missing), flush=True)
    assert len(keys) <= 3000
    with ThreadPoolExecutor(2) as pool:
        for j, f in enumerate(
            pool.map(fetch_tile, [tuple(map(int, k.split("/"))) for k in missing])
        ):
            if j % 50 == 0:
                print(j, f.name, flush=True)


if __name__ == "__main__" and __import__("sys").argv[-1] == "fetch":
    fetch()


# Same footprint masking, batched CR-B and reference semantics as #597 at 0beb1cbc.
def acquire(keys, online=False):
    assert not online
    return all(locate(k).exists() for k in keys)


def source(site, keys):
    assert acquire(keys, False)
    m.load.cache_clear()
    old.batch.raw.cache_clear()
    allowed = set(keys)
    with patch.object(
        old.batch.n,
        "load",
        lambda x, y, z: m.load(x, y, z) if f"{z}/{x}/{y}" in allowed else None,
    ):
        return old.batch.raw(m.lidar.tile_bounds(site, 17))


def fit_block(site, keys):
    src = source(site, keys)
    a, tf = src[:2]
    if not np.isfinite(a).any():
        return dict(pending="no DEM1A", coverage=0)
    inside = r3.geometry_mask(
        [core.to_metres(site, 3857)], a.shape, tf, invert=True, all_touched=True
    )
    valid = np.isfinite(a)
    coverage = int((valid & inside).sum()) / int(inside.sum())
    if not coverage:
        return dict(pending="no DEM1A", coverage=0)
    halo = r3.geometry_mask(
        [core.to_metres(geo(local(site).buffer(18)), 3857)],
        a.shape,
        tf,
        invert=True,
        all_touched=True,
    )
    heights = a[halo]
    span = float(np.ptp(heights)) if np.isfinite(heights).all() else None
    if span is not None and span < 145:
        return dict(
            reason="native relief ceiling",
            actual=span,
            limit=145,
            margin=145 - span,
            coverage=coverage,
        )
    lattice = m.free.lift.lattice

    def prepared(poly):
        sh.prepare(poly)
        return lattice(poly)

    try:
        with patch.object(m.lidar, "resample", r3.masked), patch.object(
            m.free.lift, "lattice", prepared
        ), patch.object(m.free, "CAP", 1000):
            fit = m.fit(site, src)
    except ValueError as e:
        if "All-NaN" not in str(e):
            raise
        fit = dict(pending="void in profile")
    if "lines" not in fit and coverage < 1:
        fit["pending"] = "incomplete DEM1A"
    return dict(fit, coverage=coverage, span=span)


def batched(site, src, points):
    """Run 146 downhill DP with missing nodes excluded. Trace finalists independently."""
    import subprocess
    from scipy.spatial import cKDTree

    if not (T / "drops.so").exists():
        subprocess.run(
            [
                "c++",
                "-O3",
                "-std=c++17",
                "-shared",
                "-fPIC",
                "scripts/snowrecon_r146.cpp",
                "-o",
                str(T / "drops.so"),
            ],
            check=True,
        )
    g = local(site)
    if not g.is_valid:
        g = g.buffer(0)
    bits, xy, a, b, *_ = m.belt.crb.prepare(g, g.bounds[:2])
    bases = np.array(local(sh.points(points)).tolist(), object)
    bases = sh.get_coordinates(bases)
    nearby = cKDTree(xy).query_ball_point(bases, 10)
    dest = np.repeat(np.arange(len(bases)), [len(v) for v in nearby])
    near = np.array([i for v in nearby for i in v], int)
    dist = np.linalg.norm(xy[near] - bases[dest], axis=1)
    good = (dist <= 10) & sh.covers(
        g, sh.linestrings(np.stack([xy[near], bases[dest]], axis=1))
    )
    near, dest, dist = near[good], dest[good], dist[good]
    idx = (a * bits.shape[1] + b).astype("int32")
    estimates = []
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            grid, tf, _ = r3.masked(site, *src[:2], step, off)
            u, v = ~tf * tuple(np.vstack((xy, bases)).T)
            z = map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            elev = np.full(bits.shape, np.nan)
            elev[a, b] = z[: len(xy)]
            keep = np.flatnonzero(np.isfinite(z[: len(xy)]))
            nodes = idx[keep[np.argsort(-z[keep])]]
            drop = np.zeros_like(elev)
            old.batch.library()(
                elev.size,
                elev.shape[1],
                elev.ctypes.data,
                bits.ctypes.data,
                nodes.ctypes.data,
                len(nodes),
                drop.ctypes.data,
            )
            rise = z[near] - z[len(xy) + dest]
            ok = (rise >= 0) & (
                (rise < dist * math.tan(math.radians(35))) | ((dist == 0) & (rise == 0))
            )
            vals = np.zeros(len(bases))
            np.maximum.at(vals, dest[ok], drop.ravel()[idx[near[ok]]])
            estimates.append(vals)
            del elev, drop, grid, u, v, z, keep, nodes
    return np.array(estimates).T


def evaluate(site, keys, fit):
    lines = fit["lines"]
    by = {}
    for j, l in enumerate(lines):
        by.setdefault(tuple(l["line"][0]), []).append(j)
    vals = batched(site, source(site, keys), list(by))
    trials = []
    for indices, drops in zip(by.values(), vals):
        stats = m.lidar.summary(drops.tolist())
        median, p25 = stats["median"], stats["p25"]
        votes = m.free.s.crb_station_votes(stats)
        trials.append(
            dict(
                indices=indices,
                drops=drops.tolist(),
                median=median,
                p25=p25,
                votes=votes,
                status=old.check_return(median, p25, votes),
                margin=min(median - 150, p25 - 135),
            )
        )
    return sorted(
        trials,
        key=lambda t: (t["status"] != "return", t["margin"], t["votes"]),
        reverse=True,
    )


def measure(site, keys):
    def native(k):
        return locate("/".join(map(str, k)))

    m.native = native
    m.lidar.load = m.load
    fit = fit_block(site, keys)
    trials = evaluate(site, keys, fit) if fit.get("lines") else []
    return dict(fit=fit, trials=trials)


def survey(replay=False):
    d = read(OUT)
    gs = load("blocks")
    for i in d["queue"]:
        f = T / f"trial-{i}"
        if f.exists() and not replay:
            continue
        keys = d["rows"][i]["keys"]
        if not acquire(keys):
            break
        print("start", i, flush=True)
        belt.guard()
        out = measure(gs[i], keys)
        if replay:
            assert read(f) == out, i
        else:
            dump(f, out)
        fit = out["fit"]
        print(
            i,
            fit.get("reason", fit.get("pending")),
            fit.get("fit_count"),
            [(x["median"], x["status"]) for x in out["trials"][:1]],
            flush=True,
        )


if __name__ == "__main__" and __import__("sys").argv[-1] in ("survey", "replay"):
    survey(__import__("sys").argv[-1] == "replay")


def traces():
    gs = load("blocks")
    d = read(OUT)
    old.d = {"cells": d["snow"]}
    old.snow_values.cache_clear()
    m.native = lambda k: locate("/".join(map(str, k)))
    out = {}
    for i in d["queue"]:
        f = read(T / f"trial-{i}")
        if not f["trials"]:
            continue
        keys = d["rows"][i]["keys"]
        source(gs[i], keys)
        allowed = set(keys)
        with patch.object(
            old.batch.n,
            "load",
            lambda x, y, z: m.load(x, y, z) if f"{z}/{x}/{y}" in allowed else None,
        ):
            old.batch.raw.cache_clear()
            trials = r3.vote(gs[i], f["fit"])
        for t in trials:
            prior = next(v for v in f["trials"] if t["index"] in v["indices"])
            print(
                i,
                t["median"],
                prior["median"],
                t["status"],
                t["base"]["live"],
                flush=True,
            )
            assert abs(t["median"] - prior["median"]) < 1e-6
        out[i] = trials
        dump(T / "traces", out)
