"""Three exact forest-edge footprints. No terrain or ownership data downloaded to disk."""

import hashlib
import re
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import requests
import shapely as sh
from shapely.ops import transform
import snowrecon_dd_mt as mt
import snowrecon_dd_west as west
from snowrecon_fs_edge_mt_dd import DECK, ROOT, sites

WORK = ROOT / ".west/deep"


def configure():
    west.WORK = WORK
    mt.winter.WORK = WORK


UT = "FSE-MonteCristo-UT-17B604A7DF525E36"
MONTANA = ("FSE-34-MT-26204E9DEC3F3986", "FSE-41-MT-8D1F445629539F15")
read, save = mt.read, mt.save


def rows():
    turns = [
        dict(x, id=x["key"], parcels=x["ids"], county=x["counties"][0])
        for x in sites()
        if x["key"] in MONTANA
    ]
    u = next(x for x in read(WORK / "ut.json")["rows"] if x["snowrecon_id"] == UT)
    return turns + [
        dict(u, id=UT, state="UT", county="Rich", parcels=[k.split(":")[1] for k in u["lots"]])
    ]


def utah():
    r = rows()[-1]
    save(WORK / "owner", west.ownership(r, set()))
    for k in ("Dingell", "Recreation"):
        save(
            WORK / k,
            west.spatial(
                r, k, west.SITLA + k + ("/FeatureServer/0" if k == "Dingell" else "/MapServer/0"), 10000
            ),
        )
    d = west.spatial(r, "UDOT", west.UDOT, 30000)
    save(WORK / (UT + ".UDOT"), d)
    print(d["source"], flush=True)
    with patch.object(west.winter, "guard", west.guard):
        save(WORK / "rich.route", west.plow(r))


def prior(r):
    return read(DECK / "mt/diligence.json")["sites"][r["snowrecon_id"]]


def lines(r, name, url):
    p, _, fwd, inv = mt.winter.frame(r)
    box = sh.geometry.shape(r["geometry"]).bounds
    query = dict(
        where="1=1",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, box)),
        inSR=4326,
        outSR=4326,
        returnGeometry="true",
        outFields="OBJECTID",
        f="geojson",
    )
    endpoint = url + "/query"
    try:
        n = west.query(endpoint, dict(query, f="json", returnCountOnly="true", returnGeometry="false"))[
            "count"
        ]
        rows = west.query(endpoint, query)["features"] if n else []
        if len(rows) != n:
            raise ValueError
        crossings = []
        for feat in rows:
            cut = transform(fwd, sh.geometry.shape(feat["geometry"])).intersection(p)
            if cut.length:
                crossings.append(
                    dict(
                        type=name, length_m=cut.length, geometry=sh.geometry.mapping(transform(inv, cut))
                    )
                )
        return dict(source=west.cite(endpoint, query, hits=n), crossings=crossings)
    except (requests.RequestException, KeyError, TypeError, ValueError) as e:
        return dict(
            source=west.cite(endpoint, query, type(e).__name__ + " or incomplete service response")
        )


def access():
    services = {k: v for k, v in mt.LAYERS.items() if k.startswith(("gtlf_", "mvum_", "usfs_"))}
    services["usfs_trails"] = west.LINES["USFS trails"]

    def job(args):
        r, k, url = args
        data = lines(r, k, url)
        save(WORK / (r["county"] + "." + k), data)
        print(r["county"], k, data["source"]["status"], len(data.get("crossings", [])), flush=True)

    with ThreadPoolExecutor(7) as pool:
        list(pool.map(job, [(r, k, u) for r in rows() for k, u in services.items()]))


MDT = "https://gis.mtmdt.us/server/rest/services/MDTGIS/Routes/MapServer/0"
UDOT = (
    "https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/UDOT_Routes_ALRS/FeatureServer/0"
)
CLOSURE = "https://connect.udot.utah.gov/current-conditions/seasonal-roads/"
RECORDER = {
    "Rich": "https://www.richcounty.gov/recorder-surveyor/",
    "Missoula": "https://www.missoulacounty.gov/government/administration/clerk-recorder",
    "Meagher": "https://www.meaghercounty.net/clerk-recorder",
}
FOREST = {"Missoula": "r01/lolo", "Meagher": "r01/helena-lewisclark", "Rich": "r04/uwcnf"}


def winter_path(r):
    if r["state"] == "MT":
        return prior(r)["winter"]["path"]
    return read(WORK / "rich.route")


