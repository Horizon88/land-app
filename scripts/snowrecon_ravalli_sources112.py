"""Reported lengths use the published connector and approach, never inferred rights."""

from snowrecon_ravalli112 import (
    search,
    D,
    prior,
    stage,
    clean,
    county,
    get,
    r,
    read,
    save,
    sh,
    xy,
    transform,
    edge,
    p,
    sys,
    json,
    access,
    datetime,
    timezone,
    BeautifulSoup,
    ids,
    base,
)
import re
from snowrecon_chain110 import MAPS
from concurrent.futures import ThreadPoolExecutor


def land():
    stage("land")
    hits = r.spatial(
        "MT easement",
        r.c.maps()["mtlegacy"][0],
        "EaseHolder",
        transform(edge.ll, p.buffer(10)).bounds,
    )
    masks = []
    for geom, z in hits or []:
        area = transform(edge.xy, geom).intersection(p)
        if area.area:
            holder = (z.get("EaseHolder") or "").lower()
            category = (
                "nonprofit land trust"
                if re.search(
                    "land trust|conservancy|land reliance|land protection", holder
                )
                else (
                    "state"
                    if re.search("montana fish|mt fwp|state of montana", holder)
                    else "unknown"
                )
            )
            masks.append(dict(area_m2=area.area, holder_class=category))
    print(masks)
    save(
        D / "easement.json",
        dict(
            features=masks,
            terms="unknown",
            type="conservation",
            url=r.c.maps()["mtlegacy"][0],
        ),
    )
    clean("land")


def roads():
    stage("rights")
    approach = read(prior / "roads.json")["segments"]
    lines = [sh.LineString(read(prior / "site.json")["connector"])] + [
        sh.LineString(v["line"]) for v in approach
    ]
    url = "https://gis.mtmdt.us/server/rest/services/MDTGIS/Routes/MapServer/"
    layers = {
        "inventory": (county + "Roads/FeatureServer/0", "JURISDICT"),
        "maintained": (county + "Roads_Publicly_Maintained/FeatureServer/0", "AGENCY"),
        "MDT on": (url + "0", "OBJECTID"),
        "MDT off": (url + "1", "OBJECTID"),
        "USFS": MAPS["usfs"],
        "MVUM": MAPS["mvum"],
        "MLRS": MAPS["row"],
    }

    def probe(item):
        k, (url, fields) = item
        bounds = sh.union_all(lines).buffer(0.00025).bounds
        t = datetime.now(timezone.utc).isoformat()
        hits = r.spatial(k, url, fields, bounds)
        out = dict(at=t, url=url, available=hits is not None, segments=[])
        for g in lines:
            q = transform(xy, g)
            groups = {}
            for geom, z in hits or []:
                u = transform(xy, geom)
                if q.distance(u) > 12:
                    continue
                kind = (
                    str(z.get(fields) or "unknown")
                    if k in ["inventory", "maintained"]
                    else "mapped"
                )
                groups.setdefault(kind, []).append(u)
            out["segments"].append(
                {
                    name: dict(
                        near_m=q.intersection(sh.union_all(gs).buffer(12)).length,
                        exact_m=q.intersection(sh.union_all(gs)).length,
                    )
                    for name, gs in groups.items()
                }
            )
        print(k, out["segments"])
        return k, out

    with ThreadPoolExecutor(3) as pool:
        res = dict(pool.map(probe, layers.items()))
    save(D / "rights.json", res)
    clean("rights")


def pages():
    stage("pages")
    links = {
        "county": "https://ravalli.us/",
        "landwatch": "https://www.landwatch.com/montana-land-for-sale/darby",
        "land": "https://www.land.com/Darby-MT/all-land/",
        "realtor": "https://www.realtor.com/realestateandhomes-search/Darby_MT/type-land",
        "club": read(D / "como.json")["url"],
        "Bitterroot": "https://www.fs.usda.gov/r01/bitterroot/permits",
    }
    out = {}
    for k, url in links.items():
        t = datetime.now(timezone.utc).isoformat()
        raw = get(k, url)
        html = BeautifulSoup(raw or b"", "html.parser")
        out[k] = dict(
            at=t,
            url=url,
            available=bool(raw),
            exact_parcel_hits=[i for i in ids if i in str(raw)],
        )
        print(
            k,
            html.title.get_text(strip=True)[:95] if html.title else None,
            [
                a["href"]
                for a in html.select("a[href]")
                if re.search("road|snow|\.pdf|gis|permit", a["href"], re.I)
            ][:10],
        )
    save(D / "pages.json", out)
    clean("pages")


def extended():
    stage("extended")
    site = sh.union_all(
        [sh.geometry.shape(v) for v in read(D / "basin/retained.json").values()]
    )
    bounds = transform(edge.ll, site.buffer(20)).bounds
    hits = r.spatial(
        "Extended easements", r.c.maps()["mtlegacy"][0], "EaseHolder", bounds
    )
    data = []
    for geom, z in hits:
        area = transform(edge.xy, geom).intersection(site)
        if not area.area:
            continue
        h = (z.get("EaseHolder") or "").lower().strip()
        group = "unknown"
        for label, pattern in [
            (
                "nonprofit",
                "brlt|mrl|tnc|rm(e)?f|land trust|conservancy|land reliance|land protection|rocky mountain elk|bitter root land|bitterroot land|conservation fund|nature conserv|vital ground|ducks unlimited",
            ),
            ("state", "fwp|state of montana|dnrc|montana fish"),
            (
                "federal",
                "usfs|usda|usfws|forest service|fish and wildlife service|nrcs",
            ),
            ("county", "ravalli county"),
        ]:
            if re.search(pattern, h):
                group = label
                break
        print(group, area.area, area.intersection(p).area, bool(h))
        data.append(
            dict(
                geometry=sh.geometry.mapping(geom),
                holder_class=group,
                site_m2=area.intersection(p).area,
            )
        )
    save(D / "extended.json", data)
    clean("extended")


