"""Window accounting and extension of the #595 and #587 ledgers."""

import json, math, gzip, subprocess, sys
from pathlib import Path
from collections import Counter, defaultdict
from unittest.mock import patch
import snowrecon_interior80 as b
from snowrecon_interior80 import read, save, reg, edge, sh, transform, v, gate, ROOT, np
import snowrecon_ranges79 as e

W = Path("/tmp/sr88a")
OUT = ROOT / "data/snowrecon_us_coverage88"
DOC = ROOT / "docs/snowrecon_us/coverage88"


def guard():
    free = (
        int(subprocess.check_output(["df", "-k", str(W)], text=True).splitlines()[-1].split()[3]) * 1024
    )
    if free < 6 * 2**30:
        raise RuntimeError("disk stop")
    return free


def box(i, j):
    return sh.box(i * 12000, j * 12000, (i + 1) * 12000, (j + 1) * 12000)


def keys(g):
    sh.prepare(g)
    x, y, X, Y = g.bounds
    for i in range(math.floor(x / 12000), math.ceil(X / 12000)):
        for j in range(math.floor(y / 12000), math.ceil(Y / 12000)):
            p = box(i, j)
            if g.intersects(p):
                yield f"{i}_{j}", p


def init():
    from scipy.spatial import cKDTree

    with patch.multiple(b, W=W, OUT=OUT, DOC=DOC):
        b.controls()
    region = reg.a.state("WY")
    prior = read(b.OUT / "coverage.json")
    fits = read(reg.a.OUT / "WY.json")
    nodes = [
        [i * 2000, j * 2000, "WY", k]
        for i, j, k in fits["nodes"]
        if fits["fits"][k]["floor_m"] is not None
    ]
    tree = cKDTree([x[:2] for x in nodes])
    floors = np.array([fits["fits"][k]["floor_m"] for _, _, _, k in nodes])
    save(W / "nodes", nodes)
    save(W / "WY.region", dict(region=region.wkb_hex))
    if not (W / "scan.so").exists():
        (W / "scan.so").symlink_to(v.a.W / "scan.so")
    jobs = {}
    for k, p in keys(region):
        if k in prior:
            continue
        xy = p.centroid.coords[0]
        hits = tree.query_ball_point(xy, tree.query(xy)[0] + 2 * math.hypot(9000, 9000) + 1)
        g = transform(edge.ll, p.buffer(3300).envelope)
        jobs[k] = dict(
            tiles=sorted(edge.terrain_files(g)), boxes=g.bounds, min_floor_m=float(min(floors[hits]))
        )
    save(W / "jobs", jobs)
    print("WY", len(prior), len(jobs))


def headers():
    import requests, rasterio as rio
    from concurrent.futures import ThreadPoolExecutor

    jobs = read(W / "jobs")

    def header(t):
        name = "USGS_13_" + t + ".tif"
        url = edge.mt.AWS + t + "/" + name
        path = W / name
        result = dict(url=url, before=guard(), bytes=0)
        try:
            with requests.get(url, headers={"Range": "bytes=0-262143"}, stream=True, timeout=45) as r:
                result["http"] = r.status_code
                if r.status_code != 206:
                    return result
                data = r.content
                result.update(bytes=len(data), etag=r.headers.get("ETag"))
                with path.open("wb") as f:
                    f.write(data)
                    f.truncate(int(r.headers["Content-Range"].split("/")[-1]))
            with rio.open(path) as ds:
                tags = ds.tags(1)
                if tags.get("STATISTICS_MAXIMUM") and tags.get("STATISTICS_APPROXIMATE", "NO") == "NO":
                    result["maximum"] = float(tags["STATISTICS_MAXIMUM"])
        finally:
            path.unlink(missing_ok=True)
            result["after"] = guard()
        return result

    tiles = sorted({t for j in jobs.values() for t in j["tiles"]})
    with ThreadPoolExecutor(6) as pool:
        meta = dict(zip(tiles, pool.map(header, tiles)))
    save(OUT / "tiles.json", meta)
    print(len(meta), sum("maximum" in x for x in meta.values()), len(todo()))


def todo():
    meta = read(OUT / "tiles.json")
    return {
        k: r
        for k, r in read(W / "jobs").items()
        if any(meta[t].get("maximum", math.inf) + 1 >= r["min_floor_m"] + 150 for t in r["tiles"])
    }


def setup():
    reg.W = W
    reg.a.STATES = {"WY": "56"}
    reg.setup()


