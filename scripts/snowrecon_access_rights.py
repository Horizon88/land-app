"""Public map screen, never evidence of an unrecorded right to cross a parcel."""

import json
import math
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import requests
import shapely as sh
import snowrecon_dd_mt as mt
import snowrecon_winter_access as w
from pyproj import Transformer
from shapely.ops import transform

ROOT = w.ROOT
DD = ROOT / "data/snowrecon_us_due_diligence"
DATE = "2026-12-30"
IDREV = "4f27a75c3cb64526ed6d46b7a3152bdcc44b3f64"
BASE = "7dc350f882d5d9fbe03bb8beb4a827240e2d333d"
BEN = "FSE-291-ID-49468D04D3066FF9"
IDS = [BEN, "FSE-359-ID-F3218DECFD50891F", "FSE-359-ID-5670D8949325050E"]
TOP = [
    BEN,
    "FSE-34-MT-26204E9DEC3F3986",
    "FSE-41-MT-8D1F445629539F15",
    "FSE-MonteCristo-UT-17B604A7DF525E36",
    *IDS[1:],
]


def read(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.write_text(json.dumps(x, separators=(",", ":"), allow_nan=False) + "\n")


def pinned(path):
    try:
        return json.loads(
            subprocess.check_output(
                ["git", "show", IDREV + ":" + path], stderr=subprocess.DEVNULL
            )
        )
    except subprocess.CalledProcessError:
        r = requests.get(
            f"https://raw.githubusercontent.com/Horizon88/land-app/{IDREV}/{path}",
            timeout=30,
        )
        r.raise_for_status()
        return r.json()


def proj(z):
    return (
        Transformer.from_crs(4326, z, always_xy=True).transform,
        Transformer.from_crs(z, 4326, always_xy=True).transform,
    )


def idaho(work):
    w.WORK = work
    rows = pinned("docs/snowrecon_us/fs-edge/id-counties.json")["rows"]
    dd = pinned("data/snowrecon_us_benewah_dd.json")["sites"]
    fwd, inv = proj(32611)
    for key in IDS:
        r = next(v for v in rows if v["snowrecon_id"] == key)
        p = transform(fwd, sh.geometry.shape(r["geometry"]))
        box = transform(inv, p.buffer(30000).envelope).bounds
        ben = key == BEN
        src = (next(v for k, v in dd.items() if k not in IDS) if ben else dd[key])[
            "winter"
        ]["reporting" if ben else "county"]
        params = dict(src["query"], geometry=",".join(map(str, box)))
        a = requests.get(src["url"], params=params, timeout=30).json()
        assert not a.get("exceededTransferLimit") and not a.get("properties", {}).get(
            "exceededTransferLimit"
        )
        features = [
            (transform(fwd, sh.geometry.shape(v["geometry"])), v["properties"])
            for v in a["features"]
        ]
        if ben:
            features = [(v, m) for v, m in features if m["Route"] == "SH-3"]
        roads, logs = w.roads(box, fwd)
        source = {
            "name": "ITD reporting" if ben else "Boundary plow",
            "role": "context" if ben else "maintenance",
            "url": src["url"],
            "query": params,
            "hits": len(features),
            "date": DATE,
            "policy": src["policy"],
        }
        match = w.match
        with patch.object(
            w,
            "match",
            lambda r, fs, classes, match=match, ben=ben: match(
                r, fs, w.CLASSES[: 2 if ben else 3]
            ),
        ):
            path = w.approach(roads, p, [v for v, m in features], source, inv)
        print(
            key,
            path["destination"],
            path["length_m"],
            path["boundary_gap_m"],
            [(s["class"], s["source"], round(s["length_m"])) for s in path["segments"]],
            flush=True,
        )
        if path["segments"] and path["segments"][-1]["source"]:
            pt = sh.Point(fwd(*path["segments"][-1]["line"][-1]))
            line, meta = min(features, key=lambda pair: pt.distance(pair[0]))
            source.update(segment=meta, distance_m=pt.distance(line))
        path.update(sources=[source, *logs], road_lot=r["road_lot"])
        save(work / (key + ".path"), path)


ML = "https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/BLM_Natl_MLRS_"
MAPS = {
    "rich": (
        "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Rich/FeatureServer/0",
        "OWN_TYPE",
    ),
    "benewah": (
        "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Benewah_County_Parcels/FeatureServer/0",
        "ClassCd,PropClassD",
    ),
    "fee": (mt.PAD, "Own_Type,Mang_Name"),
    "plss": (
        "https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer/2",
        "FRSTDIVID",
    ),
    "row": (ML + "LUA_ROW/FeatureServer/0", "CSE_NR,BLM_PROD,CSE_DISP"),
    "acq": (ML + "Acquisitions/FeatureServer/1", "CSE_NR,BLM_PROD,CSE_DISP"),
    "gtlf": (
        mt.LAYERS["gtlf_public_motorized_roads"],
        "OBJECTID,PLAN_ACCESS_RSTRCT,PLAN_SEASON_RSTRCT_CODE",
    ),
    "limited": (
        mt.LAYERS["gtlf_limited_public_motorized_roads"],
        "OBJECTID,PLAN_ACCESS_RSTRCT,PLAN_SEASON_RSTRCT_CODE",
    ),
    "usfs": (mt.LAYERS["usfs_roads"], "ID,JURISDICTION,OPER_MAINT_LEVEL"),
    "mvum": (mt.LAYERS["mvum_roads"], "ID,PASSENGERVEHICLE,PASSENGERVEHICLE_DATESOPEN"),
    "missoula": (
        "https://services1.arcgis.com/ERdCHt0sNM6dENSD/arcgis/rest/services/Missoula_County_Roads/FeatureServer/0",
        "FID,jurisdicti,maintenanc,access",
    ),
    "meagher": (
        "https://services8.arcgis.com/fhV7YmN3ZH8F4stQ/arcgis/rest/services/Meagher_County_Roads_October_2025/FeatureServer/0",
        "FID,Access,RoadClass",
    ),
    "utah": (
        "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/UtahRoads/FeatureServer/0",
        "OBJECTID,STATUS,CARTOCODE,ACCESSCODE",
    ),
    "MDT": (w.LAYERS["MDT"][0], "ROUTE_ID,CC_LOS_ID"),
    "UDOT": (
        "https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/sn_gdb/FeatureServer/0",
        "roadname,routepriority,servicestatus",
    ),
    "WSDOT": (w.LAYERS["WSDOT"][0], "OBJECTID,TreatementGoal"),
}


def inputs(work):
    paths = {k: read(work / (k + ".path")) for k in IDS}
    for file in sorted(DD.glob("*.json")):
        if file.name.endswith(".access.json"):
            continue
        d = read(file)
        if not d.get("id") or d.get("lidar") == "no_lidar":
            continue
        winter = d.get("winter", d.get("winter_access", {}))
        path = winter.get("path") or winter
        if (work / (file.stem + ".path")).exists():
            path = read(work / (file.stem + ".path"))
        paths[file.stem] = dict(path, sources=path.get("sources") or winter["sources"])
    return {
        k: paths[k]
        for k in TOP
        + sorted(
            paths.keys() - set(TOP),
            key=lambda k: (len(read(DD / (k + ".json")).get("parcels", [])), k),
        )
    }


def tasklist(work):
    for k, path in inputs(work).items():
        if not path.get("segments"):
            continue
        lines = [sh.LineString(s["line"]) for s in path["segments"]]
        bbox = sh.MultiLineString(lines).buffer(0.0004).bounds
        names = ["row", "acq", "plss", "gtlf", "limited", "usfs", "mvum"]
        if k == BEN:
            names.append("benewah")
        if k == TOP[3]:
            names.append("rich")
        if k == TOP[1]:
            names.append("missoula")
        if k == TOP[2]:
            names.append("meagher")
        if k == TOP[3] or k.startswith(("UT-", "OBW-UT-")):
            names.extend(["utah", "fee"])
        for name in names:
            yield k, name, bbox
        name = path["segments"][-1]["source"]
        if name in MAPS:
            yield k, name, lines[-1].buffer(0.001).bounds


def fetch(job):
    k, name, bbox = job
    url, fields = MAPS[name]
    q = {
        "f": "geojson",
        "geometryType": "esriGeometryEnvelope",
        "geometry": ",".join(map(str, bbox)),
        "inSR": 4326,
        "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "true",
        "outFields": fields,
        "where": w.LAYERS[name][1] if name in ("MDT", "WSDOT") else "1=1",
    }
    if name == "fee":
        q.update(where="Category='Fee'", geometryPrecision=6)
    src = {"url": url + "/query", "query": q, "date": DATE}
    try:
        r = requests.get(src["url"], params=q, timeout=14)
        r.raise_for_status()
        a = r.json()
        if a.get("exceededTransferLimit") or a.get("properties", {}).get(
            "exceededTransferLimit"
        ):
            raise ValueError("partial")
        features = a["features"]
        for v in features:
            v["properties"] = {
                key: val
                for key, val in v["properties"].items()
                if key.lower() in fields.lower().split(",")
            }
        return dict(
            src, count=len(features), bytes=len(r.content), status="checked"
        ), features
    except (requests.RequestException, ValueError, KeyError, TypeError) as ex:
        return dict(
            src,
            status="unknown",
            reason=str(r.status_code)
            if "r" in locals() and r.status_code != 200
            else type(ex).__name__,
        ), []


def pull(work):
    jobs = [j for j in tasklist(work) if not (work / (j[0] + "." + j[1])).exists()]
    with ThreadPoolExecutor(9) as pool:
        for (key, name, _), (src, features) in zip(jobs, pool.map(fetch, jobs)):
            save(work / (key + "." + name), [src, features])
            print(
                key,
                name,
                src.get("count", src.get("reason")),
                src.get("bytes", 0),
                flush=True,
            )


def extra(work):
    w.WORK = work
    for file in [
        "snowrecon_us/panhandle/index.json",
        "snowrecon_us/owner-blocks/west/id/layouts.json",
        "nevada/index.json",
    ]:
        for r in read(ROOT / "docs" / file)["rows"]:
            key = r["snowrecon_id"]
            if key not in inputs(work) or inputs(work)[key].get("segments"):
                continue
            fwd, inv = proj(32611)
            p = transform(fwd, sh.geometry.shape(r["geometry"]))
            bounds = transform(inv, p.buffer(30000).envelope).bounds
            codes = ["32007"] if key.startswith("NV-") else w.county_codes(bounds)
            with patch.object(w, "county_codes", lambda _, codes=codes: codes):
                roads, logs = w.roads(bounds, fwd)
            path = w.approach(roads, p, [], None, inv)
            print(key, path["destination"], path["length_m"], flush=True)
            path.update(sources=logs)
            save(work / (key + ".path"), path)


def fee(key, bounds):
    import snowrecon_dd_west as west

    state = (
        key.split("-")[2 if key.startswith("FSE") else 1]
        if not key.startswith(("MT-", "NV-"))
        else key[:2]
    )
    archive = {
        "ID": "payette/PADUS4_0_State_ID_GDB.zip",
        "NV": "truckee/NV.zip",
        "WA": "wa-west/WA.zip",
        "MT": "mtid-gaps/mt/mt.zip",
    }[state]
    urls = {
        **west.PAD_URLS,
        "MT": west.PAD + "35%2F56%2F75%2F3556758d9b72252542ceda0b5ec6bace2a8ee917",
        "WA": west.PAD + "78%2F8c%2F93%2F788c939ba1250ac2dd74946addb2d4b5c16c1abf",
    }
    layer = "PADUS4_0Fee_State_" + state
    features = []
    with w.fiona.open(
        "/vsizip/" + str(w.a.mt.CACHE / archive) + "/PADUS4_0_State" + state + ".gdb",
        layer=layer,
        include_fields=["Own_Type", "Mang_Name"],
    ) as ds:
        fwd, inv = proj(ds.crs)
        box = transform(fwd, sh.box(*bounds))
        for feat in ds.filter(bbox=box.bounds):
            g = sh.make_valid(sh.geometry.shape(feat.geometry)).intersection(box)
            if g.area:
                features.append(
                    {
                        "geometry": sh.geometry.mapping(transform(inv, g)),
                        "properties": dict(feat.properties),
                    }
                )
    return {
        "url": urls[state],
        "date": DATE,
        "status": "checked",
        "count": len(features),
        "query": {
            "layer": layer,
            "bounds4326": bounds,
            "fields": ["Own_Type", "Mang_Name"],
        },
    }, features


def prepare(work):
    for key, path in inputs(work).items():
        file = work / (key + ".fee")
        if not file.exists():
            bounds = (
                sh.MultiLineString([s["line"] for s in path["segments"]])
                .buffer(0.0004)
                .bounds
            )
            save(file, fee(key, bounds))


def case_type(v):
    t = v["BLM_PROD"].upper()
    return "RAILROAD" not in t and any(
        word in t for word in ["ROAD", "EASEMENT", "HIGHWAY", "RIGHT-OF-WAY"]
    )


def layers(work, key, project):
    sources = {}
    layers = {}
    for file in sorted(work.glob(key + ".*")):
        name = file.suffix[1:]
        if name not in MAPS:
            continue
        src, items = read(file)
        sources[name] = src
        features = []
        for feature in items:
            v = feature["properties"]
            if name in ("row", "acq") and not case_type(v):
                continue
            geom = transform(project, sh.geometry.shape(feature["geometry"]))
            if not geom.is_valid:
                geom = sh.make_valid(geom)
            features.append((geom, v))
        layers[name] = features
    return sources, layers


def ownership(name, meta):
    if name == "fee":
        return ("land", meta["Own_Type"] or "unknown", meta["Mang_Name"] or "unknown")
    if name == "rich" and meta["OWN_TYPE"] == "Private":
        return ("land", "private", "county classification")
    if name == "benewah" and meta["ClassCd"]:
        return (
            "land",
            "exempt" if str(meta["ClassCd"]).startswith("6") else "taxable parcel",
            "county classification",
        )
    if name == "missoula":
        return (
            "road",
            "private" if meta["access"] == "Private" else "county inventory",
            str(meta["jurisdicti"]),
        )
    if name == "meagher":
        return ("road", "county inventory", meta["Access"].strip() or "unknown")
    if name == "utah":
        return ("road", "Utah inventory", meta["ACCESSCODE"] or "unknown")
    if name in ("limited", "gtlf"):
        return ("road", "BLM GTLF", name)
    if name in ("usfs", "mvum"):
        return ("road", name, "unknown")


def split(line, layers):
    # Intersect actual lines, avoiding point contacts and proximity-only rights.
    spans = []
    for name, items in layers.items():
        if name in ("row", "acq", "plss", "MDT", "UDOT", "WSDOT"):
            continue
        for geom, v in items:
            label = ownership(name, v)
            if not label or geom.distance(line) > 12:
                continue
            road = label[0] == "road"
            shape = geom.buffer(12) if road else geom
            for part in sh.get_parts(line.intersection(shape)):
                if part.length < (60 if road else 0.01):
                    continue
                a, b = sorted(
                    line.project(sh.Point(x)) for x in [part.coords[0], part.coords[-1]]
                )
                if b > a:
                    spans.append((a, b, label))
    cuts = sorted({0, line.length, *[x for lo, hi, _ in spans for x in (lo, hi)]})
    groups = []
    for lo, hi in zip(cuts, cuts[1:]):  # noqa: RUF007
        labels = sorted({label for a, b, label in spans if a < (lo + hi) / 2 < b})
        if groups and groups[-1][2] == labels:
            groups[-1][1] = hi
        else:
            groups.append([lo, hi, labels])
    return groups


def weakest(segments):
    return next(
        s
        for s in ("seasonal_closure", "not_plowed", "unknown", "plowed")
        if any(v["winter"] == s for v in segments)
    )


def assess(work, key, path):
    from shapely.ops import substring

    zone = int((path["segments"][0]["line"][0][0] + 180) // 6) + 32601
    xy, _ll = proj(zone)
    sources, maps = layers(work, key, xy)
    segments = []
    cases = {}

    def append(length, **details):
        segments.append(
            dict(
                length_m=length,
                jurisdiction="unknown",
                land_class=[],
                winter="unknown",
                access_status="unknown",
                **details,
            )
        )

    gap = path.get("boundary_gap_m") or 0
    if gap:
        append(
            gap,
            kind="off-network gap",
            mlrs="unknown",
            reason="No alignment across the gap. Obtain a survey and recorded approach rights.",
        )
    for idx, seg in enumerate(path["segments"]):
        line = transform(xy, sh.LineString(seg["line"]))
        if not line.length:
            continue
        for lo, hi, labels in split(line, maps):
            part = substring(line, lo, hi)
            if not part.length:
                continue
            append(
                seg["length_m"] * (hi - lo) / line.length,
                kind=seg["class"],
                path_index=idx,
                start_fraction=lo / line.length,
                end_fraction=hi / line.length,
            )
            v = segments[-1]
            v["land_class"] = [l[1:] for l in labels if l[0] == "land"]
            inventory = [l[1:] for l in labels if l[0] == "road"]
            if inventory:
                v["inventory"] = inventory
                v["jurisdiction"] = inventory[0][0]
            v["sections"] = sorted(
                {m["FRSTDIVID"] for g, m in maps["plss"] if g.intersects(part)}
            )
            refs = set()
            for src in ("row", "acq"):
                for g, m in maps[src]:
                    if not g.intersects(part):
                        continue
                    code = m["CSE_NR"]
                    refs.add(code)
                    cases[code] = {
                        "source": src,
                        "type": m["BLM_PROD"],
                        "disposition": m["CSE_DISP"],
                        "third_party_use": "terms_not_public"
                        if m["CSE_DISP"] == "Authorized"
                        else "not_established",
                    }
            v["mlrs"] = sorted(refs) or (
                "no_case_found"
                if all(sources[n]["status"] == "checked" for n in ("row", "acq"))
                else "unknown"
            )
            if any(cases[c]["disposition"] == "Authorized" for c in refs):
                v["access_status"] = "terms_not_public"
            elif v["jurisdiction"] == "private" or any(
                x[0] == "private" for x in v["land_class"]
            ):
                v["access_status"] = "no_recorded_public_access_found"
            agency = seg["source"]
            if agency in ("MDT", "UDOT", "WSDOT"):
                opts = sorted(
                    maps[agency], key=lambda pair: pair[0].distance(part.centroid)
                )
                if opts and opts[0][0].distance(part.centroid) <= 12:
                    meta = opts[0][1]
                    v.update(
                        jurisdiction="state highway",
                        access_status="public_road",
                        source=agency,
                        route=meta,
                    )
                    if key == TOP[3]:
                        v.update(
                            winter="seasonal_closure",
                            season="Typically November through May or June, weather dependent. Gate status unknown.",
                        )
                    elif agency == "UDOT" and meta.get("roadname") in (
                        "0039PM",
                        "0065PM",
                        "0224PM",
                    ):
                        v["reason"] = (
                            "Priority route only. Confirm location against UDOT seasonal closure gates before crediting winter service."
                        )
                    elif agency != "UDOT" or str(meta.get("routepriority")) in (
                        "1",
                        "2",
                        "3",
                    ):
                        v["winter"] = "plowed"
            if agency in ("ITD reporting", "Boundary plow"):
                src = path["sources"][0]
                v.update(
                    jurisdiction="state highway"
                    if key == BEN
                    else "county plow assignment",
                    source=agency,
                    route=src["segment"],
                )
                if key == BEN:
                    v.update(access_status="public_road", level="unknown")
                else:
                    v.update(winter="plowed")
    total = sum(s["length_m"] for s in segments)
    assert math.isclose(total, path["length_m"] + gap, abs_tol=0.01)
    status = weakest(segments)
    unresolved = [s for s in segments if s["access_status"] != "public_road"]
    verdict = (
        "public_road_all_the_way"
        if not unresolved
        else "depends_on_unverified_row"
        if any(s["access_status"] == "terms_not_public" for s in unresolved)
        else "no_public_access_found"
    )
    if path.get("destination") == "disconnected":
        verdict = "no_public_access_found"
    winter = {
        "date": DATE,
        "status": status,
        "total_m": total,
        "segments": segments,
        "unknown_km": sum(v["length_m"] for v in segments if v["winter"] == "unknown")
        / 1000,
        "unplowed_km": sum(
            v["length_m"] for v in segments if v["winter"] == "not_plowed"
        )
        / 1000,
        "reason": "Unknown service needs the road authority’s plow schedule, signed gate and winter order checks, and any private maintenance agreement. Zero confirmed unplowed distance does not imply plowing.",
        "sources": {
            k: v
            for k, v in sources.items()
            if k in ("MDT", "UDOT", "WSDOT", "mvum", "usfs")
        },
    }
    legal = {
        "date": DATE,
        "status": verdict,
        "cases": cases,
        "sources": {k: v for k, v in sources.items() if k not in winter["sources"]},
        "reason": "MLRS footprints are mapped case areas, not grant alignments. Request BLM case files, exhibits and successor-use terms. Verify county acceptance, USFS easements and permits, and title exceptions. No recorded instruments checked. Unmatched roads and missing fee polygons have unknown jurisdiction.",
    }
    if (work / (key + ".path")).exists():
        winter["path"] = path
    else:
        winter["path_ref"] = (
            "winter"
            if key in TOP
            else (
                "winter_access.path"
                if read(DD / (key + ".json"))["winter_access"].get("path")
                else "winter_access"
            )
        )
    winter["sources"]["route"] = {
        "date": DATE,
        "url": "https://github.com/Horizon88/land-app/blob/"
        + (
            IDREV + "/docs/snowrecon_us/fs-edge/id-counties.json"
            if key in IDS
            else BASE + "/data/snowrecon_us_due_diligence/" + key + ".json"
        ),
        "query": key,
        "status": "checked",
    }
    if "path" in winter:
        for entry in winter["path"]["sources"]:
            entry.setdefault("date", DATE)
    if key in IDS:
        path["sources"][0]["status"] = "checked"
        winter["sources"][path["sources"][0]["name"]] = path["sources"][0]
        winter["path"]["destination"] = (
            "SH-3 reporting segment" if key == BEN else "county plow assignment"
        )
        if key == BEN:
            winter["path"]["sources"][0]["query_filter"] = "Route = SH-3"
    if "UDOT" in sources and key != TOP[3]:
        winter["sources"]["closure"] = {
            "date": DATE,
            "url": "https://connect.udot.utah.gov/current-conditions/seasonal-roads/",
            "query": "seasonal road restrictions",
            "status": "unknown",
            "reason": "HTTP 403. Check current UDOT gates.",
        }
    if key == TOP[3]:
        winter["sources"]["closure"] = next(
            s for s in path["sources"] if "seasonal-roads" in s["url"]
        )
    winter["forest_road"] = {
        "maintenance_level": "unknown",
        "mvum_season": "unknown",
        "easement": "unknown",
        "reason": "Check district motor-use maps, easement records and winter orders. Federal fee mapping alone does not establish road jurisdiction.",
    }
    if path.get("destination") == "disconnected":
        winter["disconnected"] = True
        winter["reason"] = (
            "Reachable stub only. No continuous network path to service. Survey the missing link before using the measured distances."
        )
    legal["segment_ref"] = "winter_road_evidence.segments"
    if key in TOP:
        forest = ["ipnf", "lolo", "helena-lewisclark", "uwcnf", "ipnf", "ipnf"][
            TOP.index(key)
        ]
        winter["sources"]["forest_orders"] = {
            "url": "https://www.fs.usda.gov/"
            + ("r04/" if forest == "uwcnf" else "r01/")
            + forest
            + "/alerts",
            "date": DATE,
            "query": "winter road closures",
            "status": "unknown",
            "reason": "HTTP 403",
        }
    if key == BEN:
        legal["sources"]["county_search"] = {
            "url": w.SEARCH,
            "query": 'title:"Roads" AND "Benewah County" AND type:"Feature Service"',
            "date": DATE,
            "status": "unknown",
            "reason": "No official county road acceptance inventory identified. Request district road log and plow limits.",
        }
        winter["sources"]["itd"] = {
            "url": "https://itd.idaho.gov/winter-driving/",
            "date": DATE,
            "query": "SH-3 plow level",
            "status": "unknown",
            "reason": "Statewide operations only. Obtain ITD District 1 route log.",
        }
        winter["sources"]["closure"] = {
            "url": "https://511.idaho.gov/",
            "date": DATE,
            "query": "SH-3 winter closure",
            "status": "unknown",
            "reason": "No route-specific restriction available in static response. Verify live restrictions with Idaho 511.",
        }
    return {"winter_road_evidence": winter, "legal_access": legal}


INDEX = ROOT / "docs/snowrecon_us/access-rights.json"


def card(key, record):
    wtr = record["winter_road_evidence"]
    legal = record["legal_access"]
    text = "through access unverified"
    if key == BEN:
        reciprocal = next(
            code
            for code, v in legal["cases"].items()
            if v["type"] == "RIGHT-OF-WAY ROAD RECIPROCAL"
            and v["disposition"] == "Authorized"
        )
        text = f"BLM reciprocal ROW {reciprocal}, request grant terms"
    elif legal["status"] == "depends_on_unverified_row":
        text = "verify mapped grant terms"
    elif legal["status"] == "public_road_all_the_way":
        text = "public road throughout"
    labels = {TOP[3]: "SR-39 seasonal closure", BEN: "SH-3 plowing unknown"}
    classes = sorted(
        {
            s["framework"]["jurisdiction"]
            for s in wtr["segments"]
            if s.get("framework", {}).get("confidence") == "high"
        }
    )
    route = wtr["segments"][-1].get("route", {})
    note = labels.get(key, "")
    if "snow_plow" in route:
        note = "county plow area " + route["snow_plow"]
    if "CC_LOS_ID" in route:
        note = f"MDT {route['ROUTE_ID']} level {route['CC_LOS_ID']}"
    if wtr.get("path", {}).get("destination") == "highway":
        note = "highway only, service unverified"
    if wtr.get("disconnected"):
        note = "disconnected road network"
    return (
        f"Legal access: {text} · Winter: "
        + (note + ", " if note else "")
        + f"{wtr['unknown_km']:.2f} km unknown"
        + (" · Road inventory: " + ", ".join(classes) if classes else "")
        + (" · Unsent records draft" if "county_review" in wtr["sources"] else "")
    )


def filename(key):
    return DD / (key + (".access.json" if key in IDS else ".json"))


def publish(work):
    records = {key: assess(work, key, path) for key, path in inputs(work).items()}
    lines = {}
    for key, record in records.items():
        p = filename(key)
        before = {} if key in IDS else read(p)
        lines[key] = card(key, record)
        out = {**before, **record}
        if key not in IDS and p.read_text().startswith("{\n"):
            p.write_text(
                json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            )
        else:
            p.write_text(
                json.dumps(
                    out, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                )
                + "\n"
            )
    save(INDEX, lines)


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if ROOT in work.parents or work == ROOT:
        raise ValueError("Use external scratch")
    work.mkdir(exist_ok=True, parents=True)

    def guard():
        used = sum(v.stat().st_size for v in work.glob("*") if v.is_file())
        free = shutil.disk_usage(work).free
        print("scratch", used, "free", free, flush=True)
        if used >= 300 * 2**20 or free < 5 * 2**30:
            raise RuntimeError("Disk guard")

    for stage in (idaho, extra, pull, prepare, publish):
        guard()
        stage(work)
    guard()
