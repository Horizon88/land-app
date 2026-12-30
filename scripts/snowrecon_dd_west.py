"""Published western terrain confirmations only. Public indicators, no title conclusions."""

import hashlib, json, os, re, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import fiona
import numpy as np
import requests
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
import snowrecon_winter_access as winter
from snowrecon_winter_access_3 import indexed_match
from snowrecon_lidar_west import read, ROOT, OUT as LIDAR, PLAN
from snowrecon_nevada import SOURCE as NV
from snowrecon_utah import SOURCE as UT
from snowrecon_panhandle import IDAHO
from snowrecon_id_sweep import STATE as ID
from snowrecon_payette import PAD_URL

BASE = "90c0d7ae4f82a617ffe3ad0224b650bba3aa60c8"
OUT = ROOT / "data/snowrecon_us_due_diligence"
CARDS = ROOT / "docs/snowrecon_us/dd-west.json"
WORK = Path(os.environ.get("DD_WEST_WORK", "/private/tmp/ddWestD"))
TODAY = date.today().isoformat()
UDOT = "https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/sn_gdb/FeatureServer/0"
GTLF = "https://services1.arcgis.com/KbxwQRRfWyEYLgp4/arcgis/rest/services/BLM_Natl_GTLF_Public_"
FS = "https://apps.fs.usda.gov/arcx/rest/services/EDW/"
SITLA = "https://gis.trustlands.utah.gov/mapping/rest/services/Exchanges_"
SEARCH = "https://www.arcgis.com/sharing/rest/search"
PAD = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__"
PAD_URLS = {
    "ID": PAD_URL,
    "NV": PAD + "1e%2Fed%2F9a%2F1eed9a60539ffe516af957398b2238de12d37edb",
    "UT": PAD + "f4%2Ff8%2Fe8%2Ff4f8e81e9f31b4484d6d99349fb34e1a39e32dde",
}
CACHE = winter.a.mt.CACHE
LINES = {
    "BLM motor roads": GTLF + "Motorized_Roads/FeatureServer/3",
    "BLM motor trails": GTLF + "Motorized_Trails/FeatureServer/4",
    "BLM nonmotor trails": GTLF + "Nonmotorized_Trails/FeatureServer/6",
    "MVUM roads": FS + "EDW_MVUM_01/MapServer/1",
    "MVUM trails": FS + "EDW_MVUM_01/MapServer/2",
    "USFS roads": FS + "EDW_RoadBasic_01/MapServer/0",
    "USFS trails": FS + "EDW_TrailNFSPublish_01/MapServer/0",
}


def guard():
    free = shutil.disk_usage(ROOT).free
    used = sum(p.stat().st_size for p in WORK.glob("*") if p.is_file())
    if free < 5 * 2**30 or used >= 300 * 2**20:
        raise RuntimeError("Disk guard")
    return free, used


@lru_cache(None)
def sites():
    data = {r["id"]: r for r in read(LIDAR)["rows"] if r["lidar_pass"] is True}
    rows = []
    for r in read(PLAN)["sites"]:
        if r["id"] not in data:
            continue
        src = next(x for x in read(ROOT / r["source"])["rows"] if x["snowrecon_id"] == r["id"])
        assert r["published"] == src["tier"] and r["passed_at_source"] == src["passed"]
        rows.append(
            dict(
                r,
                geometry=src["geometry"],
                county=r["area"].split(" · ")[-1].split(",")[0],
                audit=data[r["id"]],
            )
        )
    return sorted(
        rows,
        key=lambda r: (
            ["ID", "NV", "UT"].index(r["state"]),
            len(r["parcels"]),
            -r["audit"]["metrics"]["return_m"],
            r["id"],
        ),
    )


def frame(r):
    epsg = 32612 if r["state"] == "UT" else 32611
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    return transform(fwd, sh.geometry.shape(r["geometry"])), fwd, inv


