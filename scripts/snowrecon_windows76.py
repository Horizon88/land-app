"""Complete only the unscanned cores from the Oregon/Washington SEARCH-GATE-2 run."""

import os, json, math, subprocess, gzip
from collections import Counter, defaultdict
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
import snowrecon_gate74_cascades as a
from snowrecon_gate74_cascades import c, cal, nw, read, save, sh, transform, gate, ROOT
from snowrecon_rank61 import h

W = Path(os.getenv("WINDOWS76_WORK", "/tmp/sr76a"))
OUT = ROOT / "data/snowrecon_us_windows76"
DOC = ROOT / "docs/snowrecon_us/windows76"
old = read(a.DOC / "cards.json")["rows"]


def follow():
    assert read(W / "controls.json")["ranking"] == read(a.OUT / "controls.json")["ranking"]
    w = W / "follow"
    w.mkdir(exist_ok=True)
    nw.W = w
    results = {}
    for r in old:
        if not r.get("initial_sma_error"):
            continue
        i = str(r["ordinal"])
        p = w / i
        if not p.exists():
            attempt = w / ("attempt-" + i)
            attempt.touch(exist_ok=False)
            attrs = read(a.W / "land" / ("agency-line-" + i))
            (oid,) = [x["OBJECTID"] for x in attrs if x["ADMIN_AGENCY_CODE"] == "PVT"]
            result = dict(id=r["id"], object_id=oid, original=r["initial_sma_error"])
            try:
                d = nw.fetch(
                    w,
                    h.SMA + "/query",
                    dict(
                        f="geojson",
                        returnZ="false",
                        returnM="false",
                        where="OBJECTID=" + str(oid),
                        outFields="ADMIN_AGENCY_CODE",
                        outSR=4326,
                    ),
                    120000000,
                )
                assert len(d["features"]) == 1
                g = sh.geometry.shape(d["features"][0]["geometry"])
                (w / ("private-" + i)).write_bytes(g.wkb)
                result.update(
                    retry="answered",
                    private_m=transform(c.project, sh.LineString(r["path"]).intersection(g)).length,
                )
            except Exception as e:
                result.update(
                    retry=str(e) if isinstance(e, RuntimeError) else type(e).__name__,
                    fallback="public polygon intersection retained",
                    private_m=None,
                )
            save(p, result)
        results[i] = read(p)
        print(i, results[i], flush=True)
    assert len(results) == 4
    save(OUT / "retry.json", results)


def boundary():
    from snowrecon_pnw_sweep import SOURCES
    from snowrecon_inholdings70 import m

    w = W / "follow"
    nw.W = w
    attempts = read(OUT / "retry.json")
    rows = {}
    for st in ("OR", "WA"):
        fee, _ = c.fees(st)
        for i in (["16"] if st == "OR" else ["1", "4"]):
            r = old[int(i) - 1]
            assert r["ordinal"] == int(i)
            if i == "16":
                geo = read(a.W / "baker-ring")
            elif i == "1":
                anchor = r["base_lot"]
                ids = read(a.OUT / "chelan.json")[anchor]["lots"]
                geo = {k: g for k, g in read(a.W / "land" / ("scope-" + anchor)).items() if k in ids}
            else:
                f = w / "snohomish"
                if not f.exists():
                    lots = nw.query(
                        w,
                        SOURCES["WA"][0],
                        "ORIG_PARCEL_ID",
                        bounds=sh.LineString(r["path"]).envelope.buffer(0.0001).bounds,
                    )
                    save(
                        f,
                        {
                            v["ORIG_PARCEL_ID"]: sh.geometry.mapping(g)
                            for v, g in lots
                            if v["ORIG_PARCEL_ID"] in {j["lot"] for j in r["intersections"]}
                        },
                    )
                geo = read(f)
            assert geo
            project = c.project if st == "WA" else c.mask.project
            lots = {k: sh.geometry.shape(g) for k, g in geo.items()}
            bounds = sh.union_all(list(lots.values())).envelope.buffer(0.001).bounds
            agencies = agency(w, bounds, "76-" + i)
            sma = transform(project, sh.union_all([g for k, g in agencies]))
            line = transform(project, sh.LineString(r["path"]))
            ring = {}
            for k, g in lots.items():
                p = transform(project, g)
                pad = transform(
                    project,
                    sh.clip_by_rect(
                        transform(c.inverse, c.local(fee, transform(c.project, g))), *bounds
                    ),
                )
                d = {}
                for name, s in [("pad", pad), ("sma", sma)]:
                    cut = p.intersection(s)
                    d[name] = dict(**c.depth(p, s), width_m=m.width(cut) if cut.area else 0)
                left = p.difference(pad).difference(sma)
                priv = None
                if attempts[i]["retry"] == "answered":
                    priv = left.intersection(
                        transform(
                            project,
                            sh.clip_by_rect(sh.from_wkb((w / ("private-" + i)).read_bytes()), *bounds),
                        )
                    ).area
                ring[k] = dict(
                    layers=d,
                    remainder_m2=left.area,
                    private_m2=priv,
                    private_status=(
                        "none"
                        if not left.area
                        else ("unverified" if priv is None else ("mapped private" if priv else "none"))
                    ),
                    route_remainder_m=line.intersection(left).length,
                    base_in_remainder=left.covers(sh.Point(line.coords[-1])),
                    boundary_review=any(max(x["width_m"], x["depth_m"]) > 5 for x in d.values()),
                )
                print(i, k, ring[k], flush=True)
            rows[i] = dict(corridor=r["id"], lots=ring, prior=r["land"])
    rows["7"] = dict(
        corridor=old[6]["id"], tribal=old[6]["tribal_coverage"], status="public/tribal (not a candidate)"
    )
    assert rows["7"]["tribal"] == ["4690R"]
    save(OUT / "follow.json", rows)
    save(OUT / "follow-meter.json", nw.logs(w))


