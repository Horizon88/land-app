"""Rule 2 audit. Only equality survives the in-memory cadastral join."""

import json, shutil, re, threading, requests
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from unittest.mock import patch
from datetime import date
import snowrecon_owner_blocks_west as w
from snowrecon_owner_blocks_west import ob, sh, ROOT, read, save
from pathlib import Path
import snowrecon_lidar_audit_mtwy as audit
import numpy as np
from shapely.ops import transform
import os
from functools import lru_cache
from snowrecon_mtid_gaps import counties
import snowrecon_access as access

DATA = ROOT / "data"
DD = DATA / "snowrecon_us_due_diligence"
OUT = DATA / "snowrecon_us_neighbour_evidence"
CLAIMS = DATA / "snowrecon_us_lidar_claims.json"
LIMIT = 2**31
PIN = "d475eb9c979cf1d6f9244c597c3d27ae21c8a890"


def scope():
    packet = read(OUT / "scope.json")
    assert packet["commit"] == PIN
    return packet["sites"]


def pinned_scope():
    import subprocess

    rows = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_lead_verdicts.json"], cwd=ROOT
        )
    )["sites"]
    return sorted(
        (r for r in rows if "neighbour evidence" in r["open_items"] and r["county"] != "Sweet Grass"),
        key=lambda r: (len(r["lots"]), r["id"]),
    )


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise SystemExit("disk guard")
    return free


def collect():
    start = guard()
    claims = read(CLAIMS)
    assert len(claims) == len({frozenset(k.split("+")) for k in claims})
    roots = {}
    for r in scope():
        for lot in r["lots"]:
            roots[lot] = "MT" if r["state"] == "MT" else w.source(r["state"], r["county"])
    meter = [0]
    lock = threading.Lock()
    get = requests.get

    def measured(*args, **kw):
        guard()
        with lock:
            if meter[0] + 8 * 2**20 > LIMIT:
                raise SystemExit("meter")
            meter[0] += 8 * 2**20
        with get(*args, **kw, stream=True, headers={"Accept-Encoding": "identity"}) as res:
            body = res.raw.read(8 * 2**20, decode_content=True)
            if len(body) >= 8 * 2**20:
                raise RuntimeError("response too large")
            res._content = body
            res._content_consumed = True
            with lock:
                meter[0] += len(body) - 8 * 2**20
            return res

    def job(item):
        lot, k = item
        url = ob.co.DNRC if k == "MT" else w.URLS[k]
        pid = "PARCELID" if k == "MT" else w.KEYS.get(k, "PARCEL_ID")

        def rows(where="1=1", box=None):
            if k == "MT":
                for a, p in w.raw(url, list(ob.DNRC_FIELDS), where, box):
                    yield a[pid], p, ob.normalize(a["OwnerName"])
            else:
                for key, p, t, a in w.lot_rows(k, where, box):
                    if k == "WA" and int(a["COUNTY_NM"]) != 33:
                        continue
                    if k == "NV" and str(a["County"]).lower() != "elko":
                        continue
                    yield key, p, t

        result = dict(url=url, date=str(date.today()), neighbours=[])
        try:
            [(key, p, token)] = list(rows(f"{pid}='{lot}'"))
            seen = set()
            for other, q, b in rows(box=p.buffer(0.00001).bounds):
                if other == key or not p.intersects(q):
                    continue
                if not other or not re.fullmatch("[A-Za-z0-9._ -]+", other) or other in seen:
                    raise ValueError()
                seen.add(other)
                common = p.intersection(q)
                basis = (
                    ("same_owner" if token == b else "different_owner")
                    if token and b
                    else "contiguity_only"
                )
                result["neighbours"].append(
                    dict(
                        lot=other,
                        basis=basis,
                        contact="corner" if not common.length else "overlap" if common.area else "edge",
                        acres=sum(
                            abs(GEOD.geometry_area_perimeter(orient(g))[0])
                            for g in sh.get_parts(q)
                            if g.geom_type == "Polygon"
                        )
                        / w.us.ACRE,
                    )
                )
            if not seen:
                raise ValueError()
            result["neighbours"].sort(key=lambda d: d["lot"])
            result["status"] = "checked"
        except (ValueError, RuntimeError, KeyError, TypeError) as exc:
            result.update(status="pending_retry", error=type(exc).__name__)
        print(lot, result["status"], len(result["neighbours"]), flush=True)
        return lot, result

    from pyproj import Geod
    from shapely.geometry.polygon import orient

    GEOD = Geod(ellps="WGS84")
    with patch.object(requests, "get", measured), ThreadPoolExecutor(6) as pool:
        inventory = dict(pool.map(job, roots.items()))
    save(
        OUT / "adjacency.json",
        dict(start_free=start, end_free=guard(), bytes_reserved=meter[0], lots=inventory),
    )


