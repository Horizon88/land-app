"""Ranked parcel follow-up. Only opaque ownership classes leave memory."""

import os, re
from pathlib import Path
from unittest.mock import patch
import snowrecon_rank_nw as nw
from snowrecon_rank_nw import n, a, e, read, save, sh, transform, np
import snowrecon_easement_labels as el
from snowrecon_top_leads import SMA

W = Path(os.getenv("INLAND_WORK", "/tmp/usa54"))
OUT = e.D / "snowrecon_us_inland"
OLD = e.D / "snowrecon_us_rank21_30"
R = {x["rank"]: x for x in read(OUT / "ranking.json")["sites"]}
IDL = (
    "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/State_Ownership/FeatureServer/0"
)


def folder(i):
    w = W / str(i)
    w.mkdir(exist_ok=True, parents=True)
    return w


def parent(i):
    name = {
        21: "mtidwy-assemblies",
        53: "pnw-sweep",
        59: "carson",
        64: "panhandle",
        65: "mtidwy-assemblies",
        66: "pnw-assemblies",
        68: "panhandle",
        69: "id-sweep",
    }[i]
    return sh.geometry.shape(
        next(x for x in read(e.DOC / name / "index.json")["rows"] if x["snowrecon_id"] == R[i]["id"])[
            "geometry"
        ]
    )


def parcels(i):
    w = folder(i)
    ids = R[i]["lots"]
    src = (
        "MT"
        if i in [25, 29, 30]
        else "ID-Kootenai" if i == 21 else "WA" if i in [53, 66] else "NV" if i == 59 else "ID"
    )
    src = {64: "ID-Bonner", 68: "ID-Bonner", 65: "ID-Clearwater"}.get(i, src)
    url, field = (nw.MT, "PARCELID") if src == "MT" else (n.w.URLS[src], n.w.KEYS[src])
    fields = {
        "ID-Bonner": ["owner1", "owner2"],
        "ID-Clearwater": ["Owner1", "Owner2"],
        "MT": ["OwnerName"],
        "ID-Kootenai": ["Name"],
        "ID": ["OWNER1", "OWNER2"],
    }.get(src, [])

    def scan(**args):
        for attr, g in nw.query(w, url, ",".join([field] + fields), **args):
            key = str(attr[field]).strip()
            if not re.fullmatch("[0-9A-Za-z-]+", key):
                raise ValueError("invalid key")
            token = tuple(n.ob.normalize(attr[k] or "") for k in fields)
            yield key, (g, token if any(token) else None)

    if i in [25, 29, 30, 21]:
        seed = dict(scan(where=field + " IN (" + ",".join(map(repr, ids)) + ")"))
        area = sh.union_all([seed[k][0] for k in ids])
    else:
        area = parent(i)
    lots = dict(scan(bounds=area.buffer(0.0002).bounds))
    missing = set(ids) - lots.keys()
    if missing:
        print(i, "unmatched", len(missing))
        return
    base = sh.union_all([lots[k][0] for k in ids])
    fwd = n.w.projector(base.centroid.x)[0]
    blocks = {}
    ledger = {}
    geo = {}
    for k, (p, t) in sorted(lots.items()):
        if not base.intersects(p):
            continue
        block = blocks.setdefault(t, len(blocks) + 1) if t else None
        links = {
            j: nw.contact(transform(fwd, p), transform(fwd, lots[j][0]))
            for j in ids
            if j != k and p.intersects(lots[j][0])
        }
        ledger[k] = dict(block=block, classification="unknown", contacts=links)
        geo[k] = sh.geometry.mapping(p)
    save(w / "geo", geo)
    save(w / "ledger", dict(source=url, parents=ids, ledger=ledger))
    save(w / "floor", nw.snow(base))
    print(i, len(geo), len(blocks), read(w / "floor")["n"], read(w / "floor")["floor_m"], flush=True)


def surface(i, geo):
    w = folder(i)
    if i in (59, 64, 68) and block_review(i)["status"] != "clear":
        raise ValueError("rule10")
    if i == 21:
        floor = read(OLD / "21.diagnostic.json")["result"]["fit"]["floor_m"]
        assert floor == 1319.7895291099082
    elif read(w / "floor")["floor_m"] is None:
        raise ValueError("no_R0_floor")
    os.environ["INLAND_RANK"] = str(i)
    setup(i)
    nw.guard()
    if not (w / "bytes").exists():
        (w / "bytes").write_text("0")
    job = n.row("block", sh.union_all(list(geo.values())))
    if i == 21:
        urls = [x["url"] for x in read(OLD / "21.windows.json")["windows"]]
        job["preferred"] = urls
        save(w / "block.json", urls)
    save(w / "jobs", {"block": job})
    e.acquire("block")
    print(i, read(w / "block.info")["missing"], flush=True)


