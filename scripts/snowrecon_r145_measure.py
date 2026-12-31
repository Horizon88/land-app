"""Native Run 145 replay."""

from snowrecon_r145 import *
import snowrecon_free_base as free
from snowrecon_free_base import lidar


def replay_controls():
    d = read(inp.CRB_STATION)
    a = next(x for x in d["rows"] if x["shape"].startswith("142aa46bd546"))
    g = free.geometry(a, free.prev.parts_of(d))
    line = free.lift_search(g, free.surface(g, a), free.prev.point(a))["lines"][0]
    assert (round(line["length_m"], 2), round(line["gain_m"], 2)) == (322.82, 136.31)
    hb = d["controls"]["HB-035"]
    h = belt.shape(hb["geometry"])
    v = belt.station_measurer(h, lidar.surface(h))(hb["recorded"]["point"])
    assert v["median"] == 120.2129897380309
    o = read(inp.OTARU_R142)
    x = o["rows"][0]
    g = sh.union_all([belt.shape(o["parcels"][i]["geometry"]) for i in x["lots"]])
    m = belt.station_measurer(g, lidar.surface(g))(x["point"])
    assert m["median"] == 179.4794851945877
    return dict(date=line, hb=v["median"], otaru=m["median"])


CACHE = Path.home() / ".cache/snowrecon/r145"


def native(k):
    f = CACHE / belt.tilefile(k).name
    return f if f.exists() else r.path(k)


def prepare():
    CACHE.mkdir(exist_ok=True, parents=True)
    keys = [tuple(map(int, k.split("/"))) for k in read(CENSUS)["keys"]]
    todo = [k for k in keys if not native(k).exists()]
    assert len(todo) + len(list(CACHE.glob("dem1a*"))) <= 3000

    def get(k):
        belt.guard()
        belt.download(k)
        belt.tilefile(k).replace(CACHE / belt.tilefile(k).name)

    with r.guard(), belt.ThreadPoolExecutor(4) as pool:
        list(pool.map(get, todo))
    return {"/".join(map(str, k)): digest(native(k)) for k in keys}


@lru_cache(96)
def load(x, y, z):
    f = native((z, x, y))
    return r.v.read(f, digest(f)) if f.exists() and f.stat().st_size else None


def envelopes(s):
    ids = sorted(i for i, (g, x) in s.items() if not x["stop"])
    out = []
    for j, i in enumerate(ids):
        g = s[i][0]
        # Mean resampling (<=5 m) followed by bilinear interpolation can never exceed
        # extrema in a two-cell diagonal halo plus the native pixel diagonal.
        h = core.to_metres(core.to_metres(g, 32654).buffer(18), 4326, 32654)
        raw, _, _, _, _, inside, _ = lidar.surface(h, masks=True)
        z = raw[inside]
        out.append(
            [float(z.min()), float(z.max())]
            if len(z) and np.isfinite(z).all()
            else None
        )
        if j % 500 == 0:
            print(j, flush=True)
    dump(T / "envelopes", out)


def queue(d):
    import itertools

    ids = sorted(i for i, x in d["lots"].items() if not x["stop"])
    areas = np.array([d["lots"][i]["area"] for i in ids])
    edges = {i: set(row) for i, row in enumerate(d["edges"])}
    gen = groups(edges)
    rows = []
    while True:
        b = list(itertools.islice(gen, 200000))
        if not b:
            break
        for n in range(1, 6):
            a = np.array([v for v in b if len(v) == n], dtype=np.int32)
            if not len(a):
                continue
            a = a[areas[a].sum(axis=1) >= 30000]
            if len(a):
                a.sort(axis=1)
                rows.append(np.pad(a, ((0, 0), (0, 5 - n)), constant_values=-1))
    q = np.vstack(rows)
    q = q[
        ~np.isin(q[:, 0], [int(k.split(",")[0]) for k in d["under"]])
        | np.array([",".join(map(str, a[a >= 0])) not in d["under"] for a in q])
    ]
    assert len(q) == sum(x[-1] for x in d["counts"] if x[-2] == "queue")
    np.save(T / "queue", q)