@lru_cache(None)
def ranges():
    return {
        "Wallowas": ["41063", "41061"],
        "Elkhorns": ["41001", "41023"],
        "Blue": ["41059", "41061", "41023"],
        "Steens": ["41025"],
        "OR-Cascades": [k for k in c.codes() if k.startswith("41")],
        "WA-Cascades": [k for k in c.codes() if k.startswith("53")],
    }


def plan():
    assert read(OUT / "follow.json")["7"]["tribal"]
    counties = a.counties()
    scope = {s: sh.union_all([counties[k] for k in codes]) for s, codes in ranges().items()}
    for g in scope.values():
        sh.prepare(g)
    jobs = read(a.W / "schedule")
    todo = {}
    for key, r in read(a.OUT / "gaps.json").items():
        if r["read_core"]:
            continue
        x, y = map(int, key.split("_"))
        box = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
        s = next((s for s, g in scope.items() if g.intersects(box)), "outer-halo")
        todo[key] = dict(
            region=s, tiles=jobs[key], boxes=transform(cal.edge.ll, box.buffer(3000).envelope).bounds
        )
    assert len(todo) == 1160
    save(W / "jobs", todo)
    for s in [*ranges(), "outer-halo"]:
        group = [v for v in todo.values() if v["region"] == s]
        print(s, len(group), Counter(t for v in group for t in v["tiles"]))


def guard():
    cal.rb.W = W
    return cal.rb.disk()


def acquire(keys, label):
    import requests, rasterio, threading, hashlib
    from concurrent.futures import ThreadPoolExecutor

    root = W / label
    root.mkdir(exist_ok=True)
    log = W / (label + ".log")
    jobs = read(W / "jobs")
    sources = defaultdict(list)
    for k in keys:
        for tile in jobs[k]["tiles"]:
            sources[tile].append(jobs[k]["boxes"])
    prior = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
    used = sum(r["bytes"] for r in prior)
    done = {(r["tile"], r["start"], r["end"]): r["size"] for r in prior if r.get("sha256")}
    lock = threading.Lock()

    def get(tile, i, j):
        nonlocal used
        if (tile, i, j) in done:
            return done[tile, i, j]
        with lock:
            if used + j - i + 1 > 2**31:
                raise RuntimeError("meter")
            used += j - i + 1
        path = root / ("USGS_13_" + tile + ".tif")
        rec = dict(tile=tile, start=i, end=j, before=guard(), bytes=0)
        try:
            with requests.get(
                cal.edge.mt.AWS + tile + "/" + path.name,
                headers={"Range": f"bytes={i}-{j}"},
                stream=True,
                timeout=90,
            ) as resp:
                rec["http"] = resp.status_code
                resp.raise_for_status()
                assert resp.status_code == 206 and resp.headers["Content-Range"].startswith(
                    f"bytes {i}-{j}/"
                )
                rec["size"] = int(resp.headers["Content-Range"].split("/")[-1])
                data = resp.content
                rec["bytes"] = len(data)
                assert len(data) == j - i + 1
                with path.open("r+b") as dest:
                    dest.seek(i)
                    dest.write(data)
                rec["sha256"] = hashlib.sha256(data).hexdigest()
                return rec["size"]
        finally:
            rec["after"] = guard()
            with lock, log.open("a") as f:
                print(json.dumps(rec), file=f)

    def spans(tile):
        guard()
        path = root / ("USGS_13_" + tile + ".tif")
        if (c.DEM / path.name).exists():
            return []
        if (a.W / "dem" / path.name).exists():
            if not path.exists():
                path.symlink_to(a.W / "dem" / path.name)
            return []
        path.touch()
        try:
            size = get(tile, 0, 262143)
        except requests.HTTPError as exc:
            print(tile, exc, flush=True)
            path.unlink()
            return []
        with path.open("r+b") as f:
            f.truncate(size)
        with rasterio.open(path) as src:
            h, w = src.block_shapes[0]
            parts = set()
            for bounds in sources[tile]:
                win = src.window(*bounds)
                for y in range(
                    max(0, math.floor((win.row_off - 16) / h)),
                    min(math.ceil(src.height / h), math.ceil((win.row_off + win.height + 16) / h)),
                ):
                    for x in range(
                        max(0, math.floor((win.col_off - 16) / w)),
                        min(math.ceil(src.width / w), math.ceil((win.col_off + win.width + 16) / w)),
                    ):
                        start = int(src.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1))
                        n = int(src.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1))
                        parts.add((start, start + n - 1))
        ranges = []
        for i, j in sorted(parts):
            if ranges and i - ranges[-1][2] < 65536 and j - ranges[-1][1] < 12000000:
                ranges[-1][2] = j
            else:
                ranges.append([tile, i, j])
        print(label, tile, len(ranges), sum(j - i + 1 for _, i, j in ranges), flush=True)
        return ranges

    with ThreadPoolExecutor(8) as pool:
        work = [task for items in pool.map(spans, sources) for task in items]
        assert used + sum(j - i + 1 for t, i, j in work if (t, i, j) not in done) <= 2**31
        list(pool.map(lambda v: get(*v), work))
    print("downloaded", label, used, flush=True)


