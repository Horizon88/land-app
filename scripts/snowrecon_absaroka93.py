"""Absaroka recovery and private returns on the Oregon side of the Cascades."""

import json, hashlib
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import snowrecon_private90 as p
from snowrecon_private90 import sp, v, prev
import snowrecon_union90 as u
import snowrecon_interior80 as b
import snowrecon_cascades as c
from snowrecon_interior80 import edge, sh, transform, read, save, nw, gate

W = Path("/tmp/sr93a")
OUT = Path("data/snowrecon_us_absaroka93")
DOC = Path("docs/snowrecon_us/absaroka93")
A = "16490302813000"
codes = {
    "41017": "Deschutes",
    "41031": "Jefferson",
    "41043": "Linn",
    "41039": "Lane",
    "41019": "Douglas",
    "41035": "Klamath",
    "41029": "Jackson",
    "41027": "Hood River",
    "41065": "Wasco",
    "41005": "Clackamas",
    "41047": "Marion",
}
from snowrecon_pnw_sweep import SOURCES
from snowrecon_or_gaps import DOUGLAS_URL

urls = {k: DOUGLAS_URL if name == "Douglas" else SOURCES[name][0] for k, name in codes.items()}


def wy():
    w = W / "wy"
    b.W = W
    nw.guard = u.guard
    [(a, g)] = b.get(w, where=f"parcelnb='{A}'")
    token = b.identity(a)[0]
    assert token
    p = transform(edge.xy, g)
    adj = []
    public = b.maps()["public"]
    for attr, h in b.get(w, bounds=transform(edge.ll, p.buffer(6)).bounds):
        q = transform(edge.xy, h)
        if h.equals(g) or p.distance(q) > 5:
            continue
        near = q.intersection(p.buffer(50))
        cover = edge.clip(public, near)
        adj.append(
            dict(
                record_present=bool(b.identity(attr)[0]),
                fringe_m2=near.area,
                pad_fee_fringe_m2=near.intersection(cover).area,
                lot=b.pid(attr),
                gap_m=p.distance(q),
                edge_m=p.boundary.intersection(q.boundary).length,
                same=b.identity(attr)[0] == token,
                public_indicator=bool(b.PUBLIC.search(" ".join(b.identity(attr)[0]))),
            )
        )
    print(adj)
    save(w / "adj", adj)


def meta():
    u.W = W / "parcels"
    u.URL = urls
    for k in codes:
        try:
            u.meta(k)
        except Exception as exc:
            print(k, type(exc).__name__, str(exc)[:100])


def pages():
    u.W = W / "parcels"
    u.URL = urls
    for k in sorted(
        codes, key=lambda k: read(u.W / (k + ".meta"))["n"] if (u.W / (k + ".meta")).exists() else 10**7
    ):
        try:
            u.pages(k)
        except Exception as ex:
            print(k, type(ex).__name__, str(ex)[:150], flush=True)


def extra():
    u.W = W / "parcels"
    for k in ("41029", "41065"):
        m = u.fetch(k, urls[k])
        n = u.fetch(k, urls[k] + "/query", where="1=1", returnCountOnly="true")["count"]
        oid = next(x["name"] for x in m["fields"] if x["type"] == "esriFieldTypeOID")
        print(
            k,
            n,
            oid,
            m.get("supportedQueryFormats"),
            m.get("advancedQueryCapabilities", {}).get("supportsPagination"),
        )
        save(u.W / (k + ".meta"), dict(n=n, oid=oid, limit=m["maxRecordCount"]))


def sma():
    u.W = W / "mask"
    u.W.mkdir(exist_ok=True)
    u.URL = urls
    g = sh.total_bounds([g for k, _, g, _ in u.counties() if k in codes])
    d = u.fetch(
        "public",
        u.SMA + "/query",
        where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
        geometry=",".join(map(str, g)),
        geometryType="esriGeometryEnvelope",
        inSR=4269,
        returnIdsOnly="true",
    )
    save(u.W / "OR.sma", d)
    print(len(d["objectIds"]))
    for i in sorted(d["objectIds"]):
        dest = u.W / f"public{i}"
        if dest.exists():
            continue
        x = u.fetch(
            "public",
            u.SMA + "/query",
            f="geojson",
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            outSR=4326,
            returnM="false",
            returnZ="false",
        )
        (f,) = x["features"]
        assert f["properties"]["ADMIN_AGENCY_CODE"] not in ("UNK", "PVT", "UND", None)
        dest.write_bytes(sh.geometry.shape(f["geometry"]).wkb)
        print(i, dest.stat().st_size)