def cite(url, query, reason=None, **fields):
    obj = dict(url=url, query=query, date=TODAY, status="not_checked" if reason else "checked", **fields)
    if reason:
        obj["reason"] = reason
    return obj


def get(url, params, timeout=15):
    response = requests.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    return response


def query(url, params):
    response = get(url, params).json()
    if (
        "error" in response
        or response.get("exceededTransferLimit")
        or response.get("properties", {}).get("exceededTransferLimit")
    ):
        raise ValueError("incomplete service response")
    return response


def spatial(r, name, url, radius=0):
    p, fwd, inv = frame(r)
    bounds = transform(inv, p.buffer(radius).envelope).bounds
    where = "routepriority IN ('1','2','3')" if url == UDOT else "1=1"
    args = dict(
        geometryType="esriGeometryEnvelope", geometry=",".join(map(str, bounds)), inSR=4326, where=where
    )
    fields = "objectid,routepriority" if url == UDOT else "OBJECTID"
    endpoint = url + "/query"
    q = dict(**args, outFields=fields, outSR=4326, returnGeometry="true", f="geojson")
    try:
        total = query(endpoint, dict(**args, f="json", returnCountOnly="true"))["count"]
        rows = query(endpoint, q)["features"] if total else []
        if len(rows) != total:
            raise ValueError()
        source = cite(endpoint, q, name=name, hits=total)
        if url == UDOT:
            return dict(source=source, geometry=[x["geometry"] for x in rows])
        hits = []
        for x in rows:
            g = transform(fwd, sh.geometry.shape(x["geometry"]))
            if radius:
                if g.distance(p) <= radius:
                    hits.append(dict(distance_m=g.distance(p), overlap_m2=g.intersection(p).area))
            else:
                cut = g.intersection(p)
                if not cut.is_empty:
                    hits.append(
                        dict(
                            type=name,
                            holder_class="federal agency",
                            overlap_m2=cut.area,
                            length_m=cut.length,
                            geometry=sh.geometry.mapping(transform(inv, cut)),
                        )
                    )
        return dict(source=source, features=hits)
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return dict(source=cite(endpoint, q, type(e).__name__ + " or incomplete response", name=name))


def prepare():
    jobs = []
    for r in sites():
        for k, u in LINES.items():
            jobs.append((r, k, u, 0))
        if r["state"] == "UT":
            jobs.append((r, "UDOT", UDOT, 30000))
            for k in ("Dingell", "Recreation"):
                jobs.append(
                    (r, k, SITLA + k + ("/FeatureServer/0" if k == "Dingell" else "/MapServer/0"), 10000)
                )

    def one(item):
        r, k, u, rad = item
        path = WORK / (r["id"] + "." + k)
        if not path.exists():
            value = spatial(*item)
            path.write_text(json.dumps(value))
            print(r["id"], k, value["source"].get("hits", "unavailable"), flush=True)
            guard()

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, jobs))


@lru_cache(None)
def all_counties():
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as src:
        return {f.properties["GEOID"]: sh.geometry.shape(f.geometry) for f in src}


def fetch_roads():
    with patch.object(winter, "WORK", WORK), patch.object(winter, "counties", all_counties):
        codes = set()
        for r in sites():
            if r["state"] == "UT":
                p, _, inv = frame(r)
                codes.update(winter.county_codes(transform(inv, p.buffer(30000).envelope).bounds))
        for c in sorted(codes):
            try:
                print(c, winter.archive(c).stat().st_size, flush=True)
            except requests.RequestException:
                print(c, "unavailable")
            guard()


