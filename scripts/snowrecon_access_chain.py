"""Public classification overlays along the recorded #403 approaches."""

import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import shapely as sh
import snowrecon_county_roads as c
from shapely.ops import transform

a = c.a
OUT = c.DOC / "access-chain"
BASE = [
    "ASM-MT-BC680900DA48F490",
    "CW-MT-06090614101010000",
    "CW-MT-49025807301010000",
    "FSE-34-MT-26204E9DEC3F3986",
    "MT-1390A200499FB8C7",
    "MT-24AF4791F228FF97",
    "MT-5DEFCBD7E0C6194D",
    "MT-924D30CBB728E855",
    "MT-4F0A2806DDCABB41",
    "W2-MT-06025623101010000",
    "FSE-359-ID-F3218DECFD50891F",
    "NW-ID-RP57N03W011502A-RP57N03W017200A-RP57N03W020301A",
    "NW-ID-RP57N03W030001A",
    "OBW-ID-57F3A293C906B987",
]
BLOCKS = {
    "BW-2E5C626F30582104": (
        "MT-1390A200499FB8C7",
        ["43159405101010000", "43169532101010000", "43169533101010000"],
    ),
    "BW-B64E0BEE082D5CC7": (
        "MT-24AF4791F228FF97",
        ["43169520101010000", "43169521302010000"],
    ),
    "BW-991387E8D1C5022B": (
        "MT-5DEFCBD7E0C6194D",
        ["43169529101010000", "43169532101010000"],
    ),
    "BW-6701B576D5FCD4C6": (
        "MT-924D30CBB728E855",
        ["43169532101010000", "43169533101010000"],
    ),
}
MAPS = {
    "MT": (
        "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0",
        "PARCELID,PropType",
    ),
    "Boundary": (
        "https://server.boundarycountyid.org/arcgis/rest/services/BC_Pub_LandRecords/FeatureServer/32",
        "parcel_id",
    ),
    "Shoshone": (
        "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Shoshone_County_Parcels/FeatureServer/0",
        "PV_ID",
    ),
    "Bonner": (
        "https://cloudgis.bonnercountyid.gov/server/rest/services/Map_Services/Cadastral_Public/MapServer/0",
        "pin",
    ),
    "SMA": (
        "https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_SMA_Cached_with_PriUnk/MapServer/1",
        "ADMIN_AGENCY_CODE",
    ),
    "IDL": (
        "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/Idaho_Surface_Management_Agency/FeatureServer/6",
        "MGMT_AGNCY",
    ),
    "IDLline": (
        "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/Land_Use_Activities/FeatureServer/11",
        "OBJECTID",
    ),
    "IDLpoly": (
        "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/Land_Use_Activities/FeatureServer/16",
        "OBJECTID",
    ),
}
MAPS["trust"] = (
    "https://gis.dnrc.mt.gov/arcgis/rest/services/TLMD/TLMS/MapServer/0",
    "OBJECTID",
)
MAPS["MLRS"] = (a.MAPS["row"][0], "CSE_NR,BLM_PROD,CSE_DISP")


def routes():
    return BASE + [
        "MB-" + "-".join(lots)
        for site, lots in BLOCKS.values()
        if c.filename("MB-" + "-".join(lots)).exists()
    ]


def context(k):
    d = c.read(c.filename(k))
    w = d["winter_road_evidence"]
    path = (
        w.get("path")
        or d.get("winter")
        or d["winter_access"].get("path")
        or d["winter_access"]
    )
    lines = [sh.LineString(s["line"]) for s in path["segments"]]
    county = w["county_sources"][0]
    return w, path, lines, county


