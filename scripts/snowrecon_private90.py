"""S1 scheduling and private traversal, with the merged S2-P implementation."""

import json, sys, subprocess, gzip
from pathlib import Path
from collections import Counter, defaultdict
from unittest.mock import patch
import snowrecon_coverage88 as prev
from snowrecon_coverage88 import b, reg, v, gate, sh, edge, np, read, save, transform, e
import snowrecon_search_gate2_private as sp
import snowrecon_union90 as union
from affine import Affine
from scipy.spatial import cKDTree
from multiprocessing import get_context

W = Path("/tmp/sr90b")
OUT = Path("data/snowrecon_us_private90")
DOC = Path("docs/snowrecon_us/private90")
PIN = "655ec33849ea1c237daa8809c966a32b137eccda"
PREVIOUS = prev.OUT
cal = reg.CAL["corridor"]["calibration"]


def plan():
    for p in [W / "windows", OUT, DOC]:
        p.mkdir(exist_ok=True, parents=True)
    for m in [gate, sp]:
        assert Path(m.__file__).read_bytes() == subprocess.check_output(
            ["git", "show", PIN + ":scripts/" + Path(m.__file__).name]
        )
    assert json.loads((W / "cal").read_text().splitlines()[-1]) == read(Path("data/s2p90/control.json"))
    for k, r in read(union.DOC / "coverage.json")["counties"].items():
        assert (
            sp.source_hash(sh.from_wkb((union.W / (k + ".union")).read_bytes()))
            == r["private"]["sha256"]
        )
    areas = {k: g for k, _, _, g in union.counties()}
    refs = read(b.W / "sources/ranges")
    names = {**b.NAMES, "Tetons and Gros Ventre": ["Teton Range", "Gros Ventre Range"]}
    points = {
        k: [
            sh.Point(*edge.xy(float(r["prim_long_dec"]), float(r["prim_lat_dec"])))
            for r in refs
            if r["feature_name"] in names[k]
        ]
        for k in names
    }
    inv = read(PREVIOUS / "inventory.json")
    jobs = {}
    for state in ["WY", "EOR"]:
        if state == "WY":
            grid = read(reg.a.OUT / "WY.json")
            halo = gate.search_hint(grid, edge.xy)[1]
            nodes = read(b.WY / "nodes")
        else:
            grid = read(v.a.W / "grids/eor.json")
            crs = read(v.c.mask.OUT / "stations.json")["crs"]
            halo = transform(
                v.c.Transformer.from_crs(crs, 5070, always_xy=True).transform,
                gate.search_hint(grid, v.c.Transformer.from_crs(4326, crs, always_xy=True).transform)[1],
            )
            nodes = [x for x in read(v.a.W / "nodes") if x[2] == "eor"]
        save(W / (state + ".nodes"), [list(p[:2]) + [grid["fits"][p[3]]["floor_m"]] for p in nodes])
        sh.prepare(halo)
        for k, r in inv[state].items():
            box = prev.box(*map(int, k.split("_")))
            if not halo.intersects(box) or r["status"] == "upper-terrain exclusion":
                continue
            if state == "EOR" and not any(
                areas[c].intersects(box) for c in v.c.mask.COUNTIES if c != "41025"
            ):
                continue
            group = (
                min(points, key=lambda s: min(p.distance(box.centroid) for p in points[s]))
                if state == "WY"
                else None
            )
            ll = transform(edge.ll, box.buffer(3300).envelope)
            jobs[k] = dict(
                state=state, region=group, boxes=ll.bounds, tiles=sorted(edge.terrain_files(ll))
            )
        print(state, Counter(r["region"] for r in jobs.values()), flush=True)
    save(W / "jobs", jobs)


def batches():
    jobs = read(W / "jobs")
    for state in ["WY", "EOR"]:
        keys = sorted(
            [k for k, r in jobs.items() if r["state"] == state], key=lambda k: (jobs[k]["tiles"][0], k)
        )
        for i in range(0, len(keys), 60):
            yield state + str(i), keys[i : i + 60]


def acquire(label, keys):
    v.W = W
    with patch.object(v, "guard", union.guard):
        v.acquire(keys, label)