def scan():
    from multiprocessing import get_context

    jobs = todo()
    v.W = W
    keys = sorted(jobs, key=lambda k: (jobs[k]["tiles"][0], k))
    with patch.object(v, "guard", guard), get_context("spawn").Pool(4, initializer=setup) as pool:
        for start in range(0, len(keys), 60):
            label = "WY" + str(start)
            ids = keys[start : start + 60]
            if (W / (label + ".done")).exists():
                continue
            guard()
            try:
                v.acquire(ids, label)
                (W / "dem").symlink_to(W / label)
                available = [
                    k
                    for k in ids
                    if all(
                        (v.c.DEM / ("USGS_13_" + t + ".tif")).exists()
                        or (W / label / ("USGS_13_" + t + ".tif")).exists()
                        for t in jobs[k]["tiles"]
                    )
                ]
                list(pool.imap_unordered(reg.scan, [(k, jobs[k]["tiles"]) for k in available]))
                save(W / (label + ".done"), ids)
            finally:
                if (W / "dem").is_symlink():
                    (W / "dem").unlink()
                for p in (W / label).glob("USGS_13_*.tif"):
                    p.unlink()
            print(label, len(available), guard(), flush=True)


def inventory():
    wy = {}
    prior = read(b.OUT / "coverage.json")
    meta = read(OUT / "tiles.json")
    earlier = set(read(reg.OUT / "coverage.json")["windows"])
    jobs = read(W / "jobs")
    todo_keys = todo()
    for k, p in keys(reg.a.state("WY")):
        if k in prior:
            assert prior[k]["cells"] == 1440000
            wy[k] = dict(status="full scan", source="#595", **prior[k])
        elif k not in todo_keys:
            r = jobs[k]
            wy[k] = dict(
                status="upper-terrain exclusion",
                source="#609 method",
                tiles=r["tiles"],
                max_m=max(meta[t]["maximum"] for t in r["tiles"]),
                min_floor_m=r["min_floor_m"],
            )
        elif (W / "windows" / k).exists():
            r = read(W / "windows" / k)
            wy[k] = dict(
                status="full scan" if r["cells"] == 1440000 else "pending (nodata)",
                source="v20.88",
                cells=r["cells"],
                terminals=len(r["paths"]),
                origins=r["counts"],
                tiles=jobs[k]["tiles"],
            )
        else:
            wy[k] = dict(status="pending (acquisition)", tiles=jobs[k]["tiles"])
        if k in earlier:
            wy[k]["earlier_window"] = "#567"
    counties = v.a.counties()
    codes = v.c.mask.COUNTIES
    area = sh.union_all([counties[i] for i in codes])
    eor = {}
    old = set(read(v.a.OUT / "coverage.json")["windows"])
    gaps = read(v.a.OUT / "gaps.json")
    added = read(v.OUT / "cores.json")
    seams = read(e.OUT / "seams.json")
    for k, p in keys(area):
        assert (k in old) != (k in added)
        src = "#572" if k in old else "#578"
        if k in seams:
            cells = seams[k]["after"]
            src += " → #587"
        elif k in added:
            cells = added[k]["cells"]
        else:
            assert k not in gaps
            cells = 1440000
        eor[k] = dict(
            source=src,
            cells=cells,
            status="full scan" if cells == 1440000 else "pending (nodata)",
            counties=[c for c in codes if counties[c].intersects(p)],
        )
    closure = read(b.OUT.parent / "snowrecon_us_carbon83/closure.json")["cores"]
    assert not set(eor) & set(closure)
    out = dict(
        WY=wy,
        EOR=eor,
        NW={k: dict(status="partial_final (nodata)", source="#595 → #603") for k in closure},
    )
    save(OUT / "inventory.json", out)
    print({k: Counter(r["status"] for r in rows.values()) for k, rows in out.items()})


def near():
    ctx = read(b.OUT.parent / "snowrecon_us_carbon86/context.json")
    rows = []
    for k, r in ctx.items():
        m = r["measurement"]
        rows.append(
            dict(
                id=k,
                status="floor_near_miss",
                candidate=False,
                survey_only=r["survey_only"],
                **{
                    f: m[f]
                    for f in (
                        "fit",
                        "return_m",
                        "margin_m",
                        "road_m",
                        "relief_m",
                        "steep_pct",
                        "steep_max_run_m",
                        "required",
                        "missing",
                        "exposure",
                    )
                },
                clear={n: q["clear"] for n, q in m["routes"].items()},
            )
        )
    save(DOC / "five.json", rows)


