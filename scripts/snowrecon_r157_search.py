"""Offline refinement. Build pairs.so with clang++ -O3 -shared in scratch."""

from snowrecon_r157 import *
import snowrecon_r146 as batch
import ctypes, multiprocessing, sys

batch.load = m.load
raw = lru_cache(14)(batch.raw.__wrapped__)
highest = ctypes.CDLL(str(T / "pairs.so")).highest
highest.argtypes = [ctypes.c_void_p, ctypes.c_int] * 2 + [
    ctypes.c_double,
    ctypes.c_void_p,
]
highest.restype = None
frozen = read("scripts/snowrecon_r157_subsets.json")
ranks = {}
for row in prior156["rows"].values():
    for k in row["growth"]:
        if k in scope157["growth"]:
            ranks[k] = min(
                ranks.get(k, (float("inf"),)),
                (
                    prior156["sets"][k]["margin"],
                    int(row["km"] // 10),
                    not row["view"]["clear"],
                    len(scope157["growth"][k]),
                    k,
                ),
            )
assert ranks.keys() == scope157["growth"].keys()
jobs = {k: scope157["growth"][k] for k in sorted(ranks, key=ranks.get)}
for group in frozen["blocks"].values():
    jobs.update(group["sets"])


def grid(bounds, step):
    axes = []
    for a, b in zip(bounds[:2], bounds[2:]):
        n = int((b - a) / step) + 1
        axes.append((a + b) / 2 + (np.arange(n) - (n - 1) / 2) * step)
    return np.stack(np.meshgrid(*axes), axis=-1).reshape(-1, 2)


offsets = grid((-40, -40, 40, 40), 1)


def top(points):
    z = points[:, 2]
    i, j = np.triu_indices(len(points), 1)
    d = np.linalg.norm(points[i, :2] - points[j, :2], axis=1)
    ok = (d >= 300) & (d <= 1200)
    i, j = i[ok], j[ok]
    order = np.argsort(z[i] - z[j])
    return [(i[k], j[k]) for k in order]


def refine(g):
    poly = local(g)
    inner = poly.buffer(-10)
    step = 5 if poly.area <= 300000 else 10
    src = raw(m.lidar.tile_bounds(g, 17))
    inside = r3.geometry_mask(
        [core.to_metres(g, 3857)], src[0].shape, src[1], invert=True, all_touched=True
    )
    voids = int((~np.isfinite(src[0][inside])).sum())
    out = dict(step=step, voids=voids, patches=0, globalPoints=0)
    if inner.is_empty:
        return dict(out, reason="empty inset", area=poly.area)
    sh.prepare(inner)
    height = sampler(g, src)

    def sample(xy):
        xy = xy[sh.intersects_xy(inner, *xy.T)]
        z = height(xy)
        q = np.column_stack([xy, z])
        return np.ascontiguousarray(q[np.argsort(z)[np.isfinite(np.sort(z))]])

    def describe(xy):
        p = profile(poly, height, xy)
        if p.get("unknown"):
            line = sh.LineString(xy)
            return dict(
                length=line.length,
                gain=float(np.diff(height(xy))[0]),
                line=sh.get_coordinates(geo(line)).tolist(),
                clearance=poly.boundary.distance(line),
                cross=None,
                first="void",
            )
        return {k: v for k, v in p.items() if k not in ("sides", "profile")}

    best = None
    span = None
    winner = None
    diameters = [
        (q, float(pdist(sh.get_coordinates(q.convex_hull)).max(initial=0)))
        for q in sh.get_parts(inner)
    ]
    out["diameter"] = max(d for q, d in diameters)
    parts = [q for q, d in diameters if d >= 300]
    connected = None
    for q in parts:
        sh.prepare(q)

    def consider(a, b):
        nonlocal best, span, winner, connected
        if not len(a) or not len(b):
            return
        gain = b[-1, 2] - a[0, 2]
        if gain < 0:
            return
        if span is None or gain > span[0]:
            span = gain, np.array([a[0, :2], b[-1, :2]])
        if best is None or gain > best[0]:
            pair = np.full(2, -1, dtype=np.int32)
            highest(
                a.ctypes.data,
                len(a),
                b.ctypes.data,
                len(b),
                best[0] if best else -1,
                pair.ctypes.data,
            )
            i, j = pair
            if i >= 0:
                best = b[j, 2] - a[i, 2], np.array([a[i, :2], b[j, :2]])
        floor = 75 if winner is None else winner["gain"]
        if connected is None or gain > connected[0]:
            for part in parts:
                left = a[sh.intersects_xy(part, *a[:, :2].T)]
                right = b[sh.intersects_xy(part, *b[:, :2].T)]
                if not len(left) or not len(right):
                    continue
                pair = np.full(2, -1, dtype=np.int32)
                highest(
                    left.ctypes.data,
                    len(left),
                    right.ctypes.data,
                    len(right),
                    connected[0] if connected else -1,
                    pair.ctypes.data,
                )
                i, j = pair
                if i >= 0:
                    connected = right[j, 2] - left[i, 2], np.array(
                        [left[i, :2], right[j, :2]]
                    )
        if gain < floor:
            return
        for part in parts:
            lo = a[a[:, 2] <= b[-1, 2] - floor]
            hi = b[b[:, 2] >= a[0, 2] + floor]
            lo = lo[sh.intersects_xy(part, *lo[:, :2].T)]
            hi = hi[sh.intersects_xy(part, *hi[:, :2].T)]
            if not len(lo) or not len(hi) or hi[-1, 2] - lo[0, 2] < floor:
                continue
            for pt in lo:
                if hi[-1, 2] - pt[2] < floor:
                    break
                other = hi[np.searchsorted(hi[:, 2], pt[2] + floor) :]
                length = np.linalg.norm(other[:, :2] - pt[:2], axis=1)
                avg = np.degrees(np.arctan2(other[:, 2] - pt[2], length))
                ok = (length >= 300) & (length <= 1200) & (avg >= 8) & (avg <= 27)
                for tip in other[ok][::-1]:
                    if winner and tip[2] - pt[2] <= winner["gain"]:
                        break
                    xy = np.stack([pt[:2], tip[:2]])
                    if not inner.covers(sh.LineString(xy)):
                        continue
                    p = describe(xy)
                    if p["first"] == "void":
                        continue
                    if not bar.first_limit(
                        p["length"],
                        max(80, p["gain"]),
                        p["average"],
                        [p["pitchMin"], p["pitchMax"]],
                        [p["cross"]],
                        p["inside"] and p["clearance"] >= 10 - 1e-7,
                    ):
                        winner = p
                        floor = p["gain"]
                        break

    original = sample(bar.lattice(inner))
    pairs = top(original)
    if len(pairs) > 20:

        def rank(ij):
            a, b = original[list(ij)]
            return (a[2] - b[2], -poly.boundary.distance(sh.LineString([a[:2], b[:2]])))

        if rank(pairs[19])[0] == rank(pairs[20])[0]:
            pairs.sort(key=rank)
    consider(original, original)
    out["originalPoints"] = len(original)
    if len(original) > 1:
        out["coarse"] = describe((best or span)[1])
    lattice = sample(grid(inner.bounds, step))
    out.update(globalPoints=len(lattice), patches=min(20, len(pairs)))
    consider(lattice, lattice)

    @lru_cache(None)
    def around(i):
        return sample(offsets + original[i, :2])

    for i, j in pairs[:20]:
        consider(around(i), around(j))
    if span is None or not span[0]:
        return dict(out, reason="no distinct heights", area=inner.area)
    out["fine"] = describe((best or span)[1])
    if connected:
        out["component"] = describe(connected[1])
    if winner:
        out["candidate"] = winner
    return out


def work(k):
    target = T / ("audit-" + k)
    if not target.exists():
        g = union(jobs[k])
        assert few.c.digest(g) == k
        x = refine(g)
        if k in scope157["growth"]:
            assert abs(prior156["sets"][k]["actual"] - x["coarse"]["gain"]) < 1e-7, (
                k,
                x,
            )
        if "candidate" in x:
            print("candidate", k, x["candidate"], flush=True)
        dump(target, x)
    return k


if __name__ == "__main__":
    assert read(T / "valid") and len(jobs) <= 20000
    for v in scope157["blocks"].values():
        for k in keys(union(v)):
            assert path(k).exists(), k
    with multiprocessing.get_context("fork").Pool(4) as workers:
        for j, k in enumerate(workers.imap(work, list(jobs), chunksize=4)):
            if j % 100 == 0:
                print(j, k, flush=True)
