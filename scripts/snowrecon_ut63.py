"""Utah rule 7 and rule 10 evidence. No personal fields survive acquisition."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import patch

import requests
import snowrecon_lot_flags as lf
import snowrecon_ut_follow as f
from snowrecon_easement_labels import label
from snowrecon_ut_follow import W, b, mt, n, prev, read, save, screen, sh, transform, u

OUT = f.OUT.parent / "ut63"
SITE = f.R[2]
ID = SITE["id"]
OLD = read(f.OUT / (ID + ".json"))
LOTS = list(OLD["rule10"])


def fetch(url, **kw):
    x = u.get(url, **kw).json()
    if x.get("error"):
        raise ValueError(x["error"]["code"])
    return x


def geom(county, ids):
    rows = b.raw(county, ids)
    d = {i: sh.union_all([p for v, p in rows if v["PARCEL_ID"] == i]) for i in ids}
    assert all(not p.is_empty for p in d.values())
    return d


def geometry():
    d = geom("Weber", LOTS)
    save(W / ID, {i: {"geometry": sh.geometry.mapping(p)} for i, p in d.items()})
    save(W / "contacts", sorted(f.c.neighbours("Weber", LOTS)))
    with patch.object(lf, "get", fetch):
        source = lf.sources("UT", "Weber")[0]
        parts = lf.query(
            source,
            [
                "PARCEL_ID",
                "TOTAL_MKT_VALUE",
                "PARCEL_ACRES",
                "PROP_CLASS",
                "LAND_MKT_VALUE",
                "HOUSE_CNT",
                "BLDG_SQFT",
            ],
            "PARCEL_ID IN ('" + "','".join(LOTS) + "')",
        )
        vals = {
            v["attributes"]["PARCEL_ID"]: v["attributes"] for v in parts["features"]
        }
        print(vals, flush=True)
        save(W / "val", vals)
        for i, p in d.items():
            try:
                area = lf.footprints(sh.geometry.mapping(p))
            except (requests.RequestException, ValueError) as e:
                area = type(e).__name__
            print(i, area, flush=True)
            save(W / (i + ".ms"), area)
        for kind in {v["PROP_CLASS"] for v in vals.values()}:
            print(kind, flush=True)
            save(W / ("median" + str(kind)), lf.cohort("UT", "Weber", kind, None))


R = read(OUT / "rank.json")["sites"]


def county(r):
    return "Wasatch" if r["rank"] in (252, 253) else "Sevier"


def floors():
    for r in R:
        k = r["id"]
        d = geom(county(r), r["lots"])
        save(W / k, {i: {"geometry": sh.geometry.mapping(p)} for i, p in d.items()})
        fit = u.fit(r)
        save(W / (k + ".fit"), fit)
        print(k, fit["n"], fit["r2"], fit["floor_m"], flush=True)


def operating():
    d = {i: v for r in [SITE, *R[1:3]] for i, v in read(W / r["id"]).items()}
    save(W / "expanded", d)
    save(W / "rule", list(d))
    f.footprints()


def rich_tls():

    url = u.dd.SOURCES["Rich"]
    u.disk_sample()
    mark = W / "tls"
    with mark.open("x") as f0:
        f0.write("attempted")
    try:
        resp = mt.metered(
            url, verify="/etc/ssl/cert.pem", timeout=30, allow_redirects=False
        )
        resp.raise_for_status()
    except requests.exceptions.SSLError as exc:
        save(
            mark,
            {
                "source": url,
                "date": date.today().isoformat(),
                "ca": "/etc/ssl/cert.pem",
                "error": str(exc),
            },
        )
        return
    raise RuntimeError("Rich response needs verification")


top, t, h = lf.top, lf.t, lf.h
Q = W / "queries"


def best():
    return dict(
        SITE, state="UT", county="Weber", geometry=read(W / ID)[LOTS[0]]["geometry"]
    )


def meter(url, **kw):
    u.disk_sample()
    kw.pop("stream", None)
    kw.pop("headers", None)
    return mt.metered(url, **kw)


def title():
    Q.mkdir(exist_ok=True)
    if not (W / "UT.zip").exists():
        prev.pad()
    p = sh.geometry.shape(best()["geometry"])
    jobs = {key: args for _, key, args in top.jobs(best(), {("UT", LOTS[0]): p})}
    jobs.update(dict(h.sub.queries("UT", p)))
    for key, service in [("Dingell", "FeatureServer"), ("Recreation", "MapServer")]:
        jobs[key] = (t.SITLA + key + "/" + service + "/0", "status", p.bounds)
    jobs["row"] = (*top.rights.MAPS["row"], p.bounds)
    with patch.object(mt.requests, "get", meter), ThreadPoolExecutor(3) as pool:
        docs = dict(zip(jobs, pool.map(lambda args: t.query(Q, *args), jobs.values())))
        report = {}
        for name, obj in docs.items():
            features = [(g, v) for g, v in t.features(obj) if g.intersects(p)]
            report[name] = {
                "source": jobs[name][0],
                "hits": len(features) if not obj.get("error") else None,
                "error": obj.get("error"),
            }
            if name == "survey":
                report[name]["sections"] = sorted(
                    {
                        v["PLSSID"] + "-" + v["FRSTDIVNO"]
                        for g, v in features
                        if p.intersection(g).area
                    }
                )
            print(name, report[name]["hits"], obj.get("error"), flush=True)
        save(W / "title", report)
        layers = top.easements(Q, best(), p, {(ID, "nced"): docs["nced"]})
        save(W / "ce", layers)


def access():
    (W / "roads").mkdir(exist_ok=True)
    Q.mkdir(exist_ok=True)
    with (
        patch.object(mt.requests, "get", meter),
        patch.object(top, "route", lambda k: h.approach(W, k)),
        patch.object(top, "dd", lambda k: {"legal_access": {"status": "unknown"}}),
    ):
        if not (W / "roads" / (ID + ".path")).exists():
            print(
                h.roads.route((W / "roads", ID, "UT", best()["geometry"])), flush=True
            )
        a = top.chain(Q, best())
        del a["source"]
        save(W / (ID + ".chain"), a)
        v = h.winter(W, ID)
        for s in v["crossings"]:
            s["parcels"] = len(s.pop("lots"))
            s["authorizations"] = len(s.pop("cases"))
        save(W / "access", v)


def sales():
    sources, data = t.sales([best()])
    v = data[ID]
    del v["matches"], v["sources"]
    save(
        W / "sale",
        dict(
            v,
            date=date.today().isoformat(),
            sources=[
                {k: s[k] for k in ["file", "refreshed", "sha256"]} for s in sources
            ],
        ),
    )


IRS = "https://www.irs.gov/pub/irs-soi/eo_ut.csv"
WEB = "https://maps.webercountyutah.gov/arcgis/rest/services/"
ZONES = {
    "Weber": WEB + "gis/City_Zoning/MapServer/2",
    "Rich": "https://services7.arcgis.com/B3a58Zx8HtunoyDX/arcgis/rest/services/Rich_County_Zoning_Public_Viewer/FeatureServer/1",
}


def attrs(url, fields, where):
    return [
        v["attributes"]
        for v in u.clean_request(
            url,
            where=where,
            returnGeometry="false",
            outFields=",".join(fields),
            f="json",
        )["features"]
    ]


def clause(ids):
    return "PARCEL_ID IN ('" + "','".join(ids) + "')"


def comparison(pair, refs):
    a, b = pair
    return {
        "record_match": bool(a and any(a == x for x, y in refs)),
        "unit_match": bool(b and any(b == y for x, y in refs)),
    }


def tuple_key(street, citystate, zip_code):
    import re

    from snowrecon_us34_follow import postal

    tokens = postal(citystate or "").split()
    z = str(zip_code or "").strip()
    if len(tokens) > 1 and street and re.fullmatch(r"\d{5}(?:-?\d{4})?", z):
        return (postal(street.replace("#", " UNIT ")), *tokens, z[:5])


def entities():
    import csv
    import io

    data = u.get(IRS)
    rows = csv.DictReader(io.StringIO(data.content.decode("latin1")))
    return [
        (
            n.ob.normalize(v["NAME"]),
            tuple_key(v["STREET"], v["CITY"] + " " + v["STATE"], v["ZIP"]),
        )
        for v in rows
    ]


def control():
    with ThreadPoolExecutor(4) as pool:
        groups = list(pool.map(screen.controls, screen.TERMS))
        ids = sorted(set.union(*groups))
        assert len(ids) == 77
        refs = list(pool.map(b.identity, ids))
        selected = list(pool.map(b.identity, LOTS))
    assert all(all(v) for v in refs + selected) and len(set(selected)) == 1
    return refs, selected


def weber():
    refs, selected = control()
    irs = entities()
    fields = [
        "PARCEL_ID",
        "NAME_ONE",
        "STREET",
        "CITY_STATE",
        "ZIPCODE",
        "SUBDIVISIO",
        "NUM_RES_IMPS",
        "NUM_COM_IMPS",
        "TTL_CI_SQFT",
        "TTL_RI_SQFT",
    ]
    county = attrs(f.ASSESSOR, fields, clause(LOTS))
    result = {}
    for v in county:
        i = v["PARCEL_ID"]
        rec = selected[LOTS.index(i)]
        unit = tuple_key(v["STREET"], v["CITY_STATE"], v["ZIPCODE"])
        assert unit and n.ob.normalize(v["NAME_ONE"]) == rec[0]
        sub = v["SUBDIVISIO"] or ""
        result[i] = {
            "block": 1,
            "kind": u.dd.classify(rec[0].upper()),
            "county": comparison(rec, refs),
            "irs": comparison((rec[0], unit), irs),
            "subdivision_field": bool(sub.strip()),
            "resort_term": any(t.upper() in sub.upper() for t in screen.TERMS),
            "residential": v["NUM_RES_IMPS"],
            "commercial": v["NUM_COM_IMPS"],
            "floor_sqft": [v["TTL_RI_SQFT"], v["TTL_CI_SQFT"]],
        }
    assert set(result) == set(LOTS)
    save(
        W / "weber",
        {"reference_records": len(refs), "irs_records": len(irs), "lots": result},
    )


def zoning():
    result = {}
    for county, url in ZONES.items():
        polygons = (
            read(W / ID)
            if county == "Weber"
            else read(f.OUT / (f.RICH["id"] + ".json"))["trimmed"]["geometry_5070"]
        )
        g = (
            {i: sh.geometry.shape(v["geometry"]) for i, v in polygons.items()}
            if county == "Weber"
            else {f.RICH["lots"][0]: transform(mt.edge.ll, sh.geometry.shape(polygons))}
        )
        code = "ZONE_CODE" if county == "Weber" else "Class"
        rows = f.raw(url, [code], sh.union_all(list(g.values())).bounds)
        result[county] = {
            "source": url,
            "lots": {
                i: [v[code] for v, q in rows if p.intersection(q).area > 0]
                for i, p in g.items()
            },
        }
        print(result[county], flush=True)
        save(W / "zoning", result)


def winter():
    from pyproj import Transformer

    proj = Transformer.from_crs(4326, 32612, always_xy=True).transform
    path = read(W / "roads" / (ID + ".path"))
    route = sh.union_all([sh.LineString(x["line"]) for x in path["segments"]])
    county = WEB + "roads/priority_roads/MapServer/0"
    roads = f.raw(county, ["OBJECTID"], route.buffer(0.02).bounds)
    lines = transform(proj, sh.union_all([g for v, g in roads]))
    route = transform(proj, route)
    src = path["sources"][0]
    obj = fetch(src["url"], **src["query"])
    assert not obj.get("exceededTransferLimit")
    point = transform(proj, sh.LineString(path["segments"][-1]["line"])).centroid
    gap, meta = min(
        (
            (
                point.distance(transform(proj, sh.geometry.shape(v["geometry"]))),
                v["properties"],
            )
            for v in obj["features"]
        ),
        key=lambda x: x[0],
    )
    result = {
        "county": county,
        "features": len(roads),
        "nearest_m": route.distance(lines) if roads else None,
        "along_5m": route.intersection(lines.buffer(5)).length,
        "udot": src["url"],
        "terminal_gap_m": gap,
        "priority": meta.get("routepriority"),
        "seasonal": meta.get("roadname") in ("0039PM", "0065PM", "0224PM"),
        "service": meta.get("servicestatus"),
    }
    print(result, flush=True)
    save(W / "winter", result)


SERVICES = [
    "https://maps.wasatch.utah.gov/arcgis/rest/services/Maps/" + name + "/MapServer"
    for name in ("Property_Equity_Map", "Basic_Map_Layer")
]


def wasatch_services():
    errors = {}
    for url in SERVICES:
        try:
            fetch(url, f="json")
        except requests.ConnectTimeout:
            errors[url] = "ConnectTimeout"
        else:
            raise RuntimeError("Wasatch map available — recheck zoning and full tuples")
    save(W / "services", errors)


def was_lir():
    url = lf.sources("UT", "Wasatch")[0]
    ids = R[1]["lots"] + R[2]["lots"]
    parts = attrs(
        url,
        [
            "PARCEL_ID",
            "SUBDIV_NAME",
            "HOUSE_CNT",
            "BLDG_SQFT",
            "TOTAL_MKT_VALUE",
            "PROP_CLASS",
        ],
        clause(ids),
    )
    out = {}
    for v in parts:
        sub = v["SUBDIV_NAME"] or ""
        i = v["PARCEL_ID"]
        out.setdefault(i, []).append(
            {
                "subdivision": bool(sub.strip()),
                "resort_term": any(
                    t in sub.upper()
                    for t in [
                        "SKI",
                        "RESORT",
                        "CLUB",
                        "DEER VALLEY",
                        "MAYFLOWER",
                        "JORDANELLE",
                        "WASATCH PEAKS",
                        "SUNDANCE",
                    ]
                ),
                "houses": v["HOUSE_CNT"],
                "sqft": v["BLDG_SQFT"],
                "market": v["TOTAL_MKT_VALUE"],
            }
        )
    print(out, flush=True)
    save(W / "was_lir", out)


def affiliations():
    import csv
    import io
    import json

    names = set()
    for key in read(W / "operating")["files"]:
        path = W / key
        if not path.exists():
            path = n.ROOT.home() / ".cache/snowrecon/honshu-retry" / (key + ".geojson")
        with path.open("rb") as stream:
            for line in stream:
                if line.startswith(b'{"geometry"'):
                    p = json.loads(line.rstrip(b",\r\n"))["properties"]
                    if p["status"] == "operating":
                        for field in (
                            ["name", "operator"] if key == "ski_areas" else ["operator"]
                        ):
                            if p.get(field):
                                names.add(n.ob.normalize(p[field]))
    data = u.get(IRS)
    rows = csv.DictReader(io.StringIO(data.content.decode("latin1")))
    v = attrs(
        f.ASSESSOR,
        ["PARCEL_ID", "NAME_ONE", "STREET", "CITY_STATE", "ZIPCODE"],
        clause(LOTS),
    )
    keys = {
        (
            n.ob.normalize(a["NAME_ONE"]),
            tuple_key(a["STREET"], a["CITY_STATE"], a["ZIPCODE"]),
        )
        for a in v
    }
    assert len(v) == 3 and len(keys) == 1
    key = keys.pop()
    assert all(key)
    refs = []
    classes = []
    for row in rows:
        name = n.ob.normalize(row["NAME"])
        if name == key[0]:
            classes.append(row["SUBSECTION"].zfill(2))
        if (
            row["SUBSECTION"].zfill(2) == "07"
            or row["NTEE_CD"].startswith("N68")
            or name in names
        ):
            refs.append(
                (
                    name,
                    tuple_key(
                        row["STREET"], row["CITY"] + " " + row["STATE"], row["ZIP"]
                    ),
                )
            )
    save(
        W / "affiliation",
        {
            "source": IRS,
            "subset": len(refs),
            "club": comparison(key, refs),
            "all_file_name_subsections": classes,
            "operating_name": key[0] in names,
            "powder": comparison(b.identity(LOTS[0]), [b.identity("230440010")]),
        },
    )


def subdivisions():
    out = {}
    for county, ids in [
        ("Weber", LOTS),
        ("Rich", rich_ids()),
        ("Wasatch", R[1]["lots"] + R[2]["lots"]),
    ]:
        url = lf.sources("UT", county)[0]
        out[county] = {"source": url, "lots": {}}
        for row in attrs(url, ["PARCEL_ID", "SUBDIV_NAME"], clause(ids)):
            sub = (row["SUBDIV_NAME"] or "").strip()
            result = {
                "named": bool(sub),
                "resort_term": any(
                    word in sub.upper()
                    for word in [
                        "SKI",
                        "RESORT",
                        "CLUB",
                        "POWDER MOUNTAIN",
                        "DEER VALLEY",
                        "MAYFLOWER",
                        "WASATCH PEAKS",
                        "SUNDANCE",
                    ]
                ),
            }
            if sub:
                members = attrs(
                    url,
                    ["HOUSE_CNT", "BLDG_SQFT"],
                    "SUBDIV_NAME='" + sub.replace("'", "''") + "'",
                )
                result.update(
                    rows=len(members),
                    built_indicators=sum(
                        bool(int(x["HOUSE_CNT"] or 0) or x["BLDG_SQFT"])
                        for x in members
                    ),
                )
            out[county]["lots"][row["PARCEL_ID"]] = result
        save(W / "subdivisions", out)


def rich_ids():
    return [
        *read(f.OUT / (f.RICH["id"] + ".json"))["contacts"],
        "12-21-000-0003",
        "12-22-000-0001",
    ]


def minerals():
    p = sh.geometry.shape(best()["geometry"])
    result = {}
    with patch.object(mt.requests, "get", meter):
        for k, args in h.sub.queries("UT", p):
            if k not in ("estate", "oil_gas"):
                continue
            features = t.features(t.query(Q, *args))
            if k == "estate":
                result[k] = h.sub.estate("UT", p, features, args[0])
            else:
                result[k] = [v["CSE_DISP"] for g, v in features if p.intersects(g)]
    save(W / "minerals", result)


def patents(sections):
    from urllib.parse import quote

    data = h.glo.snapshot()
    matches = {}
    for s in sections:
        criterion = f"/search?q=*&meridians={s[2:4]}&townships={s[4:9]}&ranges={s[9:14]}&sections={s[-2:]}&documenttype=Patent&geostatecodes={s[:2]}&page=1&pageSize=25"
        hits = sum(
            any(
                h.glo.MERIDIANS.get(pm) == s[2:4]
                and town == s[4:9]
                and rng == s[9:14]
                and int(sec) == int(s[-2:])
                for pm, town, rng, sec in rec.get("sections", [])
            )
            for rec in data["cases"].values()
        )
        matches[s] = {
            "snapshot_hits": hits,
            "search": h.glo.PORTAL + "?searchTerm=" + quote(criterion, safe="*"),
        }
    return {
        "snapshot": data["checked_on"],
        "sections": matches,
        "patents": "unknown — limited GLO extract, verify patent images and reservations",
    }


def diligence():
    searches = read(W / "title")
    return {
        "status": "checked",
        "lot": LOTS[0],
        "kind": read(W / "weber")["lots"][LOTS[0]]["kind"],
        "records": 1,
        "title": searches,
        "glo": patents(searches["survey"]["sections"]),
        "minerals": read(W / "minerals"),
        "deeds": "not_available_public",
        "recorder": t.read(t.DATA / "recorders.json")["Weber"],
        "restrictions": "unknown",
        "easement": label(read(W / "ce"), True),
        "access": read(W / "access"),
        "priority": read(W / "winter"),
        "sale": read(W / "sale"),
        "for_sale": "unknown",
    }


def flags(i):
    v = read(W / "val")[i]
    county = read(W / "weber")["lots"][i]
    median = read(W / ("median" + v["PROP_CLASS"]))
    value = lf.valuation(
        v["TOTAL_MKT_VALUE"], v["PARCEL_ACRES"], median["median_per_ha"]
    )
    area = read(W / (i + ".ms"))
    houses = int(v["HOUSE_CNT"] or 0)
    return dict(
        value,
        cohort=median,
        footprint_m2=area,
        footprint_source=lf.MS,
        houses=houses,
        built_on=bool(
            houses
            or county["residential"]
            or county["commercial"]
            or isinstance(area, (float, int))
            and area > 0
        ),
        improvement_class="none recorded by county, value not itemized",
        occupancy="unknown",
    )


def contact_type(v):
    if v["overlap_m2"]:
        return "overlap"
    if v["shared_m"]:
        return "edge"
    return "gap" if v["gap_m"] else "corner"


def options():
    contacts = read(f.OUT / (ID + ".json"))["contacts"]
    assert set(read(W / "contacts")) == contacts.keys()
    for v in contacts.values():
        for link in v["contacts"].values():
            link["type"] = contact_type(link)
    layouts = {}
    for key, v in OLD["layouts"].items():
        assert b.same_block(key, contacts) and set(key.split("+")) <= set(LOTS)
        assert v["exposure"]["source_cell_m"] == 1 and not v["missing_cells"]
        layouts[key] = {
            k: v[k]
            for k in [
                "return_m",
                "days",
                "vertical_m",
                "cat_hits",
                "return_hits",
                "pct_35p",
                "steep_max_run_m",
                "exposure",
                "road_m",
                "assessment",
                "lead",
                "claim",
            ]
        }
        layouts[key].update(
            clears_terrain=f.c.clears(v),
            source=f"../ut-follow/{ID}.json#/layouts/{key}",
        )
    return contacts, layouts, choose(layouts)


def choose(layouts):
    return min(
        (k for k, v in layouts.items() if v["clears_terrain"]),
        key=lambda k: k.count("+"),
    )


def verdict(op, match=False, resort=False, built_out=False):
    if op["inside"] or match or (resort and built_out):
        return "not a lead: resort or club land"
    return "unresolved"


def publish():
    cards = {}
    access_data = read(n.ROOT / "docs/snowrecon_access.json")

    def put(row, lines, **kw):
        k = row["id"]
        save(
            OUT / (k + ".json"),
            dict(row, lead=False, travel_km=n.travel(access_data, k), **kw),
        )
        cards[k] = {"tab": row["tab"], "lines": lines}

    op = read(W / "operating")

    def scope(ids):
        return dict(op, lots={i: op["lots"][i] for i in ids})

    sub = read(W / "subdivisions")
    zones = read(W / "zoning")
    record = read(W / "weber")
    refs = read(W / "affiliation")
    contacts, layouts, key = options()
    checks = {
        i: verdict(
            op["lots"][i],
            any(record["lots"][i]["county"].values())
            or any(refs["club"].values())
            or any(refs["powder"].values())
            or refs["operating_name"],
        )
        for i in LOTS
    }
    assert set(checks.values()) == {"unresolved"} and key == LOTS[0]
    dd = diligence()
    lot_flags = {i: flags(i) for i in LOTS}
    v = layouts[key]
    assert all(x["footprint_m2"] == 0 and x["houses"] == 1 for x in lot_flags.values())
    assert (
        refs["all_file_name_subsections"] == ["03"]
        and record["reference_records"] == 77
    )
    lines = [
        f"Weber · affiliation unresolved · best terrain option {key}",
        f"One recorded block, three lots. The single gives {v['return_m']} m return and {v['days']} days.",
        f"≥35° share {v['pct_35p']}% · longest {v['steep_max_run_m']} m · exposure above return {v['exposure']['area_m2']} m².",
        f"Operating ski map {op['lots'][key]['nearest_m']} m away. No match to 77 county or {refs['subset']} club and ski references. One IRS subsection 03 name match only. Verify the official boundary and affiliation.",
        "built_on warning on all three. State counts one house each. County reports no improvements and Microsoft shows 0 m². Occupancy unknown.",
    ]
    for i, x in lot_flags.items():
        lines.append(
            f"{i} · ${x['value']:,} · {x['ratio']}× county class median per hectare"
            + (" · high value" if x["high_assessed_value"] else "")
        )
    lines += [
        f"One company-class record. No mapped easement. Federal mineral map covers {100 * dd['minerals']['estate']['share']}% of the single. Verify reservations and deed limits. Sale unknown.",
        f"Access rights and winter service unknown over {dd['access']['total_m']} m. Seasonal state route.",
    ]
    put(
        SITE,
        lines,
        best=key,
        contacts=contacts,
        layouts=layouts,
        rule7=dd,
        flags=lot_flags,
        rule10=checks,
        block=record,
        reference_source=screen.BASE,
        checked_on=dd["sale"]["date"],
        floor_m=OLD["fit"]["floor_m"],
        assessor=f.ASSESSOR,
        affiliation=refs,
        zoning=zones["Weber"],
        subdivision=sub["Weber"],
        operating=scope(LOTS),
        resolution="No Ogden Valley zoning coverage. Obtain county plat, official operating boundary, parent affiliation and build-out confirmation.",
    )
    tls = read(W / "tls")
    put(
        f.RICH,
        [
            f"Rich · {tls['date']} · identity unresolved",
            "System certificate check failed. Unable to get local issuer certificate. Seven parcels and the separate pair await county confirmation.",
        ],
        tls=tls,
        zoning=zones["Rich"],
        subdivision=sub["Rich"],
        groups=[rich_ids()[:7], rich_ids()[7:]],
    )
    was = read(W / "was_lir")
    for r in R:
        info = {}
        lines = []
        if county(r) == "Wasatch":
            ids = r["lots"]
            info = {
                "operating": scope(ids),
                "rule10": {i: verdict(op["lots"][i]) for i in ids},
                "source": sub["Wasatch"]["source"],
                "subdivision": {i: sub["Wasatch"]["lots"][i] for i in ids},
                "flags": {i: was[i] for i in ids},
                "services": read(W / "services"),
                "irs": {
                    "source": IRS,
                    "reference_count": refs["subset"],
                    "status": "unresolved — no full county tuple",
                },
                "county": "maps.wasatch.utah.gov · Property_Equity_Map and Basic_Map_Layer ConnectTimeout. No tuple on UGRC. IRS and county matching unavailable. Zoning unresolved.",
            }
            lines = [
                "Wasatch · resort status unresolved. County map unavailable. Verify zoning, ownership and club affiliation."
            ]
            for i in ids:
                x = was[i][0]
                lines.append(
                    f"{i} · ski map {op['lots'][i]['nearest_m']} m away · high value ${x['market']:,} · "
                    + (
                        f"built_on warning ({x['houses']} houses)"
                        if x["houses"]
                        else "buildings unknown"
                    )
                )
                s = info["subdivision"][i]
                if s["named"]:
                    lines.append(
                        f"Building indicators on {s['built_indicators']} of {s['rows']} subdivision records. Resort connection unknown."
                    )
        fit = read(W / (r["id"] + ".fit"))
        assert not u.qualified(fit) and fit["r2"] < 0.4
        lines.append(
            f"Rank {r['rank']} · no R0 floor · {fit['n']} stations · R² {fit['r2']} below 0.4. Terrain unmeasured."
        )
        put(r, lines, fit=fit, outcome="no_r0_floor", **info)
    save(OUT / "cards.json", cards)
    save(
        OUT / "handoff.json",
        [
            {
                "county": "Weber",
                "lots": LOTS,
                "ask": "Confirm official ski and club boundaries, parent affiliation and plat. Check title, reservations, crossing rights, winter maintenance and current sale status for 230110005. Resolve conflicting house counts.",
            },
            {
                "county": "Rich",
                "groups": [rich_ids()[:7], rich_ids()[7:]],
                "tls": tls,
                "ask": "Confirm class and same-record grouping only.",
            },
            {
                "county": "Wasatch",
                "lots": list(was),
                "ask": "Check full tuple against resort and IRS references in memory. Confirm zoning, subdivision status and official boundaries.",
            },
        ],
    )
    u.disk_sample()
    samples = [
        int(line.split()[3]) * 1024
        for line in ((W / "start").read_text() + (W / "disk").read_text()).splitlines()
        if line.startswith("/dev/")
    ]
    save(
        OUT / "run.json",
        {
            "start_free": samples[0],
            "minimum_sample": min(samples),
            "end_free": samples[-1],
            "reserved_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
        },
    )


def main():
    import subprocess
    import sys

    if sys.argv[1:] == ["publish"]:
        publish()
        return
    if sys.argv[1:] != ["collect"]:
        raise ValueError("collect or publish")
    prev.configure()
    n.guard()
    W.mkdir(exist_ok=True)
    with (W / "bytes").open("x") as stream:
        stream.write("0")
    (W / "start").write_text(subprocess.check_output(["df", "-k", "."], text=True))
    geometry()
    weber()
    zoning()
    title()
    minerals()
    access()
    winter()
    sales()
    rich_tls()
    wasatch_services()
    was_lir()
    subdivisions()
    floors()
    operating()
    affiliations()
    publish()


if __name__ == "__main__":
    main()