def query(job):
    work, k, name, lines = job
    p = work / (k + "." + name)
    if p.exists() and c.read(p)[0]["status"] == "checked":
        return
    url, fields = MAPS[name]
    src = {
        "url": url + "/query",
        "fields": fields,
        "date": c.DATE,
        "status": "checked",
        "requests": 0,
    }
    features = []

    def get(part):
        c.guard()
        q = {
            "f": "geojson",
            "outFields": fields,
            "returnGeometry": "true",
            "where": "1=1",
            "inSR": 4326,
            "outSR": 4326,
            "geometryType": "esriGeometryPolyline",
            "geometry": json.dumps({"paths": [part]}, separators=(",", ":")),
            "spatialRel": "esriSpatialRelIntersects",
        }
        if name.startswith("IDL") or name == "trust":
            q.update(
                geometryType="esriGeometryEnvelope", geometry=",".join(map(str, part))
            )
        for attempt in range(3):
            try:
                src["requests"] += 1
                r = requests.get(src["url"], params=q, timeout=23)
                r.raise_for_status()
                d = r.json()
                if d.get("exceededTransferLimit") or d.get("properties", {}).get(
                    "exceededTransferLimit"
                ):
                    raise ValueError("partial")
                for v in d["features"]:
                    if not v["geometry"]:
                        raise ValueError("missing geometry")
                    features.append(
                        {
                            "geometry": v["geometry"],
                            "properties": {
                                field: v["properties"].get(field)
                                for field in fields.split(",")
                            },
                        }
                    )
                return
            except (requests.RequestException, KeyError, ValueError, TypeError) as e:
                if attempt == 2:
                    src.update(status="unknown", error=type(e).__name__)
                else:
                    time.sleep(2**attempt)

    if name.startswith("IDL") or name == "trust":
        get(sh.union_all(lines).buffer(0.00005).bounds)
        lines = []
    for line in lines:
        coords = [[round(x, 7), round(y, 7)] for x, y in line.coords]
        for i in range(0, len(coords) - 1, 42):
            get(coords[i : i + 43])
    unique = {json.dumps(v, sort_keys=True): v for v in features}
    src.update(count=len(unique))
    c.save(p, [src, list(unique.values())])
    print(name, k, src["status"], len(unique), flush=True)


def fetch(work):
    tasks = []
    for k in routes():
        _w, _path, lines, county = context(k)
        for name in (
            ["MT", "trust"]
            if c.COUNTIES[county] == "MT"
            else [county, "IDL", "IDLline", "IDLpoly"]
            + (["MT", "trust"] if county == "Shoshone" else [])
        ) + ["MLRS"]:
            tasks.append((work, k, name, lines))
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(query, tasks))


def surface(work):
    url, field = MAPS["SMA"]
    jobs = {}
    for k in routes():
        lines = context(k)[2]
        jobs[k] = sh.union_all(lines)
    ids = defaultdict(list)

    def select(k):
        c.guard()
        q = {
            "f": "json",
            "geometry": ",".join(map(str, jobs[k].bounds)),
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "returnGeometry": "false",
            "outFields": "OBJECTID," + field,
            "where": "1=1",
            "spatialRel": "esriSpatialRelIntersects",
        }
        d = requests.get(url + "/query", params=q, timeout=25).json()
        assert not d.get("exceededTransferLimit")
        for feat in d["features"]:
            ids[feat["attributes"]["OBJECTID"]].append(k)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(select, jobs))
    print(sorted(ids), flush=True)
    results = defaultdict(list)
    for i in sorted(ids):
        c.guard()
        p = work / ("feature" + str(i))
        if not p.exists():
            q = {
                "f": "geojson",
                "objectIds": i,
                "returnGeometry": "true",
                "outFields": field,
                "outSR": 4326,
            }
            for attempt in range(3):
                try:
                    d = requests.get(url + "/query", params=q, timeout=60)
                    d.raise_for_status()
                    (feature,) = d.json()["features"]
                    geom = sh.from_geojson(json.dumps(feature["geometry"]))
                    props = {field: feature["properties"][field]}
                    pieces = {}
                    for k in ids[i]:
                        part = sh.clip_by_rect(geom, *jobs[k].buffer(0.0001).bounds)
                        if not part.is_empty:
                            pieces[k] = {
                                "properties": props,
                                "geometry": json.loads(sh.to_geojson(part)),
                            }
                    c.save(p, pieces)
                    break
                except (ValueError, KeyError, requests.RequestException):
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
        for k, v in c.read(p).items():
            results[k].append(v)
        print(i, flush=True)
    for k in jobs:
        c.save(
            work / (k + ".SMA"),
            [
                {
                    "status": "checked",
                    "date": c.DATE,
                    "url": url + "/query",
                    "fields": field,
                    "objects": sorted(i for i in ids if k in ids[i]),
                },
                results[k],
            ],
        )


