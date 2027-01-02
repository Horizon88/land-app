from sources import *
import re, csv, io
from bs4 import BeautifulSoup
from shapely.ops import nearest_points


def features(k):
    for f in read(W / k)["features"]:
        if f["geometry"]:
            yield transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"]))), f[
                "properties"
            ]


stop = sh.Point(line.coords[-1])


def tiger():
    import fiona

    with fiona.open(
        "zip://" + str(Path.home() / ".cache/snowrecon/us/tl_2025_30067_roads.zip")
    ) as src:
        for f in src.filter(bbox=geo.buffer(0.13).bounds):
            if f.properties["MTFCC"] in ("S1100", "S1200", "S1400"):
                yield transform(xy, sh.geometry.shape(f.geometry)), dict(f.properties)


def nearest():
    print(stop)
    for k in [
        "tiger",
        "framework",
        "MDT_off",
        "MDT_on",
        "plow",
        "PLSS",
        "historical",
        "row",
    ]:
        if not (W / k).exists() and k != "tiger":
            continue
        parts = tiger() if k == "tiger" else features(k)
        for geom, v in sorted(parts, key=lambda pair: pair[0].distance(stop))[:6]:
            print(
                k,
                round(geom.distance(stop), 1),
                {
                    i: v[i]
                    for i in [
                        "LINEARID",
                        "OBJECTID",
                        "St_Name",
                        "Access",
                        "Ownership",
                        "ROUTE_NAME",
                        "ROUTE_ID",
                        "STATE_MNT",
                        "CC_LOS_ID",
                        "FRSTDIVNO",
                        "BLM_PROD",
                        "CSE_DISP",
                        "PAT_NR",
                    ]
                    if i in v
                },
            )


def identity():
    import snowrecon_id80 as ref
    from snowrecon_dd_mt import classify

    base = read(E / "rule10.json")
    contacts = read(E / "rings.json")[lot]["contacts"]
    ids = [lot, *contacts, *[i for a in base["controls"] for i in a["lots"]]]

    def query(k, w):
        b = get(
            k,
            st.DNRC + "/query",
            dict(
                f="json",
                where=w,
                outFields="PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode,PropType,TotalBuildingValue,TotalValue,Subdivision,CertificateOfSurvey,LegalDescriptionShort",
                returnGeometry="false",
            ),
            False,
        )
        if not b:
            return [], False
        d = json.loads(b)
        return [
            v["attributes"] for v in d.get("features", [])
        ], "features" in d and not d.get("exceededTransferLimit")

    records, complete = query(
        "cadastre", "PARCELID IN (" + ",".join(map(repr, ids)) + ")"
    )
    data = {v["PARCELID"]: v for v in records}
    assert complete and set(data) == set(ids)
    v = data[lot]
    pair = ref.identity("MT", v)
    assert all(pair)
    checks = dict(
        date="2027-01-02",
        recorded_class=classify(v["OwnerName"]),
        record_count=sum(z["PARCELID"] == lot for z in records),
        cos=bool(v["CertificateOfSurvey"]),
        subdivision=bool(v["Subdivision"]),
        plat_trigger=bool(
            re.search(
                r"\b(ski|resort|club|lift|condo|plat)\b",
                str(
                    [
                        v[i]
                        for i in [
                            "Subdivision",
                            "CertificateOfSurvey",
                            "LegalDescriptionShort",
                        ]
                    ]
                ),
                re.I,
            )
        ),
        built=v["PropType"] == "Improved Property"
        or (v["TotalBuildingValue"] or 0) > 0,
        high_value=(v["TotalValue"] or 0) >= 1000000
        or (v["TotalBuildingValue"] or 0) >= 500000,
    )
    checks["controls"] = [
        dict(
            lots=c["lots"],
            entity_mail=ref.match(
                pair, ref.index([ref.identity("MT", data[i]) for i in c["lots"]])
            ),
        )
        for c in base["controls"]
    ]
    for i, hit in contacts.items():
        hit["same_now"] = ref.identity("MT", data[i]) == pair
        hit["class"] = classify(data[i]["OwnerName"] or "")
        assert not hit["same_now"] and not hit["same"]
    save(
        D / "neighbors.json",
        dict(
            primary=[lot],
            directed=contacts,
            additions=[],
            reason="No matching group, even on corners. Surplus capacity has no role.",
        ),
    )
    checks["operating"] = r["flags"][lot]
    checks["comparison_counts"] = list(base["areas"].values())
    for k, where in [
        (
            "clubs",
            """(PARCELID LIKE '49%' OR PARCELID LIKE '40%' OR PARCELID LIKE '25%' OR PARCELID LIKE '47%') AND (UPPER(OwnerName) LIKE '%SKI CLUB%' OR UPPER(OwnerName) LIKE '%SKI AREA%' OR UPPER(OwnerName) LIKE '%YELLOWSTONE CLUB%' OR UPPER(OwnerName) LIKE '%CRAZY MOUNTAIN%' OR UPPER(OwnerName) LIKE '%CRAZY MT%' OR UPPER(OwnerName) LIKE '%SKI RANCH%' OR UPPER(OwnerName) LIKE '%MOUNTAIN CLUB%')""",
        )
    ]:
        recs, ok = query(k, where)
        checks[k] = dict(
            complete=ok,
            count=len(recs),
            entity_mail=(
                ref.match(pair, ref.index([ref.identity("MT", t) for t in recs]))
                if recs
                else None
            ),
        )
    b = get("IRS", "https://www.irs.gov/pub/irs-soi/eo_mt.csv", cache=False)
    if b:
        club = [
            v
            for v in csv.DictReader(io.StringIO(b.decode("latin1")))
            if re.search(r"\bski\b|snowboard|mountain club|skiing", v["NAME"], re.I)
        ]
        checks["IRS"] = dict(
            count=len(club),
            entity_mail=ref.match(
                pair,
                ref.index(
                    [
                        (
                            ref.norm(v["NAME"]),
                            ref.unit(v["STREET"], v["CITY"], v["STATE"], v["ZIP"]),
                        )
                        for v in club
                    ]
                ),
            ),
        )
    save(D / "identity.json", checks)


