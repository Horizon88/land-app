"""Terrain context, never cadastral evidence. North-up cell transects."""

from snowrecon_r146 import *


def sample(x, y, native_keys):
    h = np.full(len(x), np.nan)
    levels = []
    for z in (17, 15):
        idx = np.where(~np.isfinite(h))[0]
        if not len(idx):
            break
        n = 2**z
        u = (x[idx] + 180) * n / 360
        v = (1 - np.arcsinh(np.tan(np.radians(y[idx]))) / np.pi) * n / 2
        tags = u.astype(int) * n + v.astype(int)
        for key in np.unique(tags):
            a, b = map(int, divmod(key, n))
            if z == 17:
                if f"17/{a}/{b}" not in native_keys:
                    continue
                arr = load(a, b, 17)
            else:
                arr = tile(a, b)
            if arr is None:
                continue
            m = tags == key
            h[idx[m]] = arr[
                (v[m] * 256).astype(int) % 256, (u[m] * 256).astype(int) % 256
            ]
        levels.append(int(np.isfinite(h).sum()) - sum(levels))
    idx = np.where(~np.isfinite(h))[0]
    for i, j in set(zip(x[idx].astype(int), y[idx].astype(int))):
        z, tf = dsm(i, j)
        k = idx[(x[idx].astype(int) == i) & (y[idx].astype(int) == j)]
        a, b = ~tf * (x[k], y[k])
        h[k] = z[
            b.astype(int).clip(0, z.shape[0] - 1), a.astype(int).clip(0, z.shape[1] - 1)
        ]
    levels += [0] * (2 - len(levels)) + [len(idx)]
    return h, levels


@lru_cache(None)
def pairs(n):
    paths = []
    for dy, dx in [(0, 1), (1, 0), (1, 1), (1, -1)]:
        for i in range(n):
            for j in range(n):
                if 0 <= i - dy < n and 0 <= j - dx < n:
                    continue
                line = [
                    (i + k * dy) * n + j + k * dx
                    for k in range(n)
                    if 0 <= i + k * dy < n and 0 <= j + k * dx < n
                ]
                if len(line) >= 10:
                    paths.append(line + [-1] * (n - len(line)))
    return np.array(paths)


def profile(cell, native_keys, n=33, clear=None):
    w, s, e, t = cell.bounds
    x, y = [
        a.ravel()
        for a in np.meshgrid(
            w + (np.arange(n) + 0.5) * (e - w) / n,
            s + (np.arange(n) + 0.5) * (t - s) / n,
        )
    ]
    h, levels = sample(x, y, native_keys)
    assert np.isfinite(h).all()
    u, v = core.transformer(4326, 32654)(x, y)
    grid = pairs(n)
    z = h[grid]
    best = 0.0
    chosen = None
    coverage = 0.0
    for k in range(1, n - 8):
        if k == 1:
            # A fall line may descend in either direction but must not reverse.
            up = np.diff(z, axis=1) > 0
            down = np.diff(z, axis=1) < 0
            a = np.cumsum(np.pad(up, ((0, 0), (1, 0))), axis=1)
            b = np.cumsum(np.pad(down, ((0, 0), (1, 0))), axis=1)
        length = n - k + 1
        i = grid[:, :k]
        j = grid[:, length - 1 :]
        drop = np.abs(h[i] - h[j])
        ok = (
            (j >= 0)
            & ((a[:, :k] == a[:, length - 1 :]) | (b[:, :k] == b[:, length - 1 :]))
            & (drop > best if clear is None else drop >= 150)
        )
        if not ok.any():
            continue
        ii = i[ok]
        jj = j[ok]
        grade = np.degrees(np.arctan2(drop[ok], np.hypot(u[ii] - u[jj], v[ii] - v[jj])))
        opts = np.where((grade >= 15) & (grade <= 25))[0]
        if len(opts):
            if clear is not None:
                start = np.column_stack((u[ii[opts]], v[ii[opts]]))
                end = np.column_stack((u[jj[opts]], v[jj[opts]]))
                lines = sh.linestrings(np.stack([start, end], axis=1))
                hits = sh.intersects(clear, lines)
                if not hits.any():
                    continue
                lengths = sh.length(sh.intersection(lines[hits], clear))
                key = int(np.argmax(lengths))
                if lengths[key] <= coverage:
                    continue
                coverage = lengths[key]
                r0 = opts[hits][key]
            else:
                r0 = opts[np.argmax(drop[ok][opts])]
            best = float(drop[ok][r0])
            left, right = sorted((ii[r0], jj[r0]), key=lambda i: -h[i])
            chosen = [[x[i], y[i], h[i]] for i in (left, right)] + [grade[r0]]
    return dict(drop=best, line=chosen, relief=float(h.max() - h.min()), samples=levels)


