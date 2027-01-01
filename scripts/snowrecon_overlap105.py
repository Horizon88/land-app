"""v21.05 boundary replay. Preserve the original parcel on permitted sources."""

from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import json
from snowrecon_field102 import permitted_footprint
import snowrecon_wy103 as last
from snowrecon_wy103 import wy, old, b, nw, u, edge, gate, sp, sh, read, save, transform

W = Path("/tmp/overlap105")
D = Path("data/snowrecon_us_overlap105")
DOC = Path("docs/snowrecon_us/overlap105")
OR = DOC.parent / "eor100"
nw.guard = u.guard


def fixture():
    a = sh.box(0, 0, 20, 100)
    b = sh.box(20, 0, 40, 100)
    layers = dict(pad=sh.box(15.1, 0, 20, 100), sma=sh.box(0, 0, 0.1, 100))
    g, first = permitted_footprint(a, layers)
    assert g.equals(a) and g.boundary.intersection(b.boundary).length == 100 and wy.m.permitted(first)
    layers["state"] = sh.box(0, 94.9, 20, 100)
    g, second = permitted_footprint(a, layers)
    assert g.equals(a.difference(layers["state"])) and not wy.m.permitted(second)
    narrow = sh.box(0, 0, 8, 100)
    cut, wide = permitted_footprint(narrow, {"pad": narrow})
    assert cut.is_empty and wide["pad"]["depth_m"] <= 5 < wide["pad"]["width_m"]
    return [first, second, wide]


def setup(code):
    d = W / code
    (d / "verify").mkdir(parents=True, exist_ok=True)
    wy.W = old.W = b.W = d
    return d


def wykeys():
    keys = {k for r in read(old.OUT / "layouts.json").values() for k in r["lots"]}
    keys.update(read(wy.OUT / "verified.json"))
    for i in (1, 2):
        keys.update(read(last.OUT / f"batch{i}.json")["graph"])
    return sorted(keys)


def export(w, url, field, keys, oid="FID"):
    raw = defaultdict(list)
    for start in range(0, len(keys), 25):
        part = keys[start : start + 25]
        where = field + " IN (" + ",".join(map(repr, part)) + ")"
        d = nw.fetch(
            w,
            url + "/query",
            dict(
                f="geojson",
                where=where,
                outFields=oid + "," + field,
                outSR=5070,
                geometryPrecision=2,
                returnM="false",
                returnZ="false",
            ),
            30000000,
        )
        assert not d.get("exceededTransferLimit")
        for f in d["features"]:
            a = f["properties"]
            k = str(a[field]).strip()
            raw[k].append(edge.polygon(sh.geometry.shape(f["geometry"])))
    assert set(raw) == set(keys), set(keys) - set(raw)
    return {k: sh.union_all(v) for k, v in raw.items()}


def record(w, k, g, layers):
    p, details = permitted_footprint(g, layers)
    bad = [s for s, x in details.items() if not wy.m.permitted({s: x})]
    row = dict(
        layers=details, over=bad, original_m2=g.area, retained_m2=p.area, sha256=sp.source_hash(p)
    )
    if not bad:
        assert p.equals(g)
    save(w / "verify" / (k + ".private"), p.wkb_hex)
    save(w / "verify" / (k + ".result"), row)
    return row


def wyoming():
    w = setup("WY")
    keys = wykeys()
    shape = export(w, b.URL, "parcelnb", keys)
    print(len(keys), flush=True)
    pad = sh.STRtree(sh.make_valid(b.maps()["public"].geometries))

    def check(k):
        path = w / "verify" / (k + ".result")
        if path.exists():
            return read(path)
        g = shape[k]
        bounds = transform(edge.ll, g.buffer(10).envelope).bounds
        parts = old.v.agency(w, bounds, k)
        state = sh.union_all(
            [
                transform(edge.xy, h)
                for a, h in nw.query(w, wy.STATE, "OBJECTID", where=wy.WHERE, bounds=bounds)
            ]
        )
        county = sh.union_all(
            [
                transform(edge.xy, h)
                for a, h in old.operating_lots(w, bounds)
                if b.pid(a) != k and any(b.PUBLIC.search(n) for n in b.identity(a)[0])
            ]
        )
        result = record(
            w,
            k,
            g,
            dict(
                pad=old.clip(pad, g),
                sma=sh.union_all([transform(edge.xy, h) for name, h in parts]),
                state=state,
                county=county,
            ),
        )
        print(k, result["over"], flush=True)
        return result

    with ThreadPoolExecutor(4) as pool:
        table = dict(zip(keys, pool.map(check, keys)))
    save(D / "WY.json", table)