def roadcheck(r):
    key = r["county"]
    ut = r["state"] == "UT"
    save(WORK / (key + ".state"), lines(r, "state route", UDOT if ut else MDT))
    p, bounds, fwd, inv = mt.winter.frame(r)
    if not ut:
        save(WORK / (key + ".plows"), mt.overlay(r, "plow"))
    else:
        last = sh.LineString(winter_path(r)["segments"][-1]["line"])
        q = dict(
            where="1=1",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, last.buffer(0.001).bounds)),
            inSR=4326,
            outSR=4326,
            returnGeometry="true",
            outFields="ROUTE_ID",
            f="geojson",
        )
        hits = []
        for x in west.query(UDOT + "/query", q)["features"]:
            route = transform(fwd, sh.geometry.shape(x["geometry"]))
            hits.append(
                dict(route=x["properties"]["ROUTE_ID"], distance_m=route.distance(transform(fwd, last)))
            )
        save(WORK / "endpoint", dict(source=west.cite(UDOT + "/query", q), hits=hits))
    path = sh.MultiLineString([s["line"] for s in winter_path(r)["segments"]])
    x, y, X, Y = path.buffer(0.001).bounds
    query = f'[out:json][timeout:25];way[highway][~"^(seasonal|winter_road|access:conditional|snowplowing)$"~"."]({y},{x},{Y},{X});out geom;'
    url = "https://overpass-api.de/api/interpreter"
    try:
        data = west.get(url, dict(data=query), timeout=40).json()
        if data.get("remark"):
            raise ValueError
        hits = []
        for x in data["elements"]:
            line = sh.LineString([(n["lon"], n["lat"]) for n in x["geometry"]])
            if transform(fwd, path).distance(transform(fwd, line)) <= 12:
                hits.append(
                    dict(
                        way=x["id"],
                        keys=sorted(
                            set(x["tags"])
                            & {"seasonal", "access:conditional", "winter_road", "snowplowing"}
                        ),
                    )
                )
        log = west.cite(url, query, within_12m=hits)
    except (requests.RequestException, ValueError, KeyError):
        log = west.cite(url, query, "Overpass unavailable")
    save(WORK / (key + ".osm"), log)


def notices(r):
    county = r["county"]
    state = r["state"]
    records = [west.register(state, county)]
    q = dict(county=county, terms="exchange|acquisition", radius_m=10000)
    for u in [west.SOPA, "https://www.fs.usda.gov/" + FOREST[county] + "/projects", RECORDER[county]] + (
        [west.LAND["UT"]] if state == "UT" else []
    ):
        page = mt.page(u)
        records.append(
            west.cite(
                u,
                q,
                "public landing page only, no verified parcel match" if page else "page unavailable",
            )
        )
    if state == "MT":
        records.extend(dict(v, date=mt.TODAY) for v in prior(r)["projects"]["sources"][:2])
    else:
        records.extend(read(WORK / k) for k in ["Dingell", "Recreation"])
    args = dict(mt.BLM_QUERY, states="Utah" if state == "UT" else "Montana/Dakotas")
    try:
        with patch.object(mt, "BLM_QUERY", args):
            items = mt.register.__wrapped__()
        p, _, fwd, _ = mt.winter.frame(r)
        hits = []
        missing = 0
        for item in items:
            if not re.search(q["terms"], item["projectname"], re.I):
                continue
            if not item["longitude"] or not item["latitude"]:
                missing += 1
                continue
            dist = p.distance(sh.Point(*fwd(float(item["longitude"]), float(item["latitude"]))))
            if dist <= 10000:
                hits.append(
                    dict(
                        url="https://eplanning.blm.gov/Project-Home/?id=" + item["projectid"],
                        distance_m=dist,
                    )
                )
        records.append(
            west.cite(
                mt.REGISTER, dict(args, **q), records=len(items), missing_points=missing, matches=hits
            )
        )
    except (requests.RequestException, KeyError, TypeError, ValueError):
        records.append(west.cite(mt.REGISTER, dict(args, **q), "incomplete NEPA register response"))
    save(WORK / (county + ".notices"), records)


def more():
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(roadcheck, rows()))
    for r in rows():
        notices(r)


