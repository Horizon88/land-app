"""Follow-up to #430. Run prepare, routes, acquire, compute and publish."""

import json, sys, time, hashlib, requests, subprocess
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import urlparse
from pathlib import Path
import snowrecon_blocks_ut_nv_id as b
from snowrecon_blocks_ut_nv_id import n, w, sh, ROOT, read, save, transform, guard
import numpy as np
import rasterio as rio
from rasterio.warp import reproject, Resampling

BASE = b.OUT
OUT = ROOT / "data/snowrecon_us_ut_blocks_finish"
WORK = ROOT / ".west/ut40"
CARDS = ROOT / "docs/snowrecon_us/ut-blocks-finish.json"
UT = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Lidar/FeatureServer/0"
PIN = "8027de2e52426ea03129e2a71c6280bfdfe7c39b"
SITES = read(BASE / "sites.json")
TABLE = read(BASE / "adjacency.json")["lots"]
ROWS = [
    r
    for r in read(BASE / "scope.json")["sites"]
    if r["state"] == "UT" and (SITES[r["id"]]["pending"] or "2053" in r["id"])
]
ROUTES = [
    r
    for r in ROWS
    if any(k in r["lots"] for k in ("PP-59", "00-0000-0958", "00-0000-2053"))
]
ORIG = read(BASE / "layouts.json")


def setup():
    b.WORK = n.WORK = n.audit.WORK = WORK
    n.audit.reserve = n.locked_reserve
    n.audit.guard = guard
    b.OUT = n.OUT = BASE
    n.PIN = b.PIN


def get(name, url, params=None, limit=2**22):
    log = []
    for i in range(3):
        if i:
            time.sleep(2**i)
        guard()
        try:
            with requests.get(
                url,
                params=params,
                stream=True,
                timeout=35,
                headers={"Accept-Encoding": "identity"},
            ) as res:
                log.append(res.status_code)
                if res.status_code != 200:
                    continue
                body = bytearray()
                while len(body) < limit:
                    n.locked_reserve(16384)
                    chunk = res.raw.read(16384, decode_content=True)
                    if not chunk:
                        return bytes(body)
                    body.extend(chunk)
                raise RuntimeError("response limit")
        except requests.RequestException as exc:
            log.append(type(exc).__name__)
        finally:
            save(
                WORK / (name + ".http"),
                dict(host=urlparse(url).hostname, status=log, attempts=i + 1),
            )
    return None


def prepare():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if not (WORK / "bytes").exists():
        save(WORK / "start", guard())
        (WORK / "bytes").write_text("0")

    def one(r):
        file = WORK / (r["id"] + ".geo")
        if file.exists():
            return
        ids = sorted({x for k in SITES[r["id"]]["layouts"] for x in k.split("+")})
        geo = {}
        for i in range(0, len(ids), 25):
            part = ids[i : i + 25]
            data = get(
                r["id"] + str(i),
                TABLE[r["lots"][0]]["url"] + "/query",
                dict(
                    f="geojson",
                    outSR=4326,
                    geometryPrecision=9,
                    outFields="PARCEL_ID",
                    where="PARCEL_ID IN ('" + "','".join(part) + "')",
                ),
            )
            if not data:
                continue
            for f in json.loads(data)["features"]:
                key = f["properties"]["PARCEL_ID"]
                if key in part:
                    geo[key] = f["geometry"] if key not in geo else None
        print(r["id"], set(ids) - {k for k, v in geo.items() if v}, flush=True)
        save(file, {k: v for k, v in geo.items() if v})

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, ROWS))
    b.roads()
    for path in [
        w.CACHE / "tl_2025_us_county.zip",
        *w.CACHE.glob("tl_2025_*_roads.zip"),
    ]:
        if not (WORK / path.name).exists():
            (WORK / path.name).symlink_to(path)


def pool_download(item):
    setup()
    if not (WORK / (item[0] + ".info")).exists():
        n.download(item)


def routes():
    from multiprocessing import get_context

    geo = n.geometries()
    items = []
    for r in ROUTES:
        name = r["lots"][0]
        prior = read(BASE / "windows.json")["windows"][name]
        save(WORK / (name + ".json"), prior["products"])
        ids = (
            r["lots"]
            if name != "00-0000-2053"
            else sorted({i for k in SITES[r["id"]]["layouts"] for i in k.split("+")})
        )
        items.append((name, n.row(name, sh.union_all([geo[x] for x in ids]))))
    with get_context("spawn").Pool(3) as pool:
        pool.map(pool_download, items)


