"""Run 135 • read-only comparison. Only missing GSI elevation tiles can use the network."""

import argparse, csv, hashlib, itertools, json, math, os, shutil, socket, subprocess
from pathlib import Path
from collections import Counter, defaultdict
from functools import lru_cache
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
import numpy as np
import shapely as sh
from shapely.geometry import shape, mapping
import snowrecon_p1_wholesite as p
from snowrecon_p1_wholesite import core, lidar, view, ROOT, b, v, inputs
import snowrecon_return_scale as scale
import snowrecon_dem as dem

D = ROOT / "docs"
T = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr135"))
T.mkdir(exist_ok=True)
TOP = {"N44-10": "01514", "SR-OSA-B01": "01425", "MP-01": "01233", "N44-04": "01439"}
AKA = "R93-1a6410910877"
PREV = "d998ac3225e86b99489ba11e6390f72d6841f346"
NAME = "snowrecon_return_definition"


def read(n):
    return json.loads((D / ("snowrecon_" + n + ".json")).read_bytes())


def save(path, d):
    path.write_text(
        json.dumps(d, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    )


def space():
    if len(list(T.glob("dem*.png"))) > 3300:
        raise RuntimeError("scratch limit")
    if shutil.disk_usage("/").free < 5.45 * 2**30:
        raise RuntimeError("disk guard")


def guard():
    get = socket.getaddrinfo

    def check(host, *args, **kw):
        if host != "cyberjapandata.gsi.go.jp":
            raise RuntimeError("offline " + str(host))
        return get(host, *args, **kw)

    return patch.object(socket, "getaddrinfo", check)


def plots():
    return {
        f["properties"]["id"]: shape(f["geometry"])
        for f in json.loads((D / "snowrecon_plots.geojson").read_bytes())["features"]
    }


def keys(g, z):
    a, b, c, d = lidar.tile_bounds(g, z)
    return {(z, x, y) for x in range(a, c + 1) for y in range(b, d + 1)}


def layer(z):
    return "dem1a_png" if z == 17 else "dem5a_png"


def path(k):
    z, x, y = k
    file = f"{layer(z)}-{z}-{x}-{y}.png"
    cached = (
        view.native_path(f"{z}/{x}/{y}") if z == 17 else Path("/tmp/bst125/dem") / file
    )
    return cached if cached.is_file() else T / file


def fetch(k):
    z, x, y = k
    f = path(k)
    if not f.exists():
        space()
        try:
            raw = dem.fetch(dem.GSI.format(layer=layer(z), z=z, x=x, y=y))
        except HTTPError as e:
            if e.code != 404:
                raise
            raw = b""
        f.write_bytes(raw)
    return k, view.digest(f) if f.stat().st_size else "404"


manifest = {}
LIMIT = 3000


def reserve(ks, online=True):
    todo = sorted(set(ks) - manifest.keys())
    for z, limit in [(17, LIMIT), (15, 200)]:
        n = len(list(T.glob(layer(z) + "-*.png")))
        missing = [k for k in todo if k[0] == z and not path(k).exists()]
        if not online or n + len(missing) > limit:
            todo = [k for k in todo if k not in set(missing)]
    with ThreadPoolExecutor(6) as pool:
        manifest.update(pool.map(fetch, todo))
    return all(k in manifest for k in ks)


@lru_cache(120)
def tile(x, y, z, layer="dem1a_png"):
    k = z, x, y
    if manifest[k] == "404":
        return None
    return v.read(path(k), manifest[k])


def coverage():
    fs = plots()
    for i in TOP:
        g = fs[i]
        for z in (17, 15):
            ks = keys(g, z)
            assert reserve(ks)
            src = lidar.surface(g, layer(z))
            print(i, z, len(ks), src[2:], flush=True)
            if src[2] == 1:
                break


def corridors():
    rows = read("return_scale")["samples"]
    fn = T / "ways.json"
    if not fn.exists():
        ids = {r["way"] for r in rows}
        data = {str(k): mapping(g) for k, *_, g in scale.inventory() if k in ids}
        assert len(data) == len(ids)
        save(fn, data)
    ways = json.loads(fn.read_bytes())
    return [(r, shape(ways[str(r["way"])])) for r in rows]


def archives():
    fs = plots()
    for i, code in TOP.items():
        if (T / (i + ".json")).exists():
            continue
        space()
        (pin,) = [
            r
            for r in json.loads((ROOT / "scripts/snowrecon_moj2026.json").read_bytes())
            if Path(r["url"]).name.startswith(code + "-")
        ]
        f = v.CACHE / Path(pin["url"]).name
        assert view.digest(f) == pin["sha256"]
        g = fs[i]
        crs = core.local_crs(g)
        local = core.to_metres(g, crs)
        rows = []
        for lot, ref in b.whole_lots(v.fringe.stream(f)):
            if not sh.dwithin(g, lot, 0.0005):
                continue
            m = core.to_metres(lot, crs)
            dist = m.distance(local)
            if dist > 30:
                continue
            a = m.intersection(local).area
            rows.append(
                dict(
                    hash=p.c.digest(lot),
                    geometry=mapping(lot),
                    ref={k: ref.get(k) for k in ("所在", "地番")},
                    gap=dist,
                    area=m.area,
                    overlap=a,
                    iou=a / (local.area + m.area - a),
                )
            )
        print(
            i,
            len(rows),
            sorted([(round(r["iou"], 4), r["ref"]) for r in rows], key=lambda r: -r[0])[
                :6
            ],
            flush=True,
        )
        save(T / (i + ".json"), dict(pin=pin["sha256"], lots=rows))


import ctypes
from scipy import ndimage
from rasterio.features import rasterize, shapes
from rasterio.transform import from_origin

VECTORS = [
    (5, 0),
    (4, 3),
    (3, 4),
    (0, 5),
    (-3, 4),
    (-4, 3),
    (-5, 0),
    (-4, -3),
    (-3, -4),
    (0, -5),
    (3, -4),
    (4, -3),
]
GRID = list(itertools.product((7, 8, 9), (2, 3, 4), (10, 12)))
DEFAULT = (8, 3, 10)
STRICT = (10, 0, 15)


def key(q):
    return "D1" if q == STRICT else "D2" if q == DEFAULT else "-".join(map(str, q))


def compile_solver():
    if Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk").exists():
        os.environ.setdefault(
            "SDKROOT", "/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk"
        )
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-shared",
            "-fPIC",
            "-O3",
            str(Path(__file__).with_name("snowrecon_return_paths.cpp")),
            "-o",
            str(T / "build.so"),
        ],
        check=True,
    )
    (T / "build.so").replace(T / "path.so")


@lru_cache(None)
def solver():
    if not (T / "path.so").exists():
        compile_solver()
    lib = ctypes.CDLL(str(T / "path.so"))
    I = ctypes.c_int
    P = ctypes.c_void_p
    lib.solve.argtypes = [I, I, P, P, P, I, I, I, I, P, P]
    return lib.solve