def setup():
    global trees, points, regions, engine, jobs
    import ctypes as ct

    jobs = read(W / "jobs")
    regions = {}
    trees = {}
    points = {}
    engine = ct.CDLL(str(v.a.W / "scan.so"))
    engine.scan.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_double] + [ct.c_void_p] * 3
    engine.upper74.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_int, ct.c_void_p]
    engine.scan.restype = engine.upper74.restype = None
    for state, prefix in [("WY", "56"), ("EOR", "41")]:
        parts = []
        for p in sorted(union.W.glob(prefix + "*.union")):
            if p.stem == "41025":
                continue
            parts.extend(sh.get_parts(sh.from_wkb(p.read_bytes())))
        trees[state] = sh.STRtree(parts)
        nodes = np.array(read(W / (state + ".nodes")))
        points[state] = (cKDTree(nodes[:, :2]), nodes)


def scan(arg):
    label, k = arg
    dest = W / "windows" / k
    if dest.exists():
        return
    job = jobs[k]
    st = job["state"]
    tree = trees[st]
    box = prev.box(*map(int, k.split("_")))
    t = Affine(10, 0, box.bounds[0] - 3000, 0, -10, box.bounds[3] + 3000)
    z = np.full((1800, 1800), np.nan, "float32")
    for tile in job["tiles"]:
        f = "USGS_13_" + tile + ".tif"
        src = v.c.DEM / f
        if not src.exists():
            src = v.a.W / "dem" / f
        if not src.exists():
            src = W / label / f
        if not src.exists():
            continue
        with reg.rio.open(src) as ds:
            reg.reproject(
                reg.rio.band(ds, 1),
                z,
                dst_crs=5070,
                dst_transform=t,
                dst_nodata=np.nan,
                resampling=reg.Resampling.bilinear,
                init_dest_nodata=False,
            )
    cells = int(np.isfinite(z[300:-300, 300:-300]).sum())
    d = dict(cells=cells, origins=0, paths=[], patches=[])
    if cells != 1440000:
        d["pending"] = "incomplete DEM"
        save(dest, d)
        return
    link = np.full(z.shape, -1, np.int32)
    sink = np.full_like(link, -1)
    counts = np.zeros(3, np.int32)
    limit = 150 / cal["p90"]
    engine.scan(z.ctypes.data, 1800, 1800, limit, link.ctypes.data, sink.ctypes.data, counts.ctypes.data)
    starts = np.flatnonzero(sink >= 0)
    if not len(starts):
        save(dest, d)
        return
    # Only the core owns origins. Bounds from the unrestricted D8 graph cannot
    # understate a private path's maximum drop or its length at >=15 degrees.
    yy, xx = np.divmod(starts, 1800)
    starts = starts[(xx >= 300) & (xx < 1500) & (yy >= 300) & (yy < 1500)]
    if not len(starts):
        save(dest, d)
        return
    coords = gate.rt.coords(t, starts, z.shape)
    pts = sh.points(coords)
    pi, gi = tree.query(pts)
    sh.prepare(tree.geometries[np.unique(gi)])
    candidates = np.unique(pi[sh.covers(tree.geometries[gi], pts[pi])])
    targets = {}
    peaks = np.empty(2)
    pt, nodes = points[st]
    for idx in candidates:
        i = int(starts[idx])
        engine.upper74(z.ctypes.data, 1800, 1800, i, peaks.ctypes.data)
        node = nodes[pt.query(coords[idx])[1]]
        if peaks[1] < 50 or peaks[0] < node[2] + 150:
            continue
        targets[i] = (node.tolist(), float(peaks[0]), float(peaks[1]))
    if not targets:
        save(dest, d)
        return
    ids = np.array(list(targets))
    y, x = np.divmod(ids, 1800)
    r = np.ceil((z.flat[ids] - z.flat[sink.flat[ids]]) / 2.67949).astype(int) + 4
    l, h = max(1, min(x - r)), min(1799, max(x + r))
    a, bottom = max(1, min(y - r)), min(1799, max(y + r))
    bbox = sh.box(*(t * (l, bottom)), *(t * (h, a)))
    parts = tree.geometries[tree.query(bbox)]
    clipped = sh.clip_by_rect(parts, *bbox.bounds)
    private = sh.union_all(union.polygons(sh.make_valid(clipped)))
    digest = sp.source_hash(private)
    d["patches"].append(dict(bounds=bbox.bounds, sha256=digest, starts=len(targets)))
    # Keep the original 3 km apron for S3. No hint or floor cuts the graph.
    seen = set()
    for path in sp.paths(z, t, private=private, source_sha256=digest, min_drop=limit):
        i, j = path["cells"][0], path["cells"][-1]
        if i not in targets:
            continue
        d["origins"] += 1
        if j in seen:
            continue
        sh.prepare(private)
        node, high, upper = targets[i]
        line = sh.LineString(gate.rt.coords(t, np.array(path["cells"]), z.shape))
        assert private.covers(line)
        seen.add(j)
        d["paths"].append(
            dict(
                id=f"{k}.{i}.{j}",
                line=path["cells"],
                drop_m=path["drop_m"],
                bottom_m=path["bottom_m"],
                top_m=path["top_m"],
                rank_m=gate.shortlist(path["drop_m"], cal)["rank_m"],
                node=node,
                upper_m=upper,
                high_m=high,
            )
        )
    save(dest, d)
    if d["paths"]:
        print(k, len(d["paths"]), flush=True)