HTTP = {"12-04-000-0001", "00-0002-2176", "17-006-0005", "17-009-0001"}


def catalog():
    geo = n.geometries()

    def one(r):
        name = r["lots"][0]
        keys = {i for k in SITES[r["id"]]["layouts"] for i in k.split("+")}
        poly = sh.union_all([geo[k] for k in keys if k in geo])
        box = poly.buffer(0.00015).bounds
        if name in HTTP and not (WORK / (name + ".tnm")).exists():
            body = get(
                name + "-tnm",
                n.audit.route.TNM,
                dict(
                    bbox=",".join(map(str, box)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                    outputFormat="JSON",
                ),
            )
            if body:
                save(
                    WORK / (name + ".tnm"),
                    [i["downloadURL"] for i in json.loads(body)["items"]],
                )
        body = get(
            name + "-index",
            UT + "/query",
            dict(
                geometry=",".join(map(str, box)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                outFields="TILE,PATH,EXT,TILE_INDEX",
                outSR=4326,
                f="geojson",
            ),
        )
        if not body:
            return
        features = json.loads(body)["features"]
        urls = {}
        for f in features:
            a = f["properties"]
            if (
                not any(
                    s in (a.get("PATH") or "")
                    for s in (
                        "femahq-2020/QL2/DEMs/",
                        "northern-central-utah-2020/QL1/DEMs/",
                    )
                )
                or not f["geometry"]
            ):
                continue
            edge = sh.geometry.shape(f["geometry"])
            if edge.intersects(poly.buffer(0.00015)):
                urls[a["TILE"]] = dict(
                    url=a["PATH"] + a["TILE"] + a["EXT"], bounds=edge.bounds
                )
        save(WORK / (name + ".tiles"), urls)
        print(
            name,
            len(urls),
            list({v["url"].rsplit("/", 1)[0] for v in urls.values()})[:4],
            flush=True,
        )

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, ROWS))


def urls(name):
    return {
        k: x["url"]
        for k, x in read(WORK / (name + ".tiles")).items()
        if any(
            t in x["url"]
            for t in ("femahq-2020/QL2/DEMs/", "northern-central-utah-2020/QL1/DEMs/")
        )
    }


def fetch_tile(item):
    import zipfile, io

    name, url = item
    dest = WORK / (name + ".tif")
    if dest.exists():
        return
    data = get(name, url, limit=65 * 2**20)
    if data:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            (tif,) = [k for k in z.namelist() if k.lower().endswith(".tif")]
            raw = z.read(tif)
            dest.write_bytes(raw)
        with rio.open(dest) as src:
            save(
                WORK / (name + ".tile"),
                dict(
                    url=url,
                    sha256=hashlib.sha256(data).hexdigest(),
                    res=src.res,
                    bounds=list(src.bounds),
                    crs=str(src.crs),
                ),
            )
            print(name, src.res, len(data), flush=True)


def samples():
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                fetch_tile,
                [
                    next(iter(urls(k).items()))
                    for k in ["PP-61", "00-0000-0958", "230640002"]
                ],
            )
        )


def recover():
    geo = n.geometries()
    for r in ROWS:
        keys = {i for k in SITES[r["id"]]["layouts"] for i in k.split("+")}
        for lot in keys - geo.keys():
            a = next(
                a for x in r["lots"] for a in TABLE[x]["neighbours"] if a["lot"] == lot
            )
            data = get(
                lot,
                TABLE[r["lots"][0]]["url"] + "/query",
                dict(
                    f="geojson",
                    outSR=4326,
                    geometryPrecision=9,
                    outFields="PARCEL_ID",
                    where=f"PARCEL_ID='{lot}'",
                ),
            )
            if not data:
                continue
            matches = []
            for f in json.loads(data)["features"]:
                p = sh.make_valid(sh.geometry.shape(f["geometry"]))
                if (
                    abs(transform(w.projector(p.centroid.x)[0], p).area - a["area_m2"])
                    < 0.001
                ):
                    matches.append(f["geometry"])
            if len(matches) == 1:
                save(WORK / (lot + ".geo"), {lot: matches[0]})