def graph(local):
    # World-anchored nodes. Only edges near the perimeter require a GEOS test.
    w, s, e, n = local.bounds
    x, y = math.floor(w / 2) * 2 - 12, math.ceil(n / 2) * 2 + 12
    tf = from_origin(x - 1, y + 1, 2, 2)
    mask = rasterize(
        [local], out_shape=(int((y - s) / 2) + 8, int((e - x) / 2) + 8), transform=tf
    ).astype(bool)
    # Rasterising just centre membership can miss narrow holes and seams.
    boundary = rasterize(
        [local.boundary], out_shape=mask.shape, transform=tf, all_touched=True
    ).astype(bool)
    interior = ~ndimage.binary_dilation(boundary, iterations=8)
    bits = np.zeros(mask.shape, "uint16")
    sh.prepare(local)
    for i, (dx, dy) in enumerate(VECTORS):
        ok = mask & np.roll(mask, (-dy, -dx), (0, 1))
        r, c = np.where(ok & ~interior)
        xy = np.stack((x + c * 2, y - r * 2), axis=1)
        lines = sh.linestrings(np.stack((xy, xy + [2 * dx, -2 * dy]), axis=1))
        ok[r, c] = sh.covers(local, lines)
        bits[ok] |= 1 << i
    r, c = np.where(mask)
    return bits, np.stack((x + c * 2, y - r * 2), axis=1), r, c


def solve(gr, grid, dst, params, trace=False):
    bits, xy, r, c = gr
    u, v = ~dst * tuple(xy.T)
    z = np.full(bits.shape, np.nan)
    z[r, c] = ndimage.map_coordinates(grid, [v - 0.5, u - 0.5], order=1, mode="nearest")
    idx = np.flatnonzero(np.isfinite(z))
    order = idx[np.argsort(-z.flat[idx])].astype("int32")
    out = np.empty(len(idx) + 1, "int32") if trace else None
    results = {}
    for q in params:
        credit = ctypes.c_double()
        length = solver()(
            z.size,
            z.shape[1],
            z.ctypes.data,
            bits.ctypes.data,
            order.ctypes.data,
            len(order),
            *q,
            out.ctypes.data if trace else None,
            ctypes.byref(credit),
        )
        row = dict(m=credit.value)
        if trace and length:
            a, b = np.unravel_index(out[:length][::-1], z.shape)
            row.update(
                length=(length - 1) * 10,
                xyz=np.column_stack(
                    (xy[0, 0] + 2 * (b - c[0]), xy[0, 1] - 2 * (a - r[0]), z[a, b])
                ),
            )
        results[key(q)] = row
    return results


def evaluate(g, src, params, detail=False, steps=(2, 3, 4, 5), origins=4):
    crs = core.local_crs(g)
    gr = graph(core.to_metres(g, crs))
    values = defaultdict(list)
    paths = {}
    for step, off in itertools.product(steps, lidar.OFFSETS[:origins]):
        z, dst, inside = lidar.resample(g, *src[:2], step, off)
        trace = detail and step == 3 and off == (0, 0)
        if src[2] == 1:
            metrics, span = lidar.diagnose(z, inside, step)
            if metrics:
                values["D0"].append(span)
                values["steep"].append(float(metrics["steep_max_run_m"]))
        for k, r in solve(gr, z, dst, params, trace).items():
            values[k].append(r["m"])
            if trace and "xyz" in r:
                xyz = r.pop("xyz")
                r["points"] = np.column_stack(
                    (*core.transformer(crs, 4326)(*xyz[:, :2].T), xyz[:, 2])
                ).tolist()
                paths[k] = r
    return {k: lidar.summary(a) for k, a in values.items()}, paths


def calibration():
    results = []
    for r, g in corridors():
        space()
        file = T / str(r["way"])
        assert reserve(keys(g, 17))
        if not file.exists():
            src = lidar.surface(g)
            assert src[4] == r["dem"], r["way"]
            scores, _ = evaluate(g, src, [STRICT] + GRID)
            assert abs(scores["D0"]["median"] - r["m0"]["median"]) < 1e-6
            save(file, {k: [v["median"], v["p25"]] for k, v in scores.items()})
        results.append(
            dict(way=r["way"], group=r["group"], scores=json.loads(file.read_bytes()))
        )
        print(len(results), r["way"], results[-1]["scores"]["D2"], flush=True)
    return results


@lru_cache(None)
def whole():
    return read("p1_wholesite")


@lru_cache(None)
def previous():
    digest = "4c82b868e90b3c75d7c3b3c604a87d6ff933b6de4c85c83dad34bfbfba736c71"
    current = D / "snowrecon_p1_bnb.json"
    raw = (
        current.read_bytes()
        if current.exists() and view.digest(current) == digest
        else subprocess.check_output(
            ["git", "show", PREV + ":docs/snowrecon_p1_bnb.json"],
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
        )
    )
    if p.sha(raw) != digest:
        raise ValueError("Run 134 evidence changed")
    return json.loads(raw)


def assembly(lots):
    return sh.union_all([shape(whole()["lots"][k]["geometry"]) for k in lots])


def aka():
    site = whole()["sites"][AKA]
    best = next(iter(previous()["sites"][AKA]["display"].values()))
    return [site["lots"], site["blocks"][site["improvements"][0]]["lots"], best["lots"]]


def recheck():
    import snowrecon_route_layers as rl

    for ids in aka():
        g = assembly(ids)
        assert reserve(keys(g, 17))
        src = lidar.surface(g)
        print(ids, src[2:], flush=True)
        ev = {}
        m = lidar.msr(g, source=src, evidence=ev)
        crs = core.local_crs(g)
        print(
            m["return_msr"]["median"],
            m["return_msr"]["p25"],
            rl.strips(
                rl.descent(ev["grid"], ev["return_mask"], ev["dst"]), "natural", crs, []
            ),
            flush=True,
        )
        sc, lines = evaluate(g, src, [STRICT, DEFAULT], True)
        print([(k, v["median"], v["p25"]) for k, v in sc.items()], flush=True)
        save(T / ("aka" + str(len(ids))), [sc, lines])


def catalog():
    for name, args in [("scores", ["--score-snapshot"]), ("layouts", [])]:
        if not (T / name).exists():
            save(
                T / name,
                json.loads(
                    subprocess.check_output(
                        ["node", "scripts/research_inventory.cjs", "--original-screen", *args]
                    )
                ),
            )
    fs = {
        f["properties"]["id"]: shape(f["geometry"])
        for f in json.loads((ROOT / "data/snowrecon_outlines.geojson").read_bytes())[
            "features"
        ]
    }
    fs.update(plots())
    for deck, (label, rows) in zip(
        json.loads((T / "scores").read_bytes()),
        json.loads((T / "layouts").read_bytes()),
    ):
        assert deck["id"] == label and len(rows) == len(deck["options"])
        for opt, row in zip(deck["options"], rows):
            i = opt["id"]
            g = None
            if opt["country"] == "Japan" and label != "north44":
                g = shape(row[3]) if row[3] else fs.get(i)
                if g is not None:
                    g = sh.union_all(
                        [q for q in sh.get_parts(sh.make_valid(g)) if q.area]
                    )
            yield label, i, opt, g
    for i, s in whole()["sites"].items():
        yield "P1", i, s, assembly(s["lots"])
        for k in s["improvements"]:
            q = s["blocks"][k]
            yield "Run133", i + "/" + k, q, assembly(q["lots"])
    for i, s in previous()["sites"].items():
        for k in s["kept"]:
            q = s["tested"][k]
            yield "Run134", i + "/" + k, q, assembly(q["lots"])