def setup(i):
    nw.W = W
    e.WORK = folder(i)
    e.guard = nw.guard
    e.setup()
    n.LIMIT = 2**31 - 100 * 2**20


if os.getenv("INLAND_RANK"):
    setup(int(os.environ["INLAND_RANK"]))


def koot():
    i = 21
    w = folder(i)
    keys = read(OLD / "21.layouts.json")["details"]
    geo = {k: p for k, p in nw.geometry(w).items() if k in keys}
    surface(i, geo)


def layers(i):
    w = folder(i)
    if not (w / "geo").exists():
        return
    geo = nw.geometry(w)
    area = sh.union_all(list(geo.values()))
    box = area.envelope.buffer(0.001)
    jobs = {"pad": (nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL")}
    if i in [21, 29, 30, 64, 65, 68, 69]:
        jobs["sma"] = (SMA, "ADMIN_AGENCY_CODE", "1=1")
    if i in [21, 64, 65, 68, 69]:
        jobs["idl"] = (IDL, "OBJECTID", "1=1")
    if i in [25, 29, 30]:
        jobs["state"] = (nw.STATE, "OBJECTID", "1=1")
    if i == 25:
        for layer in ["MT", "NCED"]:
            jobs[layer] = (*el.SOURCES[layer], "1=1")
    for name, (url, fields, where) in jobs.items():
        if (w / name).exists():
            continue
        try:
            rows = []
            for attrs, p in nw.query(w, url, fields, where, box.bounds):
                g = p.intersection(box)
                if not g.is_empty:
                    rows.append(
                        dict(
                            forest=attrs.get("Mang_Name") == "USFS"
                            or attrs.get("ADMIN_AGENCY_CODE") in ("FS", "USFS"),
                            geometry=sh.geometry.mapping(g),
                        )
                    )
            save(w / name, rows)
            print(i, name, len(rows), flush=True)
        except Exception as ex:
            print(i, name, type(ex).__name__, flush=True)


def eligible(i):
    w = folder(i)
    d = read(w / "ledger")
    keys = d["parents"]
    led = d["ledger"]
    return {
        k: p
        for k, p in nw.geometry(w).items()
        if k in keys
        or any(
            b["connected"] and led[k]["block"] and led[k]["block"] == led[j]["block"]
            for j, b in led[k]["contacts"].items()
        )
    }


def wa(i):
    w = folder(i)
    setup(i)
    assert read(w / "floor")["floor_m"] is not None
    nw.survey(str(i))
    for item in read(w / "dem")["items"]:
        nw.tile(str(i), item)
    nw.grid(w, eligible(i))


def missoula_sma():
    # Retrieve the non-private features selected by the two envelope queries individually.
    w = folder(29)
    for oid in [27, 462]:
        d = nw.fetch(
            w,
            SMA + "/query",
            dict(
                f="geojson",
                returnZ="false",
                returnM="false",
                where=f"OBJECTID={oid}",
                outFields="ADMIN_AGENCY_CODE",
                outSR=4326,
            ),
            100000000,
        )
        assert len(d["features"]) == 1 and d["features"][0]["properties"]["ADMIN_AGENCY_CODE"] in (
            "BLM",
            "USFS",
        )
        for i in [29, 30]:
            p = nw.geometry(folder(i))[R[i]["lots"][0]]
            save(
                folder(i) / str(oid),
                [
                    dict(
                        geometry=sh.geometry.mapping(
                            sh.make_valid(
                                sh.clip_by_rect(
                                    sh.geometry.shape(x["geometry"]), *p.buffer(0.001).bounds
                                )
                            )
                        )
                    )
                    for x in d["features"]
                ],
            )


def zones(i):
    w = folder(i)
    p = parent(i)
    base = n.w.URLS["ID-Bonner"].split("Cadastral_Public")[0]
    results = {}
    for service, field in [
        ("ZoningLanduse_Public/MapServer/2", "zonedesc"),
        ("Cadastral_Public/MapServer/3", "subdivision_name"),
    ]:
        url = base + service
        try:
            hits = [
                str(a[field])
                for a, g in nw.query(w, url, field, bounds=p.bounds)
                if p.intersection(g).area
            ]
            results[url] = dict(
                hits=len(hits), resort_flag=any(re.search("resort|ski|club", v, re.I) for v in hits)
            )
        except Exception as ex:
            results[url] = dict(unavailable=type(ex).__name__)
    save(w / "zones", results)


def osm(i):
    p = parent(i)
    w = folder(i)
    x, y, X, Y = p.buffer(0.05).bounds
    box = f"({y},{x},{Y},{X})"
    query = (
        "[out:json][timeout:25];("
        + "".join(
            f"nwr[{k}={v}]{box};"
            for k, v in [("landuse", "winter_sports"), ("leisure", "resort"), ("site", "piste")]
        )
        + ");out geom;"
    )
    url = "https://overpass-api.de/api/interpreter"
    try:
        rows = nw.fetch(w, url, dict(data=query))
        assert "remark" not in rows
        hits = 0
        other = 0
        for row in rows["elements"]:
            pts = [(x["lon"], x["lat"]) for x in row.get("geometry", [])]
            if len(pts) > 3 and pts[0] == pts[-1]:
                hits += int(sh.make_valid(sh.Polygon(pts)).intersects(p))
            else:
                other += 1
        save(
            w / "osm",
            dict(url=url, features=len(rows["elements"]), intersecting_polygons=hits, unresolved=other),
        )
    except Exception as ex:
        save(w / "osm", dict(url=url, unavailable=type(ex).__name__))


def id_osm(ids=(64, 68), source=None):
    import osmium, hashlib

    path = source or Path.home() / ".cache/snowrecon/us-controls/idaho.pbf"
    out = {
        i: dict(
            features=0,
            intersecting_polygons=0,
            piste_members=0,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for i in ids
    }
    ps = {i: parent(i) for i in out}
    factory = osmium.geom.WKBFactory()

    class Areas(osmium.SimpleHandler):
        def relation(self, r):
            if r.tags.get("site") == "piste":
                refs.update(m.ref for m in r.members if m.type == "w")

        def way(self, r):
            if r.id in refs and len(r.nodes) > 1:
                g = sh.from_wkb(factory.create_linestring(r))
                for i, p in ps.items():
                    out[i]["piste_members"] += int(g.intersects(p))

        def area(self, r):
            if (
                r.tags.get("landuse") != "winter_sports"
                and r.tags.get("leisure") != "resort"
                and r.tags.get("site") != "piste"
            ):
                return
            g = sh.make_valid(sh.from_wkb(factory.create_multipolygon(r)))
            for i, p in ps.items():
                out[i]["features"] += 1
                out[i]["intersecting_polygons"] += int(g.intersects(p))

    refs = set()

    class Relations(osmium.SimpleHandler):
        def relation(self, r):
            if r.tags.get("site") == "piste":
                refs.update(m.ref for m in r.members if m.type == "w")

    Relations().apply_file(str(path))
    Areas().apply_file(str(path), locations=True)
    for i, r in out.items():
        save(folder(i) / "pbf", r)
        print(i, r)


def shapes(w, key):
    return [sh.geometry.shape(x["geometry"]) for x in read(w / key)]


def combinations(i):
    geo = eligible(i)
    led = read(folder(i) / "ledger")["ledger"]
    roots = R[i]["lots"]
    graph = {
        k: {
            j
            for j in geo
            if j != k
            and led[k]["block"]
            and led[k]["block"] == led[j]["block"]
            and nw.connection([k, j], geo)["connected"]
        }
        for k in geo
    }
    return {
        n.key(g): sh.union_all([geo[k] for k in g])
        for g in n.ob.groups(graph, roots)
        if sh.union_all([geo[k] for k in g]).geom_type == "Polygon"
    } | {n.key(roots): sh.union_all([geo[k] for k in roots])}


def park():
    w = folder(25)
    old = read(OLD / "25.layouts.json")
    d = read(w / "ledger")
    led = d["ledger"]
    block = led[d["parents"][0]]["block"]
    geo = {k: g for k, g in nw.geometry(w).items() if led[k]["block"] == block}
    p = sh.union_all(list(geo.values()))
    hits = {k: [(g, {}) for g in shapes(w, k)] for k in ["MT", "NCED"]}
    hits["PAD-US"] = list(el.top.pad(w, "MT", "Easement", p))

    def cover(g):
        layers = {k: el.coverage(g, v) for k, v in hits.items()}
        return el.label(layers, True)

    result = dict(lots={k: cover(g) for k, g in geo.items()}, layouts={})
    graph = {k: {j for j in geo if j != k and nw.connection([k, j], geo)["connected"]} for k in geo}
    for ids in sorted(n.ob.groups(graph)):
        k = n.key(ids)
        g = sh.union_all([geo[x] for x in ids])
        if g.geom_type != "Polygon":
            continue
        c = cover(g)
        result["layouts"][k] = dict(
            coverage=c,
            terrain=old["rows"].get(k, {}).get("status"),
            source="25.layouts.json" if k in old["rows"] else None,
        )
    save(w / "coverage", result)
    print(
        len(result["layouts"]),
        min(v["coverage"]["percentage"] for v in result["layouts"].values()),
        [(k, v["percentage"]) for k, v in result["lots"].items()],
    )


def measure(i):
    setup(i)
    w = folder(i)
    root = n.key(R[i]["lots"])
    groups = combinations(i)
    meta = read(w / "block.info")
    z = np.load(w / "block.npy", mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    t = a.Affine(1, 0, x, 0, -1, Y)
    geo = eligible(i)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    if i == 21:
        assert meta["sha256"] == read(OLD / "21.windows.json")["sha256"]
        info = read(OLD / "21.layouts.json")["details"]
        clipped = geo
    else:
        save(w / "state", read(w / "idl") if (w / "idl").exists() else [])
        clipped, info = nw.private(w, geo, z, t)
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, sh.geometry.mapping(g)] for k, g in groups.items()])],
    )
    rows = {}
    for key in sorted(groups, key=lambda k: (k.count("+"), k)):
        ids = key.split("+")
        f = w / (key + ".result")
        if f.exists():
            rows[key] = read(f)
            continue
        depth = max(info[j]["depth_m"] for j in ids)
        if i == 21 and key == root:
            r = dict(read(OLD / "21.diagnostic.json")["result"], source="#475 21.diagnostic.json")
        elif i == 69 and key == root:
            old = next(
                r
                for r in read(e.D / "snowrecon_us_lidar_pending_west.json")["rows"]
                if r["site"] == root
            )
            r = dict(
                status="fails_on_lidar",
                source="data/snowrecon_us_lidar_pending_west.json",
                evidence_id=old["evidence_id"],
                misses=old["lidar_check"]["misses"],
            )
        elif depth > 5:
            r = dict(status="boundary_review", depth_m=depth)
        elif len(ids) > 3:
            r = dict(status="reserve", reason="above preferred 1–3 lots")
        else:
            nw.guard()
            g = sh.union_all([clipped[j] for j in ids])
            if i == 21:
                fit = read(OLD / "21.diagnostic.json")["result"]["fit"]
                with patch.object(nw, "snow", lambda _: fit):
                    r = nw.measure(w, key, g, z, t, roads)
            else:
                r = nw.measure(w, key, g, z, t, roads)
        r["getting_there_km"] = n.travel(access, key)
        rows[key] = r
        save(f, r)
        print(i, key, r["status"], r.get("return_m"), flush=True)
    save(w / "result", dict(details=info, layouts=rows, grid=meta))


