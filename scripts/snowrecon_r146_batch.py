"""Batch the CR-B votes, replay the selected track on the reference grid."""

import ctypes, subprocess
import snowrecon_r146 as n
from snowrecon_r146 import *
from scipy.spatial import cKDTree
from scipy.ndimage import map_coordinates

crb = belt.crb


@lru_cache(None)
def library():
    fn = ctypes.CDLL(str(T / "drops.so")).drops
    ptr = ctypes.c_void_p
    fn.argtypes = [ctypes.c_int, ctypes.c_int, ptr, ptr, ptr, ctypes.c_int, ptr]
    fn.restype = None
    return fn


def batched(g, src, points):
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
    for step in (2, 3, 4, 5):
        for off in lidar.OFFSETS:
            grid, tf, _ = lidar.resample(g, *src[:2], step, off)
            u, v = ~tf * tuple(np.vstack((xy, bases)).T)
            h = map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
            if not np.isfinite(h).all():
                return None
            z = np.full(bits.shape, np.nan)
            z[a, b] = h[: len(xy)]
            nodes = idx[np.argsort(-h[: len(xy)])]
            drop = np.zeros_like(z)
            library()(
                z.size,
                z.shape[1],
                z.ctypes.data,
                bits.ctypes.data,
                nodes.ctypes.data,
                len(idx),
                drop.ctypes.data,
            )
            rise = h[near] - h[len(xy) + dest]
            ok = (rise >= 0) & (
                (rise < dist * math.tan(math.radians(35))) | ((dist == 0) & (rise == 0))
            )
            vals = np.zeros(len(bases))
            np.maximum.at(vals, dest[ok], drop.ravel()[idx[near[ok]]])
            estimates.append(vals)
            if len(estimates) == 5:
                ref = (grid, tf)
    vals = np.array(estimates).T
    med = np.median(vals, axis=1)
    p25 = np.percentile(vals, 25, axis=1)
    votes = (vals > 0).sum(axis=1)
    select = sorted(
        range(len(points)),
        key=lambda i: (-min(med[i] - 150, p25[i] - 135), -med[i], -votes[i], i),
    )[0]
    mask = dest == select
    track = crb.search((bits, xy, a, b, near[mask], dist[mask]), bases[select], *ref)
    assert track["m"] == vals[select, 4]
    for k in ("path", "runout"):
        track[k] = [[*core.transformer(32654, 4326)(x, y), h] for x, y, h in track[k]]
    return vals, select, grade(track)


def run_one(j):
    f = T / f"votes-{j}"
    if f.exists():
        return read(f)["best"]
    lines = read(T / f"lift-{j}")["lines"]
    pts = {}
    for i, l in enumerate(lines):
        pts.setdefault(tuple(l["line"][0]), i)
    g = geom(j)
    result = batched(g, raw(lidar.tile_bounds(g, 17)), list(pts))
    if result is None:
        dump(f, dict(best=None, why="resampling void"))
        return
    vals, sel, slope = result
    scores = np.column_stack(
        (
            np.median(vals, axis=1),
            np.percentile(vals, 25, axis=1),
            (vals > 0).sum(axis=1),
        )
    )
    best = float(scores[:, 0].max())
    dump(
        f,
        dict(
            best=best,
            indices=list(pts.values()),
            scores=scores.tolist(),
            selected=sel,
            grade=slope,
        ),
    )
    return best


def setup():
    init()
    n.rows += read(T / "extra")


def compile_solver():
    belt.guard()
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-shared",
            "-fPIC",
            str(Path(__file__).with_name("snowrecon_r146.cpp")),
            "-o",
            str(T / "drops.so"),
        ],
        check=True,
    )


def sweep():
    compile_solver()
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(6, initializer=setup) as pool:
        for prefix, count, offset in [("batch", 44846, 0), ("add", 3095, 44846)]:
            for first in range(0, count, 256):
                f = T / f"{prefix}-{first}"
                belt.guard()
                jobs = [
                    offset + first + i for i, x in enumerate(read(f)) if x[0] == "fit"
                ]
                for j, best in zip(jobs, pool.map(run_one, jobs)):
                    print(j, best, flush=True)


if __name__ == "__main__":
    sweep()