def nv_sources():
    last.W = W
    last.collect()
    last.masks()


def fee(code):
    import pyogrio

    path = u.CACHE / ("wa-west" if code == "OR" else "truckee") / (code + ".zip")
    info, _, gs, fields = pyogrio.raw.read(
        f"/vsizip/{path}/PADUS4_0_State{code}.gdb",
        layer=f"PADUS4_0Fee_State_{code}",
        columns=["Own_Type", "Mang_Name"],
    )
    data = dict(zip(info["fields"], fields))
    groups = defaultdict(list)
    for w, o, m in zip(gs, data["Own_Type"], data["Mang_Name"]):
        if o == "PVT" or not w:
            continue
        k = "state" if m in ("SLB", "SDOL") or o == "STAT" else "pad"
        groups[k].extend(sh.get_parts(sh.make_valid(sh.from_wkb(w))))
    return {k: sh.STRtree(v) for k, v in groups.items()}


def public_layers(trees, g):
    result = {}
    for k, t in trees.items():
        q = sh.box(*g.envelope.buffer(10).bounds)
        result[k] = sh.union_all(sh.make_valid(sh.clip_by_rect(t.geometries[t.query(g)], *q.bounds)))
    return result


def oregon():
    from snowrecon_eor_edges import SRC

    w = setup("OR")
    url, oid, field = SRC["Grant"]
    raw = export(w, url, field, sorted(read(OR / "lots.json")))
    fill = read(W / "fill")
    for code, label in [("41023", "Grant"), ("41059", "Umatilla")]:
        url, oid, field = SRC[label]
        targets = {x["oid"]: x for x in fill if x["code"] == code}
        for j in range(0, len(targets), 60):
            d = nw.fetch(
                w,
                url + "/query",
                dict(
                    f="geojson",
                    objectIds=",".join(map(str, list(targets)[j : j + 60])),
                    outFields=oid + "," + field,
                    outSR=5070,
                    geometryPrecision=2,
                    returnM="false",
                    returnZ="false",
                ),
                30000000,
            )
            for x in d["features"]:
                i = x["properties"][oid]
                assert str(x["properties"][field]).strip() == targets[i]["lot"]
                raw[code + "-" + str(i)] = edge.polygon(sh.geometry.shape(x["geometry"]))
    print(len(raw), flush=True)
    assert len(raw) == 558 + 23
    save(w / "raw", {k: g.wkb_hex for k, g in raw.items()})
    trees = fee("OR")
    parts = old.v.agency(
        w, transform(edge.ll, sh.union_all(list(raw.values())).envelope.buffer(50)).bounds, "or"
    )
    trees["sma"] = sh.STRtree([transform(edge.xy, h) for a, h in parts])
    table = {}
    for k, g in raw.items():
        table[k] = record(w, k, g, public_layers(trees, g))
        if len(table) % 50 == 0:
            print(len(table), flush=True)
    save(D / "OR.json", table)


def nevada():
    import pyogrio

    w = setup("NV")
    src = W / "nv"
    keys = read(last.OUT / "strip.json")
    shapes = defaultdict(list)
    sma = []
    for f in sorted(src.glob("*.page")):
        layer = f.name.split("-")[0]
        for c, a, h in read(f).values():
            if layer == "sma":
                if a not in ("PVT", "UND", "UNK", ""):
                    sma.extend(sh.get_parts(sh.from_wkb(h)))
            else:
                shapes[layer + "|" + c + "|" + a.strip()].append(sh.from_wkb(h))
    trees = fee("NV")
    trees["sma"] = sh.STRtree(sma)
    _, _, tribal, _ = pyogrio.raw.read(
        edge.mt.CACHE / "tl_2025_us_aiannh.zip", columns=[], bbox=(-119, 38, -114, 42.5)
    )
    project = last.Transformer.from_crs(4269, 5070, always_xy=True).transform
    trees["tribal"] = sh.STRtree([transform(project, sh.make_valid(sh.from_wkb(g))) for g in tribal])
    table = {}
    for k in keys:
        p = w / "verify" / (k + ".result")
        if p.exists():
            table[k] = read(p)
            continue
        g = edge.polygon(sh.union_all(shapes[k.split("|", 1)[1]]))
        assert g.area, k
        table[k] = record(w, k, g, public_layers(trees, g))
        if len(table) % 200 == 0:
            print(len(table), flush=True)
    save(D / "NV.json", table)