def batches():
    from functools import lru_cache

    regions = ("Wallowas", "Elkhorns", "Blue")
    pool = defaultdict(list)
    with gzip.open(e.OUT / "ranked.jsonl.gz") as f:
        for r in map(json.loads, f):
            if r["region"] in regions and r["selection"] == "lower ranked":
                pool[r["region"]].append(r)
    results = {}
    top = []
    fee = e.c.fees("OR")[0]
    # A single public polygon from each source suffices to prove full coverage.
    sma = {}
    for oid, agency in [("465", "USFS"), ("30", "BLM"), ("1031", "ST")]:
        g = sh.from_wkb((e.c.W / "blm" / oid).read_bytes())
        sh.prepare(g)
        sma[agency] = g
    folder = W / "land"
    folder.mkdir(exist_ok=True)

    def needs_lookup(f):
        uid = f["properties"]["id"]
        if (folder / uid).exists():
            return False
        p = sh.geometry.shape(f["geometry"])
        agencies = [name for name, g in sma.items() if g.covers(p)]
        if agencies:
            q = transform(e.c.project, p)
            hits = fee.geometries[fee.query(q)]
            if any(x.covers(q) for x in hits) or sh.union_all(hits).covers(q):
                save(
                    folder / uid,
                    dict(
                        land="public corridor",
                        pad_uncovered_m=0,
                        sma_uncovered_m=0,
                        sma=agencies,
                        intersections=[],
                        lookup="wholly public on both maps",
                    ),
                )
                return False
        return True

    with patch.object(e, "W", W), patch.object(e.nw, "guard", guard), patch.object(
        e.c, "fees", lru_cache(None)(e.c.fees)
    ):
        for region in regions:
            dry = 0
            log = []
            for start in range(0, len(pool[region]), 20):
                guard()
                group = []
                for r in pool[region][start : start + 20]:
                    line = b.route(r["id"].split(".")[0], r["line"])
                    group.append(
                        dict(
                            type="Feature",
                            geometry=sh.geometry.mapping(transform(edge.ll, line)),
                            properties={
                                k: r[k]
                                for k in [
                                    "id",
                                    "county",
                                    "region",
                                    "ordinal",
                                    "rank_m",
                                    "drop_m",
                                    "upper_m",
                                ]
                            },
                        )
                    )
                pending = [f for f in group if needs_lookup(f)]
                if pending:
                    save(W / "top", pending)
                    e.land()
                rows = [
                    dict(**f["properties"], **read(W / "land" / f["properties"]["id"])) for f in group
                ]
                clear = len(group) == 20 and all(
                    r["land"] in ("public corridor", "tribal land") for r in rows
                )
                dry = dry + 1 if clear else 0
                top.extend(group)
                log.append(dict(consecutive=dry, rows=rows))
                print(region, start, dry, Counter(r["land"] for r in rows), flush=True)
                results[region] = dict(
                    remaining=len(pool[region]) - start - len(group),
                    batches=log,
                    stop=(
                        "three consecutive public batches"
                        if dry == 3
                        else "exhausted" if start + 20 >= len(pool[region]) else "pending"
                    ),
                )
                save(OUT / "batches.json", results)
                save(W / "combined", top)
                if dry == 3:
                    break
    save(W / "top", top)


def rank_wy():
    prior = {
        x["id"]: x["status"]
        for x in json.load(gzip.open(b.DOC.parent / "west79/archive.json.gz"))
        if x["state"] == "WY"
    }
    checked = set(read(ROOT / "data/snowrecon_us_gate2_private/land.json"))
    public = b.maps()["public"]
    ranked = W / "ranked"
    ranked.mkdir(exist_ok=True)
    for p in sorted((W / "windows").iterdir()):
        if (ranked / p.name).exists():
            continue
        paths = read(p)["paths"]
        if paths:
            i, j = map(int, p.name.split("_"))
            q = edge.clip(public, box(i, j).buffer(3010).envelope)
            sh.prepare(q)
            for r in paths:
                trace = b.route(p.name, r["line"])
                r.update(gate.shortlist(r["drop_m"], reg.CAL["corridor"]["calibration"]))
                assert r["keep"] and r["upper_m"] >= 50
                length = trace.difference(q).length
                bottom = q.covers(sh.Point(trace.coords[-1]))
                r.update(
                    public_bottom=bottom,
                    outside_m=length,
                    length_m=trace.length,
                    prior591=prior.get(r["id"]),
                )
                r["reason"] = (
                    "#568 parcel review"
                    if r["id"] in checked
                    else (
                        "public"
                        if q.covers(trace)
                        else (
                            "public base and less than half outside"
                            if bottom and length < trace.length / 2
                            else "parcel check"
                        )
                    )
                )
        save(ranked / p.name, paths)
    rows = sorted([r for f in ranked.iterdir() for r in read(f)], key=lambda x: (-x["rank_m"], x["id"]))
    print(len(rows), Counter(r["reason"] for r in rows), flush=True)
    with gzip.GzipFile(str(OUT / "wy.jsonl.gz"), "wb", mtime=0) as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")).encode() + b"\n")