def plow(r):
    data = read(WORK / (r["id"] + ".UDOT"))
    source = data["source"]
    if not data.get("geometry"):
        return dict(sources=[source], status="unknown", nearest_published_plowed_m=None)
    source["role"] = "maintenance"
    p, fwd, inv = frame(r)
    geoms = [transform(fwd, sh.geometry.shape(g)) for g in data["geometry"]]
    bounds = transform(inv, p.buffer(30000).envelope).bounds
    match = winter.match
    try:
        with patch.object(winter, "WORK", WORK), patch.object(
            winter, "counties", all_counties
        ), patch.object(winter, "SERVICE", {"UDOT"}), patch.object(
            winter, "match", lambda rows, features, classes: indexed_match(rows, features, classes, match)
        ):
            rows, network = winter.roads(bounds, fwd)
            result = winter.approach(rows, p, geoms, source, inv)
        for log in network:
            log.update(date=TODAY)
        return dict(sources=[source, *network], status=result.pop("access_winter_status"), **result)
    except requests.RequestException:
        return dict(
            sources=[source],
            status="unknown",
            reason="TIGER road archive unavailable",
            nearest_published_plowed_m=None,
        )


def routes():
    for r in sites():
        path = WORK / (r["id"] + ".path")
        if r["state"] == "UT" and not path.exists() and (WORK / (r["id"] + ".UDOT")).exists():
            res = plow(r)
            path.write_text(json.dumps(res))
            print(r["id"], res["status"], res["nearest_published_plowed_m"], flush=True)


def pad(r):
    state = r["state"]
    archive = {
        "UT": WORK / "UT.zip",
        "NV": CACHE / "truckee/NV.zip",
        "ID": CACHE / "payette/PADUS4_0_State_ID_GDB.zip",
    }[state]
    if not archive.exists():
        archive = WORK / (state + ".zip")
        with requests.get(PAD_URLS[state], stream=True, timeout=70) as response:
            response.raise_for_status()
            with archive.open("wb") as out:
                for block in response.iter_content(65536):
                    guard()
                    out.write(block)
    layer = "PADUS4_0Easement_State_" + state
    p = sh.geometry.shape(r["geometry"])
    path = "/vsizip/" + str(archive) + "/PADUS4_0_State" + state + ".gdb"
    hits = []
    with fiona.open(path, layer=layer, include_fields=["EHoldTyp", "NCED_UID"]) as ds:
        project = Transformer.from_crs(4326, ds.crs, always_xy=True).transform
        inv = Transformer.from_crs(ds.crs, 4326, always_xy=True).transform
        p = transform(project, p)
        for feature in ds.filter(bbox=p.bounds):
            overlap = sh.make_valid(sh.geometry.shape(feature.geometry)).intersection(p)
            if overlap.is_empty:
                continue
            kind = feature.properties["EHoldTyp"]
            hits.append(
                dict(
                    type="easement",
                    holder_class=(
                        kind if kind in ("NGO", "FED", "STAT", "LOC", "TRIB", "PVT", "JNT") else "unknown"
                    ),
                    nced_linked=bool(feature.properties["NCED_UID"]),
                    overlap_m2=overlap.area,
                    geometry=sh.geometry.mapping(transform(inv, overlap)),
                )
            )
    return dict(
        source=cite(
            PAD_URLS[state],
            dict(layer=layer, bounds=list(p.bounds), crs="ESRI:102039", operation="intersect parcel union"),
        ),
        features=hits,
    )


TYPES = (
    "individual",
    "family_trust_or_estate",
    "company_or_llc",
    "timber_or_resource_company",
    "ranch_entity",
    "nonprofit_or_land_trust",
    "government",
    "tribal_or_native_corporation",
    "unknown",
)


def classify(label):
    for pattern, kind in [
        (r"\b(TRIBE|TRIBAL|NATIVE CORPORATION)\b", "tribal_or_native_corporation"),
        (r"\b(STATE OF|UNITED STATES|CITY OF|COUNTY OF)\b", "government"),
        (r"\b(LAND TRUST|CONSERVANCY|FOUNDATION)\b", "nonprofit_or_land_trust"),
        (r"\b(TRUST|ESTATE)\b", "family_trust_or_estate"),
        (r"\bRANCH(ES)?\b", "ranch_entity"),
        (r"\b(TIMBER|LUMBER|FOREST PRODUCTS|TIMBERLANDS)\b", "timber_or_resource_company"),
        (r"\b(LLC|CORP|CORPORATION|INC|COMPANY|LTD|LP|LLP)\b", "company_or_llc"),
    ]:
        if re.search(pattern, label.upper().replace(".", "")):
            return kind
    return "unknown"


