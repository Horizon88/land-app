"""Display-only native D8 evidence on existing US lidar footprints."""

import json, sys, subprocess, hashlib, math
from multiprocessing import get_context
import numpy as np
import snowrecon_neighbour_evidence as n
from snowrecon_neighbour_evidence import (
    ROOT,
    sh,
    transform,
    read,
    save,
    guard,
    audit as a,
)
from rasterio.warp import reproject, Resampling, transform_bounds

D = ROOT / "data"
DOC = ROOT / "docs/snowrecon_us"
WORK = ROOT / ".west/flow42"
PIN = "cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9"
EXTRA = "UT-SUMMIT-PP-59--PP-67-A-X UT-CACHE-16-086-0001--16-086-0009 UT-MORGAN-00-0000-2053--00-0000-2111 UT-MORGAN-00-0000-0958--00-0082-5430 UT-MORGAN-00-0001-1302 UT-WEBER-230640002--230790001 NV-ELKO-7070007-7080091 FSE-12-MT-60E3C205A81184DA FSE-13-MT-40F05849CEF88824 FSE-6-MT-13EA6937E34E8E9D FSE-40-MT-9E932E6F128AC778 FSE-359-ID-5670D8949325050E".split()


def pinned(name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_" + name + ".json"], cwd=ROOT
        )
    )["sites"]


def sites():
    rows = {r["id"]: r for r in pinned("lead_verdicts")}
    top = [
        r["id"] for r in pinned("rule6") if r["aligned"].startswith("reportable")
    ] + EXTRA
    assert len(top) == len(set(top)) == 27
    return rows, top


def geometry():
    rows, top = sites()
    out = {}
    for path in [
        *a.deck_files(),
        *DOC.glob("fs-edge/*.json"),
        *DOC.glob("owner-blocks/**/layouts.json"),
        *DOC.glob("owner-blocks/gaps/*.json"),
        DOC / "owner-windows/layouts.json",
        *DOC.glob("r2-shadow/*.json"),
    ]:
        if not path.exists():
            continue
        d = read(path)
        if not isinstance(d, dict):
            continue
        for r in d.get("rows", []):
            if (
                isinstance(r, dict)
                and r.get("snowrecon_id") in rows
                and r.get("geometry")
            ):
                out[r["snowrecon_id"]] = r
    return out


def setup():
    n.WORK = a.WORK = WORK
    a.guard = guard
    a.reserve = n.locked_reserve


def prepare():
    setup()
    WORK.mkdir(exist_ok=True)
    if not (WORK / "bytes").exists():
        save(WORK / "start", guard())
        (WORK / "bytes").write_text("0")
    rows, top = sites()
    decks = geometry()
    jobs = {}
    for pid, r in decks.items():
        job = n.row(pid, sh.geometry.shape(r["geometry"]))
        job["line"] = r.get("descent")
        jobs[pid] = job
    for name in ["lidar_audit_mtwy", "lidar_west", "lidar_audit_idwanv"]:
        for r in read(D / ("snowrecon_us_" + name + ".json"))["rows"]:
            pid = r["id"]
            if pid not in jobs:
                continue
            x = r.get("metrics") or r.get("lidar_check", {})
            if x.get("return_line"):
                jobs[pid]["line"] = x["return_line"]["polyline"]
            src = r.get("dem") or x.get("source") or {}
            if isinstance(src, dict):
                jobs[pid]["preferred"] = [
                    v["url"]
                    for v in src.get("windows", src.get("tiles", []))
                    if isinstance(v, dict) and v.get("url")
                ]
    sweet = read(DOC / "sweetgrass/sweetgrass.json")
    for key, x in sweet["rows"].items():
        poly = sh.union_all(
            [sh.geometry.shape(sweet["lots"][i]["geometry"]) for i in x["lots"]]
        )
        jobs["sweet-" + key] = dict(
            n.row("sweet-" + key, poly),
            line=(x.get("return_line") or {}).get("polyline"),
        )
    save(WORK / "jobs", jobs)
    save(WORK / "queue", top + ["sweet-base-north-west-east-south"])
    print("no line:", [i for i in top if not jobs[i]["line"]])