WORK = Path(os.environ.get("SNOW_NEIGHBOUR_WORK", "/tmp/usaB-evidence35"))


def eligible(a):
    return a["contact"] != "corner" and a["basis"] != "different_owner"


def targets():
    table = read(OUT / "adjacency.json")["lots"]
    out = defaultdict(dict)
    for r in scope():
        for k in r["lots"]:
            out[table[k]["url"]][k] = None
            for a in table[k]["neighbours"]:
                if eligible(a):
                    out[table[k]["url"]][a["lot"]] = None
    return out


def footprints():
    guard()
    WORK.mkdir(exist_ok=True)
    audit.WORK = WORK
    audit.guard = guard
    audit.LIMIT = LIMIT
    meter = WORK / "bytes"
    if not meter.exists():
        meter.write_text(str(read(OUT / "adjacency.json")["bytes_reserved"]))
    for url, lots in targets().items():
        k = next((k for k, v in w.URLS.items() if v == url), "MT")
        pid = "PARCELID" if k == "MT" else w.KEYS.get(k, "PARCEL_ID")
        keys = list(lots)
        for i in range(0, len(keys), 30):
            batch = keys[i : i + 30]
            file = WORK / (k + str(i) + ".geo")
            if file.exists():
                continue
            params = dict(
                f="geojson",
                outSR=4326,
                geometryPrecision=9,
                outFields=pid,
                where=pid + " IN (" + ",".join("'" + x + "'" for x in batch) + ")",
            )
            if k == "WA":
                params["where"] += " AND COUNTY_NM=33"
            if k == "NV":
                params["where"] += " AND County='Elko'"
            audit.reserve(2**20)
            with requests.get(url + "/query", params=params, stream=True, timeout=45) as resp:
                data = json.loads(resp.raw.read(2**20, decode_content=True))
            items = defaultdict(list)
            for f in data.get("features", []):
                items[str(f["properties"][pid]).strip()].append(f["geometry"])
            save(file, {x: v[0] for x, v in items.items() if len(v) == 1 and x in batch and v[0]})
            print(k, i, len(items), flush=True)


def geometries():
    return {
        k: sh.make_valid(sh.geometry.shape(v)) for f in WORK.glob("*.geo") for k, v in read(f).items()
    }


def row(k, p):
    return dict(snowrecon_id=k, lon=p.centroid.x, geometry=sh.geometry.mapping(p))