def wyland():
    with patch.multiple(b, W=W, WY=W, OUT=OUT), patch.object(b.nw, "guard", guard):
        b.parcels()
        b.details()
        b.rings()
        refs = OUT / "references.json"
        if refs.exists():
            save(refs, dict(read(refs), date="2027-01-01"))
        hits = {r["id"]: read(W / "intersections" / r["id"]) for r in b.pool()}
        roots = b.checks()
        rings = {f.name: read(f) for f in (W / "rings").glob("[0-9]*")}
        print(
            Counter(r["reason"] for r in hits.values()),
            Counter(r["reason"] for r in roots.values()),
            Counter(r["status"] for g in rings.values() for r in g["layouts"].values()),
            flush=True,
        )
        save(
            OUT / "wy-land.json",
            dict(blocked=b.previous_blocks(), contacts=hits, roots=roots, rings=rings),
        )


def oregon_lots(final=False):
    from functools import lru_cache

    group = read(W / "combined")
    save(
        W / "selected",
        [f for f in group if read(W / "land" / f["properties"]["id"])["land"] == "parcel review"],
    )

    def get(path):
        return read(W / "selected" if path == W / "top" else path)

    with patch.multiple(e, W=W, read=get), patch.object(e.nw, "guard", guard), patch.object(
        e.c, "fees", lru_cache(None)(e.c.fees)
    ):
        e.anchors()
        unidentified = defaultdict(dict)
        original = e.nw.query
        codes = {v.source(code)[0]: code for code in v.c.mask.COUNTIES}

        def named(w, url, fields, **kwargs):
            code = codes[url]
            for attr, g in original(w, url, fields, **kwargs):
                if e.parcel_id(code, attr):
                    yield attr, g
                else:
                    unidentified[code][g.wkb] = g

        with patch.object(e.nw, "query", named):
            e.rings()
        for code, unknown in unidentified.items():
            path = W / ("group-" + code)
            d = read(path)
            roots = e.ids()[code]
            fwd = e.cal.n.w.projector(next(iter(roots.values())).centroid.x)[0]
            contacts = []
            for g in unknown.values():
                lot = transform(fwd, g)
                gaps = {k: lot.distance(transform(fwd, h)) for k, h in roots.items()}
                contacts.append(
                    dict(
                        lot=None,
                        reason="no usable parcel ID, cannot group",
                        area_m2=lot.area,
                        root_gaps_m={k: m for k, m in gaps.items() if m <= 5},
                    )
                )
            d["unidentified"] = contacts
            save(path, d)
        groups = {path.name[6:]: read(path) for path in W.glob("group-*")}
        for code, r in groups.items():
            print(
                code,
                len(r["checks"]),
                len(r["lots"]),
                len(r["pending"]),
                Counter(q["fit"]["status"] for q in r["layouts"].values()),
                flush=True,
            )
        if final:
            e.evidence()
            for code, d in groups.items():
                for r in [*d["checks"].values(), *d["layouts"].values()]:
                    r.pop("geometry", None)
            save(OUT / "or-land.json", dict(groups=groups, evidence=read(W / "evidence")))


def schemas():
    w = W / "schemas"
    w.mkdir(exist_ok=True)
    sources = {c: v.source(c)[0] for c in v.c.mask.COUNTIES if c != "41025"}
    sources["WY"] = b.URL
    with patch.object(e.nw, "guard", guard):
        for c, url in sources.items():
            d = e.nw.fetch(w, url, dict(f="json"))
            fields = [f["name"] for f in d["fields"]]
            print(c, fields, flush=True)
            save(w / c, fields)


