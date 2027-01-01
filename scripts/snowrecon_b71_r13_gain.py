"""A lift-gain concession consumes the one allowance. Require strict return."""

from snowrecon_b71_r13_cases import *
import snowrecon_tbar as bar
import math


# Run 156 sampler and profile without importing the Hokkaido scope.
def sampler(g, src):
    grid, tf, _ = v.r3.masked(g, *src[:2], 3)

    def height(xy):
        x, y = (~tf) * (xy[..., 0], xy[..., 1])
        return bar.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    return height


def profile(poly, height, xy):
    q = bar.diagnose_line(poly, height, None, False, (None, xy))
    if "profile" not in q:
        return dict(unknown=True)
    length = q["length"]
    z = np.array(q["profile"])
    pitch = np.degrees(np.arctan(np.diff(z) * ((len(z) - 1) / length)))
    cross = np.degrees(np.arctan(np.abs(np.diff(q["sides"], axis=0)) / 20))
    line = sh.LineString(xy)
    return dict(
        length=length,
        gain=float(z[-1] - z[0]),
        average=math.degrees(math.atan2(z[-1] - z[0], length)),
        clearance=poly.boundary.distance(line),
        inside=poly.buffer(-10).covers(line),
        pitchMin=float(pitch.min()),
        pitchMax=float(pitch.max()),
        cross=float(cross.max()),
        line=sh.get_coordinates(v.geo(line)).tolist(),
        base=q["profile"][0],
        profile=q["profile"],
        sides=q["sides"],
        first=q["reason"],
    )


def examine(q):
    h = q["shape"]
    dest = T / ("gain" + h)
    if dest.exists():
        return
    d = result(q)
    if d.get("reason") != "gain" or d["margin"] > 5:
        return
    g = geom(q)
    src = v.source(g, q["keys"])
    poly = v.local(g)
    height = sampler(g, src)
    _, diag = bar.search(poly, height, np.array(v.local(g.centroid).coords[0]), diagnose="pairs")
    p = profile(poly, height, np.array(diag["xy"]))
    if p.get("unknown"):
        write(dest, dict(pending="profile unavailable"))
        return
    assert abs(p["gain"] - d["actual"]) < 1e-8
    t = n.native.trial(g, src, [dict(line=p["line"], base_m=p["base"])], False, core.local_crs(g))[0]
    other = dict(
        average=max(8 - p["average"], p["average"] - 27),
        pitch=max(-p["pitchMin"], p["pitchMax"] - 30),
        cross=p["cross"] - 8,
        clearance=10 - p["clearance"] if p["clearance"] < 10 - 1e-7 else 0,
        median=150 - t["median"],
        p25=135 - t["p25"],
        votes=12 - t["votes"],
    )
    if t["base"]["cm"] is not None:
        other["snow"] = t["base"]["required"] - t["base"]["cm"]
    failures = {k: m for k, m in other.items() if m > 0}
    out = dict(
        profile={k: b for k, b in p.items() if k not in ("profile", "sides")},
        returnM=t["median"],
        p25=t["p25"],
        votes=t["votes"],
        snow=t["base"],
        otherMisses=failures,
    )
    if not p["inside"] or t["status"].startswith("unresolved") or t["base"]["cm"] == None:
        out["pending"] = "profile containment, snow or void"
    elif not failures:
        out["pending"] = "road and other checks"
    write(dest, out)


if __name__ == "__main__":
    init()
    for k in towns():
        qs = list(cases(k))
        if not qs:
            continue
        f = T / ("queue" + k)
        while not f.exists():
            time.sleep(3)
        for q in read(f):
            if q["source"] == "unresolved (void)" or not all(path(u).exists() for u in q["keys"]):
                continue
            while not (T / ("trial" + q["shape"])).exists():
                time.sleep(3)
            examine(q)
        print(k, flush=True)
