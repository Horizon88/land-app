"""County road evidence for the scoped #395 sites. Offline publication from GET-only queries."""

import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import shapely as sh
import snowrecon_access_rights as a
from shapely.ops import transform
from snowrecon_access_rights import DATE, DD, ROOT, read, save, w

REV = "d475eb9c979cf1d6f9244c597c3d27ae21c8a890"
BASE = "375f6dcd2a08198fce94b4ff2e6c9e57c7774da6"
STATES = {
    "MT": "Missoula Meagher Broadwater Gallatin Park",
    "ID": "Bonner Boundary Shoshone Benewah",
    "NV": "Elko",
    "UT": "Rich Cache Morgan",
}
COUNTIES = {c: state for state, names in STATES.items() for c in names.split()}
DOC = ROOT / "docs/snowrecon_us"
DRAFT = ROOT / "docs/snowrecon_records_requests"


def pinned(ref, path):
    return json.loads(subprocess.check_output(["git", "show", ref + ":" + str(path)]))


def targets():
    claims = read(ROOT / "data/snowrecon_us_lidar_claims.json")
    assert claims
    sites = pinned(REV, "data/snowrecon_us_lead_verdicts.json")["sites"]
    return {
        x["id"]: x
        for x in sites
        if set(x["open_items"]) & {"access", "winter"}
        and all(COUNTIES.get(c) == x["state"] for c in x["county"].split(" / "))
    }


def guard():
    if shutil.disk_usage(ROOT).free < 5 * 2**30:
        raise RuntimeError("Disk guard")


def shapes():
    sources = [
        "owner-blocks/west/id/lidar-north",
        "lidar-blocks-wywaut",
        "lidar-id-south-nv",
        "owner-blocks/layouts",
        "owner-windows/layouts",
        "fs-edge/mt",
        "r2-shadow/nv",
    ] + ["owner-blocks/west/" + st + "/layouts" for st in ["id", "nv", "ut"]]
    return {
        r["snowrecon_id"]: r
        for src in sources
        for r in read(DOC / (src + ".json"))["rows"]
    }


def missing():
    return (
        targets().keys() - pinned(BASE, "docs/snowrecon_us/access-rights.json").keys()
    )


def setup(work):
    import fiona

    w.WORK = work
    with fiona.open(
        "zip://" + str(w.a.mt.CACHE / "tl_2025_us_county.zip"),
        include_fields=["GEOID", "STATEFP"],
    ) as src:
        w.counties().update(
            {
                f.properties["GEOID"]: sh.geometry.shape(f.geometry)
                for f in src
                if f.properties["STATEFP"] in ("32", "49")
            }
        )


def routing(work):
    from multiprocessing import get_context

    setup(work)
    sites = targets()
    geom = shapes()
    todo = []
    for k in sorted(missing()):
        r = geom[k]
        lots = r["parcel"].split(" + ") if "parcel" in r else r["parcels"]
        if sorted(lots) != sorted(sites[k]["lots"]):
            raise ValueError("Layout mismatch: " + k)
        g = sh.geometry.shape(r["geometry"])
        p = transform(a.proj(32612)[0], g)
        bounds = transform(a.proj(32612)[1], p.buffer(30000).envelope).bounds
        for code in w.county_codes(bounds):
            guard()
            w.archive(code)
        if not (work / (k + ".path")).exists():
            todo.append((work, k, sites[k]["state"], r["geometry"]))
    with get_context("spawn").Pool(3) as pool:
        for msg in pool.imap_unordered(route, todo):
            print(msg, flush=True)


def route(job):
    work, k, state, geometry = job
    setup(work)
    guard()
    fwd, inv = a.proj(32612)
    p = transform(fwd, sh.geometry.shape(geometry))
    path = None
    for radius in (15000, 30000, 50000):
        bounds = transform(inv, p.buffer(radius).envelope).bounds
        rows, logs = w.roads(bounds, fwd)
        src = None
        features = []
        agency = {"MT": "MDT", "UT": "UDOT"}.get(state)
        if agency:
            src, items = a.fetch((k, agency, bounds))
            src.update(name=agency, role="maintenance", hits=len(items))
            features = [transform(fwd, sh.geometry.shape(i["geometry"])) for i in items]
        if not any(kind in w.CLASSES[:3] for kind, _ in rows):
            continue
        path = w.approach(rows, p, features, src, inv)
        if path["destination"] != "disconnected":
            break
    if not path or not path["segments"]:
        raise ValueError("No mapped segment for " + k)
    path["sources"] = ([src] if src else []) + logs
    save(work / (k + ".path"), path)
    return k, path["destination"], path["length_m"]


