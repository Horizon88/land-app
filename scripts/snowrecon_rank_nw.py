"""Ranked Northwest footprint audit. Never persist cadastral responses."""

from pathlib import Path
import json, os, subprocess, requests, re
import snowrecon_exposure as e
from snowrecon_exposure import n, a, sh, read, save, transform
from snowrecon_ut_blocks_finish import contact, connection
import snowrecon_us_gates as us
import numpy as np

W = Path(os.getenv("NW_WORK", "/tmp/nw51"))
OUT = e.D / "snowrecon_us_rank_nw"


def guard():
    free = (
        int(subprocess.check_output(["df", "-k", str(W)], text=True).splitlines()[-1].split()[3]) * 1024
    )
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


def fetch(folder, url, params, limit=8000000):
    before = guard()
    log = folder / "log"
    used = sum(json.loads(x)["bytes"] for x in log.read_text().splitlines()) if log.exists() else 0
    if used + limit > 2**31:
        raise RuntimeError("budget")
    rec = dict(url=url, before=before, bytes=0)
    try:
        with requests.get(url, params=params, stream=True, timeout=45) as r:
            rec["http"] = r.status_code
            if r.status_code != 200:
                raise RuntimeError("HTTP " + str(r.status_code))
            data = bytearray()
            for chunk in r.iter_content(65536):
                rec["bytes"] += len(chunk)
                if len(data) > limit:
                    raise RuntimeError("response too large")
                data.extend(chunk)
            d = json.loads(data)
            if "error" in d:
                raise RuntimeError("service " + str(d["error"].get("code")))
            return d
    finally:
        rec["after"] = guard()
        with log.open("a") as f:
            f.write(json.dumps(rec) + "\n")


MT = n.ob.co.DNRC
PAD = n.ob.mt.west.PAD
STATE = n.ob.mt.MT + "2"
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"


def folder(uid):
    p = W / uid
    p.mkdir(exist_ok=True, parents=True)
    return p


