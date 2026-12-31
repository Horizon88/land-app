"""Park exact-pair handoff and Bitterroot named-feature search."""

import sys
import hashlib
from pyproj import Transformer
import snowrecon_ravalli75 as prev
from snowrecon_ravalli75 import a, b, rb, n, edge, read, save, sh, transform, gate

W = edge.ROOT / ".west/park77"
DOC = b.DOC.parent / "park77"
OUT = b.OUT.parent / "snowrecon_us_park77"
PAIR = "MT-5AFE18405C883598"
FSE = "FSE-13-MT-40F05849CEF88824"


def zero():
    f = read(prev.OUT / "followup.json")
    g = f["grid"]
    bbox = Transformer.from_crs(g["epsg"], 4326, always_xy=True).transform_bounds(
        *g["bounds"]
    )
    assert sh.box(-112.829, 46.972, -112.821, 46.978).covers(sh.box(*bbox))
    resp = rb.checked(
        "https://tnmaccess.nationalmap.gov/api/v1/products",
        params=dict(
            datasets="Digital Elevation Model (DEM) 1 meter",
            bbox="-112.829,46.972,-112.821,46.978",
            outputFormat="JSON",
            max=500,
        ),
        timeout=60,
    )
    resp.raise_for_status()
    j = resp.json()
    urls = sorted({x["downloadURL"] for x in j["items"]})
    print(j["total"], urls, flush=True)
    assert (
        urls
        and len(j["items"]) == j["total"]
        and set(urls) <= {x["url"] for x in g["windows"]}
    )
    i, pid, kind, token, public, geom = next(a.getlots("WY", [f["wy_object"]]))
    assert pid == "09480600806001"
    q = edge.polygon(transform(edge.xy, sh.geometry.shape(geom)))
    _, pad = a.private("WY", q)
    print(kind, public, pad, q.area)
    save(
        OUT / "closure.json",
        dict(
            layout=f["layout"],
            status="pending_lidar_final (167996 cells; sources checked)",
            grid=g,
            query=resp.url,
            products=urls,
            wy=dict(
                object=i,
                pid=pid,
                blm_query="http_500 (2 attempts)",
                fallback="PADUS4_0Fee_State_WY",
                area_m2=q.area,
                public_overlap=pad,
                cadastral_public=public,
                kind=kind,
            ),
        ),
    )


def park():
    v = read(b.DOC / "report.json")["layouts"][PAIR]
    save(W / "layouts", {PAIR: dict(state="MT", lots=v["lots"])})
    prev.cad()


def gazetteer():
    import csv, io, zipfile

    url = "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_MT_Text.zip"
    file = W / "gnis.zip"
    if not file.exists():
        resp = rb.checked(url, timeout=60)
        resp.raise_for_status()
        file.write_bytes(resp.content)
    with zipfile.ZipFile(file).open("Text/DomesticNames_MT.txt") as src:
        rows = [
            v
            for v in csv.DictReader(io.TextIOWrapper(src, "utf-8-sig"), delimiter="|")
            if v["feature_name"] in ("Ward Mountain", "Bear Creek")
            and v["state_name"] == "Montana"
            and v["county_name"] == "Ravalli"
        ]
    save(
        OUT / "gnis.json",
        dict(
            source=url,
            sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
            features=rows,
        ),
    )


def points():
    return {
        v["feature_id"]: sh.Point(
            *edge.xy(float(v["prim_long_dec"]), float(v["prim_lat_dec"]))
        )
        for v in read(OUT / "gnis.json")["features"]
    }


def terrain():
    r = b.r
    with prev.patch.object(r, "OUT", W):
        r.schedule()
    jobs = {}
    for key, v in read(W / "schedule").items():
        x, y = map(int, key.split("_"))
        q = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
        if any(q.distance(p) <= 10000 for p in points().values()):
            jobs[key] = v
            assert all(r.source(tile).exists() for tile in v), v
    save(W / "schedule", jobs)
    r.run()


