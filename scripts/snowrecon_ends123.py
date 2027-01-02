"""Unselected #639 Montana ends. No private attributes leave memory."""

import gzip
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import snowrecon_mt121 as m
import snowrecon_search_gate2 as gate
from snowrecon_gate2_private import feature
from snowrecon_mt121 import W, edge, get, q, read, save, sh, transform
from snowrecon_s2p91 import ratio

D = Path("docs/snowrecon_us/ends123")
US = D.parent
SG = read(US / "sweetgrass/sweetgrass.json")
COMPARE = {v["parcel"] for v in SG["lots"].values()}
PARK = {"49052034401010000", "49052035301010000"}
RANGES = {"Crazies": 989, "Front": 146, "Castles": 32}


def paths():
    out = {}
    for b in gzip.decompress((US / "site91/paths.jsonl.gz").read_bytes()).splitlines():
        x = json.loads(b)
        if x["group"] in RANGES and x["rank"] > 40:
            g = sh.geometry.shape(feature(x.copy())["geometry"])
            out[x["id"]] = (x, g)
    assert Counter(v["group"] for v, g in out.values()) == RANGES
    return dict(sorted(out.items(), key=lambda v: -v[1][0]["rank_m"]))


def zones():
    a = paths()
    groups = defaultdict(list)
    for k, (x, g) in a.items():
        groups[k.split(".")[0]].append(g)
    return {
        k: sh.box(*sh.total_bounds(v)).buffer(0.025).envelope for k, v in groups.items()
    }


def acquire():
    tokens = {}
    rows = {}
    areas = {}

    def fetch(label, rects):
        rings = [
            list(sh.ops.orient(g, sign=-1).exterior.coords)
            for g in sh.get_parts(sh.union_all(rects))
        ]
        b = get(
            label,
            m.MT + "/query",
            {
                "f": "geojson",
                "geometryType": "esriGeometryPolygon",
                "geometry": json.dumps({"rings": rings}, separators=(",", ":")),
                "inSR": 4326,
                "outSR": 4326,
                "geometryPrecision": 9,
                "outFields": "OBJECTID,PARCELID,OwnerName,PropType",
                "spatialRel": "esriSpatialRelIntersects",
            },
            limit=12000000,
        )
        d = json.loads(b or "{}")
        print(
            label,
            len(b or ""),
            len(d.get("features", [])),
            d.get("error", {}).get("code"),
            flush=True,
        )
        if (
            "features" not in d
            or d.get("exceededTransferLimit")
            or d.get("properties", {}).get("exceededTransferLimit")
        ):
            if len(rects) > 1:
                h = len(rects) // 2
                fetch(label + "a", rects[:h])
                fetch(label + "b", rects[h:])
            return
        for f in d["features"]:
            z = f["properties"]
            if not f["geometry"]:
                continue
            pid = z["PARCELID"] or "object-" + str(z["OBJECTID"])
            t = q.c.comparable(z["OwnerName"] or "")
            rows[pid] = {
                "geometry": f["geometry"],
                "group": tokens.setdefault(t, len(tokens) + 1) if t else None,
                "private": z["PropType"] in ("Improved Property", "Vacant Land"),
            }
        areas[label] = [g.bounds for g in rects]
        save(W / "cad", rows)
        save(W / "areas", areas)

    zz = list(zones().values())
    for i in range(0, len(zz), 5):
        fetch("cad" + str(i), zz[i : i + 5])
    print(len(rows), len(tokens))


def prior():
    refs = {}
    for k, v in read(US / "audit82/audit.json").items():
        if v.get("return_m") is not None or v.get("prior_lidar") == "confirmed":
            refs[frozenset(v["lots"])] = ["#611", "audit82/audit.json"]
    for k, v in read("data/snowrecon_us_lidar_claims.json").items():
        if v.get("status") == "fails_on_lidar" and v.get("source"):
            refs.setdefault(frozenset(k.split("+")), [v["source"], v["id"]])
    for folder, num in [
        ("site91", 639),
        ("corners97", 656),
        ("sweep100", 660),
        ("edge102", 668),
        ("corners104", 676),
    ]:
        data = read(
            US / folder / ("field.json" if folder == "site91" else "layouts.json")
        )
        for v in data.get("layouts", data).values():
            if v.get("measurement") and v.get("lots"):
                refs[frozenset(v["lots"])] = ["#" + str(num)]
    for k, v in read(US / "report-ready/mt96/inventory.json").items():
        if any(x.get("return_m") is not None for x in v["measurements"]):
            refs[frozenset(k.split("+"))] = ["#696", "report-ready/mt96/inventory.json"]
    return refs


FROZEN = {i for v in read(US / "mt96/options.json").values() for i in v["lots"]}


def exclude(ids):
    if COMPARE.intersection(ids):
        return "compare only · Sweet Grass #639"
    if PARK.intersection(ids):
        return "excluded · Park #639"
    if any(i.startswith("180496") for i in ids):
        return "excluded · #765"
    if set(ids).intersection(FROZEN):
        return "excluded · MT96"
    if any(i.startswith(("13", "43")) for i in ids):
        return "excluded · frozen county"
    return None