def layouts():
    for k, r in read(old.OUT / "layouts.json").items():
        yield "WY", "661", k, r["lots"], (
            "boundary review" if "boundary review" in r["holds"] else "screened"
        ), r
    review = read(wy.OUT / "review.json")
    for name in ("layouts", "remnants"):
        for k, r in review[name].items():
            yield "WY", "667-" + name, k, k.split("+"), r.get("status", "survey remainder"), r
    for code, options in [("667", read(wy.OUT / "options.json"))] + [
        ("671-" + str(i), read(last.OUT / f"batch{i}.json")["layouts"]) for i in (1, 2)
    ]:
        for k, r in options.items():
            yield "WY", code, k, r["lots"], r.get("status", "screened"), r
    for x in read(OR / "layouts.json"):
        yield "OR", "662", "+".join(x["lots"]), x["lots"], x["status"], x
    for r in read(W / "fill"):
        k = r["code"] + "-" + str(r["oid"])
        yield "OR", "666", k, [k], r["status"], r
    for k, r in read(last.OUT / "strip.json").items():
        yield "NV", "671", k, [k], r["reason"], r


def diff(code):
    w = setup(code)
    table = read(D / (code + ".json"))
    result = {}
    options = {}
    previous = read(last.OUT / "corners.json")
    excluded = {x["id"] for x in read(wy.DOC / "summary.json")["excluded"]}
    records = [x for x in layouts() if x[0] == code]
    if code == "WY":
        represented = {i for _, _, _, ids, *_ in records for i in ids}
        for source, checks in [("667", read(wy.OUT / "verified.json"))] + [
            ("671-" + str(i), read(last.OUT / f"batch{i}.json")["layers"]) for i in (1, 2)
        ]:
            for k, v in checks.items():
                if k not in represented and v["status"] == "boundary review":
                    records.append(("WY", source + "-lot", k, [k], "boundary review", v))
    for _, source, k, ids, status, x in records:
        over = {i: table[i]["over"] for i in ids if table[i]["over"]}
        item = dict(
            lots=ids,
            before=status,
            over=over,
            change="still > 5 m" if over else "unchanged",
            after="survey only" if over else status,
        )
        result[source + ":" + k] = item
        if code == "WY" and set(ids) & excluded or x.get("land") == gate.EXCLUDED:
            item["after"] = gate.EXCLUDED
            continue
        if over:
            continue
        if code == "NV" and k not in previous:
            continue
        g = sh.union_all([sh.from_wkb(read(w / "verify" / (i + ".private"))) for i in ids])
        parts = list(sh.get_parts(g))
        fit = gate.site_fit(transform(edge.ll, g))
        item.update(parts=len(parts), sha256=sp.source_hash(g), fit=fit)
        if len(parts) > 1:
            item["part_gap_m"] = min(a.distance(b) for j, a in enumerate(parts) for b in parts[:j])
            item["after"] = "multipart in original export"
            if len(ids) > 1:
                continue
        if code == "NV":
            item["after"] = "ownership_unverified" if fit["status"] == "qualified" else fit["status"]
            continue
        if status in ("boundary review", "survey_only", "fragmented footprint") and len(parts) == 1:
            item["change"] = "newly eligible"
        if fit["status"] != "qualified":
            item["after"] = fit["status"]
            continue
        if source == "666" and "footprint" not in x:
            item["after"] = status
            continue
        options[k] = dict(lots=ids, sha256=sp.source_hash(g), fit=fit)
        item["screen"] = k
        item["after"] = "recheck"
    save(w / "options", options)
    save(w / "diff", result)
    print(
        code,
        len(options),
        Counter(x["change"] for x in result.values()),
        Counter(x["after"] for x in result.values()),
        flush=True,
    )


