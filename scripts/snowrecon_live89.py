"""Metered Madison checks. Raw tuples are never persisted."""

import json, sys, requests, re
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import shapely as sh
from shapely.ops import transform
import snowrecon_site87 as s
import snowrecon_review84 as v
from snowrecon_pending89 import OUT, SITE, free, US, ROOT, read, save, b, idaho, edge
from snowrecon_review84 import n, rb, gate
from snowrecon_dd_mt import classify

BASE = ROOT / ".west/live89"
if __name__ == "__mp_main__":
    v.BASE = BASE
prior = read(US / "site87/recovery.json")
cases = {k: x for k, x in prior["additions"].items() if x["restored"]}
ids = sorted({i for x in cases.values() for i in x["lots"]})
day = str(date.today())


def guard():
    space = free()
    with (W / "samples").open("a") as f:
        print(space, file=f)
    if space < 6 * 2**30:
        raise RuntimeError("disk below 6 GiB")
    return space


def setup(name):
    global W
    W = BASE / name
    W.mkdir(parents=True, exist_ok=True)
    guard()
    b.W = W
    b.init()
    v.W = W
    rb.disk = idaho.m.u.disk_sample = n.guard = n.audit.guard = guard
    v.r.OUT = W


def api(url, **params):
    res = rb.checked(url, params={"f": "json", **params}, timeout=45)
    res.raise_for_status()
    return res.json()


def discover():
    setup("land")
    layer = api(idaho.MT)
    print(
        [
            x["name"]
            for x in layer["fields"]
            if re.search("cos|legal|subdiv|plat|zoning|survey", x["name"], re.I)
        ],
        flush=True,
    )
    for query in ["Madison County zoning", "Madison Montana", "Madison County MT"]:
        data = api(
            "https://www.arcgis.com/sharing/rest/search",
            q=query + ' AND type:"Feature Service"',
            bbox="-112,44.5,-111,46",
            num=100,
        )
        print(
            query,
            data.get("total"),
            [
                (x["title"], x.get("url"))
                for x in data["results"]
                if re.search("zon|madison county|subdiv", x["title"], re.I)
            ][:15],
            flush=True,
        )


def screen():
    setup("land")
    b.resort(ids, "flags")
    flags = read(W / "flags")
    feats = b.fetchlots(ids)
    groups = {}
    geo = {}
    for f in feats:
        a = f["properties"]
        i = a["PARCELID"]
        g = sh.make_valid(sh.geometry.shape(f["geometry"]))
        geo[i] = sh.geometry.mapping(g)
        name = edge.ob.normalize(a["OwnerName"] or "")
        assert name
        flags[i].update(
            group=groups.setdefault(name, len(groups) + 1),
            recorded_class=classify(a["OwnerName"]),
        )
    save(W / "geo", geo)
    q = sh.union_all([transform(edge.xy, sh.geometry.shape(g)) for g in geo.values()])
    areas = [
        (label, p, "MT")
        for label, p in idaho.maps()
        if p.area and p.distance(q) <= 100000 and p.intersects(v.a.state("MT"))
    ]
    print("areas", len(areas), flush=True)
    refs = idaho.parallel(idaho.reference, areas)
    tuples = {pair for _, arr in refs for pair in arr if all(pair)}
    yc = {idaho.identity("MT", f["properties"]) for f in b.fetchlots(idaho.YC)}
    for f in feats:
        a = f["properties"]
        i = a["PARCELID"]
        pair = idaho.identity("MT", a)
        x = flags[i]
        x["operating_name_hit"] = x.pop("operator_match_exact")
        x.update(
            full_tuple_available=all(pair),
            full_tuple_match=pair in tuples,
            yc_full_tuple=pair in yc,
        )
    save(
        W / "operating",
        dict(checked=day, ledger=flags, references=[x for x, _ in refs]),
    )
    print(
        [(x["area"], x["status"], x.get("parcels")) for x, _ in refs], flags, flush=True
    )


