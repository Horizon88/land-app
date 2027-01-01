"""WY national-forest corners using the private endpoint backup."""

import gzip, json, hashlib, math
from pathlib import Path
from collections import Counter, defaultdict
from unittest.mock import patch
import numpy as np
from snowrecon_absaroka93 import nw, u, p, v, b, c, gate, sp, sh, transform, edge, read, save

W = Path("/tmp/sr99a")
OUT = Path("data/snowrecon_us_wy99")
DOC = Path("docs/snowrecon_us/wy99")


def union():
    hashes = read(p.DOC.parent / "union90/coverage.json")["counties"]
    parts = []
    for file in sorted(Path("/tmp/sr90a").glob("56*.union")):
        g = sh.from_wkb(file.read_bytes())
        assert sp.source_hash(g) == hashes[file.stem]["private"]["sha256"]
        parts.extend(sh.get_parts(g))
    assert len(list(Path("/tmp/sr90a").glob("56*.union"))) == 23
    return sh.STRtree(parts)


def clip(tree, g):
    return sh.union_all(tree.geometries[tree.query(g, predicate="intersects")]).intersection(g)


def endpoints():
    folder = W / "lookup"
    folder.mkdir(exist_ok=True)
    b.W = W
    nw.guard = u.guard
    tree = union()
    nf = b.maps()["USFS"]
    groups = defaultdict(list)
    for row in map(json.loads, gzip.open(p.OUT / "WY-paths.jsonl.gz")):
        key = row["id"].split(".")[0]
        route = b.route(key, row["line"])
        assert route.coords[-1] == tuple(row["terminal"])
        for pt in (route.coords[0], route.coords[-1]):
            assert tree.query(sh.Point(pt), predicate="intersects").size
        groups[key].append(row)
    print("groups", len(groups), flush=True)
    for key, rows in groups.items():
        dest = folder / key
        if dest.exists():
            continue
        traces = [b.route(key, r["line"]) for r in rows]
        bounds = transform(edge.ll, sh.union_all(traces).envelope.buffer(15)).bounds
        lots = []
        while True:
            d = nw.fetch(
                folder,
                b.URL + "/query",
                dict(
                    where="1=1",
                    geometry=",".join(map(str, bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    outFields="FID,parcelnb,jurisdicti",
                    outSR=4326,
                    geometryPrecision=9,
                    orderByFields="FID",
                    resultRecordCount=1000,
                    resultOffset=len(lots),
                    f="geojson",
                ),
                30000000,
            )
            lots.extend(
                (f["properties"], sh.make_valid(sh.geometry.shape(f["geometry"])))
                for f in d["features"]
                if f["geometry"]
            )
            if not (
                d.get("exceededTransferLimit") or d.get("properties", {}).get("exceededTransferLimit")
            ):
                break
            assert len(d["features"]) > 0
        assert len({x["FID"] for x, g in lots}) == len(lots)
        index = sh.STRtree([edge.polygon(transform(edge.xy, g)) for _, g in lots])
        ledger = {}
        for r, line in zip(rows, traces):
            rec = {}
            for label, pt in [
                ("upper", sh.Point(line.coords[0])),
                ("terminal", sh.Point(line.coords[-1])),
            ]:
                hits = []
                for idx in index.query(pt):
                    attr, g = lots[idx]
                    lot = index.geometries[idx]
                    if not lot.covers(pt):
                        continue
                    gap = b.gap(nf, lot)
                    pid = b.pid(attr)
                    hits.append(dict(lot=pid, nf_gap_m=gap))
                    if pid and gap <= 5:
                        save(folder / (pid + ".lot"), lot.wkb_hex)
                rec[label] = dict(point_gap_m=b.gap(nf, pt), lots=hits)
            ledger[r["id"]] = rec
        save(dest, ledger)
        print(key, len(rows), len(list(folder.glob("*.lot"))), flush=True)


def peak(g, forest):
    from rasterio.mask import mask

    paths, tree = edge.mosaics()
    ll = transform(edge.ll, g)
    peaks = []
    for idx in tree.query(ll, predicate="intersects"):
        with edge.rio.open(paths[idx]) as ds:
            z, t = mask(ds, [ll], crop=True, filled=False, indexes=1)
            if not z.count():
                continue
            for y, x in zip(*np.where((z == z.max()).filled(False))):
                cell = transform(edge.xy, sh.box(*(t * (x, y + 1)), *(t * (x + 1, y))))
                point = sh.Point(edge.xy(*(t * (x + 0.5, y + 0.5))))
                peaks.append(
                    dict(
                        elevation_m=float(z.max()),
                        point=list(point.coords[0]),
                        cell=sh.geometry.mapping(cell),
                        nf_m=b.gap(forest, cell),
                        center_m=b.gap(forest, point),
                        tile=paths[idx].name,
                    )
                )
    if not peaks:
        return dict(reason="no private cell")
    result = min(peaks, key=lambda r: (-r["elevation_m"], r["nf_m"]))
    result["fit"] = gate.site_fit(transform(edge.ll, sh.Point(result["point"])))
    return result


def bench():
    folder = W / "benchmark"
    folder.mkdir(exist_ok=True)
    nw.guard = u.guard
    trio = edge.benchmark()
    geo = {
        k: sh.geometry.shape(r) for k, r in read(edge.ob.OUT)["benchmark_parcels"].items() if k in trio
    }
    from snowrecon_corners97 import forest as mt_forest

    forest = mt_forest()
    tile = u.CACHE / "dem/USGS_13_n46w111.tif"
    with edge.rio.open(tile) as src:
        with patch.object(edge, "mosaics", lambda: ([tile], sh.STRtree([sh.box(*src.bounds)]))):
            result = {k: peak(transform(edge.xy, g), forest) for k, g in geo.items()}
    print({k: r.get("nf_m") for k, r in result.items()})
    save(W / "benchmark.json", result)


def fetch_attrs(folder, keys):
    b.W = W
    nw.guard = u.guard
    records = defaultdict(list)
    for i in range(0, len(keys), 30):
        d = nw.fetch(
            folder,
            b.URL + "/query",
            dict(
                where="parcelnb IN (" + ",".join("'" + k + "'" for k in keys[i : i + 30]) + ")",
                outFields=b.FIELDS,
                returnGeometry="false",
                f="json",
            ),
        )
        assert not d.get("exceededTransferLimit")
        for f in d["features"]:
            attr = f["attributes"]
            records[b.pid(attr)].append(attr)
    return records


def prepare():
    from snowrecon_dd_west import classify

    folder = W / "lookup"
    keys = sorted(f.stem for f in folder.glob("*.lot"))
    records = fetch_attrs(folder, keys)
    trees = union()
    jobs = {}
    rows = {}
    blocked = {r["id"]: r for r in read(p.DOC / "summary.json")["excluded"]}
    groups = {}
    for k in keys:
        lot = sh.from_wkb(read(folder / (k + ".lot")))
        names = {b.identity(a)[0] for a in records[k]}
        match = next(iter(names)) if len(names) == 1 else ()
        r = rows[k] = dict(
            classification=classify(" ".join(match)) if match else "unknown",
            block=groups.setdefault(match, len(groups) + 1) if match else None,
            records=len(records[k]),
            lot_m2=lot.area,
        )
        if k in blocked:
            r.update(reason=gate.EXCLUDED)
            continue
        if any(b.PUBLIC.search(z) for z in match):
            r.update(reason="public or tribal")
            continue
        if len(records[k]) > 1:
            parts = b.get(folder, where=f"parcelnb='{k}'", fields="FID,parcelnb,jurisdicti")
            if not match or len(parts) != len(records[k]):
                r.update(reason="ambiguous parcel key")
                continue
            lot = sh.union_all([edge.polygon(transform(edge.xy, g)) for _, g in parts])
            save(folder / (k + ".lot"), lot.wkb_hex)
            r["lot_m2"] = lot.area
        if not match:
            r.update(reason="ownership_unverified")
            continue
        g = edge.polygon(clip(trees, lot))
        r.update(private_m2=g.area)
        if g.is_empty or not g.area:
            r.update(reason="outside private union")
            continue
        save(folder / (k + ".private"), g.wkb_hex)
        area = transform(edge.ll, g.envelope.buffer(100))
        jobs[k] = dict(tiles=list(edge.terrain_files(area)), boxes=area.bounds)
        print(k, round(g.area), round(area.area, 4), r["classification"], r["block"], flush=True)
    save(W / "jobs", jobs)
    save(W / "rows", rows)
    print(len(rows), len(jobs), Counter(r.get("reason") for r in rows.values()))


def acquire(keys, label):
    import requests, threading

    v.W = W
    log = W / (label + ".log")
    used = sum(json.loads(x)["bytes"] for x in log.read_text().splitlines()) if log.exists() else 0
    get = requests.get
    lock = threading.Lock()

    def limited(url, **kwargs):
        nonlocal used
        i, j = map(int, kwargs["headers"]["Range"][6:].split("-"))
        with lock:
            used += j - i + 1
            assert used <= 2**30
            assert u.guard() >= 6 * 2**30 + 32 * 2**20
        return get(url, **kwargs)

    with patch.object(v, "guard", u.guard), patch.object(requests, "get", limited):
        v.acquire(keys, label)


def heights():
    jobs = read(W / "jobs")
    rows = read(W / "rows")
    acquire(jobs, "native_grid")
    paths = [
        next(
            f
            for folder in (u.CACHE / "dem", v.a.W / "dem", W / "native_grid")
            if (f := folder / ("USGS_13_" + tile + ".tif")).exists()
        )
        for tile in sorted({t for r in jobs.values() for t in r["tiles"]})
    ]
    bounds = []
    for path in paths:
        with edge.rio.open(path) as src:
            bounds.append(sh.box(*src.bounds))
    nf = b.maps()["USFS"]
    with patch.object(edge, "mosaics", lambda: (paths, sh.STRtree(bounds))):
        for k in jobs:
            g = sh.from_wkb(read(W / "lookup" / (k + ".private")))
            h = peak(g, nf)
            rows[k].update(h)
            print(k, h.get("nf_m"), h.get("fit", {}).get("n"), flush=True)
    save(W / "high", rows)


def land():
    from snowrecon_inholdings70 import m
    from snowrecon_dd_west import classify

    w = W / "details"
    w.mkdir(exist_ok=True)
    nw.guard = u.guard
    b.W = W
    rows = read(W / "high")
    pad = b.maps()["public"]
    roots = [k for k, r in rows.items() if r.get("nf_m", 1e6) <= 5]
    records = fetch_attrs(w, roots)
    owners = {k: b.identity(records[k][0])[0] for k in roots}
    index = union()

    def inspect(k, g):
        file = w / (k + ".check")
        if file.exists():
            return read(file)
        parts = v.agency(w, transform(edge.ll, g.buffer(100).envelope).bounds, k)
        sm = sh.union_all([transform(edge.xy, h) for name, h in parts])
        nf = sh.union_all([transform(edge.xy, h) for name, h in parts if name == "USFS"])
        stats = {}
        for name, layer in [("pad", clip(pad, g.buffer(15).envelope)), ("sma", sm)]:
            cut = g.intersection(layer)
            stats[name] = dict(**c.depth(g, layer), width_m=m.width(cut) if cut.area else 0)
        private = edge.polygon(clip(index, g))
        save(w / (k + ".private"), private.wkb_hex)
        high = rows.get(k, {}).get("point")
        r = dict(
            layers=stats,
            private_m2=private.area,
            sma_nf_m=(
                sh.geometry.shape(rows[k]["cell"]).distance(nf) if high and not nf.is_empty else None
            ),
            whole=gate.site_fit(transform(edge.ll, private)) if private.area else None,
        )
        save(file, r)
        return r

    def neighbors(k, g, owner):
        points = defaultdict(list)
        bounds = transform(edge.ll, g.buffer(8).envelope).bounds
        lots = b.get(w, bounds=bounds)
        for attr, h in lots:
            pid = b.pid(attr)
            if pid == k:
                continue
            q = edge.polygon(transform(edge.xy, h))
            if g.distance(q) > 5:
                continue
            token = b.identity(attr)[0]
            points[pid].append((attr, q, token))
        links = []
        more = {}
        for pid, items in points.items():
            q = sh.union_all([x[1] for x in items])
            distance = g.distance(q)
            shared = g.boundary.intersection(q.boundary).length
            same = bool(owner and all(x[2] == owner for x in items))
            if same and pid and shared > 0:
                full = b.get(w, where=f"parcelnb='{pid}'")
                same = bool(full and all(b.identity(attr)[0] == owner for attr, h in full))
                if same:
                    more[pid] = sh.union_all([edge.polygon(transform(edge.xy, h)) for attr, h in full])
            links.append(dict(lot=pid, edge_m=shared, gap_m=distance, same=same))
        return links, more

    for root in roots:
        dest = w / (root + ".ring")
        if dest.exists():
            continue
        g = sh.from_wkb(read(W / "lookup" / (root + ".lot")))
        rootinfo = inspect(root, g)
        print(root, rootinfo, flush=True)
        queue = {root: g}
        adj = {}
        checks = {}
        for level in range(5):
            for k, lot in list(queue.items()):
                if k in adj:
                    continue
                checks[k] = inspect(k, lot)
                links, more = neighbors(k, lot, owners[root])
                adj[k] = links
                if level < 4:
                    queue.update(more)
            if len(queue) == len(adj):
                break
        save(dest, dict(contacts=adj, checks=checks))
        print("ring", root, len(adj), len(adj[root]), flush=True)


def cleanup(label):
    import shutil

    folder = W / label
    assert folder.parent == W and not folder.is_symlink()
    result = dict(
        before=u.guard(),
        allocated=sum(x.stat().st_blocks * 512 for x in folder.iterdir() if not x.is_symlink()),
    )
    shutil.rmtree(folder)
    save(W / (label + ".clean"), dict(result, after=u.guard(), deleted=not folder.exists()))


def layout_jobs():
    jobs = {}
    eligible = []
    for k, r in read(W / "high").items():
        if r.get("nf_m", math.inf) > 5 or r["fit"]["n"] < 5:
            continue
        d = read(W / "details" / (k + ".ring"))
        area = sh.union_all(
            [sh.from_wkb(read(W / "details" / (pid + ".private"))) for pid in d["checks"]]
        ).area
        floor = r["fit"]["floor_m"]
        priority = area * (r["elevation_m"] - floor) if floor is not None else -math.inf
        eligible.append((priority, k, r, d))
    for _, k, r, d in sorted(eligible, reverse=True)[:30]:
        graph = {
            i: {a["lot"] for a in items if a["same"] and a["edge_m"] > 0 and a["lot"] in d["checks"]}
            for i, items in d["contacts"].items()
        }
        for ids in gate.same_owner(graph, {i: r["block"] for i in graph}, [k]):
            g = sh.union_all([sh.from_wkb(read(W / "details" / (pid + ".private"))) for pid in ids])
            ll = transform(edge.ll, sp.upper_extent(g).envelope.buffer(100))
            jobs["+".join(ids)] = dict(root=k, tiles=list(edge.terrain_files(ll)), boxes=ll.bounds)
    save(W / "stage2", jobs)
    save(W / "jobs", jobs)
    acquire(jobs, "layout_grid")


def scan():
    import rasterio as rio
    from rasterio.warp import reproject, Resampling

    p.W = W
    layouts = {}
    road_cache = {}
    for keys, job in read(W / "stage2").items():
        root = job["root"]
        ids = keys.split("+")
        d = read(W / "details" / (root + ".ring"))
        g = sh.union_all([sh.from_wkb(read(W / "details" / (pid + ".private"))) for pid in ids])
        ll = transform(edge.ll, g)
        fit = gate.site_fit(ll)
        x, y, X, Y = [
            fn(v / 10) * 10
            for fn, v in zip([math.floor, math.floor, math.ceil, math.ceil], sp.upper_extent(g).bounds)
        ]
        z = np.full(((Y - y) // 10, (X - x) // 10), np.nan, "float32")
        t = rio.transform.from_origin(x, Y, 10, 10)
        for tile in job["tiles"]:
            file = next(
                f
                for folder in (u.CACHE / "dem", v.a.W / "dem", W / "layout_grid")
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
        digest = sp.source_hash(g)
        kept = []
        best = None
        for path in sp.paths(z, t, private=g, source_sha256=digest):
            coarse = gate.shortlist(path["drop_m"], p.cal)
            line = sh.LineString(gate.rt.coords(t, np.array(path["cells"]), z.shape))
            assert g.covers(line)
            if best is None:
                best = dict(drop_m=path["drop_m"], **coarse)
            if not coarse["keep"]:
                break
            upper = gate.upper(z, t, path["cells"][0], fit["floor_m"], provisional=True)
            kept.append(
                dict(
                    drop_m=path["drop_m"],
                    upper=upper,
                    rank_m=coarse["rank_m"],
                    line=sh.geometry.mapping(line),
                )
            )
        if root not in road_cache:
            extent = sh.union_all(
                [sh.from_wkb(read(W / "details" / (pid + ".private"))) for pid in d["checks"]]
            )
            road_cache[root] = p.road_lines(transform(edge.ll, extent))
        roads = road_cache[root]
        gap = nw.a.route.project(nw.n.row(keys, ll))[1].distance(roads) if roads is not None else None
        if gap is None and keys == "06540746000001":
            road()
            gap = read(W / "park-road")
        large = any(
            max(v["width_m"], v["depth_m"]) > 5
            for pid in ids
            for v in d["checks"][pid]["layers"].values()
        )
        sm = d["checks"][root]["sma_nf_m"]
        holds = []
        if large:
            holds.append("boundary review")
        if sm is None or sm > 5:
            holds.append("forest edge unresolved")
        if fit["status"] != "qualified":
            holds.append(fit["status"])
        if not kept:
            holds.append("below S2-P return threshold")
        elif not any(row["upper"]["keep"] for row in kept):
            holds.append("S3 upper test")
        layouts[keys] = dict(
            root=root,
            lots=ids,
            source_sha256=digest,
            fit=fit,
            road_m=gap,
            best=best,
            paths=kept,
            holds=holds,
        )
        print(keys, holds, best, len(kept), gap, flush=True)
    save(W / "layouts", layouts)


def checks():
    from snowrecon_inholdings70 import n
    from snowrecon_carbon86 import MS
    import snowrecon_rank66 as ski
    import snowrecon_us72 as cats
    import io, csv, requests

    ids = sorted(f.stem for f in (W / "details").glob("*.check"))
    lots = {i: sh.from_wkb(read(W / "details" / (i + ".private"))) for i in ids}
    sites = {
        key: transform(edge.ll, sh.union_all([lots[k] for k in key.split("+")]))
        for key in read(W / "stage2")
    }
    for i, g in lots.items():
        sites.setdefault(i, transform(edge.ll, g))
    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in sites.items()]
    access = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    save(W / "trips", {i: n.travel(access, i) for i in sites})
    print("travel", len(sites), flush=True)
    w = W / "ops"
    w.mkdir(exist_ok=True)
    nw.guard = u.guard
    records = fetch_attrs(w, ids)
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    areas = {}
    for f in read(path)["features"]:
        attr = f["properties"]
        name = attr.get("name") or ""
        if name.startswith(
            (
                "Meadowlark",
                "Antelope Butte",
                "Snowy Range",
                "White Pine",
                "Sleeping Giant",
                "Snow King Mountain",
                "Jackson Hole Mountain",
                "Grand Targhee Resort",
                "Hogadon",
            )
        ):
            g = sh.geometry.shape(f["geometry"])
            if -112 < g.centroid.x < -104 and 41 < g.centroid.y < 45:
                areas[name] = attr["status"]
    print(areas, flush=True)
    ski.W = W / "ski"
    ski.config()
    ski.footprints({i: transform(edge.ll, g) for i, g in lots.items()})
    url = cats.ut.IRS.replace("_ut.", "_wy.")
    before = u.guard()
    res = requests.get(url, timeout=60)
    with (w / "log").open("a") as log:
        print(json.dumps(dict(before=before, bytes=len(res.content), url=url)), file=log)
    res.raise_for_status()
    irs = cats.exempt_index(csv.DictReader(io.StringIO(res.content.decode("latin1"))), cats.operating())
    operating(ids)
    ops = read(W / "affiliation.json")
    flags = {}
    for i, g in lots.items():
        attrs = records[i]
        token, unit = b.identity(attrs[0])
        assert all(b.identity(a)[0] == token for a in attrs)
        same = ops["comparisons"][i]["match"]
        exempt = next((k for k, index in irs.items() if cats.matches(index, token, unit)), None)
        terrain = read(ski.h.folder(i) / "footprint")
        status = gate.land_status(
            inside=terrain["inside"] or terrain["distance_m"] <= 5,
            affiliated=same,
            near=terrain["distance_m"] <= 20000,
            irs_category=exempt,
        )
        values = [a["actualvalu"] for a in attrs if a.get("actualvalu") is not None]
        h = transform(edge.ll, g)
        try:
            buildings = [x for _, x in nw.query(w, MS, "OBJECTID", bounds=h.bounds) if x.intersects(h)]
            built = bool(buildings) or None
        except (ValueError, RuntimeError, requests.RequestException):
            built = None
        flags[i] = dict(
            terrain=terrain,
            irs=exempt,
            high_value=max(values) >= 1e6 if values else None,
            built_on=built,
            rule10=status,
            zoning="unknown",
            subdivision="unknown",
        )
        print(i, status, flush=True)
    save(
        OUT / "checks.json",
        dict(
            areas=areas,
            irs_sha256=hashlib.sha256(res.content).hexdigest(),
            ski_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            lots=flags,
            affiliation=ops,
        ),
    )


def sources():
    w = W / "planning"
    w.mkdir(exist_ok=True)
    nw.guard = u.guard
    for place in ["Teton", "Lincoln", "Albany", "Carbon", "Park"]:
        for term in ["zoning", "subdivisions"]:
            path = w / (place + term)
            if path.exists():
                continue
            d = nw.fetch(
                w,
                "https://www.arcgis.com/sharing/rest/search",
                dict(q=f'"{place} County" Wyoming {term} type:"Feature Service"', num=100, f="json"),
            )
            rows = [
                dict(title=r["title"], url=r.get("url"))
                for r in d["results"]
                if term[:4] in r["title"].lower()
            ]
            print(place, term, len(rows), rows[:3], flush=True)
            save(path, rows)


def planning():
    w = W / "planning"
    nw.guard = u.guard
    out = {}
    for path in sorted(w.glob("*")):
        if path.name == "log":
            continue
        out[path.name] = []
        for service in read(path):
            url = service["url"]
            meta = nw.fetch(w, url, dict(f="json"))
            print(path.name, meta["layers"], flush=True)
            for layer in meta["layers"]:
                src = url + "/" + str(layer["id"])
                d = nw.fetch(w, src, dict(f="json"))
                print([f["name"] for f in d["fields"]], d["extent"], flush=True)
                out[path.name].append(src)
    save(W / "zones", out)


def road():
    k = "06540746000001"
    g = transform(edge.ll, sh.from_wkb(read(W / "details" / (k + ".private"))))
    import fiona

    fwd = nw.n.w.projector(g.centroid.x)[0]
    with fiona.open("zip://" + str(W / "roads/tl_2025_56029_roads.zip")) as src:
        lines = [
            transform(fwd, sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
        ]
    gap = nw.a.route.project(nw.n.row(k, g))[1].distance(sh.union_all(lines))
    print(gap)
    save(W / "park-road", gap)


def zoning():
    w = W / "planning"
    nw.guard = u.guard
    zones = read(W / "zones")
    results = {}
    for key, lot, field in [
        ("Carbonzoning", "13831430001100", "ZONE"),
        ("Lincolnzoning", "30182140001800", "ZONE_"),
        ("Lincolnsubdivisions", "30182140001800", "FID"),
    ]:
        g = transform(edge.ll, sh.from_wkb(read(W / "lookup" / (lot + ".lot"))))
        hits = [
            attr[field]
            for attr, poly in nw.query(w, zones[key][0], field, bounds=g.bounds)
            if poly.intersection(g).area > 0
        ]
        results[key] = dict(
            lot=lot,
            intersections=len(hits),
            codes=sorted(set(filter(None, hits))) if field != "FID" else [],
        )
    print(results)
    save(OUT / "planning.json", dict(sources=zones, results=results))


def teton_layers():
    nw.guard = u.guard
    w = W / "planning"
    lots = {
        path.stem: transform(edge.ll, sh.from_wkb(read(path)))
        for path in (W / "details").glob("4*.private")
    }
    out = read(OUT / "planning.json")
    for name, tag, field in [
        ("town", "WY_Teton_Zoning_view/FeatureServer/1", "zoning"),
        ("zoning", "WY_Teton_Zoning_view/FeatureServer/3", "zoning"),
        ("subdivisions", "Teton_County_WY_Subdivisions_view/FeatureServer/0", "FID"),
    ]:
        url = "https://services9.arcgis.com/6ukHJ1QHS9lvQoRO/arcgis/rest/services/" + tag
        rows = list(nw.query(w, url, field, bounds=sh.union_all(list(lots.values())).bounds))
        key = "Teton" + name
        out["sources"][key] = [url]
        out["results"][key] = {}
        for k, g in lots.items():
            hits = [a[field] for a, h in rows if h.intersection(g).area > 0]
            out["results"][key][k] = dict(
                intersections=len(hits), codes=sorted(set(filter(None, hits))) if field != "FID" else []
            )
        print(key, len(rows), Counter(r["intersections"] for r in out["results"][key].values()))
    save(OUT / "planning.json", out)


def operating_lots(w, bounds):
    offset = 0
    while True:
        d = nw.fetch(
            w,
            b.URL + "/query",
            dict(
                where="1=1",
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                outFields=b.FIELDS,
                outSR=4326,
                geometryPrecision=9,
                orderByFields="FID",
                resultRecordCount=500,
                resultOffset=offset,
                f="geojson",
            ),
            30000000,
        )
        for x in d["features"]:
            if x["geometry"]:
                yield x["properties"], sh.make_valid(sh.geometry.shape(x["geometry"]))
        if not (d.get("exceededTransferLimit") or d.get("properties", {}).get("exceededTransferLimit")):
            break
        assert d["features"]
        offset += len(d["features"])


def operating(ids):
    """Apply #623 comparisons to all reviewed lots, including holds."""
    import snowrecon_carbon86 as carbon
    from snowrecon_carbon86 import footprints

    w = W / "ops"
    subjects = {}
    with patch.object(b, "W", W), patch.object(b.nw, "guard", u.guard):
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
                for a, p in operating_lots(w, g.buffer(0.0001).bounds):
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
        save(W / "affiliation.json", dict(areas=results, comparisons=outcomes, official_clearance=False))


def remaining_travel():
    from snowrecon_inholdings70 import n

    w = W / "lookup"
    nw.guard = u.guard
    b.W = W
    trips = read(W / "trips")
    earlier = {x["id"] for x in read(p.DOC / "summary.json")["excluded"] if x["id"].isdigit()}
    sites = {
        f.stem: transform(edge.ll, sh.from_wkb(read(f))) for f in w.glob("*.lot") if f.stem not in trips
    }
    missing = sorted(earlier - set(sites) - set(trips))
    groups = defaultdict(list)
    if missing:
        for a, g in b.get(
            w,
            where="parcelnb IN (" + ",".join("'" + k + "'" for k in missing) + ")",
            fields="FID,parcelnb,jurisdicti",
        ):
            groups[b.pid(a)].append(g)
    for k, geos in groups.items():
        sites[k] = sh.union_all(geos)
    print("missing geographies", set(missing) - set(sites))
    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in sites.items()]
    if items:
        access = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
        trips.update({i: n.travel(access, i) for i in sites})
    save(W / "trips", trips)


def references():
    refs, measured = p.archived()
    for r in read(p.OUT / "WY-terrain.json").values():
        for k in r["lots"]:
            refs[k].add(638)
            if "measurement" in r:
                measured.add(k)
    refs["16490302813000"].add(647)
    return {
        k: dict(prs=sorted(v), native=k in measured)
        for k, v in sorted(refs.items())
        if k.isdigit() and len(k) == 14
    }


def meter():
    disk = {}
    for f in sorted([*W.rglob("log"), *W.glob("*.log")]):
        items = list(map(json.loads, f.read_text().splitlines()))
        disk[str(f.relative_to(W))] = dict(
            requests=len(items),
            bytes=sum(x["bytes"] for x in items),
            minimum_before=min(x["before"] for x in items),
        )
    assert sum(x["bytes"] for x in disk.values()) <= 2**30
    assert min(x["minimum_before"] for x in disk.values()) >= 6 * 2**30
    save(OUT / "disk.json", dict(log=disk, cleanup={f.stem: read(f) for f in W.glob("*.clean")}))


def publish():
    rows = read(W / "high")
    checks = read(OUT / "checks.json")["lots"]
    zones = read(OUT / "planning.json")["results"]
    for pid, check in checks.items():
        for label, layers in [
            ("zoning", ["Tetontown", "Tetonzoning", "Carbonzoning", "Lincolnzoning"]),
            ("subdivision", ["Tetonsubdivisions", "Lincolnsubdivisions"]),
        ]:
            evidence = {k: zones[k] if zones[k].get("lot") == pid else zones[k].get(pid) for k in layers}
            check[label] = {k: v for k, v in evidence.items() if v} or "unknown"
    trips = read(W / "trips")
    rings = {f.stem: read(f) for f in sorted((W / "details").glob("*.ring"))}
    save(OUT / "rings.json", rings)
    save(
        OUT / "unions.json",
        {
            k: r["private"]["sha256"]
            for k, r in read(p.DOC.parent / "union90/coverage.json")["counties"].items()
            if k.startswith("56")
        },
    )
    save(
        OUT / "endpoints.json",
        {key: r for f in sorted((W / "lookup").glob("-*")) for key, r in read(f).items()},
    )
    refs = references()
    save(OUT / "prior.json", refs)
    layouts = read(W / "layouts")
    assert set(layouts) == set(read(W / "stage2"))
    save(OUT / "benchmark.json", read(W / "benchmark.json"))
    for k, x in layouts.items():
        assert x["holds"] and x["road_m"] is not None
        x["getting_there_km"] = trips[k]
        x["s3"] = sum(t["upper"]["keep"] for t in x["paths"])
        x["s2p"] = len(x["paths"])
        x["triage_only"] = True
        x["rule10"] = {i: checks[i]["rule10"] for i in x["lots"]}
        assert not any(refs.get(i, {}).get("native") for i in x["lots"])
    with gzip.GzipFile(str(OUT / "paths.jsonl.gz"), "wb", mtime=0) as stream:
        for k, x in layouts.items():
            stream.write((json.dumps([k, x.pop("paths")], separators=(",", ":")) + "\n").encode())
    save(OUT / "layouts.json", layouts)
    cards = []
    for k, r in rows.items():
        r["getting_there_km"] = trips[k]
        if k not in rings:
            r.setdefault("reason", "highest cell beyond 5 m")
            continue
        ring = rings[k]
        area = sh.union_all(
            [sh.from_wkb(read(W / "details" / (i + ".private"))) for i in ring["checks"]]
        ).area
        floor = r["fit"]["floor_m"]
        options = [(key, x) for key, x in layouts.items() if x["root"] == k]
        options.sort(
            key=lambda item: (
                len(item[1]["lots"]) > 3,
                not item[1]["s3"],
                -(item[1]["best"] or {}).get("rank_m", 0),
                len(item[1]["lots"]),
                item[1]["road_m"],
            )
        )
        info = ring["checks"][k]
        assert info["sma_nf_m"] <= 5 and r["nf_m"] <= 5
        card = dict(
            id=k,
            block=r["block"],
            classification=r["classification"],
            elevation_m=r["elevation_m"],
            nf_m=r["nf_m"],
            center_m=r["center_m"],
            sma_nf_m=info["sma_nf_m"],
            layers=info["layers"],
            fit=r["fit"],
            area_m2=area,
            lot_count=len(ring["checks"]),
            priority=area * (r["elevation_m"] - floor) if floor is not None else None,
            getting_there_km=trips[k],
            land=checks[k],
            layouts=len(options),
            s2p=sum(bool(x["s2p"]) for _, x in options),
            s3=sum(bool(x["s3"]) for _, x in options),
            status="floor_triage" if not options else "review only",
        )
        if options:
            key, x = options[0]
            card["example"] = dict(
                id=key, **{a: x[a] for a in ["fit", "best", "holds", "road_m", "getting_there_km"]}
            )
        cards.append(card)
    cards.sort(key=lambda x: (x["priority"] is None, -(x["priority"] or 0), -x["fit"]["n"], x["id"]))
    save(OUT / "corners.json", rows)
    excluded = [x for x in read(p.DOC / "summary.json")["excluded"] if x["id"].isdigit()]
    for r in excluded:
        r["getting_there_km"] = trips.get(r["id"])
    assert all(x["rule10"] != gate.EXCLUDED for x in checks.values())
    counts = dict(
        layouts=len(layouts),
        s2p=sum(bool(x["s2p"]) for x in layouts.values()),
        s3=sum(bool(x["s3"]) for x in layouts.values()),
        boundary=sum("boundary review" in x["holds"] for x in layouts.values()),
        near=sum("floor_near_miss" in x["holds"] for x in layouts.values()),
        lidar=0,
    )
    print(counts, len(refs), len(excluded), Counter(x["rule10"] for x in checks.values()))
    save(DOC / "summary.json", dict(counts=counts, blocks=cards, excluded=excluded))
    meter()


if __name__ == "__main__":
    for d in [W, OUT, DOC]:
        d.mkdir(exist_ok=True, parents=True)
    bench()
    endpoints()
    prepare()
    heights()
    cleanup("native_grid")
    land()
    layout_jobs()
    scan()
    cleanup("layout_grid")
    checks()
    remaining_travel()
    sources()
    planning()
    zoning()
    teton_layers()
    publish()
