"""Oregon forest-edge corners. County geometry and parcel keys only on disk."""

import hashlib
import json
import os
import re
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio as rio
import requests
import shapely as sh
import snowrecon_fs_edge_corners as fs
import snowrecon_union90 as unions
from rasterio.features import geometry_mask
from shapely.ops import transform
from snowrecon_eor_edges import SRC
from snowrecon_floor86 import fit
from snowrecon_private91 import PIN, dem, gate, private
from snowrecon_union90 import read, save

W = Path(os.environ.get("SNOW_NEIGHBOUR_WORK", "/tmp/usaC100"))
D = fs.ROOT / "docs/snowrecon_us/eor100"
COUNTIES = {
    k: v
    for k, v in read(unions.DOC / "coverage.json")["counties"].items()
    if k.startswith("41") and k != "41025"
}
lock = threading.Lock()


def guard():
    free = unions.guard()
    with (W / "disk").open("a") as fp:
        print(free, file=fp)
    return free


def get(url, **kw):
    guard()
    with requests.get(url, params={"f": "json", **kw}, stream=True, timeout=110) as res:
        body = bytearray()
        for buf in res.iter_content(131072):
            with lock:
                file = W / "bytes"
                n = (int(file.read_text()) if file.exists() else 0) + len(buf)
                assert n <= 2**30
                file.write_text(str(n))
            body.extend(buf)
        res.raise_for_status()
        data = json.loads(body)
        assert "error" not in data
        if "resultOffset" not in kw:
            assert not data.get("exceededTransferLimit") and not data.get(
                "properties", {}
            ).get("exceededTransferLimit")
        return data


def union(k):
    p = sh.from_wkb((unions.W / (k + ".union")).read_bytes())
    assert private.source_hash(p) == COUNTIES[k]["private"]["sha256"]
    return p


def acquire():
    def county(k):
        label = COUNTIES[k]["county"]
        url, oid, fields = SRC[label]
        assert url == unions.URL[k]
        meta = get(url)
        attrs = [f["name"] for f in meta["fields"]]
        save(W / (k + ".meta"), attrs)
        print(
            label,
            oid,
            fields,
            [x for x in attrs if re.search("owner|name|zone|value", x, re.IGNORECASE)],
            flush=True,
        )
        n = get(url + "/query", where="1=1", returnCountOnly="true")["count"]
        step = min(meta["maxRecordCount"], 2000)
        for start in range(0, n, step):
            p = W / f"{k}_{start}"
            if p.exists():
                continue
            data = get(
                url + "/query",
                where="1=1",
                outFields=",".join(dict.fromkeys([oid, *fields.split(",")])),
                orderByFields=oid,
                resultOffset=start,
                resultRecordCount=step,
                outSR=5070,
                returnZ="false",
                returnM="false",
                geometryPrecision=2,
                f="geojson",
            )
            rows = []
            for f in data["features"]:
                v = f["properties"]
                key = str(v[fields.split(",")[0]] or "").strip()
                if label == "Wallowa":
                    key += "-" + str(v["Taxlot"])
                assert re.fullmatch("[a-zA-Z0-9_. -]*", key)
                rows.append([v[oid], key, v.get("ORTaxlot"), f["geometry"]])
            assert len(rows) == min(step, n - start)
            save(p, rows)
        save(W / (k + ".count"), n)
        print(label, n, flush=True)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(county, COUNTIES))


@lru_cache(None)
def forest():
    with (
        patch.dict(fs.SRC, {"or": ("wa-west", "", "", "")}),
        patch.object(fs.pyogrio.raw, "read", _reader),
    ):
        gs, _, mgr = fs.pad("or")
    return sh.STRtree(sh.get_parts(sh.make_valid(gs[mgr == "USFS"])))


reader = fs.pyogrio.raw.read


def _reader(path, **kw):
    return reader(path.replace("PADUS4_0_State_OR_GDB.zip", "OR.zip"), **kw)


