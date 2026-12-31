"""Read-only resort evidence for the Deschutes and Elko comparisons."""

import json
import os
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import requests
import shapely as sh
from pyproj import Transformer
from shapely.ops import transform

W = Path(os.getenv("RULE10_WORK", "/tmp/c41rule"))
OUT = Path("docs/snowrecon_us/rule10-us34")
IDS = {
    "OR": [
        "1610000001011",
        "1710000000100",
        "1710000000101",
        "1710000000103",
        "1710000000104",
    ],
    "NV": ["7070007", "7080091", "7080092", "7080117"],
}
SITES = {"OR": "WEC-41017-1710000000103", "NV": "NV-ELKO-7070007-7080091"}
BASE = "https://services1.arcgis.com/znO8Hz1SuVVohYhZ/arcgis/rest/services/"


def service(name):
    return BASE + name + "/FeatureServer/0"


SOURCES = {
    "OR": service("Taxlots"),
    "NV": "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0",
    "zone": service("Zoning"),
    "destination": service("Zoning_Destination_Resort"),
    "plat": service("Subdivisions"),
}


def guard():
    if shutil.disk_usage(W).free < 5 * 2**30:
        raise RuntimeError("disk guard")


def save(path, v):
    path.write_text(json.dumps(v, separators=(",", ":")) + "\n")


def read(path):
    return json.loads(path.read_bytes())


def osm(state):
    import osmium

    guard()
    name = {"OR": "oregon", "NV": "nevada"}[state]
    file = W / (name + ".osm.pbf")
    data = []
    factory = osmium.geom.WKBFactory()

    class Handler(osmium.SimpleHandler):
        def area(self, a):
            t = a.tags
            kinds = [
                v
                for key, v in [
                    ("landuse", "winter_sports"),
                    ("site", "piste"),
                    ("leisure", "resort"),
                    ("leisure", "golf_course"),
                    ("landuse", "residential"),
                ]
                if t.get(key) == v
            ]
            if "club" in t:
                kinds.append("club")
            if t.get("tourism") == "resort":
                kinds.append("tourism_resort")
            if not kinds:
                return
            if t.get("abandoned") == "yes" or t.get("disused") == "yes":
                return
            try:
                p = sh.make_valid(sh.from_wkb(factory.create_multipolygon(a)))
            except RuntimeError:
                print("invalid area", state, a.orig_id(), kinds, flush=True)
                return
            data.append(
                [
                    kinds,
                    ("way/" if a.from_way() else "relation/") + str(a.orig_id()),
                    sh.geometry.mapping(p),
                ]
            )

    with osmium.io.Reader(str(file)) as f:
        date = f.header().get("osmosis_replication_timestamp")
    Handler().apply_file(str(file), locations=True, idx="flex_mem")
    guard()
    save(W / (state + ".osm"), {"as_of": date, "polygons": data})
    print(state, len(data), flush=True)


def get(url, params):
    guard()
    with requests.get(url, params=params, stream=True, timeout=45) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_content(65536):
            meter = W / "bytes"
            size = int(meter.read_text()) + len(chunk)
            if size > 2**31:
                raise RuntimeError("download limit")
            meter.write_text(str(size))
            body.extend(chunk)
    return bytes(body)


def query(layer, fields, where="1=1", box=None):
    params = {
        "f": "geojson",
        "where": where,
        "outFields": fields,
        "outSR": 4326,
        "returnGeometry": "true",
    }
    if box:
        params.update(
            geometry=",".join(map(str, box)),
            inSR=4326,
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
        )
    d = json.loads(get(SOURCES[layer] + "/query", params))
    if (
        "features" not in d
        or d.get("exceededTransferLimit")
        or d.get("properties", {}).get("exceededTransferLimit")
    ):
        raise ValueError("incomplete " + layer)
    return [
        (f["properties"], sh.make_valid(sh.geometry.shape(f["geometry"])))
        for f in d["features"]
        if f.get("geometry")
    ]


def projected(st, g, inverse=False):
    epsg = {"OR": 32610, "NV": 32611}[st]
    return transform(
        Transformer.from_crs(
            *((epsg, 4326) if inverse else (4326, epsg)), always_xy=True
        ).transform,
        g,
    )