def split(d, z):
    ids = sorted(i for i, x in d["lots"].items() if not x["stop"])
    q = np.load(T / "queue.npy")
    z = np.array([x or [np.nan, np.nan] for x in z] + [[np.inf, -np.inf]])
    delta = z[:, 1][q].max(axis=1) - z[:, 0][q].min(axis=1)
    wide = np.array([d["lots"][i]["share"][0] < 0.5 for i in ids] + [False])[q].any(
        axis=1
    )
    return ids, q, delta, wide


def ordered(d, s):
    ids, q, delta, wide = split(d, read(T / "envelopes"))
    # Geodesic distance to the area centroid, matching belt.distances.
    p = np.array([s[i][0] for i in ids])
    c = sh.get_coordinates(sh.centroid(p))
    a = sh.area(p)
    terms = np.vstack([np.column_stack((a, c * a[:, None])), [0, 0, 0]])
    ii, jj = sh.STRtree(p).query(p, predicate="intersects")
    m = ii < jj
    m2 = sh.area(sh.intersection(p[ii[m]], p[jj[m]])) > 0
    geod = Geod(ellps="WGS84")
    for stage in (False, True):
        sets = q[(delta >= 145) & (wide == stage)]
        print(stage, len(sets), flush=True)
        vals = terms[sets].sum(axis=1)
        centres = vals[:, 1:] / vals[:, :1]
        pairs = set(zip(ii[m][m2], jj[m][m2]))
        for j, v in enumerate(sets):
            if any((i, k) in pairs for n, i in enumerate(v) for k in v[n + 1 :]):
                centres[j] = sh.union_all(p[v[v >= 0]]).centroid.coords[0]
        dist = np.array(
            [
                geod.inv(*centres.T, np.full(len(sets), x), np.full(len(sets), y))[2]
                for x, y in d["centres"].values()
            ]
        ).min(axis=0)
        order = dist.argsort(kind="stable")
        np.save(T / f"order-{stage}", sets[order])
        np.save(T / f"distance-{stage}", dist[order])


def rdcl_file(key):
    for f in (
        few.b.routes.CACHE / "gsi_rdcl" / (key + ".geojson"),
        CACHE.parent / "r144" / key.replace("/", "-"),
        CACHE / key.replace("/", "-"),
    ):
        if f.exists():
            return f
    return f


def road_keys(p, radius):
    x, y = core.transformer(4326, 32654)(*p)
    rect = core.to_metres(
        sh.box(x - radius, y - radius, x + radius, y + radius), 4326, 32654
    )
    w, s, e, n = rect.bounds
    a, b = map(int, core.tile_xy(n, w, 16))
    c, d = map(int, core.tile_xy(s, e, 16))
    return [f"16/{i}/{j}" for i in range(a, c + 1) for j in range(b, d + 1)]


@lru_cache(None)
def roads(key):
    f = rdcl_file(key)
    return (
        [
            (core.to_metres(belt.shape(x["geometry"]), 32654), x["properties"]["rdCtg"])
            for x in read(f)["features"]
            if x["geometry"]["type"] == "LineString"
            and few.b.scan.public_rdcl(x["properties"])
        ]
        if f.stat().st_size
        else []
    )


def acquire(key):
    f = rdcl_file(key)
    if f.exists():
        return
    belt.guard()
    try:
        raw = r.dem.fetch(few.b.scan.RDCL_URL.format(key))
    except r.HTTPError as e:
        if e.code != 404:
            raise
        raw = b""
    assert not raw or json.loads(raw)["type"] == "FeatureCollection"
    f.write_bytes(raw)