def query(w, url, fields, where="1=1", bounds=None):
    args = dict(
        where=where,
        outFields=fields,
        returnGeometry="true",
        geometryPrecision=9,
        outSR=4326,
        f="geojson",
    )
    if bounds:
        args.update(
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
    d = fetch(w, url + "/query", args, 30000000)
    if d.get("exceededTransferLimit") or d.get("properties", {}).get("exceededTransferLimit"):
        raise RuntimeError("transfer limit")
    for x in d["features"]:
        if x["geometry"]:
            yield x["properties"], sh.make_valid(sh.geometry.shape(x["geometry"]))


def collect(uid, lot, url=MT, field="PARCELID", token="OwnerName"):
    w = folder(uid)

    def parcels(**kw):
        for r, g in query(w, url, ",".join(filter(None, [field, token])), **kw):
            k = str(r[field]).strip()
            if not re.fullmatch("[0-9]{10,18}", k):
                k = None
            yield k, g, n.ob.normalize(r[token]) if token and r.get(token) else None

    (root,) = list(parcels(where=f"{field}='{lot}'"))
    assert root[0] == lot
    area = root[1]
    fwd = n.w.projector(area.centroid.x)[0]
    ledger = {}
    geo = {lot: sh.geometry.mapping(area)}
    for i, (k, g, t) in enumerate(parcels(bounds=area.buffer(0.0001).bounds)):
        if k == lot or not g.intersects(area):
            continue
        key = k or "unidentified-" + str(i)
        if key in ledger:
            key += "-part" + str(i)
        v = contact(transform(fwd, area), transform(fwd, g))
        same = bool(k and t and t == root[2])
        reason = (
            "corner only"
            if not v["shared_m"] and not v["overlap_m2"]
            else (
                "depth exceeds 5 m"
                if not v["connected"]
                else (
                    "unknown ownership"
                    if not t or not root[2]
                    else "different block" if not same else "eligible"
                )
            )
        )
        ledger[key] = dict(block=uid if same else None, contact=v, reason=reason)
        if reason == "eligible":
            geo[key] = sh.geometry.mapping(g)
    save(
        w / "ledger",
        dict(
            root=lot,
            source=url,
            contacts=ledger,
            block=uid if root[2] else None,
            classification="unknown",
        ),
    )
    save(w / "geo", geo)
    print(uid, len(ledger), list(geo), flush=True)


def survey(uid):
    w = folder(uid)
    geo = sh.union_all([sh.geometry.shape(x) for x in read(w / "geo").values()])
    box = geo.buffer(0.006).bounds
    for k, ds in [("dem", "Digital Elevation Model (DEM) 1 meter"), ("lpc", "Lidar Point Cloud (LPC)")]:
        if (w / k).exists():
            continue
        d = fetch(w, TNM, dict(bbox=",".join(map(str, box)), datasets=ds, max=500))
        save(w / k, d)
        print(uid, k, d["total"], [x["title"] for x in d["items"][:3]], flush=True)


def tile(uid, item):
    from concurrent.futures import ThreadPoolExecutor
    import snowrecon_nv_mt_lidar_floor as nv

    url = item["downloadURL"]
    path = W / url.split("/")[-1]
    if path.exists():
        assert (
            path.with_suffix(".proof").exists()
            and nv.identity(path)["sha256"] == read(path.with_suffix(".proof"))["native"]["sha256"]
        )
        return path
    w = folder(uid)
    before = guard()
    with requests.get(url, headers={"Range": "bytes=0-0"}, timeout=45) as r:
        assert r.status_code == 206 and len(r.content) == 1
        size = int(r.headers["Content-Range"].split("/")[-1])
        with (w / "transfer").open("a") as f:
            f.write(
                json.dumps(
                    dict(url=url, start=0, end=0, bytes=1, before=before, after=guard(), http=206)
                )
                + "\n"
            )
    if guard() < 5 * 2**30 + 3 * size:
        raise RuntimeError("disk guard")
    chunks = 4 * 2**20

    def part(i):
        nonlocal remaining
        end = min(i + chunks, size) - 1
        for trial in range(3):
            with lock:
                remaining -= end - i + 1
                if remaining < 0:
                    raise RuntimeError("budget")
            rec = dict(url=url, start=i, end=end, before=guard(), bytes=0)
            try:
                with requests.get(
                    url, headers={"Range": f"bytes={i}-{end}"}, timeout=70, stream=True
                ) as r:
                    rec["http"] = r.status_code
                    if r.status_code in (401, 403):
                        raise RuntimeError("access denied")
                    if r.status_code != 206 or r.headers["Content-Range"] != f"bytes {i}-{end}/{size}":
                        raise ValueError("bad range")
                    data = bytearray()
                    for chunk in r.iter_content(65536):
                        data.extend(chunk)
                        rec["bytes"] += len(chunk)
                    if len(data) == end - i + 1:
                        return data
            except requests.exceptions.SSLError:
                raise
            except (requests.RequestException, ValueError):
                pass
            finally:
                rec["after"] = guard()
                with (w / "transfer").open("a") as f:
                    f.write(json.dumps(rec) + "\n")
        raise RuntimeError("missing range")

    used = sum(
        json.loads(x)["bytes"]
        for k in ["transfer", "log"]
        if (w / k).exists()
        for x in (w / k).read_text().splitlines()
    )
    if used + size > 2**31:
        raise RuntimeError("budget")
    # Reserve concurrent range retries before starting requests.
    import threading

    lock = threading.Lock()
    remaining = 2**31 - used
    with ThreadPoolExecutor(6) as pool, path.with_suffix(".part").open("wb") as f:
        for buf in pool.map(part, range(0, size, chunks)):
            f.write(buf)
    src = path.with_suffix(".part")
    proof = nv.identity(src)
    with a.rio.open(src) as d:
        cog = d.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
    if not cog:
        nv.convert(src, path.with_suffix(".cog"))
        converted = nv.identity(path.with_suffix(".cog"))
        assert proof == converted
        path.with_suffix(".cog").unlink()
    save(
        path.with_suffix(".proof"),
        dict(url=url, bytes=size, native=proof, cog=cog, verified=proof if cog else converted),
    )
    src.replace(path)
    print(path.name, cog, size, flush=True)
    return path


SNO = "https://gismaps.snoco.org/snocogis/rest/services/cadastral/tax_parcels/MapServer"
WA = "PNW-53061-27082500100100"
RANK = read(OUT / "ranking.json")["sites"]


def geometry(w):
    return {k: sh.geometry.shape(v) for k, v in read(w / "geo").items()}


def land(uid):
    w = W / uid
    area = sh.union_all(list(geometry(w).values()))
    box = area.envelope.buffer(0.012)
    for key, url, fields, where in [
        ("pad", PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL"),
        ("state", STATE, "OBJECTID", "1=1"),
    ]:
        if (w / key).exists() or uid == WA and key == "state":
            continue
        rows = []
        for attr, g in query(w, url, fields, where, box.bounds):
            clipped = g.intersection(box)
            if not clipped.is_empty:
                rows.append(
                    dict(forest=attr.get("Mang_Name") == "USFS", geometry=sh.geometry.mapping(clipped))
                )
        save(w / key, rows)
        print(uid, key, len(rows), flush=True)
    roads = n.roads(area, area.centroid.x)
    print(uid, "roads", roads is not None, flush=True)


def wa():
    return next(r for r in read(e.DOC / "pnw-sweep/index.json")["rows"] if r["snowrecon_id"] == WA)


def washington():
    w = folder(WA)
    response = fetch(w, SNO, {"f": "json"})
    if response.get("status") != "error" or not any(
        "Could not access any server machines" in m for m in response.get("messages", [])
    ):
        raise RuntimeError("County service changed. Recheck fields and ownership before replay.")
    row = wa()
    save(w / "geo", {row["parcel"]: row["geometry"]})
    save(
        w / "ledger",
        dict(
            root=row["parcel"],
            classification="unknown",
            source=SNO,
            status="pending_retry (gismaps.snoco.org)",
            reason="Could not access any server machines.",
        ),
    )
    survey(WA)
    land(WA)
    for item in read(w / "dem")["items"]:
        tile(WA, item)


def wa_ring():
    w = folder(WA)
    url = read(e.DOC / "owner-blocks/west/sources.json")["WA"]["url"]
    g = next(iter(geometry(w).values()))
    rows = list(query(w, url, "ORIG_PARCEL_ID", "1=1", g.buffer(0.0002).bounds))
    print("county", len(rows))
    key = wa()["parcel"]
    geo = {r["ORIG_PARCEL_ID"]: p for r, p in rows}
    area = geo[key]
    fwd = n.w.projector(area.centroid.x)[0]
    d = read(w / "ledger")
    d["geometry_source"] = url
    d["contacts"] = {
        k: dict(
            block=None,
            contact=contact(transform(fwd, area), transform(fwd, p)),
            reason="unknown ownership",
        )
        for k, p in geo.items()
        if k != key and p.intersects(area) and re.fullmatch("[0-9]{10,18}", k or "")
    }
    save(w / "ledger", d)


def grid(w, geo):
    import math
    from rasterio.warp import reproject, Resampling, transform_bounds

    area = sh.union_all(list(geo.values()))
    epsg, p, _ = a.route.project(n.row(w.name, area))
    x, y, X, Y = [
        int(fn(v / 3)) * 3
        for fn, v in zip([math.floor, math.floor, math.ceil, math.ceil], p.buffer(150).bounds)
    ]
    z = np.full((Y - y, X - x), np.nan, "float32")
    t = a.Affine(1, 0, x, 0, -1, Y)
    windows = []
    for item in read(w / "dem")["items"]:
        path = W / item["downloadURL"].split("/")[-1]
        with a.rio.open(path) as src:
            win = src.window(*transform_bounds(epsg, src.crs, x - 5, y - 5, X + 5, Y + 5))
            if not a.rio.windows.intersect(win, a.rio.windows.Window(0, 0, src.width, src.height)):
                continue
            win = (
                win.intersection(a.rio.windows.Window(0, 0, src.width, src.height))
                .round_offsets()
                .round_lengths()
            )
            tmp = np.full_like(z, np.nan)
            reproject(
                src.read(1, window=win, masked=True).filled(np.nan),
                tmp,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=epsg,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.nearest,
            )
            fill = np.isnan(z) & np.isfinite(tmp)
            np.copyto(z, tmp, where=fill)
            windows.append(dict(tile=path.name, cells=int(fill.sum())))
    meta = dict(bounds=[x, y, X, Y], epsg=epsg, windows=windows)
    save(w / "block.info", meta)
    np.save(w / "block.npy", z)
    return z, t, meta


def private(w, geo, z, t):
    fwd, inv, _ = n.w.projector(next(iter(geo.values())).centroid.x)
    entries = read(w / "pad") + ([] if w.name == WA else read(w / "state"))
    forest = sh.union_all(
        [transform(fwd, sh.geometry.shape(x["geometry"])) for x in entries if x["forest"]]
    )
    public = sh.union_all([sh.geometry.shape(x["geometry"]) for x in entries])
    clipped = {}
    info = {}
    for k, p in geo.items():
        full = transform(fwd, p)
        cut = transform(fwd, p.intersection(public))
        overlap = n.ob.overlap(full, cut)
        clipped[k] = p.difference(public)
        q = transform(fwd, clipped[k])
        high = None
        if not forest.is_empty and q.distance(forest) <= 5:
            band = a.geometry_mask([q.intersection(forest.buffer(5.05))], z.shape, t, invert=True)
            ix = np.flatnonzero(band & np.isfinite(z))
            for j in ix[np.argsort(-z.flat[ix], kind="stable")]:
                y, x = divmod(int(j), z.shape[1])
                pt = sh.Point(t * (x + 0.5, y + 0.5))
                if q.covers(pt) and pt.distance(forest) <= 5:
                    lon, lat = inv(pt.x, pt.y)
                    high = dict(
                        lot=k,
                        lon=lon,
                        lat=lat,
                        elevation_m=float(z.flat[j]),
                        distance_m=pt.distance(forest),
                    )
                    break
        info[k] = dict(
            public_m2=cut.area,
            depth_m=overlap["max_depth_m"] if overlap else 0,
            forest_m=q.distance(forest) if not forest.is_empty else None,
            high=high,
        )
    return clipped, info


def snow(g):
    from unittest.mock import patch

    def cached(name, url):
        return (us.sl.CACHE / name).read_text()

    with patch.object(us.sl, "fetch", cached):
        fit = us.floor(g.centroid.y, g.centroid.x)
    return dict(
        floor_m=fit["floor_m"], n=fit["n"], r2=fit["r2"], stations=[x["id"] for x in fit["stations"]]
    )


def measure(w, key, g, z, t, roads):
    job = n.row(key, g)
    epsg, p, inv = a.route.project(job)
    fwd = n.w.projector(g.centroid.x)[0]
    need = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    miss = int((need & ~np.isfinite(z)).sum())
    fit = snow(g)
    r = dict(required=int(need.sum()), missing=miss, fit=fit, road_m=p.distance(roads))
    if miss:
        return dict(r, status="pending_lidar")
    small = np.empty((z.shape[0] // 3, z.shape[1] // 3), dtype="float32")
    t3 = t * a.Affine.scale(3)
    e.reproject(
        z,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=e.Resampling.bilinear,
    )
    z3 = small.astype(float)
    mask = a.geometry_mask([p], z3.shape, t3, invert=True)
    slope = e.slope(z3, 3)
    run, sustained = a.route.terrain.steep_runs(z3, mask & (slope > 35), 3)
    # The shared descent maximises drop. Without a fit, report only terrain and routes.
    edges = a.route.links(z3, mask, p, t3)
    line = a.route.descent(edges, z3, slope, fit["floor_m"] if fit["floor_m"] is not None else -np.inf)
    top = int(np.where(mask, z3, -np.inf).argmax())
    low = int(np.where(mask, z3, np.inf).argmin())
    base = line[-1] if line else low
    routes = {}
    for name, indices in [
        ("return", line),
        ("cat", a.route.ascent(edges, z3, base, top, 25)),
        ("tracked", a.route.ascent(edges, z3, base, top, 15)),
    ]:
        detail = a.route.describe(indices, z3, t3, p, inv)
        if detail:
            detail.pop("grade_deg", None)
        routes[name] = dict(clear=n.clear(detail, sustained, t3, p, fwd), line=detail)
    ret = routes["return"]["line"]
    drop = ret["vertical_m"] if ret else 0.0
    exp = e.measure("block", dict(job, line=ret["polyline"]), w) if ret else dict(reason="no return")
    r.update(
        routes=routes,
        return_m=drop,
        margin_m=drop - 150,
        relief_m=float(z3.flat[top] - z3.flat[low]),
        steep_pct=float(100 * (slope[mask] > 35).mean()),
        steep_max_run_m=run,
        exposure=exp,
    )
    if fit["floor_m"] is None:
        return dict(r, status="pending_floor")
    raw = a.analyse(dict(job, rule="R0", road_m=r["road_m"], floor_m=fit["floor_m"]), (z3, t3))
    assert raw["return_m"] == drop
    decision, short = n.ob.classify(raw, routes["cat"]["clear"], routes["return"]["clear"])
    return dict(
        r,
        status="measured",
        assessment=decision,
        shortfall=short,
        gates=raw["gates"],
        days=raw["days"],
        vertical_m=raw["vertical_m"],
    )


def evaluate(uid):
    w = folder(uid)
    guard()
    geo = geometry(w)
    root = read(w / "ledger")["root"]
    z, t, meta = grid(w, geo)
    clipped, info = private(w, geo, z, t)
    print(uid, info, flush=True)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    graph = {k: {v for v in geo if k != v and connection([k, v], geo)["connected"]} for k in geo}
    groups = {n.key(g): sh.union_all([clipped[i] for i in g]) for g in n.ob.groups(graph, [root])}
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, sh.geometry.mapping(g)] for k, g in groups.items()])],
    )
    rows = {}
    for k, g in groups.items():
        check_prior([k])
        r = measure(w, k, g, z, t, roads)
        r["getting_there_km"] = n.travel(access, k)
        rows[k] = r
        print(k, r["status"], r["missing"], r.get("return_m"), r["fit"]["n"], flush=True)
    save(w / "result", dict(grid=meta, details=info, layouts=rows))