@lru_cache(None)
def mosaics():
    paths = sorted(Path("/tmp/sr74a/dem").glob("USGS_13_n4*w1*.tif"))
    for k in ["n45w117", "n46w117"]:
        if dem(k):
            paths.append(dem(k))
    boxes = []
    for path in paths:
        with rio.open(path) as src:
            assert src.width > 10000 and abs(src.res[0] - 1 / 10800) < 1e-8
            boxes.append(sh.box(*src.bounds))
    return paths, sh.STRtree(boxes)


def parcels(code):
    rows = [x for f in sorted(W.glob(code + "_*")) for x in read(f)]
    assert len({x[0] for x in rows}) == len(rows) == read(W / (code + ".count"))
    geos = sh.from_geojson([json.dumps(x[3]) for x in rows])
    geos[~sh.is_valid(geos)] = sh.make_valid(geos[~sh.is_valid(geos)])
    return rows, geos


def summit(p):
    geo = transform(fs.ll, p)
    _files, tree = mosaics()
    indices = tree.query(geo)
    if not len(indices) or not sh.union_all(tree.geometries[indices]).covers(geo):
        return {"status": "no_10m_window"}
    if geo.envelope.area > 0.08:
        return {"status": "oversize window review"}
    z, t = fs.elevation(p)
    inside = geometry_mask([geo], z.shape, t, invert=True)
    if not inside.any():
        return {"status": "no_pixel"}
    if not np.isfinite(z[inside]).all():
        return {"status": "no_10m_window"}
    high = float(z[inside].max())
    y, x = np.where(inside & (z == high))
    lon, lat = t * (x + 0.5, y + 0.5)
    pts = sh.points(*fs.xy(lon, lat))
    distances = sh.distance(pts, forest().geometries[forest().nearest(pts)])
    j = int(distances.argmin())
    d = float(distances[j])
    out = {
        "max_m": high,
        "high_gap_m": d,
        "tied": len(x),
        "status": "highest cell beyond 5 m",
    }
    if d <= 5:
        pt = sh.Point(lon[j], lat[j])
        f = fit(pt)
        out.update(
            corner=[pt.x, pt.y],
            fit=f,
            status="floor_triage_skip" if f["n"] < 5 else "ownership_unverified",
        )
    return out


def scan_county(code):
    rows, geos = parcels(code)
    nf = forest()
    ids = np.unique(nf.query(geos, predicate="dwithin", distance=5)[0])
    print(code, len(rows), len(ids), flush=True)
    land = union(code)
    sh.prepare(land)

    @lru_cache(40)
    def tile(i, j):
        return fs.polygon(
            sh.clip_by_rect(
                land, i * 10000, j * 10000, (i + 1) * 10000, (j + 1) * 10000
            )
        )

    found = []
    counts = Counter()
    for ix in ids:
        oid, key, alt, _ = rows[ix]
        a = fs.polygon(geos[ix])
        if not land.intersects(a):
            counts["outside private union"] += 1
            continue
        if land.contains_properly(a):
            p = a
        else:
            x, y, X, Y = np.floor(np.array(a.bounds) / 10000).astype(int)
            pieces = [
                a.intersection(tile(i, j))
                for i in range(x, X + 1)
                for j in range(y, Y + 1)
            ]
            p = fs.polygon(sh.union_all([q for q in pieces if q.area]))
        if not p.area:
            counts["outside private union"] += 1
            continue
        near = nf.query(p, predicate="dwithin", distance=5)
        if not len(near):
            counts["private remainder beyond 5 m"] += 1
            continue
        gap = float(sh.distance(p, nf.geometries[near]).min())
        rec = dict(
            oid=oid,
            lot=key,
            alt=alt,
            area_m2=p.area,
            cut_m2=a.area - p.area,
            gap_m=gap,
            **summit(p),
        )
        if "corner" in rec:
            rec["shape"] = p.wkb_hex
        found.append(rec)
        counts[rec["status"]] += 1
        if len(found) % 250 == 0:
            print(code, len(found), counts, flush=True)
    save(
        W / (code + ".high"),
        {"total": len(rows), "near": len(ids), "counts": counts, "rows": found},
    )
    print(code, "done", counts, flush=True)


def scan_all():
    with patch.object(fs, "mosaics", mosaics):
        for code in ["41063", "41001", "41023", "41061", "41059"]:
            if not (W / (code + ".high")).exists():
                scan_county(code)


