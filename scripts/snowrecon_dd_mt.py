"""Montana lidar lead evidence. Never rewrites the screening or voting records."""

import json, re, shutil, tempfile
from datetime import date
from pathlib import Path
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
import requests
import shapely as sh
from shapely.ops import transform
import snowrecon_winter_access_3 as winter

ROOT = winter.ROOT
OUT = ROOT / "data/snowrecon_us_due_diligence"
AUDIT = ROOT / "data/snowrecon_us_lidar_audit_mtwy.json"
W3 = ROOT / "data/snowrecon_us_winter_access_3.json"
W1 = ROOT / "docs/snowrecon_us/mtidwy-assemblies/winter_access.json"
TODAY = date.today().isoformat()
read = winter.read
save = winter.save


def sites():
    results = []
    for r in read(AUDIT)["rows"]:
        if not r["area"].endswith(", MT") or r["lidar_check"]["status"] != "confirmed":
            continue
        file = ROOT / r["file"].split(":")[-1]
        v = next(v for v in read(file)["rows"] if v["snowrecon_id"] == r["id"])
        results.append(
            dict(
                key=r["id"],
                ids=r["parcels"],
                state="MT",
                counties=r["area"][:-4].split(", "),
                geometry=v["geometry"],
                rule=r["rule"],
                margin=r["lidar_check"]["return_margin_m"],
            )
        )
    sg = read(ROOT / "docs/snowrecon_us/sweetgrass/sweetgrass.json")
    card = sg["card"]
    triple = sg["rows"][card["sweetGrass"]]
    assert card["tier"] == "steep terrain review" and not any(card["sustained_cells_touched"].values())
    results.append(
        dict(
            key=card["snowrecon_id"],
            ids=card["parcel"].split("+"),
            state="MT",
            counties=["Sweet Grass"],
            geometry=card["geometry"],
            rule="R0",
            margin=triple["return_margin_m"],
            steep_review=True,
        )
    )
    return sorted(results, key=lambda r: (r["rule"], len(r["ids"]), -r["margin"]))


def guard():
    used = sum(f.stat().st_size for f in winter.WORK.rglob("*") if f.is_file())
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30 or used >= 300 * 2**20:
        raise RuntimeError("disk guard")
    return free, used


def winter_routes(rows):
    winter.init()
    winter.w.guard = guard
    prior = {tuple(v["parcels"]): v for v in read(W3)["rows"]}
    earlier = {v["representative"]: v for v in read(W1)["paths"]}
    for county in sorted({c for r in rows for c in r["counties"]}):
        winter.catalog((county, "MT"))
    for r in rows:
        key = r["key"]
        dest = winter.WORK / (key + ".winter")
        if dest.exists():
            continue
        src = prior.get(tuple(r["ids"]))
        if src:
            route = src["paths"][src["selected"]]
            logs = src["sources"]
            ref = str(W3.relative_to(ROOT)) + "#" + src["snowrecon_id"]
        elif key in earlier:
            route = earlier[key]
            logs = route["sources"]
            ref = str(W1.relative_to(ROOT)) + "#" + key
        else:
            p, bounds, fwd, inv = winter.frame(r)
            info, lines = winter.source("MDT", bounds)
            roads, logs = winter.w.roads(bounds, fwd)
            logs = [info, *logs]
            route = winter.route_for(
                roads,
                p,
                [transform(fwd, sh.geometry.shape(g)) for g in lines],
                info if lines else None,
                inv,
            )
            ref = "snowrecon_winter_access_3.route_for"
        print(key, route["access_winter_status"], route["nearest_published_plowed_m"], flush=True)
        save(
            dest,
            dict(
                method=ref,
                path={k: route[k] for k in ("segments", "boundary_gap_m", "length_m", "destination")},
                sources=[x for x in logs if x["name"] in ("MDT", "TIGER")],
                nearest_published_plowed_m=route["nearest_published_plowed_m"],
                result=route["access_winter_status"],
            ),
        )
        guard()