def missoula(i):
    w = folder(i)
    g = nw.geometry(w)[R[i]["lots"][0]]
    fwd = n.w.projector(g.centroid.x)[0]
    p = transform(fwd, g)
    out = {}
    led = read(w / "ledger")["ledger"]
    public = [v for k, v in nw.geometry(w).items() if led[k]["classification"] == "government"]
    for name, parts in [
        ("DNRC government neighbours", public),
        ("PAD-US", shapes(w, "pad")),
        ("BLM SMA", shapes(w, "27") + shapes(w, "462")),
        ("MT public cadastral", shapes(w, "state")),
    ]:
        cut = transform(fwd, g.intersection(sh.union_all(parts)))
        hit = n.ob.overlap(p, cut)
        width = 0.0
        if hit:
            for part in sh.get_parts(cut):
                if part.area:
                    lo, hi = 0.0, max(part.bounds[2] - part.bounds[0], part.bounds[3] - part.bounds[1])
                    while hi - lo > 0.000001:
                        mid = (lo + hi) / 2
                        if part.buffer(-mid, quad_segs=128).is_empty:
                            hi = mid
                        else:
                            lo = mid
                    width = max(width, 2 * lo)
        depth = hit["max_depth_m"] if hit else 0
        out[name] = dict(
            area_m2=cut.area,
            depth_m=depth,
            width_m=width,
            status="boundary_review" if depth > 5 or width > 5 else "strip" if hit else "no_overlap",
        )
    save(w / "overlap", out)
    print(i, out)