def skip():
    inv = read(PREVIOUS / "inventory.json")["WY"]
    for label, keys in batches():
        if not label.startswith("WY") or label in ["WY0", "WY60"]:
            continue
        for k in keys:
            d = inv[k]
            counts = d.get("origins")
            if counts is None:
                if not (b.WY / "windows" / k).exists():
                    continue
                counts = read(b.WY / "windows" / k)["counts"]
            if not counts[2]:
                save(
                    W / "windows" / k,
                    dict(
                        cells=d["cells"],
                        origins=0,
                        paths=[],
                        patches=[],
                        bounds=counts,
                        source=d["source"],
                    ),
                )


def write_rows(p, rows):
    with gzip.GzipFile(str(p), "wb", mtime=0) as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")).encode() + b"\n")


def archived():
    refs = defaultdict(set)
    measured = set()

    def add(lots, pr, native=False):
        for lot in lots:
            refs[lot].add(pr)
            if native:
                measured.add(lot)

    for folder, pr in [("inholdings70/cards", 549), ("return71/returns", 554), ("west79/report", 591)]:
        for k, r in read(DOC.parent / (folder + ".json"))["layouts"].items():
            if k.startswith("WY-"):
                add(r["lots"], pr, "lidar" in r)
    for r in read(DOC.parent / "gate2-private/report.json")["rings"]["WY"].values():
        if r.get("pid"):
            add([r["pid"]], 568)
    for k in read(b.OUT / "native.json"):
        add(k.split("+"), 595, True)
    for k in read(e.OUT / "native.json"):
        add([k], 587, True)
    for k in read(b.OUT.parent / "snowrecon_us_carbon83/carbon.json")["lots"]:
        add([k], 603)
    for file in ["context", "native"]:
        for k in read(b.OUT.parent / ("snowrecon_us_carbon86/" + file + ".json")):
            add(k.split("-", 1)[1].split("+"), 615, True)
    for st in ["WY", "OR"]:
        for r in read(PREVIOUS / (st + "-terrain.json")).values():
            add(r["lots"], 623, "measurement" in r)
    return refs, measured