def acquire():
    recover()
    catalog()
    geo = n.geometries()
    tasks = {}
    for r in [*ROUTES, *ROWS]:
        name = r["lots"][0]
        ids = (
            set(r["lots"])
            if r in ROUTES
            else {x for k in SITES[r["id"]]["layouts"] for x in k.split("+")}
        )
        poly = sh.union_all([geo[k] for k in ids if k in geo]).buffer(0.00011)
        for k, url in urls(name).items():
            if "QL2" in url or (
                r in ROUTES
                and name != "PP-59"
                and sh.box(*read(WORK / (name + ".tiles"))[k]["bounds"]).intersects(
                    poly
                )
            ):
                tasks[k] = url
    print("tasks", len(tasks), flush=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch_tile, tasks.items()))


def state_window(name, ql2=False):
    # Bilinear working grid with a shared origin. Fill only valid tile cells.
    files = [
        WORK / (k + ".tif")
        for k in sorted(urls(name))
        if (WORK / (k + ".tif")).exists()
        and (not ql2 or "femahq-2020/QL2/DEMs/" in urls(name)[k])
    ]
    if not files:
        return
    out = WORK / "state"
    out.mkdir(exist_ok=True)
    pieces = []
    for f in files:
        with rio.open(f) as src:
            if src.res not in ((1, 1), (0.5, 0.5)):
                raise ValueError("resolution")
            xmin, ymin, xmax, ymax = rio.warp.transform_bounds(
                src.crs, 32612, *src.bounds
            )
            x, y, X, Y = [
                int(fn(v / 3)) * 3
                for v, fn in zip(
                    [xmin, ymin, xmax, ymax], [np.floor, np.floor, np.ceil, np.ceil]
                )
            ]
            t = rio.transform.from_origin(x, Y, 3, 3)
            z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
            reproject(
                src.read(1, masked=True).filled(np.nan),
                z,
                src_transform=src.transform,
                src_crs=src.crs,
                dst_crs=32612,
                dst_transform=t,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            pieces.append((x, y, X, Y, z))
    x = min(i[0] for i in pieces)
    y = min(i[1] for i in pieces)
    X = max(i[2] for i in pieces)
    Y = max(i[3] for i in pieces)
    grid = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
    for a, c, d, e, z in pieces:
        block = grid[(Y - e) // 3 : (Y - c) // 3, (a - x) // 3 : (d - x) // 3]
        np.copyto(block, z, where=np.isnan(block))
    np.save(out / (name + ".npy"), grid)
    save(
        out / (name + ".info"),
        dict(
            bounds=[x, y, X, Y],
            epsg=32612,
            tiles=[f.stem for f in files],
            sha256=hashlib.sha256(grid.tobytes()).hexdigest(),
        ),
    )


def evaluate(r, ids, source=WORK, detail=False):
    geo = n.pool_geo()
    p = sh.union_all([geo[i] for i in ids])
    job = dict(n.row(n.key(ids), p), floor_m=r["snow"]["floor_m"])
    w.CACHE = WORK
    with patch.object(n, "WORK", source):
        if not detail:
            return n.evaluate(job)
        data = n.window(job)
        if not data:
            return
        (z, t), used = data
        mask = n.audit.geometry_mask
        _, poly, _ = n.audit.route.project(job)
        inside = mask([poly], z.shape, t, invert=True)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        steep = (slope > 35) & inside
        run, sustained = n.audit.route.terrain.steep_runs(z, steep, 3)
        a = n.audit.analyse(
            dict(job, rule="R0", road_m=poly.distance(n.roads(p, job["lon"]))), (z, t)
        )
        # Evaluate geometry only. A route may never jump between components.
        fwd = w.projector(job["lon"])[0]
        result = dict(
            windows=used,
            vertical_m=a["vertical_m"],
            return_m=a["return_m"],
            steep_run_m=run,
            steep_pct=a["pct_35p"],
        )
        for key in ["cat", "return_line"]:
            line = a[key]
            if not line:
                result[key] = dict(clear=False, reason="no mapped route")
                continue
            g = transform(fwd, sh.LineString(line["polyline"]))
            hits = mask([g], z.shape, t, invert=True, all_touched=True)
            result[key] = dict(
                clear=n.clear(line, sustained, t, poly, fwd),
                length_m=line["length_m"],
                steep_cells=int(steep[hits].sum()),
                sustained_cells=int(sustained[hits].sum()),
                outside_m=g.difference(poly).length,
            )
            if key == "return_line":
                uphill = inside & (z > np.nanmax(z[hits]))
                result["steep_above_return_m2"] = int((steep & uphill).sum()) * 9
        return result


def calibrate():
    checks = []
    for r in ROUTES:
        name = r["lots"][0]
        if name == "PP-59":
            continue
        state_window(name)
        a = SITES[r["id"]]["parent"]
        b1 = evaluate(r, r["lots"], WORK / "state")
        if not b1:
            print("missing", name)
            continue
        dif = {k: b1[k] - a[k] for k in ["vertical_m", "return_m"]}
        same = (b1["steep_max_run_m"] >= 100) == (a["steep_max_run_m"] >= 100)
        checks.append(
            dict(
                id=r["id"],
                delta=dif,
                same_steep=same,
                accepted=same and max(map(abs, dif.values())) <= 0.5,
            )
        )
    print(checks)
    save(WORK / "controls", checks)


def wide():
    from multiprocessing import get_context

    geo = n.geometries()
    tasks = []
    for r in ROWS:
        key = r["lots"][0]
        if key not in [
            "PP-59",
            "00-0000-0958",
            "PP-61",
            "00-0000-1238",
            "00-0002-2176",
        ]:
            continue
        name = "wide-" + key
        old = read(BASE / "windows.json")["windows"][key]
        catalog = old.get("products") or read(WORK / (key + ".tnm"))
        selected = [u for u in catalog if "_UT_StatewideNCentral_2020_A20.tif" in u]
        assert selected
        save(WORK / (name + ".json"), selected)
        ids = {i for k in SITES[r["id"]]["layouts"] for i in k.split("+")}
        p = sh.union_all([geo[i] for i in ids])
        tasks.append((name, n.row(name, p)))
    with get_context("spawn").Pool(4) as pool:
        pool.map(pool_download, tasks, chunksize=1)


def seam():
    r = next(r for r in ROUTES if r["lots"][0] == "00-0000-0958")
    geo = n.geometries()
    ids = {i for k in SITES[r["id"]]["layouts"] for i in k.split("+")}
    poly = sh.union_all([geo[i] for i in ids])
    initial = read(BASE / "windows.json")["initial_failures"][r["lots"][0]]
    name = "seam-" + r["lots"][0]
    save(
        WORK / (name + ".json"),
        [s for s in initial["products"] if "_UT_StatewideNCentral_2020_A20.tif" in s],
    )
    pool_download((name, n.row(name, poly)))


def equivalence():
    d = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_lidar_ept/sources.json"], cwd=ROOT
        )
    )["equivalence"]["ugrc"]
    assert d["accepted"] and len({x["id"] for x in d["controls"] if x["accepted"]}) >= 2
    return d


