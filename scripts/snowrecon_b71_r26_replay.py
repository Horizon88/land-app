"""Reproduce failed lattice lines and bound road distance independently of the trial."""

from snowrecon_b71_r26_run import *


def proof(pt, best):
    p, crs, todo = n.road.ring(tuple(pt))
    gaps = {}
    tested = {}
    for low, u in todo:
        if low > best:
            break
        if not n.road.locate(u).is_file():
            gaps[u] = low
            continue
        tested[u] = hashfile(n.road.locate(u))
        for g, _ in n.road.features(u, crs):
            best = min(best, p.distance(g))
    gaps = {u: d for u, d in gaps.items() if d <= best}
    r = dict(
        base=pt, exact=not gaps, missing=gaps, tested=tested, lower=min(gaps.values(), default=best)
    )
    if not gaps:
        r["m"] = best
    return r, best


def attempt(x, r):
    if r["reason"] == "pitch":
        return replay.witness(*job(x), r)["attempt"]
    assert m.run(job(x))[1] == r
    p = shape24(K, x["group"])
    pts = v.m.free.lift.lattice(p.buffer(-10))
    nodes = sh.points(pts)
    ds = sh.distance(nodes, fit.tree.geometries[fit.tree.nearest(nodes)])
    a, b = (~fit.tf) * (pts[:, 0], pts[:, 1])
    z = fit.map_coordinates(fit.grid, [b - 0.5, a - 0.5], order=1, cval=np.nan)
    i, j = np.where(np.isfinite(z[None, :] - z[:, None]) & (ds[:, None] <= 1000))
    length = np.linalg.norm(pts[i] - pts[j], axis=1)
    gain = z[j] - z[i]
    if r["reason"] == "length":
        idx = np.argmax(length)
        assert length[idx] == r["actual"]
    else:
        angle = np.degrees(np.arctan2(gain, length))
        ix = np.flatnonzero(
            (length >= 300) & (length <= 1200) & (gain >= 80) & (angle >= 8) & (angle <= 27)
        )
        lines = sh.linestrings(np.stack([pts[i[ix]], pts[j[ix]]], axis=1))
        width = sh.distance(p.boundary, lines)
        idx = ix[width.argmax()]
        assert width.max() == r["actual"]
    l = sh.LineString([pts[i[idx]], pts[j[idx]]])
    return dict(
        line=list(v.geo(l).coords),
        base_m=z[i[idx]],
        length_m=length[idx],
        gain_m=gain[idx],
        reason=r["reason"],
    )


def build():
    q = prepare()
    rows = dict(map(json.loads, (D / "out").open()))
    rows.update(dict(map(json.loads, (D / "final").open())))
    assert set(rows) == set(q)
    rank = []
    for j, r in rows.items():
        assert not r.get("unavailable") and not r.get("voidPixels")
        reason = r["reason"]
        if reason == "clearance":
            r = dict(r, margin=10 - r["actual"])
        if reason in ["pitch", "clearance", "length"]:
            rank.append((["pitch", "clearance", "length"].index(reason), r["margin"], q[j]["shape"], j))
    pool = replay.facilities()
    front = []
    for _, margin, h, j in sorted(rank)[:20]:
        x = q[j]
        a = attempt(x, rows[j])
        pt = a["line"][0]
        l = v.local(sh.LineString(a["line"]))
        point = sh.Point(l.coords[0])
        d = point.distance(fit.tree.geometries[fit.tree.nearest(point)])
        assert d <= 1000
        road, best = proof(pt, d)
        front.append(
            dict(
                **x,
                row=j,
                reason=rows[j]["reason"],
                attempt=a,
                margin=margin,
                road=road,
                known=best,
                snow=m.snow(pt, a["base_m"], False),
                travel=replay.travel(pt, pool),
                roles={u: l.intersection(lots24(K)[u]).length for u in x["group"]}
            )
        )
    past = []
    for x in doc("b71_r25")["frontier"]:
        if x["road"]["exact"]:
            continue
        x["previousUpperM"] = x["known"]
        x["road"], x["known"] = proof(x["road"]["base"], x["known"])
        past.append(x)
    for group in (front, past):
        print(
            len(group),
            sum(x["road"]["exact"] for x in group),
            Counter(u for x in group for u in x["road"]["missing"]),
            flush=True,
        )
    write(D / "replay", dict(front=front, past=past))


if __name__ == "__main__":
    build()
