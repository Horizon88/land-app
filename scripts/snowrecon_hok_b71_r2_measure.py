"""Survey-only native remeasurement and GSI road comparison."""

from snowrecon_hok_b71_r2 import *
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError

cache = old.cache.parent / "hok-b71-r2"
cache.mkdir(exist_ok=True)
pins2 = {}
requests = {}


@lru_cache(None)
def location(key):
    z, x, y = map(int, key.split("/"))
    if z == 17:
        f = old.native((z, x, y))
        if f.exists():
            return f
        name = m.belt.tilefile((z, x, y)).name
    else:
        f = old.rd(key)
        if f.exists() and (not f.stat().st_size or f.read_bytes().lstrip().startswith(b"{")):
            return f
        name = key.replace("/", "-")
    f = cache.parent / "r147" / name
    if f.exists():
        return f
    return cache / name


def get(key):
    old.guard()
    f = location(key)
    z, x, y = map(int, key.split("/"))
    url = (
        m.r.dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y)
        if z == 17
        else m.few.b.scan.RDCL_URL.format(key)
    )
    if f.exists() or f.with_suffix(".error").exists():
        return
    try:
        try:
            raw = m.r.dem.fetch(url, tries=2)
        except HTTPError as e:
            if e.code != 404:
                raise
            raw = b""
        if raw and not (
            raw.startswith(b"\x89PNG") if z == 17 else json.loads(raw)["type"] == "FeatureCollection"
        ):
            raise ValueError("unexpected format")
        f.write_bytes(raw)
    except Exception as e:
        f.with_suffix(".error").write_text(type(e).__name__ + " " + str(getattr(e, "code", "")))


def ensure(keys, online):
    keys = sorted(set(keys))
    if not keys:
        return True
    z = keys[0][:2]
    missing = [
        k for k in keys if not location(k).exists() and not location(k).with_suffix(".error").exists()
    ]
    limit = 3000 if z == "17" else 400
    spent = len(list(cache.glob("dem1a*" if z == "17" else "16-*"))) if online and missing else 0
    if missing and online and len(missing) + spent <= limit:
        with m.r.guard(), ThreadPoolExecutor(2) as pool:
            list(pool.map(get, missing))
    complete = True
    for k in keys:
        f = location(k)
        if f.exists():
            if k not in pins2:
                pins2[k] = m.digest(f)
        else:
            err = f.with_suffix(".error")
            requests[k] = err.read_text() if err.exists() else "budget" if online else "uncached"
            complete = False
    return complete


@lru_cache(None)
def window(k):
    _, x, y = map(int, k.split("/"))

    def ll(i, j):
        return (360 * i / 65536 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - j / 32768)))))

    return local(sh.box(*ll(x, y + 1), *ll(x + 1, y)))


def public(pt, online):
    # Prove the closest distance using a lower bound for every unvisited tile.
    p = local(sh.Point(pt))
    osm = osm_info(p)
    tested = []
    best = None
    for radius in (1350, 2700, 5400, 10800):
        todo = sorted((window(k).distance(p), k) for k in m.road_keys(pt, radius) if k not in tested)
        for i in range(0, len(todo), 2):
            keys = [k for low, k in todo[i : i + 2] if low <= (best[0] + 2 if best else radius)]
            if not keys:
                break
            if not ensure(keys, online):
                return dict(osm=osm, reason="road window incomplete", tested=tested, needed=keys)
            for k in keys:
                tested.append(k)
                for j, (g, kind) in enumerate(m.roads(k)):
                    dist = g.distance(p)
                    if best is None or dist < best[0]:
                        best = (dist, k, j)
        if best and best[0] <= radius - 10:
            dist, k, j = best
            g, kind = m.roads(k)[j]
            return dict(
                m=dist,
                excess=dist - 1000,
                kind=kind,
                osm=osm,
                point=list(geo(sh.ops.nearest_points(p, g)[1]).coords[0]),
                tested=tested,
                near=1000 < dist <= 1300,
                alignment=None,
                status=(
                    "public within limit"
                    if dist <= 1000
                    else "road near miss" if dist <= 1300 else "road over 1300"
                ),
            )
    return dict(osm=osm, reason="beyond window", tested=tested)


