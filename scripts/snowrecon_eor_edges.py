"""Eastern Oregon edge inventory. Persist public geometry, identifiers and derived flags only."""

import json, gzip, os, math, hashlib, re
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import numpy as np
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
from pyogrio.raw import read as ogr
import snowrecon_eor_mask as mask
from snowrecon_eor_mask import ROOT, OUT, CACHE, project, inverse
import snowrecon_rank_nw as nw
from snowrecon_rank_nw import save, read
import snowrecon_east_or as east
import snowrecon_fs_edge_corners as fs

W = Path(os.environ.get("EOR_WORK", "/tmp/sr70"))
NAMES = dict(zip(mask.COUNTIES, ["Wallowa", "Baker", "Union", "Grant", "Umatilla", "Harney"]))
SRC = dict(
    east.SOURCES,
    Umatilla=(
        "https://services3.arcgis.com/tNPgIZWOB0Efvm0g/arcgis/rest/services/Tax_Lots/FeatureServer/0",
        "FID",
        "map_tax",
    ),
)


def masks():
    return {
        x["properties"]["county"]: transform(project, sh.geometry.shape(x["geometry"]))
        for x in read(OUT / "mask.geojson")["features"]
    }


def prep():
    data = masks()
    assert data
    W.mkdir(parents=True, exist_ok=True)
    nw.W = W
    meta, _, wk, attrs = ogr(
        f"/vsizip/{CACHE}/us/wa-west/OR.zip/PADUS4_0_StateOR.gdb",
        layer="PADUS4_0Fee_State_OR",
        columns=["Own_Type", "Mang_Name"],
    )
    col = dict(zip(meta["fields"], attrs))
    idx = col["Own_Type"] != "PVT"
    geos = sh.from_wkb(wk[idx])
    tags = col["Mang_Name"][idx]
    toUTM = Transformer.from_crs(5070, 32611, always_xy=True).transform
    region = transform(
        Transformer.from_crs(32611, 5070, always_xy=True).transform,
        sh.union_all(list(data.values())).envelope.buffer(10000),
    )
    sel = sh.STRtree(geos).query(region)
    geos = sh.make_valid(sh.transform(geos[sel], lambda xy: np.column_stack(toUTM(*xy.T))))
    tags = tags[sel]
    print(len(geos), Counter(tags).most_common(10))
    save(W / "fee", [(str(k), p.wkb_hex) for k, p in zip(tags, geos)])
    for code, p in data.items():
        edge = sh.union_all(
            [g for g, k in zip(geos, tags) if k in ("USFS", "BLM") and sh.intersects(g, p)]
        ).boundary.intersection(p)
        path = W / (code + ".edge")
        path.write_bytes(edge.wkb)
        print(code, edge.length)


def call(code, **params):
    url = SRC[NAMES[code]][0]
    nw.W = W
    return nw.fetch(W, url + "/query", dict(f="json", **params), 30000000)


def ids(code):
    edge = sh.from_wkb((W / (code + ".edge")).read_bytes())
    batches = list(fs.batches(edge.simplify(30), 52))
    if code == "41061":
        poly = sh.union_all(
            [
                sh.box(i - 1000, j - 1000, i + 1000, j + 1000)
                for i, j in nodes()
                if edge.intersects(sh.box(i - 1000, j - 1000, i + 1000, j + 1000))
            ]
        )
        batches = [p for p in sh.get_parts(poly) if p.area]
        batches = [part for p in batches for part in pieces(p)]

    def get(item):
        j, paths = item
        dest = W / (f"{code}.box{j}.ids" if code == "41061" else f"{code}.s{j}.ids")
        if dest.exists():
            return read(dest)

        if code == "41061":
            rings = [np.rint(r.coords).astype(int).tolist() for r in [paths.exterior, *paths.interiors]]
            result = call(
                code,
                geometry=json.dumps(
                    dict(rings=rings, spatialReference=dict(wkid=32611)), separators=(",", ":")
                ),
                geometryType="esriGeometryPolygon",
                inSR=32611,
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            )
        else:
            lines = [np.rint(p).astype(int).tolist() for p in paths]
            result = call(
                code,
                geometry=json.dumps(
                    dict(paths=lines, spatialReference=dict(wkid=32611)), separators=(",", ":")
                ),
                geometryType="esriGeometryPolyline",
                inSR=32611,
                distance=40,
                units="esriSRUnit_Meter",
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            )
        data = result["objectIds"] or []
        save(dest, data)
        return data

    with ThreadPoolExecutor(4) as pool:
        rows = sorted({i for page in pool.map(get, enumerate(batches)) for i in page})
    print(code, "edge query", len(rows))
    save(W / (code + ".ids"), rows)