def rank(st):
    jobs = read(W / "jobs")
    groups = defaultdict(list)
    old = defaultdict(set)

    def mark(uid, pr):
        key, j = uid.split(".")
        i, y = map(int, key.split("_"))
        a, x = divmod(int(j), 1800)
        old[(i * 12000 - 2995 + 10 * x, (y + 1) * 12000 + 2995 - 10 * a)].add(pr)

    if st == "WY":
        for file, pr in [(b.OUT / "paths.jsonl.gz", 595), (PREVIOUS / "wy.jsonl.gz", 623)]:
            for r in map(json.loads, gzip.open(file)):
                mark(r["id"], pr)
        for k in read(b.OUT.parent / "snowrecon_us_gate2_private/land.json"):
            mark(k, 568)
        for k in read(b.OUT.parent / "snowrecon_us_carbon83/retry.json"):
            mark(k, 603)
        for r in json.load(gzip.open(DOC.parent / "west79/archive.json.gz")):
            if r["state"] == "WY":
                mark(r["id"], 591)
    else:
        counties = {k: g for k, _, _, g in union.counties() if k.startswith("41")}
        for r in map(json.loads, gzip.open(e.OUT / "ranked.jsonl.gz")):
            mark(r["id"], 587)
        for r in read(PREVIOUS / "batches.json").values():
            for batch in r["batches"]:
                for row in batch["rows"]:
                    mark(row["id"], 623)
    windows = {}
    for k, job in jobs.items():
        if job["state"] != st:
            continue
        src = W / "windows" / k
        d = read(src)
        paths = d.pop("paths")
        windows[k] = dict(**d, region=job["region"], terminals=len(paths))
        for r in paths:
            line = b.route(k, r["line"])
            dest = line.coords[-1]
            region = job["region"]
            if st == "EOR":
                county = next(code for code, g in counties.items() if g.covers(sh.Point(dest)))
                region = next(s for s, codes in v.ranges().items() if county in codes)
                r["county"] = county
            r.update(region=region, terminal=dest, earlier_terminal=sorted(old[dest]))
            groups[region].append(r)
    rows = []
    for group, items in groups.items():
        seen = {}
        for r in sorted(items, key=lambda x: (-x["rank_m"], x["id"])):
            p = r["terminal"]
            if p in seen:
                r["reason"] = "same terminal as " + seen[p]
            else:
                seen[p] = r["id"]
                r["order"] = len(seen)
                r["reason"] = "parcel check" if len(seen) <= 40 else "below top 40"
            rows.append(r)
        print(group, len(items), len(seen), flush=True)
    save(OUT / (st + "-windows.json"), windows)
    write_rows(OUT / (st + "-paths.jsonl.gz"), rows)
    top = [r for r in rows if r["reason"] == "parcel check"]
    if st == "WY":
        (W / "ranked").mkdir(exist_ok=True)
        save(W / "ranked" / "selected", top)
        write_rows(OUT / "wy.jsonl.gz", top)
    else:
        save(
            W / "top",
            [
                dict(
                    type="Feature",
                    properties={k: r[k] for k in ("id", "region", "county")},
                    geometry=sh.geometry.mapping(
                        transform(edge.ll, b.route(r["id"].split(".")[0], r["line"]))
                    ),
                )
                for r in top
            ],
        )
        save(W / "combined", read(W / "top"))


def active():
    import requests

    prev.W = W
    prev.OUT = OUT
    prev.guard = union.guard
    b.nw.guard = union.guard
    send = requests.Session.send

    def guarded(self, *args, **kw):
        union.guard()
        return send(self, *args, **kw)

    requests.Session.send = guarded


def land(st):
    active()
    if st == "WY":
        save(W / "WY.region", dict(region=reg.a.state("WY").wkb_hex))
        prev.wyland()
        prev.verify_wy()
        prev.wy_ski()
        with patch.object(prev, "DOC", W):
            save(W / "five.json", read(DOC.parent / "coverage88/five.json"))
            prev.travel()
        if any(
            r["status"] == "qualified"
            for g in read(OUT / "wy-land.json")["rings"].values()
            for r in g["layouts"].values()
        ):
            prev.operating()
        else:
            save(OUT / "affiliation.json", dict(areas=[], comparisons={}, official_clearance=False))
    else:
        with patch.object(e, "W", W):
            e.land()
        save(
            OUT / "or-contacts.json",
            {f["properties"]["id"]: read(W / "land" / f["properties"]["id"]) for f in read(W / "top")},
        )
        prev.oregon_lots(True)


