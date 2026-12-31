"""Resolve the exact Utah footprint/floor keys retained by #435."""

import hashlib, json, sys, threading, itertools
from contextlib import contextmanager
from multiprocessing import get_context
from unittest.mock import patch
import snowrecon_ut_blocks_finish as u
from snowrecon_ut_blocks_finish import (
    b,
    n,
    w,
    sh,
    ROOT,
    read,
    save,
    guard,
    np,
    rio,
    transform,
)
from rasterio.warp import reproject, Resampling, transform_bounds

BASE = u.OUT
OUT = ROOT / "data/snowrecon_us_ut_pending_100"
WORK = ROOT / ".west/ut41"
PRIOR = read(BASE / "layouts.json")
SITES = read(BASE / "sites.json")["sites"]
ROWS = [r for r in u.ROWS if r["id"] in SITES and SITES[r["id"]]["pending"]]
AREAS = list(dict.fromkeys(r["county"] for r in ROWS))
A = n.audit


def setup(area):
    u.WORK = WORK / area
    u.OUT = OUT
    u.ROWS = [r for r in ROWS if r["county"] == area]
    u.setup()
    n.pool_geo.cache_clear()
    return u.WORK


def keys(r):
    return [k for k, v in PRIOR[r["id"]].items() if v["status"] == "pending_retry"]


