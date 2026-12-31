"""Intersect every Run 146 backup transect with the strict census."""

import snowrecon_r147 as s
from snowrecon_r147 import *


def profile(line):
    a, b, _ = line
    g = core.to_metres(sh.LineString([a[:2], b[:2]]), 32654)
    steps = math.ceil(g.length)
    p = core.from_metres(
        sh.line_interpolate_point(g, np.linspace(0, 1, steps + 1), normalized=True),
        32654,
    )
    lon, lat = sh.get_coordinates(p).T
    u = (lon + 180) * 2**17 / 360
    v = (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) * 2**16
    return u, v


def areas():
    s.setup()
    rows = read(T / "areas")
    ids = read(T / "graph")["ids"]
    claims0 = read(T / "claims")
    keys = {}
    for code, x in rows.items():
        u, v = profile(x["line"])
        for a, b in zip(u.astype(int), v.astype(int)):
            keys[key(a, b)] = (17, int(a), int(b))
    todo = [k for k, t in keys.items() if not native(t).exists()]
    assert len(todo) + len(read(T / "fresh")) + len(read(T / "pins")) <= 3000
    new = request(todo)
    for k, t in keys.items():
        if k in new and new[k][1]:
            target = belt.tilefile(t)
            if not target.exists():
                target.symlink_to(STORE / target.name)
    q = np.memmap(T / "out", mode="r", dtype="int32").reshape(-1, 5)
    z = np.array(
        [x or [np.nan, np.nan] for x in read(T / "bounds")["values"]]
        + [[np.inf, -np.inf]]
    )
    h = z[q, 1].max(1) - z[q, 0].min(1)
    h[list(map(int, read(T / "exceptions")))] = -1
    for code, x in rows.items():
        u, v = profile(x["line"])
        samples = np.full(len(u), np.nan)
        for a, b in set(zip(u.astype(int), v.astype(int))):
            mask = (u.astype(int) == a) & (v.astype(int) == b)
            arr = load(int(a), int(b), 17)
            if arr is not None:
                samples[mask] = arr[
                    (v[mask] * 256).astype(int) % 256, (u[mask] * 256).astype(int) % 256
                ]
        x["nativeSamples"] = len(samples)
        x["missingSamples"] = int(np.isnan(samples).sum())
        x["nativeDrop"] = (
            float(samples[0] - samples[-1])
            if np.isfinite(samples[[0, -1]]).all()
            else None
        )
        x["reopened"] = []
        for i, t in x["contacts"].items():
            if i in claims0:
                t[0] = claims0[i]["stop"] or "reopened"
            if t[0] not in ("clear", "reopened") or i not in ids:
                continue
            x["reopened"].append(ids.index(i))
        if x["reopened"]:
            mask = np.isin(q, x["reopened"]).any(1) & (h != -1)
            x["additional"] = dict(
                sets=int(mask.sum()),
                missing=int(np.isnan(h[mask]).sum()),
                low=int((h[mask] < 145).sum()),
                tests=np.where(mask & (h >= 145))[0].tolist(),
            )
    dump(
        T / "context",
        dict(
            areas=rows,
            extra=new,
            tiles={k: digest(native(t)) for k, t in keys.items() if native(t).exists()},
        ),
    )


if __name__ == "__main__":
    areas()


def claims_audit():
    s.setup()
    v = read(inp.R146)
    claims0 = read(T / "claims")
    codes = [code for code, x in v["mesh"]["cells"].items() if x["drop"] >= 150]
    ids = list(claims0)
    tree = sh.STRtree([s.pp[i] for i in ids])
    release = collections.Counter()
    for code in codes:
        cell = opp.snow.mesh_cell(code)
        pieces = collections.defaultdict(list)
        for j in tree.query(cell, predicate="intersects"):
            k = ids[j]
            pieces[claims0[k]["stop"] or "reopened"].append(s.pp[k].intersection(cell))
        for stop, parts in pieces.items():
            release[stop] += core.to_metres(sh.union_all(parts), 32654).area / 10000
    print(release)
    dump(T / "allocation", release)


def gaps():
    s.setup()
    g = read(T / "graph")
    old = read(T / "pins")
    b = read(T / "bounds")
    gaps0 = {}
    for j in b["gaps"]:
        p = s.pp[g["ids"][int(j)]]
        w, t, e, bottom = lidar.tile_bounds(p, 17)
        *_, void = lidar.surface(p, masks=True)
        gaps0[j] = {
            key(w + x, t + y): int(n)
            for (y, x), n in np.ndenumerate(
                void.reshape(bottom - t + 1, 256, e - w + 1, 256).sum((1, 3))
            )
            if n
        }
    keys = sorted({k for h in gaps0.values() for k in h if k not in old})
    assert (
        len(keys)
        + len(old)
        + len(read(T / "fresh"))
        + len(read(T / "context")["extra"])
        <= 3000
    )
    fresh = request(keys)
    dump(T / "newgaps", dict(pixels=gaps0, keys=fresh))
    assert all(x[0] == x[1] for x in fresh.values())
