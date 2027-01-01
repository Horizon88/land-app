"""Free public layers and local listing snapshots. Retain classes and counts only."""

from snowrecon_site93 import *
import snowrecon_sweet_grass_close as c
import gzip
from urllib.parse import urlsplit
from pyproj import Transformer


def sale(polys):
    rows = []
    for path in s.sub.t.listing_sources():
        if not (ROOT / path).exists():
            continue
        raw = (ROOT / path).read_bytes()
        items = json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)
        count = 0
        hits = {i: [] for i in polys}
        bounds = sh.union_all(list(polys.values())).buffer(0.02).bounds
        for item in items:
            if (
                item.get("cf") != "USA"
                or not urlsplit(item.get("u") or "").netloc
                or "google.com" in item["u"]
            ):
                continue
            count += 1
            x, y = [s.sub.t.number(item.get(i)) for i in ("lon", "lat")]
            if (
                x is None
                or y is None
                or not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3])
            ):
                continue
            for i, p in polys.items():
                gap = transform(edge.xy, p).distance(sh.Point(*edge.xy(x, y)))
                if gap <= 250:
                    hits[i].append(gap)
        rows.append(
            dict(
                path=path,
                checked=day,
                count=count,
                sha256=hashlib.sha256(raw).hexdigest(),
                within250_m=hits,
            )
        )
    return rows


def survey(name, polys):
    s.work = w = start(name)
    s.extent = sh.union_all(list(polys.values())).bounds
    layers = {
        k: c.maps()[k]
        for k in ("plss", "exchange", "pad", "on", "off", "MDT", "state", "mtlegacy")
    }
    layers.update({k: (c.maps()[k][0], "CSE_DISP") for k in ("row", "acq")})
    layers.update({k: (url, "CSE_DISP") for k, url in s.sub.FED.items()})
    layers["mlr"] = (s.EASEMENTS["mlr"], "OBJECTID")
    if name == "sweetgrass":
        s.extent = transform(
            c.sg.co.mt.inverse, sh.union_all([c.FOOT, *c.lines()]).envelope.buffer(400)
        ).bounds
        layers.update({k: c.maps()[k] for k in ("county", "dnrc", "plow")})
    result = dict(checked=day, inputs={}, lots={i: {} for i in polys})
    for k, (url, cols) in layers.items():
        l.guard()
        s.layer((k, (url, cols)))
        result["inputs"][k] = dict(url=url, fields=cols, status="unknown")
        if not (w / k).exists():
            continue
        features = read(w / k)
        result["inputs"][k].update(status="checked", count=len(features))
        for i, p in polys.items():
            hits = []
            for f in features:
                if not f["geometry"]:
                    continue
                g = sh.make_valid(sh.geometry.shape(f["geometry"]))
                if not g.intersects(p):
                    continue
                q = transform(edge.xy, g.intersection(p))
                hits.append(
                    dict(
                        area_m2=q.area,
                        length_m=q.length,
                        classes={
                            key: val
                            for key, val in f["properties"].items()
                            if key
                            in [
                                "FRSTDIVID",
                                "CSE_DISP",
                                "EHoldTyp",
                                "Des_Tp",
                                "STATE_MNT",
                                "SEASONAL",
                                "CC_LOS_ID",
                            ]
                        },
                    )
                )
            result["lots"][i][k] = hits
    result["listing_sources"] = sale(polys)
    save(OUT / (name + ".json"), result)
    if name == "sweetgrass":
        keys = ["on", "off", "county", "dnrc", "plss", "MDT"]
        data = {
            k: [(c.sg.projected(f["geometry"]), f["properties"]) for f in read(w / k)]
            for k in keys
        }
        route = c.route_segments(data)
        for x in route["segments"]:
            x.pop("mlrs", None)
            x["inventory"] = {
                k: {
                    f: y
                    for f, y in v.items()
                    if f in ["SEASONAL", "STATE_MNT", "Road_Class", "CC_LOS_ID"]
                }
                for k, v in x["inventory"].items()
            }
        result["route"] = route
        save(OUT / (name + ".json"), result)