def privacy(strings, output):
    text = json.dumps(output, ensure_ascii=False).casefold()
    if any(s.strip() and s.strip().casefold() in text for s in strings):
        raise ValueError("private value in public evidence")


def ownership(r, sensitive):
    state = r["state"]
    url, key, fields = {
        "UT": (UT.format(r["county"]), "PARCEL_ID", "PARCEL_ID,OWN_TYPE"),
        "NV": (NV, "APN", "APN,Acres,County,PIN"),
        "ID": (IDAHO["Bonner"][0], "pin", "pin,propclsdescr,owner1,owner2"),
    }[state]
    where = key + " IN (" + ",".join("'" + s.replace("'", "''") + "'" for s in r["parcels"]) + ")"
    if state == "NV":
        where += " AND County='Elko'"
    args = dict(f="json", where=where, returnGeometry="false", outFields=fields)
    base = dict(
        value="unknown", owners_count=None, rule="no class field" if state == "NV" else "unavailable"
    )
    try:
        features = query(url + "/query", args)["features"]
        data = [f["attributes"] for f in features]
        if any(set(x) != set(fields.split(",")) for x in data) or sorted(x[key] for x in data) != sorted(
            r["parcels"]
        ):
            raise ValueError()
    except (requests.RequestException, KeyError, ValueError):
        return dict(
            **base,
            sources=[cite(url + "/query", args, "unavailable or ambiguous response")],
            status="not_checked",
            reason="no unique parcel match",
        )
    sources = [cite(url + "/query", args)]
    if state == "ID":
        groups = []
        for x in data:
            names = tuple(sorted({x[f].strip() for f in ("owner1", "owner2") if x[f] and x[f].strip()}))
            sensitive.update(names)
            groups.append(names)
        if all(groups):
            kinds = {classify(g[0]) if len(g) == 1 else "unknown" for g in groups}
            base.update(
                owners_count=len(set(groups)),
                value=kinds.pop() if len(kinds) == 1 else "unknown",
                rule="exact distinct record groups and entity keywords in memory",
            )
        base.update(
            class_field="propclsdescr",
            source_classes=sorted(
                {
                    x["propclsdescr"] if x["propclsdescr"] == "106- Productivity forest land" else "unknown"
                    for x in data
                }
            ),
        )
        q = dict(
            args,
            where=where.replace("pin IN", "PARCEL_ID IN") + " AND County='Bonner'",
            outFields="PARCEL_ID,ASR_CATS,PUBLIC_STD",
        )
        try:
            records = query(ID[0] + "/query", q)["features"]
            sources.append(cite(ID[0] + "/query", q, hits=len(records)))
        except (requests.RequestException, KeyError, ValueError):
            sources.append(cite(ID[0] + "/query", q, "state classes unavailable"))
    if state == "UT":
        classes = sorted(
            {
                (
                    x["OWN_TYPE"]
                    if x["OWN_TYPE"] in ("Private", "Federal", "State", "County", "Municipal", "Tribal")
                    else "unknown"
                )
                for x in data
            }
        )
        base.update(
            class_field="OWN_TYPE",
            source_classes=classes,
            rule="private category does not distinguish entity types",
        )
        if set(classes) <= {"State", "Federal", "County", "Municipal"}:
            base.update(value="government", rule="public jurisdiction category")
        if classes == ["Tribal"]:
            base.update(value="tribal_or_native_corporation", rule="tribal category")
    return dict(**base, status="checked", sources=sources)


