"""Station sensitivity audit. Read-only with respect to the live return policy."""

import argparse, collections, csv, json, math, os, shutil, subprocess
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from functools import lru_cache
from unittest.mock import patch
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape, mapping
from scipy import ndimage

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr137")
import snowrecon_continuous_return as crb
from snowrecon_continuous_return import core, lidar, r, ROOT, T

BASE = "a33e4297d112faaee870b39389307ba5fa915cce"
PRIOR = "7813d3c70c41ce1eb9520c92aef5d623178e5a4d"
FOCUS = [r.AKA, "HB-035", "MP-01", "RN-01", "MP-08"]
NAME = "snowrecon_crb_belt"


def guard():
    if shutil.disk_usage("/").free < 5.25 * 2**30:
        raise RuntimeError("disk reserve")
    if sum(p.stat().st_size for p in T.iterdir() if p.is_file()) > 1.85 * 2**30:
        raise RuntimeError("scratch reserve")


def phase(name):
    guard()
    print(name, subprocess.check_output(["df", "-h", "/"], text=True), flush=True)


def tilefile(k):
    return T / ("dem1a_png-" + "-".join(map(str, k)) + ".png")


def download(k):
    f = tilefile(k)
    if not f.exists():
        z, x, y = k
        try:
            raw = r.dem.fetch(r.dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y))
        except r.HTTPError as e:
            if e.code != 404:
                raise
            raw = b""
        if raw and not raw.startswith(b"\x89PNG"):
            raise ValueError(k)
        f.write_bytes(raw)
    return k


def reserve(keys, limit, refresh=False):
    guard()
    missing = sorted(
        k
        for k in keys
        if not tilefile(k).exists() and (refresh or not r.path(k).exists())
    )
    if len(missing) + len(list(T.glob("dem1a_png*.png"))) <= limit:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(download, missing))
    return sorted(k for k in keys if not r.path(k).exists())


@lru_cache(120)
def load(x, y, z):
    k = z, x, y
    f = tilefile(k) if tilefile(k).exists() else r.path(k)
    return r.v.read(f, r.view.digest(f)) if f.stat().st_size else None


def stations(g, src):
    """Use #142's complete qualifying component census, independent of road."""
    trials = []
    good = lidar.stations(g, source=src, diagnostics=trials)
    return trials, good


def lines(g, src):
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    grid, tf, _ = lidar.resample(g, *src[:2], 3)
    gr = r.graph(local)
    ends = []
    inv = core.transformer(crs, 4326)
    for _ in range(6):
        a = r.solve(gr, grid, tf, [r.STRICT], True)["D1"]
        if "xyz" not in a:
            break
        x, y, h = a["xyz"][-1]
        ends.append(dict(point=list(inv(x, y)), drop=a["m"], elevation=h))
        # Require the next route to finish outside this 10 m neighbourhood.
        bits, xy, i, j = gr
        near = np.sum((xy - [x, y]) ** 2, axis=1) <= 100
        for k, (dx, dy) in enumerate(r.VECTORS):
            bits[i[near] - dy, j[near] - dx] &= np.uint16(65535 ^ (1 << k))
    return ends