def ugrc():
    save(
        OUT / "calibration.json",
        dict(
            pin=PIN,
            flaming_gorge=equivalence(),
            northern_central=read(WORK / "controls"),
        ),
    )
    for r in ROWS:
        name = r["lots"][0]
        if r["county"] not in ("Weber", "Cache", "Rich"):
            continue
        assert any("femahq-2020/QL2/DEMs/" in url for url in urls(name).values())
        state_window(name, ql2=True)
        print(name, flush=True)


def contact(p, q):
    cut = p.intersection(q)
    width = 0.0
    if cut.area:
        width = max(n.ob.overlap(x, cut)["max_depth_m"] for x in (p, q))
    return dict(
        gap_m=p.distance(q),
        shared_m=p.boundary.intersection(q.boundary).length,
        overlap_m2=cut.area,
        depth_m=width,
        connected=bool(cut.length and width <= 5),
    )


def connection(ids, geo):
    import itertools

    graph = {x: set() for x in ids}
    links = {}
    for x, y in itertools.combinations(ids, 2):
        fwd = w.projector(geo[x].centroid.x)[0]
        a = contact(transform(fwd, geo[x]), transform(fwd, geo[y]))
        links[n.key([x, y])] = a
        if a["connected"]:
            graph[x].add(y)
            graph[y].add(x)
    seen = {ids[0]}
    for _ in ids:
        seen.update(set().union(*(graph[i] for i in seen)))
    union = sh.union_all([geo[i] for i in ids])
    return dict(
        connected=seen == set(ids) and union.geom_type == "Polygon",
        links=links,
        parts=len(sh.get_parts(union)),
    )