def listings():
    local = ROOT / "docs/listings.json"
    files = [
        ROOT / "docs" / p for p in read(ROOT / "docs/shards/manifest.json")["countries"]["USA"]["shards"]
    ]
    files.append(local)  # Require the generated snapshot as well as the published shards.
    result = {r["id"]: [] for r in sites()}
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows = [r for r in read(path) if r.get("cf") == "USA"]
        points = sh.points([(r.get("lon") or np.nan, r.get("lat") or np.nan) for r in rows])
        texts = [" ".join(str(x.get(k) or "") for k in ("name", "desc", "parcels")).upper() for x in rows]
        for r in sites():
            inside = set(np.flatnonzero(sh.covers(sh.geometry.shape(r["geometry"]), points)))
            pat = re.compile(
                r"(?<![A-Z0-9])(?:"
                + "|".join(re.escape(i.upper()) for i in r["parcels"])
                + r")(?![A-Z0-9])"
            )
            matches = [i for i, t in enumerate(texts) if pat.search(t)]
            if inside or matches:
                print(r["id"], "location", len(inside), "id candidates", len(matches), flush=True)
            url = (
                "https://github.com/Horizon88/land-app/blob/" + BASE + "/" + str(path.relative_to(ROOT))
                if path != local
                else "https://github.com/Horizon88/land-app/blob/" + BASE + "/docs/shards/manifest.json"
            )
            result[r["id"]].append(
                cite(
                    url,
                    dict(
                        country="USA",
                        parcels=r["parcels"],
                        match="exact parcel token in name, description, parcel fields or point covered by parcel union",
                    ),
                    file=str(path.relative_to(ROOT)),
                    sha256=digest,
                    rows=len(rows),
                    point_hits=len(inside),
                    token_hits=len(matches),
                )
            )
    return result


REG = "https://www.federalregister.gov/api/v1/documents.json"
NEPA = "https://eplanning.blm.gov/"
NCED = "https://conservationeasement.us/downloads/"
SOPA = "https://www.fs.usda.gov/sopa/"
FORESTS = {
    "ID": ("r01/ipnf", "Idaho Panhandle"),
    "NV": ("r04/htnf", "Humboldt-Toiyabe"),
    "UT": ("r04/uwcnf", "Uinta-Wasatch-Cache"),
}
LAND = {
    "UT": "https://trustlands.utah.gov/land-exchanges/",
    "ID": "https://www.idl.idaho.gov/land/endowment-lands/land-exchanges/",
    "NV": "https://lands.nv.gov/",
}


@lru_cache(None)
def page(url):
    try:
        response = get(url, {}, timeout=12)
        return response.text.lower(), None
    except requests.HTTPError as e:
        return "", f"HTTP {e.response.status_code}"
    except requests.RequestException as e:
        return "", type(e).__name__


def register(state, county):
    args = {
        "conditions[term]": f'"{county} County" AND ("land exchange" OR "land acquisition")',
        "conditions[publication_date][gte]": "2023-01-01",
        "conditions[publication_date][lte]": TODAY,
        "conditions[agencies][]": ["land-management-bureau", "forest-service"],
        "fields[]": ["document_number", "publication_date"],
        "per_page": 100,
    }
    try:
        d = get(REG, args).json()
        return cite(
            REG,
            args,
            count=d["count"],
            notices=[
                dict(
                    url="https://www.federalregister.gov/d/" + x["document_number"],
                    published=x["publication_date"],
                )
                for x in (d["results"] if d["count"] else [])
            ],
        )
    except (KeyError, ValueError, requests.RequestException):
        return cite(REG, args, "notice search unavailable")