def server(pipe, urls):
    setup()
    with a.ThreadingHTTPServer(("127.0.0.1", 0), a.Meter) as s:
        s.urls = {path(u): u for u in urls}
        s.sizes, s.failure = {}, None
        pipe.send(s.server_port)
        s.serve_forever()


def path(url):
    assert url.startswith(
        "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/"
    )
    return "/" + url.split("amazonaws.com/")[1]


def acquire(pid):
    setup()
    job = read(WORK / "jobs")[pid]
    if (WORK / (pid + ".info")).exists() or int(
        (WORK / "bytes").read_text()
    ) >= n.LIMIT - 2**20:
        return
    guard()
    for attempt in range(3):
        try:
            a.metadata(job)
            break
        except OSError:
            if attempt == 2:
                raise
    urls = read(WORK / (pid + ".json"))
    preferred = job.get("preferred", [])
    urls = list(
        dict.fromkeys(preferred + sorted(urls, key=lambda u: "USGS_one_meter" in u))
    )
    epsg, p, _ = a.route.project(job)
    x, y, X, Y = bounds = [
        int(fn(v / 3)) * 3
        for v, fn in zip(p.buffer(60).bounds, [np.floor, np.floor, np.ceil, np.ceil])
    ]
    t = a.Affine(1, 0, x, 0, -1, Y)
    z = np.full((Y - y, X - x), np.nan, "float32")
    need = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    log = []
    ctx = get_context("spawn")
    rx, tx = ctx.Pipe(False)
    proc = ctx.Process(target=server, args=(tx, urls))
    proc.start()
    try:
        if not rx.poll(45):
            raise TimeoutError(pid)
        port = rx.recv()
        for url in urls:
            if not np.isnan(z[need]).any():
                break
            rec = {"url": url}
            log.append(rec)
            try:
                with a.rio.Env(
                    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                    GDAL_HTTP_MULTIRANGE="YES",
                    GDAL_CACHEMAX=32000000,
                ), a.rio.open(f"/vsicurl/http://127.0.0.1:{port}" + path(url)) as src:
                    if src.block_shapes[0][1] >= src.width or any(
                        abs(r - 1) > 0.001 for r in src.res
                    ):
                        rec["skip"] = "not tiled 1 m"
                        continue
                    win = src.window(*transform_bounds(epsg, src.crs, *bounds))
                    l, h = max(0, math.floor(win.col_off)), max(
                        0, math.floor(win.row_off)
                    )
                    c, f = min(src.width, math.ceil(win.col_off + win.width)), min(
                        src.height, math.ceil(win.row_off + win.height)
                    )
                    if c <= l or f <= h:
                        rec["skip"] = "outside"
                        continue
                    assert (c - l) * (f - h) < src.width * src.height
                    rec["window"] = [l, h, c - l, f - h]
                    win = a.rio.windows.Window(*rec["window"])
                    raw = src.read(1, window=win, masked=True).filled(np.nan)
                    dest = np.full_like(z, np.nan)
                    reproject(
                        raw,
                        dest,
                        src_transform=src.window_transform(win),
                        src_crs=src.crs,
                        dst_transform=t,
                        dst_crs=epsg,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        resampling=Resampling.nearest,
                    )
                    np.copyto(z, dest, where=np.isnan(z))
                    rec["missing"] = int(np.isnan(z[need]).sum())
                    del raw, dest
            except OSError as err:
                rec["error"] = type(err).__name__
    finally:
        proc.terminate()
        proc.join()
    free = guard()
    assert free - z.nbytes >= 5 * 2**30
    np.save(WORK / (pid + ".npy"), z)
    save(
        WORK / (pid + ".info"),
        dict(
            epsg=epsg,
            bounds=bounds,
            windows=log,
            free=free,
            missing=int(np.isnan(z[need]).sum()),
            sha256=hashlib.sha256(z.tobytes()).hexdigest(),
        ),
    )
    print(
        pid,
        log[-1].get("missing") if log else "none",
        (WORK / "bytes").read_text(),
        flush=True,
    )


def fetch():
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as pool:
        list(pool.map(acquire, read(WORK / "queue")))


PARAM = dict(
    min_deg=30, max_deg=50, reach_m=50, source_cell_m=1, flow="D8", sustained_m=100
)
LABEL = "exposure figures, not a hazard rating"


def band(angle):
    return (angle >= PARAM["min_deg"]) & (angle <= PARAM["max_deg"])


