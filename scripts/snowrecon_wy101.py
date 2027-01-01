"""WY surface conflicts and parcel-preserving forest strips."""

from pathlib import Path
import json, hashlib, gzip
from collections import defaultdict, Counter
import snowrecon_wy99 as old
from snowrecon_wy99 import b, edge, read, save, nw, u, sh, transform, c, sp, gate
from snowrecon_inholdings70 import m

W = Path("/tmp/wy101")
OUT = Path("data/snowrecon_us_wy101")
DOC = Path("docs/snowrecon_us/wy101")
STATE = (
    "https://services2.arcgis.com/wPANluuHr3B1qhK5/arcgis/rest/services/WYO_StateLand/FeatureServer/13"
)
WHERE = "SurfaceOwn = 'Y' AND IsActive = 1"
FIVE = "41171510003300"
UP = "15780910001300"


def configure():
    nw.guard = u.guard
    b.W = W
    for directory in (OUT, W, DOC):
        directory.mkdir(exist_ok=True, parents=True)


def measure(g, public):
    cut = g.intersection(public)
    return dict(**c.depth(g, public), width_m=float(m.width(cut)) if cut.area else 0)


def large(layers):
    return any(max(x["width_m"], x["depth_m"]) > 5 for x in layers.values())


def resolve(ids, table, fit):
    drop = [k for k in ids if large(table[k]["layers"])]
    return dict(
        drop=drop,
        remaining=[k for k in ids if k not in drop],
        status="survey_only" if drop else fit["status"],
    )


def review():
    rows = {k: x for k, x in read(old.OUT / "layouts.json").items() if x["s3"] or k == UP}
    ids = sorted({pid for x in rows.values() for pid in x["lots"]})
    groups = defaultdict(list)
    for a, g in b.get(W, where="parcelnb IN (" + ",".join("'" + k + "'" for k in ids) + ")"):
        groups[b.pid(a)].append((a, edge.polygon(transform(edge.xy, g))))
    private = old.union()
    tables = {}
    rings = read(old.OUT / "rings.json")
    for k in ids:
        g = sh.union_all([p for a, p in groups[k]])
        assert not g.is_empty
        bounds = transform(edge.ll, g.buffer(10).envelope).bounds
        state = sh.union_all(
            [
                transform(edge.xy, h)
                for a, h in nw.query(W, STATE, "OBJECTID", where=WHERE, bounds=bounds)
            ]
        )
        county = []
        neighbors = []
        name = b.identity(groups[k][0][0])[0]
        for a, h in old.operating_lots(W, bounds):
            if b.pid(a) == k:
                continue
            q = edge.polygon(transform(edge.xy, h))
            if not g.intersects(q):
                continue
            token = b.identity(a)[0]
            if any(b.PUBLIC.search(n) for n in token):
                county.append(q)
            if k == UP:
                neighbors.append(
                    dict(
                        lot=b.pid(a),
                        shared_m=g.boundary.intersection(q.boundary).length,
                        same=bool(name and token == name),
                    )
                )
        layers = next(r["checks"][k]["layers"] for r in rings.values() if k in r["checks"])
        layers.update(state=measure(g, state), county=measure(g, sh.union_all(county)))
        trimmed = old.clip(private, g).difference(state).difference(sh.union_all(county))
        tables[k] = dict(
            layers=layers,
            parcel_m2=g.area,
            retained_m2=trimmed.area,
            removed_m2=g.area - trimmed.area,
            trim_sha256=sp.source_hash(trimmed),
            status="survey_only" if large(layers) else "within tolerance",
        )
        print(k, tables[k]["status"], layers["state"], layers["county"], flush=True)
        if k == UP:
            tables[k]["neighbors"] = neighbors
    out = {}
    for key, x in rows.items():
        if key == UP:
            continue
        result = resolve(x["lots"], tables, x["fit"])
        assert result["status"] != "qualified"
        out[key] = dict(
            **result,
            **{
                f: x[f]
                for f in [
                    "fit",
                    "lots",
                    "root",
                    "road_m",
                    "s2p",
                    "s3",
                    "best",
                    "rule10",
                    "getting_there_km",
                ]
            },
        )
    assert not any(t["same"] and t["shared_m"] for t in tables[UP]["neighbors"])
    save(
        OUT / "review.json",
        dict(state=STATE, where=WHERE, county=b.URL, table=tables, layouts=out, upper=rows[UP]),
    )


def spatial():
    # Dissolve only the USFS mask, never the tax lots.
    forest = sh.union_all(sh.make_valid(b.maps()["USFS"].geometries))
    (W / "boundary").write_bytes(forest.boundary.wkb)
    grid = []
    for x in range(-1250000, -600000, 50000):
        for y in range(2000000, 2550000, 50000):
            box = sh.box(x, y, x + 50000, y + 50000)
            cut = forest.boundary.intersection(box)
            if not cut.is_empty:
                grid.append(cut.envelope.buffer(1010).bounds)
    save(W / "boxes", grid)
    print(len(grid))


def request(folder, args):
    log = folder / "log"
    if log.exists() and sum(json.loads(x)["bytes"] for x in log.read_text().splitlines()) > 900 * 2**20:
        raise RuntimeError("meter stop")
    return nw.fetch(folder, b.URL + "/query", args, 30000000)