def corridors():
    anchors = points()
    rows = {}
    fs = []
    assert len(read(W / "schedule")) == len(list((W / "windows").iterdir()))
    _, public = a.surfaces("MT")
    for key in sorted(read(W / "schedule")):
        for v in read(W / "windows" / key)["paths"]:
            if v["state"] != "MT":
                continue
            f = b.feature(v)
            line = transform(edge.xy, sh.geometry.shape(f["geometry"]))
            pt = sh.Point(line.coords[-1])
            ids = {
                k: p.distance(pt) for k, p in anchors.items() if p.distance(pt) <= 10000
            }
            if not ids:
                continue
            rank = gate.shortlist(v["drop_m"], b.r.CAL["corridor"]["calibration"])
            assert rank["keep"]
            outside = line.difference(a.clip(public, line)).length
            rows[v["id"]] = dict(v, **rank, features_m=ids, outside_public_m=outside)
            if outside > 0:
                fs.append(f)
    save(W / "lines", fs)
    save(W / "corridors", rows)
    print(len(rows), len(fs), flush=True)
    b.query(fs)


def roots():
    from snowrecon_dd_mt import classify

    ids = {}
    for f in read(W / "lines"):
        for i, z in read(W / "checks" / f["properties"]["id"])["parcels"].items():
            if z["reason"] in ("candidate", "less than half and no base"):
                ids[i] = z["pid"]
    g = {}
    tokens = {}
    cases = prev.scope()
    for batch in a.chunks(sorted(ids), 60):
        for i, pid, kind, token, pub, geom in a.getlots("MT", batch):
            assert ids[i] == pid and token and not pub
            p = edge.polygon(transform(edge.xy, sh.geometry.shape(geom)))
            g[i] = dict(
                original=p.wkb_hex,
                pid=pid,
                block=tokens.setdefault(token, len(tokens) + 1),
                recorded_class=classify(token[0]),
                citations=[k for k, v in cases.items() if pid in v],
            )
    save(W / "base", g)
    save(W / "sources", {i: dict(objects=[i]) for i in g if not g[i]["citations"]})
    print(len(g), flush=True)
    with prev.patch.object(prev, "focus", lambda: set(read(W / "sources"))):
        prev.adjacency()


def bitterroot():
    # Restrict PAD-US to the named unit even though the regional index contains other forests.
    with prev.patch.dict(a.NAMES, MT=["Bitterroot"]):
        polygons, mask, _ = a.fee("MT")
    return sh.STRtree(sh.get_parts(polygons[mask]))


def pad():
    g = read(W / "MT.geo")
    nf = bitterroot()
    inv = {}
    for i, v in g.items():
        q = sh.from_wkb(v["original"])
        p, z = a.private("MT", q)
        gap = p.distance(nf.geometries[nf.nearest(p)])
        v["private"] = p.wkb_hex
        inv[i] = dict(pad=z, gap_m=gap)
        f = prev.fit(p)
        if f["status"] != "no_R0_floor":
            print(i, v["pid"], gap, z["width_m"], f["status"], flush=True)
    save(W / "MT-inventory.json", inv)
    save(W / "MT.geo", g)


SMA = "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/Surface_Management_Agency_WesternUS/FeatureServer/0"


def layers():
    ids = sorted(read(W / "active"), key=lambda i: not i.startswith("35551"))
    assert set(ids) <= set(read(W / "MT-inventory.json"))
    with prev.patch.object(a.m.top, "SMA", SMA), prev.patch.object(
        a, "OUT", W
    ), prev.ThreadPoolExecutor(3) as pool:
        list(pool.map(a.layer_check, [("MT", i) for i in ids]))