def gid(g):
    return hashlib.sha256(sh.normalize(g).wkb).hexdigest()


def measure_one(job):
    g, known = job
    manifest.update(known)
    space()
    with guard(), patch.object(lidar, "load", tile), patch.object(
        core, "transformer", lru_cache(64)(core.transformer)
    ):
        src = lidar.surface(g)
        res = {"surface": src[4], "coverage": src[2]}
        if src[2] == 1:
            m, _ = evaluate(g, src, [STRICT, DEFAULT])
            res.update(
                {
                    k: [v["median"], v["p25"]]
                    for k, v in m.items()
                    if len(v["estimates"]) == 16
                }
            )
        save(T / ("m" + gid(g)), res)
    return gid(g)


def bulk(workers=1):
    from concurrent.futures import ProcessPoolExecutor

    found = {}
    for label, i, o, g in catalog():
        if g is not None and g.area and i not in TOP:
            found[gid(g)] = g
    print("unique", len(found), flush=True)
    jobs = []
    for k, g in found.items():
        ks = keys(g, 17)
        if len(ks) > 600 or k in joint():
            continue
        if not reserve(ks, False):
            continue
        if not (T / ("m" + k)).exists():
            jobs.append((g, {j: manifest[j] for j in ks}))
    print("ready", len(jobs), flush=True)
    with ProcessPoolExecutor(workers) as pool:
        for n, k in enumerate(pool.map(measure_one, jobs)):
            if n % 10 == 0:
                print(n, k[:9], flush=True)


def fallback(g):
    """Keep alternate GSI sources separate. Never fill an elevation void."""
    logs = []
    for name, z in [
        ("dem5a_png", 15),
        ("dem5b_png", 15),
        ("dem5c_png", 15),
        ("dem_png", 14),
    ]:
        ks = keys(g, z)

        def read_alt(x, y, unused, lyr=None):
            f = (
                path((z, x, y))
                if name == "dem5a_png"
                else T / f"{name}-{z}-{x}-{y}.png"
            )
            if not f.exists():
                space()
                if len(list(T.glob("dem5*.png"))) >= 200:
                    raise ValueError("5m limit")
                try:
                    raw = dem.fetch(dem.GSI.format(layer=name, z=z, x=x, y=y))
                except HTTPError as exc:
                    if exc.code != 404:
                        raise
                    raw = b""
                f.write_bytes(raw)
            if not f.stat().st_size:
                return None
            return core.read_tile(f, japan=True)

        with patch.object(lidar, "load", read_alt):
            if z == 14:
                bounds = lidar.tile_bounds(g, z)
                # The shared surface routine uses z15 for DEM5. Build a separate z14 mosaic.
                from rasterio.transform import from_origin

                left, top, right, bottom = bounds
                tiles = [
                    [read_alt(x, y, z) for x in range(left, right + 1)]
                    for y in range(top, bottom + 1)
                ]
                raw = np.block(
                    [
                        [
                            t if t is not None else np.full((256, 256), np.nan)
                            for t in row
                        ]
                        for row in tiles
                    ]
                )
                size = 2 * math.pi * 6378137
                pixel = size / 2 ** (z + 8)
                src = from_origin(
                    size * (left / 2**z - 0.5), size * (0.5 - top / 2**z), pixel, pixel
                )
                mask = rasterize(
                    [core.to_metres(g, 3857)], out_shape=raw.shape, transform=src
                ).astype(bool)
                val = raw[mask]
                source = (
                    raw,
                    src,
                    float(np.isfinite(val).mean()),
                    (
                        float(np.nanmax(val) - np.nanmin(val))
                        if np.isfinite(val).any()
                        else None
                    ),
                    p.sha(raw.tobytes()),
                )
            else:
                source = lidar.surface(g, name)
        logs.append(
            dict(
                layer=name,
                coverage=source[2],
                tiles={
                    f"{z}/{x}/{y}": view.digest(f) if f.stat().st_size else "404"
                    for _, x, y in sorted(ks)
                    for f in [
                        (
                            path((z, x, y))
                            if name == "dem5a_png"
                            else T / f"{name}-{z}-{x}-{y}.png"
                        )
                    ]
                },
            )
        )
        if source[2] == 1:
            return source, logs
    return None, logs


def roads():
    import osmium

    path = scale.batch.routes.CACHE / "osm/hokkaido.osm.pbf"
    data = read("score_roads")
    assert view.digest(path) == data["inputs"]["hokkaido.osm.pbf"]
    ids = {data["roads"][i]["way"]: i for i in TOP}
    out = {}
    for w in (
        osmium.FileProcessor(str(path))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
    ):
        if w.id in ids:
            i = ids[w.id]
            out[i] = dict(
                **data["roads"][i],
                geometry=mapping(sh.LineString([(n.lon, n.lat) for n in w.nodes])),
            )
            if len(out) == len(ids):
                break
    assert len(out) == 4
    save(T / "roads", out)


def topmeasure():
    for i in ["SR-OSA-B01", "N44-04", "N44-10", "MP-01"]:
        space()
        if (T / ("score" + i)).exists():
            continue
        g = plots()[i]
        assert reserve(keys(g, 17))
        src = lidar.surface(g)
        logs = []
        if not src[2]:
            src, logs = fallback(g)
        print(i, [(l["layer"], l["coverage"]) for l in logs], flush=True)
        if src is None:
            raise ValueError(i)
        scores, paths = evaluate(g, src, [STRICT, DEFAULT], True)
        save(
            T / ("score" + i),
            dict(scores=scores, paths=paths, logs=logs, relief=src[3]),
        )
        print(i, [(k, r["median"]) for k, r in scores.items()], flush=True)


def saddle(z, mask, tf, crs):
    """Minimum total uphill on a four-connected high-to-low crossing of D0."""
    import heapq

    if not mask.any():
        return None
    a = tuple(np.unravel_index(np.where(mask, z, -np.inf).argmax(), z.shape))
    b = tuple(np.unravel_index(np.where(mask, z, np.inf).argmin(), z.shape))
    queue = [(0.0, 0, a)]
    cost = {a: (0.0, 0)}
    prev = {}
    while queue:
        rise, n, u = heapq.heappop(queue)
        if u == b:
            break
        if cost[u] != (rise, n):
            continue
        y, x = u
        for t in ((y, x + 1), (y, x - 1), (y + 1, x), (y - 1, x)):
            if not mask[t]:
                continue
            trial = (rise + max(0.0, z[t] - z[u]), n + 1)
            if trial < cost.get(t, (math.inf, 0)):
                cost[t] = trial
                prev[t] = u
                heapq.heappush(queue, (*trial, t))
    route = [b]
    while route[-1] != a:
        route.append(prev[route[-1]])
    y, x = np.array(route[::-1]).T
    xyz = np.column_stack(
        (*core.transformer(crs, 4326)(*(tf * (x + 0.5, y + 0.5))), z[y, x])
    )
    dh = np.diff(xyz[:, 2])
    return dict(
        span=float(z[a] - z[b]),
        uphill=cost[b][0],
        length=cost[b][1] * tf.a,
        points=xyz.tolist(),
        rises=[
            dict(start=int(i), end=int(j), rise=float(xyz[j, 2] - xyz[i, 2]))
            for i, j in zip(
                *[
                    np.where(np.diff(np.r_[False, dh > 0, False].astype(int)) == k)[0]
                    for k in (1, -1)
                ]
            )
        ],
    )


