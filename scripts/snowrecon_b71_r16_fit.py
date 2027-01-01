"""Run 140 endpoint gates on the full lattice, with only starts constrained."""

from snowrecon_b71_r16_zone import *


def fit(h):
    m, p, ds = pickle.loads((L / ("zone" + h)).read_bytes())
    site = v.geo(m)
    keys = v.tilekeys(site)
    assert all(locate16(u).exists() for u in keys)
    src = v.source(site, keys)
    height = sampler(site, src)
    z = height(p)
    a, b = np.where((ds[:, None] <= 1000) & (z[None, :] >= z[:, None]))
    length = np.linalg.norm(p[b] - p[a], axis=1)
    delta = z[b] - z[a]
    avg = np.degrees(np.arctan2(delta, length))
    ok = length > 0
    if not ok.any():
        return dict(reason="unresolved (no uphill sample)")

    def miss(i, reason, x, limit):
        return dict(
            reason=reason,
            actual=float(x),
            limit=limit,
            margin=float(abs(x - limit)),
            road=float(ds[a[i]]),
            line=list(v.geo(sh.LineString([p[a[i]], p[b[i]]])).coords),
        )

    for gate, val, lo, hi in [
        ("length", length, 300, 1200),
        ("gain", delta, 75, np.inf),
        ("average", avg, 8, 27),
    ]:
        good = ok & (val >= lo) & (val <= hi)
        if not good.any():
            i = int(np.argmin(np.where(ok, np.maximum(lo - val, val - hi), np.inf)))
            return miss(i, gate, val[i], 80 if gate == "gain" else lo if val[i] < lo else hi)
        ok = good
    inner = m.buffer(-10)
    sh.prepare(inner)
    js = np.flatnonzero(ok)
    lines = sh.linestrings(np.stack([p[a[js]], p[b[js]]], axis=1))
    clear = sh.covers(inner, lines)
    if not clear.any():
        sh.prepare(m)
        clearance = np.where(sh.covers(m, lines), sh.distance(m.boundary, lines), 0)
        j = clearance.argmax()
        return miss(js[j], "clearance", clearance[j], 10)
    fits = []
    closest = {}
    for i in js[clear]:
        t = profile(m, height, p[[a[i], b[i]]])
        if t.get("unknown"):
            continue
        for gate, x, limit, sign in [
            ("clearance", t["clearance"], 10, -1),
            ("pitch", t["pitchMin"], 0, -1),
            ("pitch", t["pitchMax"], 30, 1),
            ("cross", t["cross"], 8, 1),
        ]:
            if (x - limit) * sign > (1e-7 if gate == "clearance" else 0):
                if gate not in closest or closest[gate]["margin"] > abs(x - limit):
                    closest[gate] = miss(i, gate, x, limit)
                break
        else:
            fits.append(dict(line=t["line"], base_m=t["base"], gain=t["gain"], road=float(ds[a[i]])))
    if not fits:
        return next(
            (closest[g] for g in ["cross", "pitch", "clearance"] if g in closest),
            dict(reason="unresolved (profile void)"),
        )
    votes = n.native.trial(site, src, fits, False, 32654)
    for t, f in zip(votes, fits):
        if f["gain"] < 80 and (t["median"] < 150 or t["p25"] < 135) and t["status"] == "road pending":
            t["status"] = "multiple misses"
    j = max(
        range(len(fits)),
        key=lambda i: (
            votes[i]["status"] == "road pending",
            min(votes[i]["median"] - 150, votes[i]["p25"] - 135),
        ),
    )
    t = votes[j]
    return dict(
        fits[j],
        votes=t,
        reason=t["status"],
        margin=max(150 - t["median"], 135 - t["p25"], 0),
        tested=len(fits),
    )


def solve(h):
    target = L / ("fit" + h)
    if not target.exists():
        write(target, fit(h))
    print(h[:8], read(target)["reason"], flush=True)


if __name__ == "__main__":
    setup16()
    with mp.get_context("fork").Pool(3) as pool:
        pool.map(solve, [h for h, x in read(L / "zone")["info"].items() if x.get("valid")])