def lots(code):
    county = NAMES[code]
    url, oid, fields = SRC[county]
    ids = read(W / (code + ".ids"))

    def get(j):
        path = W / f"{code}.page{j}"
        if path.exists():
            return read(path)
        keys = ids[j : j + 100]
        d = nw.fetch(
            W,
            url + "/query",
            dict(
                f="geojson",
                outSR=4326,
                objectIds=",".join(map(str, keys)),
                outFields=",".join(dict.fromkeys([oid, *fields.split(",")])),
                geometryPrecision=9,
            ),
            30000000,
        )
        rows = []
        for r in d["features"]:
            a = r["properties"]
            k = str(a[fields.split(",")[0]] or "").strip()
            if county == "Wallowa":
                k += "-" + str(a["Taxlot"])
            assert re.fullmatch("[a-zA-Z0-9_. -]*", k)
            rows.append([a[oid], k, a.get("ORTaxlot"), r["geometry"]])
        assert sorted(r[0] for r in rows) == keys
        save(path, rows)
        return rows

    with ThreadPoolExecutor(3) as pool:
        rows = [x for page in pool.map(get, range(0, len(ids), 100)) for x in page]
    save(W / (code + ".lots"), rows)
    print(code, len(rows))


def nodes():
    import csv

    with (OUT / "nodes.csv").open() as stream:
        return [(int(x["easting"]), int(x["northing"])) for x in csv.DictReader(stream) if x["floor_m"]]


def pieces(p):
    p = p.simplify(0)
    if sh.get_num_coordinates(p) < 50:
        yield sh.geometry.polygon.orient(p, sign=-1)
        return
    x, y, X, Y = p.bounds
    if X - x > Y - y:
        a = sh.box(x, y, (x + X) / 2, Y)
    else:
        a = sh.box(x, y, X, (y + Y) / 2)
    for q in [p.intersection(a), p.difference(a)]:
        for part in sh.get_parts(q):
            if part.area:
                yield from pieces(part)


def prior(code):
    hits = defaultdict(set)
    doc = ROOT / "docs/snowrecon_us"
    for tab in [
        "east-or",
        "pnw-sweep",
        "or-gaps",
        "pnw-assemblies",
        "pnw-recovery",
        "orwa-assemblies-2",
        "orwa-assemblies-3",
    ]:
        path = doc / tab / "index.json"
        for r in read(path)["rows"]:
            if r.get("county") != NAMES[code] and code not in r.get("snowrecon_id", ""):
                continue
            for k in str(r.get("parcel", "")).split("+"):
                hits[k.strip()].add(tab)
    for number in [59, 61, 63, 64, 66, 68]:
        path = f"data/snowrecon_us_rank{number}/ranking.json"
        data = read(ROOT / path)
        for r in data["sites"]:
            if r["id"].startswith("EOR-" + code + "-"):
                for k in r["lots"]:
                    hits[k].add(f"rank{number}")
    for d in json.load(gzip.open(doc / "fs-edge/or.ledger.json.gz")):
        if d["fit"]["county"] == NAMES[code]:
            for r in d["parcels"]:
                if r["pid"]:
                    hits[r["pid"]].add("fs-edge/or")
    for d in json.load(gzip.open(doc / "owner-blocks/west/or/ledger.json.gz"))["clusters"]:
        if d["county"] == NAMES[code]:
            for k in d["lots"]:
                hits[k].add("owner-blocks/west/or")
    for key in read(ROOT / "data/snowrecon_us_lidar_claims.json"):
        for k in key.split("+"):
            hits[k].add("lidar_claims")
    return hits