def gather():
    from concurrent.futures import ThreadPoolExecutor

    folder = W / "parcel"
    folder.mkdir(exist_ok=True)

    def query(pair):
        i, box = pair
        file = folder / ("ids" + str(i))
        if file.exists():
            return read(file)
        d = request(
            folder,
            dict(
                f="json",
                where="1=1",
                geometry=",".join(map(str, box)),
                inSR=5070,
                geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            ),
        )
        ids = d.get("objectIds") or []
        assert "objectIds" in d
        save(file, ids)
        return ids

    with ThreadPoolExecutor(4) as pool:
        ids = sorted({v for sub in pool.map(query, enumerate(read(W / "boxes"))) for v in sub})
    print("features in envelopes", len(ids), flush=True)
    save(folder / "ids", ids)

    def page(i):
        path = folder / ("page" + str(i))
        if path.exists():
            return
        chunk = ids[i : i + 192]
        d = request(
            folder,
            dict(
                f="geojson",
                objectIds=",".join(map(str, chunk)),
                outFields="FID,parcelnb,jurisdicti",
                outSR=5070,
                geometryPrecision=2,
                returnZ="false",
                returnM="false",
            ),
        )
        assert {r["properties"]["FID"] for r in d["features"]} == set(chunk)
        save(path, [[b.pid(r["properties"]), r["geometry"]] for r in d["features"]])
        if i % 9600 == 0:
            print(i, flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(page, range(0, len(ids), 192)))


def remnants():
    old.W = W / "remnants"
    folder = old.W / "details"
    folder.mkdir(parents=True, exist_ok=True)
    r = read(OUT / "review.json")
    rings = read(old.OUT / "rings.json")
    jobs = {}
    private = old.union()
    for x in r["layouts"].values():
        if not x["drop"] or not x["remaining"]:
            continue
        ids = x["remaining"]
        ring = rings[x["root"]]
        links = ring["contacts"]
        seen = {ids[0]}
        for _ in ids:
            seen.update(
                {
                    a["lot"]
                    for i in seen
                    for a in links[i]
                    if a["same"] and a["edge_m"] > 0 and a["lot"] in ids
                }
            )
        if len(seen) < len(ids):
            x["remnant"] = "disconnected after drop"
            continue
        pieces = []
        for k in ids:
            g = sh.union_all(
                [
                    edge.polygon(transform(edge.xy, h))
                    for a, h in b.get(W, where=f"parcelnb='{k}'", fields="FID,parcelnb,jurisdicti")
                ]
            )
            cut = old.clip(private, g)
            assert sp.source_hash(cut) == r["table"][k]["trim_sha256"]
            save(folder / (k + ".private"), cut.wkb_hex)
            pieces.append(cut)
        root = ids[0]
        save(folder / (root + ".ring"), dict(checks={i: ring["checks"][i] for i in ids}))
        ll = transform(edge.ll, sp.upper_extent(sh.union_all(pieces)).envelope.buffer(100))
        key = "+".join(ids)
        x["remnant"] = key
        jobs[key] = dict(root=root, tiles=list(edge.terrain_files(ll)), boxes=ll.bounds)
    save(old.W / "jobs", jobs)
    save(old.W / "stage2", jobs)
    old.acquire(jobs, "layout_grid")
    old.scan()
    results = read(old.W / "layouts")
    for x in results.values():
        assert not x["paths"]
        x["holds"] = [s for s in x["holds"] if s != "forest edge unresolved"]
    r["remnants"] = results
    save(OUT / "review.json", r)
    old.cleanup("layout_grid")


def edges(boundary):
    import numpy as np

    segments = []
    for line in sh.get_parts(boundary):
        a = sh.get_coordinates(line)
        segments.extend(sh.linestrings(np.stack([a[:-1], a[1:]], axis=1)))
    return sh.STRtree(segments)


def preserve(records, private, tree):
    for pid, g in records:
        if not tree.query(g, predicate="dwithin", distance=1000).size:
            continue
        cut = edge.polygon(old.clip(private, g))
        if cut.is_empty or not cut.area:
            continue
        nearest = tree.nearest(cut)
        gap = cut.distance(tree.geometries[nearest])
        if gap <= 1000:
            yield pid, cut, gap


def strip():
    import numpy as np

    folder = W / "parcel"
    ids = read(folder / "ids")
    tree = edges(sh.from_wkb((W / "boundary").read_bytes()))
    base = old.union()
    # Spatially subdivide large masks to avoid overlaying a whole county for each lot.
    cells = []
    for poly in base.geometries:
        if sh.get_num_coordinates(poly) < 2000:
            cells.append(poly)
            continue
        l, bottom, r, t = poly.bounds
        for x in np.arange(l, r, 10000):
            for y in np.arange(bottom, t, 10000):
                q = poly.intersection(sh.box(x, y, x + 10000, y + 10000))
                if q.area:
                    cells.extend([f for f in sh.get_parts(q) if f.area])
    private = sh.STRtree(cells)
    counts = Counter()
    grouped = defaultdict(list)
    for i in range(0, len(ids), 192):
        data = read(folder / ("page" + str(i)))
        counts["records"] += len(data)
        for pid, geometry in data:
            if not geometry:
                counts["missing"] += 1
                continue
            g = edge.polygon(sh.geometry.shape(geometry))
            if not tree.query(g, predicate="dwithin", distance=1000).size:
                continue
            counts["strip_records"] += 1
            if not pid:
                counts["unkeyed"] += 1
                continue
            grouped[pid].append(g)
        if i % 19200 == 0:
            print("loaded", i, len(grouped), flush=True)
    counts["keyed"] = len(grouped)
    audit = {}
    shapes = {}
    known = set(read(old.OUT / "corners.json"))
    for k, g, gap in preserve(((k, sh.union_all(gs)) for k, gs in grouped.items()), private, tree):
        digest = sp.source_hash(g)
        audit[k] = dict(sha256=digest, gap_m=gap, area_m2=g.area, parts=len(grouped[k]))
        if k in known:
            status = "previous"
        elif gap > 20:
            status = "beyond cell reach"
        else:
            status = "terrain queue"
            shapes[k] = g.wkb_hex
        audit[k]["status"] = status
        counts[status] += 1
        if len(audit) % 2000 == 0:
            print(len(audit), counts, flush=True)
    assert counts["records"] == len(ids)
    counts["private"] = len(audit)
    counts["outside_private_strip"] = len(grouped) - len(audit)
    print(counts, flush=True)
    save(W / "shapes", shapes)
    save(W / "edge", audit)
    save(W / "counts", counts)