def fitted(p):
    fit = m.fit(p)
    fit["status"] = gate.floor_status(fit)
    return fit


def desk():
    m.gate.sl.fetch = m.cached
    rows = read(W / "cad")
    zones = sh.union_all([sh.box(*b) for a in read(W / "areas").values() for b in a])
    keys = sorted(rows)
    raw = {i: q.c.geometry(rows[i]) for i in keys}
    tree = sh.STRtree(list(raw.values()))
    refs = prior()
    lots = read(US / "corners97/lots.json")
    anchors = defaultdict(list)
    for i, v in lots.items():
        for k in v["paths"]:
            anchors[k].append(i)
    ring = {}

    @lru_cache(None)
    def neighbors(i):
        p = raw[i]
        ring[i] = {
            "complete": zones.covers(transform(edge.ll, p.buffer(5))),
            "contacts": {},
        }
        keep = []
        for index in sorted(tree.query(p, predicate="dwithin", distance=5)):
            j = keys[index]
            if j == i:
                continue
            c = q.c.contact(p, raw[j])
            same = bool(rows[i]["group"] and rows[i]["group"] == rows[j]["group"])
            ok = bool(
                same
                and rows[j]["private"]
                and c["connected"]
                and c["shared_m"] > 0
                and not exclude([j])
            )
            ring[i]["contacts"][j] = dict(
                c, same=same, private=rows[j]["private"], eligible=ok
            )
            if ok:
                keep.append(j)
        return keep

    def connected(ids):
        seen = {min(ids)}
        for _ in ids:
            seen.update(j for i in list(seen) for j in neighbors(i) if j in ids)
        return seen == set(ids)

    ledger = {}
    blocks = {}
    for k, (x, g) in paths().items():
        line = transform(edge.xy, g)
        hits = {
            keys[t]: raw[keys[t]].intersection(line).length
            for t in tree.query(line, predicate="intersects")
        }
        ids = frozenset(i for i, v in hits.items() if v > 0)
        base = sorted(anchors[k])
        record = ledger[k] = {
            "range": x["group"],
            "rank": x["rank"],
            "drop10_m": x["drop_m"],
            "median_m": x["rank_m"],
            "p90_m": x["drop_m"] * ratio["p90"],
            "high10_m": x["high_m"],
            "start10_m": x["top_m"],
            "bottom10_m": x["bottom_m"],
            "length_m": line.length,
            "endpoint_lots": base,
            "crossed_m": hits,
            "measured": False,
        }
        known = min(
            (group for group in refs if ids and ids <= group),
            key=lambda a: (len(a), sorted(a)),
            default=None,
        )
        if known and line.difference(sh.union_all([raw[i] for i in ids])).length:
            known = None
        reason = exclude(set(base) | ids)
        if not reason:
            if not zones.covers(g) or not ids:
                reason = "missing_geometry"
            elif known:
                reason = "covered"
                record["citation"] = refs[known]
                record["prior_lots"] = sorted(known)
            elif any(not rows[i]["private"] or not rows[i]["group"] for i in ids):
                reason = "nonprivate or unverified"
            elif len({rows[i]["group"] for i in ids}) != 1:
                reason = "multiple recorded groups"
            elif len(ids) > 5:
                reason = "over five lots"
            elif not connected(ids):
                reason = "no positive edge"
            else:
                p = sh.union_all([raw[i] for i in sorted(ids)])
                record["outside_m"] = line.difference(p).length
                if record["outside_m"] > 0:
                    reason = "outside current parcels"
                else:
                    name = "+".join(sorted(ids))
                    record["block"] = name
                    if name not in blocks:
                        adj = sorted(
                            set.union(*(set(neighbors(i)) for i in ids)) - set(ids)
                        )
                        nf = min(
                            (lots[i]["nf_m"] for i in ids if i in lots), default=None
                        )
                        fit = fitted(p)
                        blocks[name] = {
                            "best": k,
                            "nf_m": nf,
                            "adjacent": adj,
                            "complete": all(ring[i]["complete"] for i in ids),
                            "pre": fit,
                            "ends": [],
                        }
                    blocks[name]["ends"].append(k)
                    reason = blocks[name]["pre"]["status"]
        record["reason"] = reason
    print(Counter(x["reason"] for x in ledger.values()))
    print(len(blocks), sum(b["complete"] for b in blocks.values()))
    save(W / "ends", ledger)
    save(W / "blocks", blocks)
    save(W / "rings", ring)


def choices():
    ledger = read(W / "ends")
    blocks = read(W / "blocks")

    def rating(k):
        v = blocks[k]
        return (-ledger[v["best"]]["median_m"], len(k.split("+")))

    groups = defaultdict(list)
    for k in sorted(blocks, key=rating):
        b = blocks[k]
        e = ledger[b["best"]]
        if (
            b["pre"]["status"] == "qualified"
            and b["complete"]
            and e["high10_m"] >= b["pre"]["floor_m"] + 145
        ):
            groups[e["range"]].append(k)
    return groups