EXTRA = {
    "mt_roads": (
        "https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/Montana_Transportation_Framework/FeatureServer/0",
        "RoadClass,Access",
    ),
    "gallatin": (
        "https://services3.arcgis.com/JuknJLoAEm9DTWXh/arcgis/rest/services/Gallatin_County_Roads/FeatureServer/2",
        "ROADTYPE,MAINTENANCE",
    ),
    "itd_local": (
        "https://gisp.itd.idaho.gov/server/rest/services/GDWarehouse/LocalRoadInventory/MapServer/1",
        "OBJECTID,LRI_Jurisdiction_Primary,RoadStatus",
    ),
    "NDOT": (
        "https://gis.dot.nv.gov/arcgis/rest/services/Authoritative/Maintenance_Crew_Linear/MapServer/0",
        "OBJECTID,DOT_DIST,ROAD_NUMBER",
    ),
    "ITD": (w.LAYERS["ITD reporting"][0], "OBJECTID"),
}
DOT = {"MT": "MDT", "ID": "ITD", "NV": "NDOT", "UT": "UDOT"}
ROADS = {"MT": "mt_roads", "ID": "itd_local", "NV": "NDOT", "UT": "utah"}


def jobs(work):
    for key, r in targets().items():
        if not (work / (key + ".path")).exists():
            continue
        p = read(work / (key + ".path"))
        lines = sh.MultiLineString([s["line"] for s in p["segments"]])
        bounds = lines.buffer(0.0004).bounds
        if not bounds or lines.is_empty:
            raise ValueError(key)
        layers = {
            "plss",
            "acq",
            "row",
            "gtlf",
            "limited",
            "usfs",
            "mvum",
            DOT[r["state"]],
            ROADS[r["state"]],
        }
        if "Gallatin" in r["county"]:
            layers.add("gallatin")
        if r["county"] == "Meagher":
            layers.add("meagher")
        for name in sorted(layers):
            yield key, name, bounds


def acquire(work):
    import hashlib

    a.MAPS.update(EXTRA)
    pending = {}
    for k, name, bounds in jobs(work):
        index = hashlib.sha256(str((name, bounds)).encode()).hexdigest()[:20]
        pending.setdefault((index, name, bounds), []).append(k)

    def pull(job):
        guard()
        index, name, bounds = job
        path = work / (index + ".geo")
        if not path.exists():
            evidence = a.fetch((index, name, bounds))
            save(path, evidence)
        for k in pending[job]:
            dest = work / (k + "." + name)
            if not dest.exists():
                dest.symlink_to(path)
        print(name, read(path)[0]["status"], flush=True)

    with ThreadPoolExecutor(10) as pool:
        list(pool.map(pull, pending))