def dissolve():
    u.W = W / "parcels"
    u.URL = urls
    for k in sorted(codes, key=lambda k: read(u.W / (k + ".meta"))["n"]):
        dest = W / (k + ".lots")
        if dest.exists() or (W / (k + ".union")).exists():
            continue
        try:
            tree, stat = u.parcels(k)
        except FileNotFoundError:
            continue
        print(k, stat, flush=True)
        geom = sh.union_all(tree.geometries)
        assert geom.is_valid
        dest.write_bytes(geom.wkb)
        save(W / (k + ".stat"), stat)
        print("merged", k, geom.area, flush=True)
        del tree, geom


def schedule():
    import subprocess

    for mod, pin in [(gate, "0105f964"), (sp, "a8a61903")]:
        file = Path(mod.__file__)
        assert file.read_bytes() == subprocess.check_output(
            ["git", "show", pin + ":scripts/" + file.name]
        )
    assert json.loads((W / "cal").read_text().splitlines()[-1]) == read(Path("data/s2p90/control.json"))
    (W / "windows").mkdir(exist_ok=True)
    grid = read(v.a.W / "grids/cascades.json")
    xy = c.Transformer.from_crs(32610, 5070, always_xy=True).transform
    halo = transform(xy, gate.search_hint(grid, c.project)[1])
    sh.prepare(halo)
    save(
        W / "EOR.nodes",
        [
            [x, y, grid["fits"][key]["floor_m"]]
            for x, y, region, key in read(v.a.W / "nodes")
            if region == "cascades"
        ],
    )
    save(W / "WY.nodes", read(W / "EOR.nodes"))
    areas = v.a.counties()
    scope = sh.union_all([areas[k] for k in codes])
    sh.prepare(scope)
    jobs = {}
    for k in read(v.a.W / "schedule"):
        q = prev.box(*map(int, k.split("_")))
        if not (scope.intersects(q) and halo.intersects(q)):
            continue
        ll = transform(edge.ll, q.buffer(3300).envelope)
        jobs[k] = dict(
            state="EOR", region="Cascades", boxes=ll.bounds, tiles=sorted(edge.terrain_files(ll))
        )
        for base in [v.a.W, Path("/tmp/sr76a")]:
            f = base / "windows" / k
            if not f.exists():
                continue
            r = read(f)
            if r["cells"] == 1440000 and not r["counts"][2]:
                save(
                    W / "windows" / k,
                    dict(cells=r["cells"], origins=0, paths=[], patches=[], bounds=r["counts"]),
                )
                break
    save(W / "jobs", jobs)
    print(len(jobs), len(list((W / "windows").iterdir())))
    print(Counter(t for k, r in jobs.items() if not (W / "windows" / k).exists() for t in r["tiles"]))