def stage():
    groups = choices()
    rows = read(W / "cad")
    blocks = read(W / "blocks")
    chosen = []
    for region, items in groups.items():
        seen = set()
        for k in items:
            lots = k.split("+")
            if k == "28210501301010000":
                continue  # #378 access gap is checked separately
            if seen.intersection(lots):
                continue
            seen.update(lots)
            chosen.append(k)
            if sum(x in items for x in chosen) >= (12 if region == "Crazies" else 5):
                break
    ids = sorted({i for k in chosen for i in k.split("+") + blocks[k]["adjacent"]})
    save(W / "new-lots", {i: rows[i]["geometry"] for i in ids})
    save(W / "chosen", chosen)
    print(len(ids), chosen, flush=True)


def masks():
    from concurrent.futures import ThreadPoolExecutor

    ids = read(W / "new-lots")
    batches = [list(ids)[n : n + 7] for n in range(0, len(ids), 7)]

    def sma():
        for j, batch in enumerate(batches):
            save(W / f"new-sma-{j}", {"lots": batch})
            nums = m.ids("new", j)
            print(j, nums, flush=True)
            for i in nums or []:
                m.smaobject(i)

    with ThreadPoolExecutor(2) as pool:
        worker = pool.submit(sma)
        m.fetch_layer("new", "state", batches)
        worker.result()
    m.retain("new")


def shortlist():
    m.gate.sl.fetch = m.cached
    kept = read(W / "new-kept")
    blocks = read(W / "blocks")
    ledger = read(W / "ends")
    records = paths()
    refs = prior()
    forest = q.c.forest()
    parts = {i: sh.from_wkb(v["retained"]) for i, v in kept.items()}
    variants = {}

    @lru_cache(None)
    def road(k):
        return m.road(sh.union_all([parts[i] for i in k.split("+")]))

    for k in read(W / "chosen"):
        b = blocks[k]
        line = transform(edge.xy, records[b["best"]][1])
        for extra in [None, *b["adjacent"]]:
            ids = k.split("+") + ([extra] if extra else [])
            if len(ids) > 3:
                continue
            name = "+".join(sorted(ids))
            tag = k + "|" + str(extra or "base")
            v = variants[tag] = {
                "parent": k,
                "lots": ids,
                "extra": extra,
                "trace": b["best"],
            }
            if set(ids) - set(parts):
                v["reason"] = "missing public layer"
                continue
            p = sh.union_all([parts[i] for i in ids])
            if p.is_empty:
                v["reason"] = "empty after cuts"
                continue
            v["nf_m"] = p.distance(forest.geometries[forest.nearest(p)])
            v["fit"] = fitted(p)
            v["track10_m"] = {i: line.intersection(parts[i]).length for i in ids}
            v["outside_m"] = line.difference(p).length
            v["parts_m2"] = [g.area for g in sh.get_parts(p)]
            v["road_m"] = road(name)
            v["roles"] = {i: ["return"] if v["track10_m"][i] else [] for i in ids}
            for i in ids:
                for role, pt in [
                    ("upper end", line.coords[0]),
                    ("lower end", line.coords[-1]),
                ]:
                    if parts[i].covers(sh.Point(pt)):
                        v["roles"][i].append(role)
            if extra:
                if (
                    road(k) is not None
                    and v["road_m"] is not None
                    and road(k) > 1000 >= v["road_m"]
                ):
                    v["roles"][extra].append("road access proxy")
                else:
                    v["roles"][extra].append("centroid_only")
                    v["reason"] = (
                        "no proven route, required road reach or needed capacity"
                    )
                    v["governing_fit"] = fitted(
                        sh.union_all([parts[i] for i in ids[:-1]])
                    )
                    continue
            if frozenset(ids) in refs:
                v["reason"] = "covered"
                v["citation"] = refs[frozenset(ids)]
            elif len(v["parts_m2"]) != 1:
                v["reason"] = "fragmented · pending component review"
            elif v["outside_m"] > 0:
                v["reason"] = "trace leaves retained footprint"
            elif v["fit"]["status"] != "qualified":
                v["reason"] = v["fit"]["status"]
            elif v["road_m"] is None:
                v["reason"] = "road coverage unknown"
            elif v["road_m"] > 1000:
                v["reason"] = "road beyond 1000 m"
            else:
                v["reason"] = "eligible for replay"
            print(tag, v["road_m"], v["reason"], flush=True)

    def order(tag):
        v = variants[tag]
        e = ledger[v["trace"]]
        return (-e["median_m"], v["nf_m"] > 5, len(v["lots"]))

    ordered = sorted(
        [tag for tag, v in variants.items() if v["reason"] == "eligible for replay"],
        key=order,
    )
    jobs = {}
    for tag in ordered:
        v = variants[tag]
        if len(jobs) >= 12 or any(variants[j]["parent"] == v["parent"] for j in jobs):
            v["reason"] = "pending · limit or alternate"
            continue
        jobs[tag] = sh.geometry.mapping(
            transform(edge.ll, sh.union_all([parts[i] for i in v["lots"]]))
        )
    if (W / "shapes").exists():
        old = read(W / "shapes")
        for key in old:
            if key.startswith("36223032104010000|"):
                variants[key] = read(W / "variants")[key]
            else:
                assert sh.geometry.shape(old[key]).equals(sh.geometry.shape(jobs[key]))
        jobs = {**old, **jobs}
        assert len(jobs) <= 12
    save(W / "variants", variants)
    save(W / "shapes", jobs)
    print("jobs", len(jobs), flush=True)
    from snowrecon_mtmeasure111 import b

    b.W = W
    b.travel()