def choose(rows, root, details):
    # Keep an already clear parent. Do not promote unverified additions.
    def key(k):
        r = rows[k]
        road = r["road_m"] <= us.CFG["road_limit_m"]
        corner = any(details[i]["high"] for i in k.split("+"))
        clear = all(r["routes"][j]["clear"] for j in ("cat", "return")) if "routes" in r else False
        return (
            r.get("assessment") == "pass",
            road and clear and corner,
            r.get("return_m", -1) >= 150,
            -k.count("+") if r.get("return_m", -1) >= 150 else 0,
            r.get("return_m", -1),
            -k.count("+"),
        )

    if rows[root].get("assessment") == "pass":
        return root
    candidates = [k for k in rows if k == root or all(details[i]["depth_m"] <= 5 for i in k.split("+"))]
    return max(candidates, key=key)


def prior(uid):
    gaps = {
        k: "gap"
        for k in [
            "contacts",
            "layouts",
            "forest_corner",
            "parent_lidar",
            "best_lidar",
            "steep",
            "exposure",
            "exact_margins",
        ]
    }
    if uid == WA:
        gaps.update(
            contacts="done · docs/snowrecon_us/owner-blocks/west/wa/ledger.json.gz · WA-Snohomish-27082500100100 (edge ledger only)",
            layouts="gap · ownership unknown on the six-lot western adjacency group",
            parent_lidar="gap · data/snowrecon_us_or_blocks_lidar.json OBW-WA-4236CE321E7F41CF incomplete coverage",
        )
    return gaps