@lru_cache(None)
def trees():
    import fiona

    rows = read(W / "fee")
    geos = [sh.from_wkb(g) for k, g in rows]
    edges = [p for p, (k, g) in zip(geos, rows) if k in ("USFS", "BLM")]
    with fiona.open("zip://" + str(CACHE / "us/tl_2025_us_aiannh.zip")) as src:
        tribe = [
            transform(project, sh.geometry.shape(x.geometry))
            for x in src.filter(bbox=sh.union_all(list(masks().values())).bounds)
        ]
    return [sh.STRtree(sh.get_parts(g)) for g in [geos, edges, tribe]]


def screen(code):
    from snowrecon_rank59 import fit

    p = masks()[code]
    fee, edge, tribe = trees()
    seen = prior(code)
    rows = read(W / (code + ".lots"))
    out = []
    eligible = {}
    counts = Counter(k for _, k, _, _ in rows)
    for oid, k, other, geo in rows:
        r = dict(oid=oid, lot=k)
        out.append(r)
        if (k and seen.get(k)) or (other and seen.get(other)):
            r.update(status="cited", sources=sorted(seen[k] | (seen[other] if other else set())))
            continue
        if not geo or not k or counts[k] > 1:
            r.update(status="ambiguous", records=counts[k])
            continue
        g = sh.make_valid(transform(project, sh.geometry.shape(geo)))
        if not g.area:
            r.update(status="no_area")
            continue
        if not p.covers(g):
            r.update(status="mask_edge", outside_m2=g.difference(p).area)
            continue
        r["gap_m"] = g.distance(edge.geometries[edge.nearest(g)])
        if r["gap_m"] > 5:
            r.update(status="off_edge")
            continue
        if len(tribe.query(g, predicate="intersects")):
            r.update(status="tribal")
            continue
        pieces = fee.geometries[fee.query(g, predicate="intersects")]
        shared = sh.union_all(sh.intersection(pieces, g))
        r["public_m2"] = shared.area
        if shared.area:
            if shared.area >= g.area * 0.999999:
                r.update(status="public", fraction=shared.area / g.area)
                continue
            if shared.intersects(g.buffer(-5.000001)):
                r.update(status="boundary_review", fraction=shared.area / g.area)
                continue
            info = fs.ob.overlap(g, shared)
            r["depth_m"] = info["max_depth_m"]
            if info["max_depth_m"] > 5:
                r.update(status="boundary_review")
                continue
        xy = sh.geometry.shape(geo).centroid
        r["fit"] = fit(xy.y, xy.x)
        if not mask.qualifies(r["fit"]):
            r.update(status="no_R0_floor")
            continue
        r.update(status="terrain_queue")
        eligible[k] = g.difference(shared).wkb_hex
    print(code, Counter(x["status"] for x in out), flush=True)
    save(W / (code + ".inventory"), out)
    save(W / (code + ".eligible"), eligible)


def grid_lots():
    return {(c, k): sh.from_wkb(v) for c in masks() for k, v in read(W / (c + ".eligible")).items()}