PAGES = {
    "Missoula": (
        "https://www.missoulacounty.gov/government/public-works/road-division/",
        "",
    ),
    "Meagher": ("https://www.meaghercounty.net/", ""),
    "Broadwater": ("https://www.broadwatercountymt.gov/", ""),
    "Gallatin": ("https://www.gallatinmt.gov/road-bridge", ""),
    "Park": (
        "https://www.parkcountymt.gov/Government-Departments/Roads-Bridges/",
        "County directs snow removal and scheduling inquiries to the shop. No route schedule verified.",
    ),
    "Bonner": ("https://www.bonnercountyid.gov/roads", ""),
    "Boundary": (
        "https://boundarycountyid.org/departments/road-bridge/road-bridge-winter-operations/",
        "Seven maintenance areas. Only assigned segments credited.",
    ),
    "Benewah": (
        "https://benewahcountyid.gov/wp-json/wp/v2/pages?slug=public-works&_fields=content",
        "Three road districts. No plow schedule verified.",
    ),
    "Shoshone": (
        "https://shoshonecounty.id.gov/public-works/",
        "Four-inch trigger on plowed roads. Moon Pass closes for winter and Thompson Pass service ends after Thanksgiving. No alignment to those gates verified.",
    ),
    "Elko": ("https://www.elkocountynv.net/departments/roads/index.php", ""),
    "Rich": (
        "https://www.richcounty.gov/road-department/",
        "Winter snow removal is mentioned without route priorities.",
    ),
    "Cache": (
        "https://www.cachecounty.gov/road/gate-closures.html",
        "Seasonal restrictions and conditional closure exhibits. Approach gate locations require confirmation.",
    ),
    "Morgan": ("https://www.morgancountyutah.gov/", ""),
}
FORESTS = {
    "Missoula": "r01/lolo",
    "Meagher": "r01/helena-lewisclark",
    "Broadwater": "r01/helena-lewisclark",
    "Gallatin": "r01/custergallatin",
    "Park": "r01/custergallatin",
    "Elko": "r04/humboldt-toiyabe",
}
OFFICES = {
    "Park": "https://experience.arcgis.com/experience/b9985a9c488a4c5dab16c7757bb6ffd6/",
    "Shoshone": "https://shoshonecounty.id.gov/wp-content/uploads/2017/12/SKM_C30817122712471_roads.pdf",
    "Elko": "https://www.dot.nv.gov/travel-info/maps/county-maps",
}


def sources(work):
    maps = {**a.MAPS, **EXTRA}
    table = {}
    for c, state in COUNTIES.items():
        names = {
            "state_dot": DOT[state],
            "road_inventory": {
                "Gallatin": "gallatin",
                "Missoula": "missoula",
                "Meagher": "meagher",
            }.get(c, ROADS[state]),
            "mvum": "mvum",
            "public_gtlf": "gtlf",
            "limited_gtlf": "limited",
            "mlrs_grants": "row",
            "mlrs_acquisitions": "acq",
        }
        forest = FORESTS.get(c, "r01/ipnf" if state == "ID" else "r04/uwcnf")
        table[c] = {k: maps[n][0] + "?f=json" for k, n in names.items()}
        table[c].update(
            winter=PAGES[c][0],
            forest_orders="https://www.fs.usda.gov/" + forest + "/alerts",
        )
        if c in OFFICES:
            table[c]["county_map"] = OFFICES[c]

    def check(url):
        guard()
        row = {
            "date": DATE,
            "url": url,
            "status": "unknown",
            "reason": "source unreachable",
        }
        try:
            resp = requests.get(url, timeout=15)
            row["http"] = resp.status_code
            if resp.ok and (not url.endswith("?f=json") or resp.json().get("fields")):
                row.update(
                    status="found",
                    reason="Published source only. No assumption of route coverage.",
                )
        except (requests.RequestException, ValueError) as err:
            row["error"] = type(err).__name__
        return url, row

    with ThreadPoolExecutor(7) as pool:
        result = dict(
            pool.map(check, sorted({u for t in table.values() for u in t.values()}))
        )
    for c, t in table.items():
        table[c] = {n: dict(result[url]) for n, url in t.items()}
        if table[c]["winter"]["status"] == "found":
            table[c]["winter"]["reason"] = (
                PAGES[c][1] or "No applicable schedule verified."
            )
    save(work / "table", table)


def inventory(name, meta):
    if name == "mt_roads":
        return (
            "road",
            "MT centerline",
            "seasonal" if meta.get("Access") == "Seasonal" else "unknown",
        )
    if name == "gallatin":
        code = meta.get("MAINTENANCE")
        return (
            "road",
            "Gallatin maintenance",
            code.lower()
            if code in ("PRIVATE", "STATE", "COUNTY", "FEDERAL")
            else "unknown",
        )
    if name == "itd_local":
        return (
            "road",
            "ITD local inventory",
            {90: "Bonner County", 400: "Shoshone County"}.get(
                meta.get("LRI_Jurisdiction_Primary"), "unknown"
            ),
        )
    if name in ("NDOT", "ITD"):
        return ("road", name + " route", "unknown")
    return original(name, meta)


original = a.ownership