def summary(uid):
    w = W / uid
    data = read(w / "result")
    ledger = read(w / "ledger")
    geo = geometry(w)
    root = ledger["root"]
    for k, v in ledger["contacts"].items():
        c = v["boundary"] = v.pop("contact")
        v["type"] = "overlap" if c["overlap_m2"] else "edge" if c["shared_m"] else "corner"
        if k in geo:
            link = connection([root, k], geo)
            if not link["connected"]:
                v.update(reason="disconnected whole parcel", parts=link["parts"])
    rows = data["layouts"]
    best = choose(rows, root, data["details"])
    status = (
        "pending"
        if uid == WA
        else (
            "no_eligible_neighbours"
            if len(rows) == 1
            else (
                "pending"
                if any(x["status"] != "measured" for x in rows.values())
                else "no_better_layout" if best == root else "block_improvement"
            )
        )
    )
    screen = next(
        json.loads(line.strip().rstrip(","))
        for line in (e.DOC / "land-screen.js").read_text().splitlines()
        if line.strip().startswith('["' + uid + '"')
    )
    return dict(
        data,
        before=prior(uid),
        ledger=ledger,
        best=best,
        outcome=status,
        rule10=screen[1],
        built_on=screen[2],
        reason=ledger.get("status") or ("R0 floor unverified" if status == "pending" else status),
    )