def montana_osm():
    import osmium

    source = Path.home() / ".cache/snowrecon/us-controls/montana.pbf"
    if not source.exists():
        return
    keys = {"seasonal", "winter_road", "access:conditional", "snowplowing"}
    data = {}
    for r in rows()[:2]:
        p, _, fwd, _ = mt.winter.frame(r)
        corridor = transform(
            fwd, sh.MultiLineString([s["line"] for s in winter_path(r)["segments"]])
        ).buffer(12)
        data[r["county"]] = (corridor, fwd, [])
    for w in (
        osmium.FileProcessor(str(source))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter(*keys))
    ):
        if "highway" not in w.tags:
            continue
        coords = [(v.lon, v.lat) for v in w.nodes if v.location.valid()]
        if len(coords) < 2:
            continue
        for corridor, fwd, hits in data.values():
            if transform(fwd, sh.LineString(coords)).intersects(corridor):
                hits.append(dict(way=w.id, keys=sorted(keys & set(w.tags.keys()))))
    for county, (_, _, hits) in data.items():
        save(
            WORK / (county + ".pbf"),
            west.cite(
                "https://download.geofabrik.de/north-america/us/montana-latest.osm.pbf",
                dict(highway=True, keys=sorted(keys), route_buffer_m=12),
                hits=hits,
                sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            ),
        )


BASE = "469d752ea8c27568edd196b8dd0517da5df3c819"
RICH_BASE = "6d4626192ec36eaa19253d4aa34a7f927274d867"
REPO = "https://github.com/Horizon88/land-app/blob/"
OUT = ROOT / "data/snowrecon_us_due_diligence"
SHARD = DECK / "deep-3.json"


def easements(r):
    import fiona
    from pyproj import Transformer
    from snowrecon_fs_edge_mt import belt, edge

    state = r["state"]
    archive = WORK / "UT.zip" if state == "UT" else belt.CACHE / "mt.zip"
    digest = edge.us.file_digest(archive)
    if state == "MT":
        assert digest == belt.PAD_SHA
    layer = "PADUS4_0Easement_State_" + state
    fields = ["NCED_UID", "Date_Est", "Des_Tp", "EHoldTyp"]
    features = []
    with fiona.open(
        "/vsizip/" + str(archive) + "/PADUS4_0_State" + state + ".gdb",
        layer=layer,
        include_fields=fields,
    ) as src:
        fwd = Transformer.from_crs(4326, src.crs, always_xy=True).transform
        parcel = transform(fwd, sh.geometry.shape(r["geometry"]))
        for feat in src.filter(bbox=parcel.buffer(1000).bounds):
            geom = sh.make_valid(sh.geometry.shape(feat.geometry))
            if geom.distance(parcel) > 1000:
                continue
            a = feat.properties
            holder = {
                "NGO": "nonprofit",
                "FED": "federal agency",
                "STAT": "state agency",
                "LOC": "local agency",
            }.get(a["EHoldTyp"], "other")
            year = a["Date_Est"]
            features.append(
                dict(
                    fid=feat.id,
                    type=a["Des_Tp"],
                    holder_class=holder,
                    year=int(year) if year and re.fullmatch("[12][0-9]{3}", year) else None,
                    nced_linked=bool(a["NCED_UID"]),
                    distance_m=geom.distance(parcel),
                    overlap_m2=geom.intersection(parcel).area,
                    polygon=sh.geometry.mapping(geom),
                )
            )
        crs = str(src.crs)
    union = sh.union_all([sh.geometry.shape(x["polygon"]) for x in features])
    pct = 100 * parcel.intersection(union).area / parcel.area
    notice = mt.page(mt.NCED)
    return dict(
        source=west.cite(
            west.PAD_URLS["UT"] if state == "UT" else belt.PAD_URL,
            dict(layer=layer, fields=fields, buffer_m=1000, crs=crs),
            sha256=digest,
        ),
        polygons=features,
        area_m2=parcel.area,
        easement_pct=pct,
        terms=west.cite(
            mt.NCED,
            "NCED downloads and use restrictions",
            (
                "NCED stopped updates January 2025. PAD-US only. Recorded terms unknown."
                if "January 2025" in notice
                else "No independent NCED download verified. PAD-US only."
            ),
        ),
    )