def pad(work):
    from functools import lru_cache

    c.index = lru_cache(1)(c.index)
    for k in routes():
        c.guard()
        _w, _p, ll, county = context(k)
        g = sh.union_all(ll)
        states = [c.COUNTIES[county]] + (["MT"] if county == "Shoshone" else [])
        for st in states:
            src, fs = c.fee(st, g.buffer(0.0002).bounds)
            fs = [v for v in fs if g.intersects(sh.geometry.shape(v["geometry"]))]
            c.save(work / (k + (".PADMT" if st != states[0] else ".PAD")), [src, fs])


def rights(refs, checked=True):
    # Records indexed to a footprint are leads only. A mapped roadway never grants rights.
    return "not_queryable" if refs or not checked else "no_record_found"


def label(name, m):
    if name in ("MT", "Boundary", "Shoshone", "Bonner"):
        pid = m[MAPS[name][1].split(",")[0]]
        if pid is None or not str(pid).strip():
            return None
        value = str(pid).strip()
        if not re.fullmatch(r"(?=.*[0-9])[A-Z0-9]{6,24}", value):
            raise ValueError("Unexpected cadastral identifier")
        return value
    if name == "MLRS":
        if a.case_type(m) and m["CSE_DISP"] == "Authorized":
            if not re.fullmatch(r"[A-Z]{4}[0-9]+", m["CSE_NR"]):
                raise ValueError("Unexpected case identifier")
            return m["CSE_NR"]
        return None
    if name.startswith("PAD"):
        return {"USFS": "USFS", "BLM": "BLM", "SFW": "state"}.get(
            m["Mang_Name"], "state" if m["Own_Type"] == "STAT" else "unknown"
        )
    if name == "trust":
        return "state trust"
    if name.startswith("IDL") and name != "IDL":
        return str(int(m["OBJECTID"]))
    code = m["ADMIN_AGENCY_CODE" if name == "SMA" else "MGMT_AGNCY"]
    return {
        "STATEOTH": "state",
        "STATEFG": "state",
        "STATE": "state",
        "ST": "state",
        "PVT": "private",
        "PRIVATE": "private",
        "USFS": "USFS",
        "BLM": "BLM",
    }.get(code, "unknown")


def classify(active, checked):
    by = defaultdict(set)
    for name, value in active:
        by[name].add(value)
    parcels = sorted(
        {v for n in ("MT", "Bonner", "Boundary", "Shoshone") for v in by[n]}
    )
    classes = {v for n in ("PAD", "PADMT", "SMA", "IDL", "trust") for v in by[n]} - {
        "unknown"
    }
    if "state trust" in classes:
        classes.discard("state")
    if len(classes) != 1 or len(parcels) > 1:
        kind = "unknown"
    else:
        kind = next(iter(classes))
    if kind == "private" and by["DNRCclass"] & {"Exempt Property", "unclassified"}:
        kind = "unknown"
    if not parcels:
        kind = "unknown"
    refs = sorted(n + ":" + v for n in ("MLRS", "IDLline", "IDLpoly") for v in by[n])
    return {
        "counties": sorted(by["county"]),
        "parcels": parcels,
        "land": kind,
        "sources": sorted(
            n + ":" + v
            for n, v in active
            if n not in ("county", "MLRS", "IDLline", "IDLpoly")
        ),
        "records": refs,
        "rights": rights(refs, checked),
        "reason": (
            "parcel gap"
            if not parcels
            else "overlapping parcels"
            if len(parcels) > 1
            else "conflicting classes"
            if len(classes) > 1
            else "class unavailable"
            if not classes
            else "unverified cadastral class"
            if kind == "unknown"
            else None
        ),
    }