def sweet():
    survey(
        "sweetgrass",
        {
            x: sh.geometry.shape(c.D["lots"][k]["geometry"])
            for k, x in c.sg.IDS.items()
            if x in grass
        },
    )


def park_title():
    survey(
        "park-title",
        {i: sh.geometry.shape(g) for i, g in read(BASE / "county/land/geo").items()},
    )


def missing():
    w = start("missing")
    pid = "30128433101010000"
    p = sh.geometry.shape(b.fetchlots([pid])[0]["geometry"])
    r = next(x for x in field["layouts"].values() if x["lots"] == [pid])
    reg = dict(
        missing_grids={pid: dict(epsg=4326, bounds=p.bounds, missing=None)},
        layouts={pid: r},
    )
    v.W = w
    with patch.object(v, "read", return_value=reg):
        v.ladder()
    x = read(w / "coverage")[pid]
    x["checked"] = day
    x["decision"] = "pending_lidar_final"
    x["reason"] = "No indexed native DEM. No two validated state controls."
    assert x["checks"]["Digital Elevation Model (DEM) 1 meter"] == []
    save(OUT / "missing.json", x)


def access():
    w = start("park")
    folder = BASE / "access"
    (folder / "fse").mkdir(parents=True, exist_ok=True)
    shapes = read(w / "shapes79")
    save(folder / "fse/shapes79", {"pair": shapes[b.key(pair)]})
    with patch.object(l, "OUT", OUT), patch.object(l, "BASE", folder):
        l.roads()


def sources():
    start("sources")
    status = {}
    for name, url in dict(
        glo=s.sub.t.GLO,
        park="https://www.parkcounty.org/Government-Departments/Planning/",
        project="https://www.fs.usda.gov/project/?project=56687",
        madison="https://madisoncountymt.gov/",
    ).items():
        try:
            r = rb.checked(url, timeout=18)
            status[name] = dict(url=url, http=r.status_code, checked=day)
        except Exception as ex:
            status[name] = dict(url=url, error=type(ex).__name__, checked=day)
    save(OUT / "sources.json", status)


def zoning():
    start("planning")
    url = "https://services3.arcgis.com/De8iY1SoM3l4PKku/arcgis/rest/services/"
    g = {i: sh.geometry.shape(x) for i, x in read(BASE / "county/land/geo").items()}
    out = dict(
        checked=day,
        page="https://www.parkcountymt.gov/Government-Departments/Planning/Zoning-Applicaitons/",
        map="https://experience.arcgis.com/experience/cb15aae5ad204e4e8c73441f437217cb",
    )
    for key, endpoint, fields in [
        ("zones", "ParkCountyZoning_2025/FeatureServer/34", "ZONENAME,ZONECLASS"),
        (
            "subdivisions",
            "ParkCountySubdivisions_PublicView/FeatureServer/0",
            "Subdivision,Community",
        ),
    ]:
        data = idaho.spatial(
            url + endpoint, fields, sh.union_all(list(g.values())).bounds
        )
        features = [
            (sh.make_valid(sh.geometry.shape(f["geometry"])), f["properties"])
            for f in data["features"]
        ]
        out[key] = dict(
            source=url + endpoint,
            hits={
                i: [
                    dict(
                        resort_text=bool(
                            l.re.search(
                                r"RESORT|SKI CLUB|SKI AREA|YELLOWSTONE CLUB|BIG SKY",
                                str(a),
                                l.re.I,
                            )
                        ),
                        zone=a.get("ZONENAME"),
                        zone_class=a.get("ZONECLASS"),
                        area_m2=transform(edge.xy, p.intersection(q)).area,
                    )
                    for q, a in features
                    if p.intersection(q).area > 0
                ]
                for i, p in g.items()
            },
        )
        save(OUT / "zoning.json", out)