def winter(r):
    county = r["county"]
    ut = r["state"] == "UT"
    path = winter_path(r)
    route = {k: path[k] for k in ("boundary_gap_m", "segments", "length_m")}
    total = route["length_m"] + route["boundary_gap_m"]
    unknown = route["boundary_gap_m"] + sum(s["length_m"] for s in route["segments"] if not s["source"])
    sources = [dict(x, date=mt.TODAY) for x in (path if ut else prior(r)["winter"])["sources"]]
    sources.append(read(WORK / (county + ".osm")))
    if not ut:
        sources.extend(
            dict(x, date=mt.TODAY, status="checked" if x["status"] == "not found" else x["status"])
            for x in prior(r)["county_search"]
        )
        sources.append(dict(read(WORK / (county + ".plows")), date=mt.TODAY))
        if (WORK / (county + ".pbf")).exists():
            sources.append(read(WORK / (county + ".pbf")))
    else:
        args = dict(q='Rich County Utah snow plow AND type:"Feature Service"', f="json", num=40)
        try:
            sources.append(
                west.cite(
                    west.SEARCH,
                    args,
                    hits=west.get(west.SEARCH, args).json()["total"],
                    role="county map discovery",
                )
            )
        except (KeyError, ValueError, requests.RequestException):
            sources.append(west.cite(west.SEARCH, args, "catalog unavailable"))
    status = "partly_plowed" if any(s["source"] for s in route["segments"]) else "unknown"
    if ut:
        endpoint = read(WORK / "endpoint")
        sources.append(dict(endpoint["source"], hits=endpoint["hits"]))
        if any(
            v["route"] == "0039PM" and v["distance_m"] <= 12 for v in endpoint["hits"]
        ) and "SR-39 Monte Cristo" in mt.page(CLOSURE):
            status = "seasonal_closure"
            sources.append(
                west.cite(
                    CLOSURE,
                    "SR-39 Monte Cristo",
                    season="typically November through May or June, weather dependent",
                    current_gate="unknown",
                )
            )
        else:
            sources.append(west.cite(CLOSURE, "SR-39 Monte Cristo", "route or closure unavailable"))
    return dict(
        route,
        road_lot=r["road_lot"],
        total_m=total,
        unverified_m=unknown,
        unplowed_m=None,
        reason="No verified snow removal on the local approach. Lack of evidence does not prove an unplowed road.",
        status=status,
        sources=sources,
    )


def context(r):
    if r["state"] == "MT":
        return dict(
            prior(r)["neighbors"],
            source=west.cite(REPO + BASE + "/docs/snowrecon_us/fs-edge/mt/diligence.json", r["id"]),
        )
    import gzip

    cell = next(
        c
        for c in json.loads(gzip.decompress((WORK / "ut.gz").read_bytes()))
        if c["fit"]["cell"] == "Monte Cristo-Rich"
    )
    b = next(b for b in cell["blocks"] if b["block_id"] == r["block_id"])
    assert cell["parity"] and not b["truncated_acres"]
    return dict(
        source=west.cite(
            REPO + RICH_BASE + "/docs/snowrecon_us/fs-edge/ut.ledger.json.gz", b["block_id"]
        ),
        basis="contiguity only, ownership unknown",
        block_lots=len(b["lots"]),
        adjacent=sorted({n for k in r["lots"] for n in b["lots"][k]["same"]} - set(r["lots"])),
        checked_one_to_three=sum(
            x["block_id"] == b["block_id"] and len(x["lots"]) <= 3 for x in cell["layouts"]
        ),
    )


def render(site):
    w = site["winter"]
    owner = site["owner"]
    status = (
        "SR-39 seasonal closure" if w["status"] == "seasonal_closure" else w["status"].replace("_", " ")
    )
    pct = site["easements"]["easement_pct"]
    owner_label = (
        "Company or LLC (inferred)"
        if owner["value"] == "company_or_llc"
        else (
            "unknown · UGRC private class only"
            if owner.get("source_classes") == ["Private"]
            else owner["value"].replace("_", " ")
        )
    )
    lines = [
        f"Owner type · {owner_label} · title unverified",
        "Exchange limits · unknown · no verified parcel clearance",
        "Deed terms · " + site["county"] + " County recorder search required",
        f"Easements · PAD-US 4.0 {pct:.5f}% · {len(site['easements']['polygons'])} within 1 km · NCED terms unknown",
        f"Winter · {status} · {w['total_m']:,.1f} m approach including {w['unverified_m']:,.1f} m without verified plowing",
        "Sale · no listing found in snapshot · availability unknown",
    ]
    if site["easements"]["polygons"]:
        for feature in site["easements"]["polygons"]:
            lines.append(
                f"PAD-US · {feature['year'] or 'year unknown'} · {feature['holder_class']} · {feature['type']} · {feature['overlap_m2']:,.2f} m² overlap"
            )
    return lines + [site["summary"]]


