"""Baker 186.71. Run from repository root with PYTHONPATH=scripts."""

import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
import shapely as sh
from bs4 import BeautifulSoup
from pyproj import Transformer
from shapely.ops import transform

D = Path(__file__).resolve().parent
BASE = "4010d424a86f91567ce765d0f5e351bd59774c8c"
U = Path("docs/snowrecon_us")
E = U / "eor123"
W = Path(".west/usac-scratch")
CACHE = Path.home() / ".cache/snowrecon"


def read(p):
    return json.loads(Path(p).read_bytes())


def save(k, v):
    (D / (k + ".json")).write_text(
        json.dumps(v, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )


def load(k):
    return read(E / (k + ".json"))


keys = load("ranking")
first = keys[0]
x = load(first)
xy = Transformer.from_crs(4326, 26911, always_xy=True).transform
ll = Transformer.from_crs(26911, 4326, always_xy=True).transform
parts = {
    i: transform(xy, sh.geometry.shape(g))
    for k in keys
    for i, g in load("locations")[k]["outlines"].items()
}
sites = {k: sh.union_all([parts[i] for i in k.split("-")]) for k in keys}
lines = {
    k: transform(xy, sh.LineString(v["polyline"]))
    for k, v in x["route"]["paths"].items()
}
track = sh.union_all(list(lines.values()))
stop = transform(xy, sh.Point(x["endpoint"]["bottom"]))


def audit():
    records = []
    for row in load("measured"):
        k = row["id"]
        path = E / (k + ".json")
        assert path.read_bytes() == subprocess.check_output(
            ["git", "show", BASE + ":" + str(path)]
        )
        raw = load(k)
        a = load("attribution")[k]
        ep = raw["endpoint"]
        assert (
            ep["start_m"] - a["route_fit"]["floor_m"]
            == row["above_floor_m"]
            == ep["margin_m"]
        )
        assert ep["drop_m"] == row["return_m"] and ep["road_m"] == row["road_m"]
        assert raw["components"][0]["days"] == row["days"] and all(
            raw["route"]["clear"].values()
        )
        roles = {
            "B02035": {
                "role": "track and independent floor",
                "without": "measured route lost",
            }
        }
        for i, t in a["roles"].items():
            role = (
                "connector for B02061" if i == "B02067" and "B02061" in k else t["role"]
            )
            roles[i] = {
                "role": role,
                "without_days_upper_bound": t["held_vertical_days"],
                "connected": t["connected"],
            }
        records.append(
            dict(
                **row,
                primary=k == first,
                roles=roles,
                sha256_summary=hashlib.sha256(path.read_bytes()).hexdigest(),
                sha256_native=raw["sha256"],
                stops=raw["components"][0]["endpoints"],
                exposure=raw["route"]["exposure"],
                travel=load("travel")[k],
                track_m=a["track_m"],
            )
        )
    save("replay", records)
    print("summaries verified", len(records))


session = requests.Session()
session.trust_env = False
session.headers.update(
    {
        "User-Agent": "SnowRecon/21.25 Baker public land research github.com/Horizon88/land-app"
    }
)


def get(tag, url, params=None, limit=5000000):
    log = read(D / "http.json") if (D / "http.json").exists() else []
    host = urlsplit(url).hostname
    if any(r["host"] == host and r["status"] in [401, 403, 499, 429, 503] for r in log):
        return
    free = shutil.disk_usage(".").free
    assert free >= 6 * 2**30
    item = {
        "tag": tag,
        "url": url,
        "host": host,
        "utc": datetime.now(timezone.utc).isoformat(),
        "free": free,
        "status": "error",
        "retry_after": None,
        "bytes": 0,
    }
    log.append(item)
    try:
        with session.get(
            url,
            params=params,
            timeout=(6, 45 if tag == "ring" else 12),
            stream=True,
            allow_redirects=False,
        ) as r:
            item.update(status=r.status_code, retry_after=r.headers.get("Retry-After"))
            if r.is_redirect:
                item["redirect"] = urljoin(url, r.headers["Location"]).split("?")[0]
            if r.status_code != 200:
                return
            content = r.raw.read(limit + 1, decode_content=True)
            item["bytes"] = len(content)
            if len(content) <= limit:
                return content
    except (requests.RequestException, OSError) as err:
        item["failure"] = type(err).__name__
        return
    finally:
        save("http", log)
        print(tag, item["status"], item["bytes"])


def js(*args, **kw):
    try:
        return json.loads(get(*args, **kw) or "{}")
    except ValueError:
        return {}


def osm():
    for kind, path in [
        ("areas", next((CACHE / "openskimap").glob("78b31b*.geojson"))),
        ("runs", CACHE / "honshu-retry/runs.geojson"),
        ("lifts", CACHE / "honshu-retry/lifts.geojson"),
    ]:
        hits = []
        with path.open("rb") as f:
            for line in f:
                if not line.startswith(b'{"geometry"') or b"[-118." not in line:
                    continue
                a = json.loads(line.rstrip(b",\r\n"))
                if a["properties"].get("status") != "operating" or not a["geometry"]:
                    continue
                p = transform(
                    xy, sh.force_2d(sh.make_valid(sh.geometry.shape(a["geometry"])))
                )
                if kind == "areas" and not p.area:
                    continue
                if min(p.distance(g) for g in sites.values()) <= 25000:
                    hits.append(p)
        print(kind, len(hits))
        if kind == "areas" and hits:
            (W / "ski.wkb").write_bytes(min(hits, key=sites[first].distance).wkb)
        save(
            "osm_" + kind,
            {
                k: sorted(p.distance(g) for p in hits if p.distance(g) <= 25000)
                for k, g in sites.items()
            },
        )


def box(p, sr=26911):
    return {
        "geometry": ",".join(map(str, p.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": sr,
        "spatialRel": "esriSpatialRelIntersects",
    }


def county():
    import snowrecon_eor120 as c

    to = Transformer.from_crs(26911, 5070, always_xy=True).transform
    back = Transformer.from_crs(5070, 26911, always_xy=True).transform

    def lots(tag, p):
        a = js(
            tag,
            c.SOURCES["41001"] + "/query",
            dict(
                **box(transform(to, p).buffer(5), 5070),
                where="1=1",
                f="geojson",
                outSR=5070,
                geometryPrecision=2,
                returnZ="false",
                returnM="false",
                outFields="FID,MapTaxlot",
            ),
            limit=30000000,
        )
        assert not a.get("exceededTransferLimit") and not a.get("properties", {}).get(
            "exceededTransferLimit"
        )
        return [
            (
                f["properties"]["MapTaxlot"],
                sh.make_valid(sh.geometry.shape(f["geometry"])),
            )
            for f in a["features"]
            if f.get("geometry")
        ]

    rows = lots("ring", sh.union_all(list(parts.values())))
    chosen = {}
    for i, g in parts.items():
        p = transform(to, g)
        matches = [
            (key, a) for key, a in rows if a.intersection(p).area > 0.99 * p.area
        ]
        assert len(matches) == 1
        chosen[i] = matches[0]
    hits = {}
    ring = []
    for i, (key, g) in chosen.items():
        old = load("neighbors")[i]["neighbors"]
        for k, a in rows:
            if k == key:
                continue
            edge = g.boundary.intersection(a.boundary).length
            if not edge:
                continue
            match = [n for n, v in old.items() if abs(edge - v["edge_m"]) < 0.001]
            assert len(match) == 1, (i, edge)
            j = match[0]
            hits[j] = k
            p = transform(back, a)
            ring.append(
                {
                    "lot": i,
                    "neighbor": j,
                    "edge_m": edge,
                    "prior_same": old[j]["same"],
                    "to_stop_m": p.distance(stop),
                    "to_track_m": p.distance(track),
                }
            )
        assert {r["neighbor"] for r in ring if r["lot"] == i} == {
            n for n, v in old.items() if v["edge_m"] > 0
        }
    print("ring", len(ring))

    def records(keys):
        data = js(
            "assessment",
            c.CUR + "/query",
            {
                "f": "json",
                "where": "GISKEY IN ("
                + ",".join(map(repr, sorted(set(keys) - {None})))
                + ")",
                "outFields": "GISKEY,OWNER,CONTRACTBU,ADDLINE_1,ADDLINE_2,CITYSTATE,ZIP,AVIMP,AVLAND,ZONE_1",
                "returnGeometry": "false",
            },
        )
        assert not data.get("exceededTransferLimit")
        return {f["attributes"]["GISKEY"]: f["attributes"] for f in data["features"]}

    a = records(hits.values())
    anchor = c.identity(a[chosen["B02035"][0]]["OWNER"], None, None)[0]
    assert anchor and all(
        c.identity(a[k]["OWNER"], None, None)[0] == anchor for k, g in chosen.values()
    )
    for r in ring:
        v = a.get(hits[r["neighbor"]], {})
        val, flags = c.identity(v.get("OWNER"), None, None)
        r["class"] = (
            "public"
            if flags.get("public")
            else "same block"
            if val == anchor
            else "other"
            if val
            else "unknown"
        )
    save("neighbors", ring)
    area = sh.from_wkb((W / "ski.wkb").read_bytes())
    ref = records(
        [
            k
            for k, p in lots("operating", area)
            if p.intersection(transform(to, area)).area > 0
        ]
    )

    def names(v):
        return {c.normalize(v[f]) for f in ("OWNER", "CONTRACTBU") if v[f]} - {"", None}

    def postal(v):
        if all(v[k] for k in ("ADDLINE_1", "CITYSTATE", "ZIP")):
            return tuple(
                c.normalize(str(v[k] or ""))
                for k in ("ADDLINE_1", "ADDLINE_2", "CITYSTATE", "ZIP")
            )

    out = {}
    for i, (k, g) in chosen.items():
        v = a[k]
        _, flags = c.identity(v["OWNER"], v["AVIMP"], v["AVLAND"])
        out[i] = dict(
            **flags,
            entity_or_contract=any(names(v) & names(z) for z in ref.values())
            if ref
            else None,
            full_mail=any(postal(v) == postal(z) for z in ref.values())
            if postal(v) and any(postal(z) for z in ref.values())
            else None,
            zone_present=bool(v["ZONE_1"]),
        )
    save(
        "comparison",
        {
            "lots": out,
            "reference_records": len(ref),
            "reference_complete_mail": sum(bool(postal(v)) for v in ref.values()),
            "record_class": load("review")["record_class"],
            "record_groups": 1,
        },
    )


def page(tag, url, pattern, terms=None):
    from bs4 import BeautifulSoup

    for _ in range(4):
        b = get(tag, url)
        if b:
            break
        last = read(D / "http.json")[-1]
        if last["tag"] != tag or not last.get("redirect") or last["redirect"] == url:
            return {}, []
        url = last["redirect"]
    if not b:
        return {}, []
    if b.startswith(b"%PDF"):
        import io

        from pypdf import PdfReader

        text = " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(b)).pages)
        links = []
    else:
        soup = BeautifulSoup(b, "html.parser")
        text = soup.get_text(" ", strip=True)
        links = [
            urljoin(url, v["href"])
            for v in soup.select("a[href]")
            if re.search(pattern, v.get_text(" ", strip=True), re.IGNORECASE)
        ]
    summary = {
        "url": url,
        "characters": len(text),
        "terms": {
            t: len(re.findall(t, text, re.IGNORECASE))
            for t in (
                terms or ["ski", "subdivision", "resort", "winter", "snow", "exchange"]
            )
        },
    }
    return summary, list(dict.fromkeys(links))


def pages(sources):
    for label, url, pattern in sources:
        a, b = page(label, url, pattern)
        print(label, a, b[:9], flush=True)
        output = read(D / "pages.json") if (D / "pages.json").exists() else {}
        output[label] = a or "unknown"
        save("pages", output)


def permit():
    u = load("overlay")[first]["permits"]["url"]
    a = js(
        "permit",
        u + "/query",
        {"f": "geojson", "where": "1=1", "outFields": "*", "outSR": 4326},
    )
    shapes = [
        transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
        for f in a.get("features", [])
        if f["geometry"]
    ]
    save(
        "permit",
        {
            k: {
                "sample": len(shapes),
                "nearest_m": min(map(p.distance, shapes), default=None),
                "route_m": min(map(track.distance, shapes), default=None),
            }
            for k, p in sites.items()
        },
    )


def search(tag, q):
    d = js(
        tag,
        "https://www.arcgis.com/sharing/rest/search",
        {"q": q + ' type:"Feature Service"', "num": 30, "f": "json"},
    )
    print(tag, [(x["title"][:70], x["id"]) for x in d.get("results", [])[:9]])


def r10():
    permit()
    pages(
        [
            ("County", "https://www.bakercountyor.gov/", "planning|road|zoning"),
            (
                "Planning",
                "https://www.bakercountyor.gov/Planning/",
                "zone|zoning|subdiv|ordinance|land use|plan",
            ),
            (
                "SOS",
                "https://sos.oregon.gov/business/Pages/find.aspx",
                "business name|registry|search",
            ),
        ]
    )
    search("USFS permits", '"ski area" "permit"')
    search("county zoning", "Baker County Oregon zoning")


def planning():
    pages(
        [
            (
                "planning index",
                "https://www.bakercountyor.gov/planning/planning.html",
                "ordinance|zone|zoning|subdiv|plan|land use|map",
            ),
            (
                "registry index",
                "https://sos.oregon.gov/business/public-Information-data/Pages/active-business-registration-search.aspx",
                "data|search|active",
            ),
        ]
    )
    a = js(
        "active business catalog",
        "https://api.us.socrata.com/api/catalog/v1",
        {"search_context": "data.oregon.gov", "q": "active businesses"},
    )
    print(
        [
            (
                r["resource"]["id"],
                r["resource"]["name"][:70],
                r["resource"]["columns_field_name"][:25],
            )
            for r in a.get("results", [])[:3]
        ]
    )


def registry():
    import snowrecon_eor120 as c

    assert read(D / "comparison.json")["record_class"] == "company_or_llc"
    raw = js(
        "anchor taxlot",
        c.SOURCES["41001"] + "/query",
        {
            "f": "geojson",
            "where": "1=1",
            "geometry": ",".join(map(str, x["endpoint"]["head"])),
            "geometryType": "esriGeometryPoint",
            "inSR": 4326,
            "outFields": "MapTaxlot",
            "returnGeometry": "false",
        },
    )
    ids = [f["properties"]["MapTaxlot"] for f in raw.get("features", [])]
    assert len(ids) == 1
    rows = js(
        "company class",
        c.CUR + "/query",
        {
            "f": "json",
            "where": "GISKEY=" + repr(ids[0]),
            "outFields": "OWNER,ZONE_1",
            "returnGeometry": "false",
        },
    )["features"]
    assert len(rows) == 1
    name = rows[0]["attributes"]["OWNER"]
    zone = rows[0]["attributes"]["ZONE_1"]
    assert zone

    def query(field, value):
        opts = {
            "$select": "business_name,entity_type,entity_of_record_name,not_of_record_entity",
            field: value,
            "$limit": 200,
        }
        return js(
            "active registry", "https://data.oregon.gov/resource/tckn-sxa6.json", opts
        )

    a = query("business_name", name)
    if a == []:
        stub = re.sub(r"[^A-Z0-9 ]", "", name.upper()).split()
        if len(stub) >= 2:
            a = js(
                "registry normalized",
                "https://data.oregon.gov/resource/tckn-sxa6.json",
                {
                    "$select": "business_name,entity_type,entity_of_record_name,not_of_record_entity",
                    "$where": "starts_with(business_name,'" + " ".join(stub[:2]) + "')",
                    "$limit": 200,
                },
            )
    related = query("entity_of_record_name", name)
    result = {}
    for k, values in [("direct", a), ("associated", related)]:
        if type(values) != list or len(values) >= 200:
            result[k] = "unknown"
            continue
        hits = [
            v
            for v in values
            if any(
                c.normalize(v.get(f) or "") == c.normalize(name)
                for f in ["business_name", "entity_of_record_name"]
            )
        ]
        result[k] = {
            "rows": len(hits),
            "ski_terms": sum(
                bool(
                    re.search(
                        r"\bski\b|resort|club|anthony lakes", str(v), re.IGNORECASE
                    )
                )
                for v in hits
            ),
            "development_terms": sum(
                bool(re.search("development", str(v), re.IGNORECASE)) for v in hits
            ),
        }
    save("sos", dict(**result, parent_control="unknown"))


def docs():
    _a, b = page(
        "planning documents",
        "https://www.bakercountyor.gov/planning/planning.html",
        "ordinance|zone|zoning|subdiv|plan|land use|map",
    )
    print([u for u in b if "/planning/" in u and "#" not in u][:25])


def layers():
    for name, q in [
        ("DSL", "Oregon DSL land ownership"),
        ("ORBIC", "Oregon ORBIC conservation lands"),
        ("easement", "Oregon conservation easements"),
        ("county", "Baker County Oregon roads"),
        ("ODOT", "Oregon ODOT snow zones"),
        ("winter", "Wallowa Whitman winter recreation"),
    ]:
        search(name, q)


def catalog():
    for k, i in [
        ("DSL", "f6aa3f9d99bb45e8a5ec86c53a1e8f2d"),
        ("ORBIC", "f8dca3d3771945b2a302515470f0dd3c"),
    ]:
        u = js(
            k + " catalog",
            "https://www.arcgis.com/sharing/rest/content/items/" + i,
            {"f": "json"},
        ).get("url")
        if u:
            meta = js(k + " metadata", u, {"f": "json"})
            print(k, u, [(l["id"], l["name"]) for l in meta.get("layers", [])][:12])


def agency():
    z = "https://www.bakercountyor.gov/planning/zoning/"
    pages(
        [
            ("forest", z + "Chapter_430_primary_forest_zone.pdf", "forest"),
            (
                "special districts",
                z + "Chapter_540_Special_Zoning_Districts.pdf",
                "special",
            ),
            ("development", z + "chapter_230_planned_unit_development.pdf", "unit"),
        ]
    )
    catalog()
    pages(
        [
            (
                "USFS projects",
                "https://www.fs.usda.gov/r06/wallowa-whitman/projects",
                "exchange|project|SOPA",
            ),
            (
                "DSL",
                "https://www.oregon.gov/dsl/lands/pages/default.aspx",
                "maps|inventory",
            ),
            (
                "county roads",
                "https://www.bakercountyor.gov/road/road.html",
                "winter|maintenance|road|snow|map",
            ),
            (
                "ODOT winter",
                "https://www.oregon.gov/odot/Maintenance/Pages/Winter-Maintenance.aspx",
                "snow|winter|map",
            ),
        ]
    )


def measure(geoms):
    g = sh.union_all(geoms)
    return {
        "count": len(geoms),
        "lot_m2": {k: p.intersection(g).area for k, p in parts.items()},
        "route_m": {k: p.intersection(g).length for k, p in lines.items()},
        "nearest_m": None if g.is_empty else sites[first].distance(g),
    }


def title():
    import pyogrio

    path = CACHE / "us/wa-west/OR.zip"
    meta, _, a, _ = pyogrio.raw.read(
        f"/vsizip/{path}/PADUS4_0_StateOR.gdb",
        layer="PADUS4_0Easement_State_OR",
        columns=[],
    )
    project = Transformer.from_crs(meta["crs"], 26911, always_xy=True).transform
    results = {
        "PAD-US 4.0 easements": measure(
            [
                transform(project, sh.make_valid(g))
                for g in sh.from_wkb(a)
                if g is not None
            ]
        )
    }
    ml = "https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/BLM_Natl_MLRS_"
    service = {
        "PLSS": "https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer/2",
        "acquisitions": ml + "Acquisitions/FeatureServer/1",
        "rights": ml + "LUA_ROW/FeatureServer/0",
        "DSL inventory": "https://maps.dsl.state.or.us/arcgis/rest/services/SlisPublic/FeatureServer/0",
        "ORBIC easements": "https://services.arcgis.com/quVN97tn06YNGj9s/arcgis/rest/services/ORBIC_Stewardship/FeatureServer/1",
        "NCED": load("overlay")[first]["NCED"]["url"],
    }
    for tag, url in service.items():
        p = sh.union_all(list(parts.values())).buffer(
            2000 if tag == "DSL inventory" else 50
        )
        data = js(
            tag,
            url + "/query",
            dict(
                **box(p),
                where="1=1",
                f="geojson",
                outSR=4326,
                outFields="FRSTDIVID" if tag == "PLSS" else "*",
                returnGeometry="true",
            ),
            limit=18000000,
        )
        results[tag] = "unknown"
        if (
            "features" in data
            and not data.get("properties", {}).get("exceededTransferLimit")
            and not data.get("exceededTransferLimit")
            and all(f.get("geometry") for f in data["features"])
        ):
            feats = data["features"]
            geos = [
                transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
                for f in feats
            ]
            results[tag] = measure(geos)
            if tag == "PLSS":
                sections = sorted(
                    {
                        f["properties"]["FRSTDIVID"]
                        for f, g in zip(feats, geos)
                        if any(g.intersects(t) for t in parts.values())
                    }
                )
                print(sections)
                results[tag]["sections"] = sections
        save("overlays", results)


def patents():
    sections = read(D / "overlays.json")["PLSS"]
    if not isinstance(sections, dict):
        return
    d = {}
    for s in sorted(set(sections["sections"])):
        params = {
            "meridians": s[2:4],
            "townships": s[4:9],
            "ranges": s[9:14],
            "sections": s[-3:-1],
            "documenttype": "Patent",
            "geostatecodes": "OR",
            "page": 1,
            "pageSize": 25,
        }
        a = js("GLO " + s, "https://glorecords.blm.gov/Api/Patent/Search", params)
        print("GLO fields", list(a)[:6] if isinstance(a, dict) else len(a))
        d[s] = {"search": params, "reservations": "unknown", "documents": "unknown"}
    save("patents", d)


def chain():
    import heapq
    import math
    from collections import defaultdict

    import fiona

    roads = []
    with fiona.open("zip://" + str(CACHE / "us/tl_2025_41001_roads.zip")) as src:
        for f in src:
            r = f.properties
            if r["MTFCC"] not in ("S1100", "S1200", "S1400"):
                continue
            for g in sh.get_parts(transform(xy, sh.geometry.shape(f.geometry))):
                if stop.distance(g) < 30000:
                    roads.append((g, r["LINEARID"], r["MTFCC"]))
    geom, ref, kind = min(roads, key=lambda row: row[0].distance(stop))
    snap = geom.interpolate(geom.project(stop))
    start = snap.coords[0]
    graph = defaultdict(list)
    end = {}
    for g, i, code in roads:
        path = list(g.coords)
        if g is geom:
            j = min(
                range(1, len(path)),
                key=lambda j: sh.LineString(path[j - 1 : j + 1]).distance(snap),
            )
            path.insert(j, start)
        if code != "S1400":
            end.update({pt: i for pt in path})
        for a, b in zip(path, path[1:]):
            graph[a].append((b, i))
            graph[b].append((a, i))
    queue = [(0, start)]
    best = {start: 0}
    prev = {}
    finish = None
    while queue:
        d, a = heapq.heappop(queue)
        if d != best[a]:
            continue
        if a in end:
            finish = a
            break
        for b, i in graph[a]:
            v = d + math.dist(a, b)
            if v < best.get(b, float("inf")):
                best[b] = v
                prev[b] = (a, i)
                heapq.heappush(queue, (v, b))
    path = []
    a = finish
    while a in prev:
        b, i = prev[a]
        path.append((i, b, a))
        a = b
    segments = [
        {
            "kind": "unmapped gap",
            "m": stop.distance(snap),
            "line": [stop.coords[0], start],
        }
    ]
    for i, b, a in reversed(path):
        if segments[-1].get("tiger") != i:
            segments.append({"kind": "S1400", "tiger": i, "line": [b], "m": 0})
        segments[-1]["line"].append(a)
        segments[-1]["m"] += math.dist(a, b)
    for seg in segments:
        seg.update(
            public_right_found=False,
            right="no_record_found",
            jurisdiction="unknown",
            winter="unknown",
            line=[ll(*pt) for pt in seg["line"]],
        )
    print("chain", len(segments), end.get(finish), best.get(finish), ref)
    save(
        "access",
        {
            "source": "TIGER/Line 2025 Baker County",
            "nearest": ref,
            "classification": kind,
            "highway_target": end.get(finish),
            "chain_m": best.get(finish),
            "segments": segments,
        },
    )


def winter():
    chain = read(D / "access.json")
    lines = [transform(xy, sh.LineString(s["line"])) for s in chain["segments"]]
    bounds = sh.union_all(lines).buffer(100)
    base = "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_"
    for tag, path in [
        ("EDW", "RoadBasic_01/MapServer/0"),
        ("MVUM", "MVUM_01/MapServer/1"),
    ]:
        for _ in range(2):
            d = js(
                tag,
                base + path + "/query",
                dict(
                    **box(bounds), f="geojson", where="1=1", outFields="*", outSR=4326
                ),
            )
            if "features" in d or read(D / "http.json")[-1]["status"] != "error":
                break
        for seg, line in zip(chain["segments"], lines):
            seg[tag] = "unknown"
            if "features" in d and not d.get("properties", {}).get(
                "exceededTransferLimit"
            ):
                hits = []
                for f in d["features"]:
                    if not f["geometry"]:
                        continue
                    geom = transform(xy, sh.geometry.shape(f["geometry"]))
                    if line.distance(geom) <= 20:
                        hits.append(
                            {
                                "within20_m": line.intersection(geom.buffer(20)).length,
                                "attributes": {
                                    k: v
                                    for k, v in f["properties"].items()
                                    if k
                                    in [
                                        "JURISDICTION",
                                        "OPER_MAINT_LEVEL",
                                        "PASSENGERVEHICLE_DATESOPEN",
                                        "PASSENGERVEHICLE",
                                        "ID",
                                    ]
                                },
                            }
                        )
                seg[tag] = hits
        save("access", chain)
    u = "https://www.bakercountyor.gov/road/road.html"
    html = BeautifulSoup(get("snow policy", u) or b"", "html.parser")
    text = " ".join(html.stripped_strings)
    print("snow", re.findall(".{0,45}snow.{0,110}", text, re.IGNORECASE)[:10])
    print(
        "maps",
        [
            a["href"]
            for a in html.select("a[href]")
            if re.search(r"pdf|map", a["href"], re.IGNORECASE)
        ][:15],
    )
    search("county road inventory", "orgid:QNL6ESLaMOiSE2DQ roads")
    search("state routes", "Oregon ODOT highway network")
    search("winter service", "Oregon winter maintenance level")
    pages(
        [
            (
                "ODOT",
                "https://www.oregon.gov/odot/maintenance/pages/index.aspx",
                "winter|snow|ice",
            ),
            (
                "OSV",
                "https://www.fs.usda.gov/r06/wallowa-whitman/recreation/winter-sports",
                "snow|winter",
            ),
            (
                "county listing",
                "https://www.landwatch.com/oregon-land-for-sale/baker-county",
                "Sumpter|Bourne",
            ),
            (
                "area listing",
                "https://www.land.com/Baker-County-OR/all-land/",
                "Sumpter|Bourne",
            ),
        ]
    )


def listing():
    import snowrecon_eor120 as c

    tax = js(
        "listing key join",
        c.SOURCES["41001"] + "/query",
        dict(
            **box(sh.union_all(list(parts.values()))),
            where="1=1",
            outSR=4326,
            outFields="MapTaxlot",
            f="geojson",
        ),
        limit=12000000,
    )
    lookup = {}
    for f in tax.get("features", []):
        if not f["geometry"]:
            continue
        p = transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
        for i, g in parts.items():
            if p.intersection(g).area > 0.99 * g.area:
                assert i not in lookup
                lookup[i] = f["properties"]["MapTaxlot"]
    out = {}
    for u in [
        "https://www.fnrhomes.com/FarmandRanchPropertySearch",
        "https://www.rmlscentral.com",
        "https://www.rmls.com/",
        "https://www.oregonranchland.com/",
        "https://www.sumpteroregonrealestate.com/",
        "https://www.landbrokermls.com/property-search/or/baker-county-land-for-sale",
        "https://www.landflip.com/land-for-sale/oregon/baker-county",
        "https://www.landsearch.com/properties/baker-county-or",
        "https://www.landandfarm.com/search/oregon/baker-county-land-for-sale/",
        "https://www.landwatch.com/oregon-land-for-sale/baker-county",
        "https://www.land.com/Baker-County-OR/all-land/",
    ]:
        archived = read(D / "sale.json") if (D / "sale.json").exists() else {}
        if u in archived:
            out[u] = archived[u]
            continue
        b = get("listing", u)
        out[u] = "unknown"
        if not b or set(lookup) != set(parts):
            continue
        text = BeautifulSoup(b, "html.parser").get_text(" ", strip=True)
        if len(text) < 600:
            continue
        out[u] = {
            "checked": len(lookup),
            "characters": len(text),
            "exact_hits": [
                i
                for i, v in lookup.items()
                if re.search(
                    r"(?<![a-zA-Z0-9])" + re.escape(v) + r"(?![a-zA-Z0-9])",
                    text,
                    re.IGNORECASE,
                )
            ],
        }
    save("sale", out)


def avalanche():
    pages(
        [
            ("WAC", "https://www.wallowaavalanchecenter.org/", "forecast|zone|elkhorn"),
            (
                "WAC forecast",
                "https://www.wallowaavalanchecenter.org/forecasts/",
                "forecast|zone|elkhorn",
            ),
        ]
    )
    for tag, url in [
        ("zones", "https://api.avalanche.org/v2/public/products/map-layer"),
        ("WAC zones", "https://api.avalanche.org/v2/public/avalanche-center/WAC"),
    ]:
        a = js(tag, url)
        print(tag, list(a)[:14])
        if "features" in a:
            hits = []
            for f in a["features"]:
                if not f.get("geometry"):
                    continue
                g = transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
                if g.intersects(track):
                    print(list(f["properties"]))
                    hits.append(
                        {
                            "zone": f["properties"].get("name"),
                            "center": f["properties"].get("center_id"),
                            "covers": g.covers(track),
                            "route_m": {
                                k: v.intersection(g).length for k, v in lines.items()
                            },
                        }
                    )
            save("zones", hits)


def gn():
    import csv
    import io
    import zipfile

    blob = get(
        "GNIS Oregon",
        "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_OR_Text.zip",
        limit=18000000,
    )
    if not blob:
        return
    z = zipfile.ZipFile(io.BytesIO(blob))
    rows = csv.DictReader(
        io.TextIOWrapper(z.open("Text/DomesticNames_OR.txt"), "utf-8-sig"),
        delimiter="|",
    )
    options = []
    for row in rows:
        if row["feature_class"] != "Summit" or not row["prim_lon" + "g_dec"]:
            continue
        coords = float(row["prim_long_dec"]), float(row["prim_lat_dec"])
        pt = sh.Point(xy(*coords))
        if sites[first].distance(pt) < 7000:
            options.append(
                {
                    "gnis": row["feature_id"],
                    "summit": row["feature_name"],
                    "coords": coords,
                    "from_footprint_m": sites[first].distance(pt),
                    "from_track_head_m": pt.distance(
                        sh.Point(xy(*x["endpoint"]["head"]))
                    ),
                }
            )
    save("summits", sorted(options, key=lambda v: v["from_track_head_m"]))


def more():
    o = read(D / "overlays.json")
    o["PLSS"]["sections"] = sorted(set(o["PLSS"]["sections"]))
    save("overlays", o)
    patents()
    search("patent maps", "BLM Oregon patents")
    search("exchange", "Wallowa Whitman land exchange")
    search("forest area", "Anthony Lakes ski permit")
    search("road service", "ODOT TransGIS State Highway")
    u = "https://www.bakercountyor.gov/road/road.html"
    page = BeautifulSoup(get("county policy", u) or b"", "html.parser")
    text = " ".join(" ".join(page.stripped_strings).split())
    print(text[text.find("STATISTICS") :][:1950])
    u = "https://www.oregon.gov/odot/maintenance/pages/index.aspx"
    page = BeautifulSoup(get("ODOT winter links", u) or b"", "html.parser")
    print(
        [
            (a.get_text(strip=True), urljoin(u, a["href"]))
            for a in page.select("a[href]")
            if re.search("winter|snow|ice and", a.get_text(), re.IGNORECASE)
        ][:6]
    )


def canopy():
    import math

    from rasterio.features import geometry_mask
    from rasterio.io import MemoryFile

    u = "https://imagery.geoplatform.gov/iipp/rest/services/Vegetation/USFS_EDW_NLCD_TCC_CONUS/ImageServer/exportImage"
    bounds = [round(t) for t in track.buffer(200).bounds]
    w, h = [math.ceil((bounds[j + 2] - bounds[j]) / 30) for j in (0, 1)]
    blob = get(
        "USFS canopy",
        u,
        {
            "bbox": ",".join(map(str, bounds)),
            "bboxSR": 26911,
            "imageSR": 26911,
            "size": f"{w},{h}",
            "format": "tiff",
            "pixelType": "U8",
            "interpolation": "RSP_NearestNeighbor",
            "time": "1719792000000",
            "renderingRule": json.dumps({"rasterFunction": "None"}),
            "f": "image",
        },
    )
    if not blob or blob[:2] not in (b"II", b"MM"):
        return
    with MemoryFile(blob) as mem, mem.open() as ds:
        a = ds.read(1)
        out = {}
        for name, line in lines.items():
            out[name] = []
            for i in range(0, math.ceil(line.length), 100):
                from shapely.ops import substring

                part = substring(line, i, min(i + 100, line.length))
                hits = a[
                    geometry_mask([part.buffer(50)], a.shape, ds.transform, invert=True)
                    & (a <= 100)
                ]
                out[name].append(
                    {
                        "start_m": i,
                        "length_m": part.length,
                        "canopy_pct_mean": float(hits.mean()) if hits.size else None,
                        "samples": int(hits.size),
                        "source_aspect": "unknown",
                        "source_slope": "unknown",
                        "source_entry_drop": "unknown",
                    }
                )
        save("canopy", out)


def state():
    pages(
        [
            (
                "ODOT winter program",
                "https://www.oregon.gov/odot/Maintenance/Pages/Environmental-Programs.aspx",
                "snow|winter|level|service",
            ),
            (
                "county map",
                "https://www.bakercountyor.gov/map/map.html",
                "road|interactive|zone",
            ),
        ]
    )
    for tag, i in [
        ("ODOT network", "8788f0b75af14afeade1b463dc389bbf"),
        ("ODOT signed", "7e1f01cbaadd42ff9e5058dc09ca09eb"),
        ("access", "6cfbf227230745ad977582215d1677a3"),
    ]:
        u = js(
            tag + " catalog",
            "https://www.arcgis.com/sharing/rest/content/items/" + i,
            {"f": "json"},
        ).get("url")
        if u:
            a = js(tag + " layer", u, {"f": "json"})
            print(
                tag,
                u,
                [(l["id"], l["name"]) for l in a.get("layers", [])][:8],
                str([v["name"] for v in a.get("fields", [])])[:160],
            )


def media():
    u = "https://overpass-api.de/api/interpreter"
    d = js(
        "OSM summit",
        u,
        {
            "data": "[out:json][timeout:15];node[natural=peak](around:8000,"
            + ",".join(str(a) for a in reversed(x["endpoint"]["head"]))
            + ");out;"
        },
    )
    peaks = [
        {
            "id": v["id"],
            "coords": [v["lon"], v["lat"]],
            "summit": v["tags"].get("name"),
            "ele": v["tags"].get("ele"),
        }
        for v in d.get("elements", [])
        if v.get("tags", {}).get("name")
    ]
    print(peaks[:8])
    save("osm_peaks", peaks if "elements" in d else "unknown")
    d = js(
        "Commons",
        "https://commons.wikimedia.org/w/api.php",
        {
            "action": "query",
            "generator": "search",
            "gsrsearch": '"Wind Creek Peak" Oregon',
            "gsrnamespace": 6,
            "format": "json",
            "prop": "imageinfo",
            "iiprop": "url",
        },
    )
    print("commons", list(d), len(d.get("query", {}).get("pages", {})))
    for label, u, params in [
        (
            "Peakbagger",
            "https://www.peakbagger.com/search.aspx",
            {"tid": "Wind Creek Peak"},
        ),
        (
            "SummitPost",
            "https://www.summitpost.org/search",
            {"query": "Wind Creek Peak"},
        ),
        (
            "Flickr",
            "https://www.flickr.com/search/",
            {"text": "Wind Creek Peak Oregon", "license": "4,5,6,9,10"},
        ),
        (
            "government",
            "https://www.usgs.gov/search",
            {"keywords": "Wind Creek Peak Oregon"},
        ),
    ]:
        b = get(label, u, params)
        if b:
            html = BeautifulSoup(b, "html.parser")
            print(
                label,
                [
                    (v.get_text(strip=True)[:70], v["href"][:120])
                    for v in html.select("a[href]")
                    if "wind creek" in v.get_text().lower()
                ][:4],
            )


def network():
    base = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer"
    layers = js("TransGIS", base, {"f": "json"}).get("layers", [])
    print(
        [
            (l["id"], l["name"])
            for l in layers
            if re.search(
                "winter|snow|county road|maintenance|jurisdiction|public road",
                l["name"],
                re.IGNORECASE,
            )
        ][:40]
    )
    chain = read(D / "access.json")
    roads = [transform(xy, sh.LineString(s["line"])) for s in chain["segments"]]
    p = sh.union_all(roads)
    for kind, url, fields in [
        ("signed", base + "/166", "HWYNUMB,JRSDCT"),
        (
            "BLM public access",
            "https://services1.arcgis.com/KbxwQRRfWyEYLgp4/arcgis/rest/services/BLM_Natl_PLAD_Poly/FeatureServer/1",
            "*",
        ),
    ]:
        a = js(
            kind,
            url + "/query",
            dict(
                f="geojson",
                where="1=1",
                **box(p.buffer(100)),
                outSR=4326,
                outFields=fields,
            ),
        )
        print(kind, len(a.get("features", [])), a.get("error", {}).get("code"))
        if "features" not in a:
            continue
        rows = [
            (
                transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"]))),
                f["properties"],
            )
            for f in a["features"]
            if f.get("geometry")
        ]
        for seg, line in zip(chain["segments"], roads):
            seg[kind] = min((line.distance(g) for g, attr in rows), default=None)
        if kind == "signed" and rows:
            pt = sh.Point(roads[-1].coords[-1])
            g, attr = min(rows, key=lambda z: z[0].distance(pt))
            chain["signed_target"] = {
                "gap_m": g.distance(pt),
                "route": attr["HWYNUMB"],
                "jurisdiction": attr["JRSDCT"],
            }
            print(chain["signed_target"])
        save("access", chain)
    a = js(
        "Oregon DTM metadata",
        "https://gis.dogami.oregon.gov/arcgis/rest/services/Lidar/DIGITAL_TERRAIN_MODEL_MOSAIC/ImageServer",
        {"f": "json"},
    )
    print(a.get("pixelSizeX"), a.get("spatialReference"))
    d = js(
        "Commons title search",
        "https://commons.wikimedia.org/w/api.php",
        {
            "action": "query",
            "list": "search",
            "srsearch": "Wind Creek Peak Oregon",
            "srnamespace": 6,
            "format": "json",
        },
    )
    print(str(d.get("error", {}))[:160], str(d.get("query", {}).get("searchinfo")))


def public():
    base = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer/164"
    a = js("roads index", base, {"f": "json"})
    print([v["name"] for v in a.get("fields", [])])
    for m in (1000, 4000, 12000):
        v = js(
            "public inventory " + str(m),
            base + "/query",
            dict(
                f="geojson",
                **box(transform(ll, stop.buffer(m)), 4326),
                outFields="*",
                outSR=4326,
                where="1=1",
            ),
        )
        print(v.get("error", {}).get("code"), len(v.get("features", [])))
        if not v.get("features"):
            continue
        features = [
            (transform(xy, sh.geometry.shape(f["geometry"])), f["properties"])
            for f in v["features"]
            if f.get("geometry")
        ]
        g, data = min(features, key=lambda t: t[0].distance(stop))
        print("public nearest", g.distance(stop), [k for k in data])

        if (
            not v.get("properties", {}).get("exceededTransferLimit")
            and g.distance(stop) < m
        ):
            from shapely.ops import nearest_points

            snap = nearest_points(stop, g)[1]
            save(
                "inventory",
                {
                    "radius_m": m,
                    "count": len(features),
                    "nearest_m": g.distance(stop),
                    "gap": [x["endpoint"]["bottom"], ll(snap.x, snap.y)],
                    "mapped_agency": agency_class(data),
                    "public_right_found": False,
                    "finding": "no_record_found",
                    "winter": "unknown",
                },
            )
            break


def agency_class(v):
    fields = " ".join(str(v.get(k) or "") for k in ["ROADOWNER", "ROADMGR"]).lower()
    for term, name in [
        ("wallowa-whitman", "USFS Wallowa-Whitman"),
        ("forest", "USFS"),
        ("baker county", "county"),
        ("odot", "state"),
        ("transportation", "state"),
    ]:
        if term in fields:
            return name
    return "unknown"


def segments():
    a = read(D / "access.json")
    paths = [transform(xy, sh.LineString(v["line"])) for v in a["segments"]]
    u = "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer/164/query"
    area = transform(ll, sh.union_all(paths).buffer(100))
    d = js(
        "chain jurisdiction",
        u,
        dict(
            f="geojson",
            **box(area, 4326),
            outFields="ROADMGR,ROADOWNER",
            outSR=4326,
            where="1=1",
        ),
    )
    if "features" not in d or d.get("properties", {}).get("exceededTransferLimit"):
        return
    records = [
        (transform(xy, sh.geometry.shape(f["geometry"])), agency_class(f["properties"]))
        for f in d["features"]
        if f.get("geometry")
    ]
    for seg, line in zip(a["segments"], paths):
        seg["inventory_within_20m"] = {
            name: line.intersection(
                sh.union_all(
                    [g for g, n in records if n == name and g.distance(line) <= 20]
                ).buffer(20)
            ).length
            for name in sorted({n for g, n in records if line.distance(g) <= 20})
        }
    save("access", a)


def extra():
    for label, query in [
        ("public forest", 'owner:USFSEnterpriseAuthoritative "Motor Vehicle Use Map"'),
        ("exchange maps", 'owner:USFSEnterpriseAuthoritative "Land Exchange"'),
        ("ski permit inventory", 'owner:USFSEnterpriseAuthoritative "ski"'),
        ("wilderness", '"Elkhorn" "avalanche"'),
    ]:
        search(label, query)
    for tag, u in [
        ("OR alternate", "https://gis.dogami.oregon.gov/arcgis/rest/services/Lidar"),
        (
            "3DEP service",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ),
    ]:
        d = js(tag, u, {"f": "json"})
        print(
            tag,
            d.get("error", {}).get("code"),
            [
                a["name"]
                for a in d.get("services", [])
                if "terrain" in a["name"].lower()
            ],
            d.get("pixelSizeX"),
            d.get("capabilities"),
        )


def agency2():
    base = "https://gis.dogami.oregon.gov/arcgis/rest/services/"
    d = js("terrain services", base + "Lidar", {"f": "json"})
    for row in d.get("services", []):
        if "TERRAIN" in row["name"]:
            url = base + row["name"] + "/" + row["type"]
            meta = js("terrain coverage", url, {"f": "json"})
            print(
                url,
                meta.get("error", {}).get("code"),
                meta.get("pixelSizeX"),
                meta.get("capabilities"),
            )
    for q in [
        '"Motor Vehicle Use Map" Forest Service national',
        '"USFS" "National Forest System Roads"',
        '"Over Snow Vehicle" Oregon',
        '"Land Exchange" Oregon Forest Service',
    ]:
        search("alternate " + q, q)


def alternative():
    chain = read(D / "access.json")
    roads = [transform(xy, sh.LineString(v["line"])) for v in chain["segments"]]
    for tag, i in [
        ("forest inventory", "10342a0126564b0fb468b8dcb1b94b3a"),
        ("vehicle designation", "5137012764df4f2abbd66e8077d51f38"),
    ]:
        u = js(
            tag + " source",
            "https://www.arcgis.com/sharing/rest/content/items/" + i,
            {"f": "json"},
        ).get("url")
        print(u)
        if not u or "apps.fs.usda.gov" in u:
            continue
        if u.endswith("FeatureServer"):
            u += "/0"
        a = js(
            tag,
            u + "/query",
            dict(
                f="geojson",
                where="1=1",
                **box(transform(ll, sh.union_all(roads).buffer(60)), 4326),
                outFields="*",
                outSR=4326,
            ),
            limit=14000000,
        )
        if not a.get("features") or a.get("properties", {}).get(
            "exceededTransferLimit"
        ):
            continue
        print(len(a["features"]), list(a["features"][0]["properties"])[:50])
        features = [
            (transform(xy, sh.geometry.shape(f["geometry"])), f["properties"])
            for f in a["features"]
            if f.get("geometry")
        ]
        for s, line in zip(chain["segments"], roads):
            s[tag] = [
                {
                    "within20_m": line.intersection(g.buffer(20)).length,
                    "fields": {
                        k: v
                        for k, v in info.items()
                        if re.fullmatch(
                            "ID|ROUTE_ID|JURISDICTION|OPER_MAINT_LEVEL|PASSENGERVEHICLE(_DATESOPEN)?|SNOWMOBILE(_DATESOPEN)?|ROAD_STATUS|OPENFORUSE|SYSTEM",
                            k,
                            re.IGNORECASE,
                        )
                    },
                }
                for g, info in features
                if g.distance(line) < 20
            ]
        save("access", chain)


REPORT = U / "report-ready/baker-186"


def verdict(checks):
    if any(
        v["club_trigger"] or v["entity_or_contract"] or v["full_mail"]
        for v in checks.values()
    ):
        return "ruled_out: resort or club land"
    if any(
        min(gaps, default=float("inf")) <= 5
        for gaps in read(D / "osm_areas.json").values()
    ):
        return "ruled_out: resort or club land"
    if any(
        v["nearest_m"] is not None and v["nearest_m"] <= 5
        for v in read(D / "permit.json").values()
    ):
        return "ruled_out: resort or club land"
    return "report_ready_with_stated_unknowns"


def publish():
    import snowrecon_dossiers as nav
    from check_snowrecon_story import safe

    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read("data/s2p90/control.json")
    save("control", cal)
    checks = read(D / "comparison.json")
    rows = read(D / "replay.json")
    deck = read("docs/dossiers/us-eor123.json")
    for row in rows:
        label = "OR · " + " + ".join(row["id"].split("-"))
        (match,) = [v for v in deck if v["label"] == label]
        row["plot"] = "D-us-eor123-" + match["id"]
    peak = {
        "stage": "prepared (not yet reported)",
        "status": "unknown",
        "native_max_m": x["max_m"],
        "native_high_cell": "unknown",
        "summit": "unknown",
        "photos": [],
        "reason": "Native summaries give the maximum elevation without its cell. GNIS candidates are measured from the route head only. OSM timed out, Commons was busy, two photo sites denied access and no credited image was verified.",
    }
    save("peak", peak)
    log = read(D / "http.json")
    save(
        "disk",
        {
            "min_free_bytes": min(r["free"] for r in log),
            "bytes_read": sum(r["bytes"] for r in log),
            "native_downloads": 0,
            "cached_summaries": 3,
            "canopy": "USFS canopy read in memory and released",
        },
    )
    report = {
        "base": BASE,
        "date": log[-1]["utc"][:10],
        "outcome": verdict(checks["lots"]),
        "options": rows,
        "peak": peak,
    }
    for k in [
        "neighbors",
        "comparison",
        "sos",
        "permit",
        "access",
        "inventory",
        "overlays",
        "patents",
        "sale",
        "canopy",
        "zones",
        "pages",
        "osm_areas",
        "osm_lifts",
        "osm_runs",
        "http",
    ]:
        report[k] = read(D / (k + ".json"))
    safe(report)
    (REPORT / "evidence.json").write_text(
        json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n"
    )
    nav.install(REPORT / "index.html")
    # The three locations already have registered cards. Reuse their deck.
    page = REPORT / "index.html"
    page.write_text(
        page.read_text().replace(
            'data-report="us-baker-186"', 'data-report="us-eor123"'
        )
    )