def screen(code):
    w = setup(code)
    wy.coarse()
    rows = read(w / "diff")
    for k, r in rows.items():
        if "screen" not in r:
            continue
        r["coarse"] = c = read(w / "coarse" / r["screen"])
        r["after"] = (
            "pending lidar"
            if c["upper_keep"]
            else (
                "no connected descent"
                if c["drop_m"] is None
                else (
                    "upper shortfall"
                    if gate.shortlist(c["drop_m"], old.p.cal)["keep"]
                    else "return shortfall"
                )
            )
        )
        if r["parts"] > 1:
            r["after"] = "multipart in original export"
        if k.startswith("666:"):
            r["ownership"] = "ownership_unverified"
    print(code, Counter(x["after"] for x in rows.values()))
    save(D / (code + "-diff.json"), rows)


def elko():
    return {
        k.split("|")[-1]: k
        for k, x in read(last.OUT / "corners.json").items()
        if x["fit"]["status"] == "qualified"
    }


def native(group):
    w = setup("elko" + str(group))
    rows = read(D / "NV.json")
    keys = list(elko())[group::3]
    flags = {}
    table = {}
    for i in keys:
        k = elko()[i]
        save(w / "verify" / (i + ".private"), read(W / "NV/verify" / (k + ".private")))
        table[i] = rows[k]
        flags[i] = dict(rule10="unresolved")
    save(w / "verified", table)
    save(w / "checks.json", dict(lots=flags))
    with patch.object(wy, "OUT", w):
        for i in keys:
            wy.lidar([i])


def near():
    import rasterio as rio, numpy as np, math
    from rasterio.warp import reproject, Resampling

    w = setup("WY")
    rows = read(D / "WY-diff.json")
    shapes = {}
    stage = w / "near"
    stage.mkdir(exist_ok=True)
    old.W = old.p.W = stage
    jobs = {}
    for key, x in rows.items():
        if x["after"] not in ("floor_near_miss", "multipart in original export") or "coarse" in x:
            continue
        k = key.split(":")[1]
        g = sh.union_all([sh.from_wkb(read(w / "verify" / (i + ".private"))) for i in x["lots"]])
        ll = transform(edge.ll, sp.upper_extent(g).envelope.buffer(100))
        shapes[k] = g
        jobs[k] = dict(tiles=list(edge.terrain_files(ll)), boxes=ll.bounds)
    save(stage / "jobs", jobs)
    label = "near"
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
            f = next(
                f
                for folder in (u.CACHE / "dem", stage / label)
                if (f := folder / ("USGS_13_" + tile + ".tif")).exists()
            )
            with rio.open(f) as src:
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
            drop = path["drop_m"]
            rank = gate.shortlist(drop, old.p.cal)
            if result["drop_m"] is None:
                result.update(drop_m=drop, rank_m=rank["rank_m"])
            if not rank["keep"]:
                break
            upper = gate.upper(z, t, path["cells"][0], fit["floor_m"], provisional=True)
            if upper["keep"]:
                result.update(upper_keep=True, kept_m=drop, upper=upper)
                break
        save(stage / k, result)
        print(k, result["drop_m"], flush=True)
    old.cleanup(label)
    for key, x in rows.items():
        p = stage / key.split(":")[1]
        if p.exists():
            x["coarse"] = read(p)
    save(D / "WY-diff.json", rows)


def wy_native():
    w = setup("WY")
    keys = sorted(
        {
            x.split(":")[1]
            for x, v in read(D / "WY-diff.json").items()
            if v.get("coarse", {}).get("upper_keep")
        }
    )
    save(w / "verified", read(D / "WY.json"))
    assert len(keys) <= 15
    with patch.object(wy, "OUT", old.OUT):
        wy.lidar(keys)