def init():
    m.native = lambda key: location("/".join(map(str, key)))
    m.rdcl_file = location
    m.lidar.load = m.load
    m.roads.cache_clear()
    old.d = read(CENSUS)


targets = {
    k: v["point"]
    for k, v in read(m.inp.VIEW_FIRST)["targets"].items()
    if k in ("niseko", "rusutsu", "furano", "yotei")
}


def views():
    from snowrecon_resorts import GEOD

    items = read(T / "triples")
    points = sh.get_coordinates(geo(sh.points([x["base"] for x in items])))
    heights = np.array([x["z"] for x in items])
    dem = np.block([[dsm(i, j)[0] for i in [140, 141, 142]] for j in [43, 42]])
    margins = [{} for x in items]
    for name, (lon, lat, h) in targets.items():
        az, _, length = GEOD.inv(*points.T, np.full(len(items), lon), np.full(len(items), lat))
        for start in range(0, len(items), 64):
            ids = np.arange(start, min(start + 64, len(items)))
            offsets = np.arange(30, max(length[ids]), 30)
            a, b = np.nonzero(offsets[None, :] < length[ids, None])
            ix = ids[a]
            ds = offsets[b]
            x, y, _ = GEOD.fwd(*points[ix].T, az[ix], ds.astype(float))
            col = ((x - 140) * 3600).astype(int)
            row = ((44 - y) * 3600).astype(int)
            assert (col >= 0).all() and (col < 10800).all() and (row >= 0).all() and (row < 7200).all()
            eye = heights[ix] + 1.7
            gap = (
                eye
                + (h - eye) * ds / length[ix]
                - dem[row, col]
                - 0.87 * ds * (length[ix] - ds) / (2 * 6371000)
            )
            result = np.full(len(ids), np.inf)
            np.minimum.at(result, a, gap)
            for i, r in zip(ids, result):
                margins[i][name] = float(r) if math.isfinite(r) else None
        print(name, flush=True)
    for v, p, mm in zip(items, points, margins):
        v["point"] = p.tolist()
        v["km"] = m.belt.distances(sh.Point(p))
        v["view"] = dict(
            clear=[k for k, n in mm.items() if n is not None and n >= m.inp.MIN_VIEW_CLEARANCE_M],
            margins=mm,
        )
    dump(T / "ranked", items)