def acquire():
    read(CLAIMS)  # Comparisons are not reservations.
    footprints()
    geo = geometries()
    print("located", len(geo), flush=True)

    table = read(OUT / "adjacency.json")["lots"]
    jobs = {}
    covered = set()
    for r in scope():
        for k in r["lots"]:
            if k not in geo or k in covered:
                continue
            group = [k] + [a["lot"] for a in table[k]["neighbours"] if eligible(a) and a["lot"] in geo]
            p = sh.union_all([geo[x] for x in group])
            if p.area > 0.02:
                p = geo[k]
            covered.update(x for x in group if p.covers(geo[x]))
            if (
                not (WORK / (k + ".info")).exists()
                or read(WORK / (k + ".info")).get("reason") == "HTTPError"
            ):
                jobs[k] = row(k, p)
    from multiprocessing import get_context

    priority = {
        k
        for r in scope()
        if r["id"].startswith(("MT-", "OBW-ID-D3", "CW-MT-060906", "OBW-ID-57"))
        for k in r["lots"]
    }
    with get_context("spawn").Pool(5) as pool:
        pool.map(
            download,
            sorted(
                jobs.items(),
                key=lambda kv: (kv[0] not in priority, kv[0] not in {"44N07E250200", "43N07E010200"}),
            ),
            chunksize=1,
        )


def locked_reserve(n):
    import fcntl

    with audit.LOCK, (WORK / "bytes").open("r+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        count = int(file.read())
        if count + n > LIMIT:
            raise RuntimeError("download limit")
        file.seek(0)
        file.write(str(count + n))
        file.flush()


def download(item):
    k, job = item
    audit.WORK = WORK
    audit.guard = guard
    audit.reserve = locked_reserve
    if int((WORK / "bytes").read_text()) >= LIMIT - 2**24:
        return
    with audit.ThreadingHTTPServer(("127.0.0.1", 0), audit.Meter) as server, audit.rio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MAX_RETRY="0",
        GDAL_HTTP_MULTIPLEX="NO",
        GDAL_CACHEMAX=64000000,
    ):
        server.urls, server.sizes = {}, {}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        server.failure = None
        try:
            audit.metadata(job)
            info, grid = audit.window(job, server)
        except (
            requests.RequestException,
            ValueError,
            audit.rio.errors.RasterioIOError,
            RuntimeError,
        ) as exc:
            info = dict(
                reason=type(exc).__name__,
                host=str(server.failure) if server.failure else audit.route.TNM,
            )
            grid = None
        guard()
        if grid:
            np.save(WORK / (k + ".npy"), grid[0].astype("float32"))
        save(WORK / (k + ".info"), info)
        print(k, info.get("reason", "ok"), (WORK / "bytes").read_text(), flush=True)


def travel(data, key):
    return {
        name: data["plots"][key][2 * i + 1] / 10
        for name, i in zip(
            ("strip", "public", "airline", "major", "town", "city50k", "city100k"),
            (0, 1, 3, 5, 6, 9, 10),
        )
    }


def combinations(r, table):
    roots = set(r["lots"])
    # Compare each existing layout and its connected extensions, never transfer
    # results to overlapping variants. Also test simplifications of multi-lot sites.
    graph = defaultdict(set)
    for k in roots:
        for a in table[k]["neighbours"]:
            if eligible(a):
                graph[k].add(a["lot"])
                graph[a["lot"]].add(k)
    return sorted(set(ob.groups(graph, roots)) | {tuple(sorted(roots))}, key=lambda t: (len(t), t))


@lru_cache(None)
def county_shapes():
    return {**w.counties(), **{code: (name, p) for name, (code, p) in counties("MT").items()}}


def roads(p, lon):
    fwd = w.projector(lon)[0]
    area = p.envelope.buffer(0.025)
    lines = []
    for code, (_, q) in county_shapes().items():
        if not q.intersects(area):
            continue
        file = w.CACHE / f"tl_2025_{code}_roads.zip"
        if not file.exists():
            return None
        with w.fiona.open("zip://" + str(file), include_fields=["MTFCC"]) as src:
            lines.extend(
                transform(fwd, sh.geometry.shape(f.geometry))
                for f in src.filter(bbox=area.bounds)
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            )
    return sh.union_all(lines) if lines else None