def polygons(mask, tf, crs):
    return [
        mapping(core.from_metres(shape(poly).simplify(1), crs))
        for poly, _ in shapes(mask.astype("uint8"), mask=mask, transform=tf)
    ]


def detail(i, g):
    import snowrecon_route_layers as rl
    from shapely.ops import nearest_points

    crs = core.local_crs(g)
    assert reserve(keys(g, 17))
    src = lidar.surface(g)
    native = src[2] == 1
    if not native:
        src, _ = fallback(g)
    z, dst, inside = lidar.resample(g, *src[:2], 3)
    metrics, masks = lidar.terrain.diagnose(
        z, inside, 3, "DEM1A" if native else "estimate"
    )
    mask = masks["return"]
    crossing = saddle(z, mask, dst, crs)
    slopes = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    steep = (slopes > 35) & inside
    out = dict(
        grid3=metrics,
        crossing=crossing,
        patch=polygons(mask, dst, crs),
        steep=polygons(steep, dst, crs),
    )
    if i.startswith("R93"):
        f = []
        out["score_route"] = rl.strips(rl.descent(z, mask, dst), "natural", crs, f)
        out["strips"] = f
        rec = whole()["sites"][AKA]
        row = (
            rec["original"]
            if i == AKA
            else (
                rec["blocks"][rec["improvements"][0]]
                if i.endswith("-3")
                else next(iter(previous()["sites"][AKA]["display"].values()))
            )
        )
        out.update(
            snow=row["snow"],
            cat=row.get("paths", {}).get("cat"),
            road={"m": row["road_m"], "geometry": mapping(sh.Point(row["road"]))},
        )
    else:
        road = json.load(open(T / "roads"))[i]
        line = shape(road["geometry"])
        high, low = [
            tuple(
                np.unravel_index(np.where(inside, sign * z, -np.inf).argmax(), z.shape)
            )
            for sign in [1, -1]
        ]

        def location(u):
            return list(core.transformer(crs, 4326)(*(dst * (u[1] + 0.5, u[0] + 0.5))))

        start = nearest_points(line, sh.Point(location(low)))[0]
        pt = list(start.coords[0])
        top = location(high)
        out.update(road=road, base=location(low), top=top)
        if native:
            window = p.bst.cat_window(pt, top, crs)
            if reserve(keys(window, 17)):
                with patch.object(lidar, "prefetch", lambda g: None):
                    route = p.bst.cat_route(pt, top, crs)
                if route and route.get("path"):
                    out["cat"] = mapping(sh.LineString(route.pop("path")))
                out["cat_test"] = route
    if native:
        ev = {}
        out["D3"] = lidar.graded_multi(g, source=src, evidence=ev)
        out["tracks"] = [
            ev[k]["geometry"] for k in ("return_track", "graded_5m_track") if k in ev
        ]
    save(T / ("detail" + i), out)
    print(
        i,
        metrics["pct_35p"],
        crossing and crossing["uphill"],
        out.get("D3"),
        flush=True,
    )


def details():
    for n, ids in enumerate(aka()):
        i = AKA + ("" if not n else "-" + str(len(ids)))
        if not (T / ("detail" + i)).exists():
            detail(i, assembly(ids))
    for i, g in plots().items():
        if i in TOP and not (T / ("detail" + i)).exists():
            space()
            detail(i, g)


US_FILES = [
    "lidar_west",
    "lidar_pending_west",
    "lidar_audit_idwanv",
    "lidar_id_north",
    "lidar_fsedge_idwy",
    "lidar_fsedge_ut",
    "evidence_gaps",
    "lidar_blocks_wywaut",
    "lidar_id_south_nv",
    "benewah_lidar",
    "lidar_audit_mtwy",
    "r2_route_detail",
]


def profile(line):
    """Reconstruct the pinned R0 grid walk, verifying both length and vertical."""
    from pyproj import Geod

    xy = np.array(line["polyline"])
    grades = np.array(line["grade_deg"])
    if len(xy) != len(grades) + 1 or not len(grades):
        return None
    _, _, geod = Geod(ellps="WGS84").inv(*xy[:-1].T, *xy[1:].T)
    for step in (3, 1, 2, 5):
        ds = np.where(geod > 1.2 * step, math.sqrt(2) * step, step)
        if abs(ds.sum() - line["length_m"]) < 1e-4:
            break
    else:
        return None
    dz = -np.tan(np.radians(grades)) * ds
    if abs(abs(dz.sum()) - line["vertical_m"]) > 0.001:
        return None
    if dz.sum() < 0:
        xy, ds, dz = xy[::-1], ds[::-1], -dz[::-1]
    chain = np.r_[0, ds.cumsum()]
    cuts = np.arange(0, chain[-1] + 1e-7, 10)
    z = np.interp(cuts, chain, np.r_[0, dz.cumsum()])
    local = core.to_metres(sh.LineString(xy), core.local_crs(sh.LineString(xy)))
    coords = np.column_stack(
        [np.interp(cuts, chain, c) for c in np.array(local.coords).T]
    )
    h = np.diff(z)
    pitch = np.degrees(np.arctan2(h, 10))
    turn = np.zeros(len(h), bool)
    if len(coords) >= 7:
        chords = coords[3:] - coords[:-3]
        turn[3 : len(coords) - 3] = np.sum(
            chords[:-3] * chords[3:], axis=1
        ) < np.linalg.norm(chords[:-3], axis=1) * np.linalg.norm(
            chords[3:], axis=1
        ) * math.cos(
            math.pi / 4
        )
    out = dict(stored=line["vertical_m"], length=line["length_m"])
    for q in [STRICT, DEFAULT]:
        best = 0.0
        ends = None
        for a in range(len(h)):
            n = tail = 0
            credit = 0.0
            for j in range(a, len(h)):
                if j >= a + 5 and turn[j - 2] and q == DEFAULT:
                    break
                if 15 <= pitch[j] < 25:
                    n += 1
                    tail = 0
                    credit += h[j]
                elif not q[2] <= pitch[j] < 40 - q[2] or tail >= q[1]:
                    break
                else:
                    tail += 1
                if 10 * n >= q[0] * (j - a + 1) and credit > best:
                    best = credit
                    ends = [a * 10, (j + 1) * 10]
        out[key(q)] = float(best)
        out[key(q) + "_chainage"] = ends
    return out