DNRC = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0/query"
PAD = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0"
STATE = "https://gisservice.mt.gov/arcgis/rest/services/msdi_cadastral_map_v1/MapServer/0"
MLR = "https://services3.arcgis.com/mtA9zsG1MSKLQNza/arcgis/rest/services/MLR_CE_Property_Boundaries_view/FeatureServer/0"
BLM = "https://services1.arcgis.com/KbxwQRRfWyEYLgp4/arcgis/rest/services/BLM_Natl_GTLF_"
FS = "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_"
LAYERS = {
    "state": STATE,
    "mlr": MLR,
    "pad_4_1": PAD,
    "plow": winter.LAYERS["Kalispell"][0],
    "usfs_roads": FS + "RoadBasic_01/MapServer/0",
    "usfs_trails": FS + "TrailBasic_01/MapServer/0",
    "mvum_roads": winter.w.MVUM + "1",
    "mvum_trails": winter.w.MVUM + "2",
}
for i, kind in enumerate(
    (
        "Limited_Public_Motorized_Roads",
        "Limited_Public_Motorized_Trails",
        "Public_Managed_Trails",
        "Public_Motorized_Roads",
        "Public_Motorized_Trails",
        "Public_Nonmechanized_Trails",
        "Public_Nonmotorized_Trails",
        "Public_Not_Assessed_Trails",
    )
):
    LAYERS["gtlf_" + kind.lower()] = BLM + kind + "/FeatureServer/" + str(i)


def failure(url, query, reason):
    return dict(url=url, query=query, status="not_checked", reason=reason)


def overlay(r, k):
    p, bounds, fwd, _ = winter.frame(r)
    box = bounds if k == "plow" else sh.geometry.shape(r["geometry"]).bounds
    url = LAYERS[k] + "/query"
    args = dict(
        f="geojson",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, box)),
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="Category='Easement'" if k == "pad_4_1" else "1=1",
        outFields="EHoldTyp,Des_Tp" if k == "pad_4_1" else "OBJECTID",
        returnGeometry="true",
    )
    if k == "plow":
        args.update(f="json", returnCountOnly="true", returnGeometry="false")
    try:
        resp = requests.get(url, params=args, timeout=12)
        resp.raise_for_status()
        d = resp.json()
        if "error" in d or d.get("exceededTransferLimit"):
            return failure(url, args, "incomplete service response")
        evidence = dict(url=url, query=args, status="checked")
        if k == "plow":
            return dict(evidence, hits=d["count"])
        hits = []
        for feature in d["features"]:
            q = sh.make_valid(transform(fwd, sh.geometry.shape(feature["geometry"])))
            if not q.intersects(p):
                continue
            inter = p.intersection(q)
            polygon = k in ("state", "mlr", "pad_4_1")
            holder = {"state": "unknown", "mlr": "nonprofit_or_land_trust", "pad_4_1": "unknown"}.get(
                k, "BLM" if k.startswith("gtlf") else "USFS"
            )
            if k == "pad_4_1":
                code = feature["properties"].get("EHoldTyp")
                holder = {
                    "NGO": "nonprofit",
                    "FED": "federal",
                    "STAT": "state",
                    "LOC": "local",
                    "PVT": "private",
                }.get(code, "unknown")
            kind = "conservation easement" if polygon else "mapped centerline"
            if k == "pad_4_1":
                kind = feature["properties"]["Des_Tp"]
                assert re.fullmatch("[A-Z]{2,6}", kind)
            hits.append(
                dict(
                    kind=kind,
                    agency_class=holder,
                    area_m2=inter.area,
                    length_m=None if polygon else inter.length,
                )
            )
        return dict(evidence, features=hits)
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return failure(url, args, type(e).__name__)


def layers(rows):
    def layer(k):
        for r in rows:
            path = winter.WORK / ("+".join(r["ids"]) + "." + k)
            if path.exists():
                continue
            guard()
            v = overlay(r, k)
            save(path, v)
            if k.startswith(("usfs", "mvum")) and v["status"] == "not_checked":
                # Record an outage without pretending to query the other locations.
                for left in rows:
                    dest = winter.WORK / ("+".join(left["ids"]) + "." + k)
                    if not dest.exists():
                        save(
                            dest,
                            failure(
                                v["url"],
                                {"parcels": left["ids"]},
                                "service unavailable on initial query",
                            ),
                        )
                break

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(layer, LAYERS))


CLASSES = {
    "government": r"\b(UNITED STATES|STATE OF MONTANA|USDA|USFS|BUREAU OF LAND MANAGEMENT)\b",
    "tribal_or_native_corporation": r"\b(TRIBAL|TRIBE|TRIBES)\b",
    "nonprofit_or_land_trust": r"\b(LAND TRUST|FOUNDATION|CONSERVANCY)\b",
    "family_trust_or_estate": r"\b(TRUST|ESTATE|TRUSTEE)\b",
    "timber_or_resource_company": r"\b(TIMBER|LUMBER|FOREST PRODUCTS|MINING)\b",
    "ranch_entity": r"\bRANCH(?:ES|ING)?\b",
    "company_or_llc": r"\b(LLC|INC|LP|LLP|CORP|CORPORATION|LTD|COMPANY)\b",
}