def queue(st):
    refs, measured = archived()
    excluded = {r["id"] for r in read(DOC.parent / "coverage88/summary.json")["excluded"]}
    items = prev.wy_queue() if st == "WY" else prev.oregon_queue()
    if st == "WY":
        wy = read(OUT / "wy-land.json")
        ranks = {}
        anchors = {}
        for route in map(json.loads, gzip.open(OUT / "WY-paths.jsonl.gz")):
            if route["reason"] != "parcel check":
                continue
            for x in wy["contacts"][route["id"]].get("hits", []):
                if x.get("reason") == "contact" and x["lot"] not in anchors:
                    anchors[x["lot"]] = route
        for key, item in items.items():
            r = max([anchors[k] for k in item["lots"] if k in anchors], key=lambda x: x["rank_m"])
            item["region"] = r["region"]
            item["source_id"] = r["id"]
            item["classification"] = wy["roots"][
                next(k for k in item["lots"] if k in anchors and k in wy["roots"])
            ].get("classification", "unknown")
    if st == "OR":
        ranks = {}
        anchors = {}
        for r in map(json.loads, gzip.open(OUT / "EOR-paths.jsonl.gz")):
            if r["reason"] != "parcel check":
                continue
            for x in read(W / "land" / r["id"])["intersections"]:
                if x["lot"] and x["eligible"]:
                    key = r["county"] + "-" + x["lot"]
                    if r["rank_m"] > ranks.get(key, 0):
                        anchors[key] = r
                    ranks[key] = max(ranks.get(key, 0), r["rank_m"])
    for key, item in items.items():
        lots = item["lots"]
        item["prior"] = {k: sorted(refs[k]) for k in lots if k in refs}
        if st == "OR":
            r = max(
                [anchors[key[:6] + k] for k in lots if key[:6] + k in anchors], key=lambda x: x["rank_m"]
            )
            item.update(rank_m=r["rank_m"], region=r["region"], source_id=r["id"])
        if any(k in excluded or key[:6] + k in excluded for k in lots):
            item["rule10"] = item["status"] = gate.EXCLUDED
        if item["status"] == "qualified" and measured.intersection(lots):
            item["status"] = "cited native evidence"
        if (
            item["status"] == "qualified"
            and len(lots) > 1
            and not sh.geometry.shape(item["geometry"]).geom_type == "Polygon"
        ):
            item["status"] = "disconnected after public cut"
    return items


def select():
    active()
    rows = {s: queue(s) for s in ("WY", "OR")}
    ordered = sorted(
        [
            (
                -r["rank_m"],
                len(r["lots"]) > 3,
                -sh.geometry.shape(r["geometry"]).area,
                len(r["lots"]),
                s,
                k,
            )
            for s, items in rows.items()
            for k, r in items.items()
            if r["status"] == "qualified"
        ]
    )
    selected = []
    for *_, st, k in ordered:
        r = rows[st][k]
        if len(selected) >= 15:
            r["status"] = "pending_lidar (cap)"
        else:
            selected.append((st, k))
    for st, items in rows.items():
        print(st, Counter(r["status"] for r in items.values()))
        save(W / (st + ".queue"), items)
    save(W / "selected90", selected)
    print(selected, flush=True)


def road_lines(g):
    """Use the existing TIGER road classes. Keep missing county downloads local."""
    import requests
    import zipfile

    n = b.nw.n
    lines = n.roads(g, g.centroid.x)
    if lines is not None:
        return lines
    cache = W / "roads"
    cache.mkdir(exist_ok=True)
    for code, (_, boundary) in n.county_shapes().items():
        if not boundary.intersects(g.envelope.buffer(0.025)):
            continue
        dst = cache / f"tl_2025_{code}_roads.zip"
        if dst.exists():
            continue
        shared = n.w.CACHE / dst.name
        if shared.exists():
            dst.symlink_to(shared)
            continue
        url = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + dst.name
        rec = dict(before=union.guard(), bytes=0, url=url)
        try:
            with requests.get(url, stream=True, timeout=60) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_content(65536):
                    rec["bytes"] += len(chunk)
                    assert rec["bytes"] < 64 * 2**20
                    data.extend(chunk)
                dst.write_bytes(data)
                assert zipfile.is_zipfile(dst)
        finally:
            with (cache / "log").open("a") as log:
                print(json.dumps(rec), file=log)
    with patch.object(n.w, "CACHE", cache):
        return n.roads(g, g.centroid.x)