def products():
    import snowrecon_mtmeasure111 as mt

    for n, (tag, g) in enumerate(read(W / "shapes").items()):
        k = "grid" + str(n)
        if (W / (k + ".json")).exists():
            continue
        job = mt.f.n.row(k, sh.geometry.shape(g))
        _, p, inv = mt.rt.project(job)
        b = get(
            "TNM-" + k,
            mt.rt.TNM,
            {
                "bbox": ",".join(
                    map(str, transform(inv, p.buffer(75).envelope).bounds)
                ),
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "max": 500,
                "outputFormat": "JSON",
            },
            limit=4000000,
        )
        d = json.loads(b or "{}")
        if d.get("total") != len(d.get("items", [])):
            continue
        urls = sorted({v["downloadURL"] for v in d["items"]})
        save(W / (k + ".json"), urls)
        print(k, tag, [u.split("/")[-1] for u in urls], flush=True)


def native():
    import re
    from contextlib import contextmanager
    from unittest.mock import patch

    import rasterio as rio
    import requests
    import snowrecon_mtmeasure111 as mt
    import snowrecon_native97 as adapter
    from snowrecon_sources120 import clean, free

    r = adapter.r
    r.LOG = W / "ranges"
    r.log = (
        read(r.LOG)
        if r.LOG.exists()
        else {"reserved": 0, "requests": [], "guard": 6 * 2**30}
    )
    r.budget = 2**30 - sum(v["bytes"] for v in read(W / "log")) - 40000000
    mt.b.W = W
    mt.b.rb.disk = r.guard
    (W / "bytes").write_text("0")
    log = read(W / "tiles") if (W / "tiles").exists() else []
    original = rio.open

    @contextmanager
    def consume(file, *a, **kw):
        f = Path(file)
        if f.suffix != ".tif":
            with original(file, *a, **kw) as src:
                yield src
            return
        assert f.parent.parent == W
        row = {"tile": f.name, "grid": f.parent.name, "events": ["fetched"]}
        log.append(row)
        try:
            with original(f, *a, **kw) as src:
                yield src
                row["events"].append("used")
        finally:
            clean(f)
            row["events"].append("deleted")
            save(W / "tiles", log)

    for n, (tag, g) in enumerate(read(W / "shapes").items()):
        k = "grid" + str(n)
        src = W / (k + ".json")
        if not src.exists() or (W / (k + ".info")).exists():
            continue
        urls = read(src)
        valid = [u for u in urls if not re.search(r"Phase[_ ]?6|QL2", u, re.IGNORECASE)]
        if not valid:
            continue
        assert all(u.startswith("https://prd-tnm.s3.amazonaws.com/") for u in valid)
        r.guard()
        job = mt.f.n.row(k, sh.geometry.shape(g))
        save(W / "jobs", {k: job})
        save(src, valid)
        try:
            with (
                patch.object(requests, "head", adapter.size),
                patch.object(mt.f.n.audit, "fetch_range", adapter.chunk),
                patch.object(mt.f.n.audit, "metadata", lambda job: None),
                patch.object(rio, "open", consume),
            ):
                mt.b.window(k)
        finally:
            save(src, urls)
            for f in (W / ("tiles-" + k)).glob("*"):
                log.append(
                    {"tile": f.name, "grid": k, "events": ["partial", "deleted"]}
                )
                clean(f)
            save(W / "tiles", log)
        print(
            k, free(), r.log["reserved"], read(W / (k + ".info"))["missing"], flush=True
        )


def indexed():
    # Reuse exact catalog URLs in earlier Montana windows if the TNM request timed out.
    import math
    import subprocess

    import snowrecon_mtmeasure111 as mt

    regex = r'https://prd-tnm.s3.amazonaws.com/[^" ]+USGS_1M_12_x[0-9]+y[0-9]+_(WY_YellowstoneNP_2020_D20|MT_Statewide_Phase4_B22).tif'
    urls = set(
        subprocess.check_output(
            [
                "rg",
                "--no-filename",
                "-o",
                regex,
                "docs/snowrecon_us",
                "data",
                "-g",
                "*.json",
            ],
            text=True,
        ).splitlines()
    )
    for n, (tag, g) in enumerate(read(W / "shapes").items()):
        k = "grid" + str(n)
        src = W / (k + ".json")
        if src.exists():
            continue
        job = mt.f.n.row(k, sh.geometry.shape(g))
        epsg, p, _inv = mt.rt.project(job)
        x, y, X, Y = p.buffer(65).bounds
        candidates = (
            sorted(
                u
                for u in urls
                if any(
                    f"x{i}y{j}_" in u
                    for i in range(math.floor(x / 10000), math.ceil(X / 10000))
                    for j in range(math.floor(y / 10000) + 1, math.ceil(Y / 10000) + 1)
                )
            )
            if epsg == 32612
            else []
        )
        if candidates:
            print(k, candidates, flush=True)
            save(src, candidates)
            save(W / (k + ".cached"), candidates)