def parties():
    from concurrent.futures import ThreadPoolExecutor
    from snowrecon_dd_west import classify

    folder = W / "parties"
    folder.mkdir(exist_ok=True)
    ids = sorted(read(W / "shapes"))
    groups = {}

    def batch(i):
        return old.fetch_attrs(folder, ids[i : i + 30])

    old.W = W
    out = {}
    with ThreadPoolExecutor(4) as pool:
        for i, records in zip(range(0, len(ids), 30), pool.map(batch, range(0, len(ids), 30))):
            for k in ids[i : i + 30]:
                names = {b.identity(a)[0] for a in records[k]}
                key = next(iter(names)) if len(names) == 1 else ()
                if not key:
                    out[k] = dict(reason="ownership_unverified")
                elif any(b.PUBLIC.search(n) for n in key):
                    out[k] = dict(reason="public or tribal")
                else:
                    out[k] = dict(
                        block=groups.setdefault(key, len(groups) + 1),
                        classification=classify(" ".join(key)),
                    )
            if i % 600 == 0:
                print(i, flush=True)
    print(Counter(x.get("reason") for x in out.values()))
    save(W / "parties.json", out)


def setup_tiles():
    jobs = defaultdict(dict)
    shapes = read(W / "shapes")
    for k, r in read(W / "parties.json").items():
        if r.get("reason"):
            continue
        g = sh.from_wkb(shapes[k])
        ll = transform(edge.ll, g)
        for tile in edge.terrain_files(ll):
            jobs[tile][k] = dict(tiles=[tile], boxes=ll.bounds)
    print({k: len(v) for k, v in jobs.items()})
    save(W / "tiles", jobs)


def terrain(tiles=None):
    import numpy as np
    from rasterio.mask import mask

    shapes = read(W / "shapes")
    trees = b.maps()["USFS"]
    old.W = W / "terrain"
    old.W.mkdir(exist_ok=True)
    for tile, jobs in sorted(read(W / "tiles").items()):
        if tiles and tile not in tiles:
            continue
        dest = old.W / (tile + ".peaks")
        if dest.exists():
            continue
        save(old.W / "jobs", jobs)
        old.acquire(jobs, tile)
        f = next(
            (
                q
                for parent in (u.CACHE / "dem", old.W / tile)
                if (q := parent / ("USGS_13_" + tile + ".tif")).exists()
            ),
            None,
        )
        if f is None:
            save(dest, {k: dict(reason="missing " + tile) for k in jobs})
            old.cleanup(tile)
            continue
        peaks = {}
        with edge.rio.open(f) as src:
            for k in jobs:
                ll = transform(edge.ll, sh.from_wkb(shapes[k]))
                if not ll.intersects(sh.box(*src.bounds)):
                    continue
                z, t = mask(src, [ll], crop=True, filled=False, indexes=1)
                if not z.count():
                    continue
                results = []
                for y, x in zip(*np.where((z == z.max()).filled(False))):
                    cell = transform(edge.xy, sh.box(*(t * (x, y + 1)), *(t * (x + 1, y))))
                    point = sh.Point(edge.xy(*(t * (x + 0.5, y + 0.5))))
                    results.append(
                        dict(
                            elevation_m=float(z.max()),
                            point=list(point.coords[0]),
                            cell=sh.geometry.mapping(cell),
                            nf_m=b.gap(trees, cell),
                            center_m=b.gap(trees, point),
                            tile=tile,
                        )
                    )
                peaks[k] = min(results, key=lambda r: r["nf_m"])
        save(dest, peaks)
        print(tile, len(peaks), sum(r["nf_m"] <= 5 for r in peaks.values()), flush=True)
        old.cleanup(tile)


def county_shapes():
    folder = W / "parcel"
    groups = defaultdict(list)
    for path in sorted(folder.glob("page*")):
        for k, geo in read(path):
            if geo and k:
                groups[k].append(edge.polygon(sh.geometry.shape(geo)))
    return {k: sh.union_all(gs) if len(gs) > 1 else gs[0] for k, gs in groups.items()}


def contacts():
    records = county_shapes()
    ids = list(records)
    index = sh.STRtree(list(records.values()))
    targets = read(W / "parties.json")
    links = {}
    for k, r in targets.items():
        if "reason" in r:
            continue
        g = records[k]
        adj = []
        for idx in index.query(g, predicate="dwithin", distance=5):
            j = ids[idx]
            if j == k:
                continue
            h = records[j]
            adj.append(
                dict(lot=j, edge_m=g.boundary.intersection(h.boundary).length, gap_m=g.distance(h))
            )
        links[k] = adj
    save(W / "links", links)
    save(W / "county", {k: records[k].wkb_hex for k in links})
    print(len(links), sum(map(len, links.values())), flush=True)


def reduce_peaks():
    peaks = defaultdict(list)
    for f in (W / "terrain").glob("*.peaks"):
        for k, x in read(f).items():
            peaks[k].append(x)
    result = {}
    for k, r in read(W / "parties.json").items():
        if r.get("reason"):
            continue
        if not peaks[k]:
            result[k] = dict(reason="no native center")
            continue
        if any("reason" in x for x in peaks[k]):
            result[k] = dict(reason="incomplete terrain")
            continue
        top = min(peaks[k], key=lambda x: (-x["elevation_m"], x["nf_m"]))
        if top["nf_m"] <= 5:
            top["fit"] = gate.site_fit(transform(edge.ll, sh.Point(top["point"])))
        result[k] = top
    save(W / "peaks", result)
    print(
        Counter(
            r["fit"]["status"] if "fit" in r else r.get("reason", "beyond") for r in result.values()
        ),
        flush=True,
    )