def assess(work):
    from unittest.mock import patch

    a.MAPS.update(EXTRA)
    sites = targets()
    with patch.object(a, "ownership", inventory):
        for k in sorted(missing()):
            guard()
            if (work / (k + ".assessment")).exists():
                continue
            state = sites[k]["state"]
            path = read(work / (k + ".path"))
            if state != "UT":
                bounds = (
                    sh.MultiLineString([s["line"] for s in path["segments"]])
                    .buffer(0.0004)
                    .bounds
                )
                save(work / (k + ".fee"), fee(state, bounds))
            d = a.assess(work, k, path)
            winter = d["winter_road_evidence"]
            winter["sources"]["route"] = {
                "url": w.TIGER,
                "date": DATE,
                "query": "TIGER 2025 shortest mapped approach. County files, class filter and bounds in path.sources.",
                "status": "checked",
            }
            for s in winter["segments"]:
                labels = dict(s.get("inventory", []))
                if s.get("source") not in ("MDT", "UDOT"):
                    if labels.get("Gallatin maintenance") in (
                        "private",
                        "county",
                        "state",
                        "federal",
                    ):
                        s["jurisdiction"] = (
                            labels["Gallatin maintenance"] + " maintenance"
                        )
                    elif labels.get("ITD local inventory") in (
                        "Bonner County",
                        "Shoshone County",
                    ):
                        s["jurisdiction"] = labels["ITD local inventory"]
                    elif s["jurisdiction"] in (
                        "MT centerline",
                        "ITD local inventory",
                        "Gallatin maintenance",
                        "Utah inventory",
                        "ITD route",
                    ):
                        s["jurisdiction"] = "unknown"
            save(work / (k + ".assessment"), d)
            print(
                k,
                len(winter["segments"]),
                d["legal_access"]["status"],
                winter["status"],
                flush=True,
            )


from functools import lru_cache


@lru_cache(None)
def index(state):
    import pyogrio

    archive = {
        "MT": "mtid-gaps/mt/mt.zip",
        "ID": "payette/PADUS4_0_State_ID_GDB.zip",
        "NV": "truckee/NV.zip",
    }[state]
    file = "/vsizip/" + str(w.a.mt.CACHE / archive) + "/PADUS4_0_State" + state + ".gdb"
    meta, _, raw, fields = pyogrio.raw.read(
        file, layer="PADUS4_0Fee_State_" + state, columns=["Own_Type", "Mang_Name"]
    )
    return (
        sh.STRtree(sh.from_wkb(raw)),
        dict(zip(meta["fields"], fields)),
        a.proj(meta["crs"]),
    )


def fee(state, bounds):
    import snowrecon_dd_west as west

    tree, attrs, (fwd, inv) = index(state)
    box = transform(fwd, sh.box(*bounds))
    features = []
    for i in sorted(tree.query(box)):
        g = sh.make_valid(
            sh.clip_by_rect(tree.geometries[i], *box.bounds)
        ).intersection(box)
        if g.area:
            features.append(
                {
                    "geometry": sh.geometry.mapping(transform(inv, g)),
                    "properties": {key: attrs[key][i] for key in attrs},
                }
            )
    url = (
        west.PAD + "35%2F56%2F75%2F3556758d9b72252542ceda0b5ec6bace2a8ee917"
        if state == "MT"
        else west.PAD_URLS[state]
    )
    return {
        "url": url,
        "date": DATE,
        "status": "checked",
        "count": len(features),
        "query": {
            "bounds4326": bounds,
            "layer": "PADUS4_0Fee_State_" + state,
            "fields": list(attrs),
        },
    }, features


OUT = DOC / "county-roads"


def filename(k):
    p = DD / (k + ".json")
    return p if p.exists() else DD / (k + ".access.json")


def verdict(segments):
    statuses = {s["access_status"] for s in segments}
    if statuses == {"public_road"}:
        return "public_road_all_the_way"
    return (
        "depends_on_unverified_row"
        if "terms_not_public" in statuses
        else "no_public_access_found"
    )


def annotate(d, counties):
    legal = d["legal_access"]
    winter = d["winter_road_evidence"]
    segments = winter["segments"]
    assert (
        segments
        and verdict(segments) == legal["status"]
        and a.weakest(segments) == winter["status"]
    )
    for s in segments:
        if s["winter"] == "unknown" or s["access_status"] != "public_road":
            drafts = s.setdefault("drafts", [])
            for c in counties:
                name = c.lower() + "_roads.md"
                if name not in drafts:
                    drafts.append(name)
            if "reason" not in s:
                reasons = []
                if s["access_status"] == "terms_not_public":
                    reasons.append(
                        "Mapped grant only. Third-party use requires the instrument."
                    )
                elif s["access_status"] != "public_road":
                    reasons.append("No verified dedication or permission to cross.")
                if s["winter"] == "unknown":
                    reasons.append("No verified plow assignment or gate clearance.")
                s["reason"] = " ".join(reasons)
    legal["county_sources"] = counties
    winter["county_sources"] = counties