def classes(i):
    from snowrecon_dd_west import classify

    w = folder(i)
    d = read(w / "ledger")
    led = d["ledger"]
    src = {21: "ID-Kootenai", 64: "ID-Bonner", 65: "ID-Clearwater", 68: "ID-Bonner", 69: "ID"}.get(
        i, "MT"
    )
    field = n.w.KEYS[src] if src != "MT" else "PARCELID"
    tokens = {
        "ID-Bonner": ["owner1", "owner2"],
        "ID-Clearwater": ["Owner1", "Owner2"],
        "MT": ["OwnerName"],
        "ID-Kootenai": ["Name"],
        "ID": ["OWNER1", "OWNER2"],
    }[src]
    where = field + " IN (" + ",".join(map(repr, led)) + ")"
    for attr, p in nw.query(w, d["source"], ",".join([field] + tokens), where):
        k = str(attr[field]).strip()
        if k in led:
            led[k]["classification"] = classify(" ".join(attr[t] or "" for t in tokens))
    save(w / "ledger", d)
    print(i, set(x["classification"] for x in led.values()))


def block_review(i):
    w = folder(i)
    zones = (
        read(w / "zones")
        if i != 59
        else {"carson.org and gis.carson.org": dict(unavailable="ConnectionError")}
    )
    return dict(
        status="rule10_unresolved",
        osm=read(w / "pbf"),
        zones=zones,
        affiliation="unknown",
        reason=(
            "No verified county zoning or subdivision layers"
            if i == 59
            else "No mapped resort hit. Parent company and club affiliation unverified."
        ),
    )


