"""Terrain-first Run 146. Reuse immutable Run 145 identities."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr146")
import snowrecon_r145_measure as m
from snowrecon_r145_measure import *
from snowrecon_candidate_book import PIN
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_origin

pins = {}


@lru_cache(128)
def tile(x, y):
    k = f"15-{x}-{y}.png"
    for f in [
        r.path((15, x, y)),
        opp.scan.resorts.CACHE / k,
        opp.scan.routes.CACHE / k,
    ]:
        if f.exists() and f.stat().st_size:
            pins[f.name] = digest(f)
            return core.read_tile(f, japan=True)


@lru_cache(6)
def dsm(i, j):
    k = f"Copernicus_DSM_COG_10_N{j}_00_E{i}_00_DEM"
    f = Path("/tmp/book95") / (k + ".tif")
    assert digest(f) == PIN[k]
    pins[k] = PIN[k]
    with rasterio.open(f) as src:
        return src.read(1), src.transform


def coarse(g):
    h = core.from_metres(core.to_metres(g, 32654).buffer(18), 32654)
    w, s, e, n = h.bounds
    a, b = map(int, core.tile_xy(n, w, 15))
    c, d = map(int, core.tile_xy(s, e, 15))
    merc = core.to_metres(h, 3857)
    scale = 2 * math.pi * 6378137
    vals = []
    missing = False
    for x in range(a, c + 1):
        for y in range(b, d + 1):
            z = tile(x, y)
            if z is None:
                missing = True
                continue
            tf = from_origin(
                scale * (x / 32768 - 0.5),
                scale * (0.5 - y / 32768),
                scale / 2**23,
                scale / 2**23,
            )
            v = z[geometry_mask([merc], z.shape, tf, all_touched=True, invert=True)]
            missing |= not np.isfinite(v).all()
            vals.extend(v[np.isfinite(v)])
    fallback = missing or not vals
    if fallback:
        for i in range(int(w), int(e) + 1):
            for j in range(int(s), int(n) + 1):
                z, tf = dsm(i, j)
                x, y = map(math.floor, ~tf * (w, n))
                u, v = map(math.ceil, ~tf * (e, s))
                x, y = max(x, 0), max(y, 0)
                cut = z[y:v, x:u]
                if cut.size:
                    vals.extend(
                        cut[
                            geometry_mask(
                                [h],
                                cut.shape,
                                tf * tf.translation(x, y),
                                all_touched=True,
                                invert=True,
                            )
                        ]
                    )
    assert len(vals) and np.isfinite(vals).all()
    return [
        float(min(vals)),
        float(max(vals)),
        *core.to_metres(g, 32654).bounds,
        bool(fallback),
    ]


def bound(z):
    lo, hi, x, y, u, v = z[:6]
    length = min(1200, math.hypot(max(0, u - x - 20), max(0, v - y - 20)))
    rise = min(hi - lo, length * math.tan(math.radians(27)))
    return dict(
        relief=hi - lo,
        length=length,
        gain=rise,
        angle=min(27, math.degrees(math.atan2(rise, 300))),
    )


def controls():
    d = read(inp.CRB_STATION)
    parts = free.prev.parts_of(d)
    out = {}
    for a in d["rows"]:
        k = a["shape"][:12]
        if k.startswith(
            ("142aa46bd546", "0dbbaa5f22b6", "b611f24a", "15a79502001b", "f7d3736202f7")
        ):
            g = free.geometry(a, parts)
            b = bound(coarse(g))
            print(k, b, flush=True)
            assert (
                b["relief"] >= 145
                and b["length"] >= 300
                and b["gain"] >= 80
                and b["angle"] >= 8
            )
            out[k] = b
    assert len(out) == 5
    return out


def parts(d):
    pp = {}
    for code, t in d["towns"].items():
        if "sha" not in t:
            continue
        assert archive(code)[1]["sha256"] == t["sha"]
        parse(code)
        raw = pickle.loads((T / ("whole-" + code)).read_bytes())
        for g, p in raw:
            k = few.c.digest(g)
            if k in d["lots"] and d["lots"][k]["code"] == code:
                pp[k] = g
    assert len(pp) == len(d["lots"])
    return pp


def queues(d, v):
    ids, q, delta, w = split(d, v["envelopes"])
    checked = {tuple(x["group"]) for x in v["ledger"]}
    a = q[~w & (delta >= 145)]
    return (
        ids,
        np.array([x for x in a if tuple(x[x >= 0]) not in checked]),
        q[~w & np.isnan(delta)],
    )


def scan():
    d = read(CENSUS)
    v = read(RESULT)
    controls()
    ids, a, b = queues(d, v)
    assert (len(a), len(b)) == (34983, 552112)
    pp = parts(d)
    (T / "pp").write_bytes(pickle.dumps(pp))
    z = [coarse(pp[i]) for i in ids]
    dump(T / "coarse", dict(z=z, pins=pins))
    for q in (a, b):
        zz = np.array(z + [[np.inf, -np.inf, np.inf, np.inf, -np.inf, -np.inf, 0]])
        lo = zz[:, 0][q].min(axis=1)
        hi = zz[:, 1][q].max(axis=1)
        print(
            len(q),
            np.percentile(hi - lo, [0, 50, 95, 100]),
            (hi - lo >= 145).sum(),
            flush=True,
        )


def order():
    d = read(CENSUS)
    v = read(RESULT)
    ids, a, b = queues(d, v)
    pp = pickle.loads((T / "pp").read_bytes())
    z = np.array(
        read(T / "coarse")["z"]
        + [[np.inf, -np.inf, np.inf, np.inf, -np.inf, -np.inf, 0]]
    )
    stats = {}
    rows = []
    tiles = set()
    for lane, q in [("queued", a), ("void", b)]:
        h = z[:, 1][q].max(1) - z[:, 0][q].min(1)
        length = np.hypot(*np.maximum(0, z[q, 4:6].max(1) - z[q, 2:4].min(1) - 20).T)
        ok = (h >= 145) & (length >= 300)
        stats[lane] = dict(
            total=len(q),
            below=int((h < 145).sum()),
            short=int(((h >= 145) & ~ok).sum()),
            ready=int(ok.sum()),
        )
        for n in np.where(ok)[0]:
            group = tuple(int(i) for i in q[n] if i >= 0)
            g = sh.union_all([pp[ids[i]] for i in group])
            rows.append((-float(h[n]), min(belt.distances(g).values()), group, lane))
            w, t, e, l = lidar.tile_bounds(g, 17)
            tiles.update((17, x, y) for x in range(w, e + 1) for y in range(t, l + 1))
    rows.sort()
    assert len(set((a, b) for a, b, *_ in rows)) == len(rows)
    print(stats, len(tiles), sum(not native(k).exists() for k in tiles), flush=True)
    dump(T / "order", rows)
    dump(T / "stats", stats)
    dump(T / "tiles", sorted(tiles))


def init():
    global parts_list, rows, values
    core.transformer = lru_cache(96)(core.transformer)
    d = read(CENSUS)
    pp = pickle.loads((T / "pp").read_bytes())
    parts_list = [
        pp[i] for i in sorted(i for i, x in d["lots"].items() if not x["stop"])
    ]
    rows = read(T / "order")
    lidar.load = load
    values = {
        k: {c: x["mesh"][k] for c, x in d["rows"].items()} for k in climate.VINTAGES
    }


def geom(j):
    return sh.union_all([parts_list[i] for i in rows[j][2]])


@lru_cache(None)
def coverage(i):
    return lidar.surface(parts_list[i])[2]


@lru_cache(4)
def raw(bounds):
    # work() first checks all inside pixels of every member. Void tiles
    # outside the union remain NaN, as in lidar.surface.
    w, t, e, b = bounds

    def part(x, y):
        a = load(x, y, 17)
        return a if a is not None else np.full((256, 256), np.nan)

    size = 2 * math.pi * 6378137
    return (
        np.block([[part(x, y) for x in range(w, e + 1)] for y in range(t, b + 1)]),
        from_origin(
            size * (w / 2**17 - 0.5),
            size * (0.5 - t / 2**17),
            size / 2**25,
            size / 2**25,
        ),
        1,
    )


def work(j):
    for i in rows[j][2]:
        v = coverage(i)
        if v < 1:
            return ["void", i, v]
    g = geom(j)
    src = raw(lidar.tile_bounds(g, 17))
    if src[2] != 1:
        return ["void union", src[2]]
    x = fit(g, src)
    if "lines" in x:
        dump(T / f"lift-{j}", x)
        return [
            "fit",
            x["fit_count"],
            len(set(tuple(l["line"][0]) for l in x["lines"])),
        ]
    if "pending" in x:
        return [x["pending"]]
    return [
        x.get("constraint", x["reason"]),
        x["margin"],
        x.get("limit"),
        x.get("actual"),
    ]


def lifts():
    from concurrent.futures import ProcessPoolExecutor
    from collections import Counter

    c = Counter()
    with ProcessPoolExecutor(6, initializer=init) as pool:
        for start in range(0, len(read(T / "order")), 256):
            f = T / f"batch-{start}"
            if not f.exists():
                belt.guard()
                batch = list(
                    pool.map(work, range(start, min(44846, start + 256)), chunksize=5)
                )
                dump(f, batch)
            c.update(x[0] for x in read(f))
            print(start, c, flush=True)


def claims_by_rule(d):
    c = {i for i, x in d["lots"].items() if x["stop"] == "claimed"}
    rules = {}
    with patch.object(inp, "cached_payload", lambda p: inp.payload(p, read(p))):
        prior = read(inp.VIEW_FIRST)
        full = read(inp.CACHE_COMPLETE)["rows"]
        blocked = {x["fingerprint"] for x in read(inp.BACKLOG_105)["rows"]}
        rules["backlog 105 parent"] = {
            i for x in full if x["fingerprint"] in blocked for i in x["lots"]
        }
        rules["view-first pending"] = {
            i for x in prior["rows"] if x["gate"] == "dem1a_pending" for i in x["lots"]
        }
        rules["cache-complete rebuild"] = {
            i for x in full for i in x.get("lot_delta", {}).get("rebuilt", [])
        }
        rules["view-first prior inventory"] = few.view.claimed()[1]
        external = few.exclusions()
        for label, data in zip(
            [
                "view clear DEM1A",
                "ski-through",
                "backlog 105 sites",
                "backlog 106 sites",
            ],
            [*external, read(inp.BACKLOG_105), read(inp.BACKLOG_106)],
        ):
            rules[label] = {
                few.c.digest(belt.shape(p["geometry"]))
                for site in data["sites"]
                for p in site["map"]["parcels"]
            }
        rules["ski-through trials"] = {
            i
            for row in external[1]["rows"]
            for trial in row["trials"]
            for i in trial["ski_lots"]
        }
        growth = read(inp.LIFT_GROWTH)["seeds"]
        rules["lift growth"] = {i for x in growth for i in x["lots"]} | {
            p["fingerprint"]
            for x in growth
            for variant in x["variants"]
            for p in variant["added"]
        }
        rules["capacity"] = {
            p[0]
            for x in read(inp.CAPACITY_NEW_SITES)["sites"].values()
            for t in x["tiers"]
            for p in t["lots"]
        }
    out = {}
    for k, group in rules.items():
        out[k] = len(c & group)
        c -= group
    assert not c
    return out


def extras_init():
    global rows
    init()
    rows = read(T / "extra")


def extras():
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(3, initializer=extras_init) as pool:
        c = collections.Counter()
        for start in range(0, len(read(T / "extra")), 256):
            f = T / f"add-{start}"
            if not f.exists():
                belt.guard()
                dump(
                    f,
                    list(
                        pool.map(
                            extra_job, range(start, min(3095, start + 256)), chunksize=5
                        )
                    ),
                )
            c.update(x[0] for x in read(f))
            print(start, c, flush=True)


def extra_job(i):
    g = geom(i)
    x = fit(g, raw(lidar.tile_bounds(g, 17)))
    if "lines" in x:
        dump(T / f"lift-{44846+i}", x)
        return [
            "fit",
            x["fit_count"],
            len(set(tuple(l["line"][0]) for l in x["lines"])),
        ]
    if "pending" in x:
        return [x["pending"]]
    return [
        x.get("constraint", x["reason"]),
        x["margin"],
        x.get("limit"),
        x.get("actual"),
    ]


def refine():
    # A low coarse value alone cannot certify a native failure. Re-open
    # contradictory sets and inspect every missing lot inside its own boundary.
    init()
    d = read(CENSUS)
    v = read(RESULT)
    ids, u, w = queues(d, v)
    z = v["envelopes"]
    c = {
        str(i): coverage(int(i))
        for i in sorted(set(w.flatten()))
        if i >= 0 and not z[i]
    }
    dump(T / "void", c)
    for i, c in read(T / "void").items():
        if c < 1:
            continue
        g = parts_list[int(i)]
        h = core.from_metres(core.to_metres(g, 32654).buffer(18), 32654)
        arr, _, _, _, _, mask, _ = lidar.surface(h, masks=True)
        vals = arr[mask]
        z[int(i)] = [float(np.nanmin(vals)), float(np.nanmax(vals))]
    dump(T / "nativebounds", z)
    co = np.array(read(T / "coarse")["z"] + [[np.inf, -np.inf, 0, 0, 0, 0, 0]])
    nz = np.array([x or [np.nan, np.nan] for x in z] + [[np.inf, -np.inf]])
    extra = []
    for q, lane in [(u, "queued"), (w, "void")]:
        ch = co[:, 1][q].max(1) - co[:, 0][q].min(1)
        nh = nz[:, 1][q].max(1) - nz[:, 0][q].min(1)
        mask = (ch < 145) & (nh >= 145)
        print(
            lane,
            mask.sum(),
            ((ch < 145) & (nh < 145)).sum(),
            ((ch < 145) & np.isnan(nh)).sum(),
            flush=True,
        )
        for v, h in zip(q[mask], ch[mask]):
            group = [int(i) for i in v if i >= 0]
            g = sh.union_all([parts_list[i] for i in group])
            extra.append([-h, min(belt.distances(g).values()), group, lane])
    dump(T / "extra", sorted(extra))


def native_controls():
    v = read(RESULT)
    with patch.object(lidar, "load", belt.load):
        assert replay_controls() == v["controls"]
    x = v["cards"][0]
    g = sh.union_all([belt.shape(y) for y in x["members"]])
    with patch.object(lidar, "load", load):
        y = evaluate(g, False, depths(read(CENSUS)["rows"]))
        assert (
            y["station"]["median"] == 40.21836382551402
            and y["road"]["m"] == 1444.8541639190742
        )
    return dict(v["controls"], kyowa=[y["station"]["median"], y["road"]["m"]])


def measurements():
    return [
        x
        for prefix, n in [("batch", 44846), ("add", 3095)]
        for i in range(0, n, 256)
        for x in read(T / f"{prefix}-{i}")
    ]


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    T.mkdir(parents=True, exist_ok=True)
    belt.guard()
    with ProcessPoolExecutor(4) as pool:
        list(
            pool.map(parse, [c for c, x in read(CENSUS)["towns"].items() if "sha" in x])
        )
    with patch.object(core, "transformer", lru_cache(96)(core.transformer)):
        controls()
        queue(read(CENSUS))
        scan()
        order()
        native_controls()
        refine()
    lifts()
    extras()