def parcels(st):
    field = "TAXLOT" if st == "OR" else "APN"
    where = (
        field
        + " IN ('"
        + "','".join(IDS[st])
        + "')"
        + (" AND County='Elko'" if st == "NV" else "")
    )
    records = query(st, field, where)
    print(st, len(records), flush=True)
    assert sorted(str(a[field]) for a, g in records) == sorted(IDS[st])
    lots = {str(a[field]): sh.geometry.mapping(g) for a, g in records}
    save(W / (st + ".lots"), lots)
    area = sh.union_all([g for a, g in records])
    print(st, area.bounds, flush=True)
    box = projected(st, projected(st, area).buffer(510), True).bounds
    for layer, fields in [(st, field)] + (
        [("zone", "ZONE"), ("destination", "ZONE"), ("plat", "OBJECTID")]
        if st == "OR"
        else []
    ):
        hits = query(layer, fields, box=box)
        print(layer, len(hits), flush=True)
        save(
            W / (layer + ".hits"),
            [[a[fields], sh.geometry.mapping(g)] for a, g in hits],
        )


def pistes(st):
    import osmium as o

    f = str(W / ("oregon.osm.pbf" if st == "OR" else "nevada.osm.pbf"))
    members = {}
    for rel in o.FileProcessor(f, o.osm.RELATION).with_filter(
        o.filter.TagFilter(("site", "piste"))
    ):
        members[str(rel.id)] = [m.ref for m in rel.members if m.type == "w"]
    ids = {x for v in members.values() for x in v}
    ways = {}
    for way in (
        o.FileProcessor(f, o.osm.NODE | o.osm.WAY)
        .with_locations()
        .with_filter(o.filter.IdFilter(ids))
    ):
        if not way.is_way():
            continue
        coords = [(p.lon, p.lat) for p in way.nodes if p.location.valid()]
        if len(coords) > 1:
            ways[way.id] = sh.LineString(coords)
    save(
        W / (st + ".pistes"),
        {
            i: {
                "member_ways": len(v),
                "mapped": sum(j in ways for j in v),
                "geometry": sh.geometry.mapping(
                    sh.union_all([ways[j] for j in v if j in ways])
                ),
            }
            for i, v in members.items()
        },
    )


DIAL = "https://dial.deschutes.org/results/taxlot?value="
ELKO = "https://elko-search.gsacorp.io/parcel/00"


def classify(raw):
    if not raw.strip():
        return "unresolved"
    if re.search(
        r"\b(HOA|HOME ?OWNERS|COUNTRY CLUB|GOLF CLUB|SKI CLUB|OWNERS ASSOCIATION|PRIVATE CLUB)\b",
        raw,
        re.IGNORECASE,
    ):
        return "club_or_hoa"
    if re.search(
        r"\b(RESORTS?|SKI AREA|SKI CO|SKI LIFTS?|MOUNTAIN CLUB|SKI CORP)\b",
        raw,
        re.IGNORECASE,
    ):
        return "resort_operator"
    return "other"


def money(text):
    s = text.strip().replace(",", "").replace("$", "")
    if re.fullmatch(r"[0-9]+(?:\.00)?", s):
        return int(float(s))
    return None