def road_link(lines, r, p, t, z, mask, base, dist, parent, inv):
    road = p.intersection(lines)
    hit = (
        audit.geometry_mask([road], z.shape, t, invert=True, all_touched=True)
        if not road.is_empty
        else np.zeros_like(mask)
    )
    candidates = np.flatnonzero(hit & mask & np.isfinite(dist.reshape(z.shape)))
    path = (
        audit.route.follow(parent, candidates[np.argmin(dist[candidates])])[::-1]
        if len(candidates)
        else []
    )
    return dict(connected=bool(path), distance_m=float(dist[path[-1]]) if path else None)


def window(job):
    epsg, p, inv = audit.route.project(job)
    x, y, X, Y = p.buffer(12).bounds
    x, y, X, Y = (
        int(np.floor(x / 3)) * 3,
        int(np.floor(y / 3)) * 3,
        int(np.ceil(X / 3)) * 3,
        int(np.ceil(Y / 3)) * 3,
    )
    if (X - x) * (Y - y) > 150e6:
        return None
    grid = audit.Affine(3, 0, x, 0, -3, Y)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan)
    used = []
    mask = audit.geometry_mask([p.buffer(5)], z.shape, grid, invert=True)
    for f in sorted(WORK.glob("*.npy")):
        info = read(f.with_suffix(".info"))
        if info["epsg"] != epsg:
            continue
        a, b, c, d = info["bounds"]
        left, right, top, bottom = max(a, x), min(c, X), min(d, Y), max(b, y)
        if left >= right or bottom >= top:
            continue
        part = z[(Y - top) // 3 : (Y - bottom) // 3, (left - x) // 3 : (right - x) // 3]
        layer = np.load(f, mmap_mode="r")[
            (d - top) // 3 : (d - bottom) // 3, (left - a) // 3 : (right - a) // 3
        ]
        np.copyto(part, layer, where=np.isnan(part))
        used.append(f.stem)
        if np.isfinite(z[mask]).all():
            return (z, grid), used


def clear(line, sustained, t, p, fwd):
    if not line:
        return False
    g = transform(fwd, sh.LineString(line["polyline"]))
    hits = audit.geometry_mask([g], sustained.shape, t, invert=True, all_touched=True)
    return bool(p.covers(g) and not sustained[hits].any())


def evaluate(job):
    data = window(job)
    if not data:
        return None
    grid, used = data
    z, t = grid
    p = sh.geometry.shape(job["geometry"])
    lines = roads(p, job["lon"])
    if lines is None:
        return dict(status="pending_retry", host="www2.census.gov")
    fwd = w.projector(job["lon"])[0]
    poly = transform(fwd, p)
    job.update(rule="R2", road_m=poly.distance(lines))  # #302 road-link switch only; floor is R0
    from functools import partial

    with patch.object(audit, "road_link", partial(road_link, lines)):
        result = audit.analyse(job, grid)
    mask = audit.geometry_mask([poly], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    _, sus = audit.route.terrain.steep_runs(z, mask & (slope > 35), t.a)
    cat, ret = [clear(result[k], sus, t, poly, fwd) for k in ("cat", "return_line")]
    tier, short = ob.classify(result, cat, ret)
    return dict(
        status="measured",
        windows=used,
        assessment=tier,
        cat_clear=cat,
        return_clear=ret,
        road_m=job["road_m"],
        shortfall=short,
        **{
            k: result[k]
            for k in ["vertical_m", "return_m", "days", "road_link", "steep_max_run_m", "gates"]
        },
        routes={
            k: result[k]["length_m"] if result[k] else None for k in ("tracked", "cat", "return_line")
        },
    )


def key(ids):
    return "+".join(sorted(ids))


def plans():
    table = read(OUT / "adjacency.json")["lots"]
    rows = scope()
    for r in rows:
        r["plans"] = [key(ids) for ids in combinations(r, table)]
    return rows


def jobs():
    # A shared footprint can have multiple R0 fits. Never transfer a decision between fits.
    tasks = {}
    for r in plans():
        for k in r["plans"]:
            tasks.setdefault((k, r["snow"]["floor_m"]), []).append(r["id"])
    return sorted(tasks, key=lambda x: (x[0].count("+"), x[0], str(x[1])))


def run_one(args):
    k, floor = args
    target = WORK / (k + "_" + str(floor) + ".result")
    if target.exists() or floor is None:
        return
    guard()
    geo = pool_geo()
    if not all(x in geo for x in k.split("+")):
        return
    p = sh.union_all([geo[x] for x in k.split("+")])
    job = dict(row(k, p), floor_m=floor)
    if p.geom_type != "Polygon":
        return
    result = evaluate(job)
    if result:
        save(target, result)
        print(k, floor, result.get("return_m"), flush=True)


pool_geo = lru_cache(None)(geometries)


def distances():
    folder = Path(os.environ.get("SNOW_ACCESS", Path.home() / ".cache/snowrecon/story/access"))
    access.sources(folder)
    geo = geometries()
    items = []
    for k in sorted(set(k for k, _ in jobs())):
        if all(x in geo for x in k.split("+")):
            p = sh.union_all([geo[x] for x in k.split("+")])
            items.append([k, None, None, sh.geometry.mapping(p)])
    data = access.build(folder, [("audit", items)])
    travel_ledger.cache_clear()
    save(OUT / "travel.json", {k: travel(data, k) for k in data["plots"]})


def compute():
    from multiprocessing import get_context

    read(CLAIMS)  # Comparisons are not reservations.
    with get_context("spawn").Pool(3) as pool:
        for size in range(1, 6):
            pool.map(run_one, [j for j in jobs() if j[0].count("+") == size - 1], chunksize=1)


LANE = "NEIGHBOUR-EVIDENCE-BLOCKS"


def selected_claims(existing, sites):
    """Keep one representative per connected site, respecting all prior claims."""
    claims = {k: v for k, v in existing.items() if v["lane"] != LANE}
    occupied = {lot for k in claims for lot in k.split("+")}
    groups = []
    for r, e in sites:
        lots = set(r["lots"])
        if e["best_measured"]:
            lots.update(e["best_measured"].split("+"))
        members = [(r, e)]
        for group in groups[:]:
            if lots & group[0]:
                lots.update(group[0])
                members.extend(group[1])
                groups.remove(group)
        groups.append((lots, members))
    for _, members in groups:
        for r, e in sorted(members, key=lambda pair: (len(pair[0]["lots"]), pair[0]["id"])):
            k = e["best_measured"]
            if r["shadow_only"] or not k or e["outcome"] == "pending_retry":
                continue
            if occupied.intersection(k.split("+")):
                continue
            claims[k] = dict(
                lane=LANE, source=str((OUT / "layouts.json").relative_to(ROOT)), id=k, status="measured"
            )
            occupied.update(k.split("+"))
            break
    return claims


def snapshot():
    rows = [
        {k: r[k] for k in ["id", "county", "state", "lots", "snow", "return_m", "shadow_only"]}
        for r in pinned_scope()
    ]
    save(OUT / "scope.json", dict(commit=PIN, sites=rows))


def basis(k, table):
    ids = set(k.split("+"))
    if len(ids) == 1:
        return "single"
    graph = defaultdict(set)
    for lot in ids:
        for a in table.get(lot, {}).get("neighbours", []):
            if a["basis"] == "same_owner" and eligible(a) and a["lot"] in ids:
                graph[lot].add(a["lot"])
                graph[a["lot"]].add(lot)
    seen = {min(ids)}
    for _ in ids:
        seen.update(set().union(*(graph[x] for x in seen)))
    return "same_owner" if seen == ids else "contiguity_only"


def boundary_table():
    """Retain exact measured public-strip depths. Absence is not clearance."""
    import gzip

    mt = read(ob.OUT)["lots"]
    lookup = {
        lot: {k: v[k]["max_depth_m"] if v[k] else 0 for k in ("pad", "state")}
        for lot, v in mt.items()
        if "pad" in v and "state" in v
    }
    for st in ("id", "ut", "nv", "wa"):
        with gzip.open(w.OUT / st / "ledger.json.gz") as f:
            clusters = json.load(f)["clusters"]
        for c in clusters:
            for lot, v in c["lots"].items():
                if "strip" in v:
                    lookup[lot] = {"public": v["strip"]["max_depth_m"] if v["strip"] else 0}
    return lookup


def export():
    read(CLAIMS)  # Comparisons are not reservations.
    table = read(OUT / "adjacency.json")["lots"]
    geo = geometries()
    meta = {f.stem: read(f) for f in sorted(WORK.glob("*.info"))}
    for source in meta.values():
        if source.get("host") == "download limit":
            source.update(host="prd-tnm.s3.amazonaws.com", reason="download limit")
    save(
        OUT / "windows.json",
        dict(
            date=str(date.today()),
            catalog=audit.route.TNM,
            windows=meta,
            byte_limit=LIMIT,
            bytes_reserved=int((WORK / "bytes").read_text()),
            free_after=guard(),
        ),
    )
    ledger = {}
    depths = boundary_table()
    for k, floor in jobs():
        record = ledger.setdefault(k, dict(basis=basis(k, table), fits={}))
        path = WORK / (k + "_" + str(floor) + ".result")
        ids = k.split("+")
        record["public_depth_m"] = {i: depths.get(i) for i in ids}
        record["boundary_review"] = any(
            v and max(v.values()) > 5 for v in record["public_depth_m"].values()
        )
        if path.exists():
            item = read(path)
        elif floor is None:
            item = dict(status="unverified", reason="no R0 floor")
        elif set(ids) - geo.keys():
            item = dict(
                status="pending_retry",
                host=next(table[x]["url"] for x in ids if x in table),
                reason="missing geometry",
            )
        elif sh.union_all([geo[x] for x in ids]).geom_type != "Polygon":
            item = dict(status="excluded", reason="disconnected footprint")
        else:
            bad = [meta[x] for x in ids if x in meta and meta[x].get("reason")]
            item = dict(
                status="pending_retry",
                host=(
                    bad[0].get("host", "prd-tnm.s3.amazonaws.com")
                    if bad
                    else "prd-tnm.s3.amazonaws.com"
                ),
                reason=bad[0]["reason"] if bad else "incomplete 1 m window within byte budget",
            )
        record["fits"][str(floor)] = item
    save(OUT / "layouts.json", ledger)
    publish()


@lru_cache(None)
def travel_ledger():
    return read(OUT / "travel.json")


def summarize(r, table, ledger):
    root = key(r["lots"])
    fits = {k: ledger[k]["fits"][str(r["snow"]["floor_m"])] for k in r["plans"]}
    external = {a["lot"] for x in r["lots"] for a in table[x]["neighbours"]} - set(r["lots"])
    pending = sum(x["status"] in ("pending_retry", "unverified") for x in fits.values())
    measured = {k: x for k, x in fits.items() if x["status"] == "measured"}
    # A terrain improvement is not a legal, sale, resort or access determination.
    baseline = measured.get(root)

    def rank(k):
        x = measured[k]
        return (
            k.count("+") >= 3,
            not x["road_link"]["connected"],
            -x["return_m"],
            k.count("+"),
            x["road_m"],
            -x["days"],
        )

    candidates = [
        k
        for k, x in measured.items()
        if x["assessment"] in ("pass", "steep terrain review")
        and ledger[k]["basis"] != "contiguity_only"
        and not ledger[k]["boundary_review"]
        and all(v is not None for v in ledger[k]["public_depth_m"].values())
    ]
    best = min(candidates, key=rank) if candidates else None
    complete = all(table[x]["status"] == "checked" for x in r["lots"])
    if not complete or not baseline:
        outcome = "pending_retry"
    elif len(fits) == 1:
        outcome = "no_eligible_neighbours"
    elif best and baseline and (root not in candidates or rank(best) < rank(root)):
        outcome = "block_improvement"
    elif pending:
        outcome = "pending_retry"
    else:
        outcome = "no_better_layout"
    note = f"Neighbour review · {len(external)} external parcels · {len(measured)}/{len(fits)} layouts measured · {outcome.replace('_',' ')}"
    if pending:
        note += f" · {pending} unresolved"
    if ledger[root]["basis"] == "contiguity_only":
        note += " · Contiguity only, common ownership unverified"
    if best and best != root and baseline:
        x = measured[best]
        note += f" · Best measured terrain in comparison: {best}, {x['vertical_m']} m above floor, {x['return_m']} m return"
        if x["assessment"] == "steep terrain review":
            note += " · Steep terrain review, both routes clear"
        t = travel_ledger()[best]
        note += (
            f" · Alternative distances in km: strip {t['strip']}, public airport {t['public']}, airline {t['airline']}, major {t['major']}, town {t['town']}, 50k city {t['city50k']}, 100k city {t['city100k']}"
            " · Ownership type, deed limits, easements, access, winter service, sale and resort status unknown"
        )
    if baseline:
        note += f" · Current footprint: {baseline['vertical_m']} m above floor, {baseline['return_m']} m return"
        if (
            not baseline["gates"]["steep"]["pass"]
            and baseline["cat_clear"]
            and baseline["return_clear"]
        ):
            note += " · Steep terrain review, both routes clear"
        if r["return_m"] is not None and baseline["return_m"] != r["return_m"]:
            note += f" · Prior return {r['return_m']} m"
        if baseline["assessment"] == "discretion":
            note += " · Discretion only"
        if baseline["assessment"] == "fail":
            note += " · Terrain recheck failed"
    if r["shadow_only"]:
        note += " · Shadow only"
    if baseline and baseline.get("shortfall"):
        s = baseline["shortfall"]
        note += f" · {s['gate']} {s['value']} m, {-s['margin']} m short of {s['threshold']} m"
    return dict(
        outcome=outcome,
        # Diligence is not inherited by the alternate footprint.
        alternate_context=(
            {
                k: "unknown"
                for k in (
                    "legal_access",
                    "winter_access",
                    "owner_type",
                    "deed_limits",
                    "conservation_easements",
                    "sale_status",
                    "resort_or_club",
                )
            }
            if best and best != root
            else None
        ),
        travel_source=str((OUT / "travel.json").relative_to(ROOT)),
        table={k: table[k]["neighbours"] for k in r["lots"]},
        floor_m=r["snow"]["floor_m"],
        layout_keys=r["plans"],
        best_measured=best,
        prior_return_m=r["return_m"],
        pending=pending,
        measured=len(measured),
        note=note,
        source=str((OUT / "layouts.json").relative_to(ROOT)),
    )


def publish():
    from collections import Counter

    table = read(OUT / "adjacency.json")["lots"]
    ledger = read(OUT / "layouts.json")
    cards = {}
    sites = []
    for r in plans():
        e = summarize(r, table, ledger)
        path = DD / (r["id"] + ".neighbours.json")
        save(path, dict(id=r["id"], neighbour_evidence=e))
        cards[r["id"]] = e["note"]
        sites.append((r, e))
    claims = selected_claims(read(CLAIMS), sites)
    CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")
    save(ROOT / "docs/snowrecon_us/neighbour-evidence.json", cards)
    print(Counter(s.split("layouts measured · ")[1].split(" · ")[0] for s in cards.values()))


if __name__ == "__main__":
    import argparse

    steps = {
        fn.__name__: fn for fn in (snapshot, collect, acquire, compute, distances, export, publish)
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", nargs="+", choices=steps)
    for step in parser.parse_args().steps:
        guard()
        steps[step]()