def run(item):
    setup()
    r, k = item
    dest = WORK / (r["id"] + "_" + k + ".result")
    if dest.exists():
        return
    if n.shutil.disk_usage(ROOT).free < 5 * 2**30:
        raise RuntimeError("disk guard")
    ids = k.split("+")
    c = connection(ids, n.pool_geo())
    if not c["connected"]:
        save(
            dest,
            dict(
                connectivity=c,
                status="excluded",
                reason="no connected union with qualifying edges",
            ),
        )
        return
    source = WORK / "state" if r["county"] in ("Rich", "Cache", "Weber") else WORK
    x = evaluate(r, ids, source)
    if x and x["status"] == "measured":
        save(
            dest, dict(connectivity=c, source="UGRC" if source != WORK else "USGS", **x)
        )
        print(k, x["assessment"], flush=True)


def jobs():
    for r in ROWS:
        for k in SITES[r["id"]]["layouts"]:
            if ORIG[k]["fits"][str(r["snow"]["floor_m"])]["status"] == "pending_retry":
                yield r, k


def compute():
    from multiprocessing import get_context

    with get_context("spawn").Pool(3) as pool:
        for _ in pool.imap_unordered(run, list(jobs()), chunksize=2):
            guard()


def trace():
    results = {}
    for r in ROUTES:
        ids = r["lots"]
        c = connection(ids, n.pool_geo())
        parts = [ids] if c["connected"] else [[x] for x in ids]
        details = {n.key(group): evaluate(r, group, detail=True) for group in parts}
        if not all(details.values()):
            continue
        x = next(iter(details.values()))
        both = c["connected"] and x["cat"]["clear"] and x["return_line"]["clear"]
        verdict = (
            ("steep review" if x["steep_run_m"] >= 100 else "clear") if both else "fail"
        )
        replay = evaluate(r, ids) if c["connected"] else None
        results[r["id"]] = dict(
            connectivity=c, parts=details, verdict=verdict, rerun=replay
        )
        print(r["id"], verdict, details, flush=True)
    save(OUT / "routes.json", results)


def route_note(row):
    parts = ["Lidar route check · " + row["verdict"]]
    if not row["connectivity"]["connected"]:
        edge = next(iter(row["connectivity"]["links"].values()))
        parts.append(
            f"Point contact only · gap {edge['gap_m']} m, shared edge {edge['shared_m']} m. No combined route."
        )
    for k, m in row["parts"].items():
        parts.append(
            f"{k} · {m['steep_pct']}% above 35° · longest steep run {m['steep_run_m']} m"
        )
        for field, label in [("cat", "Cat"), ("return_line", "Return")]:
            line = m[field]
            parts.append(
                f"{label} {'clear' if line['clear'] else 'failed'} · {line['length_m']} m · {line['steep_cells']} cells above 35°, {line['sustained_cells']} sustained"
                if "length_m" in line
                else label + " unavailable"
            )
        if "steep_above_return_m2" in m:
            parts.append(
                f"{m['steep_above_return_m2']} m² above 35° higher than the top of the return · exposure indicator only, avalanche hazard unknown"
            )
    return " · ".join(parts)


