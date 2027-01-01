"""Constrain the start only. Keep Run 140's lattice and all diagnostic pairs."""

from snowrecon_r160_native import *
import snowrecon_r151_native as native
from snowrecon_r160_proof import point
from scipy.ndimage import map_coordinates

lift = m.free.lift


def test(z, info, tree, refs):
    inner = z.buffer(-10)
    points = lift.lattice(inner)
    if not len(points):
        return dict(status="no lattice", limit=1, margin=1)
    pts = sh.points(points)
    near = tree.nearest(pts)
    distances = sh.distance(pts, tree.geometries[near])
    valid = np.flatnonzero(distances <= 1000)
    j = int(distances.argmin())
    if not len(valid):
        return dict(
            status="no corridor lattice",
            limit=1000,
            margin=float(distances[j] - 1000),
            nearest=point(pts[j]),
        )

    def base(j):
        seg = tree.geometries[near[j]]
        p = pts[j]
        return dict(
            point=point(p),
            road=float(distances[j]),
            end=point(seg.interpolate(seg.project(p))),
            tile=refs[near[j]][0],
            segment=sh.geometry.mapping(geo(seg)),
        )

    result = dict(closest=base(j), bases=len(valid))
    if info["bound"] < 145:
        return dict(
            result,
            **base(j),
            status="native relief ceiling",
            actual=info["bound"],
            limit=145,
            margin=145 - info["bound"]
        )
    site = geo(z)
    src = m.lidar.surface(site)
    assert src[2] == 1
    grid, tf, _ = native.r3.masked(site, *src[:2], 3)

    def height(xy):
        x, y = (~tf) * (xy[..., 0], xy[..., 1])
        return map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    z0 = height(points)
    assert np.isfinite(z0).all()
    u, v = np.where(np.ones((len(valid), len(points)), bool))
    u = valid[u]
    length = np.linalg.norm(points[v] - points[u], axis=1)
    gain = z0[v] - z0[u]
    deg = np.degrees(np.arctan2(gain, length))
    ok = length > 0

    def failed(k, reason, limit, actual):
        return dict(
            result,
            **base(u[k]),
            status=reason,
            limit=limit,
            actual=float(actual),
            margin=float(abs(actual - limit)),
            line=sh.geometry.mapping(geo(sh.LineString([points[u[k]], points[v[k]]])))
        )

    if not ok.any():
        return dict(result, **base(j), status="no pair", limit=2, margin=1)
    for reason, val, lo, hi in [
        ("length", length, 300, 1200),
        ("gain", gain, 80, np.inf),
        ("average", deg, 8, 27),
    ]:
        good = ok & (val >= lo) & (val <= hi)
        if not good.any():
            k = int(np.argmin(np.where(ok, np.maximum(lo - val, val - hi), np.inf)))
            return failed(k, reason, lo if val[k] < lo else hi, val[k])
        ok = good
    _, diag = lift.search(z, height, np.array(z.centroid.coords[0]), diagnose="pairs")
    rows = [row for row in diag["pairs"] if distances[row[0]] <= 1000]
    assert len(rows) == int(ok.sum())
    fits = [row for row in rows if row[-1] is None]
    result.update(profiled=len(rows), fits=len(fits), capped=max(len(fits) - 2000, 0))
    if not fits:
        for reason in ("no_pair", "cross", "pitch", "clearance"):
            pool = [row for row in rows if row[-1] == reason]
            if not pool:
                continue

            def diagnostic(row):
                i, a, b, _ = row
                line = sh.LineString([a, b])
                length = line.length
                xy = np.linspace(a, b, math.ceil(length / 30) + 1)
                side = (b - a)[::-1] * [-1, 1] * 10 / length
                pitch = np.degrees(
                    np.arctan(np.diff(height(xy)) * ((len(xy) - 1) / length))
                )
                cross = np.degrees(
                    np.arctan(abs(height(xy + side) - height(xy - side)) / 20)
                )
                limit, actual = {
                    "cross": (8, cross.max()),
                    "pitch": (
                        (30, pitch.max())
                        if pitch.max() - 30 > -pitch.min()
                        else (0, pitch.min())
                    ),
                    "clearance": (
                        10,
                        z.boundary.distance(line) if z.covers(line) else 0,
                    ),
                    "no_pair": (0, int(np.isnan(pitch).sum() + np.isnan(cross).sum())),
                }[reason]
                return dict(
                    result,
                    **base(i),
                    status=reason,
                    limit=limit,
                    actual=float(actual),
                    margin=float(abs(actual - limit)),
                    line=sh.geometry.mapping(geo(line))
                )

            return min(map(diagnostic, pool), key=lambda x: x["margin"])
    trials = []
    for start in range(0, min(len(fits), 2000), 200):
        starts = sorted(set(x[0] for x in fits[start : start + 200]))
        drops = native.batched(site, src, [point(pts[i]) for i in starts])
        for i, row in zip(starts, drops):
            stats = m.lidar.summary(row.tolist())
            med = stats["median"]
            q = stats["p25"]
            votes = m.free.s.crb_station_votes(stats)
            trials.append(
                dict(
                    base=i,
                    drops=row.tolist(),
                    median=med,
                    p25=q,
                    votes=votes,
                    status=native.old.check_return(med, q, votes),
                )
            )
    best = max(
        trials,
        key=lambda x: (x["status"] != "return", min(x["median"] - 150, x["p25"] - 135)),
    )
    assert (
        best["status"] == "return" and best["votes"] >= 12
    ), "requires full snow and free checks"
    threshold, actual = max(
        [(150, best["median"]), (135, best["p25"])], key=lambda t: t[0] - t[1]
    )
    i = best["base"]
    f = next(x for x in fits if x[0] == i)
    return dict(
        result,
        **base(i),
        status="return",
        trials=trials,
        actual=actual,
        limit=threshold,
        margin=threshold - actual,
        line=sh.geometry.mapping(geo(sh.LineString(f[1:3])))
    )


def run():
    files.update(load("allfiles"))
    tree, refs, used = load("network")
    data = read(T / "corridors")
    a, g, ids, *_ = load("blocks")
    out = {}
    for k in load("ordered"):
        if data.get(k, {}).get("status") not in ("native relief ceiling", "replay"):
            continue
        y = out[k] = test(g[k], data[k], tree, refs)
        if data[k]["status"] == "replay":
            print(k, y["status"], y.get("margin"), flush=True)
    print(collections.Counter(x["status"] for x in out.values()))
    write(T / "fit", out)


if __name__ == "__main__":
    run()
