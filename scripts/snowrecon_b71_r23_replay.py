"""Independent actual-base replays of surviving two-lot controls and nearest misses."""

from snowrecon_b71_r23_returns import *


def witness(k, g, h, r):
    p = polygon(k, g)
    assert run((k, g, h))[1] == r

    def height(pts):
        x, y = (~fit.tf) * (pts[..., 0], pts[..., 1])
        return fit.map_coordinates(fit.grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    pairs = []
    v.m.free.lift._search(p, height, pairs=pairs)
    for _, a, b, why in pairs:
        if why != r["reason"]:
            continue
        point = sh.Point(a)
        d = point.distance(fit.tree.geometries[fit.tree.nearest(point)])
        if d > 1000:
            continue
        line = v.geo(sh.LineString([a, b]))
        # Preserve projected endpoints on exact 30 m sampling boundaries.
        with patch.object(
            core,
            "to_metres",
            lambda line, crs, original=core.to_metres, **kw: original(line, crs, **kw) if kw else line,
        ):
            m = rep.profile(
                dict(id=h, geometry=mapping(sh.LineString([a, b]))), p, fit.grid, fit.tf, 32654
            )
        if "cross_deg" not in m:
            continue
        gap = m["cross_deg"] - 8 if why == "cross" else max(-m["min_deg"], m["max_deg"] - 30)
        if abs(gap - r["margin"]) > 1e-6:
            continue
        pt = list(line.coords[0])
        proof = n.road.nearest(tuple(pt))
        return dict(
            shape=h,
            k=k,
            group=g,
            reason=why,
            margin=r["margin"],
            attempt=m,
            road=proof,
            known=d,
            snow=snow(pt, m["base_m"], False),
        )
    raise ValueError((h, r))


def replay():
    c = start()
    k = "06322"
    t = c["towns"][k]
    m.roads(t)
    out = {}
    for j, g in subsets(t):
        for group in [g, *[[i] for i in g]]:
            h = digest23((k, group))
            if h in out:
                continue
            _, r = m.run((k, group, h))
            record = dict(group=group, trial=r)
            if r["reason"] == "fit":
                record.update(ret.returns((k, group, h, r))[1])
            out[h] = record
            if len(group) == 2:
                record["prior"] = j
    write(D23 / "pairs", out)
    write(D23 / "ctrl", rep.control(doc("b71_r21")["corridor"]))
    frontier(c)


def frontier(c):
    rows = {}
    jobs = {}
    for k, t in c["towns"].items():
        if not t["counts"].get("fresh"):
            continue
        rows.update(read(D23 / ("results" + k)))
        for _, g, h in jobs23(k, t):
            jobs[h] = (k, g)
    ranked = sorted(
        (r["margin"] / (8 if r["reason"] == "cross" else 30), h)
        for h, r in rows.items()
        if r["reason"] in ("cross", "pitch") and not r["voidPixels"] and h not in read(D23 / "previous")
    )
    pool = facilities()
    front = []
    last = None
    for score, h in ranked[:20]:
        k, g = jobs[h]
        if last != k:
            m.roads(c["towns"][k])
            last = k
        r = witness(k, g, h, rows[h])
        r.update(relative=score, travel=travel(r["snow"]["point"], pool))
        print(h[:8], r["margin"], r["road"]["exact"], flush=True)
        front.append(r)
    write(D23 / "front", front)


if __name__ == "__main__":
    replay()