def measure():
    from unittest.mock import patch

    import snowrecon_idwa110 as old
    import snowrecon_mtmeasure111 as mt
    import snowrecon_queue112 as routes
    from snowrecon_sources120 import free

    for n, (tag, g) in enumerate(read(W / "shapes").items()):
        k = "grid" + str(n)
        out = W / (k + ".result")
        if (
            out.exists()
            or not (W / (k + ".info")).exists()
            or read(W / (k + ".info"))["missing"]
        ):
            continue
        assert free() >= 6 * 2**30
        geo = sh.geometry.shape(g)
        z, t, _info = old.grid(W, k)
        job = mt.f.n.row(k, geo)
        _epsg, p, inv = mt.rt.project(job)
        fit = gate.site_fit(geo)
        v = read(W / "variants")[tag]
        assert fit["floor_m"] == v["fit"]["floor_m"] and fit["status"] == "qualified"
        from contextlib import ExitStack

        with patch.object(old, "W", W), ExitStack() as stack:
            if n == 10:
                import snowrecon_neighbour_evidence as ne

                stack.enter_context(
                    patch.object(ne, "county_shapes", return_value=ne.county_shapes())
                )
                stack.enter_context(patch.object(ne.w, "CACHE", W.resolve()))
            sw = old.sweep(
                mt.sweep, "+".join(v["lots"]), geo, fit, read(W / "travel")[tag], z, t
            )
        win = z, t, job, p, inv
        terrain = mt.terrain(win, sw)
        pick = sw["best"] or sw["longest"]
        print(
            k, terrain, sw["above_within"], pick["start_m"] - fit["floor_m"], flush=True
        )
        with patch.object(routes, "intersections", lambda *args: None):
            route = routes.route(mt, win, sw)
        route.pop("overlay")
        parts = read(W / "new-kept")
        lengths = {
            i: {
                role: transform(edge.xy, sh.LineString(path["polyline"]))
                .intersection(sh.from_wkb(parts[i]["retained"]))
                .length
                for role, path in route["paths"].items()
            }
            for i in v["lots"]
        }
        save(out, {"sweep": sw, "terrain": terrain, "route": route, "track_m": lengths})


def retry():
    import snowrecon_mtmeasure111 as mt

    for n in [11] if (W / "front-kept").exists() else [9, 5]:
        k = "grid" + str(n)
        if (W / (k + ".json")).exists() and not (W / (k + ".cached")).exists():
            continue
        geo = sh.geometry.shape(list(read(W / "shapes").values())[n])
        b = get(
            "tnm-alternate-" + k,
            mt.rt.TNM,
            {
                "bbox": ",".join(f"{v:.6f}" for v in geo.envelope.buffer(0.001).bounds),
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "max": 100,
                "outputFormat": "JSON",
            },
            limit=2000000,
        )
        d = json.loads(b or "{}")
        if d.get("total") == len(d.get("items", [])):
            urls = sorted({i["downloadURL"] for i in d["items"]})
            save(W / (k + ".json"), urls)
            print(k, urls, flush=True)


def supplement():
    from xml.etree import ElementTree as et

    from snowrecon_sources120 import clean

    file = "tl_2025_30045_roads.zip"
    b = (
        (W / file).read_bytes()
        if (W / file).exists()
        else get(
            "TIGER-30045",
            "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + file,
            limit=12000000,
        )
    )
    if b and b.startswith(b"PK"):
        (W / file).write_bytes(b)
        from unittest.mock import patch

        import snowrecon_neighbour_evidence as n

        v = read(W / "variants")
        tag = "36223032104010000|base"
        g = sh.from_wkb(read(W / "new-kept")[tag.split("|")[0]]["retained"])
        with (
            patch.object(n, "county_shapes", return_value=n.county_shapes()),
            patch.object(n.w, "CACHE", W.resolve()),
        ):
            v[tag]["road_m"] = m.road(g)
        print("road", v[tag]["road_m"], flush=True)
        if v[tag]["road_m"] is not None and v[tag]["road_m"] > 1000:
            v[tag]["reason"] = "road beyond 1000 m"
        save(W / "variants", v)
    url = read(W / "grid5.cached")[0]
    bucket = "https://prd-tnm.s3.amazonaws.com/"
    prefix = url[len(bucket) :].split("y500")[0] + "y499_"
    b = get("s3-index", bucket, dict(prefix=prefix, **{"list-type": "2"}))
    if b:
        keys = [
            i.text
            for i in et.fromstring(b).findall(".//{*}Key")
            if i.text.endswith(".tif") and i.text.startswith(prefix)
        ]
        print("index", keys, flush=True)
        if keys:
            save(W / "grid5.json", [bucket + k for k in keys] + [url])
            for f in ["grid5", "grid5.npy", "grid5.info", "grid5.identity"]:
                if (W / f).exists():
                    clean(W / f)