def analyse(g):
    src = lidar.surface(g, masks=True)
    out = dict(coverage=src[2], digest=src[4])
    if src[2] < 1:
        x0, y0, *_ = lidar.tile_bounds(g, 17)
        y, x = np.where(src[-1])
        out["missing"] = sorted(
            {(17, x0 + int(a), y0 + int(b)) for a, b in zip(x // 256, y // 256)}
        )
        return out
    trials, good = stations(g, src)
    out.update(
        bottoms=len(trials),
        max_votes=max([a["votes"] for a in trials], default=0),
        stations=[],
        paths=lines(g, src),
    )
    measure = station_measurer(g, src) if good else None
    for a in good:
        if any(a["point"] == b["point"] for b in out["stations"]):
            continue
        q = measure(a["point"])
        out["stations"].append(dict(**a, result=q))
    return out


def worker(task):
    key, g = task
    with r.guard(), patch.object(lidar, "load", load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        result = analyse(g)
        r.save(T / key, result)
        return key, len(result.get("stations", [])), result.get("max_votes")


def targets(d):
    return [
        x
        for x in d["entries"]
        if x["country"] == "Japan"
        and float(x["D1_context"] or 0) >= 150
        and x["crb"] in ("fail", "pending")
    ]


def geo(d):
    cache = T / "geo"
    if not cache.exists():
        ids = set(
            FOCUS
            + [x["id"] for x in targets(d)]
            + [
                x["id"]
                for x in d["entries"]
                if x["country"] == "Japan"
                and ("partial_coverage" in x["reason"] or "tile budget" in x["reason"])
            ]
        )
        shapes = {
            i: g.wkb_hex
            for _, i, o, g in r.catalog()
            if i in ids and g is not None and not i.startswith("HON-")
        }
        for i in FOCUS + ["MP-14"]:
            shapes[i] = shape(d["cards"][i]["geometry"]).wkb_hex
        r.save(cache, shapes)
    return {i: sh.from_wkb(g) for i, g in json.loads(cache.read_bytes()).items()}


def runjobs(geoms, limit):
    jobs = {}
    for i, g in geoms.items():
        key = "a" + r.gid(g)
        if (T / key).exists() or key in jobs:
            continue
        if reserve(r.keys(g, 17), limit):
            continue
        jobs[key] = g
    print("queued", len(jobs), flush=True)
    with ProcessPoolExecutor(4) as pool:
        for n, a in enumerate(pool.map(worker, jobs.items())):
            if n % 10 == 0 or a[1]:
                print(n, *a, flush=True)
            if n % 20 == 0:
                guard()


def start(limit):
    phase("station")
    d = r.read("crb")
    reserve([tuple(k) for k in d["cards"]["RN-01"]["missing"]], limit, True)
    geoms = geo(d)
    ids = FOCUS + [x["id"] for x in targets(d)]
    runjobs({i: geoms[i] for i in ids if i in geoms}, limit)


def remove_unknown(gr, unknown):
    """Delete masked nodes and their incoming edges, including station connectors."""
    bits, xy, a, b, near, dist = gr
    flags = bits.copy()
    flags[unknown] = 0
    for j, (dx, dy) in enumerate(
        [
            *r.VECTORS,
            (1, 0),
            (0, 1),
            (-1, 0),
            (0, -1),
            (1, 1),
            (-1, 1),
            (-1, -1),
            (1, -1),
        ]
    ):
        flags[np.roll(unknown, (-dy, -dx), (0, 1))] &= np.uint32(0xFFFFFFFF ^ (1 << j))
    keep = ~unknown[a[near], b[near]]
    return flags, xy, a, b, near[keep], dist[keep]


def bounds(g, base):
    src = lidar.surface(g, masks=True)
    crs = core.local_crs(g)
    station = core.transformer(4326, crs)(*base)
    gr = crb.prepare(core.to_metres(g, crs), station)
    bits, xy, a, b, *_ = gr
    lower = []
    upper = []
    ref = None
    separation = []
    for step in [2, 3, 4, 5]:
        for off in lidar.OFFSETS:
            z, tf, _ = lidar.resample(g, *src[:2], step, off)
            miss = lidar.resample(
                g, (~np.isfinite(src[0])).astype(float), src[1], step, off
            )[0]
            u, v = ~tf * tuple(np.vstack([xy, station]).T)
            void = (
                ndimage.map_coordinates(
                    ((miss != 0) | ~np.isfinite(z)).astype(float),
                    [v - 0.5, u - 0.5],
                    order=1,
                    mode="nearest",
                )
                > 0
            )
            bad = np.zeros_like(bits, bool)
            bad[a, b] = void[:-1]
            good = remove_unknown(gr, bad)
            # Observe the actual reverse flood inside #456, without changing it.
            import ctypes
            from scipy.spatial import cKDTree

            solver = crb.solver()
            visited = []

            def observe(n, w, h, edge, run, line, drop):
                start = solver(n, w, h, edge, run, line, drop)
                seen = np.ctypeslib.as_array(
                    (ctypes.c_int * n).from_address(run)
                ).reshape(bits.shape)
                visited.extend(xy[seen[a, b] != -1])
                return start

            with patch.object(crb, "solver", lambda: observe):
                q = (
                    crb.search(good, station, np.nan_to_num(z), tf)
                    if not void[-1]
                    else dict(m=0, path=[], runout=[])
                )
            # Any completion that improves this line must cross from a reachable
            # vertex (or the station) to a first unknown node in at most 10 m.
            gap = (
                float(
                    cKDTree(xy[void[:-1]]).query(np.array([station, *visited]))[0].min()
                )
                if bad.any()
                else None
            )
            separation.append(
                dict(
                    step=step,
                    offset=off,
                    reachable=len(visited),
                    gap_m=gap,
                    station_unknown=bool(void[-1]),
                )
            )
            lower.append(q["m"])
            # Only unknown endpoints can exceed known height range. A strictly
            # descending chain visits each unknown node at most once.
            span = float(np.ptp(z[(miss == 0) & np.isfinite(z)]))
            upper.append(
                q["m"]
                if not void[-1] and (gap is None or gap > 10)
                else span + int(bad.sum()) * 10 * math.tan(math.radians(25))
            )
            if ref is None or q["m"] > ref["m"]:
                ref = dict(**q, step=step, offset=off)
    y, x = np.where(src[-1])
    lon, lat = core.transformer(3857, crs)(*(src[1] * (x + 0.5, y + 0.5)))
    pts = sh.points(lon, lat)
    for k in ("path", "runout"):
        if ref[k]:
            line = (
                sh.LineString(np.array(ref[k])[:, :2])
                if len(ref[k]) > 1
                else sh.Point(ref[k][0][:2])
            )
            ref[k + "_gap_m"] = float(sh.distance(pts, line).min())
            ref[k] = [[*core.transformer(crs, 4326)(u, v), h] for u, v, h in ref[k]]
    low, high = map(lidar.summary, [lower, upper])
    status = (
        "certified pass"
        if lidar.natural_pass(low)
        else "certified fail" if high["median"] < 150 else "indeterminate"
    )
    return dict(
        lower=low,
        upper=high,
        status=status,
        reference=ref,
        missing_cells=len(x),
        separation=separation,
    )


def split(d):
    g = r.plots()["MP-08"]
    crs = core.local_crs(g)
    src = lidar.surface(g)
    zs, tf, _ = lidar.resample(g, *src[:2], 3)
    path = r.solve(r.graph(core.to_metres(g, crs)), zs, tf, [r.STRICT], True)["D1"][
        "xyz"
    ]
    card = d["cards"]["MP-08"]
    lots = [l for l in card["lots"] if l["core"]]
    shapes = [core.to_metres(shape(l["geometry"]), crs) for l in lots]
    line = sh.LineString(path[:, :2])
    segments = []
    for i, start in enumerate(path):
        ends = np.where(start[2] - path[:, 2] >= 150)[0]
        if not len(ends):
            break
        j = int(ends[0])
        seg = sh.LineString(path[i : j + 1, :2])
        indices = [k for k, p in enumerate(shapes) if p.intersection(seg).length > 0]
        segments.append(
            dict(
                start=i,
                end=j,
                drop=start[2] - path[j, 2],
                lots=indices,
                outside_m=seg.difference(
                    sh.union_all([shapes[k] for k in indices])
                ).length,
            )
        )
    parcels = json.loads((r.D / "snowrecon_parcels.geojson").read_bytes())["features"]
    old = [x for x in parcels if x["properties"]["id"] == "MP-08"]
    return dict(
        legacy=len(old),
        lot_count=len(lots),
        refs=len({(l["ref"]["所在"], l["ref"]["地番"]) for l in lots}),
        areas=sorted(l["area"] for l in lots),
        iou=card["legacy_iou"],
        segments=segments,
        trace=[[*core.transformer(crs, 4326)(x, y), h] for x, y, h in path],
        outside_m=line.difference(sh.union_all(shapes)).length,
    )


SOURCES = {
    255: "backlog_105",
    263: "skithrough_preview",
    270: "fewlot",
    305: "discretion_sweep",
    310: "niseko_midlot",
    317: "sweetgrass_niseko",
    323: "verified_fringe",
    331: "furano_verified",
    336: "sapporo_verified",
    343: "yubari_ring",
    354: "niseko_coast",
    362: "legacy_rejudge",
    283: "fewlot_niseko_ring",
}
LEGACY = "507bdfc33311d307ce98a43b669de54e448e1f42"


def book(n):
    if n == 362:
        return json.loads(
            subprocess.check_output(
                ["git", "show", LEGACY + ":docs/snowrecon_legacy_rejudge.json"],
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
            )
        )
    return r.read(SOURCES[n])


@lru_cache(None)
def lifts():
    return {
        k: v["point"]
        for k, v in r.read("sapporo_verified")["lifts"].items()
        if k != "kiroro"
    }


def distances(g):
    from pyproj import Geod

    p = g.centroid
    return {
        k: Geod(ellps="WGS84").inv(p.x, p.y, *pt)[2] / 1000 for k, pt in lifts().items()
    }


def source_rows(d, n):
    for name in ("rows", "variants", "extensions", "trials"):
        for j, x in enumerate(d.get(name, [])):
            yield name + "/" + str(j), x.get("town"), x
    for name in ("wards", "towns"):
        for k, t in d.get(name, {}).items():
            for sub in ["rows", "sets"]:
                for j, x in enumerate(t.get(sub, [])):
                    if n == 343:
                        keys = sorted(t["records"])
                        x = dict(x, lots=[keys[i] for i in x["lots"]])
                    yield f"{name}/{k}/{sub}/{j}", x.get("town", k), x


def fingerprint(g):
    return r.gid(sh.set_precision(g, 1e-9))


def census():
    ledger = []
    geoms = {}
    listed = {fingerprint(g) for _, _, _, g in r.catalog() if g is not None}
    for n in SOURCES:
        d = book(n)
        parts = d.get("parcels", d.get("shapes", d.get("lots", {})))
        if n in (317, 331, 362):
            parts = {**restore_lots(), **parts}
        for path, town, x in source_rows(d, n):
            m = x.get("measurement") or x.get("metrics") or x
            if "return" not in (
                m.get("gate"),
                x.get("live"),
                x.get("sweet"),
                x.get("gate"),
                x.get("status"),
            ) and not (
                x.get("tier") == "discretion"
                or (
                    x.get("status") in ["near_miss", "discretion"]
                    and m.get("median") is not None
                    and not lidar.natural_pass(m)
                )
            ):
                continue
            keys = x.get("lots", [])
            a = dict(
                source=n,
                path=path,
                town=town,
                lots=len(keys) or None,
                median=m.get("median"),
                p25=m.get("p25"),
                coverage=m.get("coverage_ratio"),
                gate=m.get("gate", x.get("live", x.get("tier"))),
            )
            ledger.append(a)
            if len(keys) > 5:
                a.update(status="excluded", reason="over five lots")
                continue
            if n == 283:
                a.update(
                    status="excluded",
                    reason="AMX only at source • verified upgrades counted under archive runs",
                )
                continue
            if x.get("geometry") or isinstance(x.get("outline"), dict):
                g = shape(x.get("geometry") or x["outline"])
            elif keys and all(k in parts for k in keys):
                g = sh.union_all(
                    [shape(parts[k].get("geometry", parts[k])) for k in keys]
                )
            else:
                a.update(
                    status="excluded", reason="no exact whole-lot layout in source"
                )
                continue
            key = fingerprint(g)
            km = distances(g)
            a.update(key=key, km=km)
            if key in listed:
                why = "already inventoried"
            elif n in (255, 263) and not keys:
                why = "outline only • whole-lot identity unverified"
            elif len(keys) > 5:
                why = "over five lots"
            elif m.get("coverage_ratio", 1) != 1:
                why = "incomplete native coverage"
            else:
                why = None
            if why:
                a.update(status="excluded", reason=why)
            else:
                a.update(status="crb_pending", reason="queued for station search")
                geoms[key] = g
        print(n, len(ledger), len(geoms), flush=True)
    return ledger, geoms


def ceiling(g, src):
    """Relax only station reachability. Seed every vertex in #456's solver."""
    import ctypes

    bits, xy, a, b = r.graph(core.to_metres(g, core.local_crs(g)))
    bits = bits.astype("uint32")
    vals = []
    for step in (2, 3, 4, 5):
        for off in lidar.OFFSETS:
            grid, tf, _ = lidar.resample(g, *src[:2], step, off)
            u, v = ~tf * tuple(xy.T)
            z = np.full(bits.shape, np.nan)
            z[a, b] = ndimage.map_coordinates(
                grid, [v - 0.5, u - 0.5], order=1, mode="nearest"
            )
            if not np.isfinite(z[a, b]).all():
                return None
            run = np.full(bits.shape, -1, "int32")
            line = run.copy()
            run[a, b] = -2
            drop = ctypes.c_double()
            crb.solver()(
                z.size,
                z.shape[1],
                z.ctypes.data,
                bits.ctypes.data,
                run.ctypes.data,
                line.ctypes.data,
                ctypes.byref(drop),
            )
            vals.append(drop.value)
    return lidar.summary(vals)


def sweep_worker(task):
    k, g = task
    with r.guard(), patch.object(lidar, "load", load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        src = lidar.surface(g, masks=True)
        x = dict(coverage=src[2], digest=src[4])
        if src[2] < 1:
            x = analyse(g)
        else:
            q = ceiling(g, src)
            x["upper"] = q
            if q and crb.verdict("lidar_search", q["median"], q["p25"]) != "fail":
                x.update(analyse(g))
        r.save(T / ("s-" + k), x)
        return k, x.get("upper", {}).get("median") if x.get("upper") else None


def sweep(limit, cap):
    phase("sweep")
    import pickle

    if not (T / "census").exists():
        rows, geoms = census()
        pickle.dump((rows, geoms), open(T / "census", "wb"))
    rows, geoms = pickle.load(open(T / "census", "rb"))

    def order(a):
        km = a["km"]
        return (
            (
                0
                if km["niseko"] <= 30
                else 1 if km["rusutsu"] <= 30 else 2 if km["furano"] <= 30 else 3
            ),
            a["lots"] or 99,
            min(km.values()),
            a["key"],
        )

    keys = list(
        dict.fromkeys(
            a["key"]
            for a in sorted(
                [x for x in rows if x["status"] == "crb_pending"], key=order
            )
        )
    )
    jobs = []
    print(
        "sweep",
        len(keys),
        collections.Counter(
            order(x)[0] for x in rows if x.get("status") == "crb_pending"
        ),
        flush=True,
    )
    for k in keys[:cap]:
        if (T / ("s-" + k)).exists():
            continue
        needed = r.keys(geoms[k], 17)
        if all(r.path(t).exists() for t in needed) or not reserve(needed, limit):
            jobs.append((k, geoms[k]))
    with ProcessPoolExecutor(5) as pool:
        for j, (k, m) in enumerate(pool.map(sweep_worker, jobs)):
            if j % 50 == 0 or (m and m >= 145):
                print(j, k, m, flush=True)
            if j % 50 == 0:
                guard()


def restore_lots():
    f = T / "recovered"
    if f.exists():
        return json.loads(f.read_bytes())
    pins = book(362)["archives"]
    pins["美瑛町"] = book(331)["archives"]["01459"]
    wanted = collections.defaultdict(set)
    for n in (317, 331, 362):
        d = book(n)
        parts = d.get("parcels", d.get("shapes", d.get("lots", {})))
        for path, town, x in source_rows(d, n):
            ids = x.get("lots", [])
            if len(ids) <= 5 and "return" in (
                x.get("live"),
                x.get("gate"),
                (x.get("metrics") or {}).get("gate"),
            ):
                wanted[town].update(k for k in ids if k not in parts)
    result = {}
    for town, keys in wanted.items():
        if not keys:
            continue
        p = pins[town]
        file = r.v.CACHE / p["filename"]
        if not file.exists() or r.view.digest(file) != p["sha256"]:
            continue
        for g, ref in r.b.whole_lots(r.v.fringe.stream(file)):
            h = r.p.c.digest(g)
            if h in keys:
                result[h] = mapping(g)
        print("recovered", town, len(keys & result.keys()), len(keys), flush=True)
    r.save(f, result)
    return result


def mp_options(card):
    """Breadth first, whole lots sharing an edge with the trace lot or a prior addition."""
    lots = [l for l in card["lots"] if l["core"]]
    polys = [shape(l["geometry"]) for l in lots]
    key = next(iter(json.loads((T / "mp").read_bytes())["segments"][0]["lots"]))
    adj = {
        i: {
            j
            for j, g in enumerate(polys)
            if j != i
            and g.intersection(p).length > 0
            and lots[j]["screen"]["kind"] == "clearable"
        }
        for i, p in enumerate(polys)
    }
    todo = collections.deque([(key,)])
    seen = set()
    out = []
    while todo and len(out) < 400:
        ids = todo.popleft()
        if ids in seen:
            continue
        seen.add(ids)
        out.append(ids)
        if len(ids) < 5:
            for j in sorted(set.union(*(adj[i] for i in ids)) - set(ids)):
                todo.append(tuple(sorted((*ids, j))))
    return out, polys


def mp_check(card):
    options, polys = mp_options(card)
    g = shape(card["geometry"])
    src = lidar.surface(g)
    spans = []
    for step in [2, 3, 4, 5]:
        for off in lidar.OFFSETS:
            z, dst, mask = lidar.resample(g, *src[:2], step, off)
            slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
            labels, n = ndimage.label(mask & (slope >= 15) & (slope < 25))
            js = np.arange(1, n + 1)
            spans.append(
                float(
                    max(
                        ndimage.maximum(z, labels, js) - ndimage.minimum(z, labels, js),
                        default=0,
                    )
                )
            )
    print("superset", len(options), spans, flush=True)
    return dict(options=options, spans=spans)


def gaps(d, limit):
    phase("gaps")
    gs = geo(d)
    rows = []
    results = {}
    for x in d["entries"]:
        if x["country"] != "Japan" or x["reason"] not in (
            "tile budget or cache gap",
            "partial_coverage",
        ):
            continue
        i = x["id"]
        g = gs.get(i)
        rows.append(dict(id=i, list=x["list"], reason=x["reason"]))
        if i in results:
            continue
        if g is None or x["list"] == "honshu":
            results[i] = dict(status="outside Hokkaido or no linked outline")
            continue
        km = distances(g)
        if min(km.values()) > 40:
            results[i] = dict(status="outside 40 km lift catchment", km=km)
            continue
        file = T / ("gap-" + i)
        if file.exists():
            results[i] = json.loads(file.read_bytes())
            continue
        missing = reserve(r.keys(g, 17), limit)
        b = d["measurements"][i].get("base") or r.read("terrain").get(i, {}).get(
            "base_pt"
        )
        a = dict(km=km, base=b)
        if missing:
            a.update(status="tile budget", missing=missing)
        else:
            src = lidar.surface(g, masks=True)
            a.update(digest=src[4], coverage=src[2])
            if src[2] < 1:
                a.update(status="void", missing=analyse(g)["missing"])
            else:
                m = crb.measure(g, b, src)
                a.update(status=m.get("reason", "measured"), result=m)
        results[i] = a
        r.save(file, a)
        print(i, a["status"], flush=True)
    r.save(T / "gaps", dict(rows=rows, results=results))


def subset(d):
    card = d["cards"]["MP-08"]
    options, polys = mp_options(card)
    groups = []
    for group in options:
        g = sh.union_all([polys[i] for i in group])
        q = analyse(g)
        crs = core.local_crs(g)
        q["indices"] = group
        q["nearest_m"] = min(
            core.to_metres(g, crs).distance(core.to_metres(p, crs))
            for j, p in enumerate(polys)
            if j not in group
        )
        groups.append(q)
    r.save(T / "groups", groups)


def station_measurer(g, src):
    """Reuse #456's graph and grids across connectors in one footprint."""
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    if not local.is_valid:
        local = sh.union_all([p for p in sh.get_parts(sh.make_valid(local)) if p.area])
    project = core.transformer(4326, crs)
    bits, xy, a, b, *_ = crb.prepare(local, local.bounds[:2])
    frames = [
        lidar.resample(g, *src[:2], step, off)[:2]
        for step in (2, 3, 4, 5)
        for off in lidar.OFFSETS
    ]

    def measure(point):
        station = project(*point)
        if not local.covers(sh.Point(station)):
            return dict(reason="outside")
        distance = np.linalg.norm(xy - station, axis=1)
        near = np.array(
            [
                j
                for j in np.where(distance <= 10)[0]
                if local.covers(sh.LineString([xy[j], station]))
            ],
            int,
        )
        gr = bits, xy, a, b, near, distance[near]
        vals = []
        for k, (grid, dst) in enumerate(frames):
            v = crb.search(gr, station, grid, dst)
            if v is None:
                return dict(reason="partial_coverage • resampling halo")
            if k == 4:
                ref = v
                for field in ("path", "runout"):
                    ref[field] = [
                        [*core.transformer(crs, 4326)(x, y), h]
                        for x, y, h in ref[field]
                    ]
            vals.append(v["m"])
        return dict(**lidar.summary(vals), reference=ref, tier="lidar_search")

    return measure


def road_cache(gs):
    import pickle

    path = T / "roads.bin"
    if not path.exists():
        mask = sh.union_all([g.envelope.buffer(0.03) for g in gs.values()])
        sh.prepare(mask)
        osm = r.b.scan.road_index(mask=mask)
        (_, gsi), pins = r.view.road_index(osm)
        assert pins == r.read("view_first")["roads"]
        with path.open("wb") as f:
            pickle.dump((osm, gsi, gsi.rdcl), f)
    with path.open("rb") as f:
        osm, gsi, meta = pickle.load(f)
    gsi.rdcl = meta
    return r.b.scan.combined_roads(osm, gsi)


def station_gate(votes, area, road, clear, resort):
    if votes < 12:
        return "agreement"
    if not clear:
        return "base land not verified clear"
    if resort:
        return "resort or club land"
    if area < 3:
        return "base area"
    if road is None or road > 1000:
        return "road"
    return "eligible"


def connected_minima(g, src, ends):
    """Reverse the heights for #456's flood, starting at the six D1 bottoms."""
    import ctypes

    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    bits, xy, a, b, *_ = crb.prepare(local, local.bounds[:2])
    grid, tf, _ = lidar.resample(g, *src[:2], 3)
    u, v = ~tf * tuple(xy.T)
    z = np.full(bits.shape, np.nan)
    z[a, b] = -ndimage.map_coordinates(
        grid, [v - 0.5, u - 0.5], order=1, mode="nearest"
    )
    run = np.full(bits.shape, -1, "int32")
    line = run.copy()
    points = [e["point"] for e in ends]
    for p in points:
        j = np.argmin(np.linalg.norm(xy - core.transformer(4326, crs)(*p), axis=1))
        run[a[j], b[j]] = -2
    drop = ctypes.c_double()
    crb.solver()(
        z.size,
        z.shape[1],
        z.ctypes.data,
        bits.ctypes.data,
        run.ctypes.data,
        line.ctypes.data,
        ctypes.byref(drop),
    )
    local_min = ndimage.maximum_filter(np.nan_to_num(z, nan=-np.inf), size=3) == z
    hits = np.where(((run >= 0) & local_min)[a, b])[0]
    return points + [list(core.transformer(crs, 4326)(*xy[j])) for j in hits]


def component_votes(g, src, points):
    """Count observed #142 component bottoms within 10 m, once per grid."""
    crs = core.local_crs(g)
    xy = np.array([core.transformer(4326, crs)(*p) for p in points])
    votes = np.zeros(len(points), int)
    for step in (2, 3, 4, 5):
        for off in lidar.OFFSETS:
            z, tf, mask = lidar.resample(g, *src[:2], step, off)
            slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
            labels, n = ndimage.label(mask & (slope >= 15) & (slope < 25))
            if not n:
                continue
            js = np.arange(1, n + 1)
            span = ndimage.maximum(z, labels, js) - ndimage.minimum(z, labels, js)
            seen = np.zeros(len(points), bool)
            for k in js[span >= 150]:
                y, x = ndimage.minimum_position(z, labels, k)
                seen |= np.linalg.norm(xy - tf * (x + 0.5, y + 0.5), axis=1) <= 10
            votes += seen
    return votes.tolist()


def endpoints(task):
    key, g = task
    with r.guard(), patch.object(lidar, "load", load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        old = r.cache("a" + key)
        if not old.get("paths"):
            return
        src = lidar.surface(g)
        points = connected_minima(g, src, old["paths"])
        votes = component_votes(g, src, points)
        good = []
        if max(votes) >= 12:
            measure = station_measurer(g, src)
            for p, v in zip(points, votes):
                if v >= 12:
                    good.append(dict(point=p, votes=v, result=measure(p)))
        r.save(T / ("e" + key), dict(points=points, votes=votes, stations=good))


def endpoint_jobs(gs):
    jobs = {
        r.gid(g): g
        for g in gs.values()
        if (T / ("a" + r.gid(g))).exists() and not (T / ("e" + r.gid(g))).exists()
    }
    with ProcessPoolExecutor(2) as pool:
        for j, _ in enumerate(pool.map(endpoints, jobs.items())):
            if j % 20 == 0:
                guard()
                print("paths", j, flush=True)


def p1(i):
    parent, _, child = i.partition("/")
    site = r.whole()["sites"].get(parent)
    if not site:
        return None, None
    if not child:
        return site, site["original"]
    return (
        site,
        site["blocks"].get(child) or r.previous()["sites"][parent]["tested"][child],
    )


def parcels(i, d):
    site, row = p1(i)
    if site:
        return [r.whole()["lots"][k] for k in row.get("lots", site["lots"])]
    if i == "HB-035":
        info = r.read("hb035_tomamu")
        return [info["lots"][k] for k in info["blocks"][0]["lots"]]
    return [
        dict(l["screen"], geometry=l["geometry"], ref=l["ref"])
        for l in d["cards"].get(i, {}).get("lots", [])
        if l.get("base", l.get("core"))
    ]


def clear(lot):
    return (
        lot["kind"] in ("clearable", "sliver_review", "public edge ≤5 m")
        and not lot.get("blocks")
        and all(
            v[2] <= 5
            for k, v in lot.get("overlaps", {}).items()
            if k in ("hoan", "kokuyu", "farm", "doyu")
        )
    )


def candidate_gate(x, g, parcels, roads, resort):
    point = x["point"]
    ok = [shape(l["geometry"]) for l in parcels if clear(l)]
    crs = core.local_crs(g)
    base = sh.union_all(ok)
    area = core.to_metres(base, crs).area / 10000 if ok else 0
    distance, road = r.b.access(point, roads)
    distance = float(distance) if road is not None else None
    return dict(
        point=point,
        votes=x["votes"],
        base_ha=area,
        road_m=distance,
        road=road,
        gate=station_gate(
            x["votes"], area, distance, base.covers(sh.Point(point)), resort
        ),
        median=x["result"].get("median"),
        p25=x["result"].get("p25"),
    )


def lift(g, point):
    import snowrecon_bst as bst

    crs = core.local_crs(g)
    grid, tf, _ = lidar.resample(g, *lidar.surface(g)[:2], 3)
    result = bst.lift_line(
        core.to_metres(g, crs), grid, tf, crs, point, fixed_base=True
    )
    return mapping(result[1]) if result else None


def best_station(g, observations, parts, roads, resort):
    trials = [candidate_gate(x, g, parts, roads, resort) for x in observations]
    ranked = [
        j
        for j, a in enumerate(trials)
        if a["gate"] == "eligible" and a["median"] is not None
    ]
    if not ranked:
        return trials, None
    j = max(
        ranked,
        key=lambda j: (
            trials[j]["median"],
            trials[j]["p25"],
            trials[j]["votes"],
            -trials[j]["road_m"],
        ),
    )
    best = dict(
        trials[j],
        reference=observations[j]["result"]["reference"],
        estimates=observations[j]["result"]["estimates"],
    )
    best["lift"] = lift(g, best["point"])
    best["tbar"] = bool(best["lift"])
    best["needs"] = [] if best["lift"] else ["tbar_flag"]
    best["verdict"] = crb.verdict("lidar_search", best["median"], best["p25"])
    return trials, best


def station_job(i, g, d, roads, resort):
    key = r.gid(g)
    a = r.cache("a" + key)
    e = r.cache("e" + key) if (T / ("e" + key)).exists() else {}
    parts = parcels(i, d)
    candidates = a.get("stations", []) + e.get("stations", [])
    trials, best = best_station(g, candidates, parts, roads, resort)
    return dict(
        paths=a.get("paths", []),
        points=e.get("points", []),
        votes=e.get("votes", []),
        max_votes=max([a.get("max_votes", 0), *e.get("votes", [])]),
        trials=trials,
        best=best,
        coverage=a["coverage"],
        missing=a.get("missing", []),
        lot_count=len(parts) or None,
    )


def cat_replay(i, g, best, limit):
    import snowrecon_bst as bst

    site, original = p1(i)
    crs = core.local_crs(g)
    top = original["top"]
    pairs = [(best["road"], best["point"]), (best["point"], top)]
    cats = []
    for start, end in pairs:
        missing = reserve(r.keys(bst.cat_window(start, end, crs), 17), limit)
        if missing:
            cats.append(dict(missing=missing))
        else:
            with patch.object(lidar, "prefetch", lambda g: None):
                cats.append(bst.cat_route(start, end, crs))
    return cats


def extensions(d, gs):
    """Named controls. Test clear edge-sharing additions singly and in pairs."""
    import itertools

    for i in dict.fromkeys(x["id"] for x in targets(d)):
        site, row = p1(i)
        if not site:
            continue
        original = row.get("lots", site["lots"])
        if len(original) >= 5:
            continue
        a = r.cache("station-" + i.replace("/", "_"))
        if a.get("best"):
            continue
        g = gs[i]
        parts = r.whole()["lots"]
        new = {
            j: shape(parts[j]["geometry"])
            for j, *_ in site["ring"]
            if j not in original and clear(parts[j])
        }
        first = [j for j, p in new.items() if g.intersection(p).length > 0]
        for size in range(1, min(2, 5 - len(original)) + 1):
            for group in itertools.combinations(first, size):
                added = sh.union_all([new[k] for k in group])
                yield i, group, g.union(added), added
    for i in ("MP-01", "HB-035"):
        lots = d["cards"][i]["lots"] or r.read("hb035_tomamu")["lots"]
        g = gs[i]
        options = {
            j: shape(x["geometry"])
            for j, x in enumerate(lots)
            if not x.get("base", x.get("ring") == 0) and clear(x.get("screen", x))
        }
        first = [j for j, v in options.items() if v.intersection(g).length > 0]
        for size in (1, 2):
            for group in itertools.combinations(first, size):
                added = sh.union_all([options[k] for k in group])
                yield i, group, g.union(added), added


def addition_worker(job):
    i, group, g, added = job
    path = T / ("addition-" + i.replace("/", "_") + "-" + "-".join(map(str, group)))
    if path.exists():
        return json.loads(path.read_bytes())
    with r.guard(), patch.object(lidar, "load", load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        src = lidar.surface(g)
        q = dict(id=i, indices=group, coverage=src[2], stations=[])
        if src[2] < 1:
            q["missing"] = analyse(g)["missing"]
        else:
            trials, good = stations(g, src)
            q["max_votes"] = max(
                [x["votes"] for x in trials if added.covers(sh.Point(x["point"]))],
                default=0,
            )
            hits = [a for a in good if added.covers(sh.Point(a["point"]))]
            if hits:
                measure = station_measurer(g, src)
                for a in hits:
                    q["stations"].append(dict(**a, result=measure(a["point"])))
        r.save(path, q)
        return q


def additions(d, gs, limit):
    jobs = []
    out = []
    for i, group, g, added in extensions(d, gs):
        ks = r.keys(g, 17)
        missing = [] if all(r.path(k).exists() for k in ks) else reserve(ks, limit)
        if missing:
            out.append(dict(id=i, indices=group, missing=missing))
        else:
            jobs.append((i, group, g, added))
    with ProcessPoolExecutor(4) as pool:
        for j, x in enumerate(pool.map(addition_worker, jobs)):
            out.append(x)
            if j % 5 == 0:
                print("extensions", j, flush=True)
    r.save(T / "extensions", out)


def ring(i, g, d):
    site, row = p1(i)
    if site:
        selected = set(row.get("lots", site["lots"]))
        candidates = [
            dict(r.whole()["lots"][k], base=k in selected) for k, *_ in site["ring"]
        ]
    elif i == "HB-035":
        candidates = [
            dict(l, base=l["ring"] == 0) for l in r.read("hb035_tomamu")["lots"]
        ]
    else:
        candidates = [
            dict(
                l["screen"],
                ref=l["ref"],
                geometry=l["geometry"],
                base=l.get("base", l.get("core", False)),
            )
            for l in d["cards"].get(i, {}).get("lots", [])
        ]
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    rows = []
    for l in candidates:
        geom = shape(l["geometry"])
        m = core.to_metres(geom, crs)
        gap = m.distance(local)
        if gap > 30 and not l["base"]:
            continue
        rows.append(
            dict(
                ref={k: l["ref"][k] for k in ["所在", "地番"]},
                base=l["base"],
                gap_m=gap,
                shared_m=local.boundary.intersection(m.boundary).length,
                kind=l["kind"],
                blocks=l.get("blocks", []),
                overlaps=l.get("overlaps", {}),
                geometry=l["geometry"],
            )
        )
    return rows


def mode(a):
    if a["coverage"] < 1:
        return "coverage"
    if not a["trials"]:
        return "station agreement"
    if not a["best"]:
        return ", ".join(sorted({s["gate"] for s in a["trials"]}))
    if a["lot_count"] > 5:
        return "over five lots"
    return a["best"]["verdict"]


def build_station(i, d, g, roads):
    key = r.gid(g)
    a = station_job(i, g, d, roads, False)
    a["binding"] = mode(a)
    a["km"] = distances(g)
    site, original = p1(i)
    if site:
        a["town"] = site["town"]
        a["lots"] = original.get("lots", site["lots"])
        a["travel"] = original.get("travel") or site["travel"]
        a["audit"] = original["audit"]
    a["rule10"] = (
        "Operating status and club ties unverified • construction, assessed value, sale and winter access unknown"
    )
    a["recorded"] = {
        k: d["measurements"].get(i, {}).get(k)
        for k in ("base", "median", "p25", "reason")
    }
    if a["recorded"]["median"] is None:
        x = r.cache("gaps")["results"].get(i, {})
        if x.get("status") == "measured":
            a["recorded"] = dict(
                base=x["base"],
                median=x["result"]["median"],
                p25=x["result"]["p25"],
                source="gap replay",
            )
    best = a["best"]
    if best and best["verdict"] in ("pass", "discretion") and a["lot_count"] <= 5:
        assert site and original["audit"] == "ok" and not original["stops"]
        assert r.p.climate.mesh_code(*best["point"][::-1]) == original["snow"]["code"]
        cats = cat_replay(i, g, best, 0)
        needs = sorted(set(original["needs"]) | set(best["needs"]))
        a.update(
            needs=needs,
            snow=original["snow"],
            view=original["view"],
            relief_m=original["relief_1a"],
            cat=cats,
            ring=ring(i, g, d),
        )
        a["ski_m"] = min(l["area_m"] for l in parcels(i, d))
        a["rule10"] = (
            f"Mapped ski area {a['ski_m']} m away • club ties, buildings, assessed value, winter rights and sale unknown"
        )
        a["binding"] = (
            "conditional • station recovery"
            if all(c and c.get("feasible") for c in cats)
            else "cat review"
        )
        import snowrecon_crb_sites as sites

        a["exposure"] = sites.detail(g, best)
    return a


def station_table(d, gs):
    roads = road_cache(gs)
    seen = {}
    for i in dict.fromkeys(FOCUS + [x["id"] for x in targets(d)]):
        if i not in gs:
            continue
        g = gs[i]
        k = r.gid(g)
        file = T / ("station-" + i.replace("/", "_"))
        if not file.exists():
            if not (T / ("e" + k)).exists() and r.cache("a" + k).get("paths"):
                raise RuntimeError("unfinished station " + i)
            x = build_station(i, d, g, roads)
            if i in FOCUS:
                x["ring"] = ring(i, g, d)
                x["travel"] = d["cards"][i]["travel"]
            r.save(file, x)
        seen[i] = json.loads(file.read_bytes())
    return seen


def verify_split(card):
    pin = next(
        p
        for p in json.loads((ROOT / "scripts/snowrecon_moj2026.json").read_bytes())
        if Path(p["url"]).name.startswith("01575-")
    )
    f = r.v.CACHE / Path(pin["url"]).name
    if not f.exists() or r.view.digest(f) != pin["sha256"]:
        return dict(status="archive re-check pending • Day-1", pin=pin["sha256"])
    wanted = {l["hash"]: l for l in card["lots"] if l["core"]}
    count = len(wanted)
    for g, ref in r.b.whole_lots(r.v.fringe.stream(f)):
        key = r.p.c.digest(g)
        if key in wanted:
            lot = wanted.pop(key)
            assert shape(lot["geometry"]).equals(g)
            assert all(ref[k] == lot["ref"][k] for k in ["所在", "地番"])
    assert not wanted
    return dict(
        status="verified cadastral subdivisions", pin=pin["sha256"], verified=count
    )


def sweep_table():
    import pickle

    with (T / "census").open("rb") as f:
        rows, gs = pickle.load(f)
    measures = {}
    for key, g in gs.items():
        path = T / ("s-" + key)
        if not path.exists():
            measures[key] = dict(
                status="crb_pending", reason="sweep budget", keys=sorted(r.keys(g, 17))
            )
            continue
        x = r.cache(path.name)
        q = x.get("upper")
        if not q:
            measures[key] = dict(
                status="crb_pending",
                reason="partial coverage or resampling halo",
                keys=x.get("missing", sorted(r.keys(g, 17))),
            )
            continue
        gate = crb.verdict("lidar_search", q["median"], q["p25"])
        result = dict(
            status="bounded",
            reason="unrestricted station ceiling",
            upper_m=q["median"],
            upper_p25=q["p25"],
            surface=x["digest"],
        )
        if gate != "fail":
            result.update(
                status="station review",
                reason="no qualifying #142 component station",
                max_votes=x.get("max_votes"),
                paths=x["paths"],
            )
            if x["stations"]:
                result.update(
                    status="crb_pending",
                    reason="station land and road review",
                    stations=x["stations"],
                    keys=sorted(r.keys(g, 17)),
                )
        measures[key] = result
    for a in rows:
        if a["status"] == "crb_pending":
            x = measures[a["key"]]
            a.update(
                {
                    k: x[k]
                    for k in ["status", "reason", "upper_m", "upper_p25", "max_votes"]
                    if k in x
                }
            )
    rows.sort(
        key=lambda a: (
            a["lots"] or 999,
            min(a.get("km", {"none": math.inf}).values()),
            a["source"],
            a["path"],
        )
    )
    counts = collections.Counter(
        (a["source"], a["town"], a["lots"], a["status"]) for a in rows
    )
    return dict(
        rows=rows, measurements=measures, census=[[*k, n] for k, n in counts.items()]
    )


def nested(table, d):
    """Retain smaller layouts as separate station choices without mixing grids."""
    check = []
    for parent, child in d["nested"]:
        x, y = d["measurements"][parent], d["measurements"][child]
        assert x["base"] == y["base"] and all(
            a <= b for a, b in zip(x["estimates"], y["estimates"])
        )
        check.append((parent, child))
    related = collections.defaultdict(list)
    for i, a in table.items():
        if a.get("lots"):
            related[i.split("/")[0]].append(i)
    pairs = []
    for group in related.values():
        for i in group:
            x = table[i]
            for j in group:
                y = table[j]
                if not set(x["lots"]) < set(y["lots"]):
                    continue
                if len(y["lots"]) - len(x["lots"]) <= 2:
                    x.setdefault("extensions", []).append(j)
                if x["best"]:
                    y.setdefault("retained", []).append(i)
                    pairs.append([i, j])
    for i, x in table.items():
        options = [
            (j, table[j][key])
            for j in [i, *x.get("retained", [])]
            for key in ("recorded", "best")
            if table[j][key] and table[j][key].get("median") is not None
        ]
        if options:
            j, v = max(options, key=lambda z: (z[1]["median"], z[1]["p25"]))
            x["portfolio"] = dict(
                id=j,
                median=v["median"],
                p25=v["p25"],
                point=v.get("point", v.get("base")),
            )
    return dict(same_station=check, retained=pairs)


def publish(d, gs):
    phase("publish")
    table = station_table(d, gs)
    rows = []
    for x in targets(d):
        i = x["id"]
        if i not in table:
            assert x["list"] == "honshu", i
        rows.append(
            dict(
                id=i,
                list=x["list"],
                D1=float(x["D1_context"]),
                previous=x["crb"],
                status=table[i]["binding"] if i in table else "excluded • Honshu",
            )
        )
    rows.sort(
        key=lambda a: (
            min(table[a["id"]]["km"].values()) if a["id"] in table else math.inf,
            -a["D1"],
        )
    )
    proof = nested(table, d)
    sweep = sweep_table()
    manifest = {
        f.stem.split("-", 1)[1].replace("-", "/"): (
            r.view.digest(f) if f.stat().st_size else "404"
        )
        for f in sorted(T.glob("dem1a_png-*.png"))
    }
    assert len(manifest) <= 4000
    gap = r.cache("gaps")
    for x in gap["results"].values():
        if x.get("missing"):
            x["tile_status"] = {
                "/".join(map(str, k)): manifest.get(
                    "/".join(map(str, k)),
                    (
                        r.view.digest(r.path(tuple(k)))
                        if r.path(tuple(k)).is_file()
                        else "pending"
                    ),
                )
                for k in x["missing"]
            }
    mp = r.cache("mp")
    mp.update(
        archive=r.cache("archive"),
        groups=r.cache("groups"),
        superset=r.cache("mpcheck"),
    )
    mp["core_refs"] = [l["ref"] for l in d["cards"]["MP-08"]["lots"] if l["core"]]
    ids = sorted(
        [i for i, a in table.items() if "exposure" in a],
        key=lambda i: (table[i]["lot_count"], min(table[i]["km"].values()), i),
    )
    for i in ids:
        a = table[i]
        for l in a["ring"]:
            if not l["base"]:
                continue
            poly = shape(l["geometry"])
            route = a["best"]["reference"]
            roles = []
            for role, coords in [
                ("upper", route["path"][:1]),
                ("station", [a["best"]["point"]]),
                ("return", route["path"] + route["runout"]),
            ]:
                if coords and any(poly.covers(sh.Point(q[:2])) for q in coords):
                    roles.append(role)
            l["roles"] = roles or ["adjoining support"]
    # The station result and its retained smaller options are separate. Avoid
    # duplicating hundreds of full traces for rejected extensions in the packet.
    ext = r.cache("extensions")
    road_index = road_cache(gs)
    for a in ext:
        i = a["id"]
        site, original = p1(i)
        count = table[i]["lot_count"] + len(a["indices"])
        assert count <= 5
        a["lot_count"] = count
        a["index_source"] = (
            "p1_wholesite.lots"
            if site
            else "hb035_tomamu.lots" if i == "HB-035" else "crb.cards.MP-01.lots"
        )
        for test in a.get("stations", []):
            test["result"].pop("reference", None)
            metres, access = r.b.access(test["point"], road_index)
            test["road_m"] = float(metres) if access else None
        a["reason"] = (
            "coverage gap" if a.get("missing") else "no #142 station on addition"
        )
        if a.get("stations"):
            best = max(
                a["stations"], key=lambda t: (t["result"]["median"], t["result"]["p25"])
            )
            a.update(
                median=best["result"]["median"],
                p25=best["result"]["p25"],
                point=best["point"],
                road_m=best["road_m"],
            )
            a["reason"] = "below return thresholds"
            if crb.verdict("lidar_search", a["median"], a["p25"]) != "fail":
                # Restoring an already stronger parent can never be a discovery.
                parent = i.split("/")[0]
                union = set(table[i]["lots"]) | set(a["indices"])
                if (
                    site
                    and set(site["lots"]) <= union
                    and d["measurements"][parent]["median"] >= a["median"]
                ):
                    a.update(
                        reason="existing stronger layout retained",
                        retained=parent,
                        retained_m=d["measurements"][parent]["median"],
                    )
                else:
                    a["reason"] = "further site review required"

    mp["groups"][0]["road_to_path_m"] = r.b.access(
        mp["groups"][0]["paths"][0]["point"], road_cache(gs)
    )[0]
    result = dict(
        base=BASE,
        prior=PRIOR,
        legacy=LEGACY,
        focus=FOCUS,
        recoveries=ids,
        entries=rows,
        table=table,
        sweep=sweep,
        nested=proof,
        extensions=ext,
        gaps=gap,
        rn=r.cache("rn"),
        mp=mp,
        manifest=manifest,
        thresholds=[150, 135],
        margin=crb.MARGIN,
    )
    r.save(ROOT / r.inputs.CRB_BELT, r.inputs.stamped(r.inputs.CRB_BELT, result))
    with (ROOT / "data" / f"{NAME}.csv").open("w") as f:
        # No automatic promotion while an input, registry or policy gate is open.
        assert all(table[i]["needs"] for i in ids)
        assert not any(x.get("stations") for x in sweep["measurements"].values())
        csv.writer(f, lineterminator="\n").writerow(
            [
                "lots",
                "town",
                "id",
                "median_m",
                "p25_m",
                "station_lon",
                "station_lat",
                "needs",
            ]
        )
    with (ROOT / "data" / f"{NAME}_ledger.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "phase",
                "source",
                "key",
                "town",
                "lots",
                "status",
                "reason",
                "prior_m",
                "prior_p25",
                "median_m",
                "p25_m",
                "ceiling_m",
                "ceiling_p25",
                "station_lon",
                "station_lat",
                "road_m",
                "base_ha",
                "votes",
                "needs",
            ]
        )
        for x in rows:
            a = table.get(x["id"], {})
            q = a.get("recorded", {})
            b = a.get("best") or {}
            w.writerow(
                [
                    "station",
                    x["list"],
                    x["id"],
                    a.get("town"),
                    a.get("lot_count"),
                    x["status"],
                    q.get("reason"),
                    q.get("median"),
                    q.get("p25"),
                    b.get("median"),
                    b.get("p25"),
                    None,
                    None,
                    *b.get("point", [None, None]),
                    b.get("road_m"),
                    b.get("base_ha"),
                    b.get("votes"),
                    ",".join(a.get("needs", b.get("needs", []))),
                ]
            )
        for a in sweep["rows"]:
            w.writerow(
                [
                    "sweep",
                    a["source"],
                    a["path"],
                    a["town"],
                    a["lots"],
                    a["status"],
                    a["reason"],
                    a["median"],
                    a["p25"],
                    None,
                    None,
                    a.get("upper_m"),
                    a.get("upper_p25"),
                    None,
                    None,
                    None,
                    None,
                    a.get("max_votes"),
                    None,
                ]
            )
        for a in ext:
            w.writerow(
                [
                    "extension",
                    a["id"],
                    "+".join(map(str, a["indices"])),
                    table[a["id"]].get("town"),
                    a["lot_count"],
                    "survey",
                    a["reason"],
                    None,
                    None,
                    a.get("median"),
                    a.get("p25"),
                    None,
                    None,
                    *a.get("point", [None, None]),
                    a.get("road_m"),
                    None,
                    a.get("max_votes"),
                    None,
                ]
            )
        for x in gap["rows"]:
            a = gap["results"][x["id"]]
            b = a.get("result", {})
            w.writerow(
                [
                    "gaps",
                    x["list"],
                    x["id"],
                    None,
                    None,
                    a["status"],
                    x["reason"],
                    None,
                    None,
                    b.get("median"),
                    b.get("p25"),
                ]
                + [None] * 8
            )
    print(
        len(rows),
        "station entries",
        len(table),
        "controls and layouts",
        len(ids),
        "recovered scenarios",
        len(sweep["rows"]),
        "source rows",
        len(manifest),
        "requests",
    )
    phase("complete")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phases", default="station,sweep,gaps,mp08")
    parser.add_argument("--max-new-tiles", default=4000, type=int)
    args = parser.parse_args()
    limit = args.max_new_tiles
    if not 0 <= limit <= 4000:
        parser.error("tile limit")
    phases = set(args.phases.split(","))
    with r.guard(), patch.object(lidar, "load", load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        phase("initial")
        d = r.read("crb")
        gs = geo(d)
        # Warm both shared libraries before spawning workers.
        r.solver()
        crb.solver()
        if "station" in phases:
            start(limit)
            endpoint_jobs(gs)

        if "sweep" in phases:
            sweep(limit, 1000000)
        if "gaps" in phases and not all((T / name).exists() for name in ("rn", "gaps")):
            gaps(d, limit)
            card = d["cards"]["RN-01"]
            r.save(T / "rn", bounds(gs["RN-01"], card["base"]))
        if "mp08" in phases and not all(
            (T / f).exists() for f in ("mp", "mpcheck", "groups", "archive")
        ):
            phase("MP-08")
            reserve(r.keys(r.plots()["MP-08"], 17), limit)
            r.save(T / "mp", split(d))
            card = d["cards"]["MP-08"]
            r.save(T / "mpcheck", mp_check(card))
            r.save(T / "archive", verify_split(card))
            subset(d)
        if "station" in phases:
            station_table(d, gs)
            if not (T / "extensions").exists():
                additions(d, gs, limit)
        publish(d, gs)


if __name__ == "__main__":
    main()