def prepare(area):
    root = setup(area)
    guard()
    OUT.mkdir(exist_ok=True, parents=True)
    root.mkdir(exist_ok=True, parents=True)
    with patch.object(
        u,
        "SITES",
        {r["id"]: dict(layouts=keys(r) + [SITES[r["id"]]["root"]]) for r in u.ROWS},
    ):
        u.prepare()
        u.recover()
    geo = n.geometries()
    assert all(i in geo for r in u.ROWS for k in keys(r) for i in k.split("+"))
    poly = sh.union_all(list(geo.values()))
    epsg, p, inv = A.route.project(n.row(area, poly))
    bbox = transform(inv, p.envelope.buffer(500)).bounds
    data = u.get(
        "tnm",
        A.route.TNM,
        dict(
            bbox=",".join(map(str, bbox)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
            outputFormat="JSON",
        ),
    )
    products = {i["downloadURL"] for i in json.loads(data)["items"]} if data else set()
    old = read(u.BASE / "windows.json")
    for r in u.ROWS:
        key = r["lots"][0]
        for group in ("windows", "initial_failures"):
            products.update(old[group].get(key, {}).get("products", []))
    save(root / "catalog", dict(bbox=bbox, urls=sorted(products)))
    print(area, p.bounds, sorted(x.split("/")[-1] for x in products), flush=True)


def start():
    with get_context("spawn").Pool(4) as pool:
        pool.map(prepare, AREAS)


def serve(area, path, url, pipe):
    setup(area)
    with A.ThreadingHTTPServer(("127.0.0.1", 0), A.Meter) as server:
        server.urls, server.sizes, server.failure = {path: url}, {}, None
        pipe.send(server.server_port)
        server.serve_forever()


@contextmanager
def gateway(area, path, url, retry):
    # Legacy TIFF metadata reads can hold the GIL while waiting for the meter.
    if retry:
        ctx = get_context("spawn")
        rx, tx = ctx.Pipe(False)
        proc = ctx.Process(target=serve, args=(area, path, url, tx))
        proc.start()
        try:
            if not rx.poll(30):
                raise TimeoutError("meter startup")
            yield rx.recv()
        finally:
            proc.terminate()
            proc.join()
    else:
        with A.ThreadingHTTPServer(("127.0.0.1", 0), A.Meter) as server:
            server.urls, server.sizes, server.failure = {path: url}, {}, None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            yield server.server_port


def acquire(area, retry=False):
    root = setup(area)
    if not retry and (root / "grid.info").exists():
        return
    geo = n.geometries()
    poly = sh.union_all(list(geo.values()))
    epsg, p, inv = A.route.project(n.row(area, poly))
    bounds = [
        int(fn(v / 3)) * 3
        for v, fn in zip(p.buffer(500).bounds, [np.floor, np.floor, np.ceil, np.ceil])
    ]
    x, y, X, Y = bounds
    t = rio.transform.from_origin(x, Y, 3, 3)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, np.float32)
    need = A.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    log = []
    preferred = "FlamingGorge" if area in ["Cache", "Weber"] else "StatewideNCentral"
    catalog = read(root / "catalog")
    if retry:
        previous = read(root / "grid.info")
        assert bounds == previous["bounds"]
        z = np.load(root / "grid.npy")
        log = previous["windows"]
        catalog["urls"] = [x["url"] for x in log if x.get("reason") == "non-COG"]
    for url in sorted(
        catalog["urls"], key=lambda s: (preferred not in s, "USGS_one_meter" in s, s)
    ):
        guard()
        if not np.isnan(z[need]).any():
            break
        assert url.startswith(
            "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/"
        )
        path = "/" + url.split("amazonaws.com/")[1]
        record = dict(url=url)
        log.append(record)
        with gateway(area, path, url, retry) as port, rio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_MULTIRANGE="YES",
            GDAL_HTTP_MAX_RETRY="0",
            GDAL_CACHEMAX=64000000,
        ):
            try:
                with rio.open(f"/vsicurl/http://127.0.0.1:{port}" + path) as src:
                    if src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG":
                        if not retry or src.block_shapes[0][1] >= src.width:
                            record.update(reason="untiled" if retry else "non-COG")
                            continue
                        record.update(block_shape=src.block_shapes[0])
                    assert all(abs(r - 1) <= 0.01 for r in src.res)
                    extent = bounds
                    if retry:
                        rr, cc = np.where(need & np.isnan(z))
                        extent = [
                            x + 3 * cc.min() - 12,
                            Y - 3 * rr.max() - 15,
                            x + 3 * cc.max() + 15,
                            Y - 3 * rr.min() + 12,
                        ]
                    win = src.window(*transform_bounds(epsg, src.crs, *extent))
                    a, d = max(0, int(np.floor(win.col_off))), max(
                        0, int(np.floor(win.row_off))
                    )
                    c, f = min(src.width, int(np.ceil(win.col_off + win.width))), min(
                        src.height, int(np.ceil(win.row_off + win.height))
                    )
                    if a >= c or d >= f:
                        record.update(reason="outside window")
                        continue
                    assert (c - a) * (f - d) < src.width * src.height
                    window = rio.windows.Window(a, d, c - a, f - d)
                    record.update(
                        window=[a, d, c - a, f - d],
                        crs=str(src.crs),
                        resolution_m=src.res,
                    )
                    raw = src.read(1, window=window, masked=True).filled(np.nan)
                    layer = np.full_like(z, np.nan)
                    reproject(
                        raw,
                        layer,
                        src_transform=src.window_transform(window),
                        src_crs=src.crs,
                        dst_transform=t,
                        dst_crs=epsg,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        resampling=Resampling.bilinear,
                    )
                    fill = np.isnan(z) & np.isfinite(layer)
                    record.update(
                        valid_added=int(fill.sum()),
                        required_added=int((fill & need).sum()),
                    )
                    np.copyto(z, layer, where=fill)
                    del raw, layer
            except (OSError, RuntimeError) as exc:
                record["reason"] = type(exc).__name__
        print(
            area,
            url.split("/")[-1],
            np.isnan(z[need]).sum(),
            (root / "bytes").read_text(),
            flush=True,
        )
    guard()
    np.save(root / "grid.npy", z)
    save(
        root / "grid.info",
        dict(
            bounds=bounds,
            epsg=epsg,
            grid_m=3,
            sha256=hashlib.sha256(z.tobytes()).hexdigest(),
            windows=log,
        ),
    )


def fetch():
    with get_context("spawn").Pool(4) as pool:
        pool.map(acquire, AREAS)


def parity():
    root = setup("Morgan")
    r = u.ROWS[0]
    name = r["lots"][0]
    sub = root / "control"
    sub.mkdir(exist_ok=True)
    prev = read(u.BASE / "windows.json")["windows"][name]
    if not (sub / (name + ".npy")).exists():
        save(root / (name + ".json"), prev["products"])
        p = sh.union_all([n.pool_geo()[i] for i in r["lots"]])
        n.download((name, n.row(name, p)))
        for ext in [".info", ".npy"]:
            (root / (name + ext)).replace(sub / (name + ext))
    got = u.evaluate(r, r["lots"], sub)
    assert got == read(BASE / "routes.json")[r["id"]]["rerun"], got
    save(
        root / "parity",
        dict(parent=r["id"], result=got, window=read(sub / (name + ".info"))),
    )