def castles():
    from snowrecon_mtmeasure111 import b

    v = read(W / "variants")
    tag = "36223032104010000|base"
    if v[tag]["road_m"] is None or v[tag]["road_m"] > 1000:
        return
    v[tag]["reason"] = "eligible for replay"
    save(W / "variants", v)
    jobs = read(W / "shapes")
    g = sh.from_wkb(read(W / "new-kept")[tag.split("|")[0]]["retained"])
    jobs[tag] = sh.geometry.mapping(transform(edge.ll, g))
    save(W / "shapes", jobs)
    b.W = W
    b.travel()
    products()


def land():
    import re

    import snowrecon_id80 as ref
    from snowrecon_dd_mt import classify

    areas = list(ref.maps())
    tree = sh.STRtree([p for name, p in areas])
    operators = ref.old.operating()
    fields = "PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode,PropType,Subdivision,TotalValue,TotalBuildingValue"

    def query(tag, **kw):
        b = get(
            tag,
            m.MT + "/query",
            dict(f="geojson", outFields=fields, outSR=4326, geometryPrecision=9, **kw),
            limit=15000000,
        )
        d = json.loads(b or "{}")
        if "features" in d and not (
            d.get("exceededTransferLimit")
            or d.get("properties", {}).get("exceededTransferLimit")
        ):
            return d["features"]

    ids = sorted({i for v in read(W / "variants").values() for i in v["lots"]})
    controls = read(US / "site91/field.json")["controls"][:2]
    allids = ids + [i for v in controls for i in v["lots"]]
    data = query("flags", where="PARCELID IN (" + ",".join(map(repr, allids)) + ")")
    assert data
    rows = {f["properties"]["PARCELID"]: f for f in data}
    assert set(rows) == set(allids)

    def pair(i):
        return ref.identity("MT", rows[i]["properties"])

    ctl = [ref.index([pair(i) for i in v["lots"]]) for v in controls]
    report = {}
    checks = {}
    for i in ids:
        v = rows[i]["properties"]
        p = q.c.geometry(rows[i])
        name, foot = areas[tree.nearest(p)]
        checks[i] = {
            "gap_m": p.distance(foot),
            "nearest": name,
            "operating_name_hit": pair(i)[0] in operators,
            "control_hits": [ref.match(pair(i), index) for index in ctl],
            "plat_present": bool(v["Subdivision"]),
            "plat_trigger": bool(
                re.search(
                    r"YELLOWSTONE CLUB|MOONLIGHT|BIG SKY RESORT|SKI RESORT|SKI CLUB",
                    v["Subdivision"] or "",
                    re.IGNORECASE,
                )
            ),
            "recorded_class": classify(v["OwnerName"] or ""),
            "built": v["PropType"] == "Improved Property"
            or (v["TotalBuildingValue"] or 0) > 0,
            "high_value": (v["TotalValue"] or 0) >= 1000000
            or (v["TotalBuildingValue"] or 0) >= 500000,
            "operating_hits": [],
        }
    for j, item in enumerate(
        sorted(
            read(US / "site91/field.json")["operating"],
            key=lambda x: x["area"] != "Big Sky Resort",
        )
    ):
        label = item["area"]
        area = next(p for name, p in areas if name == label and p.area > 0)
        bounds = transform(edge.ll, area).bounds
        data = query(
            "reference-" + str(j),
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
        if data is None:
            report[label] = "unknown"
            continue
        pairs = [
            ref.identity("MT", f["properties"])
            for f in data
            if f.get("geometry") and q.c.geometry(f).intersection(area).area > 0
        ]
        report[label] = {
            "intersections": len(pairs),
            "complete_pairs": sum(all(z) for z in pairs),
        }
        index = ref.index(pairs)
        for i in ids:
            match = ref.match(pair(i), index)
            if any(match):
                checks[i]["operating_hits"].append(
                    {
                        "area": label,
                        "entity": match[0],
                        "mail": match[1],
                        "tuple": all(pair(i)) and pair(i) in pairs,
                    }
                )
        print(label, len(pairs), flush=True)
        save(W / "rule10", {"controls": controls, "areas": report, "lots": checks})
    save(W / "rule10", {"controls": controls, "areas": report, "lots": checks})


def diligence():
    from snowrecon_easement_wa import NCED
    from snowrecon_sweetgrass import EASEMENTS

    geos = read(W / "shapes")
    r = read(W / "grid0.result")
    poly = sh.geometry.shape(next(iter(geos.values())))
    result = {
        "date": "2027-01-02",
        "parcel": r["sweep"]["lots"][0],
        "sources": {},
        "legal_access": "unknown",
        "winter_service": "unknown",
        "sale_status": "unknown",
        "swap": "unknown",
        "deed_limits": "unknown",
        "terms": "unknown",
        "indirect_control": "unresolved",
        "subdivision_review": "unresolved",
    }
    for name, url in dict(EASEMENTS, NCED=NCED).items():
        b = get(
            "easement-" + name,
            url + "/query",
            {
                "geometry": ",".join(map(str, poly.bounds)),
                "geometryType": "esriGeometryEnvelope",
                "inSR": 4326,
                "spatialRel": "esriSpatialRelIntersects",
                "where": "1=1",
                "f": "json",
                "returnCountOnly": "true",
                "returnGeometry": "false",
            },
        )
        d = json.loads(b or "{}")
        v = result["sources"][name] = {
            "url": url,
            "envelope_count": d.get("count"),
            "overlap_m2": 0 if d.get("count") == 0 else None,
        }
        if d.get("count"):
            b = get(
                "cut-" + name,
                url + "/query",
                {
                    "geometry": ",".join(map(str, poly.bounds)),
                    "geometryType": "esriGeometryEnvelope",
                    "inSR": 4326,
                    "outSR": 4326,
                    "spatialRel": "esriSpatialRelIntersects",
                    "where": "1=1",
                    "f": "geojson",
                    "outFields": "OBJECTID",
                },
                limit=9000000,
            )
            hits = json.loads(b or "{}").get("features", [])
            if len(hits) == d["count"] and all(i.get("geometry") for i in hits):
                area = sh.union_all([q.c.geometry(i) for i in hits])
                v["overlap_m2"] = transform(edge.xy, poly).intersection(area).area
                v["track_m"] = {
                    k: transform(edge.xy, sh.LineString(line["polyline"]))
                    .intersection(area)
                    .length
                    for k, line in r["route"]["paths"].items()
                }
        print(name, v, flush=True)
        save(W / "dd", result)


def guards():
    import snowrecon_idwa110 as old
    import snowrecon_mtmeasure111 as mt

    m.gate.sl.fetch = m.cached
    kept = read(W / "new-kept")
    checks = {}
    for n in range(len(read(W / "shapes"))):
        k = "grid" + str(n)
        if read(W / (k + ".info"))["missing"]:
            continue
        row = read(W / (k + ".result"))
        ids = [i for i, v in row["track_m"].items() if any(v.values())]
        sw = row["sweep"]
        if len(ids) == len(sw["lots"]):
            continue
        p = sh.union_all([sh.from_wkb(kept[i]["retained"]) for i in ids])
        fit = fitted(p)
        z, t, info = old.grid(W, k)
        job = mt.f.n.row(k, transform(edge.ll, p))
        epsg, part, inv = mt.rt.project(job)
        assert epsg == info["epsg"]
        win = z, t, job, part, inv
        before = mt.terrain(win, sw)
        role = "centroid_only"
        if before["days"] < 3 <= row["terrain"]["days"]:
            role = "needed capacity"
        if fit["status"] == "qualified":
            baseline = mt.terrain(win, dict(sw, fit=fit))
        else:
            baseline = None
        checks[k] = {
            "track_lots": ids,
            "fit": fit,
            "role": role,
            "at_combined_fit": before,
            "at_route_fit": baseline,
        }
        print(k, checks[k], flush=True)
    save(W / "guards", checks)


def front():
    # An old unreachable claim has no measurement. Keep its batch separate.
    k = "28210501301010000"
    ids = [k, *read(W / "blocks")[k]["adjacent"]]
    cad = read(W / "cad")
    save(W / "front-lots", {i: cad[i]["geometry"] for i in ids})
    save(W / "front-sma-0", {"lots": ids})
    m.fetch_layer("front", "state", [ids])
    kept = m.retain("front")
    save(W / "new-kept", {**read(W / "new-kept"), **kept})
    save(W / "chosen", list(dict.fromkeys(read(W / "chosen") + [k])))
    print(kept.keys(), flush=True)
    if k in kept:
        print("road", m.road(sh.from_wkb(kept[k]["retained"])), flush=True)


def front_index():
    from xml.etree import ElementTree as et

    from snowrecon_sources120 import clean

    bucket = "https://prd-tnm.s3.amazonaws.com/"
    base = read(W / "grid10.json")[0].split("USGS_1M_")[0]
    prefix = (
        base[len(bucket) :]
        + read(W / "grid11.cached")[0].split("/")[-1].split("MT_Statewide")[0]
    )
    b = get("front-index", bucket, dict(prefix=prefix, **{"list-type": "2"}))
    if b:
        keys = [
            i.text
            for i in et.fromstring(b).findall(".//{*}Key")
            if i.text.endswith(".tif") and i.text.startswith(prefix)
        ]
        print(keys, flush=True)
        if keys:
            save(W / "grid11.json", [bucket + k for k in keys])
            save(W / "initial11", read(W / "grid11.info"))
            for f in ["grid11", "grid11.npy", "grid11.info", "grid11.identity"]:
                if (W / f).exists():
                    clean(W / f)


def front_catalog():
    from unittest.mock import patch

    import requests
    from snowrecon_sources120 import clean

    poly = sh.geometry.shape(list(read(W / "shapes").values())[-1])
    original = requests.get
    with patch.object(
        requests, "get", lambda *a, **kw: original(*a, **dict(kw, timeout=60))
    ):
        b = get(
            "front-full",
            gate.rt.TNM,
            {
                "bbox": ",".join(f"{v:.5f}" for v in poly.bounds),
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "max": 200,
                "outputFormat": "JSON",
            },
            limit=5000000,
        )
    d = json.loads(b or "{}")
    if d.get("total") == len(d.get("items", [])):
        urls = sorted({v["downloadURL"] for v in d["items"]})
        save(W / "front-index", urls)
        print(urls, flush=True)
        if set(urls) - set(read(W / "grid11.json")):
            save(W / "grid11.json", urls)
            save(W / "initial11", read(W / "grid11.info"))
            for f in ["grid11", "grid11.npy", "grid11.info", "grid11.identity"]:
                if (W / f).exists():
                    clean(W / f)


def publish():
    import subprocess

    import snowrecon_dossiers as d
    from check_snowrecon_story import safe
    from snowrecon_sources120 import free

    D.mkdir(exist_ok=True)
    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read("data/s2p90/control.json")
    flags = read(W / "rule10")
    for v in flags["lots"].values():
        if "operator_match" in v:
            v["operating_name_hit"] = v.pop("operator_match")
    variants = read(W / "variants")
    ledger = read(W / "ends")
    blocks = read(W / "blocks")
    rows = []
    native = {}
    for n, (tag, outline) in enumerate(read(W / "shapes").items()):
        k = "grid" + str(n)
        info = read(W / (k + ".info"))
        native[k] = {
            "info": info,
            "identity": read(W / (k + ".identity")),
            "products": read(W / (k + ".json")),
        }
        v = variants[tag]
        e = ledger[v["trace"]]
        row = {
            "id": f"MT123-{n + 1:02}",
            "label": e["range"] + " · rank " + str(e["rank"]),
            "trace": v["trace"],
            "grid": k,
            "parcels": v["lots"],
            "outline": outline,
            "fit": v["fit"],
            "median_m": e["median_m"],
            "p90_m": e["p90_m"],
            "travel": read(W / "travel")[tag],
            "land": "unresolved",
            "flags": {i: flags["lots"].get(i) for i in v["lots"]},
            "lead": False,
            "discretion": False,
        }
        if info["missing"]:
            row.update(
                status="pending",
                reason=f"Pending lidar · {info['missing']} required cells missing",
            )
        else:
            run = read(W / (k + ".result"))
            sw = run["sweep"]
            pick = sw["best"] or sw["longest"]
            guard = read(W / "guards").get(k)
            fit = v["fit"]
            terrain = run["terrain"]
            if guard and guard["role"] == "centroid_only":
                fit = guard["fit"]
                terrain = guard["at_route_fit"]
            margin = pick["start_m"] - fit["floor_m"]
            row.update(
                native=run,
                guard=guard,
                governing_fit=fit,
                terrain=terrain,
                start_margin_m=margin,
            )
            if sw["above_within"]:
                assert (
                    n == 0
                    and margin >= 0
                    and terrain["peak_reachable"]
                    and terrain["days"] >= 3
                    and all(run["route"]["clear"].values())
                )
                row.update(
                    status="held",
                    reason="Steep terrain review · resort affiliation, title and winter access unresolved",
                    diligence=read(W / "dd"),
                )
            else:
                assert (sw["inside"] or {"drop_m": 0})["drop_m"] < 145
                row.update(
                    status="short",
                    reason="No stop meets both thresholds for return and mapped road distance",
                )
        rows.append(row)
        v["reason"] = row["reason"]
        v["card"] = row["id"]
        for path in blocks[v["parent"]]["ends"]:
            ledger[path]["layout_card"] = row["id"]
    for e in ledger.values():
        if e["reason"] == "qualified" and "layout_card" not in e:
            key = e["block"]
            if key + "|base" in variants:
                e["outcome"] = variants[key + "|base"]["reason"]
            elif e["high10_m"] - blocks[key]["pre"]["floor_m"] < 145:
                e["outcome"] = "desk only · low upper proxy"
            else:
                e["outcome"] = "pending · rank or repeated lot"
        if e.get("citation") and "fs-edge/mt/report.json" in str(e["citation"]):
            e["citation"].append("7c50324f5")
    meter = read(W / "ranges")
    general = read(W / "log")
    disk = {
        "bytes": sum(v["bytes"] for v in general) + meter["reserved"],
        "tiles": read(W / "tiles"),
        "before_cleanup": free(),
    }
    assert disk["bytes"] <= 2**30
    for name, data in {
        "ends": ledger,
        "blocks": blocks,
        "rings": read(W / "rings"),
        "boundary": read(W / "new-kept"),
        "roles": variants,
        "layouts": rows,
        "rule10": flags,
        "native": native,
        "control": cal,
        "requests": general,
        "ranges": meter,
        "disk": disk,
    }.items():
        safe(data)
        save(D / (name + ".json"), data)
    d.install(D / "index.html")
    d.build_us()
    subprocess.run(["node", "scripts/dossier_targets.mjs"], check=True)


def finish():
    from snowrecon_sources120 import clean, free

    disk = read(D / "disk.json")
    for f in W.iterdir():
        if f.name != ".lane-usac":
            clean(f)
    disk.update(after_cleanup=free(), scratch_removed=True)
    save(D / "disk.json", disk)
