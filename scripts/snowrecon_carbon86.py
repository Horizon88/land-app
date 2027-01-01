"""Carbon County public evidence. No form submissions or registry queries."""

import json, hashlib, re, requests, io, csv
from pathlib import Path
from unittest.mock import patch
import snowrecon_carbon83 as prev
from snowrecon_carbon83 import (
    base,
    ROOT,
    read,
    save,
    sh,
    projected,
    transform,
    edge,
    nw,
    LOTS,
    PAIR,
    COUNTY,
    NCED,
    DOC,
)

W = Path("/tmp/sr86a")
OUT = ROOT / "data/snowrecon_us_carbon86"
DATE = "2027-01-01"
SOURCES = dict(
    dictionary="https://www.conservationeasement.us/downloads/",
    county="https://www.carboncountywy.gov/",
    roads="https://www.wyoroad.info/",
    state="https://lands.wyo.gov/",
    exchange="https://www.blm.gov/programs/lands-and-realty/land-tenure/land-exchanges",
    forest="https://www.fs.usda.gov/r02/mbrtb/maps-guides",
    wy="https://wgfd.wyo.gov/",
    snow="https://www.snowyrangeski.com/",
    sos="https://wyobiz.wyo.gov/Business/FilingSearch.aspx",
)


def get(key, url, params=None, private=False, limit=12000000):
    nw.W = W
    before = nw.guard()
    if key == "sos" and (W / "log").exists() and any(x["key"] == "sos" for x in entries(W / "log")):
        raise ValueError("one SOS probe only")
    ledger = W / "log"
    used = total_bytes()
    assert used + limit <= 2**31 and before - limit >= 5 * 2**30
    rec = dict(key=key, url=None if private else url, method="GET", before=before, bytes=0, date=DATE)
    try:
        with requests.get(url, params=params, timeout=25, stream=True) as r:
            rec.update(http=r.status_code)
            data = bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                rec["bytes"] = len(data)
                if len(data) > limit:
                    raise ValueError("limit")
            rec.update(sha256=hashlib.sha256(data).hexdigest())
            r.raise_for_status()
            return bytes(data)
    finally:
        rec["after"] = nw.guard()
        with ledger.open("a") as f:
            print(json.dumps(rec), file=f)


def page(key, url):
    path = W / key
    if not path.exists():
        try:
            path.write_bytes(get(key, url))
        except Exception as e:
            print(key, type(e).__name__)
            return
    print(key, len(path.read_bytes()))


def pages(mapping):
    for k, url in mapping.items():
        page(k, url)


def shape(k):
    return sh.geometry.shape(read(base.W / "rings" / ("site-" + k)))