def anchors():
    return {k: v for k, v in read(W / "peaks").items() if "fit" in v and v["fit"]["n"] >= 5}


def network():
    from concurrent.futures import ThreadPoolExecutor
    from snowrecon_dd_west import classify

    folder = W / "network"
    folder.mkdir(exist_ok=True)
    old.W = W
    records = county_shapes()
    ids = list(records)
    index = sh.STRtree(list(records.values()))
    links = read(W / "links")
    public = set()
    identity = {}
    classes = {}

    def extend(keys):
        keys = sorted(set(keys) - set(identity))

        def batch(i):
            return old.fetch_attrs(folder, keys[i : i + 30])

        with ThreadPoolExecutor(4) as pool:
            for i, rows in zip(range(0, len(keys), 30), pool.map(batch, range(0, len(keys), 30))):
                for k in keys[i : i + 30]:
                    names = {b.identity(a)[0] for a in rows[k]}
                    token = next(iter(names)) if len(names) == 1 else ()
                    if any(b.PUBLIC.search(n) for n in token):
                        token = ()
                        public.add(k)
                    identity[k] = token
                    classes[k] = classify(" ".join(token)) if token else "unknown"
                if i % 900 == 0:
                    print("batch", i, len(keys), flush=True)

    active = set(links)
    reached = set()
    graph = {}
    for stage in range(5):
        for k in sorted(active - set(links)):
            g = records[k]
            links[k] = [
                dict(
                    lot=ids[i],
                    edge_m=g.boundary.intersection(records[ids[i]].boundary).length,
                    gap_m=g.distance(records[ids[i]]),
                )
                for i in index.query(g, predicate="dwithin", distance=5)
                if ids[i] != k
            ]
        adjacent = {a["lot"] for k in active for a in links[k] if a["edge_m"] > 0}
        extend(active | adjacent)
        more = set()
        for k in active:
            graph[k] = []
            for a in links[k]:
                j = a["lot"]
                if a["edge_m"] > 0 and identity[k] and identity[k] == identity[j]:
                    graph[k].append(j)
                    more.add(j)
        reached.update(active)
        active = more - reached
        print("level", stage, len(reached), len(active), flush=True)
        if not active:
            break
    save(W / "graph", graph)
    save(W / "public", sorted(public))
    save(W / "classes", classes)
    save(W / "links", {k: links[k] for k in sorted(reached)})
    save(W / "county", {k: records[k].wkb_hex for k in sorted(reached)})


def pad_screen():
    tree = sh.STRtree(sh.make_valid(b.maps()["public"].geometries))
    county = read(W / "county")
    raw = read(W / "parties.json")
    rows = {}
    for i, (k, g) in enumerate(county.items()):
        if k not in raw:
            continue
        lot = sh.from_wkb(g)
        # Use the same unrounded per-source thresholds. Compute a full
        # depth/width table later for the ranked shortlist.
        overlap = sh.union_all(sh.intersection(tree.geometries[tree.query(lot)], lot))
        if not overlap.area:
            rows[k] = dict(area_m2=0, review=False)
        else:
            rows[k] = dict(
                area_m2=overlap.area,
                review=bool(
                    lot.buffer(-5, quad_segs=128).intersects(overlap)
                    or not overlap.buffer(-2.5, quad_segs=128).is_empty
                ),
            )
        if i % 500 == 0:
            print("screen", i, flush=True)
    print(Counter(x["review"] for x in rows.values()))
    save(W / "pad", rows)


def rank():
    g = read(W / "graph")
    raw = read(W / "county")
    pad = read(W / "pad")
    parties = read(W / "parties.json")
    review = read(old.DOC / "summary.json")["excluded"]
    excluded = {x["id"] for x in review}
    shapes = read(W / "shapes")
    private = old.union()
    areas = {}

    def shape(i):
        if i not in areas:
            if i not in shapes:
                shapes[i] = edge.polygon(old.clip(private, sh.from_wkb(raw[i]))).wkb_hex
            areas[i] = sh.from_wkb(shapes[i])
        return areas[i]

    rows = []
    for k, r in anchors().items():
        ids = {k}
        for _ in range(4):
            ids.update({j for i in ids for j in g[i] if j in g})
        area = sh.union_all([shape(i) for i in sorted(ids)]).area
        f = r["fit"]
        product = area * (r["elevation_m"] - f["floor_m"]) if f["floor_m"] is not None else None
        status = (
            gate.EXCLUDED if k in excluded else "boundary review" if pad[k]["review"] else f["status"]
        )
        rows.append(
            dict(root=k, lots=sorted(ids), area_m2=area, priority=product, status=status, **parties[k])
        )
    rows.sort(
        key=lambda x: (
            x["status"] == gate.EXCLUDED,
            x["priority"] is None,
            -(x["priority"] or 0),
            x["root"],
        )
    )
    save(W / "rank", rows)
    save(W / "all_shapes", shapes)
    print(Counter(x["status"] for x in rows))
    print(
        [(r["root"], len(r["lots"]), int(r["priority"])) for r in rows if r["status"] == "qualified"][
            :15
        ]
    )