def operating():
    import csv
    import io

    import snowrecon_us70 as maps
    import snowrecon_us72 as irs

    maps.W = W
    maps.footprints()
    names = {}
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    with path.open("rb") as f:
        for line in f:
            if not line.startswith(b'{"geometry"'):
                continue
            feat = json.loads(line.strip().rstrip(b","))
            prop = feat["properties"]
            for name in ("Anthony Lake", "Ferguson Ridge", "Spout Springs"):
                if name.lower() in (prop.get("name") or "").lower():
                    names[name] = {
                        "status": prop["status"],
                        "geometry": feat["geometry"]["type"],
                    }
    assert len(names) == 3
    url = irs.ut.IRS.replace("_ut.", "_or.")
    guard()
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    save(W / "bytes", int((W / "bytes").read_text()) + len(response.content))
    reader = csv.DictReader(io.StringIO(response.content.decode("latin1")))
    refs = irs.operating()
    categories = Counter(irs.category(row, refs) for row in reader)
    save(
        D / "operating.json",
        {
            "areas": names,
            "hashes": read(W / "pins"),
            "url": url,
            "sha256": hashlib.sha256(response.content).hexdigest(),
            "categories": categories,
        },
    )
    print(names, categories)


def grant():
    import snowrecon_us72 as irs
    from snowrecon_dd_mt import classify
    from snowrecon_fs_edge_id_counties import PUBLIC

    rows, _geos = parcels("41023")
    flags = {}
    tokens = {}
    names = irs.operating()
    import csv
    import io

    guard()
    response = requests.get(read(D / "operating.json")["url"], timeout=60)
    response.raise_for_status()
    save(W / "bytes", int((W / "bytes").read_text()) + len(response.content))
    assert (
        hashlib.sha256(response.content).hexdigest()
        == read(D / "operating.json")["sha256"]
    )
    registry = csv.DictReader(io.StringIO(response.content.decode("latin1")))
    clubs = {
        fs.ob.normalize(v["NAME"])
        for v in registry
        if irs.category(v, names) == "ski_or_club"
    }
    unique = Counter(x[1] for x in rows)
    for start in range(0, len(rows), 1000):
        data = get(
            unions.URL["41023"] + "/query",
            where="1=1",
            outFields="FID,MapTaxlot,MNAM,MZON,AIMP,ALND",
            orderByFields="FID",
            resultOffset=start,
            resultRecordCount=1000,
            returnGeometry="false",
        )
        for feat in data["features"]:
            v = feat["attributes"]
            i = v["FID"]
            token = fs.ob.normalize(v["MNAM"])
            key = str(v["MapTaxlot"] or "").strip()
            pub = bool(token and PUBLIC.search(token))
            total = (
                v["AIMP"] + v["ALND"] if None not in (v["AIMP"], v["ALND"]) else None
            )
            flags[i] = {
                "lot": key,
                "public": pub if token else None,
                "recorded_class": classify(token) if token else "unknown",
                "high_value": total >= 1e6 if total is not None else None,
                "improved": v["AIMP"] > 0 if v["AIMP"] != None else None,
                "resort_zone": bool(
                    re.search(r"resort|ski|club", str(v["MZON"]), re.IGNORECASE)
                )
                if v["MZON"]
                else None,
                "operating_match": token in names if token else None,
                "irs_club": token in clubs if token else None,
            }
            if token and not pub and key and unique[key] == 1:
                tokens[i] = token
    assert all(flags[i]["lot"] == key for i, key, *_ in rows)
    blocks = {}
    for i, t in sorted(tokens.items()):
        flags[i]["block"] = blocks.setdefault(t, len(blocks) + 1)
    save(W / "grant", flags)
    print("record coverage", len(flags), len(tokens), len(blocks))
    print(
        Counter(
            (
                "public"
                if flags[v["oid"]]["public"]
                else "verified"
                if v["oid"] in tokens
                else "unknown",
                v["fit"]["floor_m"] is not None,
            )
            for v in read(W / "41023.high")["rows"]
            if "fit" in v
        )
    )