def measure():
    active()
    nw = b.nw
    nw.W = W / "native"
    nw.W.mkdir(exist_ok=True)
    selected = read(W / "selected90")
    last = {}
    for st, k in selected:
        w = nw.folder(k)
        if (w / "result").exists() or (w / "pending").exists():
            continue
        d = prev.tnm(k, sh.geometry.shape(read(W / (st + ".queue"))[k]["geometry"]))
        for item in d["items"]:
            last[item["downloadURL"].split("/")[-1]] = k
        print(
            k,
            [(item["downloadURL"].split("/")[-1], item.get("sizeInBytes")) for item in d["items"]],
            flush=True,
        )
    for st, k in selected:
        r = read(W / (st + ".queue"))[k]
        w = nw.folder(k)
        if (w / "result").exists() or (w / "pending").exists():
            continue
        g = sh.geometry.shape(r["geometry"])
        roads = road_lines(g)
        assert roads is not None
        try:
            d = prev.tnm(k, g)
            items = [
                a
                for a in d["items"]
                if a["downloadURL"].endswith(".tif")
                and a["downloadURL"].startswith("https://prd-tnm.s3.amazonaws.com/")
            ]
            if not items:
                save(w / "pending", "no USGS TNM native TIFF")
                continue
            save(w / "dem", dict(items=items))
            proofs = []
            for item in items:
                t = nw.tile(k, item)
                proof = read(t.with_suffix(".proof"))
                assert proof["native"] == proof["verified"]
                proofs.append(proof)
            union.guard()
            z, t, grid = nw.grid(w, {k: g})
            m = nw.measure(w, k, g, z, t, roads)
            assert m["fit"]["floor_m"] == r["fit"]["floor_m"]
            save(w / "result", dict(grid=grid, tiles=proofs, measurement=m))
            print(st, k, m.get("return_m"), flush=True)
        finally:
            (w / "block.npy").unlink(missing_ok=True)
            for f in nw.W.glob("*.tif"):
                if not (w / "result").exists() or last.get(f.name) != k:
                    continue
                f.unlink()
                f.with_suffix(".proof").unlink(missing_ok=True)
    for st in ("WY", "OR"):
        rows = read(W / (st + ".queue"))
        for k, r in rows.items():
            r.pop("geometry")
            if r["status"] != "qualified":
                continue
            w = nw.folder(k)
            if (w / "pending").exists():
                r["status"] = "pending_lidar (" + read(w / "pending") + ")"
            elif read(w / "result")["measurement"]["missing"]:
                r.update(read(w / "result"))
                r["status"] = "pending_lidar (missing cells)"
            else:
                with patch.object(b, "W", W):
                    r.update(b.result(k, r["fit"], r["rule10"], r["layers"]))
                r["status"] = r["decision"]
        save(OUT / (st + "-terrain.json"), rows)
        prev.structures(st)


def verify(st):
    # Separate full-county check of the complete polyline, including diagonals and holes.
    prefix = "56" if st == "WY" else "41"
    layers = []
    for path in sorted(union.W.glob(prefix + "*.union")):
        g = sh.from_wkb(path.read_bytes())
        assert (
            sp.source_hash(g)
            == read(union.DOC / "coverage.json")["counties"][path.stem]["private"]["sha256"]
        )
        layers.extend(sh.get_parts(g))
    tree = sh.STRtree(layers)
    checked = 0
    for r in map(json.loads, gzip.open(OUT / (st + "-paths.jsonl.gz"))):
        line = b.route(r["id"].split(".")[0], r["line"])
        parts = tree.geometries[tree.query(line)]
        sh.prepare(parts)
        if not sh.covers(parts, line).any():
            assert sh.union_all(parts).covers(line), r["id"]
        checked += 1
    print(st, checked, "contained")
    return checked


def meter():
    log = {}
    for p in [*W.glob("*.log"), *W.rglob("log"), *W.rglob("transfer")]:
        if p.parent == W and p.name == "log":
            continue
        rows = list(map(json.loads, p.read_text().splitlines()))
        if not rows:
            continue
        size = sum(r["bytes"] for r in rows)
        low = min(r["before"] for r in rows)
        assert size <= 2**31 and low >= 6 * 2**30, (p, size, low)
        log[str(p.relative_to(W))] = dict(bytes=size, minimum_before=low, requests=len(rows))
    save(OUT / "disk.json", log)
    print(sum(x["bytes"] for x in log.values()), min(x["minimum_before"] for x in log.values()))