def verify_lot(k, raw, pad, public):
    folder = W / "verify"
    folder.mkdir(exist_ok=True)
    path = folder / (k + ".result")
    if path.exists():
        return read(path)
    g = sh.from_wkb(raw[k])
    bounds = transform(edge.ll, g.buffer(10).envelope).bounds
    layers = {"pad": measure(g, sh.union_all(sh.intersection(pad.geometries[pad.query(g)], g)))}
    if large(layers):
        result = dict(status="boundary review", layers=layers)
    else:
        parts = old.v.agency(folder, bounds, k)
        sm = sh.union_all([transform(edge.xy, h) for name, h in parts])
        nf = sh.union_all([transform(edge.xy, h) for name, h in parts if name == "USFS"])
        state = sh.union_all(
            [
                transform(edge.xy, h)
                for a, h in nw.query(folder, STATE, "OBJECTID", where=WHERE, bounds=bounds)
            ]
        )
        county = []
        for a, h in old.operating_lots(folder, bounds):
            if b.pid(a) == k:
                continue
            token = b.identity(a)[0]
            if any(b.PUBLIC.search(n) for n in token):
                county.append(transform(edge.xy, h))
        pub = sh.union_all(county)
        layers.update(sma=measure(g, sm), state=measure(g, state), county=measure(g, pub))
        result = dict(status="boundary review" if large(layers) else "within tolerance", layers=layers)
        if not large(layers):
            shape = sh.from_wkb(public[k]).difference(sm).difference(state).difference(pub)
            result["retained_m2"] = shape.area
            if shape.area:
                save(folder / (k + ".private"), shape.wkb_hex)
            else:
                result["status"] = "no private remainder"
        if not nf.is_empty:
            save(folder / (k + ".forest"), nf.intersection(g.envelope.buffer(40)).wkb_hex)
    save(path, result)
    return result


def detailed():
    raw = read(W / "county")
    public = read(W / "all_shapes")
    roots = anchors()
    checks = {}
    pad = sh.STRtree(sh.make_valid(b.maps()["public"].geometries))
    prior = read(old.OUT / "prior.json")

    def one(k):
        try:
            x = verify_lot(k, raw, pad, public)
            path = W / "verify" / (k + ".forest")
            if k in roots and path.exists():
                forest = sh.from_wkb(read(path))
                if not forest.is_empty:
                    x["sma_nf_m"] = forest.distance(sh.geometry.shape(roots[k]["cell"]))
            print(k, x["status"], x.get("sma_nf_m"), flush=True)
            return k, x
        except (RuntimeError, ValueError, AssertionError, sh.errors.GEOSException) as ex:
            print(k, type(ex).__name__, str(ex)[:80], flush=True)
            return k, dict(status="unresolved", reason=type(ex).__name__)

    ranked = [
        x
        for x in read(W / "rank")
        if x["status"] == "qualified" and not prior.get(x["root"], {}).get("native")
    ]
    chosen = []
    for x in ranked:
        if any(x["root"] in z["lots"] for z in chosen):
            continue
        chosen.append(x)
        if len(chosen) == 16:
            break
    # Agency source maintains a common cache. Fetch once per footprint.
    for x in chosen:
        k, r = one(x["root"])
        checks[k] = r
        if r["status"] == "within tolerance" and r.get("sma_nf_m", 999) <= 5:
            for i in x["lots"]:
                if i not in checks:
                    checks[i] = one(i)[1]
    save(W / "verified", checks)
    save(W / "chosen", chosen)


def alternatives():
    checks = read(W / "verified")
    chosen = read(W / "chosen")
    graph = read(W / "graph")
    prior = read(old.OUT / "prior.json")
    excluded = {r["id"] for r in read(old.DOC / "summary.json")["excluded"]}
    rows = {}
    for x in chosen:
        root = x["root"]
        if checks[root].get("sma_nf_m", 999) > 5 or checks[root]["status"] != "within tolerance":
            continue
        ids = {
            i
            for i in x["lots"]
            if checks[i]["status"] == "within tolerance"
            and i not in excluded
            and not prior.get(i, {}).get("native")
        }
        adj = {i: set(graph[i]) & ids for i in ids}
        if root not in adj:
            continue
        for subset in gate.same_owner(adj, {i: x["block"] for i in adj}, [root]):
            key = "+".join(subset)
            shape = sh.union_all([sh.from_wkb(read(W / "verify" / (i + ".private"))) for i in subset])
            ll = transform(edge.ll, shape)
            fit = gate.site_fit(ll)
            rows[key] = dict(
                lots=subset,
                root=root,
                fit=fit,
                area_m2=shape.area,
                sha256=sp.source_hash(shape),
                block=x["block"],
            )
    print(len(rows), Counter(x["root"] for x in rows.values()), flush=True)
    save(W / "options", rows)