def alternative():
    w = setup("alternatives")
    results = {}
    for source, url in [
        ("ndwr", last.SERVICE),
        ("open GIS", "https://gis.elkocountynv.net/arcgis/rest/services"),
        ("county geometry", read(W / "nv/sources")["146188"][0]),
    ]:
        try:
            d = nw.fetch(w, url, dict(f="json"))
            results[source] = dict(
                url=url,
                fields=[f["name"] for f in d.get("fields", [])],
                services=len(d.get("services", [])),
            )
        except Exception as e:
            results[source] = dict(url=url, error=str(e))
    for q in ["Elko Nevada parcels", "Nevada Division State Lands land records"]:
        d = nw.fetch(
            w,
            "https://www.arcgis.com/sharing/rest/search",
            dict(f="json", q=q + ' AND type:"Feature Service"', num=100),
        )
        data = []
        for x in d["results"]:
            if not x.get("extent"):
                continue
            (a, b), (c, d) = x["extent"]
            if a < -115.19 and c > -115.30 and b < 40.78 and d > 40.60:
                data.append([x["id"], x["title"], x.get("url")])
        save(w / q, data)
        results[q] = dict(hits=len(data))
    save(w / "meta", results)
    print(results)


def operations():
    import snowrecon_rank66 as ski

    w = setup("alternatives")
    ski.W = w / "ski"
    ski.config()
    lots = {
        k: transform(edge.ll, sh.from_wkb(read(W / "NV/verify" / (v + ".private"))))
        for k, v in elko().items()
    }
    lots.update(
        {
            i: wy_geom("WY", i)
            for i in ["41171510003100", "41171510003300", "41171520003000", "41171520003600"]
        }
    )
    ski.footprints(lots)
    _, irs = last.exempt(w, "NV")
    save(
        D / "operating.json",
        dict(
            irs=irs,
            lots={k: read(ski.h.folder(k) / "footprint") for k in lots},
            ownership=read(w / "meta"),
        ),
    )


def wy_geom(code, k):
    return transform(
        edge.ll,
        sh.union_all([sh.from_wkb(read(W / code / "verify" / (i + ".private"))) for i in k.split("+")]),
    )


def more_sources():
    w = setup("alternatives")
    service = read(w / "Elko Nevada parcels")[1][2]
    root = nw.fetch(w, service, dict(f="json"))
    for layer in root["layers"]:
        url = service + "/" + str(layer["id"])
        meta = nw.fetch(w, url, dict(f="json"))
        assert "fields" in meta
        d = nw.fetch(
            w,
            url + "/query",
            dict(
                f="json",
                where="1=1",
                returnCountOnly="true",
                geometry="-115.30,40.60,-115.19,40.78",
                geometryType="esriGeometryEnvelope",
                inSR=4326,
            ),
        )
        print(d, flush=True)
        save(w / ("alt" + str(layer["id"])), d)


def recover(key):
    # Reuse real overlapping TNM entries only. Measurement still requires every buffered cell.
    code = "NV" if key in elko() else "WY"
    w = setup("retry" + key)
    catalog = {}
    g = []
    table = read(D / (code + ".json"))
    selected = {}
    for i in key.split("+"):
        src = elko().get(i, i)
        selected[i] = table[src]
        p = read(W / code / "verify" / (src + ".private"))
        save(w / "verify" / (i + ".private"), p)
        g.append(sh.from_wkb(p))
    ll = transform(edge.ll, sh.union_all(g).envelope.buffer(190))
    for f in W.glob("*/survey/native/*/catalog"):
        for item in read(f)["items"]:
            bounds = item["boundingBox"]
            p = sh.box(*(bounds[t] for t in ["minX", "minY", "maxX", "maxY"]))
            if p.intersects(ll):
                catalog[item["downloadURL"]] = item
    assert catalog
    folder = w / "survey/native" / key
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "catalog", dict(items=list(catalog.values()), total=len(catalog)))
    save(w / "verified", selected)
    save(
        w / "checks.json",
        (
            dict(lots={k: dict(rule10="unresolved") for k in selected})
            if code == "NV"
            else read(old.OUT / "checks.json")
        ),
    )
    with patch.object(wy, "OUT", w):
        wy.lidar([key])


def classification(m):
    if m["status"] == "pending_floor":
        return "floor_near_miss"
    assert m["status"] == "measured" and m["missing"] == 0
    # All observed failures have independent capacity and vertical misses.
    if not m["gates"]["capacity"]["pass"] and not m["gates"]["floor"]["pass"]:
        return "terrain_fails"
    if all(x["pass"] for x in m["gates"].values()) and all(
        m["routes"][k]["clear"] for k in ("cat", "return")
    ):
        return "terrain_clears_ownership_unverified"
    return "unresolved"