def terrain(job, grid, result, ids, geo):
    z, t = grid
    fwd = w.projector(job["lon"])[0]
    poly = sh.geometry.shape(job["geometry"])
    roads = n.roads(poly, job["lon"])
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    line = result["return_line"]
    route = transform(fwd, sh.LineString(line["polyline"])) if line else None
    above = None
    if route is not None:
        hits = A.geometry_mask([route], z.shape, t, invert=True, all_touched=True)
        inside = A.geometry_mask([transform(fwd, poly)], z.shape, t, invert=True)
        above = 9 * int((inside & (slope > 35) & (z > np.nanmax(z[hits]))).sum())
    stats = {}
    for i in ids:
        lot = transform(fwd, geo[i])
        mask = A.geometry_mask([lot], z.shape, t, invert=True)
        if not mask.any():
            continue
        stats[i] = dict(
            high_m=float(z[mask].max()),
            steep_pct=100 * float((slope[mask] > 35).mean()),
            road_m=lot.distance(roads),
            return_length_m=lot.intersection(route).length if route is not None else 0,
        )
    return dict(steep_pct=result["pct_35p"], steep_above_return_m2=above, lots=stats)


def run(item):
    r, k = item
    root = setup(r["county"])
    dest = root / (r["id"] + "_" + k + ".result")
    if dest.exists() and read(dest)["status"] == "measured":
        return
    guard()
    assert (root / "grid.info").exists()
    ids = k.split("+")
    geo = n.pool_geo()
    connection = u.connection(ids, geo)
    assert connection["connected"] and len(ids) <= 5
    poly = sh.union_all([geo[i] for i in ids])
    missing = u.missing_cells(poly, root)
    required = u.missing_cells(poly, root / "empty")
    record = dict(
        connectivity=connection,
        source="USGS 1 m",
        required_cells=required,
        missing_grid_cells=missing,
    )
    if missing:
        record.update(
            status="pending_retry",
            host="prd-tnm.s3.amazonaws.com",
            reason=f"incomplete footprint + 5 m buffer: {missing}/{required} cells missing",
            bytes_reserved=int((root / "bytes").read_text()),
        )
    else:
        analyse = A.analyse

        def capture(job, grid):
            result = analyse(job, grid)
            record.update(terrain(job, grid, result, ids, geo))
            return result

        with patch.object(A, "analyse", capture):
            x = u.evaluate(r, ids, root)
        assert x and x["status"] == "measured", (k, x)
        record.update(x)
    save(dest, record)
    print(k, record.get("assessment", record["status"]), flush=True)


def compute():
    items = [
        (r, k) for r in sorted(ROWS, key=lambda r: -r["return_m"]) for k in keys(r)
    ]
    with get_context("spawn").Pool(2) as pool:
        pool.map(run, items, chunksize=1)


def pick(records):
    """Compare shape only. No change to eligibility, gates or handoff."""
    pairs = []
    for key, x in records.items():
        for hi, lo in itertools.permutations(x.get("lots", {}), 2):
            top, base = x["lots"][hi], x["lots"][lo]
            rank = (
                top["high_m"] <= base["high_m"],
                top["steep_pct"] <= base["steep_pct"],
                not base["return_length_m"],
                not x["road_link"]["connected"],
                base["road_m"],
                -base["return_length_m"],
                key.count("+"),
                key,
                hi,
                lo,
            )
            pairs.append(rank)
    if pairs:
        rank = min(pairs)
        key, hi, lo = rank[-3:]
        return dict(layout=key, upper=hi, base=lo, pattern_matched=not any(rank[:4]))