def travel():
    from snowrecon_inholdings70 import n

    holds = read(b.OUT.parent / "snowrecon_us_carbon86/holds.json")["layouts"]
    fits = {x["id"]: x["fit"] for r in holds.values() for x in (r["drop"], r["trim"])}
    five = read(DOC / "five.json")
    wy = read(OUT / "wy-land.json")
    centers = {r["id"]: fits[r["id"]] for r in five}
    centers.update({k: r["whole"] for k, r in wy["roots"].items()})
    for d in wy["rings"].values():
        for k, r in d["layouts"].items():
            if "fit" in r:
                centers["layout-" + k] = r["fit"]
    # The #615 measured footprint centroids are the same WGS84 origin used by #322.
    points = {k: {"audit": (round(r["lon"], 7), round(r["lat"], 7))} for k, r in centers.items()}
    with patch.object(n.access, "centers", return_value=points):
        data = n.access.build(Path.home() / ".cache/snowrecon/story/access", [])
    for r in five:
        r["getting_there_km"] = n.travel(data, r["id"])
        r["station_records"] = fits[r["id"]]["stations"]
    save(DOC / "five.json", five)
    wy["getting_there_km"] = {k: n.travel(data, k) for k in centers if k not in fits}
    save(OUT / "wy-land.json", wy)


def logbook():
    batches = {}

    def record(name, rows):
        if not rows:
            return
        size = sum(r["bytes"] for r in rows)
        low = min(r["before"] for r in rows)
        assert size <= 2**31 and low >= 6 * 2**30
        batches[name] = dict(
            bytes=size, minimum_before=low, minimum_after=min(r["after"] for r in rows), requests=rows
        )

    record("headers", list(read(OUT / "tiles.json").values()))
    for p in sorted(W.glob("WY*.log")):
        record(p.stem, list(map(json.loads, p.read_text().splitlines())))
    for p in sorted(W.rglob("log")) + sorted(W.rglob("transfer")):
        record(str(p.relative_to(W)), list(map(json.loads, p.read_text().splitlines())))
    save(OUT / "meter.json", batches)
    print(
        "total",
        sum(v["bytes"] for v in batches.values()),
        "largest",
        max(v["bytes"] for v in batches.values()),
        "minimum",
        min(v["minimum_before"] for v in batches.values()),
    )


def oregon_queue():
    rows = {}
    excluded = gate.EXCLUDED
    evidence = read(W / "evidence")
    for p in sorted(W.glob("group-*")):
        code = p.name[6:]
        group = read(p)
        for k, r in group["layouts"].items():
            ids = k.split("+")
            checks = [group["checks"][j] for j in ids]
            edge_hit = any(
                all(q[f] is not None and q[f] <= 5 for f in ["pad_gap_m", "sma_gap_m"]) for q in checks
            )
            review = evidence[code + "-layout-" + k]
            land = review["rule10"]
            if "204905-6400" in ids or any(
                evidence[code + "-" + i]["rule10"] == excluded for i in ids if code + "-" + i in evidence
            ):
                land = excluded
            status = (
                excluded
                if land == excluded
                else "edge unresolved" if not edge_hit else r["fit"]["status"]
            )
            rows[code + "-" + k] = dict(
                lots=ids,
                rule10=land,
                status=status,
                classification=(
                    "ownership unverified"
                    if not group["lots"][ids[0]]["block"]
                    else group["lots"][ids[0]]["classification"]
                ),
                fit=r["fit"],
                getting_there_km=review["getting_there_km"],
                layers=[q["layers"] for q in checks],
                geometry=r["geometry"],
            )
    return rows


def wy_queue():
    rows = {}
    data = read(OUT / "wy-land.json")
    ski = read(OUT / "wy-ski.json")
    ambiguous = read(OUT / "wy-parts.json")["ambiguous_areas_m2"]
    affiliation = read(OUT / "affiliation.json")["comparisons"]
    ranks = {}
    for route in map(json.loads, gzip.open(OUT / "wy.jsonl.gz")):
        if route["reason"] != "parcel check":
            continue
        for h in data["contacts"][route["id"]].get("hits", []):
            if h.get("reason") == "contact":
                ranks.setdefault(h["lot"], route["rank_m"])
    for root, g in data["rings"].items():
        for k, r in g["layouts"].items():
            if r["status"] == "boundary review":
                continue
            lots = k.split("+")
            checks = [data["roots"][i] if i == root else g["additional"][i] for i in lots]
            land = (
                gate.EXCLUDED
                if gate.EXCLUDED in r["rule10"]
                else "operating land review" if "operating land review" in r["rule10"] else "unresolved"
            )
            if ski[k]["inside"] or any(
                ski.get(i, {}).get("inside") or affiliation.get(i, {}).get("match") for i in lots
            ):
                land = gate.EXCLUDED
            elif ski[k]["distance_m"] <= 20000 and land != gate.EXCLUDED:
                land = "operating land review"
            rows[k] = dict(
                rank_m=max(ranks[i] for i in lots if i in ranks),
                lots=lots,
                rule10=land,
                status=(
                    land
                    if land == gate.EXCLUDED
                    else "parcel identity review" if any(i in ambiguous for i in lots) else r["status"]
                ),
                fit=r["fit"],
                getting_there_km=data["getting_there_km"]["layout-" + k],
                layers=[q["layers"] for q in checks],
                geometry=read(W / "rings" / ("site-" + k)),
            )
    return rows