def profiles():
    out = {}
    for name in US_FILES:
        f = ROOT / "data" / ("snowrecon_us_" + name + ".json")
        data = json.loads(f.read_bytes())
        rows = data.get("rows", data.get("sites", [data]))
        if name == "lidar_pending_west":
            sites = {x["key"]: x for x in data["sites"]}
            rows = [
                dict(sites[x["site"]], id=x["id"])
                for x in rows
                if x["id"] == x["evidence_id"]
            ]
        for k, r in (rows.items() if isinstance(rows, dict) else enumerate(rows)):
            i = r.get("measured_id") or r.get("id") or k
            source = r.get("lidar") or r
            m = source.get("metrics") or source.get("lidar_check") or source
            line = m.get("return_line") if isinstance(m, dict) else None
            if not line or not line.get("grade_deg") or r.get("source_id", i) != i:
                continue
            trial = profile(line)
            if trial:
                out[i] = dict(source=f.name, **trial)
    folder = D / "snowrecon_us/sweetgrass"
    d = json.loads((folder / "sweetgrass.json").read_bytes())
    close = json.loads((folder / "close.json").read_bytes())
    bench = {}
    for name in ["base-north-west", "base-east"]:
        r = close["layouts"][name]
        line = next(
            t["return_line"]
            for t in d["rows"].values()
            if t["return_line"]["polyline"] == r["return_line"]["polyline"]
        )
        assert r["return_m"] == line["vertical_m"]
        record = dict(
            source="sweetgrass.json + close.json", lots=r["lots"], **profile(line)
        )
        bench[name] = record
        out[
            (
                close["benchmark"]
                if name == "base-north-west"
                else "MB-" + "-".join(sorted(r["lots"]))
            )
        ] = record
    return out, bench


def context():
    from snowrecon_opportunity import depths

    fs = plots()
    pieces = {i: (fs[i], {}, None) for i in TOP}
    for i in TOP:
        group = json.loads((T / (i + ".json")).read_bytes())
        for x in group["lots"]:
            pieces[x["hash"]] = (shape(x["geometry"]), x["ref"], group["pin"])
    codes = {
        i: p.climate.mesh_code(
            *json.loads((T / ("detail" + i)).read_bytes())["base"][::-1]
        )
        for i in TOP
    }
    save(
        T / "snow",
        {
            i: dict(
                mesh=c,
                **{
                    s: depths(set(codes.values()), False, source=s).get(c)
                    for s in ("G02-12", "G02-22")
                },
            )
            for i, c in codes.items()
        },
    )
    osm, _ = p.osm()
    with patch.object(
        v.ring, "boundaries", lambda: {i: g.envelope for i, (g, _, _) in pieces.items()}
    ), patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        env = v.layers()
        data = p.describe(pieces, osm, env)
        for x in data.values():
            x.pop("geometry")
            x["review"] = [r for r in x["review"] if r != "kokuyu"]
            if x["kind"] == "national forest" and x["overlaps"]["kokuyu"][2] <= 5:
                x["kind"] = "public edge ≤5 m"
        save(T / "context", data)


def extensions():
    """Screen every ring against the actual seed, including held land."""
    for i in TOP:
        group = json.loads((T / (i + ".json")).read_bytes())
        lots = group["lots"]
        for r in lots:
            r["base"] = bool(r["overlap"] / r["area"] >= 0.95 and r["iou"] > 0.01)
            r["screen"] = json.loads((T / "context").read_bytes())[r["hash"]]
        yield i, group


def edge_keys(g):
    # Missing halo tiles entirely outside the parcel are still recorded separately.
    ks = keys(g, 17)

    def intersects(k):
        z, x, y = k

        def xy(i, j):
            return i * 360 / 2**z - 180, math.degrees(
                math.atan(math.sinh(math.pi * (1 - 2 * j / 2**z)))
            )

        return g.intersects(sh.box(*xy(x, y + 1), *xy(x + 1, y)))

    return {k for k in ks if intersects(k)}


def extras():
    """Give layouts with the fewest outstanding tiles first claim on the cap."""
    pending = {}
    for l, i, r, g in catalog():
        if (
            l in ("Run133", "Run134", "P1")
            or g is None
            or not g.area
            or i in TOP
            or gid(g) in joint()
            or (T / ("m" + gid(g))).exists()
        ):
            continue
        ks = keys(g, 17)
        if not all(path(k).exists() for k in ks):
            pending[gid(g)] = g
    probes = {}
    for h, g in pending.items():
        ks = edge_keys(g)
        if not ks:
            continue
        x, y = core.tile_xy(g.representative_point().y, g.representative_point().x, 17)
        probes[h] = min(
            ks, key=lambda k: ((k[1] + 0.5 - x) ** 2 + (k[2] + 0.5 - y) ** 2, k)
        )
    reserve(set(probes.values()))
    save(
        T / "probe_manifest",
        {
            **(cache("probe_manifest") if (T / "probe_manifest").exists() else {}),
            **{k: [v, manifest.get(v)] for k, v in probes.items()},
        },
    )
    for h, g in sorted(
        pending.items(),
        key=lambda a: (sum(not path(k).exists() for k in keys(a[1], 17)), a[0]),
    ):
        space()
        if manifest.get(probes[h]) == "404":
            continue
        ks = keys(g, 17)
        if (
            len(ks) <= 600
            and len(list(T.glob("dem1a*png"))) + sum(not path(k).exists() for k in ks)
            <= LIMIT
            and reserve(ks)
        ):
            print(h[:12], len(ks), flush=True)
            measure_one((g, {k: manifest[k] for k in ks}))


def ring_checks():
    """Whole MOJ subsets retaining a core lot. Terrain-only screen on the 3 m reference grid."""
    for i, group in extensions():
        file = T / ("ring" + i)
        if file.exists():
            continue
        ls = group["lots"]
        base = [j for j, r in enumerate(ls) if r["base"]]
        if not base and ls:
            base = [max(range(len(ls)), key=lambda j: ls[j]["overlap"])]
        gs = [shape(r["geometry"]) for r in ls]
        local = [core.to_metres(g, core.local_crs(g)) for g in gs]
        results = []
        jobs = {}
        for n in range(1, 4):
            for js in itertools.combinations(range(len(ls)), n):
                if not set(js) & set(base):
                    continue
                if n > 1 and any(
                    min(local[a].distance(local[c]) for c in js if c != a) > 30
                    for a in js
                ):
                    continue
                trial = dict(indices=js)
                results.append(trial)
                held = [
                    j
                    for j in js
                    if ls[j]["screen"]["kind"]
                    in ("national forest", "ski interface", "blocked")
                ]
                if held:
                    trial.update(reason="land restriction", held=held)
                    continue
                if i == "SR-OSA-B01":
                    trial.update(reason="no DEM1A on core")
                    continue
                jobs[js] = trial
        if jobs:

            def footprint(js):
                return sh.union_all([gs[j] for j in js])

            covered = set()
            for j in sorted(set().union(*jobs)):
                if reserve(keys(gs[j], 17)) and lidar.surface(gs[j])[2] == 1:
                    covered.add(j)
            ready = [js for js in jobs if covered.issuperset(js)]
            if ready:
                family(i, ready, footprint, True)
            common = cache("single" + i) if (T / ("single" + i)).exists() else {}
            for js, trial in jobs.items():
                g = footprint(js)
                h = gid(g)
                if h in common:
                    record = common[h]
                    trial.update(
                        coverage=1,
                        dem=record["surface"],
                        reason="single grid survey only",
                        **{k: record[k][0] for k in ("D0", "D1", "D2")},
                    )
                    continue
                space()
                if not reserve(keys(g, 17)):
                    trial.update(reason="tile budget")
                    continue
                src = lidar.surface(g)
                trial.update(coverage=src[2], dem=src[4])
                if src[2] != 1:
                    trial.update(reason="partial or absent DEM1A")
                    continue
                single = T / ("trial" + h)
                if not single.exists():
                    sc, _ = evaluate(g, src, [STRICT, DEFAULT], steps=(3,), origins=1)
                    save(single, {k: s["median"] for k, s in sc.items()})
                trial.update(
                    json.loads(single.read_bytes()), reason="single grid survey only"
                )
        save(file, results)
        print(i, len(results), Counter(r["reason"] for r in results), flush=True)