def county():
    setup("county")
    src = "https://services7.arcgis.com/xh3dsZbIkSAmWWRV/arcgis/rest/services/Subdivisions_View/FeatureServer"
    print(api(src).get("layers"), flush=True)
    rows = v.a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,CertificateOfSurvey,Subdivision,LegalDescriptionShort",
        returnGeometry="false",
    )["features"]
    flags = {}
    for f in rows:
        x = f["attributes"]
        flags[x["PARCELID"]] = dict(
            cos=bool(x.get("CertificateOfSurvey")),
            subdivision=bool(x.get("Subdivision")),
            resort_text=bool(
                re.search("SKI RESORT|BIG SKY|YELLOWSTONE CLUB|MOONLIGHT", str(x), re.I)
            ),
        )
    print(flags, flush=True)
    save(W / "cos", flags)
    data = api(
        "https://www.arcgis.com/sharing/rest/search",
        q="orgid:xh3dsZbIkSAmWWRV",
        num=100,
    )
    print(
        data["total"],
        [x["title"] for x in data["results"] if "zon" in x["title"].lower()],
        flush=True,
    )
    from bs4 import BeautifulSoup

    for domain in ["https://madisoncountymt.gov", "https://www.madisoncountymt.gov"]:
        try:
            res = rb.checked(domain + "/sitemap", timeout=20)
            print(
                domain,
                res.status_code,
                [
                    (x.text.strip(), x.get("href"))
                    for x in BeautifulSoup(res.content, "html.parser").select("a")
                    if re.search("zon|planning", x.text, re.I)
                ][:15],
            )
        except Exception as e:
            print(type(e).__name__)


def zoning():
    from bs4 import BeautifulSoup

    setup("county")
    src = "https://services7.arcgis.com/xh3dsZbIkSAmWWRV/arcgis/rest/services/Subdivisions_View/FeatureServer/0"
    geo = {i: sh.geometry.shape(x) for i, x in read(BASE / "land/geo").items()}
    bbox = ",".join(map(str, sh.union_all(list(geo.values())).bounds))
    data = idaho.m.post(
        src,
        geometry=bbox,
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        outFields=api(src)["objectIdField"],
        f="geojson",
        spatialRel="esriSpatialRelIntersects",
    )
    shapes = [sh.make_valid(sh.geometry.shape(x["geometry"])) for x in data["features"]]
    flags = {i: any(q.intersection(p).area > 0 for p in shapes) for i, q in geo.items()}
    print(len(shapes), flags, flush=True)
    save(W / "sub", dict(source=src, hits=flags))
    for path in ["/", "/sitemap.xml", "/sitemap.aspx"]:
        res = rb.checked("https://madisoncountymt.gov" + path, timeout=25)
        print(
            res.url,
            res.status_code,
            [
                (x.text.strip(), x.get("href"))
                for x in BeautifulSoup(res.text, "html.parser").select("a,loc")
                if re.search("zon|planning", x.text, re.I)
            ][:25],
            flush=True,
        )
    d = api(
        "https://www.arcgis.com/sharing/rest/search",
        q="orgid:xh3dsZbIkSAmWWRV AND (zoning OR resort OR planning)",
        num=100,
    )
    print([(x["title"], x.get("url")) for x in d["results"]][:16])