def documents():
    urls = list(
        dict.fromkeys(
            a["href"]
            for a in BeautifulSoup(
                (W / "subdivision").read_text(), "html.parser"
            ).select("a[href]")
            if "pages/33/" in a["href"] and ".pdf" in a["href"].lower()
        )
    )
    batch(
        [("doc" + str(i), u) for i, u in enumerate(urls)]
        + [
            (
                "FSski",
                "https://www.arcgis.com/sharing/rest/search",
                dict(
                    q='ski "Custer Gallatin" type:"Feature Service"', num=100, f="json"
                ),
            ),
            (
                "wiki",
                "https://en.wikipedia.org/w/api.php",
                dict(
                    action="query",
                    format="json",
                    titles="Mans Foot Mountain",
                    prop="images",
                ),
            ),
            (
                "usgs",
                "https://www.usgs.gov/search",
                dict(keywords="Mans Foot Mountain"),
            ),
            ("maps", "https://www.parkcountymt.gov/Government-Departments/GIS/"),
            (
                "records",
                "https://www.parkcountymt.gov/Government-Departments/Clerk-Recorder/",
            ),
            (
                "FSuse",
                "https://apps.fs.usda.gov/arcx/rest/services/EDW",
                dict(f="json"),
            ),
        ]
    )


def roads(geometry_only=False):
    from collections import defaultdict
    import math, heapq, itertools

    graph = defaultdict(list)

    def edge(a, b, key):
        d = math.dist(a, b)
        graph[a].append((b, d, key))
        graph[b].append((a, d, key))

    shapes = list(tiger())
    first, attrs = min(shapes, key=lambda t: t[0].distance(stop))
    snap = nearest_points(first, stop)[0]
    assert abs(stop.distance(snap) - r["terrain"]["road_m"]) < 0.0001
    highway = set()
    for o, v in shapes:
        for part in sh.get_parts(o):
            if v["MTFCC"] == "S1200" and v["FULLNAME"] == "US Hwy 89":
                highway.update(part.coords)
            for a, b in zip(part.coords, list(part.coords)[1:]):
                edge(a, b, v["LINEARID"])
                if o == first and sh.LineString([a, b]).distance(snap) < 1e-6:
                    for t in [a, b]:
                        edge(snap.coords[0], t, v["LINEARID"])
    origin = snap.coords[0]
    dist = {origin: 0}
    prev = {}
    heap = [(0, origin)]
    while heap:
        d, a = heapq.heappop(heap)
        if d > dist[a]:
            continue
        for b, length, key in graph[a]:
            if d + length < dist.get(b, float("inf")):
                dist[b] = d + length
                prev[b] = (a, key, length)
                heapq.heappush(heap, (dist[b], b))
    hwy = sh.MultiPoint(list(highway))
    close = (
        min(highway.intersection(dist), key=dist.get)
        if highway.intersection(dist)
        else min(dist, key=lambda v: sh.Point(v).distance(hwy))
    )
    print(len(highway), len(dist), close in highway, close, dist[close])
    seq = []
    while close != origin:
        a, k, length = prev[close]
        seq.append((k, a, close, length))
        close = a
    pieces = [("unmapped gap", sh.LineString([stop, snap]))]
    for k, part in itertools.groupby(reversed(seq), key=lambda x: x[0]):
        paths = list(part)
        pieces.append((k, sh.LineString([paths[0][1]] + [z[2] for z in paths])))
    out = []
    if geometry_only:
        return pieces
    county = list(features("agency"))
    for k, o in pieces:
        row = dict(
            segment=k,
            length_m=o.length,
            start=ll(*o.coords[0]),
            end=ll(*o.coords[-1]),
            passage="no_record_found",
            winter_service="unknown",
        )
        for service in ["MDT_off", "MDT_on", "framework", "plow", "row"]:
            shape, v = min(features(service), key=lambda pair: o.distance(pair[0]))
            row[service] = dict(
                id=v["OBJECTID"],
                gap_m=o.distance(shape),
                within_10m_m=o.intersection(shape.buffer(10)).length,
            )
        row["county"] = [
            dict(
                id=v["OBJECTID"],
                agency=v["AGENCY"],
                designation=v["ROADTYPE"],
                near_m=o.intersection(part.buffer(10)).length,
            )
            for part, v in county
            if o.distance(part) <= 10
        ]
        dominant = max(row["county"], key=lambda a: a["near_m"], default=None)
        if dominant and dominant["near_m"] >= 0.95 * o.length:
            row["winter_service"] = dominant["designation"]
            row["jurisdiction"] = dominant["agency"]
        else:
            row["jurisdiction"] = "mixed or unknown"
        row["inventory"] = (
            "county overlap within 10 m"
            if row["county"]
            else "no county designation within 10 m"
        )
        row["private_driveway_gap_m"] = min(
            o.distance(q) for q, v in features("county2")
        )
        out.append(row)
        print(k, round(o.length), row["MDT_off"]["within_10m_m"])
    save(
        D / "winter.json",
        dict(
            source="TIGER 2025 30067 roads",
            status="geometric connection only",
            reaches_US89=bool(highway.intersection(dist)),
            chain=out,
        ),
    )