LOWER_PASS = "pass (single-profile lower bound)"


def profile_verdict(m):
    """One measured route can establish a lower bound, never an upper bound."""
    return LOWER_PASS if m >= 150 else "pending"


def profile_note(values):
    return "No D0 surface. " + " · ".join(
        f"{k} {profile_verdict(m)} (lower bound {m} m)" if m < 150
        else f"{k} {profile_verdict(m)} {m} m"
        for k, m in values.items()
    )


def classify(m, q=None):
    if m is None:
        return "pending"
    misses = [v for v in (150 - m, 135 - q if q is not None else 0) if v > 0]
    if not misses:
        return "pass"
    return "discretion" if len(misses) == 1 and misses[0] <= 5 else "fail"


def choose(table, monotone):
    def qualifies(q):
        r = table[key(q)]
        return (
            monotone
            and r["positive"] / 48 >= 0.7
            and r["negative"] <= table["D0"]["negative"] + 56 * 0.05
        )

    if qualifies(DEFAULT):
        return "D2"
    pool = [q for q in GRID if qualifies(q)]
    if not pool:
        return "D1"
    return key(
        max(
            pool,
            key=lambda q: (
                table[key(q)]["positive"],
                -table[key(q)]["negative"],
                q[0],
                -q[1],
                q[2],
            ),
        )
    )


def calibrated():
    source = read("return_scale")
    table = {
        k: dict(positive=0, negative=0) for k in ["D0", "D1"] + [key(q) for q in GRID]
    }
    samples = []
    for r in source["samples"]:
        scores = json.loads((T / str(r["way"])).read_bytes())
        group = "positive" if r["group"] in ("easy", "intermediate") else "negative"
        for k in table:
            table[k][group] += classify(*scores[k]) == "pass"
        samples.append(
            dict(way=r["way"], group=r["group"], dem=r["dem"], scores=scores)
        )
    controls = [
        dict(
            run=x["run"],
            row=x["row"],
            town=x["town"],
            dem=x["dem"],
            upper_m=x["relief"],
        )
        for x in source["history"]
        if "control" in x
    ]
    assert len(controls) == 26 and max(c["upper_m"] for c in controls) < 150
    assert len(samples) == 78 and table["D0"] == dict(positive=0, negative=1)
    return dict(
        table=table, samples=samples, relief_controls=controls, positive=48, negative=56
    )


def monotonic():
    # Compare actual nested survey blocks, one adjacent lot added at a time.
    groups = defaultdict(dict)
    for i, s in whole()["sites"].items():
        groups[i][tuple(sorted(s["lots"]))] = i
        for k in s["improvements"]:
            groups[i][tuple(sorted(s["blocks"][k]["lots"]))] = k
    for i, s in previous()["sites"].items():
        for k in s["kept"]:
            groups[i][tuple(sorted(s["tested"][k]["lots"]))] = k
    cases = []
    for i, group in groups.items():
        if not (T / ("family" + i)).exists():
            continue
        common = cache("family" + i)

        def scores(js):
            return common[gid(assembly(js))]

        for js, k in group.items():
            if len(js) < 2:
                continue
            for smaller in itertools.combinations(js, len(js) - 1):
                if smaller not in group:
                    continue
                a, c = scores(smaller), scores(js)
                if not all(t in a and t in c for t in ("D1", "D2")):
                    continue
                cases.append(
                    dict(
                        site=i,
                        small=group[smaller],
                        large=k,
                        **{t: [a[t], c[t]] for t in ("D1", "D2")},
                    )
                )
                if len(cases) == 120:
                    return cases
    return cases


def cache(k):
    return json.loads((T / k).read_bytes())


def exposure(g, row):
    crs = core.local_crs(g)
    # Screen uphill >35° terrain within 100 m. This is not an avalanche model.
    src = lidar.surface(g)
    row["slope"] = slope_image(g, src)
    row["relief"] = src[3]
    z, tf, inside = lidar.resample(g, *src[:2], 3)
    angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    steep = inside & (angle > 35)
    for k, r in row["paths"].items():
        route = core.to_metres(sh.LineString(np.array(r["points"])[:, :2]), crs)
        pixels = rasterize(
            [route], out_shape=z.shape, transform=tf, all_touched=True
        ).astype(bool)
        dist, near = ndimage.distance_transform_edt(~pixels, return_indices=True)
        above = steep & (dist * 3 <= 100) & (z > z[tuple(near)])
        r["steep_above_m2"] = int(above.sum()) * 9
        r["touch_35"] = bool((steep & pixels).any())
        r["breaks"] = [
            n
            for n, h in enumerate(-np.diff(np.array(r["points"])[:, 2]))
            if not 15 <= math.degrees(math.atan2(h, 10)) < 25
        ]


def window_scope(i, row):
    """Keep sampled terrain separate from the archive lot and its restrictions."""
    if not i.startswith("N44-"):
        return
    row.update(scope="search area, lot boundaries unknown", cadastral_index=None,
               whole_lot_return="unmeasured")
    if row["ring"]:
        # Identify a primary lot only when a single parcel covers most of the mask.
        j = max(range(len(row["ring"])), key=lambda n: row["ring"][n]["overlap"])
        if row["ring"][j]["overlap"] > row["land"]["area"] / 2:
            row.update(scope="search window only", cadastral_index=j)


def window_effect(i, featured):
    card = featured.get(i, {})
    if card.get("cadastral_index") is not None:
        lot = card["ring"][card["cadastral_index"]]
        return (
            "search window only • whole-lot return unmeasured",
            lot["hash"],
            "whole lot " + lot["ref"]["所在"] + " " + lot["ref"]["地番"] + " • " + lot["screen"]["kind"],
        )
    reason = "search window only • whole-lot return unmeasured"
    if i in ("N44-02", "N44-04", "N44-07"):
        reason = "search area, lot boundaries unknown"
    if i in ("N44-03", "N44-12"):
        reason += " • shared lot 歌登大曲 1541-1"
    return reason, "north44 search inventory", "no whole-lot verdict"