def more():
    folder = stage("public")
    pdf = get(
        "Lake Como trail map",
        "https://www.bitterrootxcskiclub.net/wp-content/uploads/2022/12/Como-Ski-Trails.pdf",
    )
    if pdf and pdf.startswith(b"%PDF"):
        (folder / "trails.pdf").write_bytes(pdf)
    out = {}
    for k, url in [
        ("county", "https://ravalli.gov/"),
        ("listing", "https://www.landsearch.com/properties/darby-mt"),
        (
            "county listings",
            "https://www.landandfarm.com/search/montana/ravalli-county-land-for-sale/",
        ),
        ("local listings", "https://www.bitterrootvalleyrealestate.com/"),
    ]:
        raw = get(k, url)
        page = BeautifulSoup(raw or b"", "html.parser")
        print(
            k,
            page.title.get_text(strip=True)[:95] if page.title else None,
            [
                a["href"]
                for a in page.select("a[href]")
                if re.search("road|snow|gis", a["href"], re.I)
            ][:8],
        )
        out[k] = dict(
            url=url,
            available=bool(raw),
            at=datetime.now(timezone.utc).isoformat(),
            exact_parcel_hits=[i for i in ids if i in str(raw)],
        )
    save(D / "additional.json", out)
    print(search('Ravalli conservation easements type:"Feature Service"')[:3])


def evidence():
    from urllib.parse import urlsplit

    stage("access")
    service = "https://services3.arcgis.com/Cdxz8r11hT0MGzg1/arcgis/rest/services/FISH_AIS_WATERCRAFT_ACCESS/FeatureServer/0"
    point = sh.Point(read(D / "como.json")["point"])
    hits = r.spatial("Watercraft sites", service, "*", point.buffer(0.06).bounds)
    for g, v in hits or []:
        print(
            g.geom_type,
            list(v.keys())[:16],
            any("como" in str(s).lower() for s in v.values()),
        )
    county_url = county + "Conservation_Easements/FeatureServer/0"
    overlaps = r.spatial(
        "County instrument availability",
        county_url,
        "URL,GRANTEE",
        transform(edge.ll, p).bounds,
    )
    for g, v in overlaps or []:
        link = v.get("URL") or ""
        print("public page", urlsplit(link).hostname, link.lower().endswith(".pdf"))
    raw = get("Ravalli departments", "https://ravalli.us/Directory.aspx")
    if raw:
        print(
            [
                v["href"]
                for v in BeautifulSoup(raw, "html.parser").select("a[href]")
                if "road" in v.get_text().lower()
            ]
        )
    print(search('owner:USFS AND "ski" AND "permit"')[:2])
    clean("access")


def trailhead():
    stage("trailhead")
    pt = sh.Point(read(D / "como.json")["point"])
    hits = r.spatial(
        "County trailhead roads",
        county + "Roads/FeatureServer/0",
        "NAME,JURISDICT",
        pt.buffer(0.05).bounds,
    )
    print(
        [
            (a["NAME"], a["JURISDICT"])
            for g, a in hits
            if re.search("como|boat|ramp", a["NAME"] or "", re.I)
        ][:15]
    )
    print(search('"Bitterroot" AND "recreation sites" type:"Feature Service"')[:3])
    raw = get(
        "Local listing index", read(D / "additional.json")["local listings"]["url"]
    )
    page = BeautifulSoup(raw, "html.parser")
    print(
        [
            a["href"]
            for a in page.select("a[href]")
            if re.search("darby|land-for-sale|acreage|ranch", a["href"], re.I)
        ][:6]
    )
    clean("trailhead")


def darby():
    stage("darby")
    u = "https://www.bitterrootvalleyrealestate.com/darby-mt/"
    raw = get("Darby public listings", u)
    page = BeautifulSoup(raw or b"", "html.parser")
    results = dict(
        at=datetime.now(timezone.utc).isoformat(),
        available=bool(raw),
        url=u,
        parcel_match=any(i in str(raw) for i in ids),
        price_markers=page.get_text().count("$"),
    )
    print(results)
    save(D / "darby.json", results)
    pt = sh.Point(read(D / "como.json")["point"])
    hits = r.spatial(
        "Boat launch approach",
        county + "Roads/FeatureServer/0",
        "NAME",
        pt.buffer(0.05).bounds,
    )
    ramps = [
        g for g, a in hits or [] if re.search("boat|ramp|launch", a["NAME"] or "", re.I)
    ]
    print("ramp features", len(ramps))
    if ramps:
        subject = access.lookup(ids[0])[0]
        checks = []
        for g in ramps:
            for q in sh.get_parts(g):
                for point in [q.coords[0], q.coords[-1]]:
                    raw = get(
                        "Launch endpoint",
                        access.c.url,
                        dict(
                            f="json",
                            inSR=4326,
                            geometry=",".join(map(str, point[:2])),
                            geometryType="esriGeometryPoint",
                            spatialRel="esriSpatialRelIntersects",
                            outFields="PARCELID,PropType",
                            returnGeometry="false",
                        ),
                    )
                    for v in json.loads(raw)["features"] if raw else []:
                        z = v["attributes"]
                        rec = access.lookup(z["PARCELID"])
                        checks.append(
                            dict(
                                kind=z["PropType"],
                                entity=(
                                    rec[0][0] == subject[0]
                                    if rec and rec[0][0]
                                    else None
                                ),
                                mail=(
                                    rec[0][1] == subject[1]
                                    if rec and rec[0][1]
                                    else None
                                ),
                            )
                        )
        save(D / "launch.json", checks)
    clean("darby")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