def notices(state, county):
    forest, name = FORESTS[state]
    q = county + " County, " + state + " / " + name + " / exchange or acquisition"
    sources = []
    for url in (SOPA, "https://www.fs.usda.gov/" + forest + "/projects", NEPA, LAND[state]):
        text, reason = page(url)
        sources.append(cite(url, q, reason or "landing page only, area-specific project review required"))
    sources.append(register(state, county))
    if state in ("ID", "NV"):
        for term in (
            ("ITD winter maintenance" if state == "ID" else "NDOT winter maintenance"),
            county + " County snow plow",
        ):
            args = dict(f="json", num=100, q=term + ' AND type:"Feature Service"')
            try:
                count = get(SEARCH, args).json()["total"]
                sources.append(cite(SEARCH, args, hits=count, role="discovery only"))
            except (requests.RequestException, KeyError, ValueError):
                sources.append(cite(SEARCH, args, "catalog unavailable"))
    (WORK / (county + ".notices")).write_text(json.dumps(sources))


def other_sources():
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda pair: notices(*pair), sorted({(r["state"], r["county"]) for r in sites()})))
    text, error = page(NCED)
    (WORK / "nced").write_text(
        json.dumps(
            cite(
                NCED,
                "national download and update status",
                error
                or (
                    "retired, directs users to PAD-US"
                    if "no longer" in text and "pad-us" in text
                    else "independent download unavailable"
                ),
            )
        )
    )


def build(r, sales, sensitive):
    key = r["id"]
    state = r["state"]
    own = ownership(r, sensitive)
    notes = read(WORK / (r["county"] + ".notices"))
    if state == "UT":
        access = read(WORK / (key + ".path"))
        access["check"] = "checked" if access["status"] != "unknown" else "not_checked"
        if access["check"] == "not_checked":
            access.setdefault("reason", "No verified route to published service")
    else:
        access = dict(
            status="unknown",
            nearest_published_plowed_m=None,
            sources=notes[5:],
            check="not_checked",
            reason="No verified winter maintenance segment from DOT and county catalog searches",
        )
    try:
        conservation = pad(r)
    except (requests.RequestException, fiona.errors.DriverError):
        conservation = dict(source=cite(PAD_URLS[state], "PAD-US 4.0 easements", "archive unavailable"))
    overlays = [conservation] + [read(WORK / (key + "." + name)) for name in LINES]
    easements = dict(
        status="not_checked",
        reason="Federal centerline services incomplete. No recorded rights inferred.",
        sources=[read(WORK / "nced")] + [a["source"] for a in overlays],
        features=[
            dict(hit, source_index=i) for i, a in enumerate(overlays, 1) for hit in a.get("features", [])
        ],
    )
    nearby = [read(WORK / (key + "." + k)) for k in ("Dingell", "Recreation")] if state == "UT" else []
    limits = dict(
        status="not_checked",
        reason="Active exchanges and recorded limits require agency and recorder review",
        deed_restrictions="not_available_public (county recorder search required)",
        sources=notes[:5] + [x["source"] for x in nearby],
        nearby=[
            dict(hit, source_index=i) for i, x in enumerate(nearby, 5) for hit in x.get("features", [])
        ],
    )
    if any(v["point_hits"] or v["token_hits"] for v in sales):
        raise ValueError("Listing candidate requires verification")
    sale = dict(status="checked", value="no_listing_found", sources=sales)
    audit = r["audit"]
    warning = audit["lidar_check"]["status"] == "confirmed_with_steep_review"
    flags = []
    if warning:
        flags.append("steep terrain review")
    if audit["lot_context"].get("prior_assembly_note") == "private or county check":
        flags.append("private or county check unresolved")
    if own["owners_count"] and own["owners_count"] > 1:
        flags.append("multiple title groups to verify")
    if easements["features"]:
        flags.append("mapped overlap needs review")
    if limits["nearby"]:
        flags.append("nearby exchange map hit")
    if audit["metrics"]["private_road"]["status"] != "road cell reached":
        flags.append("no private road connection verified")
    summary = (
        " · ".join(flags) + " · " if flags else ""
    ) + "No listing match. Verify title, rights, winter access and permits before relying on the site."
    citation = "https://github.com/Horizon88/land-app/blob/" + BASE + "/data/snowrecon_us_lidar_west.json"
    return dict(
        id=key,
        parcels=r["parcels"],
        area=r["area"],
        date=TODAY,
        lidar=audit["lidar_check"]["status"],
        steep_review=warning,
        adjoining=audit["lot_context"]["adjoining"],
        winter_access=access,
        owner_type=own,
        easements=easements,
        land_exchange_or_deed_limits=limits,
        sale_status=sale,
        summary=dict(status="checked", line=summary, sources=[cite(citation, key)]),
    )