def inventory():
    root = "https://www.arcgis.com/sharing/rest/content/items/"
    blob = get(
        "designation", root + "b9985a9c488a4c5dab16c7757bb6ffd6/data", {"f": "json"}
    )
    if blob:
        for i, value in enumerate(json.loads(blob).get("dataSources", {}).values()):
            print(i, value.get("type"), value.get("itemId"))
            if value.get("type") == "WEB_MAP":
                b = get(
                    "designmap" + str(i),
                    root + value["itemId"] + "/data",
                    {"f": "json"},
                )
                if b:
                    print(
                        [
                            (a.get("title"), a.get("url"))
                            for a in json.loads(b)["operationalLayers"]
                        ][:10]
                    )
    for n in (17, 18):
        b = get(
            "patent" + str(n),
            "https://glorecords.blm.gov/Api/Patent/Search",
            dict(state="MT", meridian="20", township="8S", range="7E", section=n),
            False,
        )
        print(n, len(b) if b else None, b and b.lstrip().startswith(b"<"))


def county():
    layers = read(W / "designmap0")["operationalLayers"]
    for i in [9, 4, 6, 2]:
        url = layers[i]["url"]
        b = get("fields" + str(i), url, dict(f="json"))
        if not b:
            continue
        fields = [f["name"] for f in json.loads(b).get("fields", [])]
        print(i, fields[:55])
        selection = ",".join(
            k
            for k in fields
            if re.fullmatch(
                "OBJECTID.*|ROAD_CLASS|SURFACE|MAINT.*|WINTER.*|SNOW.*|LEGAL.*|JURIS.*|PUBLIC.*|SEASON.*|ROW.*",
                k,
                re.I,
            )
        )
        if selection:
            get("county" + str(i), url + "/query", args(9500, "1=1", selection))


def operating():
    base = Path.home() / ".cache/snowrecon"
    stats = {}
    for key, f in [
        ("areas", next((base / "openskimap").glob("78b31*.geojson"))),
        ("lifts", base / "story/lifts"),
        ("runs", base / "honshu-retry/runs.geojson"),
    ]:
        h = hashlib.sha256()
        nearby = []
        with f.open("rb") as file:
            for row in file:
                h.update(row)
                if not row.startswith(b'{"geometry"') or not re.search(
                    rb"-11[012]\.", row
                ):
                    continue
                v = json.loads(row.rstrip(b",\r\n"))
                if v["properties"]["status"] != "operating" or not v["geometry"]:
                    continue
                shape = sh.force_2d(sh.geometry.shape(v["geometry"]))
                if shape.distance(geo) > 1:
                    continue
                nearby.append(transform(xy, sh.make_valid(shape)).distance(g))
        stats[key] = dict(
            sha256=h.hexdigest(),
            within_25km=sum(x <= 25000 for x in nearby),
            nearest_m=min(nearby, default=None),
            source="https://tiles.openskimap.org/geojson/"
            + ("ski_areas" if key == "areas" else key)
            + ".geojson",
        )
        print(key, stats[key], flush=True)
    save(D / "operating.json", stats)