def static():
    start("mvum")
    import requests

    u = read(US / "site91/mvum.json")["source"]
    x = dict(url=u, checked=day, status="unknown")
    try:
        l.guard()
        n.locked_reserve(512)
        with requests.get(
            u, headers={"Range": "bytes=0-511"}, timeout=25, stream=True
        ) as res:
            x.update(http=res.status_code)
    except Exception as exc:
        x.update(error=type(exc).__name__)
    save(OUT / "static.json", x)


def reference():
    w = start("reference")
    geo = {i: sh.geometry.shape(x) for i, x in read(BASE / "county/land/geo").items()}
    area = transform(edge.xy, sh.union_all(list(geo.values())))
    groups = [
        (label, p, "MT")
        for label, p in idaho.maps()
        if p.area and p.distance(area) <= 100000 and p.intersects(a.state("MT"))
    ]
    refs = [idaho.reference(job) for job in groups]
    assert all(x["status"] == "checked" for x, y in refs)
    pairs = {pair for x, y in refs for pair in y if all(pair)}
    pairs.update(idaho.identity("MT", f["properties"]) for f in b.fetchlots(idaho.YC))
    checks = {}
    for f in b.fetchlots(sorted(geo)):
        z = f["properties"]
        pair = idaho.identity("MT", z)
        checks[z["PARCELID"]] = dict(
            entity=any(pair[0] == x for x, y in pairs),
            full_match=pair in pairs,
            mail_only=any(pair[1] == y and pair[0] != x for x, y in pairs),
        )
    save(
        OUT / "park-control.json",
        dict(
            checked=day,
            checks=checks,
            tuples=len(pairs),
            principal="unknown",
            agent="unknown",
            parent="unknown · MT SOS 403 per plan",
            irs=idaho.old.ut.IRS.replace("_ut.", "_mt."),
        ),
    )


def extra():
    from snowrecon_easement_labels import ce

    start("instruments")
    d = {}
    for label, file, ids in [
        (
            "Madison",
            BASE / "land/geo",
            read(US / "site91/site.json")["layouts"]["25069429101010000"]["lots"],
        ),
        ("Park", BASE / "county/land/geo", pair),
    ]:
        polys = read(file)
        q = sh.union_all([sh.make_valid(sh.geometry.shape(polys[i])) for i in ids])
        p = transform(edge.xy, q)
        item = d[label] = dict(url=ce.NCED, checked=day, status="unknown")
        try:
            rr = rb.checked(
                ce.NCED + "/query",
                params=dict(
                    f="geojson",
                    geometry=",".join(map(str, q.bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    outSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                    where="1=1",
                    outFields="eholdtype",
                ),
                timeout=30,
            )
            rr.raise_for_status()
            data = rr.json()
            assert not data.get("exceededTransferLimit") and not data.get(
                "properties", {}
            ).get("exceededTransferLimit")
            hits = [
                (
                    transform(edge.xy, sh.make_valid(sh.geometry.shape(x["geometry"]))),
                    x["properties"].get("eholdtype"),
                )
                for x in data["features"]
            ]
            area = p.intersection(sh.union_all([g for g, a in hits])).area
            item.update(
                status="checked",
                area_m2=area,
                pct=area * 100 / p.area,
                classes=sorted(
                    {a for g, a in hits if a and g.intersection(p).area > 0}
                ),
            )
        except (KeyError, ValueError, OSError) as e:
            item.update(error=type(e).__name__)
    url = "https://www.federalregister.gov/api/v1/documents.json"
    result = d["notice"] = dict(
        url=url,
        checked=day,
        query='"South Crazy Mountains Land Exchange"',
        status="unknown",
    )
    try:
        rr = rb.checked(
            url,
            params={"conditions[term]": result["query"], "fields[]": "document_number"},
            timeout=20,
        )
        rr.raise_for_status()
        result.update(count=rr.json()["count"], status="checked")
    except (KeyError, ValueError, OSError) as e:
        result.update(error=type(e).__name__)
    save(OUT / "instruments.json", d)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