def lines(s):
    root = s["ledger"]["root"]
    primary = s["layouts"][root]
    label = "USGS 1 m · " + (
        "R0 snow floor unverified"
        if primary["status"] == "pending_floor"
        else "Return below 150 m" if primary.get("return_m", 150) < 150 else primary["status"]
    )
    out = [label]
    if s["ledger"].get("status"):
        out.append(
            "Snohomish County parcel service unavailable. State geometry only. Ownership pending."
        )
    eligible = [i for i, x in s["ledger"]["contacts"].items() if x["reason"] == "eligible"]
    out.append(
        f"{len(s['ledger']['contacts'])} adjoining lots · {len(eligible)} connected {'addition' if len(eligible)==1 else 'additions'} confirmed. Comparison only. No new lead."
    )
    for i, c in s["ledger"]["contacts"].items():
        if c.get("parts"):
            out.append(
                f"{i} · {c['boundary']['shared_m']} m shared edge, but the union has {c['parts']} separate parts."
            )
    for k in dict.fromkeys([root, s["best"]]):
        r = s["layouts"][k]
        out.append(("Parent " if k == root else "Best comparison ") + k)
        if r["missing"]:
            out.append(f"{r['missing']}/{r['required']} required cells missing.")
            continue
        out.append(
            f"Return {r['return_m']} m · margin {r['margin_m']} m against 150 m · road gap {r['road_m']} m."
        )
        if r["fit"]["floor_m"] is None:
            out.append(
                f"Terrain only · {r['fit']['n']} qualifying stations within 60 km. Vertical above snow floor and capacity unknown."
            )
        else:
            out.append(f"Vertical above floor {r['vertical_m']} m · capacity {r['days']} days.")
        h = max(
            (s["details"][lot]["high"] for lot in k.split("+") if s["details"][lot]["high"]),
            key=lambda x: x["elevation_m"],
            default=None,
        )
        if h:
            out.append(
                f"Forest edge · {h['elevation_m']} m elevation, {h['distance_m']} m from national forest on {h['lot']}."
            )
        exposure = r["exposure"].get("avalanche_exposure")
        out.append(
            f"Above 35° · {r['steep_pct']}% · longest {r['steep_max_run_m']} m. "
            + (
                "Cat and return clear."
                if all(r["routes"][x]["clear"] for x in ["cat", "return"])
                else "Route clearance unverified."
            )
        )
        if exposure:
            out.append(f"Slopes above return · {exposure['area_m2']} m². Terrain exposure only.")
        for lot in k.split("+"):
            d = s["details"][lot]
            if d["public_m2"]:
                out.append(
                    f"{lot} · public overlap removed · {d['public_m2']} m², depth {d['depth_m']} m."
                    + (" Boundary review." if d["depth_m"] > 5 else "")
                )
        if k != root:
            d = r["getting_there_km"]
            out.append(
                f"Getting there · airstrip {d['strip']} km · public {d['public']} km · airline {d['airline']} km · major {d['major']} km · town {d['town']} km · city 50k {d['city50k']} km · city 100k {d['city100k']} km."
            )
    out.append(
        f"Parent · {s['rule10']}. "
        + ("Built-on flag. " if s["built_on"] else "")
        + "Added lots require separate resort checks. Assessed value, owner class, deed limits, easements, winter access and sale status unknown."
    )
    return out


