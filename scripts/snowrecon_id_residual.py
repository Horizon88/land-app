"""Idaho residual evidence. Only reviewed parcel numbers are fetched. Run with build or check."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlencode

import requests

ROOT = Path(__file__).resolve().parents[1]
US = ROOT / "docs/snowrecon_us"
OUT = US / "id-residual"
GAPS = ("Bonneville", "Caribou", "Cassia", "Gem", "Jefferson", "Twin Falls")
RESTRICTED = ("Custer", "Lemhi", "Adams")
SEARCH = "https://www.arcgis.com/sharing/rest/search"
HUB = "https://hub.arcgis.com/api/search/v1/collections/dataset/items"
INSIDE = "https://insideidaho.org/assets/data/organizations.json"
STATE = "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7"
DISCOVERY = [
    "https://gis.idaho.gov/",
    "https://gis-idaho.hub.arcgis.com/",
    "https://insideidaho.org/",
    "https://insideidaho.org/search.html",
    "https://insideidaho.org/assets/lib/search/bundle.js",
    INSIDE,
    SEARCH + "?q=Bonneville+County+Idaho+parcels&f=json",
    "https://hub.arcgis.com/api/v3/datasets?filter%5Bq%5D=Bonneville+County+Idaho+Parcels",
    "https://hub.arcgis.com/api/search/collections",
    "https://hub.arcgis.com/api/search/",
    "https://hub.arcgis.com/api/search/definition/",
    "https://hub.arcgis.com/api/search/definition/?f=json",
    "https://hub.arcgis.com/api/search/v1/collections",
]


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


def read(key):
    return json.loads((US / (key + ".json")).read_bytes())


def get(log, url, **params):
    guard()
    if params:
        url += "?" + urlencode(params)
    rec = {"url": url}
    log.append(rec)
    try:
        with requests.get(url, timeout=18, allow_redirects=False, stream=True) as response:
            rec["http"] = response.status_code
            if response.status_code != 200:
                return {}
            data = json.loads(response.raw.read(8_000_000, decode_content=True))
            if data.get("error"):
                rec["error"] = data["error"]["code"]
                return {}
            return data
    except (requests.RequestException, ValueError, OSError) as exc:
        rec["failure"] = type(exc).__name__
        return {}


def discovery(name):
    log = []
    count = get(
        log,
        STATE + "/query",
        where=f"County='{name}'",
        returnCountOnly="true",
        returnGeometry="false",
        f="json",
    ).get("count")
    query = f'("{name} County" OR "{name} Idaho") AND (parcel OR parcels OR cadastre OR cadastral) AND access:public'
    proxies = []
    for q in (query, "orgid:CNPdEkvnGl65jCX8 AND " + query, "orgid:WLhB60Nqwp4NnHz3 AND " + query):
        items = get(log, SEARCH, q=q, bbox="-117.3,41.9,-111,49", num=100, f="json")
        log[-1]["items"] = items.get("total")
    hub = get(log, HUB, q=f"{name} County Idaho parcels", limit=100)
    log[-1]["items"] = hub.get("numberMatched")
    for item in hub.get("features", []):
        prop = item["properties"]
        if "secured" in (prop.get("title") or "").lower() and name.lower() in prop["title"].lower():
            proxies.append(item["id"])
    if any(entry.get("items") is None or entry["items"] > 100 for entry in log[1:]):
        raise ValueError(f"Incomplete catalog search for {name}")
    if count != 0:
        raise ValueError(f"Re-review statewide coverage for {name}")
    for key in MAPS.get(name, []):
        get(log, ITEM + key + "/data", f="json")
    for url in EXTRA.get(name, []):
        get(log, url, f="json")
    layers = {}
    for label, (url, fields) in LAYERS.items():
        if name != county_for(label):
            continue
        if label != "Bonneville":
            get(log, url[:-2], f="json")
        layer = get(log, url, f="json")
        schema = {f["name"] for f in layer.get("fields", [])}
        if layer.get("geometryType") != "esriGeometryPolygon" or not set(fields.split(",")) <= schema:
            raise ValueError(label)
        qty = get(
            log, url + "/query", where="1=1", returnCountOnly="true", f="json", returnGeometry="false"
        ).get("count")
        if not qty:
            raise ValueError(label)
        layers[label] = dict(url=url, allowlist=fields.split(","), records=qty)
        if name == "Bonneville":
            log.append(
                dict(
                    url=url + "/query",
                    method="POST",
                    cell=66,
                    operations=["count", "object IDs", "geometry and listed fields"],
                )
            )
    return dict(
        state_count=count,
        tried=log,
        excluded_catalog_ids=proxies,
        layers=layers,
        status="restricted" if name in RESTRICTED else "found" if layers else "gap",
        reason=REASONS[name],
    )


ITEM = "https://www.arcgis.com/sharing/rest/content/items/"
MAPS = {
    "Bonneville": ["66847b0677404db89654d424d46ed6d4"],
    "Caribou": [
        "7ba7bb32ed854cb5bd428792cfdc0d6e",
        "7fc708c7eced46a1be5e2e22a87fc693",
        "c29a7acdbad34942ae24bef22832f619",
    ],
    "Cassia": ["f4c9e0335ddb43e2bbbfff9f37ba29f4"],
    "Gem": ["57119bf25c7f48b58165060c0cee9d9f"],
    "Jefferson": ["d829bc2e15b84fa583f7eed183d638fe"],
    "Twin Falls": ["a255c3414b254d5bb13c4db96e6ff1ec"],
}
REASONS = {
    "Bonneville": "Public county viewer and two April 2025 exports. Original layer also checked.",
    "Twin Falls": "August 2025 public layer. No mask pixels in assigned cells.",
    "Jefferson": "County ArcGIS Parcels-Temp layer found via INSIDE Idaho organization. Legacy connection and TLS failed. Zero county mask pixels in cell 117.",
    "Gem": "Public map points to a restricted proxy. No independent anonymous layer identified.",
    "Caribou": "Prior direct layer unavailable. Public maps reference proxies, excluded.",
    "Cassia": "Public parcel map references a restricted proxy, excluded.",
    "Custer": "Retained #221 restriction. Public catalog item denied access. No parcel service queried.",
    "Lemhi": "Retained #221 restriction. Restricted item in catalog. No parcel service queried.",
    "Adams": "Retained #221 restriction. Restricted item in catalog. No parcel service queried.",
}


ARCGIS = "https://services2.arcgis.com/Xd5SMhLZ1h9t0F3b/arcgis/rest/services/"


def county_for(label):
    return label if label in GAPS else "Bonneville"


LAYERS = {
    "Jefferson": (
        "https://services.arcgis.com/7iO9jzKTrQqVrA3p/arcgis/rest/services/Parcels/FeatureServer/0",
        "PIN,ACRES",
    ),
    "Bonneville": (ARCGIS + "Parcel_Viewer/FeatureServer/0", "pin"),
    "April": (
        ARCGIS + "Bonneville_Parcels_April_2025/FeatureServer/0",
        "parcelnumb,parcelnu_1,parcelnu_2",
    ),
    "Apr": (ARCGIS + "Bonneville_Parcels_2025Apr/FeatureServer/0", "parcelnumb,parcelnu_1,parcelnu_2"),
    "Original": (ARCGIS + "Parcel_Original/FeatureServer/0", "pin"),
    "Twin Falls": (
        "https://services3.arcgis.com/2lFfYsoBD697ZuE3/arcgis/rest/services/TFCO_Parcels_08_2025/FeatureServer/0",
        "PARCEL_ID,Acres",
    ),
}
WORK = Path.home() / ".cache/snowrecon/us/id-residual"
PLAN = {
    "Bonneville": [66],
    "Twin Falls": [3, 4, 5, 6],
    "Caribou": [49, 66],
    "Gem": [122],
    "Jefferson": [117],
    "Cassia": [3, 4, 5, 6],
}


def disk():
    free = guard()
    size = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if size > 1.5 * 2**30:
        raise RuntimeError("scratch guard")
    return free, size


def query(county, params):
    from snowrecon_id_sweep import query as request

    disk()
    url, fields = LAYERS[county]
    if "outFields" in params:
        if params["outFields"] != fields or params["f"] != "geojson":
            raise ValueError("field mismatch")
    elif not (params.get("returnCountOnly") == "true" or params.get("returnIdsOnly") == "true"):
        raise ValueError("unbounded query")
    return request(url, fields, "1=1", params)


def screen():
    from functools import partial
    import numpy as np
    from affine import Affine
    import snowrecon_id_sweep as ids

    WORK.mkdir(exist_ok=True, parents=True)
    windows = read("id-sweep/report")["windows"]
    for label, (_, fields) in LAYERS.items():
        county = county_for(label)
        for cell in PLAN[county]:
            disk()
            w = windows[str(cell)]
            info = w["mask"]
            a = np.load(ids.WORK / f"{cell}.npz")["candidate"]
            if list(a.shape) != info["shape"] or int(a.sum()) != info["query_cells"]:
                raise ValueError("candidate mask drift")
            part = a & ids.sweep.raster([ids.counties()[county][1]], a.shape, Affine(*info["affine"]))
            print(county, cell, int(part.sum()), flush=True)
            if int(part.sum()) != w["coverage"].get(county, 0):
                raise ValueError("mask mismatch")
            if part.any():
                if county != "Bonneville" or cell != 66:
                    raise ValueError("Unexpected mask, review new seeds")
                path = WORK / f"v20-{label}-{cell}.json"
                (WORK / f"dnrc-{path.stem}.json").unlink(missing_ok=True)
                path.write_text(json.dumps(dict(info, pixels=int(part.sum()))))
                np.savez_compressed(path.with_suffix(".npz"), candidate=part)
                ids.configured(ids.sweep.acquire, WORK=WORK, FIELDS=fields, query=partial(query, label))(
                    path
                )


def exclusions():
    import snowrecon_idwy_newsites as w
    import hashlib
    from collections import Counter

    disk()
    prior = set(k for r in read("id-sweep/index")["rows"] for k in r["parcel"].split("+"))
    for folder in ("mtidwy-assemblies", "idwy-assemblies-2", "idwy-assemblies-3", "idwy-newsites"):
        prior.update(read(folder + "/assemblies")["parcels"])
    result = {}
    primary = {}
    for label in ("Bonneville", "Apr", "April", "Original"):
        packet = json.loads((WORK / f"dnrc-v20-{label}-66.json").read_bytes())
        features = w.first.checked(packet["features"], LAYERS[label][1])
        if sum(packet["counts"]) != len(features):
            raise ValueError("incomplete")
        tally = Counter()
        shapes = []
        for feature in features:
            geom = feature["geometry"]
            p = w.swan.project(geom)
            reason = w.rec.exclusion(p, {}, "ID")
            if not reason:
                raise ValueError("New potential private seed needs growth and shared gate evaluation")
            tally[reason] += 1
            shapes.append(w.sh.normalize(w.sh.geometry.shape(geom)).wkb_hex)
            if label == "Bonneville":
                pid = feature["properties"]["pin"].strip()
                if not re.fullmatch(w.rec.PATTERN, pid) or pid in primary:
                    raise ValueError("ID mismatch")
                primary[pid] = p
            else:
                if not any(
                    p.intersection(x).area > 0.95 * max(x.area, p.area) for x in primary.values()
                ):
                    raise ValueError("additional footprint")
        result[label] = dict(
            rows=len(features),
            excluded=dict(tally),
            geometry_sha256=hashlib.sha256(json.dumps(sorted(shapes)).encode()).hexdigest(),
        )
    return dict(
        layers=result,
        unique_records=len(primary),
        also_in=sorted(prior.intersection(primary)),
        prior_ids_checked=len(prior),
        private_seeds=0,
    )


EXTRA = {
    "Custer": [ITEM + "ac0501dae0ab4db7826dbc134ed3d398"],
    "Bonneville": [
        ARCGIS + "Cadastre_2022_WFL1/FeatureServer",
        "https://services.arcgis.com/2zRtyrQ6q4mGrLJK/arcgis/rest/services/Bonneville_Co_Parcels/FeatureServer",
        "https://bonneville.esriemcs.com/arcgis/rest/services/ParcelViewer/MapServer/0",
    ],
    "Caribou": [
        "https://services1.arcgis.com/qnw9CxcuDG55fwTB/arcgis/rest/services/Caribou_Parcels_Webmap/FeatureServer/5"
    ],
    "Jefferson": [
        "https://grant.co.jefferson.id.us/arcgis/rest/services/Cadastre/MapServer/12",
        "https://gisportal.co.jefferson.id.us/archost/rest/services/Assessor/Parcel_Fabric/MapServer/43",
        "https://gisportal.co.jefferson.id.us/archost/rest/services/Assessor/Property_Information/MapServer/0",
    ],
    "Twin Falls": [
        "https://services5.arcgis.com/cze34IB5acT1pbwI/arcgis/rest/services/Twin_Falls_County_Parcels_2021/FeatureServer"
    ],
}


def audit():
    log = []
    orgs = get(log, INSIDE)["organizations"]
    for org in orgs:
        if org["name"] in ("University of Idaho", "State of Idaho", "Jefferson County"):
            info = get(log, org["url"])
            if org["name"] == "Jefferson County":
                matches = get(
                    log,
                    SEARCH,
                    q="orgid:" + info["id"] + " AND (parcel OR parcels OR cadastre) AND access:public",
                    num=100,
                    f="json",
                )
                log[-1]["items"] = matches.get("total")
                if not any(
                    item.get("url") == LAYERS["Jefferson"][0][:-2] for item in matches["results"]
                ):
                    raise ValueError("Jefferson catalog changed")
    names = GAPS + RESTRICTED
    with ThreadPoolExecutor(4) as pool:
        counties = dict(zip(names, pool.map(discovery, names)))
    return dict(
        checked_utc=datetime.now(timezone.utc).isoformat(),
        discovery=DISCOVERY,
        inside_idaho=log,
        counties=counties,
    )


PRODUCT = "docs/snowrecon_us/id-residual/report.json"
VERDICT = (
    "Idaho has zero new R0 sites in the residual screen. All Bonneville hits intersect "
    "non-private PAD-US fee land. Twin Falls and Jefferson have zero eligible pixels in the "
    "assigned windows. Caribou, Cassia and Gem remain source gaps. Custer, Lemhi and Adams "
    "remain restricted. No conclusion about unobserved private terrain follows."
)


def cells():
    rows = [r for r in read("id-sweep/fits")["rows"] if r["inside"]]
    windows = read("id-sweep/report")["windows"]
    qualified = [r for r in rows if r["floor_m"] is not None]
    if {str(r["cell"]) for r in qualified} != set(windows):
        raise ValueError("Coverage mismatch")
    parts = []
    for r in qualified:
        k = r["cell"]
        for county in GAPS + RESTRICTED:
            pixels = windows[str(k)]["coverage"].get(county, 0)
            planned = k in PLAN.get(county, [])
            if not planned and not pixels:
                continue
            parts.append(
                dict(
                    r,
                    county=county,
                    eligible_pixels=pixels,
                    listed=planned,
                    outcome=(
                        "empty mask"
                        if not pixels
                        else (
                            "screened"
                            if county in LAYERS
                            else "restricted" if county in RESTRICTED else "gap"
                        )
                    ),
                )
            )
    return dict(
        inside=len(rows),
        qualified=len(qualified),
        without_fit=len(rows) - len(qualified),
        county_parts=parts,
        untested_cells=[p for p in parts if p["outcome"] in ("restricted", "gap")],
    )


def report(sources, records, log):
    if records["private_seeds"] or records["also_in"]:
        raise ValueError("Review eligible seeds and prior membership before publishing")
    return dict(
        verdict=VERDICT,
        r0=cells(),
        source_status={k: v["status"] for k, v in sources["counties"].items()},
        screen=records,
        screened=records["unique_records"],
        new_ids=0,
        also_in={},
        passes=0,
        distinct_pass_sites=0,
        new_sites=0,
        assemblies=0,
        routed=0,
        tiers=dict.fromkeys(("pass", "discretion", "near", "unverified", "fail"), 0),
        methods=[
            "County parts use #221 candidate pixels. The v20 listed cells and additional positive county intersections are shown separately.",
            "A zero pixel count skips acquisition. No centre fit substitutes for a parcel fit.",
            "Count, object IDs and geometry pages agree for each mask query. PIN from the 2026 county viewer identifies the primary rows.",
            "April 2025 exports are cross-checks only. Each overlaps a primary footprint by over 95 percent of both areas.",
            "PAD-US 4.0 non-private overlap or TIGER tribal intersection excludes a parcel before growth. No eligible seed reached R0 evaluation.",
            "No new DEM tiles. Shared gates and the separate 5 m discretion rule remain unchanged.",
        ],
        disk=log,
        r2=dict(
            shadow_only=True,
            source="mtid-gaps/shadow.json summary.states.ID",
            **read("mtid-gaps/shadow")["summary"]["states"]["ID"],
        ),
    )


def validate():
    from snowrecon_inputs import stamped

    s = read("id-residual/sources")
    d = read("id-residual/report")
    if set(s["counties"]) != set(GAPS + RESTRICTED):
        raise ValueError("Incomplete sources")
    for name, r in s["counties"].items():
        if r["state_count"] != 0 or not r["tried"] or r["reason"] != REASONS[name]:
            raise ValueError(name)
        expected = {k for k in LAYERS if county_for(k) == name}
        if set(r["layers"]) != expected or r["status"] != (
            "found" if expected else "restricted" if name in RESTRICTED else "gap"
        ):
            raise ValueError(name)
        for k, l in r["layers"].items():
            if (l["url"], ",".join(l["allowlist"])) != LAYERS[k] or l["records"] <= 0:
                raise ValueError(k)
        for attempt in r["tried"]:
            if re.search("utility.arcgis|secured|taxcommission|[?&]token=", attempt["url"], re.I):
                raise ValueError("Excluded endpoint")
    screen_data = d["screen"]
    for row in screen_data["layers"].values():
        if sum(row["excluded"].values()) != row["rows"] or set(row["excluded"]) - {"public", "tribal"}:
            raise ValueError("Private survivor")
    if d != stamped(PRODUCT, report(s, screen_data, d["disk"])):
        raise ValueError("Report drift")
    if re.search(r"OWNER|Owner|MAIL|Mail|SITE_|Situs|LGL|Deed|LastSell", json.dumps([d, s])):
        raise ValueError("Prohibited field")


def build():
    before, _ = disk()
    sources = audit()
    screen()
    records = exclusions()
    after, peak = disk()
    save(
        sources,
        records,
        dict(
            free_before=before,
            free_after=after,
            peak_scratch_bytes=peak,
            limit_bytes=int(1.5 * 2**30),
            guard_bytes=5 * 2**30,
        ),
    )


def save(sources, records, log):
    from snowrecon_inputs import stamped

    OUT.mkdir(exist_ok=True)

    def write(name, value):
        (OUT / (name + ".json")).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")

    write("sources", sources)
    write("report", stamped(PRODUCT, report(sources, records, log)))


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif sys.argv[1:] != ["check"]:
        raise SystemExit("use build or check")
    validate()