def report():
    stats = {}
    for name, x in read(b.OUT / "summary.json")["stats"].items():
        stats[name] = dict(prior="#595", previous=x["kept"], previous_checks=x["checked"])
    stats["Tetons and Gros Ventre"] = dict(prior="#591", previous=605, previous_checks=0)
    for name, x in read(e.OUT / "summary.json")["stats"].items():
        if name != "Steens":
            stats[name] = dict(prior="#587", previous=x["total"], previous_checks=x["checked"])
    for x in stats.values():
        x.update(origins=0, private=0, selected=0, measured=0)
    counts = {}
    for st in ["WY", "EOR"]:
        windows = read(OUT / (st + "-windows.json"))
        counts[st] = dict(
            total=len(windows),
            pending=sum("pending" in d for d in windows.values()),
            bounds=sum("bounds" in d for d in windows.values()),
            verified=verify(st),
        )
        for r in map(json.loads, gzip.open(OUT / (st + "-paths.jsonl.gz"))):
            x = stats[r["region"]]
            x["private"] += int("order" in r)
            if r["reason"] == "parcel check":
                x["selected"] += 1
                x.setdefault("best_drop_m", r["drop_m"])
        for k, x in windows.items():
            if x.get("region"):
                stats[x["region"]]["origins"] += x.get("origins", 0)
    for name in ("Wallowas", "Elkhorns", "Blue"):
        stats[name].pop("origins")
    old = read(DOC.parent / "coverage88/summary.json")
    report = dict(
        pin=PIN,
        coverage=counts,
        ranges=stats,
        carbon=old["carbon"],
        excluded=old["excluded"],
        results=[],
    )
    report["near"] = []
    exclusions = {x["id"]: x for x in old["excluded"]}
    wy = read(OUT / "wy-land.json")
    for k, r in wy["roots"].items():
        if r.get("rule10") == gate.EXCLUDED:
            exclusions[k] = dict(
                id=k,
                reason="Operating land intersection or exclusion in parcel records",
                status=gate.EXCLUDED,
            )
    for k, r in read(OUT / "affiliation.json")["comparisons"].items():
        if r["match"]:
            exclusions[k] = dict(
                id=k, reason="Entity and complete mailing match to operating land", status=gate.EXCLUDED
            )
    for st in ["WY", "OR"]:
        p = OUT / (st + "-terrain.json")
        if not p.exists():
            continue
        for k, r in read(p).items():
            counts_by_status = stats[r["region"]].setdefault("layouts", Counter())
            counts_by_status[r["status"]] += 1
            if r["status"] == "floor_near_miss":
                fit = r["fit"]
                assert fit["floor_m"] is None and fit["n"] == 5
                report["near"].append(
                    dict(
                        id=k,
                        region=r["region"],
                        candidate=False,
                        n=fit["n"],
                        r2=fit["r2"],
                        stations=[v["ghcn"] for v in fit["stations"]],
                    )
                )
            if r["status"] == gate.EXCLUDED:
                exclusions[k] = dict(
                    id=k, reason="Operating terrain or verified affiliation", status=gate.EXCLUDED
                )
            cited = r["status"] == "cited native evidence"
            if cited:
                prior = read(PREVIOUS / (st + "-terrain.json")).get(k)
                assert prior and "decision" in prior
                assert prior["lots"] == r["lots"] and prior["fit"] == r["fit"]
                r = {**r, **prior}
            elif "decision" not in r:
                continue
            else:
                stats[r["region"]]["measured"] += 1
            m = r["measurement"]
            hv = r["high_value"]
            value = "unknown" if not isinstance(hv, dict) or None in hv.values() else "under threshold"
            if isinstance(hv, dict) and any(hv.values()):
                value = "flagged"
            built = r["development"]["built_on"]
            flags = (
                "Mapped building overlap "
                + (str(r["development"]["mapped_m2"]) + " m²" if built is True else "unknown")
                + " · High value "
                + value
            )
            report["results"].append(
                dict(
                    id=k,
                    source="#623" if cited else "new",
                    region=r["region"],
                    classification=r["classification"],
                    flags=flags,
                    status=r["decision"],
                    floor_m=r["fit"]["floor_m"],
                    missed=[name for name, check in m["gates"].items() if not check["pass"]],
                    rule10=r["rule10"],
                    getting_there_km=r["getting_there_km"],
                    metrics={
                        z: m[z]
                        for z in (
                            "vertical_m",
                            "return_m",
                            "days",
                            "steep_pct",
                            "steep_max_run_m",
                            "road_m",
                            "shortfall",
                        )
                    },
                    avalanche_m2=m["exposure"]["avalanche_exposure"]["area_m2"],
                    clear={z: m["routes"][z]["clear"] for z in ("cat", "return")},
                )
            )
    report["excluded"] = list(exclusions.values())
    new = sum(r["source"] == "new" for r in report["results"])
    report["results"].sort(key=lambda r: (r["source"] != "new", -r["metrics"]["return_m"]))
    report["note"] = (
        str(new)
        + " new measurements · "
        + str(len(report["results"]) - new)
        + " exact layouts cited from #623. All use verified USGS 1 m terrain."
    )
    save(DOC / "summary.json", report)
    meter()
    print(counts, stats)


