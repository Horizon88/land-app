"""Run 140 alignments, masked native return votes and live snow at one base."""

from snowrecon_b71_r7_tiles import *
from snowrecon_b71_r7_snow import snow, cells, table
from unittest.mock import patch
import numpy as np, math
from scipy.ndimage import map_coordinates
import snowrecon_tbar as lift

VOID = "unresolved (void)"


def profile(l, g, grid, dst, crs):
    path = core.to_metres(sh.force_2d(shape(l["geometry"])), crs)
    a, b = np.asarray(path.coords)[[0, -1]]
    delta = b - a
    length = float(np.linalg.norm(delta))
    if not length:
        return dict(id=l["id"], reason="length", margin=300, length=0)
    line = sh.LineString([a, b])
    clearance = g.boundary.distance(line) if g.covers(line) else 0.0
    n = math.ceil(length / 30)
    pts = np.linspace(a, b, n + 1)
    side = delta[::-1] * [-1, 1] * 10 / length

    def z(xy):
        u, w = (~dst) * tuple(xy.T)
        return map_coordinates(grid, [w - 0.5, u - 0.5], order=1, cval=np.nan)

    heights = z(pts)
    sides = np.array([z(pts - side), z(pts + side)])
    t = dict(
        id=l["id"],
        length_m=length,
        clearance_m=clearance,
        outside_m=line.difference(g.buffer(-10)).length,
    )
    if not np.isfinite(heights).all() or not np.isfinite(sides).all():
        return dict(t, reason="profile void")
    if heights[0] > heights[-1]:
        a, b = b, a
        heights = heights[::-1]
    gain = float(heights[-1] - heights[0])
    avg = math.degrees(math.atan2(gain, length))
    pitch = np.degrees(np.arctan(np.diff(heights) * n / length))
    cross = np.degrees(np.arctan(abs(sides[0] - sides[1]) / 20))
    reason = lift.first_limit(
        length, gain, avg, pitch, cross, clearance >= 10 - 1e-7 and g.buffer(-10).covers(line)
    )
    return dict(
        t,
        line=list(core.from_metres(sh.LineString([a, b]), crs).coords),
        gain_m=gain,
        base_m=float(heights[0]),
        avg_deg=avg,
        min_deg=float(pitch.min()),
        max_deg=float(pitch.max()),
        cross_deg=float(cross.max()),
        reason=reason,
    )


def trial(g, src, lines, hok, crs):
    # Run 148 was scoped to UTM 54N. Use the native grid's own zone throughout.
    def base(p, z, *args):
        return snow(p, z, hok)

    with patch.object(v.old.batch, "raw", lambda _: src), patch.object(
        v.old, "snow_values", lambda: None
    ), patch.object(v.m, "snow", base), patch.object(
        v.r3, "local", lambda a: core.to_metres(a, crs)
    ), patch.object(
        v.r3, "geo", lambda a: core.from_metres(a, crs)
    ), patch.object(
        v.old, "label", v.old.label if hok else lambda t: "G02-22 v2 " + str(t["live"])
    ):
        return v.r3.vote(g, dict(lines=lines))


def miss(d, k, actual, limit, unit):
    gap = abs(actual - limit)
    assert gap > 0, (k, actual, limit)
    return dict(
        d,
        verdict="fail",
        reason=k,
        actual=actual,
        limit=limit,
        unit=unit,
        margin=gap,
        relative=gap / limit,
    )