def tiles(extra=()):
    from snowrecon_bitterroot import AWS
    import requests, threading, rasterio as rio

    nw.W = W
    todo = defaultdict(list)
    for g in [*grid_lots().values(), *extra]:
        p = transform(inverse, g.envelope.buffer(60))
        for tile in fs.terrain_files(p):
            todo[tile].append(p.bounds)
    lock = threading.Lock()
    used = nw.logs(W)["bytes"]

    def chunk(tile, a, b):
        nonlocal used
        url = AWS + tile + "/USGS_13_" + tile + ".tif"
        with lock:
            used += b - a + 1
            assert used <= 2**31
        rec = dict(url=url, before=nw.guard(), bytes=0, start=a, end=b)
        try:
            with requests.get(url, headers={"Range": f"bytes={a}-{b}"}, stream=True, timeout=55) as r:
                rec["http"] = r.status_code
                assert r.status_code == 206 and r.headers["Content-Range"].startswith(f"bytes {a}-{b}/")
                total = int(r.headers["Content-Range"].split("/")[-1])
                data = r.content
                rec["bytes"] = len(data)
                assert len(data) == b - a + 1
                rec["sha256"] = hashlib.sha256(data).hexdigest()
                with (W / (tile + ".tif")).open("r+b") as file:
                    file.seek(a)
                    file.write(data)
                return total
        finally:
            rec["after"] = nw.guard()
            with lock, (W / "log").open("a") as log:
                print(json.dumps(rec), file=log)

    jobs = []
    for tile, boxes in todo.items():
        path = W / (tile + ".tif")
        path.touch()
        if not path.stat().st_size:
            total = chunk(tile, 0, 262143)
            with path.open("r+b") as f:
                f.truncate(total)
        with rio.open(path) as src:
            assert src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
            h, w = src.block_shapes[0]
            spans = []
            for i, j in sorted(
                {
                    (i, j)
                    for box in boxes
                    for win in [src.window(*box)]
                    for i in range(
                        max(0, int(win.row_off // h)),
                        min(math.ceil(src.height / h), math.ceil((win.row_off + win.height) / h)),
                    )
                    for j in range(
                        max(0, int(win.col_off // w)),
                        min(math.ceil(src.width / w), math.ceil((win.col_off + win.width) / w)),
                    )
                }
            ):
                start = int(src.get_tag_item(f"BLOCK_OFFSET_{j}_{i}", "TIFF", 1))
                size = int(src.get_tag_item(f"BLOCK_SIZE_{j}_{i}", "TIFF", 1))
                if spans and 0 <= start - spans[-1][1] < 32768 and start - spans[-1][0] < 5000000:
                    spans[-1][1] = start + size - 1
                else:
                    spans.append([start, start + size - 1])
            print(tile, len(spans), sum(b - a + 1 for a, b in spans))
            jobs.extend((tile, a, b) for a, b in spans)
    cache = {
        (r["url"].split("/")[-2], r["start"], r["end"])
        for r in nw.logs(W)["requests"]
        if r.get("sha256")
    }
    with ThreadPoolExecutor(6) as pool:
        for fut in [pool.submit(chunk, *job) for job in jobs if job not in cache]:
            fut.result()
    print("meter", used)


def triage_one(p, f):
    # Reuse the forest-edge window and return path on the unpromotable 10 m surface.
    ll = transform(inverse, p)

    def surface(_):
        bounds = transform(inverse, p.envelope.buffer(55)).bounds
        files = [W / (tile + ".tif") for tile in fs.terrain_files(sh.box(*bounds))]
        a, t = fs.merge(files, bounds=bounds, nodata=np.nan, masked=True)
        return a[0].filled(np.nan), t

    r = dict(geometry=sh.geometry.mapping(ll), lon=ll.centroid.x, lat=ll.centroid.y)
    with patch.object(fs, "elevation", surface):
        z, t, poly, m, _ = fs.window(p, r)
    if not m.any():
        return dict(status="no_cell", m2=p.area)
    hi = float(z[m].max())
    lo = float(z[m].min())
    vert = max(0, hi - max(lo, f["floor_m"]))
    result = dict(
        high_m=hi, low_m=lo, vertical_m=vert, vertical_margin_m=vert - 150, status="below_vertical"
    )
    if vert >= 145:
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
        edges = fs.west.rt.links(z, m, poly, t)
        line = fs.west.rt.descent(edges, z, slope, f["floor_m"])
        drop = float(z.flat[line[0]] - z.flat[line[-1]]) if line else None
        result.update(
            return_m=drop,
            return_margin_m=drop - 150 if drop is not None else None,
            status=(
                "below_vertical"
                if vert < 150
                else "short_return" if drop is None or drop < 145 else "lidar_queue"
            ),
        )
    return result


def triage():
    geo = grid_lots()
    for c in masks():
        rows = read(W / (c + ".inventory"))
        for r in rows:
            if r["status"] != "terrain_queue":
                continue
            k = r["lot"]
            if "ROAD" in k.upper() or "WATER" in k.upper():
                r.update(status="road_or_water")
                continue
            r.update(triage_one(geo[c, k], r["fit"]))
            if r.get("vertical_m", 0) >= 145:
                print(c, k, r["vertical_m"], r.get("return_m"), flush=True)
        save(W / (c + ".screen"), rows)
        print(c, Counter(x["status"] for x in rows))


def depths(code):
    fee = trees()[0]
    rows = read(W / (code + ".screen"))
    shapes = {oid: g for oid, k, other, g in read(W / (code + ".lots"))}
    for r in rows:
        if r["status"] != "boundary_review" or "depth_m" in r:
            continue
        dest = W / f"{code}.{r['oid']}.depth"
        if not dest.exists():
            p = sh.make_valid(transform(project, sh.geometry.shape(shapes[r["oid"]])))
            shared = sh.union_all(
                sh.intersection(fee.geometries[fee.query(p, predicate="intersects")], p)
            )
            a = fs.ob.overlap(p, shared)
            assert a["status"] == "boundary_review"
            save(dest, a["max_depth_m"])
        r["depth_m"] = read(dest)
    save(W / (code + ".depths"), rows)
    print(code, "done")


def high_rings():
    from snowrecon_rank59 import fit
    from snowrecon_rank61 import norm
    import snowrecon_ut_blocks_finish as link

    fee, edge, tribe = trees()

    areas = masks()
    seeds = {}
    for c in areas:
        rows = {
            r["oid"]: r
            for r in read(W / (c + ".depths"))
            if "high_m" in r and r["high_m"] >= r["fit"]["floor_m"] + 145
        }
        for oid, k, other, g in read(W / (c + ".lots")):
            if oid in rows:
                seeds[k] = sh.make_valid(transform(project, sh.geometry.shape(g)))
    allarea = sh.union_all(list(seeds.values()))
    groups = {}
    geo = {}
    records = {}
    for c in areas:
        if areas[c].distance(allarea) > 5:
            continue
        prior_ids = prior(c)
        url, oid, fields = SRC[NAMES[c]]
        name = "MNAM" if c == "41023" else None
        for a, g in nw.query(
            W,
            url,
            fields + (",MNAM,AIMP" if name else ""),
            bounds=transform(inverse, allarea.envelope.buffer(5)).bounds,
        ):
            k = a[fields]
            if not k or not re.fullmatch("[A-Za-z0-9_. -]+", k):
                continue
            p = transform(project, g)
            if p.distance(allarea) > 0.01:
                continue
            if k in geo and records[k]["county"] != c:
                k = c + "-" + k
            if k in geo:
                assert k not in seeds, k
                records[k]["status"] = "ambiguous"
                records[k]["records"] = records[k].get("records", 1) + 1
                continue
            geo[k] = p
            token = norm(a.get(name) or "") if name else None
            r = records[k] = dict(
                county=c,
                lot=a[fields],
                block=groups.setdefault(token, len(groups) + 1) if token else None,
                improved=float(a["AIMP"]) > 0 if a.get("AIMP") is not None else None,
            )
            r["contacts"] = {
                j: link.contact(p, q) for j, q in seeds.items() if j != k and p.distance(q) < 0.01
            }
            if prior_ids.get(a[fields]):
                r.update(status="cited", sources=sorted(prior_ids[a[fields]]))
                continue
            if not areas[c].covers(p):
                r.update(status="mask_edge", outside_m2=p.difference(areas[c]).area)
                continue
            if "ROAD" in k.upper() or "WATER" in k.upper():
                r.update(status="road_or_water")
                continue
            if len(tribe.query(p, predicate="intersects")):
                r.update(status="tribal")
                continue
            shared = sh.union_all(
                sh.intersection(fee.geometries[fee.query(p, predicate="intersects")], p)
            )
            if shared.area:
                if shared.area >= p.area * 0.999999:
                    r.update(status="public", public_m2=shared.area)
                    continue
                info = fs.ob.overlap(p, shared)
                r.update(depth_m=info["max_depth_m"], public_m2=shared.area)
                if info["max_depth_m"] > 5:
                    r.update(status="boundary_review")
                    continue
            r.update(status="seed" if k in seeds else "neighbour", footprint=p.wkb_hex)
            geo[k] = p.difference(shared)
    assert set(seeds) <= set(records)
    save(W / "fullgeom", {k: r.pop("footprint") for k, r in records.items() if "footprint" in r})
    save(W / "rings", dict(seeds=sorted(seeds), lots=records))
    save(
        W / "ringgeom",
        {k: p.wkb_hex for k, p in geo.items() if records[k]["status"] in ("seed", "neighbour")},
    )
    print(Counter(r["status"] for r in records.values()), flush=True)


def blocks():
    import snowrecon_ut_blocks_finish as link
    from snowrecon_rank59 import fit

    d = read(W / "rings")
    g = {k: sh.from_wkb(p) for k, p in read(W / "ringgeom").items()}
    full = {k: sh.from_wkb(p) for k, p in read(W / "fullgeom").items() if k in g}
    graph = {k: {j for j in g if j != k and link.contact(g[k], g[j])["connected"]} for k in g}
    layouts = list(fs.ob.groups(graph, d["seeds"]))
    d["sma"] = read(W / "check")
    public = sh.union_all(
        [transform(project, sh.geometry.shape(x["geometry"])) for x in read(W / "corners/sma")]
    )
    g = {k: p.difference(public) for k, p in g.items()}
    # Include complete windows for the connected upper/lower comparisons.
    tiles([sh.union_all(list(g.values()))])
    rows = {}
    for group in layouts:
        p = sh.union_all([g[j] for j in group])
        ids = "+".join(group)
        tokens = {d["lots"][j]["block"] for j in group}
        same = len(tokens) == 1 and None not in tokens
        ll = transform(inverse, sh.union_all([full[j] for j in group])).centroid
        f = fit(ll.y, ll.x)
        r = rows[ids] = dict(
            fit=f, basis="single" if len(group) == 1 else "same block" if same else "contiguity only"
        )
        if not mask.qualifies(f):
            r.update(status="no_R0_floor")
            continue
        if any(d["sma"][k]["status"] == "boundary_review" for k in group):
            r.update(status="boundary_review", depth_m=max(d["sma"][k]["depth_m"] for k in group))
            continue
        if p.geom_type != "Polygon" and len(group) > 1:
            r.update(
                status="separated_after_clip", parts=len(sh.get_parts(p)), optimistic=triage_one(p, f)
            )
            continue
        if len(tokens) > 1 and None not in tokens:
            r.update(status="different blocks")
            continue
        r.update(triage_one(p, f))
    d["layouts"] = rows
    print(
        len(rows),
        Counter(x["status"] for x in rows.values()),
        max((x.get("vertical_m", 0), k) for k, x in rows.items()),
    )
    save(W / "blocks", d)


def federal():
    from snowrecon_rank61 import sma, h

    geo = {k: transform(inverse, sh.from_wkb(p)) for k, p in read(W / "fullgeom").items()}
    with patch.object(h, "W", W), patch.object(h, "eligible", lambda _: geo):
        sma("corners")
    layers = read(W / "corners/sma")
    public = sh.union_all([transform(project, sh.geometry.shape(r["geometry"])) for r in layers])
    rows = {}
    for k, g in geo.items():
        p = transform(project, g)
        v = fs.ob.overlap(p, p.intersection(public))
        rows[k] = dict(
            area_m2=v["area_m2"] if v else 0,
            depth_m=v["max_depth_m"] if v else 0,
            status=v["status"] if v else "clear",
        )
    print(rows)
    save(W / "check", rows)


def resort():
    import snowrecon_rank66 as prior_lane

    prior_lane.W = W
    prior_lane.config()
    geo = {k: transform(inverse, sh.from_wkb(p)) for k, p in read(W / "fullgeom").items()}
    prior_lane.footprints(geo)
    checks = {}
    with next((CACHE / "openskimap").glob("78b31b*.geojson")).open("rb") as stream:
        for line in stream:
            if not line.startswith(b'{"geometry"'):
                continue
            x = json.loads(line.strip().rstrip(b","))
            p = x["properties"]
            if any(
                term in (p.get("name") or "").lower()
                for term in ["anthony lake", "ferguson ridge", "spout springs"]
            ):
                if sh.geometry.shape(x["geometry"]).intersects(
                    transform(inverse, sh.union_all(list(masks().values())).envelope).buffer(1)
                ):
                    checks[p["name"]] = p["status"]
    data = {k: read(W / k / "footprint") for k in geo}
    print(checks, min(x["distance_m"] for x in data.values()))
    save(
        W / "resort",
        dict(
            named=checks,
            footprints=data,
            hashes={k: r["sha256"] for k, r in prior_lane.last.OLD["rule10"]["stats"].items()},
        ),
    )


def travel():
    from snowrecon_rank61 import travel as distances

    g = {k: sh.from_wkb(p) for k, p in read(W / "fullgeom").items()}
    groups = {
        k: transform(inverse, sh.union_all([g[j] for j in k.split("+")]))
        for k in read(W / "blocks")["layouts"]
    }
    save(W / "travel", distances(groups))


def review():
    import snowrecon_rank64 as lane

    lane.W = W
    lane.config()
    clubs = lane.irs("OR")
    seed = read(W / "rings")["seeds"]
    grant = [k for k in seed if read(W / "rings")["lots"][k]["county"] == "41023"]
    rows = {k: dict(irs="incomplete", zoning="unknown", classification="unknown") for k in seed}
    url = SRC["Grant"][0]
    for a, g in nw.query(
        W, url, "MapTaxlot,MNAM,MZON", where="MapTaxlot IN (" + ",".join(map(repr, grant)) + ")"
    ):
        key = a["MapTaxlot"]
        assert key in grant
        name = lane.base.norm(a["MNAM"] or "")
        rows[key] = dict(
            irs=lane.compare({(name, None)} if name else set(), clubs),
            classification=lane.base.classify(name) if name else "unknown",
            zoning=(
                "unknown"
                if not a["MZON"]
                else (
                    "flag"
                    if re.search("resort|club|ski", str(a["MZON"]), re.I)
                    else "no explicit resort label"
                )
            ),
        )
    save(W / "review", dict(seeds=rows, irs_count=len(clubs) if clubs is not None else None))


PUBLIC = ROOT / "docs/snowrecon_us/eor-mask"


def publish():
    import csv

    rows = {c: read(W / (c + ".depths")) for c in masks()}
    assert {
        r["lot"]
        for part in rows.values()
        for r in part
        if "high_m" in r and r["high_m"] - r["fit"]["floor_m"] >= 145
    } == set(read(W / "blocks")["seeds"])
    assert not any(
        r["status"] in ("terrain_queue", "lidar_queue") for group in rows.values() for r in group
    )
    save(OUT / "candidates.json", rows)
    blocks = read(W / "blocks")
    travel_data = read(W / "travel")
    for key, row in blocks["layouts"].items():
        assert row["status"] in ("below_vertical", "boundary_review", "separated_after_clip")
        row["getting_there_km"] = travel_data[key]
    blocks.update(review=read(W / "review"), operating=read(W / "resort"))
    save(OUT / "blocks.json", blocks)
    logs = [nw.logs(w) for w in (W, W / "corners", W / "irs")]
    requests = [r for log in logs for r in log["requests"]]
    total = sum(x["bytes"] for x in requests)
    minimum = min(min(x["before"], x["after"]) for x in requests)
    assert total <= 2**31 and minimum >= 5 * 2**30
    save(
        OUT / "sources.json",
        dict(
            checked_on="2026-12-31",
            bytes=total,
            minimum_free_bytes=minimum,
            requests=requests,
            parcel_services={c: SRC[NAMES[c]][0] for c in rows},
            county_file="tl_2025_us_county.zip",
            fee_layer="PADUS4_0Fee_State_OR",
            tribal_file="tl_2025_us_aiannh.zip",
        ),
    )
    stations = read(OUT / "stations.json")
    nodes = []
    fits = {}
    with (OUT / "nodes.csv").open() as stream:
        for x in csv.DictReader(stream):
            j = tuple(x[k] for k in ["n", "r2", "floor_m", "stations"])
            nodes.append(
                [
                    int(x["easting"]) // 2000,
                    int(x["northing"]) // 2000,
                    mask.COUNTIES.index(x["county"]),
                    fits.setdefault(j, len(fits)),
                ]
            )
    save(
        PUBLIC / "grid.json",
        dict(
            names=list(NAMES.values()),
            nodes=nodes,
            fits=list(fits),
            counts=list(stations["stats"].values()),
            ghcn={k: x["ghcn"] for k, x in stations["stations"].items()},
        ),
    )
    print(total, minimum)


def acquire():
    """Start with a fresh scratch directory. The mask must already be published."""
    if not masks():
        return
    prep()
    for c in masks():
        ids(c)
        lots(c)
        screen(c)
    tiles()
    triage()
    for c in masks():
        depths(c)
    high_rings()
    federal()
    blocks()
    resort()
    review()
    travel()
    publish()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acquire", action="store_true")
    if parser.parse_args().acquire:
        acquire()
    else:
        publish()