def handoff():
    old = read(b.DOC / "report.json")
    v = old["layouts"][PAIR]
    screen = read(W / "screen")
    ref = read(W / "match")
    lots = v["lots"]
    flags = read(DOC.parent / "lot-flags/lots.json")["lots"]
    assert sorted(screen["lots"]) == lots
    for i, row in screen["lots"].items():
        row.update(
            read(W / "cos")[i],
            cadastral=ref["lots"][i],
            built_on=flags[i]["built_on"],
            high_assessed_value=flags[i]["high_assessed_value"],
        )
        assert row["cadastral"] == dict(match="no_match", inside=False) and not any(
            (
                row["operating_name"],
                row["irs_categories"],
                row["subdivision"],
                row["cos"],
            )
        )
    screen.update(
        reference={k: v for k, v in ref.items() if k != "lots"},
        method="Full mailing tuple and entity against operating polygons and Yellowstone Club controls. OpenSkiMap triggers only.",
        status="unresolved (official boundary or Edmund mapped-distance confirmation required)",
    )
    dd = read(DOC.parent / "top-leads" / (FSE + ".json"))
    label = read(DOC.parent / "easement-labels/labels.json")[FSE]
    assert (
        sorted(dd["lots"]) == sorted(label["lots"]) == lots and dd["owners_count"] == 1
    )
    assert dd["travel_km"] == v["getting_there_km"]
    legal = {
        i: {
            k: r[k]
            for k in [
                "patent_search",
                "patent_terms",
                "deed",
                "recorder",
                "exchange",
                "exchange_terms",
                "state_search",
                "mineral_pct",
            ]
        }
        for i, r in dd["lots"].items()
    }
    road = dd["access"]
    chain = [
        dict(
            segment=c["segment"],
            length_m=c["length_m"],
            lots=[i for i in c["lots"] if i != "99999999999999999"],
            land=c["land"],
            rights=c["rights"],
            winter=c["winter"],
        )
        for c in road["crossings"]
    ]
    record = dict(
        id=FSE,
        layout=PAIR,
        lots=lots,
        rule10=screen,
        rule7=dict(
            checked_on=dd["checked_on"],
            checks=dd["checks"],
            owners_count=1,
            land=legal,
            GLO=dd["pending_retry"],
            easement=label,
            approach_m=road["total_m"],
            crossings=chain,
            winter=read(DOC.parent / "county-roads/cards.json")[FSE],
            sale=dd["listing"],
            packet=dd["county_packet"],
            sent=False,
        ),
        neighbours={i: old["rings"]["MT"][i]["neighbours"] for i in v["objects"]},
        getting_there_km=v["getting_there_km"],
        lidar=v["lidar"],
        comparison=v["comparison"],
        claim=False,
        promote=False,
    )
    save(DOC / "handoff.json", record)


def classify():
    g = read(W / "MT.geo")
    inv = read(W / "MT-inventory.json")
    active = read(W / "active")
    ledger = {}
    graph = {}
    private = {}
    nf = bitterroot()
    for i, v in g.items():
        ring = read(W / "MT.work" / (i + ".ring"))
        for z in ring.values():
            z.pop("shape", None)
        row = ledger[i] = dict(
            pid=v["pid"],
            block=v["block"],
            neighbours=ring,
            citations=v.get("citations", []),
            pad=inv[i],
        )
        if i not in active:
            continue
        d = a.land("MT", i)
        p = private[i] = sh.from_wkb(d["private"])
        gap = p.distance(nf.geometries[nf.nearest(p)])
        sma = d["sma_forest_m"]
        row.update(
            sources=d["sources"],
            pad_m=gap,
            sma_m=sma,
            permitted=a.m.permitted(d["sources"]),
            forest=gap <= 5 and sma is not None and sma <= 5,
        )
        graph[i] = {
            j for j, z in ring.items() if j in active and z["reason"] == "same block"
        }
    save(W / "ledger", ledger)
    plans = {}
    shapes = {}
    jobs = {}
    groups = gate.same_owner(
        graph, {i: v["block"] for i, v in g.items()}, set(read(W / "sources"))
    )
    for group in groups:
        if len(group) > 3:
            continue
        lots = sorted(g[i]["pid"] for i in group)
        key = edge.bid("MT", lots)
        parts = sorted(
            sh.get_parts(sh.union_all([private[i] for i in group])),
            key=lambda p: -p.area,
        )
        main = parts[0]
        continuous = all(main.intersection(private[i]).area > 0 for i in group)
        p = main if continuous else sh.union_all(parts)
        f = prev.fit(p)
        good = all(ledger[i]["permitted"] for i in group)
        forest = any(ledger[i]["forest"] for i in group)
        reason = (
            "disconnected after clipping"
            if not continuous
            else (
                "boundary review"
                if not good
                else (
                    "forest contact not confirmed on both layers"
                    if not forest
                    else "queued"
                )
            )
        )
        shapes[key] = sh.geometry.mapping(transform(edge.ll, p))
        plans[key] = dict(
            site=key,
            objects=group,
            lots=lots,
            state="MT",
            fit=f,
            boundary_ok=good,
            forest=forest,
            reason=reason,
            claim=False,
            promote=False,
            grid=key,
            fragments=[dict(area_m2=q.area, gap_m=main.distance(q)) for q in parts[1:]],
        )
        if reason == "queued":
            jobs[key] = n.row(key, sh.geometry.shape(shapes[key]))
    for k, v in [("jobs", jobs), ("layouts", plans), ("shapes", shapes)]:
        save(W / k, v)
    print(
        len(plans),
        len(jobs),
        b.Counter(v["fit"]["status"] for v in plans.values()),
        flush=True,
    )