def linked(a, b):
    return bool(a.get("block") and a.get("block") == b.get("block"))


def adjacency():
    flags = read(W / "grant")
    raw = []
    geos = []
    roots = []
    for code in COUNTIES:
        rows, gs = parcels(code)
        counts = Counter(x[1] for x in rows)
        corners = {
            v["oid"] for v in read(W / (code + ".high"))["rows"] if "corner" in v
        }
        for j, (oid, key, _, _) in enumerate(rows):
            if oid in corners:
                roots.append(len(raw))
            raw.append(
                (
                    code,
                    oid,
                    key,
                    counts[key],
                    flags[str(oid)] if code == "41023" else {},
                )
            )
            geos.append(gs[j])
    tree = sh.STRtree(geos)
    active = set(roots)
    saved = {}
    for depth in range(5):
        more = set()
        for i in sorted(active - saved.keys()):
            code, oid, key, count, record = raw[i]
            a = geos[i]
            links = []
            for j in sorted(tree.query(a, predicate="dwithin", distance=5)):
                if i == j:
                    continue
                c, _n, k, _, rec = raw[j]
                b = geos[j]
                gap = a.distance(b)
                length = a.boundary.intersection(b.boundary).length if gap == 0 else 0
                overlap = a.intersection(b).area if gap == 0 else 0
                same = (
                    linked(record, rec)
                    if record.get("block") and rec.get("block")
                    else None
                )
                if same and length > 0:
                    more.add(j)
                links.append(
                    {
                        "county": c,
                        "lot": k,
                        "shared_m": length,
                        "overlap_m2": overlap,
                        "gap_m": gap,
                        "same_record": same,
                    }
                )
            saved[i] = {
                "county": code,
                "oid": oid,
                "lot": key,
                "multiplicity": count,
                "record": record,
                "links": links,
            }
            if len(saved) % 200 == 0:
                print(len(saved), flush=True)
        active |= more
    print("adjacency", len(roots), len(saved))
    save(W / "links", list(saved.values()))


def cites():
    from snowrecon_eor_edges import prior

    hits = defaultdict(set)
    for code in COUNTIES:
        for key, links in prior(code).items():
            hits[code, key].update(links)
    for v in read(D.parent / "ranges79/cards.json")["rows"]:
        for i in v.get("anchors", []):
            hits[str(v["county"]), i].add("#587")
    for group, tag in [("coverage88", "#623"), ("private90", "#638")]:
        for code, scope in read(fs.ROOT / f"data/snowrecon_us_{group}/or-land.json")[
            "groups"
        ].items():
            for i in scope["lots"]:
                hits[code, i].add(tag)
    for i, v in read(fs.ROOT / "data/snowrecon_us_eor_mask/blocks.json")[
        "lots"
    ].items():
        hits[v["county"], i].add("eor_mask")
    return hits


def operating_index():
    raw = read(W / "shapes")
    return sh.STRtree([transform(fs.xy, sh.from_wkb(x["g"])) for x in raw]), raw


def screen(p, index):
    tree, raw = index
    area = near = False
    for j in tree.query(p, predicate="dwithin", distance=30):
        if raw[j]["kind"] == "ski_areas":
            area |= p.distance(tree.geometries[j]) <= 5
        else:
            near = True
    return {"inside_or_5m": area, "run_or_lift_within_30m": near}


def controls():
    from snowrecon_gaps88 import prev

    shapes = {}
    lots = []
    prior = cites()
    index = operating_index()
    for code in COUNTIES:
        d = read(W / (code + ".high"))
        rows, gs = parcels(code)
        raw = {x[0]: a for x, a in zip(rows, gs)}
        for v in d["rows"]:
            if "corner" not in v:
                continue
            p = sh.from_wkb(v["shape"])
            key = code + "-" + str(v["oid"])
            shapes[key] = transform(fs.ll, p)
            lots.append(
                (
                    key,
                    dict(
                        **screen(raw[v["oid"]], index),
                        previous=sorted(prior[code, v["lot"]] | prior[code, v["alt"]]),
                    ),
                )
            )
        print(code, len(lots), flush=True)
    travel = prev.travel(shapes)
    save(W / "controls", {k: dict(v, travel=travel[k]) for k, v in lots})