def best(rows, root):
    if rows[root].get("assessment") in ("pass", "discretion"):
        return root
    completed = [k for k, r in rows.items() if r.get("assessment")]
    if not completed:
        return root
    return max(
        sorted(completed),
        key=lambda k: (
            rows[k]["assessment"] == "pass",
            rows[k]["assessment"] == "steep terrain review",
            rows[k]["assessment"] == "discretion",
            rows[k]["return_m"],
            -k.count("+"),
        ),
    )


def site(i):
    w = folder(i)
    entry = R[i]
    root = n.key(entry["lots"])
    d = read(w / "ledger")
    led = d.pop("ledger")
    blocks = {led[k]["block"] for k in entry["lots"] if led[k]["block"]}
    for k, v in led.items():
        v["reason"] = (
            "parent"
            if k in entry["lots"]
            else (
                "corner only"
                if not any(x["connected"] for x in v["contacts"].values())
                else (
                    "ownership unverified"
                    if not v["block"]
                    else (
                        "different block"
                        if v["block"] not in blocks
                        else (
                            "same block edge"
                            if k in eligible(i)
                            else "same block touches only other block"
                        )
                    )
                )
            )
        )
    d.update(contacts=led, root=root, fit=read(w / "floor"))
    prior = nw.prior(entry["id"])
    if i < 50:
        prior = {k: "done in #475 · " + str(i) + ".layouts.json" for k in prior}
        prior["contacts"] = "done in #475 · " + next(OLD.glob(str(i) + "-*.json")).name
        prior["follow_up"] = {
            21: "gap · published floor comparisons",
            25: "gap · per-layout easements",
            29: "gap · source boundaries",
            30: "gap · source boundaries and partial surface",
        }[i]
    if i == 30:
        for key in ("parent_lidar", "best_lidar", "steep", "exposure"):
            prior[key] = "gap · #475 incomplete surface"
    if i == 69:
        prior["parent_lidar"] = "done · data/snowrecon_us_lidar_pending_west.json · " + root
    d["before"] = prior
    if i == 21:
        d["idl_features"] = len(read(w / "idl"))
        d["prior_blocks"] = "#475 · 21-ID-Kootenai.json"
    if i in [59, 64, 68]:
        d["rule10"] = block_review(i)
        d["outcome"] = "rule10_unresolved"
    elif i in [29, 30]:
        d.update(outcome="boundary_review", overlaps=read(w / "overlap"))
    elif i == 25:
        c = read(w / "coverage")
        for key, t in read(w / "travel").items():
            c["layouts"][key]["getting_there_km"] = t
        minimum = min(x["coverage"]["percentage"] for x in c["layouts"].values())
        assert minimum >= 5
        d.update(outcome="no_easement_free_layout", minimum_pct=minimum, coverage=c)
    else:
        data = read(w / "result")
        rows = data["layouts"]
        k = best(rows, root)
        d.update(data, best=k, outcome=rows[k].get("assessment", rows[k]["status"]))
    return d