def chain(work, k, counties):
    w, path, ll, county = context(k)
    fwd, _ = a.proj(int((ll[0].coords[0][0] + 180) // 6) + 32601)
    layers = []
    sources = {}
    for name in [*MAPS, "PAD", "PADMT"]:
        p = work / (k + "." + name)
        if not p.exists():
            continue
        src, features = c.read(p)
        assert src["status"] == "checked", (k, name)
        sources[name] = src
        if name == "MLRS":
            src["cases"] = {
                v["properties"]["CSE_NR"]: v["properties"]["BLM_PROD"]
                for v in features
                if label(name, v["properties"])
            }
        for v in features:
            val = label(name, v["properties"])
            if val is None:
                continue
            g = sh.make_valid(sh.geometry.shape(v["geometry"]))
            layers.append((name, val, g))
            if name == "MT":
                code = v["properties"].get("PropType")
                layers.append(
                    (
                        "DNRCclass",
                        code
                        if code
                        in (
                            "Improved Property",
                            "Vacant Land",
                            "Exempt Property",
                            "Gravel Pit",
                        )
                        else "unclassified",
                        g,
                    )
                )
    assert {"MLRS", "PAD", "SMA"} <= sources.keys()
    layers.extend(
        ("county", n, g) for n, g in counties if any(g.intersects(l) for l in ll)
    )
    crosses = []
    for raw, seg in reversed(list(zip(ll, path["segments"]))):
        line = transform(fwd, sh.reverse(raw))
        assert line.is_simple
        units = seg["length_m"] / line.length
        spans = []
        for name, val, g in layers:
            if not g.intersects(raw):
                continue
            poly = transform(fwd, sh.clip_by_rect(g, *raw.buffer(0.002).bounds))
            for piece in sh.get_parts(sh.intersection(line, sh.make_valid(poly))):
                if piece.is_empty:
                    continue
                if piece.geom_type == "Point" and name == "IDLline":
                    # Preserve point intersections with mapped easement lines for record searches.
                    at = line.project(piece)
                    spans.append((at, at, name, val))
                elif piece.geom_type == "LineString":
                    lo, hi = sorted(
                        line.project(sh.Point(x))
                        for x in (piece.coords[0], piece.coords[-1])
                    )
                    if hi > lo:
                        spans.append((lo, hi, name, val))
        cuts = sorted(
            {
                0,
                line.length,
                *[x for lo, hi, _, _ in spans if hi > lo for x in (lo, hi)],
            }
        )
        for start, end in zip(cuts, cuts[1:]):  # noqa: RUF007
            active = {
                (n, v)
                for lo, hi, n, v in spans
                if lo <= (start + end) / 2 <= hi or (lo == hi and start <= lo <= end)
            }
            row = classify(active, sources["MLRS"]["status"] == "checked")
            length = (end - start) * units
            if crosses and crosses[-1][0] == row:
                crosses[-1][1] += length
            else:
                crosses.append([row, length])
    gap = path.get("boundary_gap_m") or 0
    if gap:
        row = classify([], False)
        row.update(counties=[county], reason="unmapped boundary gap")
        crosses.append([row, gap])
    assert abs(sum(x[1] for x in crosses) - w["total_m"]) < 0.01
    return {
        "route": k,
        "total_m": w["total_m"],
        "sources": sources,
        "crossings": [dict(r, length_m=n) for r, n in crosses],
    }


def build(work):
    import fiona

    with fiona.open(
        "zip://" + str(Path.home() / ".cache/snowrecon/us/tl_2025_us_county.zip")
    ) as ds:
        counties = [
            (x["properties"]["NAME"], sh.geometry.shape(x["geometry"]))
            for x in ds.filter(bbox=(-117, 45, -110, 49))
        ]
    for k in routes():
        r = chain(work, k, counties)
        c.save(work / (k + ".chain"), r)
        print(
            k,
            len(r["crossings"]),
            Counter(s["land"] for s in r["crossings"]),
            flush=True,
        )


def summary(chain, lots):
    rows = chain["crossings"]
    private = set()
    private_m = unknown_m = onsite_m = 0
    for r in rows:
        r["on_site"] = bool(r["parcels"]) and set(r["parcels"]) <= set(lots)
        if r["on_site"]:
            onsite_m += r["length_m"]
        elif r["land"] == "private":
            private.update(r["parcels"])
            private_m += r["length_m"]
        elif r["land"] == "unknown":
            unknown_m += r["length_m"]
        r["tried"] = (
            ["MLRS", "USFS", "county"]
            + (["DNRC"] if "MT" in chain["sources"] else [])
            + (["IDLline", "IDLpoly"] if "IDL" in chain["sources"] else [])
        )
    chain.update(
        lots=lots,
        private_crossing_count=len(private),
        private_m=private_m,
        unknown_m=unknown_m,
        on_site_m=onsite_m,
        access_class="unknown"
        if unknown_m
        else "private_crossings"
        if private
        else "public_chain",
    )


def text(r):
    return f"{r['private_crossing_count']} other private lots · {r['private_m']:,.1f} m private · {r['unknown_m']:,.1f} m unclassified"


def packets(records):
    from snowrecon_access_resolve import HEADER

    grouped = defaultdict(dict)
    for row in records.values():
        counties = {n for v in row["crossings"] for n in v["counties"]}
        for n in counties:
            grouped[n][row["route"]] = row
    marker = "\n### Crossing review"
    for county, rows in grouped.items():
        p = c.DRAFT / (county.lower() + "_roads.md")
        if p.exists():
            body = p.read_text().split(marker)[0]
        else:
            body = (
                HEADER
                + f"To the {county} County road department and public records office, MT\n"
            )
        body += (
            marker
            + """ · unsent

Please return the road establishment, petition, dedication and abandonment records, recorded public easements, access restrictions, and the last plowed point for the intervals below. Confirm any gate, priority, winter closure and reopening dates. Omit personal information. Please quote fees before processing.

Metres run from the outer road endpoint toward the site. Check all listed road segments in your county. Intervals may share a county boundary. Mapped land classifications and case references do not establish rights.
"""
        )
        for k, r in sorted(rows.items()):
            ids = [key for key, x in records.items() if x["route"] == k]
            _w, _path, lines, _ = context(k)
            body += f"\n#### {' / '.join(ids)}\n\nApproach {k}. Outer endpoint {lines[-1].coords[-1]}, site end of road {lines[0].coords[0]} (longitude, latitude).\n\n"
            body += "| From m | To m | Parcel or gap | Class | Record leads |\n|---:|---:|---|---|---|\n"
            pos = 0
            for v in r["crossings"]:
                end = pos + v["length_m"]
                if county in v["counties"]:
                    body += f"| {pos:.4f} | {end:.4f} | {', '.join(v['parcels']) or v['reason']} | {v['land']} | {', '.join(v['records']) or 'verify'} |\n"
                pos = end
        p.write_text(body)


def publish(work):
    OUT.mkdir(exist_ok=True)
    # Use the published parcel lists, including the access-only Idaho record.
    lots = {}
    for k in BASE:
        d = c.read(c.filename(k))
        if k == "FSE-359-ID-F3218DECFD50891F":
            rows = c.read(c.DOC / "fs-edge/id-counties.json")["rows"]
            parcels = next(x["lots"] for x in rows if x["snowrecon_id"] == k)
        else:
            parcels = d.get("parcels") or d["lots"]
        lots[k] = [lot.split(":")[-1] for lot in parcels]
    status = {
        row[0]: row[1]
        for line in (c.DOC / "land-screen.js").read_text().splitlines()
        if line.strip().startswith('["')
        for row in [json.loads(line.strip().rstrip(","))]
    }
    records = {}
    cards = {}
    for key in [*BASE, *BLOCKS]:
        route = key
        parcels = lots.get(key)
        if key in BLOCKS:
            parent, parcels = BLOCKS[key]
            route = "MB-" + "-".join(parcels)
            if route not in routes():
                route = parent
        chain = c.read(work / (route + ".chain"))
        chain["rights_sources"] = "sources.json"
        chain["resort_screen"] = status.get(key, "pending (owned elsewhere)")
        summary(chain, parcels)
        records[key] = chain
        c.save(OUT / (key + ".json"), {"access_chain": chain})
        if key in BASE:
            cards[key] = [{"id": key, "line": text(chain)}]
        else:
            cards[parent].append({"id": key, "line": "Alternative · " + text(chain)})
    packets(records)
    c.save(OUT / "cards.json", cards)
    for key, r in records.items():
        print(key, r["access_class"], text(r), r["resort_screen"])


if __name__ == "__main__":
    work = Path(sys.argv[2])
    work.mkdir(exist_ok=True)
    {
        "pad": pad,
        "fetch": fetch,
        "surface": surface,
        "build": build,
        "publish": publish,
    }[sys.argv[1]](work)