def lidar():
    prev.acquire()
    prev.measure()


def travel():
    save(W / "cluster-shapes", {})
    prev.travel()


def resort():
    import os

    d = W / "resort"
    d.mkdir(exist_ok=True)
    if not (d / "areas").exists():
        os.link(W / "areas", d / "areas")
    jobs = read(W / "jobs")
    save(d / "layouts", {k: v for k, v in read(W / "layouts").items() if k in jobs})
    with prev.patch.object(prev, "W", d):
        prev.init()
        prev.cad()
    prev.init()


def catalog():
    for zone in (45, 46):
        group = {
            k: v
            for k, v in read(W / "jobs").items()
            if int(sh.geometry.shape(v["geometry"]).centroid.y) == zone
        }
        area = sh.union_all([sh.geometry.shape(v["geometry"]) for v in group.values()])
        bounds = area.buffer(0.01).bounds
        import math

        box = ",".join(
            str(fn(x * 100) / 100)
            for fn, x in zip([math.floor, math.floor, math.ceil, math.ceil], bounds)
        )
        r = rb.checked(
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            params=dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=box,
                outputFormat="JSON",
                max=500,
            ),
            timeout=70,
        )
        r.raise_for_status()
        j = r.json()
        assert j["total"] == len(j["items"])
        for k, v in group.items():
            q = sh.geometry.shape(v["geometry"]).buffer(0.002)
            urls = []
            for item in j["items"]:
                t = item["boundingBox"]
                if "MT_RavalliGraniteCusterPowder_2019_B19" in item[
                    "downloadURL"
                ] and q.intersects(sh.box(t["minX"], t["minY"], t["maxX"], t["maxY"])):
                    urls.append(item["downloadURL"])
            print(k, len(urls), flush=True)
            if urls and not (W / (k + ".json")).exists():
                save(W / (k + ".json"), urls)