def record(st, lot):
    from bs4 import BeautifulSoup

    url = (DIAL if st == "OR" else ELKO) + lot
    output = {
        "url": url,
        "owner_class": "unresolved",
        "built_on": None,
        "assessed_value_usd": None,
    }
    try:
        html = get(url, {})
        doc = BeautifulSoup(html, "html.parser")
        if st == "OR":
            if doc.select_one("#uxResults"):
                rows = [tr.select("td") for tr in doc.select("#uxResults tbody tr")]
                matches = [
                    r for r in rows if len(r) > 7 and r[1].get_text(strip=True) == lot
                ]
                if not matches:
                    raise ValueError()
                classes = [classify(r[3].get_text(strip=True)) for r in matches]
                output["owner_class"] = next(
                    c
                    for c in ["resort_operator", "club_or_hoa", "unresolved", "other"]
                    if c in classes
                )
                output["accounts"] = len(matches)
                buildings = []
                values = []
                for r in matches:
                    key = r[2].get_text(strip=True)
                    if (
                        r[7].get_text(strip=True) not in ("Real", "R")
                        or not key.isdigit()
                    ):
                        continue
                    details = BeautifulSoup(
                        get("https://dial.deschutes.org/Real/Index/" + key, {}),
                        "html.parser",
                    )
                    for td in details.select("td.caption"):
                        cell = td.find_next_sibling("td")
                        value = money(cell.get_text(strip=True)) if cell else None
                        if value is None:
                            continue
                        if td.get_text(strip=True).startswith("Structures"):
                            buildings.append(value > 0)
                        elif td.get_text(strip=True).startswith("Assessed Value"):
                            values.append(value)
                if len(buildings) == len(matches):
                    output["built_on"] = any(buildings)
                if len(values) == len(matches):
                    output["account_assessments_usd"] = sorted(values)
                output["status"] = "checked"
                save(W / (lot + ".record"), output)
                return
            h = next(
                p
                for p in doc.select("p.uxReportSectionHeader")
                if p.get_text(strip=True) == "Ownership"
            )
            p = h.find_next_sibling()
            for x in p.select("span,a,strong,img"):
                x.decompose()
            raw = next(p.stripped_strings)
            output["owner_class"] = classify(raw)
            output["public_record_indicator"] = bool(
                re.search(
                    r"\b(UNITED STATES|USA|FOREST SERVICE|USDA|STATE OF OREGON|US FOREST)\b",
                    raw,
                    re.IGNORECASE,
                )
            )
            for td in doc.select("td.caption"):
                if td.get_text(strip=True).startswith(("Structures", "Assessed Value")):
                    cell = td.find_next_sibling("td")
                    if not cell:
                        continue
                    value = money(cell.get_text(strip=True))
                    if value is None:
                        continue
                    if "Structures" in td.get_text():
                        output["built_on"] = value > 0
                    else:
                        output["assessed_value_usd"] = value
        else:
            raw = next(doc.select_one(".ownership div").stripped_strings)
            output["owner_class"] = classify(raw)
            legal = doc.select_one("section.legal")
            output["legal_plat_indicator"] = (
                bool(
                    re.search(
                        r"\b(SUBDIVISION|SUBD|UNIT NO|LOT [0-9]+ BLOCK)\b",
                        legal.get_text(" ", strip=True),
                        re.IGNORECASE,
                    )
                )
                if legal
                else None
            )
            output["assessment_zone_codes"] = []
            for h in doc.select("th"):
                key = h.get_text(strip=True)
                if key == "Zone":
                    index = h.parent.find_all(["th", "td"]).index(h)
                    for tr in h.find_parent("table").select("tbody tr"):
                        values = tr.select("td")
                        if len(values) <= index:
                            continue
                        code = values[index].get_text(strip=True)
                        if re.fullmatch("[A-Z0-9./ -]{1,12}", code.upper()):
                            output["assessment_zone_codes"].append(code.upper())
                    output["assessment_zone_codes"] = sorted(
                        set(output["assessment_zone_codes"])
                    )
                if key in ("Total Building Value", "Net Assessed Value"):
                    header = h.find_previous("thead")
                    years = [v.get_text(strip=True) for v in header.select("th")][1:]
                    if "2026" not in years:
                        continue
                    value = money(
                        h.parent.select("td")[years.index("2026")].get_text(strip=True)
                    )
                    if value is None:
                        continue
                    if key == "Total Building Value":
                        output["built_on"] = value > 0
                    else:
                        output["assessed_value_usd"] = value
        output["status"] = "checked"
    except (
        AttributeError,
        IndexError,
        StopIteration,
        requests.RequestException,
        ValueError,
    ) as exc:
        output["status"] = type(exc).__name__
    save(W / (lot + ".record"), output)
    print(lot, output, flush=True)


BLOCK = "not a lead: resort or club land"
UNKNOWN = "unresolved"
CLEAR = "clear (checks listed)"
STATUS = {
    BLOCK: "operating resort or private club land",
    UNKNOWN: "owner not checked",
    CLEAR: "no resort or club evidence",
}


def strictest(outcomes):
    return max(outcomes, key=[CLEAR, UNKNOWN, BLOCK].index)


def inside(metres):
    return metres <= 5


def built_out(plat, resort_match):
    return bool(plat and resort_match)


PBF = {
    "OR": (
        "oregon",
        "e9ea2ce4df753a86dd3e58ce68c65a406c120e796eb966a48a11f11de5769c27",
    ),
    "NV": (
        "nevada",
        "a6c56308e72a0f3d465e3d457d3783d5385d6e871c4cbd1d583c82e4602c8ffd",
    ),
}


def pbf_url(st):
    name = PBF[st][0]
    return (
        f"https://download.geofabrik.de/north-america/us/{name}/{name}-261229.osm.pbf"
    )


