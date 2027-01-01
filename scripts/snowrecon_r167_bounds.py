"""Run 167. Proofs indexed by frozen one-based parcel tuples."""

from snowrecon_r167_census import *
from snowrecon_r160_native import files, acquire
from rasterio.features import geometry_mask


def cache():
    for path in sorted((Path.home() / ".cache/snowrecon").glob("r16*/17-*.png")):
        files.setdefault(path.stem.replace("-", "/"), path)


def first():
    ids, arr, p, *_ = load("graph167")
    cells = {}
    codes = []
    for g in arr:
        w, b, e, n = g.bounds
        ks = []
        for u in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
            for v in range(int(b * 120), int(n * 120) + 1):
                k = m.opp.snow.mesh_code((v + 0.5) / 120, 100 + (u + 0.5) / 80)
                if k not in cells:
                    cells[k] = sh.box(
                        100 + u / 80, v / 120, 100 + (u + 1) / 80, (v + 1) / 120
                    )
                if g.intersects(cells[k]):
                    ks.append(k)
        codes.append(ks)
    depths = m.opp.depths(set(cells), False, source="G02-12")
    save("snow167", (codes, depths))
    area = np.r_[0, sh.area(p)]
    snow = np.r_[
        -np.inf,
        [
            max(
                (depths.get(k) if depths.get(k) != None else np.inf for k in ks),
                default=np.inf,
            )
            for ks in codes
        ],
    ]
    w, s, e, n = np.vstack(([np.inf, np.inf, -np.inf, -np.inf], sh.bounds(p))).T
    tags = np.fromfile(T / "tags", "u1")
    state = np.where(tags, 0, 4).astype("u1")
    for start, a in batch():
        out = state[start : start + len(a)]
        out[(out == 4) & (area[a].sum(1) < 30000)] = 1
        idx = np.flatnonzero(out == 4)
        b = a[idx]
        x = e[b].max(1) - w[b].min(1) - 20
        y = n[b].max(1) - s[b].min(1) - 20
        out[idx[(np.minimum(x, y) < 0) | (np.hypot(x, y) < 300)]] = 2
        out[idx[(out[idx] == 4) & (snow[b].max(1) < 159.41)]] = 3
    print(np.bincount(state), flush=True)
    state.tofile(T / "initial")
    a = np.memmap(T / "sets.bin", "<u2", "r").reshape(-1, 5)
    ix = np.unique(a[state == 4])
    ix = ix[ix > 0] - 1
    cache()
    keys = {}
    for i in ix:
        l, t, r, b = m.lidar.tile_bounds(arr[i], 17)
        keys[int(i)] = [f"17/{x}/{y}" for x in range(l, r + 1) for y in range(t, b + 1)]
    save("keys167", keys)
    needed = set(itertools.chain(*keys.values()))
    print(
        len(ix),
        len(needed),
        len(needed - set(files)),
        sum(set(ks) <= files.keys() for ks in keys.values()),
        flush=True,
    )


def native(i):
    g = arr[i]
    ks = keys[i]
    missing = [k for k in ks if k not in files]
    if missing:
        return dict(missing=missing)
    raw, tf, _, _, _, inside, void = m.lidar.surface(g, masks=True)
    halo = geometry_mask(
        [m.core.to_metres(geo(p[i].buffer(18)), 3857)],
        raw.shape,
        tf,
        invert=True,
        all_touched=True,
    )
    vals = raw[halo]
    good = vals[np.isfinite(vals)]
    result = dict(
        haloVoid=len(vals) - len(good), inside=int(inside.sum()), void=int(void.sum())
    )
    if good.size:
        result.update(lo=float(good.min()), hi=float(good.max()))
    if d[i] > 1000 or not good.size:
        return result
    j, k = np.where(inside & ~void)
    z = raw[j, k]
    idx = np.argsort(z, kind="stable")
    for part in range(0, len(idx), 4096):
        a = idx[part : part + 4096]
        xy = m.core.transformer(3857, 32654)(*(tf * (k[a] + 0.5, j[a] + 0.5)))
        pts = sh.points(*xy)
        near, dist = tree.query_nearest(
            pts, max_distance=1000, return_distance=True, all_matches=False
        )
        if len(dist):
            t = near[0].argmin()
            u = near[0, t]
            pt = list(geo(pts[u]).coords[0])
            code = m.opp.snow.mesh_code(*pt[::-1])
            result.update(
                lowest=dict(
                    point=pt,
                    z=float(z[a[u]]),
                    road=float(dist[t]),
                    code=code,
                    snow=depths.get(code),
                )
            )
            break
    return result


def setup():
    global ids, arr, p, d, tree, refs, keys, depths
    ids, arr, p, d, *_ = load("graph167")
    tree, refs, _ = load("roads")
    keys = load("keys167")
    _, depths = load("snow167")
    cache()


def bounds():
    setup()
    guard()
    rows = read(T / "native167") if (T / "native167").exists() else {}
    for n, i in enumerate(keys):
        if rows.get(str(i), {}).get("inside") is None:
            rows[str(i)] = native(i)
        if n % 200 == 0:
            print(n, flush=True)
    write(T / "native167", rows)
    classify()


def classify():
    rows = {int(i) + 1: v for i, v in read(T / "native167").items()}
    state = np.fromfile(T / "initial", "u1")
    a = np.memmap(T / "sets.bin", "<u2", "r").reshape(-1, 5)
    pending = {}
    obs = []
    for j in np.flatnonzero(state == 4):
        v = [rows[i] for i in a[j] if i]
        missing = sorted(set(k for x in v for k in x.get("missing", [])))
        if missing:
            pending[int(j)] = missing
            continue
        z = [x for x in v if "hi" in x]
        gap = any(x["haloVoid"] for x in v)
        h = max(x["hi"] for x in z) - min(x["lo"] for x in z) if z else None
        state[j] = 5 if gap else 6 if h < 140 else 7
        if h != None:
            obs.append((h, int(j), gap))
    state.tofile(T / "state")
    print(np.bincount(state), sorted(obs, reverse=True)[:5], flush=True)
    save("obs", obs)
    if pending:
        queue = []
        while pending:
            single = Counter(v[0] for v in pending.values() if len(v) == 1)
            total = Counter(k for v in pending.values() for k in v)
            k = max(sorted(total), key=lambda k: (single[k], total[k]))
            queue.append([k, single[k], total[k]])
            pending = {
                i: [x for x in v if x != k] for i, v in pending.items() if v != [k]
            }
        print(len(queue), queue[:3], flush=True)
        write(T / "queue167", queue)


def download():
    queue = read(T / "queue167")
    guard()
    assert len(queue) <= 300
    cache()
    acquire([k for k, *_ in queue if k not in files])
    bounds()


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