def terrain(state):
    nw = b.nw
    queue = wy_queue() if state == "WY" else oregon_queue()
    nw.W = W / "native"
    nw.W.mkdir(exist_ok=True)
    output = OUT / (state + "-terrain.json")

    def priority(k):
        r = queue[k]
        return (
            r["rule10"] == gate.EXCLUDED,
            -r.get("rank_m", 0),
            len(r["lots"]) > 3,
            -sh.geometry.shape(r["geometry"]).area,
            len(r["lots"]),
            k,
        )

    rows = {}
    count = 0
    selected = set()
    for k in sorted(queue, key=priority):
        row = queue[k]
        rows[k] = row
        g = sh.geometry.shape(row.pop("geometry"))
        if row["status"] != "qualified":
            continue
        if count >= 10 or selected.intersection(row["lots"]):
            row["status"] = "pending_lidar (cap or alternative)"
            continue
        selected.update(row["lots"])
        count += 1
        w = nw.folder(k)
        result = w / "result"
        if not result.exists():
            with patch.object(nw, "guard", guard):
                d = tnm(k, g)
                items = [
                    t
                    for t in d["items"]
                    if t["downloadURL"].endswith(".tif")
                    and t["downloadURL"].startswith("https://prd-tnm.s3.amazonaws.com/")
                ]
                print(
                    k, [(t["downloadURL"].split("/")[-1], t["sizeInBytes"]) for t in items], flush=True
                )
                if not items:
                    row["status"] = "pending_lidar (no TNM 1 m TIFF)"
                    continue
                save(w / "dem", dict(items=items))
                proofs = []
                for item in items:
                    name = item["downloadURL"].split("/")[-1]
                    src = e.W / "native" / name
                    dst = nw.W / name
                    if src.exists() and not dst.exists():
                        for f in (src, src.with_suffix(".proof")):
                            (nw.W / f.name).symlink_to(f)
                    t = nw.tile(k, item)
                    proof = read(t.with_suffix(".proof"))
                    assert proof["verified"] == proof["native"]
                    proofs.append(proof)
                assert guard() > 6 * 2**30 + 200000000
                z, t, grid = nw.grid(w, {k: g})
                roads = nw.n.roads(g, g.centroid.x)
                assert roads is not None
                m = nw.measure(w, k, g, z, t, roads)
                assert m["fit"]["floor_m"] == row["fit"]["floor_m"]
                save(result, dict(grid=grid, tiles=proofs, measurement=m))
                (w / "block.npy").unlink()
        item = read(result)
        if item["measurement"]["missing"]:
            row.update(item)
            row["status"] = "pending_lidar (missing cells)"
        else:
            with patch.object(b, "W", W):
                row.update(b.result(k, row["fit"], row["rule10"], row["layers"]))
            row["status"] = row["decision"]
        print(k, row["status"], row["measurement"].get("return_m"), flush=True)
        save(output, rows)
    save(output, rows)
    print(state, Counter(r["status"] for r in rows.values()), flush=True)


def summary():
    windows = {}
    for k, d in read(OUT / "inventory.json").items():
        if k == "NW":
            continue
        counts = Counter(r["status"] for r in d.values())
        full = counts["full scan"]
        upper = counts["upper-terrain exclusion"]
        windows[{"WY": "Wyoming", "EOR": "Eastern Oregon"}[k]] = dict(
            total=len(d), full=full, upper=upper, pending=len(d) - full - upper
        )
    ranges = {}
    for k, x in read(OUT / "batches.json").items():
        rows = [r for g in x["batches"] for r in g["rows"]]
        ranges["Blue Mountains" if k == "Blue" else k] = dict(
            checked=len(rows),
            remaining=x["remaining"],
            stop=x["stop"],
            outcomes=Counter(r["land"] for r in rows),
        )
    save(
        DOC / "summary.json",
        dict(
            windows=windows,
            ranges=ranges,
            carbon=dict(
                status="review: easement terms pending (recorded instrument)",
                year=1998,
                public_access="closed",
                preferred="single",
                manual="recorded instrument",
            ),
            harney=dict(n=2, status="no_R0_floor"),
        ),
    )