def lines(i, d):
    root = d["root"]
    fit = d["fit"]
    out = [
        f"Parcel review · frozen rank {i} · {len(d['contacts'])-len(d['parents'])} neighbours. 15–25° terrain comparison, separate from live CR-B scoring."
    ]
    if i == 21:
        out += [
            "Two corporate blocks. No connected alternative reaches 150 m. The four-lot parent qualifies for terrain discretion only on the published 1319.7895291099082 m floor.",
            "48N01E215000 ties the return but supplies only 1.959046535414374 days. 48N01E280100 needs boundary review at 5.283088533034221 m depth.",
        ]
    if i == 25:
        c = d["coverage"]
        out += [
            f"Parent · {c['layouts'][root]['coverage']['easement_label']} · {c['layouts'][root]['coverage']['percentage']}% mapped. Terms unknown.",
            f"No layout under 5% across {len(c['layouts'])} connected layouts. Minimum {d['minimum_pct']}% by largest single layer.",
        ]
    if i in [29, 30]:
        out.append(
            "Boundary review. A narrow overlap on one map cannot clear a wider overlap on another."
        )
        for layer, x in d["overlaps"].items():
            out.append(f"{layer} · depth {x['depth_m']} m · width {x['width_m']} m · {x['area_m2']} m².")
    if "rule10" in d:
        out.append(
            "Resort or club review unresolved. "
            + d["rule10"]["reason"]
            + ". No new terrain measurement."
        )
    if fit["floor_m"] is None:
        out.append(f"No fresh R0 floor · {fit['n']} stations · r² {fit['r2']}.")
    else:
        out.append(f"Parent R0 floor {fit['floor_m']} m · {fit['n']} stations.")
    if "layouts" in d:
        for k in dict.fromkeys([root, d["best"]]):
            r = d["layouts"][k]
            out.append(("Parent " if k == root else "Comparison ") + k)
            if r.get("missing"):
                out.append(f"Pending lidar · {r['missing']} of {r['required']} required cells missing.")
            elif "return_m" in r:
                out.append(
                    f"Return {r['return_m']} m · margin {r['margin_m']} m against 150 m · road gap {r['road_m']} m."
                )
                if "days" in r:
                    out.append(f"Vertical above floor {r['vertical_m']} m · capacity {r['days']} days.")
                exp = r["exposure"].get("avalanche_exposure")
                out.append(
                    f"Above 35° · {r['steep_pct']}% · longest {r['steep_max_run_m']} m. Cat and return "
                    + (
                        "clear."
                        if all(r["routes"][j]["clear"] for j in ["cat", "return"])
                        else "clearance unverified."
                    )
                )
                if exp:
                    out.append(
                        f"Terrain exposure above return {exp['area_m2']} m². No avalanche forecast."
                    )
            elif "misses" in r:
                out.append(
                    f"Existing lidar shortfall · {-r['misses']['intermediate']} m on return, {-r['misses']['capacity']} days on capacity."
                )
            elif "depth_m" in r:
                out.append(f"Boundary review · depth {r['depth_m']} m.")
            high = max(
                (d["details"][lot]["high"] for lot in k.split("+") if d["details"][lot]["high"]),
                key=lambda x: x["elevation_m"],
                default=None,
            )
            if high:
                out.append(
                    f"Forest edge on {high['lot']} · {high['elevation_m']} m elevation at {high['distance_m']} m from mapped forest."
                )
            if k != root:
                t = r["getting_there_km"]
                out.append(
                    f"Getting there · airstrip {t['strip']} km · public {t['public']} km · airline {t['airline']} km · major {t['major']} km · town {t['town']} km · city 50k {t['city50k']} km · city 100k {t['city100k']} km."
                )
    if i in [53, 59, 66]:
        out.append("Ownership unverified. No same-owner extension inferred.")
    out.append(
        "No new lead. Ownership class, sale status, winter access, assessed value, buildings, deed limits and resort affiliation require verification before promotion."
    )
    return out