def options(i, graph):
    wave = {frozenset([i])}
    for _ in range(5):
        yield from sorted(tuple(sorted(q)) for q in wave)
        wave = {s | {j} for s in wave for k in s for j in graph[k] if j not in s}


def prepare():
    rows, gs = parcels("41023")
    byid = {v[0]: j for j, v in enumerate(rows)}
    land = union("41023")
    data = {
        x["lot"]: x
        for x in read(W / "links")
        if x["county"] == "41023" and x["record"].get("block")
    }
    graph = defaultdict(set)
    for i, x in data.items():
        for edge in x["links"]:
            j = edge["lot"]
            if edge["same_record"] and edge["shared_m"] > 0 and j in data:
                graph[i].add(j)
                graph[j].add(i)
    index = operating_index()

    @lru_cache(None)
    def parcel(i):
        a = fs.polygon(gs[byid[data[i]["oid"]]])
        clip = fs.polygon(sh.clip_by_rect(land, *a.envelope.buffer(1).bounds))
        return fs.polygon(a.intersection(clip))

    seeds = [
        v
        for v in read(W / "41023.high")["rows"]
        if v["lot"] in data and "fit" in v and v["fit"]["n"] >= 5
    ]
    ranking = {}
    for v in seeds:
        i = v["lot"]
        if v["fit"]["floor_m"] is None:
            continue
        delta = v["max_m"] - v["fit"]["floor_m"]
        choices = []
        for ids in options(i, graph):
            if len(ids) > 3:
                continue
            poly = fs.polygon(sh.union_all([parcel(k) for k in ids]))
            if not poly.area or any(not parcel(k).area for k in ids):
                continue
            choices.append((poly.area, ids))
        if not choices:
            continue
        area, ids = max(choices)
        entry = {
            "corner": i,
            "ids": ids,
            "area_m2": area,
            "above_m": delta,
            "rank_value": area * delta,
            "block": data[i]["record"]["block"],
        }
        k = tuple(ids)
        if k not in ranking or ranking[k]["rank_value"] < entry["rank_value"]:
            ranking[k] = entry
    ranks = sorted(ranking.values(), key=lambda v: -v["rank_value"])
    top = ranks[:20]
    save(W / "rank", ranks)
    chosen = {ids for v in top for ids in options(v["corner"], graph)}
    print("ranked", len(ranks), "layouts", len(chosen), flush=True)
    props = {}
    for i in sorted({k for ids in chosen for k in ids}):
        p = parcel(i)
        a = fs.polygon(gs[byid[data[i]["oid"]]])
        props[i] = dict(
            raw=a.wkb_hex, shape=p.wkb_hex, **screen(a, index), **data[i]["record"]
        )
    save(W / "layouts", [list(x) for x in sorted(chosen, key=lambda t: (len(t), t))])
    save(W / "props", props)


def sma():
    raw = [sh.from_wkb(v["raw"]) for v in read(W / "props").values()]
    bounds = transform(fs.ll, sh.union_all(raw).envelope.buffer(50)).bounds
    url = unions.SMA + "/query"
    meta = get(
        url,
        where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        returnIdsOnly="true",
    )
    ids = meta["objectIds"]
    print("SMA parts", len(ids), flush=True)

    def fetch(i):
        dst = W / ("sma" + str(i))
        if dst.exists():
            return
        data = get(
            url,
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            returnZ="false",
            returnM="false",
            outSR=4326,
            f="geojson",
        )
        (x,) = data["features"]
        assert x["properties"]["ADMIN_AGENCY_CODE"] not in (None, "PVT", "UNK", "UND")
        geom = transform(fs.xy, sh.geometry.shape(x["geometry"]))
        dst.write_bytes(fs.polygon(geom).wkb)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, ids))
    save(W / "smaids", ids)