def cards():
    access = read("access")["plots"]
    out = {}
    for i, group in extensions():
        g = plots()[i]
        row = cache("score" + i)
        row.update(
            cache("detail" + i),
            land=cache("context")[i],
            snow=cache("snow")[i],
            geometry=mapping(g),
            archive=group["pin"],
            ring=group["lots"],
            blocks=cache("ring" + i),
        )
        row["travel"] = {
            k: access[i][2 * j + 1] / 10
            for k, j in zip(
                ("strip", "public", "airline", "major", "centre", "50k", "100k"),
                (0, 1, 3, 5, 6, 9, 10),
            )
        }
        assert reserve(keys(g, 17))
        row["native"] = {
            "/".join(map(str, k)): manifest[k] for k in sorted(keys(g, 17))
        }
        if row["logs"]:
            row.update(status="no_lidar_coverage", estimate=row["logs"][-1]["layer"])
            for pathrow in row["paths"].values():
                pathrow["breaks"] = [
                    n
                    for n, h in enumerate(-np.diff(np.array(pathrow["points"])[:, 2]))
                    if not 15 <= math.degrees(math.atan2(h, 10)) < 25
                ]
        else:
            row.update(status="DEM1A")
            exposure(g, row)
        window_scope(i, row)
        out[i] = row
    s = whole()["sites"][AKA]
    book = next(r for r in read("candidate_book")["groups"] if r["id"] == AKA)
    for n, ids in enumerate(aka()):
        i = AKA + ("" if not n else "-" + str(len(ids)))
        g = assembly(ids)
        scores, paths = cache("aka" + str(len(ids)))
        rec = (
            s["original"]
            if not n
            else (
                s["blocks"][s["improvements"][0]]
                if n == 1
                else next(iter(previous()["sites"][AKA]["display"].values()))
            )
        )
        row = cache("detail" + i)
        row.update(
            status="DEM1A",
            geometry=mapping(g),
            scores=scores,
            paths=paths,
            travel=rec.get("travel") or s["travel"],
            lots=ids,
            ring=[],
            blocks=[],
            source_view=book["view"],
            rays=book["map"]["rays"],
        )
        assert reserve(keys(g, 17))
        row["native"] = {
            "/".join(map(str, k)): manifest[k] for k in sorted(keys(g, 17))
        }
        for j, level, *_ in s["ring"]:
            lot = whole()["lots"][j]
            geom = shape(lot["geometry"])
            crs = core.local_crs(g)
            gap = core.to_metres(geom, crs).distance(core.to_metres(g, crs))
            if j not in ids and gap > 30:
                continue
            row["ring"].append(
                dict(
                    ref=lot["ref"],
                    geometry=lot["geometry"],
                    gap=gap,
                    base=j in ids,
                    screen={
                        k: lot[k] for k in ["kind", "blocks", "review", "overlaps"]
                    },
                )
            )
        exposure(g, row)
        out[i] = row
    return out