def coarse():
    import rasterio as rio, numpy as np, math
    from rasterio.warp import reproject, Resampling

    stage = W / "coarse"
    stage.mkdir(exist_ok=True)
    old.W = stage
    old.p.W = stage
    jobs = {}
    shapes = {}
    for k, x in read(W / "options").items():
        if x["fit"]["status"] != "qualified" or (stage / k).exists():
            continue
        shape = sh.union_all([sh.from_wkb(read(W / "verify" / (i + ".private"))) for i in x["lots"]])
        assert sp.source_hash(shape) == x["sha256"]
        shapes[k] = shape
        ll = transform(edge.ll, sp.upper_extent(shape).envelope.buffer(100))
        jobs[k] = dict(tiles=list(edge.terrain_files(ll)), boxes=ll.bounds)
    if not jobs:
        return
    save(stage / "jobs", jobs)
    label = "windows" + str(len(list(stage.glob("*.clean"))))
    old.acquire(jobs, label)
    for k, job in jobs.items():
        g = shapes[k]
        fit = gate.site_fit(transform(edge.ll, g))
        x, y, X, Y = [
            fn(v / 10) * 10
            for fn, v in zip([math.floor, math.floor, math.ceil, math.ceil], sp.upper_extent(g).bounds)
        ]
        z = np.full(((Y - y) // 10, (X - x) // 10), np.nan, "float32")
        t = rio.transform.from_origin(x, Y, 10, 10)
        for tile in job["tiles"]:
            file = next(
                f
                for folder in (u.CACHE / "dem", stage / label)
                if (f := folder / ("USGS_13_" + tile + ".tif")).exists()
            )
            with rio.open(file) as src:
                reproject(
                    rio.band(src, 1),
                    z,
                    dst_crs=5070,
                    dst_transform=t,
                    dst_nodata=np.nan,
                    init_dest_nodata=False,
                    resampling=Resampling.bilinear,
                )
        assert np.isfinite(z).all()
        result = dict(triage_only=True, upper_keep=False, drop_m=None)
        for path in sp.paths(z, t, private=g, source_sha256=sp.source_hash(g)):
            d = path["drop_m"]
            rank = gate.shortlist(d, old.p.cal)
            if result["drop_m"] is None:
                result.update(drop_m=d, rank_m=rank["rank_m"])
            if not rank["keep"]:
                break
            upper = gate.upper(z, t, path["cells"][0], fit["floor_m"], provisional=True)
            if upper["keep"]:
                result.update(upper_keep=True, kept_m=d, upper=upper)
                break
        print(k, result, flush=True)
        save(stage / k, result)
    old.cleanup(label)


def select():
    rows = read(W / "options")
    for key, r in rows.items():
        path = W / "coarse" / key
        if path.exists():
            r["coarse"] = read(path)
    by_root = {}
    for k, x in rows.items():
        if "coarse" not in x:
            continue
        a = x["coarse"]
        # Keep small connected alternatives first within the same terrain class.
        score = (
            a["upper_keep"],
            len(x["lots"]) <= 3,
            a.get("kept_m", a["drop_m"]) or 0,
            -len(x["lots"]),
        )
        by_root[x["root"]] = max(by_root.get(x["root"], ((), "")), (score, k))
    selected = [k for score, k in sorted(by_root.values(), reverse=True)[:8]]
    print(selected, flush=True)
    save(W / "selected", selected)
    save(OUT / "options.json", rows)


def geometry(k):
    return transform(
        edge.ll, sh.union_all([sh.from_wkb(read(W / "verify" / (i + ".private"))) for i in k.split("+")])
    )


def native_window(w, item, g):
    import requests, math, rasterio as rio, numpy as np
    from rasterio.warp import transform_bounds

    url = item["downloadURL"]
    assert url.startswith("https://prd-tnm.s3.amazonaws.com/")
    f = nw.W / url.split("/")[-1]
    log = w / "transfer"
    used = sum(
        json.loads(s)["bytes"]
        for p in [w / "log", log]
        if p.exists()
        for s in p.read_text().splitlines()
    )

    def span(i, j):
        nonlocal used
        if used + j - i + 1 > 2**30:
            raise RuntimeError("meter")
        rec = dict(before=u.guard(), bytes=0, start=i, end=j, tile=f.name)
        try:
            with requests.get(url, headers={"Range": f"bytes={i}-{j}"}, stream=True, timeout=75) as res:
                rec["http"] = res.status_code
                if res.status_code != 206 or not res.headers["Content-Range"].startswith(
                    f"bytes {i}-{j}/"
                ):
                    raise RuntimeError("HTTP " + str(res.status_code))
                size = int(res.headers["Content-Range"].split("/")[-1])
                block = res.content
                rec["bytes"] = len(block)
                used += len(block)
                assert len(block) == j - i + 1
                with f.open("r+b") as stream:
                    stream.truncate(size)
                    stream.seek(i)
                    stream.write(block)
        finally:
            with log.open("a") as stream:
                print(json.dumps(rec), file=stream)

    f.write_bytes(b"")
    span(0, 524287)
    epsg, p, _ = nw.a.route.project(nw.n.row(w.name, g))
    with rio.open(f) as src:
        bounds = transform_bounds(epsg, src.crs, *p.envelope.buffer(185).bounds)
        if not sh.box(*bounds).intersects(sh.box(*src.bounds)):
            return None
        win = (
            src.window(*bounds)
            .intersection(rio.windows.Window(0, 0, src.width, src.height))
            .round_offsets()
            .round_lengths()
        )
        h, width = src.block_shapes[0]
        ranges = []
        for y in range(int(win.row_off // h), math.ceil((win.row_off + win.height) / h)):
            for x in range(int(win.col_off // width), math.ceil((win.col_off + win.width) / width)):
                start = int(src.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1))
                length = int(src.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1))
                if not start or not length:
                    raise RuntimeError("missing block")
                ranges.append((start, start + length - 1))
    spans = []
    for i, j in sorted(ranges):
        if spans and i - spans[-1][1] < 65536 and j - spans[-1][0] < 8 * 2**20:
            spans[-1][1] = j
        else:
            spans.append([i, j])
    for i, j in spans:
        span(i, j)

    def identity(src, window=None):
        array = src.read(1, window=window)
        return dict(
            shape=list(array.shape),
            sha256=hashlib.sha256(array.tobytes()).hexdigest(),
            nodata=str(src.nodata),
            crs=str(src.crs),
            transform=list(src.window_transform(window) if window else src.transform),
        )

    with rio.open(f) as src:
        native = identity(src, win)
        tmp = w / "lossless.tif"
        with rio.open(
            tmp,
            "w",
            driver="GTiff",
            count=1,
            width=int(win.width),
            height=int(win.height),
            dtype=src.dtypes[0],
            crs=src.crs,
            nodata=src.nodata,
            transform=src.window_transform(win),
            compress="deflate",
        ) as dst:
            dst.write(src.read(1, window=win), 1)
    with rio.open(tmp) as src:
        verified = identity(src)
    tmp.unlink()
    assert verified == native
    return dict(url=url, native=native, verified=verified)


def lidar(keys=None, stage="survey"):
    import requests, rasterio

    old.p.W = W / stage
    flags = read(OUT / "checks.json")["lots"]
    for k in keys or read(W / "selected"):
        if any(flags[i]["rule10"] == gate.EXCLUDED for i in k.split("+")):
            raise RuntimeError("exclude operating land before selection")
        nw.W = W / stage / "native"
        w = nw.folder(k)
        catalog = W / "survey" / "native" / k / "catalog"
        if catalog.exists() and not (w / "catalog").exists():
            save(w / "catalog", read(catalog))
        if (w / "outcome").exists():
            continue
        g = geometry(k)
        fit = gate.site_fit(g)
        result = dict(fit=fit, proofs=[], status="pending_lidar")
        try:
            try:
                d = old.p.prev.tnm(k, g)
            except (RuntimeError, AttributeError, requests.RequestException):
                d = nw.fetch(
                    w,
                    nw.TNM,
                    dict(
                        bbox=",".join(map(str, g.buffer(0.004).bounds)),
                        datasets="Digital Elevation Model (DEM) 1 meter",
                        max=500,
                    ),
                )
                assert len(d["items"]) == d["total"]
                save(w / "catalog", d)
            print(k, len(d["items"]), flush=True)
            items = []
            for item in d["items"]:
                if item["downloadURL"].endswith(".tif") and item["downloadURL"].startswith(
                    "https://prd-tnm.s3.amazonaws.com/"
                ):
                    proof = native_window(w, item, g)
                    if proof:
                        items.append(item)
                        result["proofs"].append(proof)
            if not items:
                raise RuntimeError("no overlapping native USGS TIFF")
            save(w / "dem", dict(items=items))
            roads = old.p.road_lines(g)
            if roads is None:
                raise RuntimeError("road source missing")
            z, t, grid = nw.grid(w, {k: g})
            measurement = nw.measure(w, k, g, z, t, roads)
            assert measurement["fit"]["floor_m"] == fit["floor_m"]
            result.update(grid=grid, measurement=measurement, status=measurement["status"])
            if measurement["status"] == "measured":
                layers = [read(W / "verified")[i]["layers"] for i in k.split("+")]
                save(w / "result", dict(measurement=measurement))
                b.W = nw.W.parent
                result["decision"] = b.result(k, fit, "unresolved", layers)["decision"]
        except (
            RuntimeError,
            ValueError,
            TypeError,
            AttributeError,
            rasterio.errors.RasterioIOError,
            requests.RequestException,
        ) as ex:
            result["reason"] = type(ex).__name__ + " " + str(ex)[:200]
        finally:
            for file in [*nw.W.glob("*.tif"), w / "block.npy", w / "lossless.tif"]:
                file.unlink(missing_ok=True)
        print(k, result["status"], result.get("decision"), result.get("reason"), flush=True)
        save(w / "outcome", result)


def operating():
    old.W = W / "land"
    from unittest.mock import patch
    folder = old.W / "details"
    folder.mkdir(exist_ok=True, parents=True)
    sites = read(W / "options")
    for x in sites.values():
        for k in x["lots"]:
            save(folder / (k + ".private"), read(W / "verify" / (k + ".private")))
            save(folder / (k + ".check"), read(W / "verified")[k])
    save(old.W / "stage2", sites)
    with patch.object(old, "OUT", OUT):
        old.checks()


def travel():
    read_roots = set(anchors())
    from snowrecon_inholdings70 import n

    geometries = {k: geometry(k) for k in read(W / "options")}
    for k, hexdata in read(W / "shapes").items():
        if k in read_roots:
            geometries.setdefault(k, transform(edge.ll, sh.from_wkb(hexdata)))
    raw = read(OUT / "review.json")
    for k in raw["remnants"]:
        geometries[k] = transform(
            edge.ll,
            sh.union_all(
                [sh.from_wkb(read(W / "remnants" / "details" / (i + ".private"))) for i in k.split("+")]
            ),
        )
    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in geometries.items()]
    access = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    save(W / "trips", {k: n.travel(access, k) for k in geometries})


def planning():
    folder = W / "planning"
    folder.mkdir(exist_ok=True)
    sources = read(old.OUT / "planning.json")["sources"]
    for term in ["zoning", "subdivisions"]:
        d = nw.fetch(
            folder,
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=f'"Big Horn County" Wyoming {term} type:"Feature Service"', num=100, f="json"),
        )
        sources["Big Horn" + term] = [
            r["url"] for r in d["results"] if term[:4] in r["title"].lower() and r.get("url")
        ]
    print(sources["Big Hornzoning"], sources["Big Hornsubdivisions"])
    rows = {}
    counties = nw.n.county_shapes()
    for key in read(W / "selected"):
        g = geometry(key)
        row = rows[key] = {}
        for code, (name, boundary) in counties.items():
            if not code.startswith("56") or not boundary.intersects(g):
                continue
            for label, urls in sources.items():
                if not label.startswith(name):
                    continue
                row[label] = "unknown"
                if not urls:
                    continue
                url = urls[0]
                if not url.split("/")[-1].isdigit():
                    continue
                try:
                    meta = nw.fetch(folder, url, dict(f="json"))
                    hits = [
                        h
                        for _, h in nw.query(folder, url, meta["objectIdField"], bounds=g.bounds)
                        if h.intersection(g).area > 0
                    ]
                    row[label] = dict(intersections=len(hits))
                except (RuntimeError, ValueError):
                    pass
        print(key, row, flush=True)
    save(OUT / "planning.json", dict(sources=sources, results=rows))


def meter():
    groups = defaultdict(list)
    for f in W.rglob("*"):
        if f.name not in ["log", "transfer"] and f.suffix != ".log":
            continue
        name = "sources"
        if f.parent.name == "terrain":
            name = "terrain " + f.stem
        elif f.name == "transfer":
            name = "native " + f.parent.name
        groups[name].extend(map(json.loads, f.read_text().splitlines()))
    rows = {
        k: dict(
            bytes=sum(x["bytes"] for x in records),
            requests=len(records),
            minimum_before=min(x["before"] for x in records),
            responses=dict(Counter(str(x.get("http", "no response")) for x in records)),
        )
        for k, records in sorted(groups.items())
    }
    assert max(x["bytes"] for x in rows.values()) <= 2**30
    assert min(x["minimum_before"] for x in rows.values()) >= 6 * 2**30
    cleanup = {str(p.relative_to(W)): read(p) for p in W.rglob("*.clean")}
    assert all(x["deleted"] for x in cleanup.values())
    save(OUT / "disk.json", dict(runs=rows, cleanup=cleanup))
    print(
        "meter",
        sum(r["bytes"] for r in rows.values()),
        max(r["bytes"] for r in rows.values()),
        min(r["minimum_before"] for r in rows.values()),
    )


def ledger():
    rows = read(W / "edge")
    parties = read(W / "parties.json")
    peaks = read(W / "peaks")
    links = read(W / "links")
    graph = read(W / "graph")
    pad = read(W / "pad")
    counts = read(W / "counts")
    counts.update(Counter(x.get("reason", "screenable") for x in parties.values()))
    counts["corners"] = sum("fit" in x for x in peaks.values())
    counts["without_center"] = sum("reason" in x for x in peaks.values())
    counts["floor_triage"] = sum(x["fit"]["n"] < 5 for x in peaks.values() if "fit" in x)
    trips = read(W / "trips")
    ranked = read(W / "rank")
    counts["ranked_and_diagnostics"] = len(ranked)
    chosen = read(W / "chosen")
    counts["checked_blocks"] = len(chosen)
    counts["options"] = len(read(W / "options"))
    for row in ranked:
        k = row["root"]
        row["getting_there_km"] = trips[k]
        row["corner"] = dict(
            elevation_m=peaks[k]["elevation_m"], nf_m=peaks[k]["nf_m"], fit=peaks[k]["fit"]
        )
        row["shortlist"] = any(k == x["root"] for x in chosen)
        if not row["shortlist"] and row["status"] == "qualified":
            row["status"] = "outside detailed shortlist or already represented"
    save(OUT / "ranking.json", ranked)
    with gzip.GzipFile(str(OUT / "strip.jsonl.gz"), "wb", mtime=0) as archive:
        for k, x in sorted(rows.items()):
            if k in parties:
                x.update(parties[k])
            if k in peaks:
                v = peaks[k]
                x["status"] = v.get("reason") or (
                    "highest cell outside 5 m"
                    if "fit" not in v
                    else "floor_triage" if v["fit"]["n"] < 5 else "see ranking"
                )
                x["peak"] = {a: y for a, y in v.items() if a not in ["point", "cell"]}
                x["pad"] = pad[k]
                x["contacts"] = len(links[k])
                x["shared_same"] = graph[k]
            elif k in parties:
                x["status"] = x["reason"]
            archive.write((json.dumps([k, x], separators=(",", ":"), allow_nan=False) + "\n").encode())
    save(
        OUT / "coverage.json",
        dict(
            counts=counts,
            source=u.URL["WY"],
            mask_hashes=read(old.OUT / "unions.json"),
            boundary_sha256=hashlib.sha256((W / "boundary").read_bytes()).hexdigest(),
            tiles={k: len(v) for k, v in read(W / "tiles").items()},
        ),
    )
    ids = {k for r in chosen for k in r["lots"]}
    save(OUT / "neighbors.json", {k: dict(contacts=links[k], connected=graph[k]) for k in sorted(ids)})
    save(OUT / "verified.json", read(W / "verified"))
    options = read(OUT / "options.json")
    for k, x in options.items():
        x["getting_there_km"] = trips[k]
    save(OUT / "options.json", options)
    review = read(OUT / "review.json")
    with gzip.open(old.OUT / "paths.jsonl.gz") as source:
        paths = next(items for key, items in map(json.loads, source) if key == UP)
    review["upper"].update(
        upper_m=max(x["upper"]["upper_m"] for x in paths),
        required_m=50,
        status="upper terrain shortfall",
    )
    for k, x in review["remnants"].items():
        x["getting_there_km"] = trips[k]
    save(OUT / "review.json", review)
    print(counts)


def publish():
    review = read(OUT / "review.json")
    checks = read(OUT / "checks.json")["lots"]
    options = read(OUT / "options.json")
    native = []
    for k in read(W / "selected"):
        outcome = read(next(W.glob("survey*/native/" + k + "/outcome")))
        x = options[k]
        lots = [checks[i] for i in x["lots"]]
        status = {a["rule10"] for a in lots}
        assert gate.EXCLUDED not in status
        assert outcome["fit"] == x["fit"]
        outcome.update(
            id=k,
            classification=read(W / "classes")[x["root"]],
            rule10="operating land review" if "operating land review" in status else "unresolved",
            built_on=[a["built_on"] for a in lots],
            high_value=[a["high_value"] for a in lots],
            **{a: x[a] for a in ("lots", "getting_there_km", "coarse")},
        )
        outcome["outcome"] = outcome.get("decision", outcome["status"])
        native.append(outcome)
    save(
        DOC / "summary.json",
        dict(
            counts=read(OUT / "coverage.json")["counts"],
            native=native,
            verified=read(OUT / "verified.json"),
            **review,
            excluded=read(old.DOC / "summary.json")["excluded"],
        ),
    )
    meter()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    stages = {
        "review": [review, remnants],
        "strips": [spatial, gather, strip, parties, setup_tiles, contacts, network, pad_screen],
        "rank": [reduce_peaks, rank, detailed, alternatives, coarse, select],
        "checks": [operating, planning, travel],
        "lidar": [lidar],
        "publish": [ledger, publish],
    }
    parser.add_argument("stage", choices=[*stages, "terrain"])
    parser.add_argument("tile", nargs="?")
    args = parser.parse_args()
    configure()
    if args.stage == "terrain":
        if args.tile not in read(W / "tiles"):
            parser.error("specify one terrain tile from the jobs file")
        terrain([args.tile])
    else:
        if args.stage == "rank":
            assert all((W / "terrain" / (k + ".peaks")).exists() for k in read(W / "tiles"))
        for run in stages[args.stage]:
            run()
