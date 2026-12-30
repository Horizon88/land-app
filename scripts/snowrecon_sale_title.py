"""Public sale and title indicators. No owner, grantee or customer attributes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from functools import lru_cache
import gzip, hashlib, json, re, shutil, subprocess, sys, threading
from pathlib import Path
from urllib.parse import urlsplit
from collections import Counter, defaultdict

import snowrecon_glo as glo
import requests
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/snowrecon_us_sale_title"
DD = ROOT / "data/snowrecon_us_due_diligence"
CARDS = ROOT / "docs/snowrecon_us/sale-title.json"
BASE = "1fd1def1cf40282a78f98eb1231c12b3c7e783c3"
BOUNDARY = "3a4e46da665e296a092aa5cee11aef2d34c549d3"
DAY = date.today().isoformat()
PLSS = "https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer/2"
MLRS = (
    "https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/BLM_Natl_MLRS_Acquisitions/FeatureServer/1"
)
PAD = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0"
FS = "https://services6.arcgis.com/cGI8zn9Oo7U9dF6z/arcgis/rest/services/USFS_NEPA_ProjectBoundaries_2020/FeatureServer/0"
SITLA = "https://gis.trustlands.utah.gov/mapping/rest/services/Exchanges_"
DNRC = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"
OR = "https://services1.arcgis.com/znO8Hz1SuVVohYhZ/arcgis/rest/services/Taxlots/FeatureServer/0"
GLO = "https://glorecords.blm.gov/PatentSearch/Default.aspx"
NOTICE = "https://dnrc.mt.gov/TrustLand/land-transactions-easements/land-exchanges"
NCED = "https://conservationeasement.us/downloads/"
LOCK = threading.Lock()
LIMIT = 300 * 2**20


def read(p):
    return json.loads(p.read_bytes())


def save(p, d):
    p.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


@lru_cache(None)
def deck(path):
    p = ROOT / path
    d = (
        read(p)
        if p.exists() and path != "docs/snowrecon_us/fs-edge/id-counties.json"
        else json.loads(subprocess.check_output(["git", "show", BOUNDARY + ":" + path], cwd=ROOT))
    )
    rows = [d["card"]] if "card" in d else d["rows"]
    return {r["snowrecon_id"]: r for r in rows}


def inventory():
    sites = {}
    for k, v in read(DATA / "sites.json").items():
        r = deck(v["source"])[k]
        lots = [a.strip() for a in r["parcel"].split("+")] if r.get("parcel") else r["parcels"]
        state = r["area"][-2:]
        parts = r.get("parcel_shapes") or r.get("parcels")
        if r.get("sweetGrass"):
            # The card sorts its IDs, but the geometry array is base, north, west.
            raw = read(ROOT / v["source"])["lots"]
            by_lot = {part["parcel"]: part["geometry"] for part in raw.values()}
            parts = [by_lot[lot] for lot in lots]
        if len(lots) == 1:
            parts = [r["geometry"]]
        if not parts or not isinstance(parts[0], dict):
            parts = [None] * len(lots)
        assert len(lots) == len(parts)
        sites[k] = dict(
            v, id=k, state=state, area=r["area"], lots=lots, parts=parts, geometry=r["geometry"]
        )
    return sorted(sites.values(), key=lambda s: (len(s["lots"]), s["id"]))


def guard(work):
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30 or sum(p.stat().st_size for p in work.glob("*")) >= LIMIT:
        raise RuntimeError("disk guard")
    return free


def query(work, url, fields, bounds=None, where="1=1"):
    params = dict(f="geojson", outFields=fields, where=where, outSR=4326, returnGeometry="true")
    if bounds:
        params.update(
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
    p = work / hashlib.sha256((url + json.dumps(params)).encode()).hexdigest()
    if p.exists():
        return read(p)
    guard(work)
    try:
        with requests.get(url + "/query", params=params, timeout=24, stream=True) as r:
            r.raise_for_status()
            buf = bytearray()
            for chunk in r.iter_content(16384):
                with LOCK:
                    meter = work / "meter"
                    n = int(meter.read_text()) + len(chunk) if meter.exists() else len(chunk)
                    if n >= LIMIT:
                        raise RuntimeError("300 MiB guard")
                    meter.write_text(str(n))
                buf.extend(chunk)
            d = json.loads(buf)
            if (
                "features" not in d
                or d.get("exceededTransferLimit")
                or d.get("properties", {}).get("exceededTransferLimit")
            ):
                raise ValueError("incomplete")
            for f in d["features"]:
                f["properties"] = {k: v for k, v in f["properties"].items() if k in fields.split(",")}
    except (requests.RequestException, ValueError) as exc:
        d = {"error": type(exc).__name__}
    save(p, d)
    return d


def lots(work, sites):
    shapes = {}
    for s in sites:
        for lot, g in zip(s["lots"], s["parts"]):
            key = (s["state"], lot)
            if g:
                geom = sh.make_valid(sh.geometry.shape(g))
                if shapes.get(key) is None:
                    shapes[key] = geom
                elif not shapes[key].intersection(geom).area:
                    raise ValueError(f"Lot geometry disagrees across layouts: {lot}")
            else:
                shapes.setdefault(key, None)
    for state, url, field in [("MT", DNRC, "PARCELID"), ("OR", OR, "TAXLOT")]:
        missing = [p for (st, p), g in shapes.items() if st == state and g is None]
        if not missing:
            continue
        d = query(
            work, url, field, where=field + " IN (" + ",".join("'" + p + "'" for p in missing) + ")"
        )
        for f in d.get("features", []):
            key = (state, f["properties"][field])
            if key in shapes:
                shapes[key] = sh.make_valid(sh.geometry.shape(f["geometry"]))
    return shapes


def fetch(work):
    sites = inventory()
    shapes = lots(work, sites)
    print(len(sites), len(shapes), [k for k, g in shapes.items() if g is None], flush=True)
    jobs = set()
    for (state, lot), p in shapes.items():
        if p is None:
            continue
        b = p.bounds
        jobs.update(
            [
                (PLSS, "PLSSID,FRSTDIVNO,FRSTDIVTYP", b, "1=1"),
                (PAD, "EHoldTyp,Date_Est,Des_Tp", b, "Category='Easement'"),
            ]
        )
        if state == "UT":
            for name, suffix, fields in [
                ("Dingell", "FeatureServer", "status,parcel_no_id"),
                ("Recreation", "MapServer", "status,parcelnoid"),
            ]:
                jobs.add((SITLA + name + "/" + suffix + "/0", fields, b, "1=1"))
    with ThreadPoolExecutor(7) as pool:
        out = list(pool.map(lambda args: query(work, *args), sorted(jobs)))
    print("sources", Counter(x.get("error", "OK") for x in out), flush=True)
    return shapes


HIST = MLRS.replace("Acquisitions/FeatureServer/1", "Sales_Historic/FeatureServer/4")
CASE_FIELDS = "BLM_PROD,CSE_DISP,CSE_TYPE_NR,CSE_NR,CSE_DISP_DT,PAT_NR"
EXCHANGES = [
    (MLRS, CASE_FIELDS, "1=1"),
    (HIST, CASE_FIELDS, "1=1"),
    (FS, "FID", "UPPER(Name) LIKE '%EXCHANG%'"),
]


def features(d):
    for r in d.get("features", []):
        if r.get("geometry"):
            yield sh.make_valid(sh.geometry.shape(r["geometry"])), r["properties"]


def sections(work, p):
    d = query(work, PLSS, "PLSSID,FRSTDIVNO,FRSTDIVTYP", p.bounds)
    return [(g, props) for g, props in features(d) if g.intersection(p).area > 0]


def cases(work, shapes):
    windows = {}
    for key, p in shapes.items():
        if p is None:
            continue
        polys = sections(work, p)
        if not polys:
            continue
        windows[key] = sh.union_all([g for g, _ in polys]).bounds
    jobs = {(url, fields, b, w) for b in windows.values() for url, fields, w in EXCHANGES}
    with ThreadPoolExecutor(6) as pool:
        out = list(pool.map(lambda args: query(work, *args), sorted(jobs)))
    print("cases", len(windows), len(jobs), Counter(x.get("error", "OK") for x in out), flush=True)
    return windows


def listing_sources():
    yield "docs/listings.json"
    for key in read(ROOT / "docs/shards/manifest.json")["countries"]["USA"]["shards"]:
        yield "docs/" + key
    for p in sorted((ROOT / "data/raw").glob("redfin*.json.gz")):
        yield str(p.relative_to(ROOT))


def number(x):
    try:
        return float(x)
    except (ValueError, TypeError):
        return None


def match(p, point, exact):
    distance = p.distance(point) if point is not None else None
    if exact:
        return "parcel_id", distance
    if distance is None or distance > 250:
        return None, distance
    return ("inside" if distance == 0 else "nearby"), distance


def dated(day):
    return not day or (date.fromisoformat(DAY) - date.fromisoformat(day)).days > 14


def sales(sites):
    history = read(ROOT / "data/history.json")
    cached = read(ROOT / "data/mt_parcels.json")
    records = {}
    sources = []
    for path in listing_sources():
        p = ROOT / path
        rows = json.loads(gzip.decompress(p.read_bytes())) if path.endswith(".gz") else read(p)
        counts = Counter()
        refresh = {}
        nonlistings = 0
        for r in rows:
            if r.get("cf") != "USA":
                continue
            url = r.get("u", "")
            domain = urlsplit(url).netloc
            if not domain or "google.com" in domain:
                nonlistings += 1
                continue
            h = history.get(url, {})
            day = h.get("last_seen")
            counts[domain] += 1
            refresh[domain] = max(refresh.get(domain, ""), day or "")
            parcel = (r.get("mt_parcel") or cached.get(url, {}).get("parcel") or {}).get("id")
            xy = tuple(number(r.get(key)) for key in ["lon", "lat"])
            key = (url, xy, parcel)
            row = records.setdefault(
                key,
                dict(
                    source=domain,
                    url=url,
                    price_usd=number(r.get("usd") or r.get("lp")),
                    acres=number(r.get("ac")) or None,
                    listing_type=r.get("tp"),
                    first_seen=h.get("first_seen", r.get("first_seen")),
                    last_seen=day,
                    stale_or_undated=dated(day),
                    files=[],
                ),
            )
            row["files"].append(path)
        # An ignored local build is dated by its filesystem refresh, not the commit.
        refreshed = (
            date.fromtimestamp(p.stat().st_mtime).isoformat()
            if path == "docs/listings.json"
            else subprocess.check_output(
                ["git", "log", "-1", "--format=%cs", BASE, "--", path], cwd=ROOT, text=True
            ).strip()
            or date.fromtimestamp(p.stat().st_mtime).isoformat()
        )
        sources.append(
            dict(
                file=path,
                refreshed=refreshed,
                stale=dated(refreshed),
                checked_on=DAY,
                sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                non_listing_links=nonlistings,
                domains=[
                    dict(
                        source=d,
                        rows=counts[d],
                        last_seen=refresh[d] or None,
                        stale_or_undated=dated(refresh[d]),
                    )
                    for d in sorted(counts)
                ],
            )
        )
        del rows
    points = []
    items = list(records.items())
    ids = defaultdict(set)
    for i, ((url, xy, parcel), r) in enumerate(items):
        points.append(sh.Point(xy) if None not in xy else None)
        if parcel:
            ids[parcel].add(i)
    tree = sh.STRtree(points)
    out = {}
    for s in sites:
        g = sh.make_valid(sh.geometry.shape(s["geometry"]))
        c = g.centroid
        f = Transformer.from_crs(
            4326, f"+proj=aeqd +lat_0={c.y} +lon_0={c.x} +datum=WGS84 +units=m", always_xy=True
        ).transform
        p = transform(f, g)
        ac = p.area / 4046.8564224
        exact = set().union(*(ids[x] for x in s["lots"])) if s["state"] == "MT" else set()
        matches = {}
        for i in sorted(set(tree.query(g.buffer(0.01))) | exact):
            kind, distance = match(
                p, transform(f, points[i]) if points[i] is not None else None, i in exact
            )
            if not kind:
                continue
            row = items[i][1]
            ratio = row["acres"] / ac if row["acres"] else None
            hit = dict(
                row,
                basis=kind,
                distance_m=distance,
                acreage_ratio=ratio,
                acreage_at_least_site=None if ratio is None else ratio >= 1,
            )
            url = row["url"]
            if url not in matches or (kind != "parcel_id", distance) < (
                matches[url]["basis"] != "parcel_id",
                matches[url]["distance_m"],
            ):
                matches[url] = hit
        n = sum(h["basis"] != "nearby" for h in matches.values())
        result = (
            "listed" if n else "nearby_listing_only" if matches else "no_listing_found_in_repo_sources"
        )
        out[s["id"]] = dict(
            result=result,
            listed_count=n,
            checked_on=DAY,
            radius_m=250,
            site_acres=ac,
            sources="data/snowrecon_us_sale_title/sources.json",
            matches=list(matches.values()),
        )
    return sources, out


def county(state, lot, area):
    if state == "MT":
        return {
            "06": "Gallatin",
            "25": "Madison",
            "49": "Park",
            "51": "Jefferson",
            "28": "Powell",
            "04": "Missoula",
            "43": "Broadwater",
            "47": "Meagher",
            "40": "Sweet Grass",
            "30": "Deer Lodge",
        }[lot[:2]]
    if state == "OR":
        return "Deschutes"
    return area.split(" · ")[-1][:-4]


def cite(url, status="checked", **data):
    return dict(url=url, checked_on=DAY, status=status, **data)


def legal(a):
    code = a["PLSSID"]
    return dict(
        plssid=code,
        meridian=code[2:4],
        township=code[4:9],
        range=code[9:14],
        section=a["FRSTDIVNO"],
        division_type=a["FRSTDIVTYP"],
    )


def layer(work, url, fields, p, where="1=1"):
    d = query(work, url, fields, p.bounds, where)
    return [(p.intersection(g), a) for g, a in features(d) if g.intersection(p).area > 0], d.get("error")


def public_pages():
    from bs4 import BeautifulSoup

    result = {}
    for url in (
        NOTICE,
        NCED,
        GLO,
        "https://www.fs.usda.gov/project/?project=56687",
        "https://www.fs.usda.gov/sopa/",
    ):
        try:
            r = requests.get(url, timeout=15)
            result[url] = dict(
                http=r.status_code,
                text=BeautifulSoup(r.content, "html.parser").get_text(" ", strip=True) if r.ok else "",
            )
        except requests.RequestException:
            result[url] = dict(http=None, text="")
    return result


PRODUCTS = {
    "FOREST SERVICE LAKE TAHOE BASIN": "USFS Lake Tahoe Basin",
    "FOREST SERVICE NEVADA & TOIYABE NATIONAL FOREST": "USFS Nevada & Toiyabe National Forest",
    "FOREST SERVICE CLARKE-MCNARY": "USFS Clarke-McNary",
    "FOREST SERVICE MISCELLANEOUS": "USFS miscellaneous",
    "FOREST SERVICE UNITED STATES DEPARTMENT OF AGRICULTURE ORGANIC ACT": "USFS Organic Act",
    "BANKHEAD JONES": "Bankhead-Jones",
    "PUBLIC LANDS FEDERAL LANDS POLICY MANAGEMENT ACT": "Federal Land Policy and Management Act (FLPMA)",
    "TITLE 32": "Title 32",
    "UNKNOWN": "Unknown product",
}


def overlaps(p, hits):
    """Union each product within a lot before measuring, even for repeated survey sections."""
    project = Transformer.from_crs(4326, 5070, always_xy=True).transform
    groups = defaultdict(list)
    for g, attrs in hits:
        if attrs["BLM_PROD"] != "CASH ENTRY" and g.intersection(p).area > 0:
            groups[attrs["BLM_PROD"]].append(g)
    if len(groups) > 1:
        groups["Combined footprint"] = [g for group in groups.values() for g in group]
    result = {}
    if not groups:
        return result

    def projected(g):
        return transform(project, sh.segmentize(g, 0.0001))

    lot = projected(p)
    lot_area = lot.area
    for name, shapes in groups.items():
        footprint = projected(sh.union_all(shapes))
        area = lot_area if footprint.covers(lot) else footprint.intersection(lot).area
        result[name] = dict(overlap_m2=area, lot_m2=lot_area, percent=100 * (area / lot_area))
    return result


def federal_lines(lots):
    groups = defaultdict(list)
    for lot in lots:
        for layer in lot["section_searches"]:
            for product, measure in layer.get("overlap_by_product", {}).items():
                groups[layer["url"], product].append((lot["lot"], measure, layer["records"]))
    lines = []
    for (url, product), rows in sorted(groups.items()):
        cases = {
            r["serial"]
            for _, _, records in rows
            for r in records
            if (r["product"] == product or product == "Combined footprint") and r["overlaps_lot"]
        }
        source = "Acquisitions" if url == MLRS else "Historic Sales"
        parts = []
        for lot, m, _ in rows:
            pct = m["percent"]
            share = "<0.01%" if pct < 0.01 else (">99.99%" if 99.99 < pct < 100 else f"{pct:.2f}%")
            parts.append(f"{lot} ({m['overlap_m2']:,.2f} m², {share})")
        lines.append(
            f"BLM MLRS {source} · {PRODUCTS.get(product, product)} · {len(cases)} case"
            + ("s" if len(cases) != 1 else "")
            + " mapped over "
            + ", ".join(parts)
            + "."
        )
    if lines:
        lines.append("Section maps can extend beyond the land conveyed. Present title unverified.")
    return lines


def history(work, state, lot, p, county_name, pages):
    surveyed = sections(work, p)
    if not surveyed:
        raise ValueError("No survey sections: " + lot)
    footprint = sh.union_all([g for g, _ in surveyed])
    rec = read(DATA / "recorders.json")[county_name]
    doc = dict(
        lot=lot,
        county=county_name,
        legal=cite(PLSS, divisions=[legal(a) for g, a in surveyed]),
        patents=cite(
            GLO,
            "not_checked",
            http=pages[GLO]["http"],
            reason="Public patent search unavailable without authentication",
            patent_type="unknown",
            reservations="unknown",
            accession=None,
        ),
        deeds=cite(
            rec,
            "not_available_public",
            reason="County recorder search required",
            link_kind="office directory" if "netronline" in rec else "recorder referral",
        ),
    )
    cases = []
    for url, fields, where in EXCHANGES:
        hits, err = layer(work, url, fields, footprint, where)
        records = []
        for g, a in hits:
            if url == FS:
                records.append(dict(archive_feature=a["FID"], decision="unknown"))
            else:
                dt = a["CSE_DISP_DT"]
                records.append(
                    dict(
                        serial=a["CSE_NR"],
                        product=a["BLM_PROD"],
                        status=a["CSE_DISP"],
                        patent_reference=a["PAT_NR"],
                        year=datetime.fromtimestamp(dt / 1000, timezone.utc).year if dt else None,
                        overlaps_lot=g.intersection(p).area > 0,
                    )
                )
        cases.append(
            cite(
                url,
                "not_checked" if err else "checked",
                scope="PLSS divisions",
                records=records,
                error=err,
            )
        )
        if url in (MLRS, HIST) and (areas := overlaps(p, hits)):
            cases[-1]["overlap_by_product"] = areas
    doc["section_searches"] = cases
    doc["exchange_history"] = "unknown"
    doc["usfs_decisions"] = cite(
        "https://www.fs.usda.gov/sopa/",
        "not_checked",
        reason="Archive search did not verify a decision",
        http=pages["https://www.fs.usda.gov/sopa/"]["http"],
    )
    if lot == "40111708101010000":
        u = "https://www.fs.usda.gov/project/?project=56687"
        doc["project_lead"] = cite(
            u,
            "not_checked",
            http=pages[u]["http"],
            project="South Crazy Mountains Land Exchange",
            source="docs/snowrecon_us/sweetgrass/sweetgrass.json",
            recorded_terms="unknown",
        )
    if state == "MT":
        page = pages[NOTICE]
        marker = "lands currently being considered for exchange"
        text = page["text"].lower().partition(marker)
        doc["trust"] = [
            cite(
                NOTICE,
                "checked" if text[1] else "not_checked",
                scope="Current county notices only",
                county_mention=county_name.lower() in text[2] if text[1] else None,
            )
        ]
    if state == "UT":
        doc["trust"] = []
        for name, suffix, fields in [
            ("Dingell", "FeatureServer", "status,parcel_no_id"),
            ("Recreation", "MapServer", "status,parcelnoid"),
        ]:
            url = SITLA + name + "/" + suffix + "/0"
            hits, err = layer(work, url, fields, p)
            doc["trust"].append(
                cite(
                    url,
                    "not_checked" if err else "checked",
                    scope="lot",
                    records=[a for _, a in hits],
                    error=err,
                )
            )
    hits, err = layer(work, PAD, "EHoldTyp,Date_Est,Des_Tp", p, "Category='Easement'")
    doc["easements"] = cite(
        PAD,
        "not_checked" if err else "checked",
        records=[
            dict(
                holder_class=a["EHoldTyp"] or "unknown",
                established=a["Date_Est"],
                recording_year="unknown",
            )
            for _, a in hits
        ],
        error=err,
    )
    doc["nced"] = cite(
        NCED,
        "not_checked",
        reason="No current recording index verified. PAD-US dates are establishment years only.",
        http=pages[NCED]["http"],
    )
    glo.enrich(doc)
    return doc, [g for g, _ in hits]


def percentage(s, polygons):
    path = DD / (s["id"] + ".json")
    if path.exists():
        d = read(path)
        pct = d.get("easement_pct", d.get("easements", {}).get("easement_pct"))
        if isinstance(pct, dict):
            pct = pct.get("value")
        if pct is not None:
            return pct, str(path.relative_to(ROOT))
    f = Transformer.from_crs(4326, 5070, always_xy=True).transform
    g = transform(f, sh.make_valid(sh.geometry.shape(s["geometry"])))
    return 100 * g.intersection(transform(f, sh.union_all(polygons))).area / g.area, PAD


AUDIT = "0f0ae374d8d2d01ecdf9255a421f9ec1dc72cd3b"


@lru_cache(None)
def prior_coverage():
    path = "data/snowrecon_us_evidence_gaps.json"
    d = read(ROOT / path)
    return {
        s["id"]: (
            s["diligence"]["easement_pct"],
            f"https://github.com/Horizon88/land-app/blob/{AUDIT}/{path}",
        )
        for s in d["sites"]
        if s.get("diligence", {}).get("easement_pct") is not None
    }


def line(record):
    sale = record["listing_match"]
    title = record["title_history"]
    n = sale["listed_count"]
    if n:
        result = f"{n} listing matches, availability unverified"
    elif sale["matches"]:
        result = f"{len(sale['matches'])} nearby listings only, closest {min(r['distance_m'] for r in sale['matches']):.2f} m"
    else:
        result = "No listing found in repo sources"
    pct = title["easement_pct"]
    share = "unknown" if pct is None else ("<0.01%" if 0 < pct < 0.01 else f"{pct:.2f}%")
    exchange = (
        "South Crazy Mountains exchange lead, recording unverified"
        if any("project_lead" in x for x in title["lots"])
        else "Exchange history unknown"
    )
    cash = any(
        r.get("product") == "CASH ENTRY" and r["overlaps_lot"]
        for x in title["lots"]
        for layer in x["section_searches"]
        for r in layer["records"]
    )
    return [
        f"{result} · {sale['checked_on']}. Sale status unknown.",
        *federal_lines(title["lots"]),
        ("MLRS cash-entry map overlap. " if cash else "")
        + f"{glo.summary(title['lots'])} {exchange}. Mapped easement share {share}. Recorder review required.",
    ]


def publish(work, sites, shapes, pages, source_data, start):
    src, listing = source_data
    sources = dict(
        base=BASE,
        checked_on=DAY,
        boundary_revision=BOUNDARY,
        listing_inputs=src,
        geometry_fallbacks={"MT": DNRC, "OR": OR},
        history="data/history.json",
        parcel_lookup="data/mt_parcels.json",
    )
    docs = {}
    cards = {}
    results = []
    for s in sites:
        key = s["id"]
        records = []
        polygons = []
        for lot in s["lots"]:
            pair = s["state"], lot
            if pair not in docs:
                docs[pair] = history(work, *pair, shapes[pair], county(*pair, s["area"]), pages)
            record, polys = docs[pair]
            records.append(record)
            polygons.extend(polys)
        pct, source = percentage(s, polygons)
        if source == PAD and key in prior_coverage():
            pct, source = prior_coverage()[key]
        if source == PAD and any(r["easements"]["status"] != "checked" for r in records):
            pct = None
        sale = listing[key]
        title = dict(
            checked_on=DAY,
            lots=records,
            easement_pct=pct,
            easement_source=source,
            listed_and_zero_mapped_overlap=sale["listed_count"] > 0 and pct == 0,
        )
        data = dict(listing_match=sale, title_history=title)
        save(DD / (key + ".title.json"), data)
        cards[key] = line(data)
        cases = {
            c["serial"]
            for r in records
            for l in r["section_searches"]
            for c in l["records"]
            if c.get("serial")
        }
        result = "Nearby only (" + str(len(sale["matches"])) + ")" if sale["matches"] else "None found"
        if sale["listed_count"]:
            result = f"Listed ({sale['listed_count']})"
        if title["listed_and_zero_mapped_overlap"]:
            result += " **Review**"
        refs = "Project 56687 unverified" if any("project_lead" in r for r in records) else "Unknown"
        if any(t.get("county_mention") for r in records for t in r.get("trust", [])):
            refs += " / DNRC county mention"
        refs += "".join("<br>" + text for text in federal_lines(records))
        share = "Unknown" if pct is None else f"{pct:.6g}%"
        origin = (
            "No lidar" if s["status"] == "no_lidar" else "R2 shadow" if key.startswith("R2-") else "1 m"
        )
        results.append(
            f"| [{key}](../snowrecon_us_due_diligence/{key}.title.json) | {len(records)} | {origin} | {result} | {glo.column(records)} | {refs} | {len(cases)} | {share} |"
        )
    save(CARDS, cards)
    (DATA / "sites.md").write_text(
        "# Sale and title indicators · "
        + DAY
        + "\n\n[Sources and limitations](README.md) · Fewest lots first. MLRS counts are distinct case serials in intersecting survey sections. They do not establish an exchange or transfer on the lot.\n\n| Layout | Lots | Basis | Repo listing | Patent / reservations | Exchange | MLRS cases | Mapped easements |\n|---|---:|---|---|---|---|---:|---:|\n"
        + "\n".join(results)
        + "\n"
    )
    sources["disk"] = dict(
        before=start,
        after=guard(work),
        scratch_bytes=sum(p.stat().st_size for p in work.glob("*")),
        gis_bytes=int((work / "meter").read_text()),
    )
    save(DATA / "sources.json", sources)
    print(len(cards), len(docs), Counter(v["result"] for v in listing.values()), sources["disk"])


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if work.is_relative_to(ROOT):
        raise ValueError("Use external scratch")
    work.mkdir(exist_ok=True)
    start = guard(work)
    sites = inventory()
    shapes = fetch(work)
    cases(work, shapes)
    publish(work, sites, shapes, public_pages(), sales(sites), start)