def final_diff():
    elko_keys = set(elko().values())
    fill = {r["code"] + "-" + str(r["oid"]): r for r in read(W / "fill")}
    prior = {(state, source + ":" + key): row for state, source, key, _, _, row in layouts()}
    nv = read(last.OUT / "corners.json")
    stats = {}
    for code in ["WY", "OR", "NV"]:
        d = read(D / (code + "-diff.json"))
        table = read(D / (code + ".json"))
        for k, x in d.items():
            orig = prior.get((code, k), {})
            if code == "NV":
                orig = nv.get(x["lots"][0], orig)
                if orig.get("ownership"):
                    x["prior_floor"] = orig["fit"]["status"]
                    x["ownership"] = orig["ownership"]
            if orig.get("holds"):
                x["prior_holds"] = orig["holds"]
            if orig.get("coarse"):
                x["prior_coarse"] = orig["coarse"]
            travel = orig.get("getting_there_km") or orig.get("travel")
            if travel:
                x["getting_there_km"] = travel
            x["width_m"] = {
                i: {s: a["width_m"] for s, a in table[i]["layers"].items()} for i in x["lots"]
            }
            x["depth_m"] = {
                i: {s: a["depth_m"] for s, a in table[i]["layers"].items()} for i in x["lots"]
            }
            if x["before"] in ("boundary review", "survey_only") and not x["over"]:
                x["change"] = "newly eligible"
            if (
                k.startswith("666:")
                and not x["over"]
                and x["before"] in ("highest cell beyond 5 m", "no_pixel", "floor_triage_skip")
            ):
                x["after"] = x["before"]
            if k.startswith("666:"):
                target = fill[x["lots"][0]]
                x["taxlot"] = target["lot"]
            if x.get("coarse", {}).get("upper_keep"):
                x["native_id"] = k.split(":")[1]
            if code == "NV" and x["lots"][0] in elko_keys:
                x["native_id"] = x["lots"][0].split("|")[-1]
        stats[code] = dict(Counter(x["change"] for x in d.values()))
        save(D / (code + "-diff.json"), d)
    return stats


def outcomes():
    ops = read(D / "operating.json")
    old_checks = read(old.OUT / "checks.json")["lots"]
    nv_ids = elko()
    results = {}
    shapes = {}
    for f in sorted(W.glob("*/survey/native/*/outcome")):
        x = read(f)
        if x["status"] == "pending_lidar":
            continue
        k = f.parent.name
        nv = k in nv_ids
        code = "NV" if nv else "WY"
        ids = [nv_ids[k]] if nv else k.split("+")
        table = read(D / (code + ".json"))
        m = x["measurement"]
        assert (
            m["missing"] == 0 and x["proofs"] and all(p["native"] == p["verified"] for p in x["proofs"])
        )
        for route in m["routes"].values():
            if route["line"]:
                route["line"].pop("polyline", None)
        shapes[k] = wy_geom(code, "+".join(ids))
        assert x["fit"] == gate.site_fit(shapes[k])
        status = classification(m)
        x.update(
            id=k,
            region=code,
            status=status,
            candidate=False,
            rule10="unresolved" if nv else "operating land review",
            operating={i: ops["lots"][i] for i in k.split("+")},
            layers={i: table[i]["layers"] for i in ids},
            survey_only=any(table[i]["over"] for i in ids),
        )
        if nv:
            x.update(ownership="ownership_unverified", built_on="unknown", high_value="unknown")
        else:
            x.update(
                built_on=[old_checks[i]["built_on"] for i in ids],
                high_value=[old_checks[i]["high_value"] for i in ids],
            )
        results[k] = x
    assert len(results) == 17 and all(k in results for k in elko())
    trips = last.distances(shapes)
    for k, x in results.items():
        x["getting_there_km"] = trips[k]
    save(D / "native.json", results)
    return results