def terrain():
    d = read(CENSUS)
    v = read(RESULT)
    out = {}
    for i, x in d["rows"].items():
        if not x["strict"]:
            continue
        out[i] = profile(opp.snow.mesh_cell(i), v["dem"])
    dump(T / "terrain", dict(cells=out, pins=pins))
    print(len(out), sum(x["drop"] >= 150 for x in out.values()))


def blockers(d, pp, terrain, extra):
    # Area is clipped to the mesh. Union within a class prevents counting
    # the same parcel once per assembly. Alternative-specific overlays can overlap.
    ids = sorted(pp)
    pg = np.array([pp[k] for k in ids])
    tree = sh.STRtree(pg)
    for code, x in terrain.items():
        cell = opp.snow.mesh_cell(code)
        if x["drop"] < 150:
            continue
        types = collections.defaultdict(list)
        for i in tree.query(cell, predicate="intersects"):
            k = ids[i]
            clip = cell.intersection(pg[i])
            if not clip.area:
                continue
            stop = d["lots"][k]["stop"]
            if stop:
                types[stop].append(clip)
            else:
                types["screen clear"].append(clip)
                for reason in extra.get(k, []):
                    types[reason].append(clip)
        x["ha"] = {
            k: core.to_metres(sh.union_all(arr), 32654).area / 10000
            for k, arr in sorted(types.items())
        }
        x["km"] = belt.distances(cell)
        x["area"] = core.to_metres(cell, 32654).area / 10000
        x["unmapped"] = max(
            0,
            x["area"]
            - core.to_metres(
                sh.union_all([g for arr in types.values() for g in arr]), 32654
            ).area
            / 10000,
        )
        x["near"] = min(x["km"].values())
    return terrain


def context():
    import snowrecon_access as access
    from snowrecon_yubari_ring import getting_there

    d = read(CENSUS)
    v = read(RESULT)
    pp = pickle.loads((T / "pp").read_bytes())
    ids = sorted(i for i, x in d["lots"].items() if not x["stop"])
    terrain = read(T / "terrain")
    extra = collections.defaultdict(set)
    rows = read(T / "order") + read(T / "extra")
    # Failure overlays describe configurations, not permanent parcel restrictions.
    for row, test in zip(rows, measurements()):
        if test[0] in ("cross", "land", "fit", "void"):
            for j in row[2]:
                extra[ids[j]].add(test[0])
    cells = blockers(d, pp, terrain["cells"], extra)
    candidates = sorted(
        (x["near"], i)
        for i, x in cells.items()
        if x.get("ha", {}).get("screen clear", 0) > 0
    )
    assert len({x for x, i in candidates}) == len(candidates)
    # Use a line intersecting the screened lots, not the steepest line elsewhere in the cell.
    eligible = []
    tree = sh.STRtree([pp[k] for k in ids])
    for dist, i in candidates:
        cell = opp.snow.mesh_cell(i)
        clear = core.to_metres(
            sh.union_all(
                tree.geometries.take(tree.query(cell, predicate="intersects"))
            ),
            32654,
        )
        sh.prepare(clear)
        choice = profile(cell, v["dem"], clear=clear)
        if choice["line"]:
            cells[i]["candidate"] = choice
            eligible.append(i)
    top = eligible[:20]
    print(
        "potential cells with screened lots",
        len(candidates),
        "nearest",
        top,
        flush=True,
    )
    folder = Path.home() / ".cache/snowrecon/story/access"
    access.sources(folder)
    table = access.build(
        folder,
        [
            (
                "p1-wholesite",
                [
                    [i, None, None, sh.geometry.mapping(opp.snow.mesh_cell(i))]
                    for i in top
                ],
            )
        ],
    )
    for i in top:
        cell = opp.snow.mesh_cell(i)
        x = cells[i]
        x["travel"] = getting_there(cell, table, i)
        track = core.to_metres(
            sh.LineString([p[:2] for p in x["candidate"]["line"][:2]]), 32654
        )
        clear = sh.union_all([pp[k] for k in ids if pp[k].intersects(cell)])
        x["outside_m"] = track.difference(core.to_metres(clear, 32654)).length
        x["length_m"] = track.length
        x["lots"] = [
            j
            for j, k in enumerate(ids)
            if pp[k].intersects(cell) and cell.intersection(pp[k]).area
        ]
    terrain["top"] = top
    terrain["count"] = len(eligible)
    dump(T / "context", terrain)


if __name__ == "__main__":
    with patch.object(core, "transformer", lru_cache(96)(core.transformer)):
        terrain()
        context()