def effects(featured):
    import re

    us, bench = profiles()
    data = []
    counts = defaultdict(lambda: defaultdict(Counter))
    probes = cache("probe_manifest")
    book = {x["id"]: x for x in read("candidate_book")["groups"]}
    for label, i, o, g in catalog():
        country = o.get("country", "Japan")
        reason = ""
        values = {}
        source = ""
        blocked = o.get("blocked", "") or ""
        resort = (
            o.get("landStatus") == "operating resort or private club land"
            or "ski-area overlap" in blocked.lower()
        )
        needs = o.get("needs", book.get(i, {}).get("needs", []))
        lane = (
            o.get("lane")
            or book.get(i, {}).get("lane")
            or o.get("status")
            or o.get("survey", {}).get("status", "unknown")
        )
        if country == "USA":
            u = us.get(i)
            if u:
                values = {k: [u[k], None] for k in ["D1", "D2"]}
                source = u["source"]
                reason = profile_note({k: pair[0] for k, pair in values.items()})
            else:
                reason = "recompute_pending_lidar • no linked 1 m grid or signed return profile"
                source = label
        elif label == "north44":
            reason, source, land = window_effect(i, featured)
        elif i in featured:
            card = featured[i]
            if card["status"] == "DEM1A":
                values = {k: [r["median"], r["p25"]] for k, r in card["scores"].items()}
            else:
                reason = "no_lidar_coverage • older estimate, return unknown"
            source = "featured footprint"
        elif g is None or not g.area:
            reason = "No exact polygon in catalog or plot inventory"
        else:
            h = gid(g)
            source = h
            if h in joint() or (T / ("m" + h)).exists():
                values = joint()[h] if h in joint() else cache("m" + h)
                source = values["surface"]
                if values["coverage"] < 1:
                    reason = f"DEM1A coverage {100*values['coverage']}%"
                elif "D0" not in values:
                    reason = "D0 incomplete gradient halo"
            elif h in probes and probes[h][1] == "404":
                reason = "Missing interior DEM1A tile " + "/".join(
                    map(str, probes[h][0])
                )
            else:
                reason = (
                    "Incomplete cache • tile budget • "
                    + str(sum(not path(k).exists() for k in keys(g, 17)))
                    + " missing"
                )
        row = dict(
            country=country,
            list=label,
            id=i,
            lane=lane,
            rule10=resort,
            source=source,
            reason=reason,
        )
        if label == "north44":
            row["land_screen"] = land
        elif i in TOP:
            row["land_screen"] = featured[i]["land"]["kind"]
        else:
            row["land_screen"] = "existing status retained"
        for k in ("D0", "D1", "D2"):
            m, q = values.get(k, (None, None))
            result = profile_verdict(m) if country == "USA" and m is not None else classify(m, q)
            if m is not None and country == "Japan" and q is None:
                result = "pending"
            if result == "pass" and (needs or lane == "conditional"):
                result = "conditional"
            if resort:
                result = "not a lead: resort or club land"
            row.update(
                {
                    k + "_m": m,
                    k + "_p25": q,
                    k + "_margin_m": m - 150 if m is not None else None,
                    k + "_p25_margin_m": q - 135 if q is not None else None,
                    k: result,
                }
            )
            counts[label][k][result] += 1
        data.append(row)
    data.sort(key=lambda r: (r["rule10"], r["list"]))
    with (ROOT / "data" / (NAME + "_effect.csv")).open("w", newline="") as f:
        writer = csv.DictWriter(f, data[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    return counts, bench, us


def families():
    groups = defaultdict(dict)
    for i, s in whole()["sites"].items():
        groups[i][tuple(sorted(s["lots"]))] = i
        for k in s["improvements"]:
            groups[i][tuple(sorted(s["blocks"][k]["lots"]))] = k
    for i, s in previous()["sites"].items():
        for k in s["kept"]:
            groups[i][tuple(sorted(s["tested"][k]["lots"]))] = k
    return groups


def family(i, group, assembly=assembly, single=False):
    """Freeze projection/resampling across all options. A contained optimal path
    certifies its value on a subset. Otherwise solve the smaller domain exactly."""
    fn = T / (("single" if single else "family") + i)
    if fn.exists():
        return
    space()
    groups = list(group)
    cover = tuple(sorted(set().union(*groups)))
    full = assembly(cover)
    ks = keys(full, 17)
    if len(ks) > 550 or not reserve(ks, single):
        return
    src = lidar.surface(full)
    if src[2] != 1:
        return
    crs = core.local_crs(full)

    @lru_cache(None)
    def local(js):
        h = core.to_metres(assembly(js), crs)
        sh.prepare(h)
        return h

    import zlib

    @lru_cache(None)
    def packed_graph(js):
        bits, xy, r, c = graph(local(js))
        origin = xy[0] - [2 * c[0], -2 * r[0]] if len(r) else (0, 0)
        return zlib.compress(bits.tobytes(), 1), bits.shape, origin

    def network(js):
        buf, dims, origin = packed_graph(js)
        bits = np.frombuffer(zlib.decompress(buf), np.uint16).reshape(dims)
        # Include sinks as well as origins.
        mask = bits != 0
        for j, (dx, dy) in enumerate(VECTORS):
            mask |= np.roll((bits & (1 << j)) != 0, (dy, dx), (0, 1))
        r, c = np.where(mask)
        return bits, np.column_stack((origin[0] + 2 * c, origin[1] - 2 * r)), r, c

    results = {js: defaultdict(list) for js in groups}
    for step, offset in (
        [(3, (0, 0))] if single else itertools.product((2, 3, 4, 5), lidar.OFFSETS)
    ):
        space()
        chk = T / (
            "phase-" + i + "-" + str(step) + "-" + str(lidar.OFFSETS.index(offset))
        )
        if chk.exists():
            for js, row in zip(groups, json.loads(chk.read_bytes())):
                for k, val in row.items():
                    results[js][k].append(val)
            continue
        z, tf, inside = lidar.resample(full, *src[:2], step, offset)
        angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
        if not np.isfinite(angle[inside]).all():
            return
        band = (angle >= 15) & (angle < 25)
        # D0 on the exact membership of each layout using the same phase.
        for js in groups:
            mask = (
                rasterize([local(js)], out_shape=z.shape, transform=tf).astype(bool)
                & band
            )
            span = fast_span()(z.ctypes.data, mask.ctypes.data, z.shape[1], z.size)
            results[js]["D0"].append(span)

        def distribute(options, params):
            union = tuple(sorted(set().union(*options)))
            gr = network(union)
            measured = solve(gr, z, tf, params, True)
            retry = defaultdict(list)
            for q in params:
                k = key(q)
                r = measured[k]
                if "xyz" in r:
                    line = sh.LineString(r["xyz"][:, :2])
                missed = []
                for js in options:
                    if js == union or not r["m"] or local(js).covers(line):
                        results[js][k].append(r["m"])
                    else:
                        missed.append(js)
                if not missed:
                    continue
                left = tuple(sorted(set().union(*missed)))
                if left != union:
                    retry[tuple(missed)].append(q)
                    continue
                # Split on an optional parcel, guaranteeing termination even when the
                # best route needs multiple lots that never occur together.
                optional = [j for j in union if not all(j in x for x in missed)]
                split = max(
                    optional, key=lambda j: local((j,)).intersection(line).length
                )
                for present in (True, False):
                    retry[tuple(x for x in missed if (split in x) == present)].append(q)
            del measured, gr
            for items, variants in retry.items():
                distribute(items, variants)

        distribute(groups, [STRICT, DEFAULT])
        save(chk, [{k: a[-1] for k, a in row.items()} for row in results.values()])
        print(i[:10], step, offset, flush=True)
    packed = {}
    for js, vals in results.items():
        assert all(len(x) == (1 if single else 16) for x in vals.values())
        packed[gid(assembly(js))] = dict(
            surface=src[4],
            coverage=1,
            **{k: list(np.percentile(a, [50, 25])) for k, a in vals.items()},
        )
    save(fn, packed)
    packed_graph.cache_clear()
    local.cache_clear()


@lru_cache(None)
def joint():
    return {
        k: r
        for file in sorted(T.glob("family*"))
        if not file.suffix
        for k, r in json.loads(file.read_bytes()).items()
    }


@lru_cache(None)
def fast_span():
    solver()
    lib = ctypes.CDLL(str(T / "path.so"))
    lib.span.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.span.restype = ctypes.c_double
    return lib.span


def slope_image(g, src):
    """Transparent map overlay on the GSI Web Mercator grid, clipped to the footprint."""
    import io, base64
    from PIL import Image

    raw, tf = src[:2]
    local = core.to_metres(g, 3857)
    inside = rasterize([local], out_shape=raw.shape, transform=tf).astype(bool)
    pitch = np.degrees(
        np.arctan(
            np.hypot(*np.gradient(raw, tf.a * math.cos(math.radians(g.centroid.y))))
        )
    )
    img = Image.new("P", raw.shape[::-1])
    img.putpalette(
        [0, 0, 0, 57, 88, 100, 56, 153, 139, 208, 145, 59, 140, 65, 221] + [0] * 753
    )
    img.frombytes(
        np.where(inside & np.isfinite(pitch), np.digitize(pitch, [15, 25, 35]) + 1, 0)
        .astype("uint8")
        .tobytes()
    )
    output = io.BytesIO()
    img.save(output, format="PNG", transparency=0)
    bounds = [
        core.transformer(3857, 4326)(*(tf * xy))[::-1]
        for xy in [(0, raw.shape[0]), (raw.shape[1], 0)]
    ]
    return dict(
        bounds=bounds,
        url="data:image/png;base64," + base64.b64encode(output.getvalue()).decode(),
    )


def publish():
    space()
    if sum(f.stat().st_size for f in T.rglob("*") if f.is_file()) > 2 * 2**30:
        raise RuntimeError("scratch limit")
    proof = monotonic()
    assert len(proof) >= 100
    for case in proof:
        for k in ("D1", "D2"):
            assert all(x <= y for x, y in zip(*case[k])), case
    controls = calibrated()
    featured = cards()
    counts, bench, us = effects(featured)
    data = dict(
        calibration=controls,
        recommendation=choose(controls["table"], True),
        cards=featured,
        effects=counts,
        benchmark=bench,
        profiles=us,
        monotonic=proof,
        definitions={
            "D0": "4-connected span",
            "D1": "10 m descending chords in [15,25) degrees",
            "D2": "10 m, ≥80% in band, ≤30 m breaks in [10,30), ≤45° heading change per 30 m",
            "D3": "Separate graded 3 m and 5 m tracks",
        },
        grid=[
            dict(id=key(q), share=q[0] / 10, break_m=q[1] * 10, band=[q[2], 40 - q[2]])
            for q in GRID
        ],
        manifest=dict(
            run133="57f8ccf1cadabbeea4c001c29488107a01b0eedb",
            score="b33ae77e1ba99922ee298141829d963e9485dad4",
            run134=PREV,
            new={
                f.name: view.digest(f) if f.stat().st_size else "404"
                for f in sorted(T.glob("dem*.png"))
            },
            probes=cache("probe_manifest"),
            calibration_osm=read("return_scale")["osm"],
        ),
    )
    save(D / (NAME + ".json"), inputs.stamped(inputs.RETURN_DEFINITION, data))
    print(
        len(proof),
        "nested layouts",
        len(featured),
        "cards",
        len(us),
        "US profiles",
        len(counts),
        "lists",
        data["recommendation"],
    )
    print(controls["table"])


def main():
    global LIMIT
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibrate", action="store_true", required=True)
    parser.add_argument("--sites", choices=[",".join([*TOP, AKA])], required=True)
    parser.add_argument("--lists", choices=["all"], required=True)
    parser.add_argument("--max-new-tiles", type=int, default=3000)
    args = parser.parse_args()
    if not 0 <= args.max_new_tiles <= 3000:
        parser.error("tile cap")
    LIMIT = args.max_new_tiles
    space()
    compile_solver()
    with guard(), patch.object(lidar, "load", tile), patch.object(
        core, "transformer", lru_cache(64)(core.transformer)
    ):
        calibration()
        coverage()
        archives()
        roads()
        recheck()
        topmeasure()
        details()
        context()
        ring_checks()
        for i, group in sorted(families().items(), key=lambda x: -len(x[1])):
            if len(group) > 1:
                family(i, group)
        joint.cache_clear()
        bulk()
        extras()
        publish()


if __name__ == "__main__":
    main()