def publish():
    ops = read(D / "operating.json")
    ops["alternate_layer_counts"] = {
        p.name: read(p)["count"] for p in sorted((W / "alternatives").glob("alt*"))
    }
    ops["state_land_sources"] = [
        x
        for x in read(W / "alternatives/links")
        if x.endswith(("gis-mapping-data", "ndsl-webmap/", "state-land-office/"))
    ]
    save(D / "operating.json", ops)
    stats = final_diff()
    results = outcomes()
    for code in ("NV", "WY"):
        path = D / (code + "-diff.json")
        diff_rows = read(path)
        for r in diff_rows.values():
            if "native_id" in r:
                native = results[r["native_id"]]
                r.update(
                    native_result=native["status"], native_return_m=native["measurement"]["return_m"]
                )
        save(path, diff_rows)
    cards = []
    for k, x in sorted(
        results.items(),
        key=lambda pair: (pair[1]["region"] != "WY", -pair[1]["measurement"]["return_m"]),
    ):
        m = x["measurement"]
        card = {a: v for a, v in x.items() if a not in ("proofs", "measurement", "grid")}
        card.update(
            {
                a: m.get(a)
                for a in (
                    "return_m",
                    "road_m",
                    "relief_m",
                    "steep_pct",
                    "steep_max_run_m",
                    "days",
                    "vertical_m",
                )
            }
        )
        card.update(
            exposure=m["exposure"].get("avalanche_exposure", {}).get("share_pct"),
            clear={i: v["clear"] for i, v in m["routes"].items()},
        )
        cards.append(card)
    excluded = read(wy.DOC / "summary.json")["excluded"]
    for r in read(Path("data/id102/review.json"))["cards"]:
        for x in r["sites"]:
            if x["rule10"] == gate.EXCLUDED:
                excluded.append(
                    dict(
                        id="Clearwater · " + " + ".join(map(str, x["parts"])),
                        status=gate.EXCLUDED,
                        getting_there_km=x["travel"],
                    )
                )
    assert len(excluded) == 66
    save(DOC / "summary.json", dict(stats=stats, cards=cards, excluded=excluded))
    save(D / "fixture.json", fixture())
    assert json.loads((W / "cal").read_text().splitlines()[-1]) == read(Path("data/s2p90/control.json"))
    with patch.object(wy, "W", W), patch.object(wy, "OUT", D):
        wy.meter()
    print(stats)


def state_index():
    import requests, bs4
    from urllib.parse import urljoin

    w = setup("alternatives")
    url = "https://lands.nv.gov/"

    def get(url):
        rec = dict(before=u.guard(), bytes=0)
        try:
            r = requests.get(url, timeout=25, allow_redirects=False)
            rec.update(http=r.status_code, bytes=len(r.content))
            r.raise_for_status()
            return [
                urljoin(url, x["href"])
                for x in bs4.BeautifulSoup(r.content, "html.parser").select("a[href]")
                if any(
                    s in x.get_text().lower()
                    for s in (
                        "record",
                        "parcel",
                        "mapping",
                        "inventory",
                        "gis",
                        "property",
                        "state land",
                    )
                )
                and not x["href"].startswith("mailto:")
            ]
        finally:
            with (w / "log").open("a") as f:
                print(json.dumps(rec), file=f)

    links = read(w / "links") if (w / "links").exists() else sorted(set(get(url)))
    for target in links:
        if target.endswith(("gis-mapping-data", "ndsl-webmap/", "state-land-office/")):
            print(target, get(target))
    print(links)
    save(w / "links", links)


def run(stage):
    for directory in (W, D, DOC):
        directory.mkdir(exist_ok=True, parents=True)
    if stage == "boundary":
        fixture()
        save(W / "fill", read(DOC.parent / "king101/fill.json"))
        wyoming()
        oregon()
        nv_sources()
        nevada()
        for code in ("WY", "OR", "NV"):
            diff(code)
            screen(code)
        near()
        final_diff()
    elif stage == "native":
        wy_native()
        for group in range(3):
            native(group)
        for f in list(W.glob("*/survey/native/*/outcome")):
            if read(f)["status"] == "pending_lidar" and "AttributeError" in read(f).get("reason", ""):
                recover(f.parent.name)
    elif stage == "sources":
        alternative()
        more_sources()
        state_index()
        operations()
    elif stage == "publish":
        publish()
    else:
        raise SystemExit("boundary | native | sources | publish")


if __name__ == "__main__":
    import sys

    run(sys.argv[1])