def coverage_line(x, overlaps):
    # Measure in the PAD-US equal-area CRS, counting overlapping polygons only once.
    site = next(s for s in sites() if s["id"] == x["id"])
    project = Transformer.from_crs(4326, "ESRI:102039", always_xy=True).transform
    area = transform(project, sh.geometry.shape(site["geometry"])).area
    covered = sh.union_all([transform(project, sh.geometry.shape(f["geometry"])) for f in overlaps]).area
    share = 100 * covered / area
    holders = {"STAT": "state-held", "NGO": "NGO-held"}
    labels = ", ".join(sorted({holders.get(f["holder_class"], f["holder_class"]) for f in overlaps}))
    line = f"{share:.2f}% of the site under a mapped conservation easement ({labels}, {covered:,.2f} m², amber stripes)"
    if share >= 80:
        line += " — likely rules out a ski operation, check the easement terms"
    return line


def card(x):
    winter = x["winter_access"]
    own = x["owner_type"]
    count = own["owners_count"]
    access = "Winter access unknown"
    if winter["nearest_published_plowed_m"] is not None:
        access = f"Winter approach · {winter['status'].replace('_',' ')} · {winter['nearest_published_plowed_m']/1000:.2f} km to mapped UDOT service"
    overlaps = [f for f in x["easements"]["features"] if f["type"] == "easement"]
    nearby = x["land_exchange_or_deed_limits"]["nearby"]
    cls = ", ".join(own.get("source_classes", []))
    lines = [
        access,
        "Holding type · "
        + own["value"].replace("_", " ")
        + (" · " + cls if cls else "")
        + " · record groups "
        + str(count or "unknown"),
        (
            coverage_line(x, overlaps)
            if overlaps
            else (
                "No PAD-US easement intersection"
                if x["easements"]["sources"][1]["status"] == "checked"
                else "PAD-US unavailable"
            )
        )
        + " · rights unverified",
        (
            "Exchange map · " + ", ".join(f"{f['distance_m']:,.2f} m away" for f in nearby)
            if nearby
            else "Exchange status unknown"
        )
        + " · restrictions need recorder search",
        "Sale · no listing found in repository snapshots",
        x["summary"]["line"],
    ]
    return dict(date=x["date"], lines=lines, overlap=[v["geometry"] for v in overlaps])


def publish():
    sales = read(WORK / "list.json")
    sensitive = set()
    records = [build(r, sales[r["id"]], sensitive) for r in sites()]
    cards = {x["id"]: card(x) for x in records}
    index = [
        dict(
            id=x["id"],
            items={
                k: x[k].get("check", x[k]["status"])
                for k in (
                    "winter_access",
                    "owner_type",
                    "easements",
                    "land_exchange_or_deed_limits",
                    "sale_status",
                    "summary",
                )
            },
        )
        for x in records
    ]
    privacy(sensitive, [records, index, cards])
    OUT.mkdir(exist_ok=True)
    for path, data in [(OUT / "west" / "index.json", index), (CARDS, cards)] + [
        (OUT / (x["id"] + ".json"), x) for x in records
    ]:
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2 if path != CARDS else None)
            + "\n"
        )
    print(len(records), "records checked against all in-memory labels", guard())


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    print("preflight", guard())
    if sys.argv[1] == "collect":
        prepare()
        other_sources()
        (WORK / "list.json").write_text(json.dumps(listings()))
        fetch_roads()
        routes()
    elif sys.argv[1] == "publish":
        publish()