def road(p, online=False):
    point = core.to_metres(sh.Point(p), 32654)
    for rad in (1350, 2700, 5400, 10800):
        keys = road_keys(p, rad)
        todo = [k for k in keys if not rdcl_file(k).exists()]
        if todo:
            if not online or len(todo) + len(list(CACHE.glob("16-*"))) > 300:
                return None
            with r.guard(), belt.ThreadPoolExecutor(4) as pool:
                list(pool.map(acquire, todo))
        candidates = [
            (g.distance(point), k, i) for k in keys for i, (g, t) in enumerate(roads(k))
        ]
        if candidates:
            dist, k, i = min(candidates)
            if dist <= rad - 10:
                g, t = roads(k)[i]
                return dict(
                    m=dist,
                    margin=1000 - dist,
                    thin=abs(dist - 1000) <= 50,
                    kind=t,
                    point=list(
                        core.to_metres(
                            g.interpolate(g.project(point)), 4326, 32654
                        ).coords[0]
                    ),
                    keys=keys,
                )


def grade(ref):
    track = ref["path"]
    if len(track) < 2:
        return None
    x, y, h = np.array(track).T
    step = np.hypot(*np.diff(np.array(core.transformer(4326, 32654)(x, y)), axis=1))
    a = np.degrees(np.arctan2(-np.diff(h), step))
    idx = np.argsort(a)
    avg = float(np.average(a, weights=step))
    return dict(
        mean=avg,
        p90=float(a[idx[np.searchsorted(np.cumsum(step[idx]), step.sum() * 0.9)]]),
        warning=not 15 <= avg <= 25,
    )


@lru_cache(6)
def mosaic(bounds):
    from rasterio.transform import from_origin

    l, t, h, b = bounds
    src = [[load(x, y, 17) for x in range(l, h + 1)] for y in range(t, b + 1)]
    if any(z is None or not np.isfinite(z).all() for row in src for z in row):
        return
    size = 2 * math.pi * 6378137
    step = size / 2**25
    return (
        np.block(src),
        from_origin(size * (l / 2**17 - 0.5), size * (0.5 - t / 2**17), step, step),
        1,
    )


def surface(g):
    return mosaic(lidar.tile_bounds(g, 17)) or lidar.surface(g)


def fit(g, src):
    # No inherited base. Centroid breaks exact gain ties only.
    pt = list(g.centroid.coords[0])
    local = core.to_metres(g, 32654)
    inner = local.buffer(-10)
    lattice = free.lift.lattice(inner) if not inner.is_empty else []
    if len(lattice) < 2:
        return dict(
            reason="lattice points", limit=2, margin=2 - len(lattice), profiled=0
        )
    try:
        return free.lift_search(g, src, pt)
    except (AssertionError, KeyError):
        # Run 140 expected only long prequalified controls. The new pool
        # can fail the gain or average slope check before its first profile.
        grid, tf, _ = lidar.resample(g, *src[:2], 3)

        def height(xy):
            x, y = (~tf) * (xy[..., 0], xy[..., 1])
            return free.lift.map_coordinates(
                grid, [y - 0.5, x - 0.5], order=1, cval=np.nan
            )

        _, diag = free.lift.search(
            local,
            height,
            np.array(core.transformer(4326, 32654)(*pt)),
            diagnose="pairs",
        )
        assert not diag["pairs"]
        if "xy" not in diag:
            return dict(pending="profile void")
        a, b = np.array(diag["xy"])
        length = float(np.linalg.norm(a - b))
        gain = float(np.diff(height(np.array([a, b])))[0])
        avg = math.degrees(math.atan2(gain, length))
        for k, v, lo, hi in [
            ("length", length, 300, 1200),
            ("gain", gain, 80, np.inf),
            ("average", avg, 8, 27),
        ]:
            if not lo <= v <= hi:
                limit = lo if v < lo else hi
                return dict(
                    reason=k, actual=v, limit=limit, margin=abs(v - limit), profiled=0
                )
        raise