def flow(z, target):
    """First cell reaching the target on steepest descent. Sinks and flats stop."""
    h, w = z.shape
    link = np.arange(z.size, dtype=np.int32).reshape(z.shape)
    best = np.zeros(z.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dy or dx):
                continue
            i = np.s_[max(0, -dy) : min(h, h - dy), max(0, -dx) : min(w, w - dx)]
            j = np.s_[max(0, dy) : min(h, h + dy), max(0, dx) : min(w, w + dx)]
            grade = (z[i] - z[j]) / math.hypot(dx, dy)
            take = (grade > best[i]) & ~target[i]
            best[i][take] = grade[take]
            y, x = np.nonzero(take)
            link[i][take] = (y + max(0, dy)) * w + x + max(0, dx)
    del best
    link = link.ravel()
    for _ in range(z.size.bit_length()):
        nxt = link[link]
        if np.array_equal(nxt, link):
            break
        link = nxt
    return link.reshape(z.shape)


def slope(z, step):
    return np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))


def sustained(z, mask, step):
    run, cells = a.route.terrain.steep_runs(z, mask & (slope(z, step) > 35), step)
    return dict(
        steep_share_pct=100 * int(cells.sum()) / int(mask.sum()),
        sustained_cells=int(cells.sum()),
        analysis_cells=int(mask.sum()),
        replay_run_m=run,
    )


def exposure(z, t, mask, line):
    """Evaluate source cells only inside the parcel, tracing on the surrounding DEM."""
    assert t.a == 1 and t.e == -1
    target = a.geometry_mask(
        [line.buffer(PARAM["reach_m"], quad_segs=64)], z.shape, t, invert=True
    )
    link = flow(z, target)
    angle = slope(z, 1)
    source = mask & band(angle) & target.ravel()[link]
    hit = link[source]
    # Compare against the nearest point on the measured return at first entry.
    idx, rev = np.unique(hit, return_inverse=True)
    hy, hx = np.divmod(idx, z.shape[1])
    pts = sh.points(t.c + hx + 0.5, t.f - hy - 0.5)
    touch = sh.line_interpolate_point(line, sh.line_locate_point(line, pts))
    iy = np.floor(t.f - sh.get_y(touch)).astype(int)
    ix = np.floor(sh.get_x(touch) - t.c).astype(int)
    drops = z[source].astype(float) - z[iy, ix][rev]
    above = drops > 0
    count = int(above.sum())
    highest = int(np.argmax(z[source][above])) if count else None
    return dict(
        area_m2=count,
        share_pct=100 * count / int(mask.sum()),
        footprint_cells=int(mask.sum()),
        steepest_deg=float(angle[source][above].max()) if count else None,
        drop_m=float(drops[above][highest]) if count else None,
        **PARAM,
    )