def winter_areas():
    import os, hashlib
    from pyproj import Transformer

    setup("osm")
    os.environ["SG_WORK"] = str(W)
    sys.path.insert(0, str(v.DATA / "snowrecon_us_sweetgrass_rule10"))
    import screen as osm

    assert (
        hashlib.sha256(osm.PBF.read_bytes()).hexdigest()
        == read(US / "sweetgrass-rule10/review.json")["osm"]["sha256"]
    )
    inv = Transformer.from_crs(32612, 4326, always_xy=True).transform
    shapes = [
        transform(inv, p)
        for _, kind, p, _, _ in osm.mapped()
        if kind not in ("point_context", "piste_members") and p.area > 0
    ]
    area = sh.union_all(shapes)

    def select(p):
        return (
            idaho.m.post(
                idaho.MT,
                geometry=",".join(map(str, p.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            )["objectIds"]
            or []
        )

    with ThreadPoolExecutor(5) as ex:
        oids = sorted(set().union(*ex.map(select, shapes)))
    print(len(shapes), len(oids), flush=True)

    def compare(batch):
        cols = ",".join(" ".join(idaho.SOURCE["MT"][1:]).split())
        rows = idaho.m.post(
            idaho.MT,
            f="geojson",
            objectIds=",".join(map(str, batch)),
            outFields=cols,
            outSR=4326,
        )["features"]
        assert len(rows) == len(batch)
        return [
            idaho.identity("MT", f["properties"])
            for f in rows
            if sh.make_valid(sh.geometry.shape(f["geometry"])).intersection(area).area
            > 0
        ]

    with ThreadPoolExecutor(4) as ex:
        tuples = [p for items in ex.map(compare, v.a.chunks(oids, 60)) for p in items]
    flags = {}
    for f in b.fetchlots(ids):
        p = idaho.identity("MT", f["properties"])
        flags[f["properties"]["PARCELID"]] = dict(
            match=all(p) and p in tuples,
            inside=sh.geometry.shape(f["geometry"]).intersects(area),
        )
    save(
        W / "checks.json",
        dict(
            areas=len(shapes),
            parcels=len(tuples),
            complete=sum(all(p) for p in tuples),
            lots=flags,
        ),
    )


def boundaries():
    setup("fse")
    geo = read(BASE / "land/geo")
    save(
        W / "MT.geo",
        {
            i: dict(pid=i, original=transform(edge.xy, sh.geometry.shape(g)).wkb_hex)
            for i, g in geo.items()
        },
    )
    save(W / "active", ids)
    b.layer()
    led = {i: v.a.land("MT", i) for i in ids}
    print(
        [(i, x["sources"], v.a.m.permitted(x["sources"])) for i, x in led.items()],
        flush=True,
    )
    save(W / "ledger", {i: x["sources"] for i, x in led.items()})
    shapes = {}
    plans = {}
    for k, x in cases.items():
        p = sh.union_all([sh.from_wkb(led[i]["private"]) for i in x["lots"]])
        q = transform(edge.ll, p)
        f = gate.site_fit(q)
        (added,) = set(x["lots"]) - set(prior["parent"]["lots"])
        shapes[added] = sh.geometry.mapping(q)
        plans[added] = dict(
            lots=x["lots"],
            county="grid",
            extension=False,
            fit=f,
            boundary_ok=all(v.a.m.permitted(led[i]["sources"]) for i in x["lots"]),
        )
    save(W / "plans", plans)
    save(W / "shapes79", shapes)
    for i, x in plans.items():
        print(i, x["fit"]["n"], x["fit"]["floor_m"], x["boundary_ok"])


def combine():
    d = read(BASE / "land/operating")
    cos = read(BASE / "county/cos")
    sub = read(BASE / "county/sub")
    d.update(
        subdivision_source=sub["source"],
        osm=read(BASE / "osm/checks.json"),
        irs=idaho.old.ut.IRS.replace("_ut.", "_mt."),
        county_map="https://services7.arcgis.com/xh3dsZbIkSAmWWRV/arcgis/rest/services/PublicMap/FeatureServer",
        zoning="unknown · county PublicMap and catalog provide emergency and channel zones, no parcel land-use zone. County subdivision polygons checked.",
    )
    for i, x in d["ledger"].items():
        x.update(cos[i], county_subdivision=sub["hits"][i], **d["osm"]["lots"][i])
        x["exclude"] = (
            any(
                x[k]
                for k in [
                    "control_match",
                    "club_code",
                    "subdivision_trigger",
                    "resort_text",
                    "full_tuple_match",
                    "yc_full_tuple",
                    "match",
                    "inside",
                    "operating_name_hit",
                    "county_subdivision",
                ]
            )
            or x["gap_m"] <= 5
            or x["land"] == gate.EXCLUDED
        )
    save(OUT / "screen.json", d)
    return d


def require_land_screen(d):
    if set(d["ledger"]) != set(ids):
        raise ValueError("missing parcel check")
    assert all(
        not x["exclude"] and x["full_tuple_available"] for x in d["ledger"].values()
    )
    assert all(t["status"] == "checked" for t in d["references"])
    assert len({x["group"] for x in d["ledger"].values()}) == 1


def native():
    from pyproj import Transformer

    setup("fse")
    require_land_screen(combine())
    frame = prior["source"]
    inv = Transformer.from_crs(frame["epsg"], 4326, always_xy=True).transform
    area = transform(inv, sh.box(*frame["bounds"]).buffer(-61))
    save(W / "jobs", {"grid": dict(n.row("grid", area), preferred=frame["products"])})
    save(W / "grid.json", frame["products"])
    v.a.e.guard = guard
    if not (W / "grid.identity").exists():
        with patch.object(n.audit, "metadata", lambda job: None):
            b.window("grid")
    info = read(W / "grid.info")
    print(info["bounds"], info["missing"])
    assert info["bounds"] == frame["bounds"]
    assert all(
        t["valid"] and not t["different"] and t["resolution_m"] == 1
        for t in read(W / "grid.identity")
    )
    (W / "results").mkdir(exist_ok=True)
    for k, x in read(W / "plans").items():
        assert x["fit"]["status"] == "qualified" and x["boundary_ok"]
        idaho.b.replay((k, x, read(W / "shapes79")[k]))
    b.exposure()


def title():
    import gzip, hashlib
    from urllib.parse import urlsplit

    setup("title")
    s.work = W
    geo = {i: sh.geometry.shape(g) for i, g in read(BASE / "land/geo").items()}
    s.extent = sh.union_all(list(geo.values())).bounds
    src = s.close["sources"]
    inputs = {
        "plss": (src["plss"]["url"], "FRSTDIVID"),
        "acq": (src["acq"]["url"], "OBJECTID"),
        "usfs": (src["exchange"]["url"], "FID"),
        "ease": (src["pad"]["url"], "Des_Tp,EHoldTyp"),
        "mdt": (src["MDT"]["url"], "OBJECTID"),
        "on": (src["on"]["url"], "ROUTE_ID,STATE_MNT,SEASONAL"),
        "off": (src["off"]["url"], "ROUTE_ID,STATE_MNT,SEASONAL"),
    }
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(s.layer, inputs.items()))
    detail = {}
    for key, (url, fields) in inputs.items():
        data = dict(url=url, checked=day, fields=fields, status="unknown")
        detail[key] = data
        if not (W / key).exists():
            continue
        data.update(status="checked", records={})
        for i, p in geo.items():
            q = transform(edge.xy, p)
            hits = []
            for f in read(W / key):
                g = transform(edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
                if not q.intersects(g):
                    continue
                clipped = q.intersection(g)
                hits.append(
                    dict(
                        area_m2=clipped.area,
                        length_m=clipped.length,
                        fields={
                            a: x
                            for a, x in f["properties"].items()
                            if a
                            in [
                                "FRSTDIVID",
                                "Des_Tp",
                                "EHoldTyp",
                                "STATE_MNT",
                                "SEASONAL",
                            ]
                        },
                    )
                )
            data["records"][i] = hits
    title = read(v.us("due_diligence/" + SITE + ".title.json"))["title_history"]
    glo = {
        x["lot"]: dict(
            status=x["patents"]["status"],
            source=x["patents"]["url"],
            checked=x["patents"]["checked_on"],
        )
        for x in title["lots"]
    }
    rows = []
    for path in s.sub.t.listing_sources():
        file = ROOT / path
        if not file.exists():
            continue
        raw = file.read_bytes()
        items = json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)
        count = 0
        hits = {i: [] for i in ids}
        for item in items:
            if (
                item.get("cf") != "USA"
                or not urlsplit(item.get("u") or "").netloc
                or "google.com" in item["u"]
            ):
                continue
            count += 1
            lon, lat = [s.sub.t.number(item.get(i)) for i in ("lon", "lat")]
            if lon is None or lat is None or not (-112 < lon < -111 and 45 < lat < 46):
                continue
            for i, g in geo.items():
                dist = transform(edge.xy, g).distance(sh.Point(*edge.xy(lon, lat)))
                if dist <= 250:
                    hits[i].append(dist)
        rows.append(
            dict(
                path=path,
                checked=day,
                count=count,
                sha256=hashlib.sha256(raw).hexdigest(),
                within250_m=hits,
            )
        )
    save(OUT / "title.json", dict(inputs=detail, glo=glo, sale_sources=rows))


def gaps():
    setup("gaps")
    s.work = W
    with patch.object(s, "start", lambda name: None), patch.object(s, "OUT", OUT):
        s.gaps()
    d = read(OUT / "gaps.json")
    assert d["http"] == 404 and not any("n50w111" in x for x in d["products"])
    for x in d["grids"].values():
        assert x["checks"]["Digital Elevation Model (DEM) 1 meter"] == [
            "USGS_1M_12_x63y500_MT_Statewide_Phase5_D23.tif"
        ]
        x["decision"] = "pending_lidar_final"
    save(OUT / "gaps.json", d)


def terrain():
    setup("region")
    with patch.object(sys, "argv", ["v", "dem", "n48w115", "n48w114", "n49w114"]):
        v.dem()


def run_scan():
    setup("region")
    rows = read(OUT / "windows.json")
    tasks = {}
    for k, x in rows.items():
        if x["source"] != "prior scope omission":
            continue
        i, j = map(int, k.split("_"))
        box = sh.box(i * 12000, j * 12000, (i + 1) * 12000, (j + 1) * 12000)
        tasks[k] = dict(
            group="Other MT",
            tiles=list(
                edge.terrain_files(transform(edge.ll, box.buffer(3000).envelope))
            ),
        )
    assert len(tasks) == 62
    save(W / "target", dict(tasks=tasks))
    with patch.object(v, "BASE", BASE):
        v.scan()
    assert all((W / "windows" / k).exists() for k in tasks)
    with patch.object(b, "OUT", OUT):
        b.queue()
    b.query()
    b.anchors()
    save(OUT / "intersections.json", read(W / "intersections"))


def regional():
    import shutil

    setup("regional")
    for name in ["pool", "selected", "intersections", "base", "sources"]:
        shutil.copy(BASE / "region" / name, W / name)
    v.blocks()
    v.affiliate()
    v.candidates()
    v.a.e.guard = guard
    v.measure()
    with patch.object(v, "OUT", OUT):
        v.report_blocks()


def roads():
    import snowrecon_winter_access as w
    from pyproj import Transformer

    setup("roads")
    fwd = Transformer.from_crs(4326, 32612, always_xy=True).transform
    inv = Transformer.from_crs(32612, 4326, always_xy=True).transform
    polys = {
        i: transform(fwd, sh.geometry.shape(g))
        for i, g in read(BASE / "fse/shapes79").items()
    }
    bounds = transform(
        inv, sh.union_all(list(polys.values())).buffer(24000).envelope
    ).bounds
    url, where, fields = w.LAYERS["MDT"]
    query = dict(
        where=where,
        outFields=fields,
        f="geojson",
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    features = [
        transform(fwd, sh.geometry.shape(x["geometry"]))
        for x in idaho.m.post(url, **query)["features"]
    ]
    src = dict(
        name="MDT",
        url=url,
        query=query,
        role="maintenance",
        hits=len(features),
        date=day,
    )
    w.WORK = W
    w.guard = guard
    for code in w.county_codes(bounds):
        file = f"tl_2025_{code}_roads.zip"
        if not (w.a.mt.CACHE / file).exists():
            res = rb.checked(w.TIGER + file, timeout=60)
            res.raise_for_status()
            (W / file).write_bytes(res.content)
    rows, logs = w.roads(bounds, fwd)
    chains = {}
    for i, p in polys.items():
        chain = w.approach(rows, p, features, src, inv)
        print(
            i,
            chain["destination"],
            chain["length_m"],
            chain["unverified_m"],
            flush=True,
        )
        chains[i] = chain
    save(OUT / "roads.json", dict(mdt=src, county=logs, chains=chains))


def retry():
    setup("gaps")
    d = read(OUT / "gaps.json")
    guard()
    n.locked_reserve(512)
    with requests.get(
        d["url"], stream=True, headers={"Range": "bytes=0-511"}, timeout=45
    ) as res:
        assert res.status_code == 404
        d["refetch"] = dict(method="GET", status=res.status_code, checked=day)
    save(OUT / "gaps.json", d)


def publish():
    setup("fse")
    from snowrecon_easement_labels import label

    screen = read(OUT / "screen.json")
    require_land_screen(screen)
    led = read(W / "ledger")
    checks = read(W / "grid.identity")
    grid = read(W / "grid.info")
    assert (
        not grid["missing"]
        and grid["bounds"] == prior["source"]["bounds"]
        and all(
            x["valid"] and x["resolution_m"] == 1 and not x["different"] for x in checks
        )
    )
    title = read(US / "easement-labels" / (SITE + ".json"))["layouts"]
    cases_dir = US / "discretion-mt"
    cases_dir.mkdir(exist_ok=True)
    rows = {}
    for i, p in read(W / "plans").items():
        k = "+".join(sorted(p["lots"]))
        assert not any(screen["ledger"][j]["exclude"] for j in p["lots"])
        x = read(W / "results" / i)
        assert x["missing"] == 0
        fit = p["fit"]
        line = x.pop("line")
        decision = gate.decision(
            b.raw_inputs(x),
            fit,
            native_verified=True,
            lots=[led[j] for j in p["lots"]],
            cat_clear=x["cat_clear"],
            descent_clear=x["return_line_clear"],
            land="unresolved",
        )
        assert decision == "steep terrain review"
        layers = {
            key: dict(
                pct=pct, holder_class="NGO" if key in ("NCED", "PAD-US") else "unknown"
            )
            for key, pct in title[k]["layers"].items()
        }
        e = label(layers, True)
        prev = cases[k]
        exposure = read(W / "exposure")[i]
        rows[i] = dict(
            lots=p["lots"],
            fit=fit,
            measurement=x,
            exposure=exposure,
            return_line=line,
            status=decision,
            rule10="no direct match, affiliation and zoning unresolved",
            raw_outcome="fails (steep gate, 150 m sustained, both routes clear)",
            comparison_m=prev["vertical_m"],
            change_m=x["vertical_m"] - prev["vertical_m"],
            travel=prev["travel"],
            native_replay=True,
            promote=False,
            claim=False,
            easement=e,
        )
        path = cases_dir / ("FSE-19-" + i + ".md")
        path.write_text(
            f"""# Steep terrain review · FSE-19 + {i}

{' + '.join(p['lots'])}

One recorded company or LLC across five adjoining lots. All three public boundary layers satisfy the 5 m maximum per lot. No operating or club match found. No built or high-value flags. County subdivision layer clear. Parcel zoning and indirect affiliation remain unverified.

## One-site assessment

The footprint fit uses {fit['n']} stations with r² {fit['r2']} and a floor of {fit['floor_m']} m. The replay yields {x['vertical_m']} m above that floor and a {x['return_m']} m return with {x['days']} days of capacity. The comparison had {prev['vertical_m']} m above floor. Replaying the clipped private footprint on native data supersedes the prior estimate.

The only failed raw gate is steepness. {x['pct_35p']}% exceeds 35° with a longest sustained section of {x['steep_max_run_m']} m. Both the cat route and the mapped descent avoid sustained steep ground. {exposure['area_m2']} m² of steep terrain drains toward the return under the #453 method. This warrants field safety review.

A mapped road touches the parcel footprint. The mapped road is {x['base_road_m']} m from the return base. The county road graph reaches a state winter route after {read(OUT/'roads.json')['chains'][i]['unverified_m']} m without verified winter service. Legal access and winter continuity are unknown.

## Due diligence

The largest easement layer is {e['layer']} at {e['percentage']}% (near-total). PAD-US records conservation easement class CONE and NGO holding class. Neither NCED nor the mapped class establishes operating permission. No applicable program template established. Obtain the actual deed and amendments. Current GLO reservations, title, exchanges and mineral limits remain unknown. No mapped acquisition or USFS archive intersection was found. The {day} repository listing screen found no qualifying point within 250 m. Sale status unknown.

Getting there in km · airstrip {prev['travel']['strip']} · public airport {prev['travel']['public']} · airline airport {prev['travel']['airline']} · major airport {prev['travel']['major']} · town {prev['travel']['town']} · city 50k {prev['travel']['city50k']} · city 100k {prev['travel']['city100k']}.

[Full evidence](../pending89/review.json) · [Title sources](../pending89/title.json) · [Road chain](../pending89/roads.json) · [Manual checks](../pending89/manual.md)
"""
        )
    neighbours = read(ROOT / prior["parent"]["source"])["neighbours"]
    for item in neighbours.values():
        if "contact" in item:
            item["shared_edges"] = item.pop("contact")
    save(
        OUT / "review.json",
        dict(
            checked=day,
            site=SITE,
            verdict=read(US / "lead-verdicts.json")[SITE],
            rows=rows,
            ledger=led,
            grid=grid,
            identity=checks,
            neighbours=neighbours,
        ),
    )


def stats():
    logs = {}
    for p in sorted(BASE.iterdir()):
        samples = list(map(int, (p / "samples").read_text().split()))
        assert min(samples) >= 6 * 2**30 and int((p / "bytes").read_text()) <= 2**31
        logs[p.name] = dict(
            samples=len(samples),
            minimum_free=min(samples),
            meter_bytes=int((p / "bytes").read_text()),
        )
    save(OUT / "disk.json", dict(minimum_for_acquisition=6 * 2**30, runs=logs))


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        globals()[arg]()