def evaluate(g, wide, values, online=False):
    assert r.gid(g) not in prior_ids()
    src = surface(g)
    if src[2] != 1:
        return dict(pending="native coverage", coverage=src[2])
    rep = fit(g, src)
    if "lines" not in rep:
        return rep
    measure = belt.station_measurer(g, src)
    seen = set()
    out = []
    for line in rep.pop("lines"):
        p = line["line"][0]
        if tuple(p) in seen:
            continue
        seen.add(tuple(p))
        base = snow(p, line["base_m"], "Shiribeshi", values)
        rd = road(p, online)
        if not rd:
            return dict(pending="road window incomplete", point=p, completed=len(out))
        q = measure(p)
        if "median" not in q:
            return dict(pending=q["reason"])
        votes = free.s.crb_station_votes(q)
        margins = {
            "median": q["median"] - 150,
            "p25": q["p25"] - 135,
            "votes": votes - 12,
            "road": rd["margin"],
        }
        limits = dict(median=150, p25=135, votes=12, road=1000)
        for k, v, floor in [
            ("live", base["mesh"]["G02-12"], base["required"]),
            ("lower", base["lower"], 159.41),
            ("lapse", base["lapse"], 149.41 if wide else 159.41),
        ]:
            if v is None:
                return dict(pending="missing snow")
            margins[k] = v - floor
            limits[k] = floor
        deficit = sum(max(0, -v) / limits[k] for k, v in margins.items())
        out.append(
            dict(
                line=line,
                base=base,
                road=rd,
                station=q,
                grade=grade(q["reference"]),
                votes=votes,
                margins=margins,
                deficit=deficit,
            )
        )
    best = min(
        out,
        key=lambda a: (
            a["deficit"],
            not a["grade"] or a["grade"]["warning"],
            -a["road"]["margin"],
        ),
    )
    return dict(
        rep,
        **best,
        bases=len(out),
        trials=[[x["base"]["point"], x["margins"]] for x in out],
    )


@lru_cache(None)
def prior_ids():
    return set(read(CENSUS)["prior"])


def start():
    global shapes, vals, seq, ids
    d, s = pickle.loads((T / "screen").read_bytes())
    ids = sorted(i for i, (g, x) in s.items() if not x["stop"])
    shapes = np.array([s[i][0] for i in ids])
    vals = {
        k: {c: x["mesh"][k] for c, x in d["rows"].items()} for k in climate.VINTAGES
    }
    seq = np.load(T / "order-False.npy")
    core.transformer = lru_cache(96)(core.transformer)
    lidar.load = load


def footprint(j):
    v = seq[j]
    return sh.union_all(shapes[v[v >= 0]])


def worker(j):
    p = T / f"rep-{j}"
    if p.exists():
        return read(p)
    return evaluate(footprint(j), False, vals)


def run():
    from concurrent.futures import ProcessPoolExecutor

    start()
    with ProcessPoolExecutor(5, initializer=start) as pool:
        for first in range(0, len(seq), 12):
            for j, x in enumerate(
                pool.map(worker, range(first, min(first + 12, len(seq)))), first
            ):
                if x.get("pending") == "road window incomplete":
                    x = evaluate(footprint(j), False, vals, True)
                    if x.get("pending") == "road window incomplete":
                        dump(
                            T / "boundary",
                            dict(
                                index=j,
                                needed=sum(
                                    not rdcl_file(k).exists()
                                    for k in road_keys(x["point"], 1350)
                                ),
                                **x,
                            ),
                        )
                        print("stop", j, x, flush=True)
                        return
                print(
                    j,
                    len(list(CACHE.glob("16-*"))),
                    x.get("deficit"),
                    x.get("pending"),
                    x.get("reason"),
                    flush=True,
                )
                dump(T / f"rep-{j}", x)


if __name__ == "__main__":
    import sys

    if "--prepare" in sys.argv:
        d = read(CENSUS)
        with patch.object(
            core, "transformer", lru_cache(96)(core.transformer)
        ), patch.object(lidar, "load", belt.load):
            replay_controls()
        dump(T / "pins", prepare())
        _, s = pickle.loads((T / "screen").read_bytes())
        with patch.object(
            core, "transformer", lru_cache(96)(core.transformer)
        ), patch.object(lidar, "load", load):
            envelopes(s)
        queue(d)
        ordered(d, s)
    run()