def chunks():
    jobs = read(W / "jobs")
    for s in [*ranges(), "outer-halo"]:
        keys = sorted(
            [k for k, v in jobs.items() if v["region"] == s], key=lambda k: jobs[k]["tiles"][0]
        )
        for i in range(0, len(keys), 95):
            yield s + str(i // 95), keys[i : i + 95]


def setup():
    a.W = W
    a.setup()


def batches():
    from multiprocessing import get_context

    jobs = read(W / "jobs")
    (W / "windows").mkdir(exist_ok=True)
    for name in ("scan.so", "nodes", "grids", "eor.region", "cascades.region"):
        if not (W / name).exists():
            (W / name).symlink_to(a.W / name)
    from concurrent.futures import ThreadPoolExecutor

    queue = [(l, k) for l, k in chunks() if not (W / (l + ".done")).exists()]
    pending = None
    with get_context("spawn").Pool(4, initializer=setup) as pool, ThreadPoolExecutor(1) as downloader:
        for j, (label, keys) in enumerate(queue):
            if guard() < 8 * 2**30:
                print("disk backup", label)
                break
            if pending:
                pending.result()
            else:
                acquire(keys, label)
            dem = W / "dem"
            if dem.is_symlink():
                dem.unlink()
            dem.symlink_to(W / label)
            pending = None
            if j + 1 < len(queue) and guard() > 11 * 2**30:
                next_label, next_keys = queue[j + 1]
                pending = downloader.submit(acquire, next_keys, next_label)
            list(pool.imap_unordered(a.scan, [(k, jobs[k]["tiles"]) for k in keys]))
            logs = [json.loads(x) for x in (W / (label + ".log")).read_text().splitlines()]
            save(
                W / (label + ".done"),
                dict(
                    keys=keys,
                    bytes=sum(r["bytes"] for r in logs),
                    minimum=min(r["before"] for r in logs),
                    failures=[r for r in logs if r.get("http") != 206],
                ),
            )
            for p in (W / label).glob("USGS_13_*.tif"):
                p.unlink()
            dem.unlink()
            print("complete", label, len(keys), guard(), flush=True)


def rank():
    import snowrecon_return_cascades as prev
    from affine import Affine

    prior, tree = prev.ledger()
    caldata = read(W / "controls.json")["corridor"]["calibration"]
    jobs = read(W / "jobs")
    summary = {
        s: dict(scheduled=0, cores=0, terminals=0, below=0, cited=0) for s in [*ranges(), "outer-halo"]
    }
    paths = []
    for k, v in jobs.items():
        d = summary[v["region"]]
        d["scheduled"] += 1
        if not (W / "windows" / k).exists():
            continue
        d["cores"] += 1
        for row in read(W / "windows" / k)["paths"]:
            assert v["region"] != "outer-halo"
            row["region"] = v["region"]
            paths.append(row)
    paths.sort(key=lambda v: (-v["drop_m"], -v["upper_m"], v["id"]))
    areas = a.counties()
    for g in areas.values():
        sh.prepare(g)
    top = []
    selected = Counter()
    with gzip.GzipFile(filename=str(OUT / "paths.jsonl.gz"), mode="wb", mtime=0) as archive:
        for i, row in enumerate(paths, 1):
            x, y = map(int, row["id"].split(".")[0].split("_"))
            t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
            trace = sh.LineString(gate.rt.coords(t, cal.np.asarray(row["line"]), (1800, 1800))).simplify(
                0
            )
            point = sh.Point(trace.coords[-1])
            county = next(k for k, g in areas.items() if g.covers(point))
            region = next(s for s, v in ranges().items() if county in v)
            line = transform(cal.edge.ll, trace)
            citations = sorted(prior[j] for j in tree.query(line, predicate="covered_by"))
            row.update(
                gate.shortlist(row["drop_m"], caldata),
                county=county,
                region=region,
                prior=citations,
                ordinal=i,
            )
            assert row["keep"]
            d = summary[region]
            d["terminals"] += 1
            d["below"] += int(row["bottom_m"] < row["floor_m"])
            d["cited"] += bool(citations)
            archive.write(json.dumps(row, separators=(",", ":"), allow_nan=False).encode() + b"\n")
            if not citations and (len(top) < 40 or selected[region] < 5):
                selected[region] += 1
                top.append(
                    dict(
                        type="Feature",
                        geometry=sh.geometry.mapping(line),
                        properties={k: v for k, v in row.items() if k != "line"},
                    )
                )
    save(W / "top", top)
    save(W / "summary", summary)
    print(summary, selected)


@lru_cache(None)
def source(code):
    from snowrecon_pnw_sweep import SOURCES
    from snowrecon_or_gaps import DOUGLAS_URL

    name = {**c.codes(), **c.old.NAMES}[code]
    if code.startswith("53"):
        return SOURCES["WA"][0], "ORIG_PARCEL_ID"
    if name == "Douglas":
        return DOUGLAS_URL, "TAXID"
    url, fields = SOURCES[name]
    return url, "TLNO" if name == "Clackamas" else fields.split(",")[-1]


def agency(w, bounds, key):
    # Query only public polygons. Neither unclassified areas nor gaps prove private title.
    path = w / ("index-" + key)
    if not path.exists():
        res = nw.fetch(
            w,
            h.SMA + "/query",
            dict(
                f="json",
                where="1=1",
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                returnGeometry="false",
                outFields="OBJECTID,ADMIN_AGENCY_CODE",
            ),
        )
        assert not res.get("exceededTransferLimit")
        save(path, [x["attributes"] for x in res["features"]])
    parts = []
    for item in read(path):
        name = item["ADMIN_AGENCY_CODE"]
        if name in (None, "PVT", "UND", "UNK"):
            continue
        oid = str(item["OBJECTID"])
        target = next(
            (p for p in [a.W / "land" / ("sma" + oid), c.W / "blm" / oid] if p.exists()),
            w / ("sma" + oid),
        )
        if not target.exists():
            d = nw.fetch(
                w,
                h.SMA + "/query",
                dict(
                    f="geojson",
                    returnZ="false",
                    returnM="false",
                    where="OBJECTID=" + oid,
                    outFields="ADMIN_AGENCY_CODE",
                    outSR=4326,
                ),
                120000000,
            )
            assert len(d["features"]) == 1
            target.write_bytes(sh.geometry.shape(d["features"][0]["geometry"]).wkb)
        parts.append((name, sh.make_valid(sh.clip_by_rect(sh.from_wkb(target.read_bytes()), *bounds))))
    return parts


def land():
    from urllib.parse import urlparse
    import re

    w = W / "land"
    w.mkdir(exist_ok=True)
    nw.W = w
    rows = read(W / "top")
    tribal = a.tribal_coverage(rows)
    for state in ("OR", "WA"):
        fee, edge = c.fees(state)
        for feature in rows:
            p = feature["properties"]
            code = p["county"]
            uid = p["id"]
            if (state == "OR") != code.startswith("41"):
                continue
            path = w / uid
            retry = w / ("retry-" + uid)
            if path.exists():
                if read(path).get("parcel_retry") != "ConnectionError" or retry.exists():
                    continue
                retry.touch()
            url, field = source(code)
            line = sh.geometry.shape(feature["geometry"])
            bounds = line.envelope.buffer(0.0001).bounds
            q = transform(c.project, line)
            public = c.local(fee, q)
            record = dict(
                url=url,
                tribal=tribal[uid],
                pad_public=public.covers(q),
                length_m=q.length,
                pad_uncovered_m=q.difference(public).length,
            )
            try:
                parts = agency(w, bounds, uid)
                sma = sh.union_all([g for name, g in parts])
                record.update(
                    sma=sorted({name for name, g in parts if g.intersects(line)}),
                    sma_public=sma.covers(line),
                    sma_uncovered_m=transform(c.project, line.difference(sma)).length,
                )
            except Exception as ex:
                record["sma_retry"] = str(ex) if isinstance(ex, RuntimeError) else type(ex).__name__
            try:
                hits = []
                geo = {}
                for attr, g in nw.query(w, url, field, bounds=bounds):
                    if not line.intersects(g):
                        continue
                    k = str(attr.get(field) or "").strip()
                    if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", k):
                        k = None
                    lot = transform(c.project, g)
                    share = lot.intersection(q).length / q.length
                    base = lot.covers(sh.Point(q.coords[-1]))
                    hits.append(dict(lot=k, share=share, base=base, eligible=base or share >= 0.5))
                    if k:
                        geo[k] = sh.geometry.mapping(g)
                save(w / ("geo-" + uid), geo)
                record["intersections"] = hits
            except Exception as ex:
                record["parcel_retry"] = str(ex) if isinstance(ex, RuntimeError) else type(ex).__name__
            if "parcel_retry" in record:
                reason = "pending_retry (" + urlparse(url).hostname + ")"
            elif record["tribal"]:
                reason = "public/tribal (not a candidate)"
            elif record.get("sma_retry"):
                reason = "pending_retry (gis.blm.gov)"
            elif record["pad_public"] and record["sma_public"]:
                reason = "public corridor"
            elif not any(x["eligible"] for x in record["intersections"]):
                reason = "no eligible parcel intersection"
            else:
                reason = "parcel review"
            record["land"] = reason
            print(p["ordinal"], code, uid, reason, flush=True)
            save(path, record)
            if record.get("parcel_retry") == "ConnectionError" and not retry.exists():
                return land()


def ring(uid, others=()):
    from snowrecon_rank61 import norm, classify
    from snowrecon_inholdings70 import m
    import re

    w = W / "land"
    nw.W = w
    r = next(v["properties"] for v in read(W / "top") if v["properties"]["id"] == uid)
    code = r["county"]
    url, field = source(code)
    fwd, inv, _ = cal.n.w.projector(
        sh.geometry.shape(next(iter(read(w / ("geo-" + uid)).values()))).centroid.x
    )
    ids = [uid, *others]
    seeds = {
        v["lot"] for key in ids for v in read(w / key)["intersections"] if v["eligible"] and v["lot"]
    }
    area = sh.union_all(
        [
            transform(fwd, sh.geometry.shape(g))
            for key in ids
            for k, g in read(w / ("geo-" + key)).items()
            if k in seeds
        ]
    )
    name_field = {"41023": "MNAM", "41025": "OWNER", "41031": "OWNER"}.get(code)
    fields = field + (
        ",MNAM,AIMP,ALND"
        if code == "41023"
        else (
            ",OWNER"
            if code in ("41025", "41031")
            else ",OBJECTID,VALUE_BLDG,VALUE_LAND" if code.startswith("53") else ""
        )
    )
    lots = {}
    blocks = {}
    data = {}
    frontier = area
    checked = set()
    for depth in range(5):
        if code.startswith("53"):
            cache = w / ("features-" + uid)
            if not cache.exists():
                save(
                    cache,
                    [
                        [attr, sh.geometry.mapping(g)]
                        for attr, g in nw.query(
                            w,
                            url,
                            fields,
                            bounds=transform(inv, frontier).envelope.buffer(0.0002).bounds,
                        )
                    ],
                )
            rows = [(attr, sh.geometry.shape(g)) for attr, g in read(cache)]
        else:
            rows = nw.query(w, url, fields, bounds=transform(inv, frontier.buffer(6)).bounds)
        for attr, g in rows:
            p = transform(fwd, g)
            if frontier.distance(p) > 5:
                continue
            k = str(attr[field] or "").strip()
            if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", k):
                k = "source object " + str(int(attr["OBJECTID"]))
            if k in lots and code.startswith("53"):
                lots[k] = lots[k].union(p)
                data[k]["gap_m"] = area.distance(lots[k])
            if k in lots:
                continue
            value = attr.get(name_field) or ""
            token = norm(value)
            lots[k] = p
            data[k] = dict(
                block=blocks.setdefault(token, len(blocks) + 1) if token else None,
                classification=classify(value) if token else "unknown",
                improvements=attr.get("AIMP", attr.get("VALUE_BLDG")),
                land_value=attr.get("ALND", attr.get("VALUE_LAND")),
                gap_m=area.distance(p),
            )
        # Harney’s only anchor and its matching neighbour are both deep in public polygons.
        if code == "41025" or not name_field or not any(data[k]["block"] for k in seeds):
            break
        checked.update(seeds if depth == 0 else next_lots)
        next_lots = [
            k
            for k, p in lots.items()
            if k not in checked
            and data[k]["block"]
            and any(
                data[k]["block"] == data[j]["block"]
                and p.boundary.intersection(lots[j].boundary).length > 0
                for j in checked
            )
        ]
        if not next_lots:
            break
        frontier = sh.union_all([lots[k] for k in next_lots])
    assert seeds <= lots.keys()
    print(uid, len(lots), flush=True)
    bounds = transform(inv, sh.union_all(list(lots.values()))).envelope.buffer(0.001).bounds
    agency_parts = agency(w, bounds, "expanded-" + uid)
    federal = transform(fwd, sh.union_all([g for name, g in agency_parts if name in ("USFS", "BLM")]))
    sma = transform(fwd, sh.union_all([g for name, g in agency_parts]))
    fee, edge = c.fees("OR" if code.startswith("41") else "WA")
    footprints = {}
    for k, p in lots.items():
        q = transform(c.project, transform(inv, p))
        pad = transform(fwd, sh.clip_by_rect(transform(c.inverse, c.local(fee, q)), *bounds))
        layers = {}
        for name, public in [("pad", pad), ("sma", sma)]:
            cut = p.intersection(public)
            layers[name] = dict(**c.depth(p, public), width_m=m.width(cut) if cut.area else 0)
        g = p.difference(pad).difference(sma)
        fits = gate.site_fit(transform(inv, g)) if g.area else None
        reason = (
            "boundary review"
            if not g.area or any(max(x["depth_m"], x["width_m"]) > 5 for x in layers.values())
            else fits["status"]
        )
        near = c.local(edge, q.buffer(10))
        data[k].update(
            layers=layers,
            private_remainder_m2=g.area,
            fit=fits,
            reason=reason,
            pad_gap_m=q.distance(near) if not near.is_empty else None,
            sma_gap_m=p.distance(federal) if not federal.is_empty else None,
            contacts={j: p.boundary.intersection(lots[j].boundary).length for j in seeds if j != k},
        )
        if k.startswith("source object "):
            data[k].update(
                parcel=None,
                reason="missing parcel identifier",
                geometry=sh.geometry.mapping(transform(inv, p)),
            )
        elif reason != "boundary review":
            footprints[k] = g
        print(
            k,
            data[k]["block"],
            reason,
            layers["pad"]["depth_m"],
            fits and fits["n"],
            fits and fits["r2"],
            flush=True,
        )
    adj = {
        k: {
            j for j, y in footprints.items() if j != k and x.boundary.intersection(y.boundary).length > 0
        }
        for k, x in footprints.items()
    }
    groups = gate.same_owner(adj, {k: v["block"] for k, v in data.items()}, seeds & footprints.keys())
    layouts = {}
    for group in groups:
        g = transform(inv, sh.union_all([footprints[k] for k in group]))
        layouts["+".join(group)] = dict(fit=gate.site_fit(g), geometry=sh.geometry.mapping(g))
    save(w / ("ring-" + uid), dict(corridors=ids, lots=data, layouts=layouts, seeds=sorted(seeds)))
    save(w / ("shape-" + uid), {k: sh.geometry.mapping(transform(inv, g)) for k, g in lots.items()})


def rings():
    w = W / "land"
    complete = {key for p in w.glob("ring-*") for key in read(p).get("corridors", [p.name[5:]])}
    groups = defaultdict(list)
    for feature in read(W / "top"):
        r = feature["properties"]
        uid = r["id"]
        if uid not in complete and read(w / uid)["land"] == "parcel review":
            groups[r["county"]].append(uid)
    for county, keys in groups.items():
        if county == "41031":
            ring(keys[0], keys[1:])
        else:
            for uid in keys:
                ring(uid)


def evidence():
    import snowrecon_rank66 as lane
    from snowrecon_inholdings70 import n

    w = W / "land"
    traces = {v["properties"]["id"]: sh.geometry.shape(v["geometry"]) for v in read(W / "top")}
    items = []
    cases = {}
    for file in sorted(w.glob("ring-*")):
        uid = file.name[5:]
        d = read(file)
        d.setdefault("corridors", [uid])
        geo = read(w / ("shape-" + uid))
        for category in ("lots", "layouts"):
            for k, r in d[category].items():
                ident = uid + "_" + category + "_" + k
                g = geo[k] if category == "lots" else r.pop("geometry")
                items.append([ident, None, None, g])
                traces[ident] = sh.geometry.shape(g)
        cases[uid] = d
    lane.W = W / "ski"
    lane.config()
    lane.footprints(traces)
    distances = {k: read(lane.h.folder(k) / "footprint") for k in traces}

    def status(k):
        v = distances[k]
        return dict(
            operating_distance_m=v["distance_m"],
            rule10=gate.land_status(
                inside=v["inside"] or v["distance_m"] == 0, near=v["distance_m"] <= 20000
            ),
        )

    travel = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    for uid, d in cases.items():
        for category in ("lots", "layouts"):
            for k, r in d[category].items():
                ident = uid + "_" + category + "_" + k
                r.update(**status(ident), getting_there_km=n.travel(travel, ident))
                if category == "lots":
                    r["built_flag"] = r["improvements"] > 0 if r["improvements"] is not None else None
                    r["unverified_m2"] = r.pop("private_remainder_m2")
                else:
                    r["reason"] = gate.EXCLUDED if r["rule10"] == gate.EXCLUDED else r["fit"]["status"]
                    print(uid, k, r["reason"], flush=True)
    save(W / "cases", cases)
    save(
        W / "ski-results",
        {v["properties"]["id"]: status(v["properties"]["id"]) for v in read(W / "top")},
    )


def native():
    # Only a single identified anchor clears both boundary and snow checks.
    key = "P31007"
    uid = "-157_256.679168"
    assert read(W / "cases")[uid]["layouts"][key]["reason"] == "qualified"
    layout = read(W / "land" / ("ring-" + uid))["layouts"][key]
    g = sh.geometry.shape(layout["geometry"])
    assert gate.site_fit(g)["status"] == "qualified"
    nw.W = W / "native"
    w = nw.folder(key)
    save(w / "geo", {key: layout["geometry"]})
    if not (w / "dem").exists():
        try:
            nw.survey(key)
        except RuntimeError as exc:
            if str(exc) != "HTTP 504" or not (w / "dem").exists():
                raise
    items = []
    proofs = []
    for i in read(w / "dem")["items"]:
        b = i["boundingBox"]
        if not g.buffer(0.0021).intersects(sh.box(b["minX"], b["minY"], b["maxX"], b["maxY"])):
            continue
        path = nw.tile(key, i)
        proof = read(path.with_suffix(".proof"))
        assert proof["native"] == proof["verified"]
        proofs.append(proof)
        items.append(i)
    assert items
    work = nw.folder(key + "-measure")
    save(work / "dem", dict(items=items))
    z, t, meta = nw.grid(work, {key: g})
    roads = nw.n.roads(g, g.centroid.x)
    assert roads is not None
    r = nw.measure(work, key, g, z, t, roads)
    assert r["fit"]["floor_m"] == layout["fit"]["floor_m"]
    print(key, r["status"], r.get("assessment"), r.get("return_m"), r["missing"], flush=True)
    save(OUT / "native.json", dict(key=key, grid=meta, tiles=proofs, result=r))


def inventory():
    jobs = read(W / "jobs")
    ledger = {}
    meters = {}
    for label, keys in chunks():
        done = W / (label + ".done")
        if done.exists():
            d = read(done)
            assert d["keys"] == keys
            meters[label] = {k: v for k, v in d.items() if k != "keys"}
            logs = [json.loads(x) for x in (W / (label + ".log")).read_text().splitlines()]
            totals = Counter()
            for r in logs:
                totals[r["tile"]] += r["bytes"]
            assert sum(totals.values()) == d["bytes"]
            meters[label].update(tiles=totals, minimum=min(min(r["before"], r["after"]) for r in logs))
        for key in keys:
            j = jobs[key]
            f = W / "windows" / key
            v = read(f) if f.exists() else {}
            status = "screened" if v else "no 10 m cells" if done.exists() else "pending disk backup"
            ledger[key] = dict(
                batch=label,
                range=j["region"],
                tiles=j["tiles"],
                status=status,
                cells=v.get("cells"),
                origins=v.get("counts"),
                terminals=len(v["paths"]) if v else None,
            )
    save(OUT / "cores.json", ledger)
    for label, folder in [
        ("follow", W / "follow"),
        ("parcels", W / "land"),
        ("native", W / "native/P31007"),
    ]:
        logs = nw.logs(folder)
        meters[label] = dict(
            bytes=logs["bytes"], minimum=min(r[k] for r in logs["requests"] for k in ("before", "after"))
        )
        save(OUT / (label + "-meter.json"), logs)
    free = [int(v) for v in (W / "disk").read_text().split()]
    assert min(free) >= 5 * 2**30 and max(d["bytes"] for d in meters.values()) <= 2**31
    save(
        OUT / "meter.json",
        dict(
            runs=meters,
            disk_checks=len(free),
            minimum_free_bytes=min(min(free), min(v["minimum"] for v in meters.values())),
        ),
    )
    return ledger


def publish():
    w = W / "land"
    ledger = inventory()
    cases = read(W / "cases")
    native_row = read(OUT / "native.json")
    measured = native_row["result"]
    assert measured["status"] == "measured" and measured["assessment"] == "fail"
    assert measured["margin_m"] < -5
    ski = read(W / "ski-results")
    regions = read(W / "summary")
    names = {**c.codes(), **c.old.NAMES}
    near = read(a.OUT / "near.json")
    for s, d in regions.items():
        d.update(checked=0, possible_private=0, measured=0, near=0, layouts=0)
    rows = []
    seen = set()
    for f in read(W / "top"):
        p = f["properties"]
        uid = p["id"]
        record = read(w / uid)
        d = regions[p["region"]]
        d["checked"] += 1
        if record["land"] == "parcel review":
            d["possible_private"] += 1
            (anchor,) = [k for k, v in cases.items() if uid in v["corridors"]]
            record["ring_id"] = anchor
            case = cases[anchor]
            for parcel, lot in case["lots"].items():
                if (
                    parcel not in case["seeds"]
                    and parcel not in case["layouts"]
                    and lot["reason"] == "qualified"
                ):
                    lot["layout_hold"] = "neighbour only · no verified shared block with a route anchor"
                lot["boundary_review"] = any(
                    max(v["width_m"], v["depth_m"]) > 5 for v in lot["layers"].values()
                )
            if anchor not in seen:
                seen.add(anchor)
                d["layouts"] += len(case["layouts"])
                for kind in ("lots", "layouts"):
                    for k, r in case[kind].items():
                        if r["fit"] and r["fit"]["status"] == "floor_near_miss":
                            name = p["county"] + "/" + k + "/site"
                            if name not in near:
                                d["near"] += 1
                            near[name] = dict(
                                fit=r["fit"], rank=None, status="floor_near_miss", region=p["region"]
                            )
                for k, r in case["layouts"].items():
                    if r["reason"] == "qualified":
                        assert (
                            k == native_row["key"] and r["fit"]["floor_m"] == measured["fit"]["floor_m"]
                        )
                        r.update(reason="measured fail", lidar=measured, prior="fs-edge/wa-north")
                        d["measured"] += 1
        if uid == "-157_256.679168":
            (unknown,) = [v for v in record["intersections"] if not v["lot"]]
            line = sh.geometry.shape(f["geometry"])
            (obj,) = [
                k
                for k, x in case["lots"].items()
                if k.startswith("source object ") and sh.geometry.shape(x["geometry"]).intersects(line)
            ]
            unknown["source_object"] = int(obj.split()[-1])
        if p["county"] == "53057" and record["land"] == "parcel review":
            record["ownership"] = "unknown · no verified common ownership in the Washington parcel data"
        rows.append(
            dict(
                p,
                **record,
                **ski[uid],
                county_name=names[p["county"]],
                path=f["geometry"]["coordinates"],
            )
        )
    rows.sort(key=lambda r: gate.sort_key(dict(land=r["rule10"], rank_m=r["rank_m"])))
    report = dict(
        total=1399 + sum(bool(v["cells"]) for v in ledger.values()),
        terminals=sum(v["terminals"] for v in regions.values()),
        below=sum(v["below"] for v in regions.values()),
        outcome="One layout reached 1 m lidar. Skagit P31007 missed the return by "
        + str(-measured["margin_m"])
        + " m and fell short on capacity. No new lead.",
        land=Counter(r["land"] for r in rows),
        rule10=Counter(r["rule10"] for r in rows),
        previous="35b8f29d",
        module=a.PIN,
    )
    save(
        DOC / "cards.json",
        dict(
            rows=rows,
            regions=regions,
            near=near,
            follow=read(OUT / "follow.json"),
            report=report,
            cases=cases,
        ),
    )
    save(OUT / "results.json", dict(report=report, regions=regions))
    print(report, regions)


def controls():
    W.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    assert (
        subprocess.check_output(["git", "show", a.PIN + ":scripts/snowrecon_search_gate2.py"], cwd=ROOT)
        == (ROOT / "scripts/snowrecon_search_gate2.py").read_bytes()
    )
    with patch.object(a, "OUT", W):
        a.controls()
    assert read(W / "controls.json")["ranking"][-1]["land"] == gate.EXCLUDED


if __name__ == "__main__":
    import argparse

    commands = {
        f.__name__: f
        for f in (
            controls,
            follow,
            boundary,
            plan,
            batches,
            rank,
            land,
            rings,
            evidence,
            native,
            publish,
        )
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", nargs="+", choices=commands)
    for cmd in parser.parse_args().steps:
        commands[cmd]()