def county_maps(table, work):
    import fiona

    state = {"16": "ID", "30": "MT", "32": "NV", "49": "UT"}
    with fiona.open(
        "zip://" + str(w.a.mt.CACHE / "tl_2025_us_county.zip"),
        include_fields=["GEOID", "STATEFP", "NAME"],
    ) as layer:
        for feature in layer:
            props = feature.properties
            county = props["NAME"]
            if county not in table or COUNTIES[county] != state.get(props["STATEFP"]):
                continue
            name = "tl_2025_" + props["GEOID"] + "_roads.zip"
            if not any((p / name).exists() for p in (work, w.a.mt.CACHE)):
                raise FileNotFoundError(name)
            table[county]["county_network"] = {
                "url": w.TIGER + name,
                "date": DATE,
                "status": "found",
                "reason": "Census TIGER 2025 inventory only. Road class cannot establish public rights.",
            }
    assert all("county_network" in t for t in table.values())


def publish(work):
    from snowrecon_access_resolve import HEADER

    sites = targets()
    new = missing()
    table = read(work / "table")
    county_maps(table, work)
    cards = {}
    stats = {}
    for county, state in COUNTIES.items():
        draft = DRAFT / (county.lower() + "_roads.md")
        text = (
            HEADER
            + f"""To the {county} County road department and public records office, {state}

Please identify which approach segments below are accepted public roads. Please provide the adopted map, public travel rights, recorded access instruments and any gates or restrictions. Where another authority controls a segment, please identify the responsible office. Please omit personal details.

For winter service, please mark the last plowed point, service priority, seasonal closures and reopening criteria. Please quote any copying fees before processing.

Each approach starts at a parcel boundary and runs toward a highway. Distances are cumulative metres including any gap to the road. Section identifiers are map references. Only unresolved segments are shown. Several layouts can share a road.
"""
        )
        stats[county] = []
        for k, x in sorted(sites.items()):
            counties = x["county"].split(" / ")
            if county not in counties:
                continue
            file = filename(k)
            d = read(work / (k + ".assessment")) if k in new else read(file)
            annotate(d, counties)
            if county == counties[0]:
                if k in new:
                    assert file.name.endswith(".access.json")
                    cards[k] = a.card(k, d) + " · County inquiry drafted"
                pretty = file.exists() and file.read_text().startswith("{\n")
                file.write_text(
                    json.dumps(
                        d,
                        ensure_ascii=False,
                        indent=2 if pretty else None,
                        separators=None if pretty else (",", ":"),
                        allow_nan=False,
                    )
                    + "\n"
                )
            stats[county].append(k)
            text += f"\n## {k}\n\nParcel IDs {', '.join(x['lots'])}\n\n| Segment | Metres | PLSS | Travel rights | Winter |\n|---|---|---|---|---|\n"
            start = 0
            for j, s in enumerate(d["winter_road_evidence"]["segments"], 1):
                end = start + s["length_m"]
                if s["winter"] == "unknown" or s["access_status"] != "public_road":
                    loc = ", ".join(s.get("sections", [])) or s["kind"]
                    text += f"| {j} | {start:.2f}–{end:.2f} | {loc} | {s['access_status']} | {s['winter']} |\n"
                start = end
        draft.write_text(text)
    OUT.mkdir(exist_ok=True)
    save(OUT / "cards.json", cards)
    save(
        OUT / "sources.json",
        {
            "revision": REV,
            "previous": BASE,
            "date": DATE,
            "counties": table,
            "sites": stats,
        },
    )


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if work == ROOT or ROOT in work.parents:
        raise ValueError("External scratch only")
    guard()
    work.mkdir(exist_ok=True, parents=True)
    for stage in (routing, acquire, sources, assess, publish):
        guard()
        stage(work)