def cards(sites):
    save(e.DOC / "rank-nw.json", {k: lines(v) for k, v in sites.items()})


def logs(w):
    records = [
        json.loads(x)
        for name in ("log", "transfer")
        if (w / name).exists()
        for x in (w / name).read_text().splitlines()
    ]
    total = sum(x["bytes"] for x in records)
    assert total <= 2**31 and min(min(x["before"], x["after"]) for x in records) >= 5 * 2**30
    return dict(bytes=total, requests=records)


def check_prior(keys):
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    hits = {k: claims[k] for k in keys if k in claims}
    assert all(r["status"] in ("no_lidar", "pending_retry", "pending") for r in hits.values())
    return hits


def publish():
    sites = {x["id"]: summary(x["id"]) for x in RANK}
    runs = {uid: logs(W / uid) for uid in sites}
    if (W / "log").exists():
        runs["discovery"] = logs(W)
    tiles = {p.stem + ".tif": read(p) for p in W.glob("*.proof")}
    hits = check_prior([k for s in sites.values() for k in s["layouts"]])
    handoff = {}
    for uid, s in sites.items():
        root = s["ledger"]["root"]
        for k, r in s["layouts"].items():
            if k == root:
                continue
            handoff[k] = dict(
                parent=uid,
                added=sorted(set(k.split("+")) - {root}),
                status=r["status"],
                getting_there_km=r["getting_there_km"],
                follow_up="Verify title, easements, winter access, sale status, travel and resort affiliation before any lead decision.",
            )
    save(OUT / "sites.json", sites)
    save(OUT / "handoff.json", handoff)
    save(OUT / "sources.json", dict(runs=runs, tiles=tiles, claims_checked=hits, finish_free=guard()))
    cards(sites)


def run():
    W.mkdir(parents=True, exist_ok=True)
    for x in RANK:
        uid = x["id"]
        if uid == WA:
            washington()
            wa_ring()
        else:
            collect(uid, x["lots"][0])
            survey(uid)
            land(uid)
            for item in read(W / uid / "dem")["items"]:
                tile(uid, item)
        evaluate(uid)
    publish()


if __name__ == "__main__":
    run()