def measure(x, land):
    k = x["id"]
    hok = x["pref"] == "01"
    win = shape(x["window"])
    crs = core.local_crs(win)
    remaining = shape(land["geometry"]) if land["geometry"] else sh.Polygon()
    keys = v.tilekeys(win)
    if not all(locate(t).exists() for t in keys):
        raise ValueError(("missing", k))
    src = v.source(win, keys)
    raw, tf = src[:2]
    grid, dst, _ = v.r3.masked(win, raw, tf, 3)
    g = core.to_metres(remaining, crs)
    if not g.is_valid:
        g = g.buffer(0)
    d = dict(id=k, keys=keys, crs=crs, historic=[profile(l, g, grid, dst, crs) for l in x["lifts"]])
    pt = next((t["line"][0] for t in d["historic"] if "line" in t), None) or next(
        (t["bottom"][:2] for t in x["lifts"] if "bottom" in t), x["point"]
    )
    u, w = (~dst) * core.transformer(4326, crs)(*pt)
    z = map_coordinates(grid, [[w - 0.5], [u - 0.5]], order=1, cval=np.nan)[0]
    d.update(
        reference=snow(pt, float(z) if np.isfinite(z) else None, hok),
        basis="former lift station" if x["lifts"] else "mapped centre",
    )
    if not g.area:
        return dict(d, verdict="no remaining footprint", reason="all land masked")
    inside = v.r3.geometry_mask(
        [core.to_metres(remaining, 3857)], raw.shape, tf, invert=True, all_touched=True
    )
    d["pixels"] = int(inside.sum())
    d["valid"] = int(np.isfinite(raw[inside]).sum())
    d["mesh"] = {j: table()["G02-12" if hok else "G02-22"].get(j) for j in cells(remaining)}
    inner = g.buffer(-10)
    from scipy.spatial.distance import pdist

    span = max(
        (float(pdist(sh.get_coordinates(q.convex_hull)).max()) for q in polygons(inner)), default=0.0
    )
    d["maxLengthBound"] = span
    if span < 300:
        return miss(d, "10 m inset length upper bound", span, 300, "m")
    if not d["valid"]:
        return dict(d, verdict=VOID, reason="no DEM1A coverage")
    # The parent fit uses the native free-base search. Keep its diagnostics.
    fit = v.fit4(remaining, v.tilekeys(remaining))
    d["fit"] = fit
    lines = [t for t in d["historic"] if not t["reason"]] + fit.pop("lines", [])
    if not lines:
        if fit.get("pending") or d["valid"] < d["pixels"]:
            return dict(d, verdict=VOID, reason=fit.get("pending", "partial DEM1A"))
        why = fit["reason"]
        if "actual" in fit:
            return miss(d, why, fit["actual"], fit["limit"], "°" if why == "average" else "m")
        if why == "lattice points":
            return miss(d, why, 2 - fit["margin"], 2, "points")
        a = fit["attempt"]
        if why == "pitch":
            if a["max_deg"] - 30 >= -a["min_deg"]:
                return miss(d, why, a["max_deg"], 30, "°")
            return dict(
                d,
                verdict="fail",
                reason="downhill lift pitch",
                actual=a["min_deg"],
                limit=0,
                unit="°",
                margin=-a["min_deg"],
                relative=-a["min_deg"] / 30,
            )
        if why == "cross":
            return miss(d, why, a["cross_deg"], 8, "°")
        if fit.get("constraint"):
            return miss(d, "length", a["length_m"], 300, "m")
        return miss(d, "clearance", a["clearance_m"], 10, "m")
    d["lines"] = lines
    full = v.source(remaining, v.tilekeys(remaining))
    votes = trial(remaining, full, lines, hok, crs)
    d["votes"] = votes
    survivors = [t for t in votes if t["status"] == "road pending"]
    if survivors:
        return dict(d, verdict="road pending")
    if (
        fit.get("capped")
        or any(t["status"].startswith("unresolved") or t["base"]["live"] is None for t in votes)
        or d["valid"] < d["pixels"]
    ):
        return dict(d, verdict=VOID, reason="partial coverage or unresolved route")

    def failure(t):
        if t["status"] == "snow":
            return miss({}, "snow", t["base"]["cm"], t["base"]["required"], "cm")
        return max(
            (
                miss({}, field, t[field], limit, unit)
                for field, limit, unit in [
                    ("median", 150, "m"),
                    ("p25", 135, "m"),
                    ("votes", 12, "votes"),
                ]
                if t[field] < limit
            ),
            key=lambda a: a["relative"],
        )

    best = min(votes, key=lambda t: failure(t)["relative"])
    return dict(d, selected=best["index"], **failure(best))


def run():
    init()
    for x in seeds():
        k = x["id"]
        out = T / k
        f = T / ("land" + x["pref"])
        if out.exists():
            continue
        if not f.exists():
            print("waiting", f)
            return
        record = measure(x, read(f)["rows"][k])
        write(out, record)
        print(k, record["verdict"], record.get("reason"), record.get("margin"), flush=True)


if __name__ == "__main__":
    run()


def repeat():
    init()
    rows = {x["id"]: x for x in seeds()}
    previous = [read(T / k) for k in rows]
    nearest = sorted((d for d in previous if "relative" in d), key=lambda d: d["relative"])[:10]
    checks = {}
    for d in nearest + [d for d in previous if d["verdict"] == "road pending"]:
        x = rows[d["id"]]
        rerun = measure(x, read(T / ("land" + x["pref"]))["rows"][d["id"]])
        assert fingerprint(rerun) == fingerprint(d), x["id"]
        checks[d["id"]] = fingerprint(d)
        print(x["id"], flush=True)
    write(T / "replay", checks)
