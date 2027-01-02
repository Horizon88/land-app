"""Test every 75–80 m lift candidate for additional failures and base snow."""

from snowrecon_b71_r27_reduce import *


def check(i, r):
    group = [ids[j - 1] for j in a[i]["idx"] if j]
    p = shape24(K, group)
    _, raw = m.run((K, group, a[i]["hash"].tobytes().hex()))
    assert raw["actual"] == r["actual"]
    pts = v.m.free.lift.lattice(p.buffer(-10))
    nodes = sh.points(pts)
    ds = sh.distance(nodes, fit.tree.geometries[fit.tree.nearest(nodes)])
    x, y = (~fit.tf) * tuple(pts.T)
    z = fit.map_coordinates(fit.grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)
    lines = []
    for j in np.where((ds <= 1000) & np.isfinite(z))[0]:
        length = np.linalg.norm(pts - pts[j], axis=1)
        for k in np.where((length >= 300) & (length <= 1200) & (z - z[j] >= 75))[0]:
            line = v.geo(sh.LineString(pts[[j, k]]))
            l = profile(dict(id=str(i), geometry=mapping(line)), p, fit.grid, fit.tf, 32654)
            l["shortfallM"] = 80 - (z[k] - z[j])
            l["base"] = m.snow(list(line.coords[0]), float(z[j]), False)
            why = []
            if l["base"]["live"] != "pass":
                why.append("snow unresolved or below floor")
            if l["outside_m"] > 0 or l["clearance_m"] < 10 - 1e-7:
                why.append("clearance")
            if l["reason"] == "profile void":
                why.append("void")
            else:
                if not 8 <= l["avg_deg"] <= 27:
                    why.append("average")
                if l["min_deg"] < 0 or l["max_deg"] > 30:
                    why.append("pitch")
                if l["cross_deg"] > 8:
                    why.append("cross")
            l["additional"] = why
            lines.append(l)
    assert min(l["shortfallM"] for l in lines) == r["margin"]
    return i, lines


if __name__ == "__main__":
    c, a, _ = prepare()
    ids = c["towns"][K]["ids"]
    tasks = [
        (i, r)
        for i, r in map(json.loads, (D / "trials").open())
        if r["reason"] == "gain" and r["margin"] <= 5
    ]
    with mp.get_context("fork").Pool(2) as pool:
        results = dict(pool.starmap(check, tasks))
    print(len(results), Counter(tuple(l["additional"]) for lines in results.values() for l in lines))
    write(D / "gain", results)