def publish():
    import copy
    from collections import Counter

    setup("Morgan")
    sources = {}
    for area in AREAS:
        root = WORK / area
        sources[area] = dict(
            start_free=read(root / "start"),
            end_free=guard(),
            bytes_reserved=int((root / "bytes").read_text()),
            limit=n.LIMIT,
            grid=read(root / "grid.info"),
            catalog=read(root / "catalog"),
        )
    sources["Morgan"]["control"] = read(WORK / "Morgan/parity")
    ledger = copy.deepcopy(u.ORIG)
    for pid, items in PRIOR.items():
        for k, x in items.items():
            ledger[k]["fits"][str(SITES[pid]["floor_m"])] = x

    def pending():
        return sum(
            x["status"] == "pending_retry"
            for row in ledger.values()
            for x in row["fits"].values()
        )

    before = pending()
    assert before == 130
    results = {}
    travel = read(u.BASE / "travel.json")
    for r in ROWS:
        pid = r["id"]
        results[pid] = {}
        for k in keys(r):
            x = read(WORK / r["county"] / (pid + "_" + k + ".result"))
            x.update(
                travel_km=travel[k],
                floor_m=r["snow"]["floor_m"],
                basis=ledger[k]["basis"],
                boundary_review=ledger[k]["boundary_review"],
            )
            fit = ledger[k]["fits"]
            assert fit[str(x["floor_m"])]["status"] == "pending_retry"
            fit[str(x["floor_m"])] = results[pid][k] = x
    summary = WORK / "summary"
    summary.mkdir(exist_ok=True)
    for name in ["travel", "land", "adjacency"]:
        path = summary / (name + ".json")
        if not path.exists():
            path.symlink_to(u.BASE / path.name)
    save(summary / "layouts.json", ledger)
    with patch.multiple(b, OUT=summary, CARDS=summary / "cards.json"):
        b.report()
    sites = read(summary / "sites.json")
    cards = read(b.CARDS)
    updated = read(summary / "cards.json")
    routes = read(BASE / "routes.json")
    for pid, items in results.items():
        s = sites[pid]
        s["pending_before"] = len(items)
        s["classes"] = dict(
            Counter(x.get("assessment", "pending") for x in items.values())
        )
        s["most_like_edmund"] = p = pick(items)
        cards[pid] = (
            updated[pid]
            + f" · Utah recheck · {len(items)} pending before, {s['pending']} after"
        )
        if pid in routes:
            cards[pid] += " · " + u.route_note(routes[pid])
        if "PP-59" in pid:
            s["reason"] = SITES[pid]["reason"]
            s["outcome"] = "disconnected_parent"
            cards[pid] = cards[pid].replace(
                "pending retry · disconnected footprint",
                "disconnected parent · 4 disconnected layouts excluded",
            )
        if s["pending"]:
            missing = [x for x in items.values() if x["status"] == "pending_retry"]
            note = f"{len(missing)} incomplete USGS windows including the 5 m buffer"
            cards[pid] += " · " + note
            if s["outcome"] == "pending_retry" and "PP-59" not in pid:
                s["reason"] = note
        cards[pid] += " · Retry terrain results · " + ", ".join(
            f"{count} {label}" for label, count in s["classes"].items()
        )
        if not p:
            cards[pid] += " · Base + East comparison unavailable without measured pairs"
            continue
        k = p["layout"]
        x = items[k]
        t = x["travel_km"]
        label = "matches" if p["pattern_matched"] else "partial match"
        cards[pid] += (
            f" · Closest Base + East shape among retries ({label}, ordering only, not a lead) · "
            + b.show(k, x)
            + f" · upper {p['upper']} · base {p['base']} · {x['steep_pct']}% above 35° · {x['steep_above_return_m2']} m² steep above return (exposure indicator only) · Getting there (km) · airstrip {t['strip']} · public {t['public']} · airline {t['airline']} · major {t['major']} · town {t['town']} · 50k {t['city50k']} · 100k {t['city100k']} · Owner type, deed limits, easements, winter service, sale, buildings, value and resort status unknown"
        )
    after = pending()
    assert after == 30 + sum(sites[p]["pending"] for p in results)
    save(
        OUT / "sites.json",
        dict(
            before=before,
            after=after,
            after_nv436=after - 30,
            sites={p: sites[p] for p in results},
        ),
    )
    save(OUT / "layouts.json", results)
    save(OUT / "sources.json", sources)
    save(OUT / "handoff.json", read(summary / "handoff.json"))
    save(b.CARDS, cards)


def retry():
    for area in AREAS:
        acquire(area, True)


if __name__ == "__main__":
    {f.__name__: f for f in [start, fetch, retry, parity, compute, publish]}[
        sys.argv[1]
    ]()