def query(key, url, fields, bounds=None, where="1=1"):
    params = dict(
        f="geojson",
        outFields=fields,
        where=where,
        returnGeometry="true",
        outSR=4326,
        geometryPrecision=9,
    )
    if bounds:
        params.update(
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
    r = json.loads(get(key, url + "/query", params))
    assert (
        not r.get("error")
        and not r.get("exceededTransferLimit")
        and not r.get("properties", {}).get("exceededTransferLimit")
    )
    return [
        (f["properties"], sh.make_valid(sh.geometry.shape(f["geometry"])))
        for f in r["features"]
        if f["geometry"]
    ]


def classes():
    fields = "eholdtype,owntype,purpose,pubaccess,duration,term,year_est,gapcat,iucncat,conflict,stacked"
    rows = query("NCED", NCED, fields, shape(PAIR).bounds)
    ((r, g),) = rows

    assert g.intersects(shape(PAIR))
    archive = edge.mt.CACHE / "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    src = f"/vsizip/{archive}/PADUS4_0_StateWY.gdb"
    cols = "Category Mang_Type Own_Type Des_Tp GAP_Sts Pub_Access d_Pub_Access Duration Term Security EHoldTyp Conflict Stacked CoHeld Date_Est".split()
    p = projected(shape(PAIR))
    meta, _, raw, values = edge.pyogrio.raw.read(
        src, layer="PADUS4_0Easement_State_WY", columns=cols, bbox=p.bounds
    )
    pad = [
        dict(zip(meta["fields"], [x[j].item() if hasattr(x[j], "item") else x[j] for x in values]))
        for j, q in enumerate(sh.from_wkb(raw))
        if q.intersects(p)
    ]
    assert len(pad) == 2
    save(
        OUT / "classes.json", dict(nced=r, pad=pad, program="unknown", template=None, terms="unverified")
    )


SOURCES.update(
    nced="https://conservationeasement.us/downloads/",
    ncroot="https://conservationeasement.us/",
    clerk="https://www.carbonwy.com/",
    closures="https://www.wyoroad.info/highway/conditions/RoadClosures.html",
    winter="https://www.wyoroad.info/Highway/History/HistoricalInfo.html",
    hwy="https://www.wyoroad.info/highway/conditions/Dist1.html",
    land="https://lands.wyo.gov/resources/maps-records",
    mvum="https://www.fs.usda.gov/r02/medicinebow-routt/maps-guides",
    blm="https://www.blm.gov/programs/lands-and-realty/land-tenure",
    wystate="https://www.dot.state.wy.us/home/news_info/road--travel-information.html",
    catalog="https://www.arcgis.com/sharing/rest/search?q=NCED%20conservation%20easements&num=100&f=json",
)
SOURCES.update(
    resources="https://conservationeasement.us/resources/",
    faq="https://conservationeasement.us/about/faqs/",
    cc="https://www.carbonwy.com/Index.aspx",
    cc2="https://www.carboncountywy.gov/Directory.aspx",
    cc3="https://carbonwy.com/",
    cc4="https://carboncountywy.gov/",
    cc5="https://www.carbonwy.com/road-and-bridge/",
    gis="https://www.arcgis.com/sharing/rest/search?q=orgid:qEJ3hgR2R81AFChw&num=100&f=json",
    glo="https://glorecords.blm.gov/PatentSearch/Default.aspx",
    wyroad="https://www.dot.state.wy.us/",
    wygeo="https://www.arcgis.com/sharing/rest/search?q=Wyoming%20state%20land%20exchange&num=50&f=json",
)
ROAD = COUNTY.replace("Parcels", "Road_Centerline")
SOURCES.update(
    road_layer=ROAD + "?f=json",
    par_layer=COUNTY + "?f=json",
    transactions="https://lands.wyo.gov/trust-land-management/land-transactions",
    cc_new="https://www.carboncountywy.gov/1/Home",
    cc_new2="https://www.carbonwy.com/1/Home",
    wyclerk="https://sos.wyo.gov/Elections/Docs/WYCountyClerks.pdf",
    cc_alt="https://carboncountywy.com/",
    snow_rules="https://www.fs.usda.gov/r02/medicinebow-routt/recreation/opportunities/ohv-riding-and-camping",
)
SOURCES.update(
    counties="https://www.wyo-wcca.org/counties",
    counties2="https://www.wyo-wcca.org/",
    co_parcels="https://www.arcgis.com/sharing/rest/search?q=Routt%20County%20Parcels%20type%3A%22Feature%20Service%22&num=50&f=json",
    cc_road="https://www.carbonwy.com/road-bridge",
    cc_clerk="https://www.carbonwy.com/county-clerk",
    cc_reg="https://www.carboncountywy.gov/County-Clerk",
    ccgov="https://www.carbonwy.gov/",
    ccnet="https://www.carboncountywy.gov/sitemap.xml",
    gov="https://www.carbonwy.com/sitemap.xml",
    forestmaps="https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_02/MapServer?f=json",
)


def footprints():
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    area = projected(shape(PAIR))
    shape_box = shape(PAIR).envelope.buffer(1.5)
    refs = {}
    for f in read(path)["features"]:
        if not f["geometry"] or f["properties"]["status"] != "operating":
            continue
        g = sh.geometry.shape(f["geometry"])
        if not g.intersects(shape_box) or projected(g).distance(area) > 100000:
            continue
        p = f["properties"]
        refs[p["id"]] = dict(name=p.get("name"), geo=[g], lines=0)
    for kind in ["runs", "lifts"]:
        with (Path.home() / ".cache/snowrecon/honshu-retry" / (kind + ".geojson")).open("rb") as source:
            for line in source:
                if not line.startswith(b'{"geometry"') or not any(k.encode() in line for k in refs):
                    continue
                f = json.loads(line.strip().rstrip(b","))
                if f["properties"]["status"] != "operating":
                    continue
                for link in f["properties"]["skiAreas"]:
                    k = link["properties"]["id"]
                    if k in refs:
                        refs[k]["geo"].append(sh.geometry.shape(f["geometry"]))
                        refs[k]["lines"] += 1
    data = []
    for r in refs.values():
        g = sh.union_all([projected(g) for g in r.pop("geo")])
        data.append(dict(r, geometry=sh.geometry.mapping(transform(edge.ll, g))))
    save(W / "ops_geo", data)
    print([(r["name"], r["lines"]) for r in data])


CO = "https://services6.arcgis.com/VxFGFP4XeHMTNgVs/arcgis/rest/services/Parcels/FeatureServer/0"
MS = "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/MSBFP2/FeatureServer/0"


def identity(a):
    if "ownCareOf" not in a:
        return base.identity(a)
    import snowrecon_us72 as cats

    return (edge.ob.normalize(a["ownCareOf"]),), cats.ut.tuple_key(
        a["ownAddLine1"], " ".join(filter(None, [a["ownCity"], a["ownState"]])), a["ownZip"]
    )


def screen():
    import snowrecon_us72 as cats

    names = cats.operating()
    url = cats.ut.IRS.replace("_ut.", "_wy.")
    raw = get("IRS", url)
    irs = cats.exempt_index(csv.DictReader(io.StringIO(raw.decode("latin1"))), names)
    targets = []
    lots = {}
    geos = {}
    for k in LOTS:
        ((r, g),) = query("WY subject", base.URL, base.FIELDS, where=f"parcelnb='{k}'")
        who, unit = identity(r)
        assert who and unit
        targets.append((who, unit))
        geos[k] = g
        ((a, h),) = query(
            "county values",
            COUNTY,
            "total_val,total_imps,acres_calc,accttype,name,address,zip",
            where=f"pidn='{k}'",
        )
        lots[k] = dict(
            irs=[cat for cat, index in irs.items() if cats.matches(index, who, unit)],
            operating_match=bool(set(who) & names),
            county_name_match=edge.ob.normalize(a["name"]) in who,
            positive_improvement=a["total_imps"] > 0,
            absolute=a["total_val"] >= 1e6 or a["total_imps"] >= 500000,
            total=a["total_val"],
            improvements=a["total_imps"],
            density_per_acre=a["total_val"] / a["acres_calc"],
            density_ratio="unknown",
        )
        try:
            rows = query("building footprints", MS, "OBJECTID", bounds=h.bounds)
            lots[k]["building_m2"] = projected(sh.union_all([p.intersection(h) for _, p in rows])).area
        except Exception as exc:
            lots[k]["building_m2"] = "unknown (" + type(exc).__name__ + ")"
        print(k, lots[k], a["accttype"], flush=True)
    assert targets[0] == targets[1]
    zones = query(
        "county zoning",
        read(prev.OUT / "checks.json")["zoning_source"],
        "CATEGORY,ZONE",
        bounds=sh.union_all(list(geos.values())).bounds,
    )
    for k, h in geos.items():
        lots[k]["zoning"] = sorted(
            set(a["CATEGORY"] for a, p in zones if p.intersects(h) and a["CATEGORY"])
        )
    rows = []
    for r in read(W / "ops_geo"):
        g = sh.geometry.shape(r.pop("geometry"))
        r.update(
            distance_m={k: projected(g).distance(projected(shape(k))) for k in [LOTS[0], PAIR]},
            sources=[],
        )
        for state, url, fields in [
            ("WY", base.URL, base.FIELDS),
            ("CO", CO, "ownCareOf,ownAddLine1,ownCity,ownState,ownZip"),
        ]:
            if state == "CO" and g.bounds[1] > 41.01:
                continue
            if state == "WY" and g.bounds[3] < 40.99:
                continue
            counts = dict(state=state, hits=0, usable=0, entity=0, mail=0, both=0)
            try:
                for a, h in query("operating " + state, url, fields, bounds=g.buffer(0.0001).bounds):
                    if not h.intersects(g):
                        continue
                    people, u = identity(a)
                    same = bool(set(people) & set(targets[0][0]))
                    address = bool(u and u == targets[0][1])
                    counts["hits"] += 1
                    counts["usable"] += int(bool(u and any(people)))
                    counts["entity"] += int(same)
                    counts["mail"] += int(address)
                    counts["both"] += int(same and address)
            except Exception as exc:
                counts["error"] = type(exc).__name__
            r["sources"].append(counts)
        r["snowy_range"] = r.pop("name") == "Snowy Range"
        rows.append(r)
    save(
        OUT / "screen.json",
        dict(
            date=DATE,
            irs_sha256=hashlib.sha256(raw).hexdigest(),
            codes={k: len(v[0]) for k, v in irs.items()},
            lots=lots,
            areas=rows,
            same_tuple=True,
            official_clearance=False,
            status=(
                base.gate.EXCLUDED
                if any(c["both"] for r in rows for c in r["sources"])
                else "unresolved"
            ),
        ),
    )


def additional():
    import statistics

    data = read(OUT / "screen.json")
    for k in LOTS:
        ((a, g),) = query(
            "county class", COUNTY, "accttype,name,address,zip,addresscsz", where=f"pidn='{k}'"
        )
        ((r, _),) = query("state class", base.URL, base.FIELDS, where=f"parcelnb='{k}'")

        def compact(s):
            return re.sub("[^a-z0-9]", "", s.lower())

        def tie(x, y):
            return bool(x and y and compact(x) == compact(y))

        results = dict(
            class_code=a["accttype"],
            compact_match=tie(a["name"], r["ownername1"]),
            postal_match=tie(a["address"], r["mailaddres"]),
            zip_match=tie(str(a["zip"])[:5], str(r["mailzipcod"])[:5]),
        )
        print(k, results, flush=True)
        field = a["accttype"]
        assert field in ["Agricultural", "Res Vacant Land"]
        values = []
        ids = set()
        for page_no in range(20):
            page = json.loads(
                get(
                    "county comparison",
                    COUNTY + "/query",
                    dict(
                        f="json",
                        where=f"accttype='{field}'",
                        returnGeometry="false",
                        orderByFields="FID",
                        outFields="FID,total_val,acres_calc",
                        resultRecordCount=1000,
                        resultOffset=page_no * 1000,
                    ),
                )
            )
            for feature in page["features"]:
                rec = feature["attributes"]
                assert rec["FID"] not in ids
                ids.add(rec["FID"])
                if (rec["acres_calc"] or 0) > 0 and rec["total_val"] != None and rec["total_val"] >= 0:
                    values.append(rec["total_val"] / rec["acres_calc"])
            if not page.get("exceededTransferLimit"):
                break
        count = json.loads(
            get(
                "county count",
                COUNTY + "/query",
                dict(f="json", where=f"accttype='{field}'", returnCountOnly="true"),
            )
        )["count"]
        assert count == len(ids)
        ratio = data["lots"][k]["density_per_acre"] / statistics.median(values)
        results.update(
            total_count=count,
            usable_count=len(values),
            median_per_acre=statistics.median(values),
            density_ratio=ratio,
            relative_flag=ratio >= 3,
        )
        print(results, flush=True)
        data["lots"][k].update(results)
    save(OUT / "screen.json", data)


def roads():
    import fiona, heapq
    from collections import defaultdict

    p = projected(shape(PAIR))
    area = shape(PAIR).buffer(0.18).bounds
    rr = query("county approach", ROAD, "control,streetname", bounds=area)
    public = [(projected(g), a["streetname"]) for a, g in rr if a["control"] == "County Road"]
    target = sh.union_all([g for g, n in public])
    lines = []
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_56007_roads.zip")) as f:
        for r in f.filter(bbox=area):
            if r.properties["MTFCC"] in ["S1100", "S1200", "S1400", "S1500"]:
                lines.append(projected(sh.geometry.shape(r.geometry)))
    graph = defaultdict(dict)
    for g in sh.get_parts(sh.union_all(lines)):
        for x, y in zip(g.coords, list(g.coords)[1:]):
            graph[x][y] = graph[y][x] = sh.Point(x).distance(sh.Point(y))
    starts = [x for x in graph if p.covers(sh.Point(x))]
    costs = {x: 0 for x in starts}
    queue = [(0, x) for x in starts]
    heapq.heapify(queue)
    parent = {}
    best = (float("inf"), None)
    while queue:
        dist, k = heapq.heappop(queue)
        if dist != costs[k]:
            continue
        gap = target.distance(sh.Point(k))
        if gap < best[0]:
            best = (gap, k)
        if gap <= 5:
            best = (gap, k)
            break
        for j, w in graph[k].items():
            if costs.get(j, float("inf")) > dist + w:
                costs[j] = dist + w
                parent[j] = k
                heapq.heappush(queue, (dist + w, j))
    k = best[1]
    path = [k]
    while k in parent:
        k = parent[k]
        path.append(k)
    dest = sh.Point(path[0])
    road = min(public, key=lambda r: dest.distance(r[0]))
    out = dict(
        county_gap_m=p.distance(target),
        to_county_m=best[0],
        named=road[1],
        vertices=len(path),
        connected=best[0] <= 5,
    )
    print(out, flush=True)
    if len(path) > 1:
        line = sh.LineString(path)
        out.update(length_m=line.length, path=list(transform(edge.ll, line).coords))
        polygons = query(
            "crossings", base.URL, "parcelnb", bounds=transform(edge.ll, line.buffer(5)).bounds
        )
        chain = []
        for a, g in polygons:
            for seg in sh.get_parts(line.intersection(projected(g))):
                if seg.length > 0:
                    chain.append(
                        dict(
                            lot=base.pid(a),
                            length_m=seg.length,
                            from_m=min(line.project(sh.Point(pt)) for pt in seg.coords),
                        )
                    )
        out["chain"] = sorted(chain, key=lambda r: r["from_m"])
        out["agency_m"] = {
            name: line.intersection(regclip).length
            for name, t in base.maps().items()
            if (regclip := base.reg.a.clip(t, line)) is not None
        }
    save(OUT / "road.json", out)


def holds():
    prior = read(base.OUT / "land.json")
    layouts = [k for k, v in prior["layouts"].items() if v["status"] == "boundary review"]
    geo = {}
    checks = {}
    pad = base.maps()["public"]
    for k in sorted(set("+".join(layouts).split("+"))):
        cache = W / ("lot-" + k)
        if not cache.exists():
            ((a, g),) = query("hold state", base.URL, "parcelnb", where=f"parcelnb='{k}'")
            ((b, h),) = query("hold county", COUNTY, "pidn", where=f"pidn='{k}'")
            save(cache, [sh.geometry.mapping(q) for q in [g, h]])
        g, h = [sh.geometry.shape(x) for x in read(cache)]
        p = projected(g)
        county = projected(h)
        parts = []
        for number in ["32", "1033", "467", "1057", "159", "166"]:
            raw = sh.from_wkb((base.W / "details" / ("sma" + number)).read_bytes())
            parts.append(sh.make_valid(sh.clip_by_rect(raw, *g.union(h).envelope.buffer(0.002).bounds)))
        sma = projected(sh.union_all(parts))
        fee = base.reg.a.clip(pad, p.union(county))
        chk = {
            src: {name: prev.boundary(r, q) for name, q in [("PAD-US", fee), ("SMA", sma)]}
            for src, r in [("state", p), ("county", county)]
        }
        chk["county_difference"] = prev.boundary(p, p.difference(county))
        chk["hold"] = (
            prev.hold(chk["state"])
            or prev.hold(chk["county"])
            or prev.hold({"difference": chk["county_difference"]})
        )
        rem = p.intersection(county).difference(fee).difference(sma)
        geo[k] = rem
        chk["remaining_m2"] = rem.area
        print(k, chk["hold"], rem.area, flush=True)
        checks[k] = chk
    results = {}
    for k in layouts:
        ids = k.split("+")
        drop = [i for i in ids if checks[i]["hold"]]
        row = dict(held=drop)
        for method, parts in [("trim", ids), ("drop", [i for i in ids if i not in drop])]:
            if not parts:
                row[method] = dict(status="no remaining lots")
                continue
            g = transform(edge.ll, sh.union_all([geo[x] for x in parts]))
            uid = method + "-" + "+".join(parts)
            save(W / uid, sh.geometry.mapping(g))
            fit = base.gate.site_fit(g)
            row[method] = dict(id=uid, fit=fit, status=fit["status"])
            print(uid, fit["status"], fit["n"], fit["r2"], g.bounds, flush=True)
        results[k] = row
    save(OUT / "holds.json", dict(checks=checks, layouts=results))


SOURCES.update(
    explorer="https://www.wyo-wcca.org/county-explorer",
    wyo="https://wwnrt.wyo.gov/",
    loc="https://www.carboncountywy.gov/Archive.aspx",
    landtrust="https://www.wyominglandtrusts.org/",
    clerk_index="https://www.carbonwy.com/947/County-Clerk",
    state_directory="https://sos.wyo.gov/Elections/CountyClerks.aspx",
    wy_state="https://www.wyoming.gov/government/local-government",
    wy_site="https://www.carboncountywy.gov/Directory.aspx?did=5",
)


def catalog():
    area = sh.union_all([sh.geometry.shape(read(p)).envelope for p in W.glob("trim-*")]).envelope.buffer(
        0.003
    )
    data = json.loads(
        get(
            "TNM",
            nw.TNM,
            dict(
                bbox=",".join(map(str, area.bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
    )
    assert data["total"] == len(data["items"])
    save(W / "tnm", data)
    print([(r["downloadURL"].split("/")[-1], r.get("sizeInBytes")) for r in data["items"]])


def measure():
    nw.W = W
    d = read(OUT / "holds.json")
    results = {}
    refs = read(base.OUT / "native.json")
    qualified = {
        r[t]["id"]: r[t]["fit"]
        for r in d["layouts"].values()
        for t in ["drop", "trim"]
        if r[t]["status"] == "qualified"
    }
    for uid, fit in sorted(qualified.items()):
        k = uid.split("-", 1)[1]
        ref = refs[k]
        w = nw.folder("native-" + uid)
        items = [
            i
            for i in read(W / "tnm")["items"]
            if i["downloadURL"] in {tile["url"] for tile in ref["tiles"]}
        ]
        assert len(items) == len(ref["tiles"])
        save(w / "dem", dict(items=items))
        for item in items:
            assert total_bytes() + item["sizeInBytes"] + 1 < 2**31
            path = nw.tile(w.name, item)
            assert read(path.with_suffix(".proof"))["native"] == next(
                x["native"] for x in ref["tiles"] if x["url"] == item["downloadURL"]
            )
        g = sh.make_valid(sh.geometry.shape(read(W / uid)))
        original = shape(k)
        assert nw.guard() > 5 * 2**30 + 200000000
        z, t, meta = nw.grid(w, {k: original})
        assert meta == ref["grid"]
        roads = nw.n.roads(g, g.centroid.x)
        result = nw.measure(w, k, g, z, t, roads)
        assert result["fit"]["floor_m"] == fit["floor_m"] and not result["missing"]
        results[uid] = dict(
            grid=meta,
            measurement=result,
            status="review",
            easement_terms="unverified",
            rule10="unresolved",
        )
        save(OUT / "native.json", results)
        (w / "block.npy").unlink()
        print(uid, result["return_m"], result["vertical_m"], result["days"], flush=True)
    for path in W.glob("USGS_1M_*.tif"):
        assert not path.is_symlink() and path.with_suffix(".proof").exists()
        terrain = W / "terrain"
        terrain.mkdir(exist_ok=True)
        for f in (path, path.with_suffix(".proof")):
            f.rename(terrain / f.name)


def controls():
    with patch.multiple(base, W=W, OUT=OUT, DOC=DOC):
        base.controls()


def sale():
    import snowrecon_sale_title as sales

    subjects = [
        dict(id=k, state="WY", lots=k.split("+"), geometry=sh.geometry.mapping(shape(k)))
        for k in [LOTS[0], PAIR]
    ]
    sources, matched = sales.sales(subjects)
    out = {}
    for k, r in matched.items():
        out[k] = dict(
            sources=len(sources),
            date=r["checked_on"],
            radius_m=250,
            inside=r["listed_count"],
            within=len(r["matches"]),
            sale="unknown",
        )
        for key, url in [("mlrs", sales.MLRS), ("plss", sales.PLSS)]:
            try:
                rows = query(key, url, "OBJECTID", bounds=shape(k).bounds)
                out[k][key] = dict(
                    hits=len(rows),
                    intersection_m2=projected(sh.union_all([g for _, g in rows]))
                    .intersection(projected(shape(k)))
                    .area,
                )
            except Exception as e:
                out[k][key] = type(e).__name__
    save(OUT / "sale.json", out)
    print(out, flush=True)


def terrain_tiles():
    nw.W = W / "terrain"
    nw.W.mkdir(exist_ok=True)
    data = read(W / "tnm")["items"]
    tiles = sorted(
        [x for x in data if "_D20." in x["downloadURL"] or "_D24." in x["downloadURL"]],
        key=lambda x: ("_D24." in x["downloadURL"], x["downloadURL"]),
    )
    assert (
        total_bytes()
        + sum(
            t["sizeInBytes"] + 1 for t in tiles if not (nw.W / t["downloadURL"].split("/")[-1]).exists()
        )
        < 2**31
    )
    save(nw.W / "dem", dict(items=tiles))
    for item in tiles:
        path = nw.tile("tiles", item)
        print(path.name, flush=True)


def pair_control():
    nw.W = W / "terrain"
    k = PAIR
    prior = read(base.OUT / "native.json")[k]
    w = nw.folder("pair-replay")
    save(w / "dem", read(W / ("native-drop-" + k) / "dem"))
    old = shape(k)
    assert nw.guard() > 5 * 2**30 + 200000000
    z, t, meta = nw.grid(w, {k: old})
    assert meta == prior["grid"]
    county = sh.union_all([sh.geometry.shape(read(W / ("lot-" + j))[1]) for j in LOTS])
    union = sh.make_valid(old.intersection(county))
    split = sh.make_valid(sh.geometry.shape(read(W / ("drop-" + k))))
    a = projected(union)
    b = projected(split)
    out = dict(
        seam_removed_m2=a.difference(b).area,
        per_lot_parts=sorted([p.area for p in sh.get_parts(b) if p.area > 1], reverse=True),
        union_parts=sorted([p.area for p in sh.get_parts(a) if p.area > 1], reverse=True),
    )
    assert nw.guard() > 5 * 2**30
    result = nw.measure(w, k, union, z, t, nw.n.roads(union, union.centroid.x))
    out.update(grid=meta, measurement=result, status="review")
    save(OUT / "pair_control.json", out)
    print(out["seam_removed_m2"], result["assessment"], result["days"], result["return_m"])
    (w / "block.npy").unlink()


def context():
    import gc

    nw.W = W / "terrain"
    records = read(OUT / "holds.json")
    names = {
        d[method]["id"]
        for d in records["layouts"].values()
        for method in ("drop", "trim")
        if d[method]["status"] == "floor_near_miss"
    }
    items = read(nw.W / "dem")["items"]
    for item in items:
        p = nw.W / item["downloadURL"].split("/")[-1]
        assert (
            p.exists()
            and read(p.with_suffix(".proof"))["native"] == read(p.with_suffix(".proof"))["verified"]
        )
    path = OUT / "context.json"
    results = read(path) if path.exists() and (W / "resume-context").exists() else {}
    for name in sorted(names):
        if name in results and not results[name]["measurement"]["missing"]:
            continue
        g = sh.make_valid(sh.geometry.shape(read(W / name)))
        fit = base.gate.site_fit(g)
        assert fit["floor_m"] is None and fit["n"] == 5
        w = nw.folder(name)
        save(w / "dem", dict(items=items))
        assert nw.guard() > 5 * 2**30 + 600000000
        z, t, meta = nw.grid(w, {name: g})
        try:
            assert t.a == 1 and t.e == -1 and meta["epsg"] == 32613
            result = nw.measure(w, name, g, z, t, nw.n.roads(g, g.centroid.x))
            print(name, result["missing"], result.get("return_m"), flush=True)
            results[name] = dict(
                measurement=result,
                grid=meta,
                status="floor_near_miss",
                survey_only=name.startswith("trim-"),
            )
            save(path, results)
        finally:
            (w / "block.npy").unlink()
            del z
            gc.collect()


def aliases():
    import snowrecon_us72 as cats

    data = read(OUT / "screen.json")
    names = cats.operating()
    for lot in LOTS:
        ((r, _),) = query("county operator comparison", COUNTY, "name", where=f"pidn='{lot}'")
        match = edge.ob.normalize(r["name"]) in names
        data["lots"][lot]["county_operating_match"] = match
        print(lot, match)
    save(OUT / "screen.json", data)


def county_compare():
    data = read(OUT / "screen.json")
    subjects = []
    for k in LOTS:
        ((a, g),) = query("county subject", COUNTY, "name,address,zip,addresscsz", where=f"pidn='{k}'")
        subjects.append(
            (
                edge.ob.normalize(a["name"]),
                edge.ob.normalize(a["address"]),
                edge.ob.normalize(a["addresscsz"]),
                str(a["zip"] or "")[:5],
            )
        )
    assert subjects[0] == subjects[1]
    data["county_same_record"] = True
    data["county_complete"] = all(subjects[0])
    for item, r in zip(read(W / "ops_geo"), data["areas"]):
        g = sh.geometry.shape(item["geometry"])
        matches = 0
        available = 0
        hits = 0
        for a, p in query(
            "county operating", COUNTY, "name,address,zip,addresscsz", bounds=g.buffer(0.0001).bounds
        ):
            if not g.intersects(p):
                continue
            hits += 1
            t = (
                edge.ob.normalize(a["name"]),
                edge.ob.normalize(a["address"]),
                edge.ob.normalize(a["addresscsz"]),
                str(a["zip"] or "")[:5],
            )
            available += int(all(t))
            matches += int(all(t) and t == subjects[0])
        r.update(county_hits=hits, county_usable=available, county_matches=matches)
        if matches:
            data["status"] = base.gate.EXCLUDED
    save(OUT / "screen.json", data)
    print([(x["county_hits"], x["county_matches"]) for x in data["areas"]])


def entries(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def requests_log():
    return entries(W / "log") + [
        dict(r, method="GET", key="native")
        for file in sorted(W.rglob("transfer"))
        for r in entries(file)
    ]


def total_bytes():
    return sum(r["bytes"] for r in requests_log())


def finish():
    from bs4 import BeautifulSoup
    from snowrecon_inholdings70 import n
    import snowrecon_sale_title as sales

    records = requests_log()
    assert total_bytes() <= 2**31
    proofs = [read(p) for p in sorted((W / "terrain").glob("*.proof"))]
    save(
        OUT / "meter.json",
        dict(
            bytes=total_bytes(),
            minimum_free=min(min(r["before"], r["after"]) for r in records),
            requests=records,
            tiles=proofs,
        ),
    )
    item = next(
        i for i in read(W / "catalog")["results"] if i["id"] == "1a6d1033474943e7832c8b26e37351bc"
    )
    meaning = "XA = Closed. Closed to public access."
    assert meaning in BeautifulSoup(item["description"], "html.parser").get_text()
    questions = [
        "clearing and grading",
        "trails",
        "snowcats and over-snow vehicles",
        "base, structures and impervious cap",
    ]
    save(
        OUT / "terms.json",
        dict(
            dictionary=item["id"],
            definition=meaning,
            clerk="not_public_free",
            instrument_required=True,
            sent=False,
            questions={
                q: dict(
                    result="unknown",
                    recorded_deed="not_available_public",
                    template_terms="none",
                    holder_summary="unknown",
                )
                for q in questions
            },
        ),
    )
    conditions = {}
    for row in BeautifulSoup((W / "hwy").read_bytes(), "html.parser").find_all("tr"):
        text = " ".join(row.stripped_strings)
        for segment in (
            "Between Mile Marker 48, Eastbound Closure Gate and Mirror Lake",
            "Between Mirror Lake and Green Rock",
            "Between Exit 235, Walcott Jct and Exit 255, WY 72",
            "Between I-80, Walcott Jct and WY 230",
        ):
            if segment in text:
                conditions[segment] = text.split(segment)[1].strip()
    assert len(conditions) == 4
    items = [[k, None, None, sh.geometry.mapping(shape(k))] for k in [LOTS[0], PAIR]]
    distances = n.access.build(Path.home() / ".cache/snowrecon/story/access", [("audit", items)])
    travel = {k: n.travel(distances, k) for k in (LOTS[0], PAIR)}
    assert travel == {k: r["getting_there_km"] for k, r in read(DOC / "cards.json").items()}
    save(
        OUT / "access.json",
        dict(
            date=DATE,
            source=SOURCES["hwy"],
            reports=conditions,
            travel_km=travel,
            listing_sources=list(sales.listing_sources()),
        ),
    )
    print(total_bytes(), len(proofs), conditions)


if __name__ == "__main__":
    import argparse

    steps = {
        f.__name__: f
        for f in [
            classes,
            footprints,
            screen,
            additional,
            county_compare,
            aliases,
            sale,
            roads,
            holds,
            catalog,
            measure,
            terrain_tiles,
            pair_control,
            context,
            controls,
            finish,
        ]
    }
    steps["pages"] = lambda: pages(SOURCES)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=steps)
    W.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    steps[parser.parse_args().stage]()