def traversal(geo, f):
    from rasterio.warp import Resampling, reproject
    from snowrecon_private91 import MIN

    x, y, X, Y = geo.bounds
    left, bottom = np.floor([x / 10, y / 10]) * 10 - 550
    right, top = np.ceil([X / 10, Y / 10]) * 10 + 550
    t = rio.transform.from_origin(left, top, 10, 10)
    z = np.full((int((top - bottom) / 10), int((right - left) / 10)), np.nan)
    files, tree = mosaics()
    for i in sorted(tree.query(transform(fs.ll, geo.envelope.buffer(900)))):
        with rio.open(files[i]) as src:
            a = np.empty_like(z)
            reproject(
                rio.band(src, 1),
                a,
                dst_transform=t,
                dst_crs=5070,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            np.copyto(z, a, where=~np.isfinite(z))
    rec = {
        "source_sha256": private.source_hash(geo),
        "missing": int(np.isnan(z).sum()),
        "threshold_m": MIN,
        "upper": [],
        "best_m": None,
    }
    if rec["missing"]:
        return rec
    for path in private.paths(z, t, private=geo, source_sha256=rec["source_sha256"]):
        if rec["best_m"] is None:
            rec["best_m"] = path["drop_m"]
            rec["best_upper"] = gate.upper(z, t, path["cells"][0], f["floor_m"])
        if path["drop_m"] < MIN:
            break
        upper = gate.upper(z, t, path["cells"][0], f["floor_m"])
        rec["upper"].append(dict(drop_m=path["drop_m"], **upper))
        if upper["keep"]:
            break
    return rec


def layers():
    from snowrecon_rank_mt59 import width

    with (
        patch.dict(fs.SRC, {"or": ("wa-west", "", "", "")}),
        patch.object(fs.pyogrio.raw, "read", _reader),
    ):
        pad, own, mgr = fs.pad("or")
    trust = np.isin(mgr, ["SLB", "SDOL"])
    sma = [sh.from_wkb((W / f"sma{i}").read_bytes()) for i in read(W / "smaids")]
    trees = {
        k: sh.STRtree(sh.get_parts(sh.make_valid(gs)))
        for k, gs in {
            "fee": pad[(own != "PVT") & ~trust],
            "trust": pad[trust],
            "sma": sma,
        }.items()
    }
    props = read(W / "props")
    for i, v in props.items():
        a = sh.from_wkb(v["raw"])
        v["layers"] = {}
        for name, tree in trees.items():
            mask = fs.clip(tree, a.envelope.buffer(5))
            cut = a.intersection(mask)
            depth = fs.ob.overlap(a, cut)["max_depth_m"] if cut.area else 0
            v["layers"][name] = {
                "depth_m": depth,
                "width_m": width(cut) if cut.area else 0,
                "area_m2": cut.area,
            }
        print(i, flush=True)
    save(W / "checks", props)


def compare():
    from snowrecon_gaps88 import prev

    with fs.fiona.open(
        "zip://" + str(fs.mt.CACHE / "tl_2025_41023_roads.zip"),
        include_fields=["MTFCC"],
    ) as src:
        roads = sh.STRtree(
            [
                transform(fs.xy, sh.geometry.shape(x.geometry))
                for x in src
                if x.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            ]
        )
    shapes = {}
    report = {}
    props = read(W / "props")
    for ids in read(W / "layouts"):
        key = "+".join(ids)
        p = fs.polygon(sh.union_all([sh.from_wkb(props[i]["shape"]) for i in ids]))
        if not p.area:
            raise ValueError("empty private footprint")
        shapes[key] = transform(fs.ll, p)
        f = fit(shapes[key])
        path = traversal(p, f)
        report[key] = {
            "lots": ids,
            "fit": f,
            "road_m": p.distance(roads.geometries[roads.nearest(p)]),
            "parts": len(sh.get_parts(p)),
            "terrain": path,
        }
        print(key, path["best_m"], len(path["upper"]), flush=True)
    travel = prev.travel(shapes)
    for k, x in report.items():
        x["travel"] = travel[k]
    save(W / "compare", report)


EXCLUDED = gate.EXCLUDED


def land_status(key, x, record):
    # #638 already excluded this operating footprint. A clipped remnant cannot clear it.
    if key == "204905-6400":
        return EXCLUDED
    return gate.land_status(
        inside=x["inside_or_5m"],
        affiliated=record.get("operating_match"),
        near=x["run_or_lift_within_30m"] or record.get("resort_zone"),
        irs_category="ski_or_club" if record.get("irs_club") else None,
    )


def closure():
    pending = read(D.parent / "id98/deferred.json")
    assert len(pending) == 293 and all(v["county"] == "King" for v in pending.values())
    save(
        D / "closure.json",
        {
            "king": {
                k: dict(
                    v,
                    status="adjacency_pending",
                    reason="no recorded-owner field; manual",
                )
                for k, v in pending.items()
            },
            "Lewis": "pending_lidar_final",
            "Pierce": "pending_lidar_final",
            "Lemhi": "closed to manual list",
            "Cassia": "closed, no open parcel geometry and all 97 windows below five stations",
            "Big_Hole": "closed, 48 station skips and four screens without qualifying endpoints",
            "Harney": "no_R0_floor",
            "Alaska": "not run",
            "Colorado": "out of scope",
        },
    )


def report():
    closure()
    census = {}
    corners = []
    other = {}
    links = read(W / "links")
    flags = read(W / "grant")
    for item in links:
        if item["county"] == "41023":
            item["record"] = flags[str(item["oid"])]
    lookup = {(v["county"], v["oid"]): j for j, v in enumerate(links)}
    checks = read(W / "controls")
    for code, ledger in COUNTIES.items():
        d = read(W / (code + ".high"))
        other[code] = []
        sizes = Counter()
        for v in d["rows"]:
            # Intersections can add sub-micrometre rounding at tile seams.
            assert v["cut_m2"] > -1e-5
            v["cut_m2"] = max(0.0, v["cut_m2"])
            if "corner" not in v:
                other[code].append(
                    {k: w for k, w in v.items() if k not in ("alt", "oid")}
                )
                continue
            idx = lookup[code, v["oid"]]
            props = links[idx]["record"]
            info = checks[code + "-" + str(v["oid"])]
            land = land_status(v["lot"], info, props)
            n = v["fit"]["n"]
            sizes[n] += 1
            status = (
                land
                if land == EXCLUDED
                else "public record"
                if props.get("public")
                else "floor_triage_skip"
                if n < 5
                else "ownership_unverified"
                if not props.get("block")
                else gate.floor_status(v["fit"])
            )
            if status == "qualified":
                status = "provisional floor only"
            corners.append(
                dict(
                    **{
                        k: w
                        for k, w in v.items()
                        if k not in ("alt", "oid", "shape", "status")
                    },
                    county=code,
                    adjacency_index=idx,
                    record=props,
                    land=land,
                    status=status,
                    **info,
                )
            )
        d["counts"]["station screen retained"] = d["counts"].pop(
            "ownership_unverified", 0
        )
        census[code] = {
            "county": ledger["county"],
            "union_sha256": ledger["private"]["sha256"],
            "source": unions.URL[code],
            "records": d["total"],
            "raw_within_5m": d["near"],
            "counts": d["counts"],
            "stations": sizes,
            "recorded_field": "MNAM" if code == "41023" else None,
        }
    corners.sort(
        key=lambda x: (
            x["land"] == EXCLUDED,
            x["lot"] == "204905-6400",
            x["county"],
            x["lot"],
        )
    )
    save(D / "corners.json", corners)
    save(D / "other.json", other)
    save(
        D / "contacts.json", [{k: x for k, x in v.items() if k != "oid"} for v in links]
    )
    ranks = read(W / "rank")
    records = {
        x["lot"]: x
        for x in links
        if x["county"] == "41023" and x["record"].get("block")
    }
    evidence = {
        v["lot"]: v
        for v in corners
        if v["county"] == "41023" and v["record"].get("block")
    }
    assert all(evidence[x["corner"]]["land"] != EXCLUDED for x in ranks)
    for j, x in enumerate(ranks, 1):
        anchor = evidence[x["corner"]]
        x.update(
            rank=j,
            fit=anchor["fit"],
            max_m=anchor["max_m"],
            recorded_class=anchor["record"]["recorded_class"],
        )
    save(D / "ranking.json", ranks)
    props = read(W / "checks")
    report = read(W / "compare")
    prior = cites()
    for i, v in props.items():
        v.pop("shape")
        v.pop("raw")
        v.update(records[i]["record"])
        v.update(land=land_status(i, v, v), previous=sorted(prior["41023", i]))
    save(D / "lots.json", props)
    for x in report.values():
        checks = [props[i] for i in x["lots"]]
        assert len({c["block"] for c in checks}) == 1
        x["ranks"] = [r["rank"] for r in ranks[:20] if r["corner"] in x["lots"]]
        x["land"] = (
            EXCLUDED
            if any(v["land"] == EXCLUDED for v in checks)
            else "operating land review"
            if any(v["land"] == "operating land review" for v in checks)
            else "unresolved"
        )
        x["edge_max_m"] = max(
            max(l["width_m"], l["depth_m"])
            for v in checks
            for l in v["layers"].values()
        )
        t = x["terrain"]
        assert not t["missing"] and not t["upper"]
        x["status"] = (
            EXCLUDED
            if x["land"] == EXCLUDED
            else "boundary review"
            if x["edge_max_m"] > 5
            else "fragmented footprint"
            if x["parts"] > 1
            else "no qualifying S2-P path"
        )
        t["short_m"] = 150 - t["best_m"] if t["best_m"] is not None else None
    save(
        D / "layouts.json",
        sorted(
            report.values(),
            key=lambda x: (x["land"] == EXCLUDED, min(x["ranks"]), len(x["lots"])),
        ),
    )
    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read(fs.ROOT / "data/s2p90/control.json")
    five = read(D.parent / "coverage88/five.json")
    assert len(five) == 16 and all(not x["candidate"] for x in five)
    summary = {
        "counties": census,
        "corner_features": len(corners),
        "distinct_keys": len({(v["county"], v["lot"]) for v in corners}),
        "floor_triage": Counter(
            "n>=5" if v["fit"]["n"] >= 5 else "n<5" for v in corners
        ),
        "outcomes": Counter(x["status"] for x in corners),
        "ranked": len(ranks),
        "layouts": Counter(x["status"] for x in report.values()),
        "native": 0,
        "calibration": cal,
        "module": PIN,
        "gate_sha256": hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
        "five_station": [x["id"] for x in five],
        "meter": int((W / "bytes").read_text()),
        "free_bytes": list(map(int, (W / "disk").read_text().splitlines())),
        "tiles": [p.name for p in mosaics()[0]],
    }
    assert summary["meter"] <= 2**30 and min(summary["free_bytes"]) >= 6 * 2**30
    summary["cleanup"] = read(W / "cleanup") if (W / "cleanup").exists() else []
    save(D / "summary.json", summary)
    print(summary["outcomes"], summary["layouts"])


def cleanup(stage):
    # Only remove this run's reproducible scratch. Never touch union or DEM caches.
    paths = []
    if stage == 1:
        for code in COUNTIES:
            paths.extend(W.glob(code + "_[0-9]*"))
            paths.extend(W / (code + suffix) for suffix in (".meta", ".count"))
        paths.extend(W / k for k in ("shapes", "pins"))
    else:
        paths.extend(W / ("sma" + str(i)) for i in read(W / "smaids"))
        paths.extend(W / k for k in ("props", "smaids", "layouts"))
    before = guard()
    removed = 0
    for path in paths:
        if path.is_file():
            removed += path.stat().st_size
            path.unlink()
    log = read(W / "cleanup") if (W / "cleanup").exists() else []
    log.append(
        {"stage": stage, "before": before, "after": guard(), "removed_bytes": removed}
    )
    save(W / "cleanup", log)


if __name__ == "__main__":
    W.mkdir(exist_ok=True)
    D.mkdir(exist_ok=True)
    steps = (
        closure,
        acquire,
        scan_all,
        operating,
        grant,
        adjacency,
        controls,
        prepare,
        sma,
        layers,
        compare,
        report,
    )
    if not sys.argv[1:]:
        for step in steps:
            step()
            if step == prepare:
                cleanup(1)
            if step == compare:
                cleanup(2)
    else:
        for name in sys.argv[1:]:
            {fn.__name__: fn for fn in steps}[name]()