def rank(item):
    return (
        int(min(item["km"].values()) // 10),
        -item["bound"],
        not 15 <= item["grade"] <= 25,
        not item["view"]["clear"],
        -max((n for n in item["view"]["margins"].values() if n is not None), default=-math.inf),
    )


def cover_rows(items, results):
    prior_ids = m.previous() | {x["id"] for x in read(OUT)["ledger"] if "id" in x}
    by = {}
    for j in sorted(range(len(items)), key=lambda j: rank(items[j])):
        for row in results[j].get("choices", []):
            g = old.shape(row)
            key = m.r.gid(g)
            if key not in by:
                by[key] = dict(row=row, triples=[], previous=key in prior_ids)
            by[key]["triples"].append(j)
    return by


def native_cover(row, online):
    g = old.shape(row)
    keys = old.dem_keys(g)
    if not ensure(keys, online):
        return dict(stage="unmeasured", needed=len(keys))
    raw = m.surface(g)
    if raw[2] != 1:
        return dict(stage="void", coverage=raw[2])
    with patch.object(old, "reach", lambda p: None):
        x = old.measure(row)
    if "trials" in x:
        for t in x["trials"]:
            if t["stage"] == "road pending":
                t.pop("keys")
                road = t["road"] = public(t["point"], online)
                if "m" in road:
                    t["stage"] = (
                        old.check_return(t["median"], t["p25"], t["votes"])
                        if road["m"] <= 1000
                        else road["status"]
                    )
        x["stage"] = max(
            (t["stage"] for t in x["trials"]),
            key=[
                "return",
                "snow",
                "road over 1300",
                "road near miss",
                "road pending",
                "discretion",
                "pass",
            ].index,
        )
        q = m.belt.station_measurer(g, raw)(x["line"]["line"][0])
        chosen = x["trials"][x["selected"]]
        assert (q["median"], q["p25"]) == (chosen["median"], chosen["p25"])
        x.update(station=q, grade=m.grade(q["reference"]))
    return x


def measure_covers(online):
    setup()
    init()
    old.batch.compile_solver()
    by = cover_rows(read(T / "ranked"), read(T / "covers"))
    print("unique", len(by), flush=True)
    for key, v in by.items():
        if v["previous"]:
            v.update(stage="previous")
        else:
            v.update(native_cover(v["row"], online))
        print(key[:12], v["stage"], flush=True)
        dump(T / "measured", by)
    dump(T / "measured", by)
    dump(T / "coverpins", dict(pins=pins2, requests=requests))


def frontier(items):
    return sorted(range(len(items)), key=lambda i: (-items[i]["drop"], rank(items[i]), i))[:20]


def road_front(online):
    init()
    items = read(T / "ranked")
    out = {}
    for j in frontier(items):
        x = items[j]
        p = x["point"]
        r = public(p, online)
        print(j, r.get("m"), r["osm"]["m"], len(list(cache.glob("16-*"))), flush=True)
        out[str(j)] = r
    dump(T / "front", dict(data=out, pins=pins2, requests=requests))


def samples(x):
    b = np.array(x["base"])
    delta = np.array(x["end"]) - b
    perp = 10 * delta[::-1] * [1, -1] / np.linalg.norm(delta)
    lift = b + np.linspace(0, 1, int(x["length"] / 30) + 1)[:, None] * delta
    pts = np.vstack((lift, lift - perp, lift + perp, np.array(x["path"])))
    lon, lat = core.transformer(32654, 4326)(*pts.T)
    px = (lon + 180) * (2**25 / 360)
    py = (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) * 2**24
    return px.astype(int), py.astype(int), len(lift)


def profile(x):
    a, b, n = samples(x)
    z = np.full(len(a), np.nan)
    for i, j in set(zip(a // 256, b // 256)):
        key = f"17/{i}/{j}"
        if key not in pins2:
            continue
        tile = m.load(int(i), int(j), 17)
        if tile is not None:
            mask = (a // 256 == i) & (b // 256 == j)
            z[mask] = tile[b[mask] % 256, a[mask] % 256]
    r = dict(total=len(z), missing=int(np.isnan(z).sum()))
    if np.isfinite(z[3 * n + x["run"]]) and np.isfinite(z[-1]):
        r["drop"] = z[-1] - z[3 * n + x["run"]]
    if np.isfinite(z[0]):
        r["base"] = z[0]
    if np.isfinite(z[: 3 * n]).all():
        pitch = np.degrees(np.arctan(np.diff(z[:n]) / 30))
        r.update(
            gain=z[n - 1] - z[0],
            pitch=[float(pitch.min()), float(pitch.max())],
            cross=math.degrees(math.atan(max(abs(z[n : 2 * n] - z[2 * n : 3 * n])) / 20)),
        )
    return r


def native_lines(online):
    init()
    items = read(T / "ranked")
    chosen = frontier(items)
    seq = chosen + [
        j for j in sorted(range(len(items)), key=lambda j: rank(items[j])) if j not in chosen
    ]
    todo = {}
    for j in seq:
        a, b, _ = samples(items[j])
        keys = {f"17/{i}/{t}" for i, t in zip(a // 256, b // 256)}
        todo.update(dict.fromkeys(sorted(keys)))
        if len(todo) >= 120 or j == seq[-1]:
            for k in sorted(todo):
                if location(k).exists():
                    ensure([k], False)
            missing = [k for k in todo if k not in pins2]
            count = 3000 - len(list(cache.glob("dem1a*")))
            if online and count > 0:
                ensure(missing[:count], True)
            todo.clear()
            print(j, len(pins2), len(list(cache.glob("dem1a*"))), flush=True)
    out = []
    for j, x in enumerate(items):
        a, b, n = samples(x)
        missing = {f"17/{i}/{t}" for i, t in zip(a // 256, b // 256)} - pins2.keys()
        if missing:
            out.append(dict(reason="uncached at budget", keys=len(missing)))
        else:
            out.append(profile(x))
    dump(T / "profiles", dict(data=out, pins=pins2, requests=requests))