def publish():
    nw.W = W
    sites = {v["id"]: site(i) for i, v in R.items()}
    travel = read(e.DOC.parent / "snowrecon_access.json")
    handoff = {}
    runs = {}
    for i, x in R.items():
        uid = x["id"]
        s = sites[uid]
        w = folder(i)
        s["getting_there_km"] = n.travel(travel, uid)
        for k, r in s.get("layouts", {}).items():
            added = sorted(set(k.split("+")) - set(x["lots"]))
            if added:
                handoff[k] = dict(
                    parent=uid, added=added, status=r["status"], getting_there_km=r["getting_there_km"]
                )
        if i == 25:
            for k, r in s["coverage"]["layouts"].items():
                added = sorted(set(k.split("+")) - set(x["lots"]))
                if added:
                    handoff[k] = dict(
                        parent=uid,
                        added=added,
                        status="easement review",
                        getting_there_km=r["getting_there_km"],
                    )
        run = nw.logs(w)
        run["window_reservation"] = int((w / "bytes").read_text()) if (w / "bytes").exists() else 0
        assert run["bytes"] + run["window_reservation"] <= 2**31
        runs[uid] = run
    save(OUT / "sites.json", sites)
    save(OUT / "handoff.json", handoff)
    save(
        OUT / "sources.json",
        dict(
            runs=runs,
            tiles={p.stem + ".tif": read(p) for p in W.glob("*.proof")},
            finish_free=nw.guard(),
        ),
    )
    save(e.DOC / "inland.json", {x["id"]: lines(i, sites[x["id"]]) for i, x in R.items()})


def park_access():
    w = folder(25)
    geo = nw.geometry(w)
    keys = read(w / "coverage")["layouts"]
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [
            (
                "audit",
                [
                    [k, None, None, sh.geometry.mapping(sh.union_all([geo[j] for j in k.split("+")]))]
                    for k in keys
                ],
            )
        ],
    )
    save(w / "travel", {k: n.travel(data, k) for k in keys})


def replay(nevada):
    """Rebuild this dated audit in fresh scratch. Stop on drift before publishing."""
    nw.W = W
    W.mkdir(parents=True, exist_ok=True)
    if any(W.iterdir()):
        raise ValueError("Set INLAND_WORK to an empty scratch directory")
    pinned = read(OUT / "sites.json")
    for i in R:
        parcels(i)
        w = folder(i)
        if i not in (53, 59, 66):
            classes(i)
        recorded = pinned[R[i]["id"]]
        ledger = read(w / "ledger")["ledger"]
        expected = {
            k: {key: v for key, v in row.items() if key != "reason"}
            for k, row in recorded["contacts"].items()
        }
        if ledger != expected or read(w / "floor") != recorded["fit"]:
            raise ValueError(
                f"Rank {i} parcels or floor changed. Review before reusing the prior result."
            )
        if i in (59, 64, 68):
            if i != 59:
                zones(i)
            continue
        layers(i)
        if i in (21, 65, 69) and not (w / "idl").is_file():
            raise ValueError("IDL layer unavailable")
    id_osm()
    id_osm([59], nevada)
    for i in (59, 64, 68):
        assert block_review(i) == pinned[R[i]["id"]]["rule10"]
    missoula_sma()
    for i in (29, 30):
        missoula(i)
    park()
    park_access()
    for i in (21, 53, 65, 66, 69):
        if i == 21:
            koot()
        elif i in (53, 66):
            wa(i)
        else:
            surface(i, eligible(i))
        measure(i)
    for i in R:
        got = site(i)
        prior = pinned[R[i]["id"]]
        assert lines(i, got) == lines(i, prior), f"Rank {i} comparison changed"
    publish()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nevada-pbf", type=Path, required=True)
    replay(parser.parse_args().nevada_pbf)