def packet(r, owner, sales):
    key = r["id"]
    county = r["county"]
    ut = key == UT
    trail = read(WORK / "travel" if ut else DECK / "mt/access.json")
    assert len(trail["plots"][key]) == 22
    sources = {
        p.suffix[1:]: read(p)
        for p in sorted(WORK.glob(county + ".*"))
        if p.suffix.startswith((".gtlf_", ".usfs_", ".mvum_", ".state"))
    }
    assert len(sources) == 13
    assert not any(s["point_hits"] or s["token_hits"] for s in sales)
    pad = easements(r)
    approach = winter(r)
    summary = (
        "No mapped PAD-US easement."
        if not pad["polygons"]
        else "Review the mapped easement and its recorded terms."
    )
    summary += (
        " "
        + {
            "Missoula": "Verify the long approach and DNRC county exchange notice.",
            "Meagher": "Check the gap between road and land.",
            "Rich": "Review steep terrain, common ownership and winter closures.",
        }[county]
    )
    return dict(
        id=key,
        county=county,
        date=mt.TODAY,
        lots=r["lots"],
        published_tier=r["tier"],
        neighbors=context(r),
        owner=owner,
        easements=pad,
        access_lines=sources,
        projects=read(WORK / (county + ".notices")),
        exchange_limits="unknown",
        deed=dict(
            url=RECORDER[county],
            date=mt.TODAY,
            query=r["parcels"],
            status="not_available_public",
            reason=f"county recorder search: {county} County. Instrument terms unavailable from public GIS.",
        ),
        winter=approach,
        sale_status="no_listing_found",
        listing_search=sales,
        travel=west.cite(
            REPO
            + (RICH_BASE if ut else BASE)
            + "/docs/snowrecon_us/fs-edge/"
            + ("ornvut-access.json" if ut else "mt/access.json"),
            key,
        ),
        summary=summary
        + " Check title and recorded terms. Confirm USFS permits before using public terrain.",
    )


def publish():
    layout = rows()
    with patch.dict(mt.CLASSES, {"company_or_llc": mt.CLASSES["company_or_llc"] + r"|\bCO$"}):
        classes, raw = mt.ownership(layout[:2])
    output = {}
    for r in layout:
        key = r["id"]
        if key == UT:
            owner = read(WORK / "owner")
        else:
            rec = classes[key]
            owner = dict(
                value=rec["result"],
                owners_count=rec["owners_count"],
                status="checked",
                sources=[
                    west.cite(
                        mt.DNRC, rec["query"], method="in-memory entity suffix classification only"
                    )
                ],
            )
        output[key] = packet(r, owner, read(WORK / "sales")[key])
    free, used = west.guard()
    for entry in output.values():
        entry["disk"] = dict(scratch_bytes=used, free_bytes=free)
    travel = read(WORK / "travel")
    travel["plots"] = {UT: travel["plots"][UT]}
    fallback = next(x for x in read(WORK / "ut.json")["rows"] if x["snowrecon_id"] == UT)
    app = dict(
        travel=travel,
        monte_cristo=fallback,
        lines={k: render(v) for k, v in output.items()},
        date=mt.TODAY,
    )
    west.privacy(raw, [app, output])
    for key, d in output.items():
        save(OUT / (key + ".json"), d)
    save(SHARD, app)
    print(west.guard())


def run():
    import subprocess

    configure()
    WORK.mkdir(parents=True, exist_ok=False)
    print(west.guard())
    for name, path in [
        ("ut.json", "ut.json"),
        ("travel", "ornvut-access.json"),
        ("ut.gz", "ut.ledger.json.gz"),
    ]:
        (WORK / name).write_bytes(
            subprocess.check_output(["git", "show", RICH_BASE + ":docs/snowrecon_us/fs-edge/" + path])
        )
    with requests.get(west.PAD_URLS["UT"], stream=True, timeout=70) as res:
        res.raise_for_status()
        with (WORK / "UT.zip").open("wb") as out:
            for chunk in res.iter_content(2**19):
                if west.guard()[1] > 265 * 2**20:
                    raise RuntimeError("archive guard")
                out.write(chunk)
    utah()
    access()
    more()
    montana_osm()
    with patch.object(west, "sites", rows), patch.object(west, "BASE", BASE):
        save(WORK / "sales", west.listings())
    publish()


if __name__ == "__main__":
    run()