def missing_cells(poly, source):
    """Count non-finite required cells on the same 3 m lattice as #406."""
    p = transform(w.projector(poly.centroid.x)[0], poly)
    x, y, X, Y = [
        int(fn(v / 3)) * 3
        for v, fn in zip(p.buffer(12).bounds, [np.floor, np.floor, np.ceil, np.ceil])
    ]
    t = rio.transform.from_origin(x, Y, 3, 3)
    need = n.audit.geometry_mask(
        [p.buffer(5)], ((Y - y) // 3, (X - x) // 3), t, invert=True
    )
    for f in source.glob("*.npy"):
        meta = read(f.with_suffix(".info"))
        a, b0, c, d = meta["bounds"]
        l, r, top, bot = max(x, a), min(X, c), min(Y, d), max(y, b0)
        if l >= r or bot >= top:
            continue
        target = need[(Y - top) // 3 : (Y - bot) // 3, (l - x) // 3 : (r - x) // 3]
        target[
            np.isfinite(
                np.load(f, mmap_mode="r")[
                    (d - top) // 3 : (d - bot) // 3, (l - a) // 3 : (r - a) // 3
                ]
            )
        ] = False
    return int(need.sum())


def publish():
    import copy

    guard()
    trace()
    routes = read(OUT / "routes.json")
    assert len(routes) == 3
    ledger = copy.deepcopy(ORIG)
    attempts = {}
    for r, k in jobs():
        pid = r["id"]
        dest = WORK / (pid + "_" + k + ".result")
        if dest.exists():
            record = read(dest)
        else:
            ids = k.split("+")
            c = connection(ids, n.pool_geo())
            assert c["connected"]
            source = (
                WORK / "state" if r["county"] in ("Weber", "Cache", "Rich") else WORK
            )
            shape = sh.union_all([n.pool_geo()[i] for i in ids])
            missing = missing_cells(shape, source)
            assert missing > 0, k
            name = "wide-" + r["lots"][0]
            meta = WORK / (name + ".info")
            error = read(meta).get("reason") if meta.exists() else None
            if source == WORK and (WORK / ("seam-" + r["lots"][0] + ".info")).exists():
                meta = WORK / ("seam-" + r["lots"][0] + ".info")
                error = read(meta).get("reason")
            if meta.exists() and read(meta).get("host") == "download limit":
                error = "2 GiB reservation limit"
            if not error or error == "incomplete coverage":
                error = "incomplete 1 m coverage including 5 m halo"
            host = (
                "storage.googleapis.com"
                if source != WORK
                else "prd-tnm.s3.amazonaws.com"
            )
            record = dict(
                status="pending_retry",
                host=host,
                reason=error,
                missing_grid_cells=missing,
                connectivity=c,
            )
        attempts.setdefault(pid, {})[k] = record
        ledger[k]["fits"][str(r["snow"]["floor_m"])] = record
    save(OUT / "layouts.json", attempts)
    summary = WORK / "report"
    summary.mkdir(exist_ok=True)
    for name in ["travel", "land", "adjacency"]:
        path = summary / (name + ".json")
        if not path.exists():
            path.symlink_to(BASE / path.name)
    save(summary / "layouts.json", ledger)
    with patch.multiple(b, OUT=summary, CARDS=summary / "cards.json"):
        b.report()
    sites = read(summary / "sites.json")
    cards = read(summary / "cards.json")

    # A shared layout can appear under several parents. Count each footprint/floor once.
    def pending(records):
        return sum(
            x["status"] == "pending_retry"
            for v in records.values()
            for x in v["fits"].values()
        )

    before, after = pending(ORIG), pending(ledger)
    assert before == 574 and after >= 30
    result = {}
    for r in ROWS:
        pid = r["id"]
        site = sites[pid]
        if pid in attempts:
            counts = n.defaultdict(int)
            for rec in attempts[pid].values():
                if rec["status"] == "pending_retry":
                    counts[rec["host"] + " · " + rec["reason"]] += 1
            if site["outcome"] == "pending_retry" and counts:
                site["reason"] = "; ".join(f"{v} × {k}" for k, v in counts.items())
            if "PP-59" in r["lots"]:
                link = next(iter(routes[pid]["connectivity"]["links"].values()))
                site["reason"] = (
                    f"Point contact only, gap {link['gap_m']} m and shared boundary length {link['shared_m']} m. Parent cannot be joined."
                )
            site["pending_before"] = SITES[pid]["pending"]
            site["outstanding_reasons"] = dict(counts)
            cards[
                pid
            ] += f" · Utah recheck · {site['pending_before']} pending before, {site['pending']} after"
            if counts:
                cards[pid] += " · " + " · ".join(
                    f"{v} × {k}" for k, v in counts.items()
                )
            result[pid] = site
        if pid in routes:
            cards[pid] += " · " + route_note(routes[pid])
    save(OUT / "sites.json", dict(before=before, after=after, sites=result))
    save(OUT / "handoff.json", read(summary / "handoff.json"))
    save(b.CARDS, cards)
    save(
        OUT / "sources.json",
        dict(
            start_free=read(WORK / "start"),
            end_free=guard(),
            limit=n.LIMIT,
            bytes_reserved=int((WORK / "bytes").read_text()),
            requests={f.stem: read(f) for f in sorted(WORK.glob("*.http"))},
            tnm={f.stem: read(f) for f in sorted(WORK.glob("*.tnm"))},
            windows={f.stem: read(f) for f in sorted(WORK.glob("*.info"))},
            state_windows={
                f.stem: read(f) for f in sorted((WORK / "state").glob("*.info"))
            },
            tiles={f.stem: read(f) for f in sorted(WORK.glob("*.tile"))},
        ),
    )
    print(before, after)


if __name__ == "__main__":
    setup()
    stages = {
        f.__name__: f
        for f in [
            prepare,
            routes,
            seam,
            acquire,
            calibrate,
            wide,
            ugrc,
            compute,
            trace,
            publish,
        ]
    }
    stages[sys.argv[1]]()