def references():
    refs, native = archived()
    prior = read(b.OUT / "land.json")["lots"]
    by_lot = {
        p.name[4:]: transform(edge.xy, sh.geometry.shape(read(p)))
        for p in (b.W / "intersections").glob("geo-*")
    }
    other = {}
    for p in (e.W / "land").glob("geo-*"):
        for key, g in read(p).items():
            if key:
                other[key] = transform(edge.xy, sh.geometry.shape(g))
    citations = {}
    for st, shapes in [("WY", by_lot), ("EOR", other)]:
        ids = list(shapes)
        tree = sh.STRtree(list(shapes.values()))
        for r in map(json.loads, gzip.open(OUT / (st + "-paths.jsonl.gz"))):
            if r["reason"] != "parcel check":
                continue
            line = b.route(r["id"].split(".")[0], r["line"])
            checks = []
            for i in tree.query(line, predicate="intersects"):
                k = ids[i]
                g = shapes[k]
                overlap = g.intersection(line).length
                review = prior.get(k, {}) if st == "WY" else {}
                checks.append(
                    dict(
                        lot=k,
                        previous=sorted(refs[k] | {595 if st == "WY" else 587}),
                        native=k in native,
                        base=g.covers(sh.Point(line.coords[-1])),
                        share=overlap / line.length,
                        earlier_status=review.get("reason"),
                        layers=review.get("layers"),
                        getting_there_km=review.get("getting_there_km"),
                    )
                )
            citations[r["id"]] = checks
    save(OUT / "previous.json", citations)
    print(Counter(len(x) for x in citations.values()))


def resume():
    skip()
    # Smaller batches allow the next state to run even under tight disk limits.
    with get_context("spawn").Pool(2, initializer=setup) as pool:
        for label, keys in sorted(
            batches(), key=lambda a: (a[0].startswith("WY"), int(a[0].lstrip("EORWY")))
        ):
            for i in range(0, len(keys), 20):
                pending = [k for k in keys[i : i + 20] if not (W / "windows" / k).exists()]
                if not pending:
                    continue
                unit = "batch-" + label + "-" + str(i)
                while (W / (unit + ".log")).exists():
                    unit += "r"
                try:
                    acquire(unit, pending)
                    list(pool.imap_unordered(scan, [(unit, k) for k in pending]))
                finally:
                    for p in (W / unit).glob("USGS_13*.tif"):
                        p.unlink()
                print("done", unit, union.guard(), flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for func in (plan, resume, select, measure, references, report):
        commands.add_parser(func.__name__).set_defaults(run=func)
    for func, states in [(rank, ("WY", "EOR")), (land, ("WY", "OR"))]:
        cmd = commands.add_parser(func.__name__)
        cmd.add_argument("state", choices=states)
        cmd.set_defaults(run=func)
    args = parser.parse_args()
    if hasattr(args, "state"):
        args.run(args.state)
    else:
        args.run()