def classify(value):
    for k, regex in CLASSES.items():
        if re.search(regex, value.upper().replace(".", "")):
            return k
    return "unknown"


def ownership(rows):
    ids = sorted({pid for r in rows for pid in r["ids"]})
    fields = "PARCELID,GISAcres,PropType,OwnerName"
    query = dict(
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        f="json",
        returnGeometry="false",
        outFields=fields,
    )
    try:
        data = requests.get(DNRC, params=query, timeout=25).json()
        records = {f["attributes"]["PARCELID"]: f["attributes"] for f in data["features"]}
        if set(records) != set(ids) or len(data["features"]) != len(ids):
            raise ValueError
    except (requests.RequestException, KeyError, ValueError):
        return {}, set()
    # Registry strings never enter a cache, exception message, log, or published object.
    raw = {v["OwnerName"].strip() for v in records.values() if v.get("OwnerName")}
    result = {}
    for r in rows:
        values = [records[i] for i in r["ids"]]
        names = {v["OwnerName"].strip().upper() for v in values if v.get("OwnerName")}
        complete = all(v.get("OwnerName") for v in values)
        kinds = {classify(n) for n in names}
        kind = next(iter(kinds)) if len(kinds) == 1 and complete else "unknown"
        lots = []
        for v in values:
            if v["PropType"] not in ("Vacant Land", "Improved Property"):
                raise ValueError("review class field")
            lots.append(dict(parcel=v["PARCELID"], PropType=v["PropType"], acres=v["GISAcres"]))
        result[r["key"]] = dict(
            status="checked",
            url=DNRC,
            query=query["where"],
            result=kind,
            owners_count=len(names) if complete else None,
            lots=lots,
            rule=CLASSES.get(kind, "ambiguous or no class token"),
        )
    return result, raw


def privacy(outputs, raw):
    for obj in outputs:
        text = json.dumps(obj, ensure_ascii=False).casefold()
        if any(v.casefold() in text for v in raw if v):
            raise ValueError("registry string detected")
        # Permit the access review key only. Continue scanning its contents.
        fields = text.replace('"legal_access":', ':')
        if re.search("mailing|situs|lastsell|ownername|mailaddres|locationad|legal|not for sale", fields):
            raise ValueError("disallowed output")


def listings(rows):
    lots = {r["key"]: sh.geometry.shape(r["geometry"]) for r in rows}
    ids = {r["key"]: set(r["ids"]) for r in rows}
    matches = {key: [] for key in lots}
    cache = read(ROOT / "data/mt_parcels.json")
    count = 0
    inputs = ["listings.json", *read(ROOT / "docs/shards/manifest.json")["countries"]["USA"]["shards"]]
    for v in (v for f in inputs for v in read(ROOT / "docs" / f)):
        if v.get("cf") != "USA":
            continue
        lon, lat = v.get("lon"), v.get("lat")
        coord = lon and lat and -116.1 < lon < -104 and 44.3 < lat < 49.05
        parcel = (v.get("mt_parcel") or {}).get("id")
        if not parcel and not coord:
            continue
        count += 1
        for key, g in lots.items():
            if parcel in ids[key] or (coord and g.covers(sh.Point(lon, lat))):
                matches[key].append(
                    dict(price_usd=v.get("usd"), url=v.get("u"), first_seen=v.get("first_seen"))
                )
    # A cached geometry alone cannot establish an active listing.
    for key, g in lots.items():
        for v in cache.values():
            if v.get("geom") and (sh.geometry.shape(v["geom"]).intersection(g).area > 0):
                raise ValueError("manual listing reconciliation required")
    return count, matches


NCED = "https://conservationeasement.us/downloads/"
USGS = "https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download"
NOTICE = "https://dnrc.mt.gov/TrustLand/land-transactions-easements/"
REGISTER = "https://eplanning.blm.gov/searchresults/"
BLM_QUERY = dict(
    states="Montana/Dakotas", active="true", program="9be74528-2bea-f011-8544-001dd80f931d", length=100
)
FORESTS = [
    "https://www.fs.usda.gov/r01/" + f + "/projects" for f in ["custergallatin", "helena-lewisclark"]
]
PROJECT = "https://www.fs.usda.gov/project/?project=56687"
RESTRICTIONS = "not_available_public (county recorder search required)"