def measure(pid, job, folder=WORK):
    guard()
    meta = read(folder / (pid + ".info"))

    epsg, p, _ = a.route.project(job)
    assert epsg == meta["epsg"]
    x, y, X, Y = meta["bounds"]
    t = a.Affine(1, 0, x, 0, -1, Y)
    z = np.load(folder / (pid + ".npy"), mmap_mode="r")
    l, b, r, h = p.buffer(55).bounds
    left, top = max(0, math.floor((l - x) / 3) * 3), max(0, math.floor((Y - h) / 3) * 3)
    z = z[top : math.ceil((Y - b) / 3) * 3, left : math.ceil((r - x) / 3) * 3]
    x += left
    Y -= top
    X = x + z.shape[1]
    y = Y - z.shape[0]
    t = a.Affine(1, 0, x, 0, -1, Y)
    mask = a.geometry_mask([p], z.shape, t, invert=True)
    need = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    missing = int(np.isnan(z[need]).sum())
    if missing:
        return dict(
            reason=f"{missing}/{int(need.sum())} missing 1 m cells including 5 m buffer"
        )
    t3 = a.Affine(3, 0, x, 0, -3, Y)
    small = np.empty(((Y - y) // 3, (X - x) // 3), np.float32)
    reproject(
        z,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    m = a.geometry_mask([p], small.shape, t3, invert=True)
    out = sustained(small.astype(float), m, 3)
    if not job.get("line"):
        edges = a.route.links(small, m, p, t3)
        route = a.route.descent(edges, small, slope(small, 3), job["floor_m"])
        if not route:
            return dict(out, reason="no return line")
        line = sh.LineString(a.route.coords(t3, route, small.shape))
        out["replayed_return_m"] = abs(
            float(small.flat[route[0]]) - float(small.flat[route[-1]])
        )
    else:
        line = transform(n.w.projector(job["lon"])[0], sh.LineString(job["line"]))
    if not p.buffer(1).covers(line):
        return dict(out, reason="line outside footprint")
    out["avalanche_exposure"] = exposure(z, t, mask, line)
    return out


BLOCK = D / "snowrecon_us_blocks_ut_nv_id"
UT = D / "snowrecon_us_ut_pending_100"
CORNERS = DOC / "fs-edge/mt-corners"
NV = D / "snowrecon_us_nv_mt_lidar"


def comparators():
    items = {}
    sites = read(BLOCK / "sites.json")
    sites.update(read(D / "snowrecon_us_ut_blocks_finish/sites.json")["sites"])
    sites.update(read(UT / "sites.json")["sites"])
    for pid, s in sites.items():
        for k in s["discretion_only"] + (
            [s["best"]] if s["best"] and s["best"] != s["root"] else []
        ):
            record = (
                s["best_metrics"]
                if k == s["best"]
                else read(BLOCK / "layouts.json")[k]["fits"][str(s["floor_m"])]
            )
            items[pid, k] = dict(
                floor_m=s["floor_m"],
                run=record["steep_max_run_m"],
                ret=record["return_m"],
            )
    for pid, s in read(UT / "sites.json")["sites"].items():
        k = s["most_like_edmund"]["layout"]
        x = read(UT / "layouts.json")[pid][k]
        items[pid, k] = dict(
            floor_m=s["floor_m"], run=x["steep_max_run_m"], ret=x["return_m"]
        )
    for f in CORNERS.glob("FSE*.json"):
        d = read(f)
        for k, v in d["comparison_routes"].items():
            if k == n.key(d["parent_lots"]):
                continue
            r = d["layouts"][k]
            items[f.stem, k] = dict(
                line=v["return_line"], run=r["steep_max_run_m"], ret=r["return_m"]
            )
    for pid, s in read(D / "snowrecon_us_neighbour_lidar_msla_meagher.json")[
        "sites"
    ].items():
        for r in s["layouts"]:
            k = n.key(i.split(":")[-1] for i in r["lots"])
            m = r.get("metrics") or {}
            if (
                r["snowrecon_id"] != pid
                and m.get("return_line")
                and r.get("improvements")
            ):
                items[pid, k] = dict(
                    line=m["return_line"]["polyline"],
                    run=m["steep_max_run_m"],
                    ret=m["return_m"],
                )
    return items


def query(url, params):
    import requests

    for i in range(3):
        guard()
        n.locked_reserve(2**20)
        try:
            with requests.get(
                url + "/query",
                params=dict(f="geojson", outSR=4326, geometryPrecision=9, **params),
                timeout=40,
                stream=True,
            ) as r:
                d = json.loads(r.raw.read(2**20, decode_content=True))
                if (
                    "features" in d
                    and not d.get("exceededTransferLimit")
                    and not d.get("properties", {}).get("exceededTransferLimit")
                ):
                    return d["features"]
        except (ValueError, OSError):
            pass
    raise ValueError(url)


def parcels():
    from collections import defaultdict

    setup()
    table = read(BLOCK / "adjacency.json")["lots"]
    mt = read(D / "snowrecon_us_neighbour_evidence/adjacency.json")["lots"][
        "06090614101010000"
    ]["url"]
    groups = defaultdict(set)
    for pid, key in comparators():
        url = (
            mt
            if "-MT-" in pid
            else table[read(BLOCK / "sites.json")[pid]["root"].split("+")[0]]["url"]
        )
        groups[url, "PARCELID" if url == mt else "PARCEL_ID"].update(key.split("+"))
    nv = read(NV / "results.json")
    groups[table["7070007"]["url"], "APN"].update(
        i
        for key, x in nv["layouts"].items()
        if x["status"] == "measured"
        for i in key.split("+")
    )
    geo = {}
    for (url, field), lots in groups.items():
        where = field + " IN (" + ",".join("'" + k + "'" for k in sorted(lots)) + ")"
        if field == "APN":
            where += " AND County='Elko'"
        rows = query(url, dict(outFields=field, where=where))
        for k in lots:
            found = [
                f["geometry"] for f in rows if str(f["properties"][field]).strip() == k
            ]
            if len(found) == 1:
                geo[k] = found[0]
            else:
                print(k, len(found), flush=True)
        save(WORK / "parcels", geo)
    print(len(geo))


def expand():
    setup()
    jobs = read(WORK / "jobs")
    queue = []
    geo = {
        k: sh.make_valid(sh.geometry.shape(v))
        for k, v in read(WORK / "parcels").items()
    }
    nv = read(NV / "results.json")
    lots = {
        i
        for key, x in nv["layouts"].items()
        if x["status"] == "measured"
        for i in key.split("+")
    }
    area = sh.union_all([geo[k] for k in lots])
    url = read(BLOCK / "land.json")["url"]
    rows = query(
        url,
        dict(
            geometry=",".join(map(str, area.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            where="Own_Type <> 'PVT' OR Own_Type IS NULL",
            outFields="OBJECTID",
        ),
    )
    pad = sh.union_all(
        [
            sh.make_valid(sh.geometry.shape(f["geometry"])).intersection(area.envelope)
            for f in rows
        ]
    )
    private = {k: geo[k].difference(pad) for k in lots}
    save(WORK / "nvgeo", {k: sh.geometry.mapping(p) for k, p in private.items()})
    jobs["elko"] = n.row("elko", sh.union_all(list(private.values())))
    jobs["elko"]["preferred"] = sorted(
        [t["url"] for t in read(NV / "sources.json")["tiles"] if "_NV_" in t["url"]],
        key=lambda s: ("USFSR4" not in s, "EastCentral" not in s, s),
    )
    queue.append("elko")
    for (pid, k), v in comparators().items():
        uid = "alt-" + k
        job = dict(n.row(uid, sh.union_all([geo[i] for i in k.split("+")])), **v)
        jobs[uid] = job
        if pid.startswith("FSE-41-MT"):
            continue
        queue.append(uid)
    group = [
        sh.geometry.shape(jobs["alt-" + k]["geometry"])
        for pid, k in comparators()
        if pid.startswith("FSE-41-MT")
    ]
    jobs["meagher"] = n.row("meagher", sh.union_all(group))
    queue.insert(1, "meagher")
    save(WORK / "jobs-new", jobs)
    (WORK / "jobs-new").replace(WORK / "jobs")
    save(WORK / "extra", queue)


def extra():
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(3, mp_context=get_context("spawn")) as pool:
        keys = read(WORK / "extra")
        jobs = read(WORK / "jobs")
        keys.sort(key=lambda k: a.route.project(jobs[k])[1].envelope.area)
        list(pool.map(acquire, keys))


def remaining():
    from concurrent.futures import ProcessPoolExecutor

    jobs = read(WORK / "jobs")
    rows, top = sites()
    for pid, r in geometry().items():
        if pid not in jobs:
            jobs[pid] = dict(
                n.row(pid, sh.geometry.shape(r["geometry"])), line=r.get("descent")
            )
    ids = [
        k
        for k in rows
        if k in jobs
        and rows[k]["steep_run_m"] is not None
        and k not in top
        and not k.startswith("MB-401117")
    ]
    families = []
    for pid in ids:
        lots = set(rows[pid]["lots"])
        families.append([pid])
        for g in families[:-1]:
            if any(lots.intersection(rows[i]["lots"]) for i in g):
                families[-1] += g
                g.clear()
    plans = {}
    for group in families:
        if not group:
            continue
        uid = "pool-" + group[0]
        poly = sh.union_all(
            [sh.make_valid(sh.geometry.shape(jobs[i]["geometry"])) for i in group]
        )
        job = n.row(uid, poly)
        if a.route.project(job)[1].envelope.area > 35e6:
            continue
        jobs[uid] = job
        plans[uid] = group
    save(WORK / "families", plans)
    save(WORK / "jobs-new", jobs)
    (WORK / "jobs-new").replace(WORK / "jobs")
    print("groups", len(plans), sum(map(len, plans.values())), flush=True)
    with ProcessPoolExecutor(3, mp_context=get_context("spawn")) as pool:
        queue = sorted(
            plans,
            key=lambda k: -len(plans[k]) / a.route.project(jobs[k])[1].envelope.area,
        )
        while (
            queue
            and int((WORK / "bytes").read_text()) < n.LIMIT - 400 * 2**20
            and guard() > 5.5 * 2**30
        ):
            list(pool.map(acquire, queue[:3]))
            queue = queue[3:]


def members():
    jobs = read(WORK / "jobs")
    groups = read(WORK / "families") if (WORK / "families").exists() else {}
    groups["meagher"] = [uid for uid in jobs if uid.startswith("alt-471698")]
    sweet = read(DOC / "sweetgrass/sweetgrass.json")
    full = "sweet-base-north-west-east-south"
    groups[full] = []
    for key, x in read(DOC / "sweetgrass/close.json")["layouts"].items():
        poly = sh.union_all(
            [sh.geometry.shape(sweet["lots"][i]["geometry"]) for i in key.split("-")]
        )
        uid = "sweet-" + key
        jobs[uid] = dict(
            n.row(uid, poly),
            line=x["return_line"].get("polyline") or jobs.get(uid, {}).get("line"),
            floor_m=sweet["rows"]["base"]["floor_m"],
        )
        groups[full].append(uid)
    return jobs, groups


def compute():
    jobs, groups = members()
    for f in sorted(
        WORK.glob("*.info"), key=lambda p: (p.stem.startswith("pool-"), p.stem)
    ):
        pid = f.stem
        if pid == "elko" or not f.with_suffix(".npy").exists():
            continue
        for uid in groups.get(pid, [pid]):
            out = WORK / (uid + ".result")
            if out.exists():
                continue
            rec = measure(pid, jobs[uid])
            save(out, dict(rec, grid=pid))
            print(uid, rec.get("reason", rec.get("steep_share_pct")), flush=True)
        if not any(
            read(WORK / (k + ".result")).get("reason") for k in groups.get(pid, [pid])
        ):
            f.with_suffix(".npy").unlink()


def nevada():
    """Replay the two unique #436 returns. Intersect each basin with each exact union."""
    guard()
    meta = read(WORK / "elko.info")
    table = read(NV / "results.json")["layouts"]
    epsg = meta["epsg"]
    x, y, X, Y = meta["bounds"]
    t = a.Affine(1, 0, x, 0, -1, Y)
    t3 = a.Affine(3, 0, x, 0, -3, Y)
    z = np.load(WORK / "elko.npy", mmap_mode="r")
    small = np.empty(((Y - y) // 3, (X - x) // 3), np.float32)
    reproject(
        z,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    small = small.astype(float)
    geo = {
        k: a.route.project(n.row(k, sh.geometry.shape(v)))[1]
        for k, v in read(WORK / "nvgeo").items()
    }
    bits = np.zeros(z.shape, np.uint16)
    ids = {}
    for i, (k, p) in enumerate(geo.items()):
        ids[k] = 1 << i
        bits[a.geometry_mask([p], z.shape, t, invert=True)] |= ids[k]
    counts = np.bincount(bits.ravel())
    if np.isnan(z[bits != 0]).any():
        raise ValueError("incomplete NV")
    routes = {}
    for k in ["7070007", "7080091"]:
        mask = a.geometry_mask([geo[k]], small.shape, t3, invert=True)
        edges = a.route.links(small, mask, geo[k], t3)
        path = a.route.descent(edges, small, slope(small, 3), table[k]["floor_m"])
        line = sh.LineString(a.route.coords(t3, path, small.shape))
        height = abs(float(small.flat[path[0]]) - float(small.flat[path[-1]]))
        print(
            k,
            height,
            line.length,
            table[k]["return_m"],
            table[k]["descent"]["length_m"],
            flush=True,
        )
        del edges
        target = a.geometry_mask(
            [line.buffer(50, quad_segs=64)], z.shape, t, invert=True
        )
        link = flow(z, target)
        angle = slope(z, 1)
        source = (bits != 0) & band(angle) & target.ravel()[link]
        idx, rev = np.unique(link[source], return_inverse=True)
        del link, target
        hy, hx = np.divmod(idx, z.shape[1])
        pts = sh.points(t.c + hx + 0.5, t.f - hy - 0.5)
        touch = sh.line_interpolate_point(line, sh.line_locate_point(line, pts))
        iy = np.floor(t.f - sh.get_y(touch)).astype(int)
        ix = np.floor(sh.get_x(touch) - t.c).astype(int)
        drops = z[source].astype(float) - z[iy, ix][rev]
        routes[table[k]["return_m"]] = (
            line,
            height,
            bits[source],
            angle[source],
            z[source],
            drops,
        )
        del angle, source
    out = {}
    for key, row in table.items():
        if row["status"] != "measured":
            continue
        parts = key.split("+")
        code = sum(ids[k] for k in parts)
        total = int(counts[(np.arange(len(counts)) & code) != 0].sum())
        poly = sh.union_all([geo[k] for k in parts])
        line, height, flags, angles, h, drops = routes[row["return_m"]]
        m = a.geometry_mask([poly], small.shape, t3, invert=True)
        result = sustained(small, m, 3)
        result["replayed_return_m"] = height
        result["grid"] = "elko"
        anchor = (
            "7070007" if row["return_m"] == table["7070007"]["return_m"] else "7080091"
        )
        assert (
            anchor in parts
            and abs(line.length - row["descent"]["length_m"]) < 1e-6
            and abs(height - row["return_m"]) < 0.001
        )
        result["return_anchor"] = anchor
        if not poly.buffer(1).covers(line):
            result["reason"] = "return not contained"
        else:
            hit = ((flags & code) != 0) & (drops > 0)
            count = int(hit.sum())
            result["avalanche_exposure"] = dict(
                area_m2=count,
                share_pct=100 * count / total,
                footprint_cells=total,
                steepest_deg=float(angles[hit].max()) if count else None,
                drop_m=float(drops[hit][np.argmax(h[hit])]) if count else None,
                **PARAM,
            )
        out[key] = result
    save(WORK / "nvresults", out)


OUT = D / "snowrecon_us_exposure"
CARDS = DOC / "exposure.json"
BENCH = "MT-4794AFC2C63919B1"


def display(record):
    run = record["longest_sustained_steep_m"]
    duration = f"longest {run} m" if run is not None else "longest unknown"
    if record["status"] != "computed":
        return (
            duration
            + " · steep share and exposure "
            + record["status"].replace("_", " ")
            + " · "
            + record["reason"]
        )
    a1 = record["avalanche_exposure"]
    if record.get("replay_run_m") != run:
        duration += f" recorded · {record['replay_run_m']} m replay"
    line = f"Steep {record['steep_share_pct']}% sustained above 35° · {duration} · slopes above return {a1['area_m2']} m² ({a1['share_pct']}%)"
    if a1["area_m2"]:
        line += f" · max {a1['steepest_deg']}° · {a1['drop_m']} m drop"
    if "replayed_return_m" in record:
        line += f" · replay return {record['replayed_return_m']} m"
        if record.get("published_return_m") is not None:
            line += f" · recorded {record['published_return_m']} m"
            if 145 <= record["published_return_m"] < 150:
                line += f" ({150-record['published_return_m']} m under 150 m)"
    return line + " · " + LABEL


def result(uid, run, ret=None, reason=None, stored=None):
    rec = dict(
        steep_share_pct=None, longest_sustained_steep_m=run, avalanche_exposure=None
    )
    if reason:
        return dict(rec, status="not_computed", reason=reason)
    if stored is None:
        path = WORK / (uid + ".result")
        if not path.exists():
            return dict(rec, status="pending", reason="budget")
        stored = read(path)
    rec.update(stored)
    rec.setdefault("grid", uid)
    rec["status"] = (
        "computed" if rec["avalanche_exposure"] is not None else "not_computed"
    )
    if (
        rec["status"] == "not_computed"
        and int((WORK / "bytes").read_text()) > n.LIMIT - 2**20
    ):
        rec["status"] = "pending"
        rec["reason"] = "budget · " + rec["reason"]
    if "replayed_return_m" in rec:
        rec["published_return_m"] = ret
    return rec


def publish():
    rows, top = sites()
    nv = read(NV / "results.json")
    assert len(rows) == 132
    parent = {}
    alts = {}
    sweet = read(DOC / "sweetgrass/close.json")
    for pid, r in rows.items():
        run = r["steep_run_m"]
        if pid in nv["top"]:
            run = nv["top"][pid].get("steep_max_run_m")
        reason = None
        if run is None:
            reason = "No complete 1 m measurement in #411 (" + r["lidar"] + ")"
        if pid in ("OBW-UT-F49704DC1803D56B", "OBW-ID-F31914889A127C51"):
            reason = (
                "No matched published footprint and return in the replay collection"
            )
        if pid.startswith("FSE-28-MT"):
            reason = "14/335990 cells missing in #436"
        parent[pid] = result(pid, run, reason=reason)
    for (pid, k), v in comparators().items():
        alts.setdefault(pid, {})[k] = result("alt-" + k, v["run"], v["ret"])
    for key, x in sweet["layouts"].items():
        k = n.key(x["lots"])
        rec = result("sweet-" + key, x["steep_max_run_m"], x["return_m"])
        if not x["connected"]:
            rec["disconnected"] = True
        alts.setdefault(BENCH, {})[k] = rec
        for pid, variant in sweet["variants"].items():
            if (
                pid != BENCH
                and n.key(variant["lots"]) == k
                and pid in parent
                and parent[pid]["status"] == "pending"
            ):
                parent[pid] = dict(
                    rec,
                    longest_sustained_steep_m=parent[pid]["longest_sustained_steep_m"],
                )
    nvout = read(WORK / "nvresults")
    for pid, keys in nv["parents"].items():
        for k in keys:
            x = nv["layouts"][k]
            reason = (
                None
                if x["status"] == "measured"
                else "No R0 floor or measured return in #436"
            )
            rec = result(
                k, x.get("steep_max_run_m"), x.get("return_m"), reason, nvout.get(k)
            )
            if reason is None:
                anchor = (
                    "7070007"
                    if x["return_m"] == nv["layouts"]["7070007"]["return_m"]
                    else "7080091"
                )
                assert (
                    anchor in k.split("+")
                    and x["descent"]["length_m"]
                    == nv["layouts"][anchor]["descent"]["length_m"]
                )
                rec["return_anchor"] = anchor
                rec["disconnected"] = x["disconnected"]
            alts.setdefault(pid, {})[k] = rec
            if (
                pid in parent
                and k == n.key(rows[pid]["lots"])
                and parent[pid]["status"] == "pending"
            ):
                parent[pid] = dict(
                    alts[pid][k],
                    longest_sustained_steep_m=parent[pid]["longest_sustained_steep_m"],
                )
    assert all(parent[pid]["status"] == "computed" for pid in top)
    cards = {}
    for pid in sorted(set(parent) | set(alts)):
        cards[pid] = dict(
            summary=(
                display(parent[pid])
                if pid in parent
                else "Alternative terrain evidence"
            ),
            alternatives=[
                k
                + " · "
                + ("Disconnected · " if x.get("disconnected") else "")
                + display(x)
                for k, x in alts.get(pid, {}).items()
            ],
        )
    save(
        OUT / "measurements.json",
        dict(
            pin=PIN,
            parameters=PARAM,
            label=LABEL,
            priority=top,
            sites=parent,
            alternatives=alts,
        ),
    )
    save(
        OUT / "sources.json",
        dict(
            start_free=read(WORK / "start"),
            end_free=guard(),
            limit=n.LIMIT,
            bytes_reserved=int((WORK / "bytes").read_text()),
            grids={f.stem: read(f) for f in sorted(WORK.glob("*.info"))},
        ),
    )
    save(CARDS, cards)
    from collections import Counter

    print(
        Counter(x["status"] for x in parent.values()),
        Counter(x["status"] for row in alts.values() for x in row.values()),
    )
    print(
        "missing priority", [pid for pid in top if parent[pid]["status"] != "computed"]
    )
    print(
        "missing alternatives",
        [
            (p, k)
            for p, v in alts.items()
            for k, r in v.items()
            if r["status"] == "pending"
        ],
    )


if __name__ == "__main__":
    {
        f.__name__: f
        for f in [
            prepare,
            fetch,
            parcels,
            expand,
            extra,
            remaining,
            compute,
            nevada,
            publish,
        ]
    }[sys.argv[1]]()