def tnm(k, g):
    nw = b.nw
    w = nw.folder(k)
    p = w / "catalog"
    if not p.exists():
        d = nw.fetch(
            w,
            nw.TNM,
            dict(
                bbox=",".join(map(str, g.buffer(0.003).bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
        assert len(d["items"]) == d["total"]
        save(p, d)
    return read(p)


def wy_ski():
    import snowrecon_rank66 as lane

    geometry = {f.name[4:]: sh.geometry.shape(read(f)) for f in (W / "intersections").glob("geo-*")}
    geometry.update({f.name[5:]: sh.geometry.shape(read(f)) for f in (W / "rings").glob("site-*")})
    lane.W = W / "wystatus"
    lane.config()
    todo = {k: g for k, g in geometry.items() if not (lane.h.folder(k) / "footprint").exists()}
    if todo:
        lane.footprints(todo)
    results = {k: read(lane.h.folder(k) / "footprint") for k in geometry}
    save(OUT / "wy-ski.json", results)
    print(len(results), sum(r["inside"] for r in results.values()))


def verify_wy():
    w = W / "parts"
    w.mkdir(exist_ok=True)
    data = read(OUT / "wy-land.json")
    keys = set(data["roots"])
    for g in data["rings"].values():
        keys.update(g["additional"])
    counts = {}
    with patch.multiple(b, W=W), patch.object(b.nw, "guard", guard):
        for pos in range(0, len(keys), 30):
            group = sorted(keys)[pos : pos + 30]
            assert all(k.isdigit() for k in group)
            query = "parcelnb in (" + ",".join("'" + k + "'" for k in group) + ")"
            rows = b.get(w, where=query, fields="parcelnb")
            for k in group:
                areas = sorted(
                    edge.polygon(transform(edge.xy, g)).area for attr, g in rows if b.pid(attr) == k
                )
                if len(areas) != 1:
                    counts[k] = areas
    print("nonunique", counts, flush=True)
    save(OUT / "wy-parts.json", dict(checked=sorted(keys), ambiguous_areas_m2=counts))


def structures(state):
    from snowrecon_carbon86 import MS

    rows = read(OUT / (state + "-terrain.json"))
    queue = wy_queue() if state == "WY" else oregon_queue()
    w = W / ("buildings-" + state)
    w.mkdir(exist_ok=True)
    with patch.object(b.nw, "guard", guard):
        for k, r in rows.items():
            if "measurement" not in r:
                continue
            p = sh.geometry.shape(queue[k]["geometry"])
            record = w / k
            if not record.exists():
                try:
                    buildings = [
                        g for _, g in b.nw.query(w, MS, "OBJECTID", bounds=p.bounds) if g.intersects(p)
                    ]
                    area = transform(edge.xy, sh.union_all(buildings).intersection(p)).area
                    flags = dict(source=MS, mapped_m2=area, built_on=True if area else "unknown")
                except (RuntimeError, ValueError) as ex:
                    flags = dict(source=MS, built_on="unknown", error=type(ex).__name__)
                save(record, flags)
            r["development"] = read(record)
            if state == "WY":
                land = read(OUT / "wy-land.json")
                checks = dict(land["roots"])
                for ring in land["rings"].values():
                    checks.update(ring["additional"])
                r["high_value"] = {i: checks[i]["high_value"] for i in r["lots"]}
            else:
                r["high_value"] = "unknown"
            r["handoff"] = dict(
                easement="unknown",
                deed_and_exchange="unknown",
                winter_and_legal_access="unknown",
                sale="unknown",
                subdivision="unknown",
                official_resort_clearance=False,
            )
    save(OUT / (state + "-terrain.json"), rows)


def operating():
    """Compare complete entity and mailing tuples in memory against operating runs."""
    from snowrecon_carbon86 import footprints
    import snowrecon_carbon86 as carbon

    w = W / "ops"
    w.mkdir(exist_ok=True)
    land = read(OUT / "wy-land.json")
    candidates = {
        lot
        for root, d in land["rings"].items()
        for k, r in d["layouts"].items()
        if r["status"] == "qualified"
        for lot in k.split("+")
    }
    ambiguous = read(OUT / "wy-parts.json")["ambiguous_areas_m2"]
    ids = sorted(candidates - set(ambiguous))
    subjects = {}
    with patch.object(b, "W", W), patch.object(b.nw, "guard", guard):
        for start in range(0, len(ids), 15):
            where = "parcelnb in (" + ",".join("'" + k + "'" for k in ids[start : start + 15]) + ")"
            for attr, g in b.get(w, where=where):
                subjects[b.pid(attr)] = (b.identity(attr), g)
        assert set(subjects) == set(ids)
        geo = sh.union_all([g for _, g in subjects.values()])
        with patch.multiple(carbon, W=w, shape=lambda k: geo):
            footprints()
        refs = set()
        results = []
        for item in read(w / "ops_geo"):
            g = sh.geometry.shape(item["geometry"])
            within = transform(edge.xy, g).distance(transform(edge.xy, geo))
            if within > 20000:
                continue
            row = dict(distance_m=within, lines=item["lines"], hits=0, complete=0)
            try:
                for a, p in b.get(w, bounds=g.buffer(0.0001).bounds):
                    if not p.intersects(g):
                        continue
                    row["hits"] += 1
                    names, unit = b.identity(a)
                    if names and unit and not any(b.PUBLIC.search(n) for n in names):
                        row["complete"] += 1
                        refs.update((name, unit) for name in names)
            except Exception as ex:
                row["unresolved"] = type(ex).__name__
            results.append(row)
            print(row, flush=True)
        outcomes = {
            k: dict(
                complete=bool(names and unit),
                match=bool(unit and any((name, unit) in refs for name in names)),
            )
            for k, ((names, unit), g) in subjects.items()
        }
        save(
            OUT / "affiliation.json", dict(areas=results, comparisons=outcomes, official_clearance=False)
        )


def publish():
    summary()
    logbook()
    report = read(DOC / "summary.json")
    wy = read(OUT / "wy-land.json")
    ski = read(OUT / "wy-ski.json")
    matches = read(OUT / "affiliation.json")["comparisons"]
    excluded = gate.EXCLUDED
    reasons = {}
    for k, r in wy["roots"].items():
        reason = (
            "operating footprint"
            if ski[k]["inside"]
            else (
                "entity and complete mailing tuple"
                if matches.get(k, {}).get("match")
                else "operating or near-operating block" if r["reason"] == excluded else None
            )
        )
        if reason:
            reasons[k] = reason
    for k in wy["blocked"]:
        reasons[k] = "#549 operating or near-operating block"
    for k, r in matches.items():
        if r["match"]:
            reasons[k] = "entity and complete mailing tuple"
    for k, r in read(OUT / "or-land.json")["evidence"].items():
        if r["rule10"] == excluded:
            reasons[k] = "operating footprint"
    report["results"] = []
    for state in ("WY", "OR"):
        d = read(OUT / (state + "-terrain.json"))
        for k, r in d.items():
            if "measurement" not in r:
                continue
            m = r["measurement"]
            report["results"].append(
                dict(
                    state=state,
                    id=k,
                    status=r["status"],
                    rule10=r["rule10"],
                    getting_there_km=r["getting_there_km"],
                    buildings=r["development"].get("mapped_m2"),
                    high_value=r["high_value"],
                    metrics={
                        name: m.get(name)
                        for name in (
                            "return_m",
                            "vertical_m",
                            "days",
                            "road_m",
                            "steep_pct",
                            "steep_max_run_m",
                            "missing",
                        )
                    },
                )
            )
    report["excluded"] = [dict(id=k, reason=v, status=excluded) for k, v in sorted(reasons.items())]
    save(DOC / "summary.json", report)
    print(Counter(r["status"] for r in report["results"]), len(reasons))


if __name__ == "__main__":
    steps = {
        fn.__name__: fn
        for fn in [
            init,
            headers,
            scan,
            inventory,
            near,
            batches,
            rank_wy,
            wyland,
            schemas,
            travel,
            summary,
            verify_wy,
            wy_ski,
            operating,
            logbook,
            publish,
        ]
    }
    steps["oregon_lots"] = lambda: oregon_lots(True)
    steps.update(
        {
            name + "_" + state: lambda f=f, state=state: f(state)
            for name, f in [("terrain", terrain), ("structures", structures)]
            for state in ("WY", "OR")
        }
    )
    W.mkdir(exist_ok=True)
    (W / "windows").mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        steps[step]()