def collect(st):
    import hashlib

    W.mkdir(exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    name, digest = PBF[st]
    file = W / (name + ".osm.pbf")
    if not file.exists():
        data = get(pbf_url(st), {})
        if shutil.disk_usage(W).free - len(data) < 5 * 2**30:
            raise RuntimeError("disk guard")
        file.write_bytes(data)
    if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
        raise ValueError("extract checksum")
    osm(st)
    pistes(st)
    parcels(st)
    for lot in IDS[st]:
        record(st, lot)
    save(W / (st + ".date"), date.today().isoformat())


def evaluate(st):
    west = st == "OR"

    def geom(g):
        return projected(st, sh.geometry.shape(g))

    lots = {i: geom(g) for i, g in read(W / (st + ".lots")).items()}
    if set(lots) != set(IDS[st]):
        raise ValueError("incomplete footprints")
    vicinity = sh.box(
        *sh.union_all(
            [sh.geometry.shape(g) for g in read(W / (st + ".lots")).values()]
        ).bounds
    ).buffer(0.01)

    def hits(layer):
        return [(str(i), geom(g)) for i, g in read(W / (layer + ".hits"))]

    neighbours = hits(st)
    if west:
        zones, dest, plats = map(hits, ["zone", "destination", "plat"])
    source = read(W / (st + ".osm"))
    ski = []
    near = []
    community = None
    for kinds, key, g in source["polygons"]:
        if "winter_sports" in kinds or "piste" in kinds:
            ski.append((key, geom(g)))
        if west and key == "relation/10414837":
            community = geom(g)
        if vicinity.intersects(sh.geometry.shape(g)):
            near.append((kinds, key, geom(g)))
    lines = read(W / (st + ".pistes"))
    if not lines or any(v["mapped"] != v["member_ways"] for v in lines.values()):
        raise ValueError("incomplete piste ways")
    piste = [("relation/" + key, geom(v["geometry"])) for key, v in lines.items()]
    rows = {}
    for lot, p in lots.items():

        def nearest(features, p=p):
            d, key = min((p.distance(g), key) for key, g in features)
            return {"osm_id": key, "distance_m": d}

        boundary = nearest(ski)
        boundary.update(
            inside_or_touching=inside(boundary["distance_m"]),
            mode="osm_only",
            nearest_piste_line=nearest(piste),
        )
        intersections = {key: kinds for kinds, key, g in near if p.intersects(g)}
        adjacent = [g for i, g in neighbours if i != lot and p.distance(g) <= 500]
        small = [g for g in adjacent if g.area < 20000]
        zoning = sorted({i for i, g in zones if p.intersects(g)}) if west else None
        overlay = sum(p.intersects(g) for _, g in dest) if west else None
        plat_count = sum(p.intersects(g) for _, g in plats) if west else None
        if plat_count:
            raise ValueError(
                "review intersecting plat for resort name before publishing"
            )
        r = read(W / (lot + ".record"))
        triggers = []
        if r["owner_class"] in ("club_or_hoa", "resort_operator"):
            triggers.append(r["owner_class"])
        if built_out(plat_count, overlay):
            triggers.append("recorded resort subdivision")
        issues = ["operator affiliation and operating status unverified"]
        issues.append(
            "USFS special-use permit boundaries unavailable (timeout), OSM only"
        )
        # Review flags for the two specific assessments called out in PR 443.
        if lot in {"1710000000101", "1610000001011"}:
            issues.append("high assessed value, review improvements")
        if r["owner_class"] == "unresolved":
            issues.append("assessor record unavailable")
        if boundary["inside_or_touching"] or intersections or overlay:
            issues.append("verify mapped overlap and active use")
        if not west:
            issues.append(
                "www.elkocountynv.net zoning, master plan and subdivision maps unavailable (403)"
            )
        rows[lot] = {
            "outcome": BLOCK if triggers else UNKNOWN if issues else CLEAR,
            "triggers": triggers,
            "unresolved": issues,
            "assessor": r,
            "ski": boundary,
            "community": {
                "osm_intersections": intersections,
                "zone_codes": zoning,
                "destination_resort_hits": overlay,
                "black_butte_ranch_distance_m": p.distance(community) if west else None,
            },
            "subdivision": {
                "plat_hits": plat_count,
                "built_out": built_out(plat_count, overlay) if west else None,
                "within_500m": len(adjacent),
                "adjoining": sum(p.intersects(g) for g in adjacent),
                "under_2ha": len(small),
                "improved_share": None,
            },
        }
    outcome = strictest(r["outcome"] for r in rows.values())
    return {
        "outcome": outcome,
        "land_status": STATUS[outcome],
        "lots": rows,
        "sources": {
            "queried": read(W / (st + ".date")),
            "osm_as_of": source["as_of"],
            "extract": pbf_url(st),
            "sha256": PBF[st][1],
            "layers": {
                k: SOURCES[k]
                for k in ([st, "zone", "destination", "plat"] if west else [st])
            },
        },
    }


def publish():
    guard()
    OUT.mkdir(parents=True, exist_ok=True)
    cards = {SITES[st]: evaluate(st) for st in IDS}
    # Preserve the second-stage checks on a complete refresh.
    from snowrecon_us34_follow import enrich

    cards = enrich(cards)
    (OUT / "cards.js").write_text(
        "export default " + json.dumps(cards, indent=2, allow_nan=False) + ";\n"
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["publish"]:
        publish()
    elif len(sys.argv) == 3 and sys.argv[1] == "collect" and sys.argv[2] in IDS:
        collect(sys.argv[2])
    else:
        sys.exit("collect OR | collect NV | publish")