def masks():
    import fiona

    u.W = W / "mask"
    fee, trust, sma = u.masks("OR")
    with fiona.open("zip://" + str(u.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribal = u.index(
            [
                transform(edge.xy, sh.geometry.shape(f.geometry))
                for f in src.filter(bbox=(-126, 40, -118, 47))
            ]
        )
    return {"fee": fee, "trust": trust, "sma": sma, "tribal": tribal}


def unions():
    u.URL = urls
    trees = masks()
    for k, name, _, area in u.counties():
        if k not in codes or (W / (k + ".union")).exists() or not (W / (k + ".lots")).exists():
            continue
        print("cut", k, flush=True)
        lots = sh.from_wkb((W / (k + ".lots")).read_bytes()).intersection(area)
        cuts = {name: u.clipped(tree, area)[0] for name, tree in trees.items()}
        public = sh.union_all(list(cuts.values()))
        private = sh.union_all(u.polygons(lots.difference(public)))
        gap = area.area - public.area - private.area
        assert gap >= -2
        stat = read(W / (k + ".stat"))
        result = dict(
            county=name,
            url=urls[k],
            **stat,
            county_m2=area.area,
            private_m2=private.area,
            uncovered_m2=gap,
            excluded_m2=public.area,
            layers={key: g.area for key, g in cuts.items()},
            sha256=sp.source_hash(private),
        )
        save(W / (k + ".info"), result)
        (W / (k + ".union")).write_bytes(private.wkb)
        print("done", k, result["private_m2"], flush=True)


def scan():
    u.W = p.W = W
    areas = v.a.counties()
    ready = {k for k in codes if (W / (k + ".union")).exists()}
    for k in ready:
        assert (
            sp.source_hash(sh.from_wkb((W / (k + ".union")).read_bytes()))
            == read(W / (k + ".info"))["sha256"]
        )
    bad = sh.union_all([areas[k] for k in codes if k not in ready])
    sh.prepare(bad)
    jobs = read(W / "jobs")
    keys = [
        k
        for k in jobs
        if not (W / "windows" / k).exists()
        and not bad.intersects(prev.box(*map(int, k.split("_"))).buffer(3010).envelope)
    ]
    cached = lambda k: all(
        any((path / ("USGS_13_" + tile + ".tif")).exists() for path in (v.c.DEM, v.a.W / "dem"))
        for tile in jobs[k]["tiles"]
    )
    keys.sort(key=lambda k: (not cached(k), jobs[k]["tiles"][0], k))
    print("pending", len(keys), sum(map(cached, keys)), flush=True)
    p.setup()
    for start in range(0, len(keys), 45):
        unit = "terrain-" + keys[start]
        part = keys[start : start + 45]
        while (W / (unit + ".log")).exists():
            unit += "r"
        try:
            p.acquire(unit, part)
            for k in part:
                p.scan((unit, k))
        finally:
            for f in (W / unit).glob("USGS_13*.tif"):
                f.unlink()
        print(unit, len(list((W / "windows").iterdir())), u.guard(), flush=True)


def recovery():
    old = read(p.OUT / "WY-terrain.json")[A]
    source = read(p.OUT / "wy-land.json")
    ring = source["rings"][A]
    contacts = read(W / "wy/adj")
    assert {r["lot"] for r in contacts} == {r["lot"] for r in ring["adjoining"][A]}
    assert all(not r["same"] for r in contacts)
    assert list(ring["layouts"]) == [A]
    m = old["measurement"]
    assert not m["missing"] and all(x["verified"] == x["native"] for x in old["tiles"])
    assert m["fit"]["floor_m"] == old["fit"]["floor_m"] == ring["layouts"][A]["fit"]["floor_m"]
    assert m["return_m"] == 196.306396484375
    assert {k for k, g in m["gates"].items() if not g["pass"]} == {"transport", "capacity"}
    assert m["routes"]["cat"]["line"] is None
    carbon = read(p.DOC / "summary.json")["carbon"]
    assert (
        carbon == read(prev.DOC / "summary.json")["carbon"] and carbon["manual"] == "recorded instrument"
    )
    save(
        OUT / "recovery.json",
        dict(
            source=b.URL,
            county="Park",
            root=A,
            neighbors=contacts,
            layouts={A: old},
            carbon=carbon,
            anchor=source["roots"][A],
            outcome="fails",
            addition_status="ownership_unverified",
            previous="#638",
        ),
    )


def fields():
    import re

    u.W = W / "fields"
    u.W.mkdir(exist_ok=True)
    for k, url in urls.items():
        dest = u.W / k
        if not dest.exists():
            d = u.fetch(k, url)
            save(dest, [r["name"] for r in d["fields"]])
        print(
            k,
            v.source(k)[1],
            [
                f
                for f in read(dest)
                if re.search("name|owner|mnam|imp|value|rmv|built|taxlot|zone", f, re.I)
            ],
        )


GROUPS = {
    "North": ["41027", "41065", "41005", "41047"],
    "Central": ["41031", "41017", "41043", "41039"],
    "South": ["41019", "41035", "41029"],
}


def group(k):
    return next(g for g, x in GROUPS.items() if k in x)


def rank():
    prior = {}
    for tab in ["gate74-cascades/cards", "windows76/cards", "id83/corridors"]:
        root = read(DOC.parent / (tab + ".json"))
        prior[tab] = Counter(
            group(x["county"])
            for x in (root if isinstance(root, list) else root["rows"])
            if x["county"] in codes
        )
    ledgers = {}
    for tab in ("south-cascades", "warners-east-cascades"):
        ledgers[tab] = [
            dict(id=r["snowrecon_id"], parcel=r["parcel"], county=r["county"])
            for r in read(DOC.parent / tab / "index.json")["rows"]
        ]
    save(OUT / "citations.json", ledgers)
    unions = {k: sh.from_wkb((W / (k + ".union")).read_bytes()) for k in codes}
    for k, g in unions.items():
        assert sp.source_hash(g) == read(W / (k + ".info"))["sha256"]
        sh.prepare(g)
    rows = []
    windows = {}
    for k in read(W / "jobs"):
        x = read(W / "windows" / k)
        paths = x.pop("paths")
        windows[k] = dict(**x, terminals=len(paths))
        for r in paths:
            line = b.route(k, r["line"])
            pt = sh.Point(line.coords[-1])
            county = next(code for code, g in unions.items() if g.covers(pt))
            if not unions[county].covers(line):
                local = sh.union_all(
                    [
                        sh.clip_by_rect(g, *line.buffer(1).bounds)
                        for g in unions.values()
                        if g.intersects(line)
                    ]
                )
                assert local.covers(line)
            rows.append(dict(**r, county=county, terminal=pt.coords[0], region=group(county)))
    rows.sort(key=lambda x: (-x["rank_m"], x["id"]))
    seen = {}
    counts = Counter()
    for r in rows:
        point = r["terminal"]
        if point in seen:
            r["reason"] = "same endpoint as " + seen[point]
            continue
        seen[point] = r["id"]
        s = r["region"]
        counts[s] += 1
        r.update(order=counts[s], reason="parcel review" if counts[s] <= 40 else "below top 40")
    p.write_rows(OUT / "paths.jsonl.gz", rows)
    save(OUT / "windows.json", windows)
    save(OUT / "coverage.json", {k: read(W / (k + ".info")) for k in codes})
    save(
        OUT / "ranges.json",
        {
            g: dict(
                previous={k: r[g] for k, r in prior.items()},
                count=counts[g],
                checked=min(40, counts[g]),
                counties=keys,
            )
            for g, keys in GROUPS.items()
        },
    )
    save(W / "top", [r for r in rows if r["reason"] == "parcel review"])
    print(len(rows), counts, Counter(r["county"] for r in read(W / "top")))


def agencies():
    u.W = W / "mask"
    ids = read(u.W / "OR.sma")["objectIds"]
    data = u.fetch(
        "tags",
        u.SMA + "/query",
        objectIds=",".join(map(str, ids)),
        returnGeometry="false",
        outFields="OBJECTID,ADMIN_AGENCY_CODE",
    )
    tags = {
        str(f["attributes"]["OBJECTID"]): f["attributes"]["ADMIN_AGENCY_CODE"] for f in data["features"]
    }
    assert set(tags) == set(map(str, ids))
    save(u.W / "tags", tags)
    print(Counter(tags.values()))


ATTR = {
    "41019": ("NAME", "IMPRV_VALUE", "MARKET_VALUE"),
    "41031": ("OWNER", None, None),
    "41039": ("reference_owner_name", "total_real_market_value_impr", "total_real_market_value"),
    "41047": ("OWNERNAME", "RMVIMP", "RMVTOTAL"),
    "41027": ("OWNER", "IMPROVE_VALUE", "TOTAL_RMV"),
    "41029": ("FEEOWNER", "IMPRMV", None),
}


def fetch_records(code, ids):
    from snowrecon_dd_west import classify
    from snowrecon_rank61 import norm
    import re

    name, imp, total = ATTR.get(code, (None, None, None))
    folder = W / "lookup"
    folder.mkdir(exist_ok=True)
    oid = read(W / "parcels" / (code + ".meta"))["oid"]
    field = v.source(code)[1]
    fields = ",".join(x for x in [oid, field, name, imp, total] if x)
    records = {}
    nw.guard = u.guard
    for start in range(0, len(ids), 75):
        group = ids[start : start + 75]
        data = nw.fetch(
            folder,
            urls[code] + "/query",
            dict(
                f="json", objectIds=",".join(map(str, group)), returnGeometry="false", outFields=fields
            ),
        )
        for row in data["features"]:
            a = row["attributes"]
            pid = " ".join(str(a[field] or "").split())
            if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", pid):
                pid = None
            token = norm(a.get(name))
            if (
                token in ("NONE", "REDACTED", "UNKNOWN", "NOT AVAILABLE", "PRIVATE", "CONFIDENTIAL")
                or len(token) < 4
            ):
                token = None
            records[a[oid]] = dict(
                lot=pid,
                token=token,
                classification=classify(token or ""),
                built_on=a[imp] > 0 if imp and a[imp] is not None else None,
                high_value=a[total] >= 1000000 if total and a[total] is not None else None,
            )
    return records


def inventory(code):
    import numpy as np

    path = W / "parcels"
    d = read(path / (code + ".meta"))
    ids = []
    parts = []
    for i in range(0, d["n"], min(d["limit"], 2000)):
        rows = read(path / f"{code}-{i}.json")
        ids.extend(k for k, g in rows)
        parts.append(sh.from_geojson([json.dumps(g) if g else None for k, g in rows]))
    gs = np.concatenate(parts)
    invalid = ~sh.is_valid(gs)
    gs[invalid] = sh.make_valid(gs[invalid])
    return ids, sh.STRtree(gs)


def contacts():
    for code in codes:
        path = W / ("ring-" + code)
        if path.exists():
            continue
        rows = [r for r in read(W / "top") if r["county"] == code]
        if not rows:
            continue
        ids, tree = inventory(code)
        hits = {}
        roots = set()
        info = {}
        adj = {}
        blocks = {}
        block_ids = {}
        depths = {}

        def load(indices):
            need = sorted(set(indices) - set(info))
            rec = fetch_records(code, [ids[i] for i in need])
            for i in need:
                a = rec.get(ids[i], dict(lot=None, token=None, reason="attribute unavailable"))
                token = a.pop("token")
                blocks[i] = block_ids.setdefault(token, len(block_ids) + 1) if token else None
                info[i] = dict(**a, block=blocks[i])

        for r in rows:
            line = b.route(r["id"].split(".")[0], r["line"])
            found = {}
            for i in map(int, tree.query(line, predicate="intersects")):
                g = tree.geometries[i]
                share = line.intersection(g).length / line.length
                base = g.covers(sh.Point(line.coords[-1]))
                found[i] = dict(share=share, base=base)
                if base or share >= 0.5:
                    roots.add(i)
            hits[r["id"]] = found
        load({i for found in hits.values() for i in found})
        frontier = roots.copy()
        for depth in range(5):
            if not frontier:
                break
            for i in sorted(frontier):
                depths[i] = depth
                g = tree.geometries[i]
                adj[i] = {
                    j: dict(
                        gap_m=g.distance(tree.geometries[j]),
                        edge_m=g.boundary.intersection(tree.geometries[j].boundary).length,
                    )
                    for j in map(int, tree.query(g, predicate="dwithin", distance=5))
                    if j != i
                }
            load({j for i in frontier for j in adj[i]})
            frontier = {
                j
                for i in frontier
                for j, e in adj[i].items()
                if e["edge_m"] > 0 and blocks[i] and blocks[i] == blocks[j] and j not in adj
            }
            print(code, depth, len(adj), len(info), len(frontier), flush=True)
        counts = Counter(x["lot"] for x in info.values())
        for i, a in info.items():
            if not a["lot"] or counts[a["lot"]] > 1:
                a["reason"] = "missing or ambiguous parcel identifier"
        save(path, dict(contacts=hits, roots=sorted(roots), info=info, adj=adj, depth=depths))
        save(W / ("geo-" + code), {i: tree.geometries[i].wkb_hex for i in adj})
        del tree


def crossover():
    from snowrecon_inholdings70 import m

    trees = masks()
    tags = read(W / "mask/tags")
    fed = u.index(
        [
            transform(edge.xy, sh.from_wkb((W / "mask" / ("public" + i)).read_bytes()))
            for i, t in tags.items()
            if t in ("USFS", "BLM")
        ]
    )
    pad = c.fees("OR")[1]
    roots = {}
    layouts = {}
    sites = {}
    ledger = {}
    top = {r["id"]: r for r in read(W / "top")}
    citations = read(OUT / "citations.json")

    def dist(tree, q):
        return q.distance(tree.geometries[tree.nearest(q)])

    for path in sorted(W.glob("ring-*")):
        code = path.name[-5:]
        data = read(path)
        ledger[code] = data
        geo = {i: sh.from_wkb(g) for i, g in read(W / ("geo-" + code)).items()}
        keep = {}
        blocks = {}
        ranks = {}
        for key, items in data["contacts"].items():
            for i, r in items.items():
                if r["base"] or r["share"] >= 0.5:
                    ranks[i] = max(ranks.get(i, 0), top[key]["rank_m"])
        for i, g in geo.items():
            a = data["info"][i]
            key = code + "-" + i
            ll = transform(edge.ll, g)
            roots[key] = ll
            a["citations"] = [
                r["id"]
                for rows in citations.values()
                for r in rows
                if r["county"] == codes[code] and a["lot"] in [x.strip() for x in r["parcel"].split("+")]
            ]
            a["whole"] = gate.site_fit(ll)
            a["sma_gap_m"] = dist(fed, g)
            a["pad_gap_m"] = dist(pad, transform(c.project, ll))
            layers = {}
            raw = {}
            for name, tree in trees.items():
                layer = u.clipped(tree, g.buffer(10).envelope)[0]
                cut = g.intersection(layer)
                stats = c.depth(g, layer)
                width = m.width(cut) if cut.area else 0
                layers[name] = dict(**stats, width_m=width)
                raw[name] = (layer, width, stats["depth_m"])
            a["layers"] = layers
            try:
                rem = sp.clip_lot(g, raw)
            except ValueError:
                a["boundary_review"] = True
                continue
            if a.get("reason") or rem.area <= 0:
                continue
            keep[i] = rem
            blocks[i] = a["block"]
        graph = {
            i: {
                j
                for j, e in data["adj"][i].items()
                if j in keep
                and e["edge_m"] > 0
                and keep[i].boundary.intersection(keep[j].boundary).length > 0
            }
            for i in keep
        }
        for group_ids in gate.same_owner(graph, blocks, set(keep) & set(ranks)):
            lots = [data["info"][i] for i in group_ids]
            ids = sorted(a["lot"] for a in lots)
            k = code + "-" + "+".join(ids)
            g = transform(edge.ll, sh.union_all([keep[i] for i in group_ids]))
            fit = gate.site_fit(g)
            edge_ok = any(max(a["pad_gap_m"], a["sma_gap_m"]) <= 5 for a in lots)
            prior = sorted({x for a in lots for x in a["citations"]})
            status = "cited ledger" if prior else "edge unresolved" if not edge_ok else fit["status"]
            layouts[k] = dict(
                region=group(code),
                lots=ids,
                fit=fit,
                status=status,
                prior=prior,
                rank_m=max(ranks.get(i, 0) for i in group_ids),
                members=[code + "-" + i for i in group_ids],
                classification=lots[0]["classification"],
                layers=[a["layers"] for a in lots],
            )
            sites[k] = g
        print(code, len(geo), len(keep), len(sites), flush=True)
    save(W / "prepared", dict(ledger=ledger, layouts=layouts))
    save(W / "geos", {k: g.wkb_hex for k, g in {**roots, **sites}.items()})


def operating():
    import snowrecon_rank66 as ski
    from snowrecon_inholdings70 import n

    d = read(W / "prepared")
    geo = {k: sh.from_wkb(g) for k, g in read(W / "geos").items()}
    ski.W = W / "ski"
    ski.config()
    roots = {k: g for k, g in geo.items() if k not in d["layouts"]}
    ski.footprints(roots)
    items = [[k, None, None, sh.geometry.mapping(g)] for k, g in geo.items()]
    access = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    trips = {k: n.travel(access, k) for k in geo}
    for k in roots:
        code, i = k.split("-")
        a = d["ledger"][code]["info"][i]
        ski_data = read(ski.h.folder(k) / "footprint")
        a.update(
            operating=ski_data,
            getting_there_km=trips[k],
            rule10=gate.land_status(
                inside=ski_data["inside"] or ski_data["distance_m"] == 0,
                near=ski_data["distance_m"] <= 20000,
            ),
        )
    for k, r in d["layouts"].items():
        members = [d["ledger"][m[:5]]["info"][m[6:]] for m in r["members"]]
        r["rule10"] = next(
            (
                x
                for x in (gate.EXCLUDED, "operating land review")
                if any(a["rule10"] == x for a in members)
            ),
            "unresolved",
        )
        if r["rule10"] == gate.EXCLUDED:
            r["status"] = gate.EXCLUDED
        r["getting_there_km"] = trips[k]
        r["high_value"] = {a["lot"]: a["high_value"] for a in members}
        r["built_on"] = {a["lot"]: a["built_on"] for a in members}
    save(OUT / "parcels.json", d["ledger"])
    save(W / "queue", d["layouts"])
    print(Counter(r["status"] for r in d["layouts"].values()))


def lidar():
    layouts = read(W / "queue")
    geo = read(W / "geos")
    ordered = sorted(
        layouts,
        key=lambda k: (
            layouts[k]["rule10"] == gate.EXCLUDED,
            len(layouts[k]["lots"]),
            -layouts[k]["rank_m"],
            k,
        ),
    )
    selected = []
    for k in ordered:
        r = layouts[k]
        r["geometry"] = sh.geometry.mapping(sh.from_wkb(geo[k]))
        if r["status"] != "qualified":
            continue
        nw.W = W / "native"
        nw.guard = u.guard
        if len(r["lots"]) <= 3:
            catalog = prev.tnm(k, sh.from_wkb(geo[k]))
            if not catalog["items"]:
                r["status"] = "pending_lidar (no USGS 1 m product)"
                continue
        if len(selected) >= 15:
            r["status"] = "pending_lidar (15 layout limit)"
            continue
        selected.append(("OR", k))
    save(W / "selected90", selected)
    save(W / "WY.queue", {})
    save(W / "OR.queue", {k: layouts[k] for k in ordered})

    def structures(state):
        if state == "WY":
            return
        rows = read(W / "OR-terrain.json")
        for k, r in rows.items():
            if "measurement" in r:
                r["handoff"] = dict(
                    winter_and_legal_access="unknown",
                    sale="unknown",
                    exchange="unknown",
                    easements="unknown",
                    subdivision="unknown",
                    official_resort_clearance=False,
                )
        save(OUT / "layouts.json", rows)

    with patch.multiple(p, W=W, OUT=W), patch.object(prev, "structures", structures):
        p.measure()
    print(Counter(r["status"] for r in read(OUT / "layouts.json").values()))


def meter():
    logs = {}
    for file in sorted([*W.rglob("*.log"), *W.rglob("log"), *W.rglob("transfer")]):
        rows = [json.loads(line) for line in file.read_text().splitlines()]
        if not rows:
            continue
        vals = [(r["bytes"], r["before"]) if isinstance(r, dict) else r for r in rows]
        run = str(file.relative_to(W))
        if file.parent.name in ["parcels", "fields", "mask"]:
            run = file.parent.name
        if file.name in ("log", "transfer"):
            run = str(file.parent.relative_to(W))
        r = logs.setdefault(run, dict(bytes=0, minimum_before=2**60, requests=0))
        r["bytes"] += sum(x for x, _ in vals)
        r["requests"] += len(vals)
        r["minimum_before"] = min(r["minimum_before"], min(x for _, x in vals))
        assert r["bytes"] <= 2**31 and r["minimum_before"] >= 6 * 2**30
    if (W / "dog-status").exists():
        # Include the service metadata probe with the same DOGAMI acquisition.
        logs["dog"]["bytes"] += (W / "dog-status").stat().st_size
        logs["dog"]["requests"] += 1
        assert logs["dog"]["bytes"] <= 2**31
    save(OUT / "disk.json", logs)
    print(
        sum(x["bytes"] for x in logs.values()),
        max(x["bytes"] for x in logs.values()),
        min(x["minimum_before"] for x in logs.values()),
    )


def publish():
    meter()
    rec = read(OUT / "recovery.json")
    layouts = read(OUT / "layouts.json")
    parcels = read(OUT / "parcels.json")
    stats = read(OUT / "ranges.json")
    for region, s in stats.items():
        s["outcomes"] = Counter(r["status"] for r in layouts.values() if r["region"] == region)
        s["anchors"] = sum(len(row["roots"]) for k, row in parcels.items() if group(k) == region)
        s["measured"] = sum("decision" in r for r in layouts.values() if r["region"] == region)

    def card(key, r):
        m = r["measurement"]
        return dict(
            id=key,
            source="DOGAMI 3 ft" if "usgs" in r else "USGS 1 m",
            region=r.get("region", "Absaroka"),
            floor=r["fit"]["floor_m"],
            status=r["decision"],
            classification=r["classification"],
            rule10=r["rule10"],
            travel=r["getting_there_km"],
            return_m=m["return_m"],
            vertical=m["vertical_m"],
            road=m["road_m"],
            days=m["days"],
            steep=m["steep_pct"],
            longest=m["steep_max_run_m"],
            exposure=m["exposure"].get("avalanche_exposure", {}).get("area_m2"),
            cat=m["routes"]["cat"]["clear"],
            clear=m["routes"]["return"]["clear"],
            missed=[k for k, v in m["gates"].items() if not v["pass"]],
            built=r.get("built_on", r.get("development", {}).get("built_on")),
            value=r["high_value"],
        )

    blocked = [
        dict(id=k, status=gate.EXCLUDED) for k, r in layouts.items() if r["status"] == gate.EXCLUDED
    ]
    for code, d in parcels.items():
        for i, r in d["info"].items():
            if r.get("rule10") == gate.EXCLUDED and r.get("lot"):
                blocked.append(dict(id=code + "-" + r["lot"], status=gate.EXCLUDED))
    report = dict(
        anchor=card(A, rec["layouts"][A]),
        neighbors=rec["neighbors"],
        ranges=stats,
        carbon=rec["carbon"],
        native=[card(k, r) for k, r in layouts.items() if "decision" in r],
        pending=[
            dict(
                id=k,
                status=r["status"],
                missing=r.get("measurement", {}).get("missing"),
                required=r.get("measurement", {}).get("required"),
                dogami=r.get("dogami"),
                travel=r["getting_there_km"],
            )
            for k, r in layouts.items()
            if r["status"].startswith("pending_lidar")
        ],
        excluded=blocked,
    )
    save(DOC / "summary.json", report)
    print(stats)


def sources():
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    names = {
        "Mount Ashland",
        "Willamette Pass",
        "Mt. Bachelor",
        "Mt. Hood Meadows Ski Resort",
        "Mt. Hood Skibowl",
        "Timberline Lodge Ski Area",
        "Hoodoo Ski Area",
    }
    areas = {}
    for line in path.open():
        if not line.startswith('{"geometry"'):
            continue
        f = json.loads(line.strip().rstrip(","))
        props = f["properties"]
        if props.get("name") in names:
            areas[props["name"]] = dict(status=props["status"], geometry=f["geometry"]["type"])
    assert set(areas) == names and all(x["status"] == "operating" for x in areas.values())
    save(
        OUT / "operating.json",
        dict(
            source="https://tiles.openskimap.org/geojson/ski_areas.geojson",
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            areas=areas,
            official_clearance=False,
        ),
    )


if __name__ == "__main__":
    import argparse

    stages = {
        func.__name__: (func,)
        for func in (
            pages,
            dissolve,
            schedule,
            unions,
            scan,
            fields,
            rank,
            agencies,
            contacts,
            lidar,
            publish,
            sources,
        )
    }
    stages.update(
        init=(wy, meta), extra=(extra, sma), recover=(wy, recovery), land=(crossover, operating)
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=stages)
    args = parser.parse_args()
    for directory in (W / "wy", W / "parcels", OUT, DOC):
        directory.mkdir(exist_ok=True, parents=True)
    for func in stages[args.stage]:
        func()