@lru_cache(None)
def page(url):
    try:
        res = requests.get(url, timeout=16)
        if res.ok:
            return re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", res.text))
    except requests.RequestException:
        pass
    return ""


@lru_cache(None)
def register():
    def query(**kw):
        return requests.post(REGISTER, data=dict(BLM_QUERY, **kw), timeout=40).json()

    n = query(get_total_count="true")["recordsFiltered"]
    rows = []
    for i in range(0, n, 100):
        rows += query(page=1 + i // 100, filter_total_count=n, get_total_count="false")["data"]
    if len(rows) != n or any(x["program"] != "Lands and Realty" for x in rows):
        raise ValueError
    return rows


def projects(r):
    counties = r["counties"]
    logs = []
    terms = "exchange|acquisition"
    for url, marker in [
        (NOTICE + "land-banking", "No Public Auctions scheduled at this time"),
        (NOTICE + "land-exchanges", "Lands Currently being Considered for Exchange"),
    ]:
        body = page(url)
        if marker.lower() not in body.lower():
            logs.append(failure(url, counties, "notice unavailable or format changed"))
            continue
        hits = [c for c in counties if re.search(r"\b" + c + r"\b", body.split(marker)[-1], re.I)]
        logs.append(
            dict(
                url=url,
                query=counties,
                status="checked",
                county_mentions=hits,
                no_auctions="banking" in url,
            )
        )
    for url in (
        FORESTS + ["https://www.fs.usda.gov/sopa/"] + ([PROJECT] if "Sweet Grass" in counties else [])
    ):
        body = page(url)
        logs.append(
            failure(
                url,
                dict(counties=counties, terms=terms),
                "project list unavailable" if not body else "manual SOPA review required",
            )
        )
    try:
        p, _, fwd, _ = winter.frame(r)
        matches = []
        missing = 0
        records = register()
        for item in records:
            name = item["projectname"]
            if not re.search(terms, name, re.I):
                continue
            named = any(re.search(r"\b" + c + r"\b", name, re.I) for c in counties)
            dist = None
            if item["longitude"] and item["latitude"]:
                dist = p.distance(sh.Point(*fwd(float(item["longitude"]), float(item["latitude"]))))
            else:
                missing += 1
            if named or (dist is not None and dist <= 30000):
                matches.append(
                    dict(
                        url="https://eplanning.blm.gov/Project-Home/?id=" + item["projectid"],
                        named_county=named,
                        point_distance_m=dist,
                    )
                )
        logs.append(
            dict(
                url=REGISTER,
                query=dict(BLM_QUERY, counties=counties, radius_m=30000, title=terms),
                status="checked",
                records=len(records),
                matches=matches,
                missing_points=missing,
            )
        )
    except (requests.RequestException, ValueError, TypeError, KeyError):
        logs.append(failure(REGISTER, BLM_QUERY, "register incomplete"))
    return dict(
        status="not_checked",
        reason="Federal notices and recorded instruments need manual review",
        sources=logs,
        deed_restrictions=RESTRICTIONS,
    )


def metadata():
    nced = page(NCED)
    pad = page(USGS)
    return [
        failure(
            NCED,
            "national easement download",
            (
                "NCED ended updates in January 2025 and directs users to PAD-US"
                if "January 2025" in nced
                else "archive unavailable"
            ),
        ),
        failure(
            USGS,
            "PAD-US 4.0 Easement",
            (
                "USGS now supplies 4.1, queried separately"
                if "4.1" in pad
                else "historical version unavailable"
            ),
        ),
    ]


def evidence(r, classes, total, matched):
    key = r["key"]
    layers = {k: read(winter.WORK / ("+".join(r["ids"]) + "." + k)) for k in LAYERS}
    w = read(winter.WORK / (key + ".winter"))
    w["sources"].append(layers.pop("plow"))
    for c in r["counties"]:
        w["sources"].extend(read(winter.WORK / (c + ".catalog")))
    w["status"] = "checked" if w["sources"][0]["status"] == "checked" else "not_checked"
    if w["status"] == "not_checked":
        w["reason"] = "MDT unavailable"
    e = dict(
        status="not_checked",
        reason="Partial coverage. See unavailable sources.",
        layers=layers,
        archive=metadata(),
    )
    own = classes.get(
        key,
        dict(failure(DNRC, r["ids"], "class field unavailable"), result="unknown", owners_count=None),
    )
    if matched:
        raise ValueError("verify listing link and currency before publication")
    sale = dict(
        status="checked",
        result="no_listing_found",
        sources=[
            dict(
                url="docs/listings.json",
                query=dict(parcel_ids=r["ids"], point_in_polygon=True, screened=total),
            ),
            dict(url="docs/shards/manifest.json", query="USA shards, same parcel and point tests"),
            dict(url="data/mt_parcels.json", query="positive area overlap of cached listing geometry"),
        ],
    )
    deed = projects(r)
    hits = sum(len(l.get("features", [])) for l in layers.values())
    flag = "Mapped overlap needs review" if hits else "No intersection in checked layers"
    summary = dict(
        status="checked",
        url=str(AUDIT.relative_to(ROOT)),
        query=key,
        result=f"{flag}. Confirm winter approach, sale availability, title and federal notices. Check permits before public use.",
    )
    items = dict(
        winter_access=w,
        owner_type=own,
        easements=e,
        land_exchange_or_deed_limits=deed,
        sale_status=sale,
        summary=summary,
    )
    for item in items.values():
        item["checked_on"] = TODAY
    return dict(
        id=key,
        parcels=r["ids"],
        shadow_only=r["rule"] == "R2",
        steep_review=r.get("steep_review", False),
        **items,
    )


ITEMS = (
    "winter_access",
    "owner_type",
    "easements",
    "land_exchange_or_deed_limits",
    "sale_status",
    "summary",
)
DISPLAY = ROOT / "docs/snowrecon_us/dd-mt.json"


def display(d):
    w = d["winter_access"]
    gap = w["nearest_published_plowed_m"]
    o = d["owner_type"]
    parcel_count = len(d["parcels"])
    summary = (
        o["result"].replace("_", " ")
        + " · "
        + str(o["owners_count"] or "unknown")
        + " recorded across "
        + str(parcel_count)
        + (" lots" if parcel_count != 1 else " lot")
    )
    layers = d["easements"]["layers"]
    names = {"HCAE": "historic or cultural", "CONE": "conservation", "UNKE": "type unknown"}
    overlaps = []
    for layer, label in [("pad_4_1", "PAD-US 4.1"), ("state", "Montana"), ("mlr", "MLR")]:
        for f in layers[layer].get("features", []):
            overlaps.append(
                label
                + " "
                + names.get(f["kind"], f["kind"])
                + " "
                + (f"{f['area_m2']:.2f} m²" if f["area_m2"] >= 0.01 else "<0.01 m²")
            )
    risk = " · ".join(overlaps) or "No overlap found in checked layers"
    sweet = "40111708101010000" in d["parcels"]
    return [
        "Winter road · "
        + (
            f"partly plowed · {gap/1000:.2f} km to published service. Local approach unverified."
            if gap is not None
            else "unknown · no connected service verified"
        ),
        "Recorded owner type · " + summary,
        "Easement map · " + risk + ". USFS crossings unknown.",
        "Exchange and deed limits · "
        + ("South Crazy Mountains transfer and terms unverified. " if sweet else "")
        + "USFS notices unknown. County recorder search required.",
        "Sale status · no listing found in repository. Availability unknown.",
        d["summary"]["result"],
    ]


def publish(work):
    winter.WORK = work
    before, _ = guard()
    rows = sites()
    winter_routes(rows)
    layers(rows)
    classes, raw = ownership(rows)
    count, matched = listings(rows)
    records = [evidence(r, classes, count, matched[r["key"]]) for r in rows]
    cards = {d["id"]: dict(lines=display(d), shadow_only=d["shadow_only"]) for d in records}
    after, scratch = guard()
    index = dict(
        checked_on=TODAY,
        free_before=before,
        free_after=after,
        scratch_bytes=scratch,
        rows=[
            dict(
                id=d["id"],
                shadow_only=d["shadow_only"],
                steep_review=d["steep_review"],
                items={k: d[k]["status"] for k in ITEMS},
            )
            for d in records
        ],
    )
    privacy([*records, index, cards], raw)
    for d in records:
        save(OUT / (d["id"] + ".json"), d)
    save(OUT / "index.json", index)
    save(DISPLAY, cards)
    print(len(records), "cards", count, "listing records screened", scratch, "scratch bytes")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="snow-dd-mt-") as work:
        publish(Path(work))