def publish():
    rb.disk()
    closure = read(OUT / "closure.json")
    closure["lots"] = read(b.DOC / "report.json")["layouts"][closure["layout"]]["lots"]
    wy = closure["wy"]
    assert wy["public_overlap"]["area_m2"] == 0 and not wy["cadastral_public"]
    wy["ownership_class"] = (
        "private indication (no mapped public overlap or cadastral public match)"
    )
    save(OUT / "closure.json", closure)
    corridors = read(W / "corridors")
    ledger = read(W / "ledger")
    travel = read(W / "travel")
    for i, v in ledger.items():
        v["getting_there_km"] = travel[i]
        for j, z in v["neighbours"].items():
            z["boundary"] = z.pop("contact")
            if z["reason"] == "same block" and j not in ledger:
                z["limit"] = "outside three-lot reach"
    for k, v in corridors.items():
        if not v["outside_public_m"]:
            v["reason"] = "entirely inside mapped public land"
            continue
        hits = read(W / "checks" / k)["parcels"]
        for i, z in hits.items():
            z.pop("geometry", None)
            if i in ledger:
                z["review"] = ledger[i]["citations"] or ["block ledger"]
        v.update(
            parcels=hits,
            reason=(
                "private intersection"
                if any(i in ledger for i in hits)
                else "no identified private intersection"
            ),
        )
    save(OUT / "corridors.json", corridors)
    areas = read(OUT / "gnis.json")
    for row in areas["features"]:
        rows = [v for v in corridors.values() if row["feature_id"] in v["features_m"]]
        row.update(
            corridors=len(rows),
            private=sum(v["reason"] == "private intersection" for v in rows),
            lots=sorted(
                {
                    ledger[i]["pid"]
                    for v in rows
                    for i in v.get("parcels", {})
                    if i in ledger
                }
            ),
        )
        print(row["feature_id"], len(rows), row["private"], len(row["lots"]))
    d = W / "resort"
    checks = read(d / "screen")
    for i, v in checks["lots"].items():
        v.update(
            read(d / "flags")[i],
            cadastral=read(d / "match")["lots"][i],
            **read(d / "cos")[i]
        )
        v["land"] = gate.land_status(
            inside=v["cadastral"]["inside"],
            near=v["operating_name"]
            or v["mapped_gap_m"] <= 5
            or v["subdivision"]
            or v["cadastral"]["match"] != "no_match",
            irs_category=(
                "ski_or_club" if "ski_or_club" in v["irs_categories"] else None
            ),
        )
    plans = read(W / "layouts")
    for k, v in plans.items():
        v["getting_there_km"] = travel[k]
        if v["reason"] != "queued":
            continue
        v.update(read(W / k / k))
        grid = read(W / k / "block.info")
        proof = read(W / (k + ".identity"))
        assert (
            not grid["missing"]
            and proof
            and all(
                c["valid"] and not c["different"] and c["resolution_m"] == 1
                for c in proof
            )
        )
        assert all(
            "MT_RavalliGraniteCusterPowder_2019_B19" in w["url"]
            for w in grid["windows"]
            if "window" in w
        )
        v.update(native=proof, grid=grid)
        l = v["lidar"]
        ret = l["routes"]["return"]["line"]
        if ret:
            q = sh.geometry.shape(read(W / "shapes")[k])
            roads = n.roads(q, q.centroid.x)
            l["base_gap_m"] = transform(
                n.w.projector(q.centroid.x)[0], sh.Point(ret["polyline"][-1])
            ).distance(roads)
        land = [checks["lots"][i]["land"] for i in v["lots"]]
        if gate.EXCLUDED in land:
            v["reason"] = gate.EXCLUDED
        elif v["fit"]["status"] != "qualified":
            v["reason"] = v["fit"]["status"]
        elif v["reason"] == "pass" and set(land) != {"clear"}:
            v["reason"] = "operating land review"
        print(k, v["reason"], l["return_m"], l.get("vertical_m"), l.get("days"))
    # Count the USGS index page fetched separately during source discovery.
    meter = sum(int((p / "bytes").read_text()) for p in [W, d]) + 103894
    free = [int(x) for p in [W, d] for x in (p / "disk").read_text().split()]
    assert meter <= 2**31 and min(free) >= 5 * 2**30
    src = a.Path(gate.__file__).read_bytes()
    blob = hashlib.sha1(("blob %d\0" % len(src)).encode() + src).hexdigest()
    assert blob == "f2116589b652a614c3d535b6888be7c76826a6bb"
    save(
        OUT / "run.json",
        dict(
            gate_blob=blob,
            meter=meter,
            free_bytes=free,
            windows=read(W / "schedule"),
            sma=SMA,
            state=a.b.STATE,
            claims=[],
        ),
    )
    save(
        DOC / "report.json",
        dict(
            areas=areas,
            unique=len(corridors),
            private=sum(
                v["reason"] == "private intersection" for v in corridors.values()
            ),
            ledger=ledger,
            layouts=plans,
            near_misses=[
                k for k, v in plans.items() if v["fit"]["status"] == "floor_near_miss"
            ],
            checks=checks,
            closure=closure,
            meter=meter,
            min_free=min(free),
        ),
    )


if __name__ in ("__main__", "__mp_main__"):
    prev.W = b.r.W = W
if __name__ == "__mp_main__":
    rb.W = a.b.W = a.e.WORK = W
    n.LIMIT = 2**31
if __name__ == "__main__":
    prev.init()
    for d in (DOC, OUT):
        d.mkdir(exist_ok=True)
    actions = {
        f.__name__: f
        for f in (
            zero,
            park,
            handoff,
            gazetteer,
            terrain,
            corridors,
            roots,
            pad,
            layers,
            classify,
            travel,
            catalog,
            lidar,
            resort,
            publish,
        )
    }
    for fn in sys.argv[1:]:
        actions[fn]()
