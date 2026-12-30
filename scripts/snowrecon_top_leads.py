"""Original layouts only. Run from repository root with a fresh scratch directory."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import snowrecon_dd_west as dw
import requests
import fiona
import snowrecon_subsurface as sub
from urllib.parse import urlsplit
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
import snowrecon_sale_title as t
import snowrecon_owner_blocks_west as west
import snowrecon_easement_wa as ce
import snowrecon_access_rights as rights
from snowrecon_neighbour_evidence import travel

IDS = [
    "UT-SUMMIT-PP-59--PP-67-A-X",
    "UT-CACHE-16-086-0001--16-086-0009",
    "UT-MORGAN-00-0000-2053--00-0000-2111",
    "UT-MORGAN-00-0000-0958--00-0082-5430",
    "UT-MORGAN-00-0001-1302",
    "UT-WEBER-230640002--230790001",
    "NV-ELKO-7070007-7080091",
    "FSE-12-MT-60E3C205A81184DA",
    "FSE-13-MT-40F05849CEF88824",
    "FSE-6-MT-13EA6937E34E8E9D",
    "FSE-40-MT-9E932E6F128AC778",
    "FSE-359-ID-5670D8949325050E",
]
RULE = "cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9"
DD = Path("data/snowrecon_us_due_diligence")
OUT = Path("docs/snowrecon_us/top-leads")
PLSS = t.PLSS[:-1] + "3"
SMA = "https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_SMA_Cached_with_PriUnk/MapServer/1"
read = t.read


def pinned(rev, path):
    return json.loads(subprocess.check_output(["git", "show", rev + ":" + path]))


def dd(k):
    return read(DD / (k + (".access.json" if k.startswith("FSE-") else ".json")))


def route(k):
    j = dd(k)
    w = j["winter_road_evidence"]
    return (
        w,
        w.get("path")
        or j.get("winter")
        or j["winter_access"].get("path")
        or j["winter_access"],
    )


def jobs(r, geom):
    k = r["id"]
    state = r["state"]
    for lot in r["lots"]:
        bounds = geom[state, lot].bounds
        yield lot, "survey", (
            PLSS,
            "PLSSID,FRSTDIVNO,SECDIVTYP,QSEC,QQSEC,GOVLOT,SECDIVNO,SECDIVLAB",
            bounds,
        )
        for name, (url, fields, where) in zip(
            ["acquisitions", "sales", "forest_exchange"], t.EXCHANGES
        ):
            yield lot, name, (url, fields, bounds, where)
    bounds = sh.union_all([geom[state, x] for x in r["lots"]]).bounds
    yield k, "nced", (ce.NCED, "unique_id,eholdtype", bounds)
    if state == "MT":
        yield k, "state", (ce.STATE, "OBJECTID,EaseDate,GISAcreage", bounds)


def collect(work):
    t.guard(work)
    sites = [s for s in t.inventory() if s["id"] in IDS]
    assert len(sites) == 12
    geom = t.lots(work, sites)
    assert all(geom.values())
    tasks = [j for s in sites for j in jobs(s, geom)]
    with ThreadPoolExecutor(5) as pool:
        for (k, n, args), d in zip(
            tasks, pool.map(lambda a: t.query(work, *a[2]), tasks)
        ):
            if "error" in d:
                print(k, n, d["error"], flush=True)
    print("bytes", (work / "meter").read_text(), flush=True)
    return sites, geom


def parcel(r):
    st = r["state"]
    if st == "MT":
        return t.DNRC, "PARCELID,PropType"
    if st == "NV":
        return west.URLS["NV"], "APN,County"
    if st == "ID":
        return west.URLS["ID-Boundary"], "parcel_id"
    return west.URLS["UT-" + r["county"]], "PARCEL_ID,OWN_TYPE"


def corridor(r):
    w, path = route(r["id"])
    g = sh.union_all([sh.LineString(s["line"]) for s in path["segments"]])
    yield "MLRS", (*rights.MAPS["row"], g.bounds)
    for seg in path["segments"]:
        coords = seg["line"]
        for i in range(0, len(coords) - 1, 100):
            yield "parcel", (
                *parcel(r),
                sh.LineString(coords[i : i + 101]).buffer(0.00002).bounds,
            )


def baseline():
    return {
        x["id"]: x
        for x in pinned(RULE, "data/snowrecon_us_rule6.json")["sites"]
        if x["id"] in IDS
    }


def archive(work):
    p = work / "UT.zip"
    if p.exists():
        return
    t.guard(work)
    with requests.get(dw.PAD_URLS["UT"], stream=True, timeout=65) as resp:
        resp.raise_for_status()
        with (work / "UT.part").open("wb") as out:
            for chunk in resp.iter_content(1024**2):
                if out.tell() > 180 * 1024**2 or shutil.disk_usage(
                    "."
                ).free < 5 * 2**30 + len(chunk):
                    raise RuntimeError("disk")
                out.write(chunk)
    (work / "UT.part").rename(p)


def surface(work, r):
    if (work / (r["id"] + ".sma")).exists():
        return read(work / (r["id"] + ".sma"))
    bounds = next(corridor(r))[1][2]
    return t.query(work, SMA, "ADMIN_AGENCY_CODE", bounds)


def sma_features(work, r):
    bounds = next(corridor(r))[1][2]
    field = "ADMIN_AGENCY_CODE"
    target = work / (r["id"] + ".sma")
    if target.exists():
        return read(target)
    t.guard(work)
    try:
        with requests.get(
            SMA + "/query",
            params=dict(
                f="json",
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                returnGeometry="false",
                outFields="OBJECTID",
                where="1=1",
                spatialRel="esriSpatialRelIntersects",
            ),
            stream=True,
            timeout=25,
        ) as resp:
            info = json.loads(resp.raw.read(262144, decode_content=True))
        if info.get("exceededTransferLimit"):
            return {"error": "partial"}
        features = []
        for obj in info["features"]:
            oid = int(obj["attributes"]["OBJECTID"])
            path = work / ("sma-" + str(oid))
            if not path.exists():
                t.guard(work)
                with requests.get(
                    SMA + "/query",
                    params=dict(
                        f="geojson",
                        objectIds=oid,
                        returnGeometry="true",
                        outFields=field,
                        outSR=4326,
                    ),
                    stream=True,
                    timeout=45,
                ) as resp:
                    resp.raise_for_status()
                    raw = bytearray()
                    for chunk in resp.iter_content(65536):
                        meter = work / "meter"
                        n = int(meter.read_text()) + len(chunk)
                        if n > 275 * 1024**2 or shutil.disk_usage(
                            "."
                        ).free < 5 * 2**30 + len(raw) + len(chunk):
                            raise ValueError("guard")
                        meter.write_text(str(n))
                        raw.extend(chunk)
                    (f,) = json.loads(raw)["features"]
                    path.write_bytes(raw)
            (f,) = read(path)["features"]
            p = sh.clip_by_rect(
                sh.geometry.shape(f["geometry"]), *sh.box(*bounds).buffer(0.0002).bounds
            )
            if not p.is_empty:
                features.append(
                    dict(
                        geometry=sh.geometry.mapping(p),
                        properties={field: f["properties"][field]},
                    )
                )
        result = dict(features=features)
        t.save(target, result)
        return result
    except (ValueError, KeyError, requests.RequestException):
        return {"error": "pending_retry"}


PADS = {
    "UT": "UT.zip",
    "MT": "mtid-gaps/mt/mt.zip",
    "NV": "truckee/NV.zip",
    "ID": "payette/PADUS4_0_State_ID_GDB.zip",
}


def pad(work, state, kind, p):
    archive = (work.parent if state == "UT" else dw.CACHE) / PADS[state]
    file = "/vsizip/" + str(archive.resolve()) + "/PADUS4_0_State" + state + ".gdb"
    fields = ["EHoldTyp"] if kind == "Easement" else ["Own_Type", "Mang_Name"]
    with fiona.open(
        file, layer="PADUS4_0" + kind + "_State_" + state, include_fields=fields
    ) as ds:
        proj = Transformer.from_crs(4326, ds.crs, always_xy=True).transform
        inv = Transformer.from_crs(ds.crs, 4326, always_xy=True).transform
        box = transform(proj, p).envelope.buffer(50)
        for feat in ds.filter(bbox=box.bounds):
            g = sh.make_valid(
                sh.clip_by_rect(sh.geometry.shape(feat.geometry), *box.bounds)
            )
            if not g.is_empty:
                yield transform(inv, g), dict(feat.properties)


def area(g):
    return transform(sub.PROJECT, sh.segmentize(g, 0.0001)).area


def ce_check(poly, hits):
    parts = []
    holders = set()
    for g, a in hits:
        clip = poly.intersection(g)
        if clip.area > 0:
            parts.append(clip)
            code = a.get("EHoldTyp") or a.get("eholdtype")
            holders.add(
                code
                if code in ("NGO", "FED", "STAT", "LOC", "TRIB", "PVT", "JNT")
                else "unknown"
            )
    union = sh.union_all(parts)
    return dict(
        status="checked",
        pct=100 * area(union) / area(poly) if parts else 0,
        holder_class=sorted(holders),
        geometry=sh.geometry.mapping(union) if parts else None,
    )


def land_classes(codes):
    classes = set(codes) - {"unknown"}
    return next(iter(classes)) if len(classes) == 1 else "unknown"


def chain(work, r):
    k = r["id"]
    w, path = route(k)
    lines = [sh.LineString(x["line"]) for x in path["segments"]]
    layers = {}
    retries = set()
    for typ, args in corridor(r):
        d = t.query(work, *args)
        if d.get("error"):
            retries.add(urlsplit(args[0]).hostname)
        for g, a in t.features(d):
            if typ == "MLRS":
                if not rights.case_type(a) or a["CSE_DISP"] != "Authorized":
                    continue
                code = a["CSE_NR"]
            else:
                if r["state"] == "NV" and a["County"] != "Elko":
                    continue
                code = str(a[args[1].split(",")[0]] or "").strip()
                if not re.fullmatch(r"(?=.*\d)[0-9A-Z-]{3,40}", code):
                    continue
                if (
                    a.get("PropType") in ("Exempt Property", None)
                    and r["state"] == "MT"
                ):
                    layers["uncertain", code, g] = True
            layers[typ, code, g] = True
    footprint = sh.union_all(lines)
    for g, a in pad(work, r["state"], "Fee", footprint):
        code = {"USFS": "USFS", "BLM": "BLM", "SFW": "state"}.get(
            a["Mang_Name"], "state" if a["Own_Type"] == "STAT" else "unknown"
        )
        layers["land", code, g] = True
    surface_data = surface(work, r)
    if surface_data.get("error"):
        surface_data = sma_features(work, r)
    if surface_data.get("error"):
        retries.add(urlsplit(SMA).hostname)
    for g, a in t.features(surface_data):
        code = {
            "USFS": "USFS",
            "BLM": "BLM",
            "PVT": "private",
            "STATE": "state",
            "STATEOTH": "state",
            "ST": "state",
        }.get(a["ADMIN_AGENCY_CODE"], "unknown")
        layers["land", code, g] = True
    fwd = Transformer.from_crs(
        4326, 32601 + int((lines[0].coords[0][0] + 180) // 6), always_xy=True
    ).transform
    spans = []
    for i, raw in enumerate(lines):
        line = transform(fwd, raw)
        assert line.is_simple
        cuts = {0.0, line.length}
        overlaps = []
        for kind, code, g in layers:
            if not g.intersects(raw):
                continue
            poly = sh.make_valid(
                transform(fwd, sh.clip_by_rect(g, *raw.buffer(0.002).bounds))
            )
            for piece in sh.get_parts(line.intersection(poly)):
                if piece.geom_type != "LineString" or not piece.length:
                    continue
                lo, hi = sorted(
                    line.project(sh.Point(piece.coords[j])) for j in (0, -1)
                )
                cuts.update((lo, hi))
                overlaps.append((lo, hi, kind, code))
        for j, s in enumerate(w["segments"]):
            if s.get("path_index") != i:
                continue
            start = s["start_fraction"] * line.length
            end = s["end_fraction"] * line.length
            bounds = sorted({start, end, *(x for x in cuts if start < x < end)})
            for lo, hi in zip(bounds, bounds[1:]):
                active = defaultdict(set)
                for a, b, kind, code in overlaps:
                    if a <= (lo + hi) / 2 <= b:
                        active[kind].add(code)
                lots = sorted(active["parcel"])
                land = land_classes(active["land"]) if len(lots) == 1 else "unknown"
                if land == "private" and active["uncertain"]:
                    land = "unknown"
                refs = sorted(active["MLRS"])
                spans.append(
                    dict(
                        segment=j,
                        length_m=s["length_m"] * (hi - lo) / (end - start),
                        lots=lots,
                        land=land,
                        cases=refs,
                        rights=(
                            "not_queryable" if refs or retries else "no_record_found"
                        ),
                        winter=s["winter"],
                    )
                )
    if path.get("boundary_gap_m"):
        spans.insert(
            0,
            dict(
                segment=0,
                length_m=path["boundary_gap_m"],
                lots=[],
                land="unknown",
                cases=[],
                rights="not_queryable",
                winter="unknown",
            ),
        )
    assert abs(sum(s["length_m"] for s in spans) - w["total_m"]) < 0.01
    return dict(
        total_m=w["total_m"],
        crossings=spans[::-1],
        legal=dd(k)["legal_access"]["status"],
        winter=w["status"],
        pending_retry=sorted(retries),
        source=str(DD / (k + (".access.json" if k.startswith("FSE") else ".json"))),
        parcel_layer=parcel(r)[0],
        mlrs=rights.MAPS["row"][0],
        surface=SMA,
    )


UT_CE = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Utah_Conservation_Easements/FeatureServer/0"
OWNER = "4a00bdfc0df5e01fdf447b317704856f5baab0b7"
CLUB = "operating resort or private club land"
PENDING = "pending (owned elsewhere)"


def resort(k):
    statuses = set(
        re.findall(
            r'\["' + re.escape(k) + r'", "([^"]+)", (?:false|true)\]',
            Path("docs/snowrecon_us/land-screen.js").read_text(),
        )
    )
    if CLUB in statuses:
        return CLUB
    if "owner not checked" in statuses:
        return "owner not checked"
    if statuses == {"no resort or club evidence"}:
        return "no resort or club evidence"
    return PENDING


def title(lot, p, prior, results):
    history = prior["title_history"]
    survey = []
    for g, a in t.features(results[lot, "survey"]):
        clip = p.intersection(g)
        if clip.area:
            survey.append(
                dict(
                    section=a["PLSSID"] + "-" + a["FRSTDIVNO"],
                    division=a["SECDIVNO"],
                    label=a["SECDIVLAB"],
                    quarter=a["QSEC"],
                    aliquot=a["QQSEC"],
                    govlot=a["GOVLOT"],
                    m2=area(clip),
                )
            )
    sections = {s["section"] for s in survey}
    patents = [
        dict(url=x["url"], minerals=x["mineral_reservations"])
        for x in history["patents"].get("records", [])
        if x["status"] == "section match"
        and sections.intersection(x["sections_in_common"])
    ]
    exchanges = {}
    for n, job in zip(["acquisitions", "sales", "forest_exchange"], t.EXCHANGES):
        obj = results[lot, n]
        exchanges[n] = dict(
            url=job[0],
            intersections=(
                None
                if obj.get("error")
                else sum(g.intersection(p).area > 0 for g, _ in t.features(obj))
            ),
        )
    minerals = prior["subsurface"]["sources"]
    share = minerals["estate"].get("share")
    return dict(
        survey=survey,
        plss=PLSS,
        patent_search=history["patents"]["url"],
        section_only=patents,
        patent_terms="unknown",
        deed=history["deeds"]["status"],
        recorder=history["deeds"]["url"],
        exchange=exchanges,
        exchange_terms="unknown",
        state_search=[
            {a: x[a] for a in ("status", "url", "county_mention") if a in x}
            | dict(matches=len(x["records"]) if "records" in x else None)
            for x in history["trust"]
        ],
        mineral_share=share,
        mineral_pct=None if share is None else 100 * share,
        subsurface={
            n: dict(
                url=x.get("url"),
                status=x["status"],
                active_overlap=(
                    any(
                        y.get("overlaps_lot")
                        and y.get("status") in ("Active", "Authorized")
                        for y in x.get("records", [])
                    )
                    if x["status"] == "checked" and n != "estate"
                    else None
                ),
            )
            for n, x in minerals.items()
        },
    )


def easements(work, r, poly, results):
    k = r["id"]
    st = r["state"]
    layers = {"nced": (ce.NCED, results[k, "nced"])}
    if st == "MT":
        layers["state"] = (ce.STATE, results[k, "state"])
    if st == "UT":
        layers["state"] = (UT_CE, t.query(work, UT_CE, "OBJECTID", poly.bounds))
    out = {}
    for name, (url, d) in layers.items():
        out[name] = dict(
            url=url,
            **(
                ce_check(poly, t.features(d))
                if not d.get("error")
                else dict(status="pending_retry", host=urlsplit(url).hostname, pct=None)
            ),
        )
    if "state" not in out:
        q = "orgid:1cvrwLhZRFh3okEF" if st == "ID" else "Nevada"
        out["state"] = dict(
            status="no verified statewide layer",
            pct=None,
            url="https://www.arcgis.com/sharing/rest/search?q="
            + q
            + "%20title:easements%20type:%22Feature%20Service%22&num=100&f=json",
        )
    out["pad"] = dict(
        url=dw.PAD_URLS.get(
            st, dw.PAD + "35%2F56%2F75%2F3556758d9b72252542ceda0b5ec6bace2a8ee917"
        ),
        **ce_check(poly, pad(work, st, "Easement", poly)),
    )
    return out


def holder_classes(url, poly):
    # Only classify matching features in memory. Never cache this response.
    field = "EaseHolder" if url == ce.STATE else "EASE_HOLD"
    if shutil.disk_usage(".").free < 5 * 2**30:
        raise RuntimeError("disk guard")
    try:
        with requests.get(
            url + "/query",
            params=dict(
                f="geojson",
                geometry=",".join(map(str, poly.bounds)),
                geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects",
                inSR=4326,
                outSR=4326,
                outFields=field,
                returnGeometry="true",
            ),
            stream=True,
            timeout=20,
        ) as response:
            data = json.loads(response.raw.read(4 * 1024**2, decode_content=True))
        labels = set()
        for g, a in t.features(data):
            if not g.intersection(poly).area:
                continue
            raw = (a.get(field) or "").upper()
            label = "unknown"
            for pattern, code in [
                (
                    r"\b(LAND TRUST|CONSERVANCY|FOUNDATION|LAND CONSERVATION|LAND ALLIANCE)\b",
                    "NGO",
                ),
                (r"\b(USDA|USFS|UNITED STATES|NRCS)\b", "FED"),
                (r"\b(COUNTY|CITY|MUNICIPAL)\b", "LOC"),
                (r"\b(STATE OF|FWP|DWR|FISH AND WILDLIFE|FISH, WILDLIFE)\b", "STAT"),
            ]:
                if re.search(pattern, raw):
                    label = code
                    break
            labels.add(label)
        return sorted(labels) or ["unknown"]
    except (ValueError, requests.RequestException):
        return ["unknown"]


def packet(k, r, a):
    county = r["county"]
    name = county.lower() + "_roads.md"
    dest = Path("docs/snowrecon_records_requests") / name
    if county in ("Summit", "Weber"):
        sections = sorted(
            {x for seg in route(k)[0]["segments"] for x in seg.get("sections", [])}
        )
        dest.write_text(
            f"""# DRAFT ONLY — unsent

To the {county} County road department and records office, Utah

Please confirm the accepted road alignment, public travel rights, recorded
easements, gates and winter service limits on the approach below. Please
provide the adoption map and last maintained point. Omit personal details
and quote any fees before processing.

## {k}

Parent lots {' + '.join(r['lots'])}. The mapped approach totals {a['total_m']} m
including any unmapped gap. The [crossing record](../snowrecon_us/top-leads/{k}.json)
runs from the outside road toward the parcel.

Survey references {' · '.join(sections)}.
"""
        )
    assert k in dest.read_text()
    return name


def easement_source(layers):
    """Use the largest measured single layer for both the map and its caption."""
    measured = [k for k, v in layers.items() if v["pct"] is not None]
    key = max(measured, key=lambda k: layers[k]["pct"])
    sources = {
        "pad": "PAD-US 4.0",
        "nced": "NCED",
        "state": "Utah Conservation Easements (UGRC)"
        if layers["state"]["url"] == UT_CE else "Montana Conservation Easements",
    }
    label = sources[key] if layers[key]["pct"] else ", ".join(sources[k] for k in measured)
    return layers[key], label


def easement_display(layers):
    layer, source = easement_source(layers)
    pct = layer["pct"]
    if pct:
        holder = ", ".join(layer["holder_class"])
        line = (f"Mapped conservation easement · {pct}% of the site in amber · "
                f"{source} · holder class {holder}. Recorded terms unverified.")
        if pct >= 80:
            line += " Coverage this extensive likely restricts development."
    else:
        line = f"No mapped easement overlap in {source}. Recorded terms unknown."
    if layers["state"]["pct"] is None:
        line += " State layer unverified."
    return layer, line


def build(root):
    # Both upstream modules are pinned to #411. See top-leads/README.md.
    import rule6

    work = root / "queries"
    sites, geoms = collect(work)
    history = read(Path("data/snowrecon_us_benewah_title.json"))
    owners = pinned(OWNER, "docs/snowrecon_us/owner-travel.json")
    rows = baseline()
    original = {
        x["id"]: x
        for x in pinned(RULE, "data/snowrecon_us_lead_verdicts.json")["sites"]
    }
    access = read(Path("docs/snowrecon_access.json"))
    OUT.mkdir(parents=True, exist_ok=True)
    cards = {}
    inputs = {}
    for site in sites:
        k = site["id"]
        r = rows[k]
        st = r["state"]
        assert set(site["lots"]) == set(r["lots"]) == set(history["sites"][k])
        results = {(x, n): t.query(work, *args) for x, n, args in jobs(site, geoms)}
        lots = {
            l: title(l, geoms[st, l], history["lots"][l], results) for l in r["lots"]
        }
        poly = sh.union_all([geoms[st, l] for l in lots])
        layers = easements(work, r, poly, results)
        if layers["state"]["pct"]:
            layers["state"]["holder_class"] = holder_classes(
                layers["state"]["url"], poly
            )
        pct = max(v["pct"] for v in layers.values() if v["pct"] is not None)
        a = chain(work, r)
        assert a["total_m"] == route(k)[0]["total_m"]
        listing = read(DD / (k + ".title.json"))["listing_match"]
        assert listing["result"] == "no_listing_found_in_repo_sources"
        owner = owners.get(k, {}).get("owner_type", r["checks"]["owner type"]["value"])
        if owner == "ranch_entity":
            owner = "ranch or agricultural entity"
        count = owners.get(k, {}).get("owners_count")
        km = travel(access, k)
        assert km == r["travel_km"]
        assert all(z["survey"] for z in lots.values())
        status = resort(k)
        checks = {}
        for field, value, urls in [
            ("owner type", owner, [parcel(r)[0]]),
            (
                "deed and exchange limits",
                "unknown",
                [x["recorder"] for x in lots.values()],
            ),
            (
                "conservation easements",
                "mapped overlap" if pct else "zero mapped overlap",
                [x["url"] for x in layers.values()],
            ),
            ("legal access", "unknown", [a["mlrs"]]),
            (
                "winter road",
                "unknown",
                [
                    "https://github.com/Horizon88/land-app/blob/1d6f3205e062fe359581066a99107330cb35b9ba/"
                    + a["source"]
                ],
            ),
            (
                "sale status",
                "unknown",
                [
                    "https://github.com/Horizon88/land-app/blob/1d6f3205e062fe359581066a99107330cb35b9ba/"
                    + listing["sources"]
                ],
            ),
        ]:
            checks[field] = dict(value=value, checked=True, sources=sorted(set(urls)))
        changes = dict(checks=checks, resort=status, easement_pct=pct, travel_km=km)
        after = rule6.verdict({**original[k], **r, **changes}, True)
        inputs[k] = dict(**changes, lots=r["lots"], before=r["aligned"], after=after)
        draft = packet(k, r, a)
        pending = {}
        for l, lot in lots.items():
            if not lot["section_only"]:
                pending[l + "/patent"] = "glorecords.blm.gov"
            for layer, src in lot["subsurface"].items():
                if src["status"] != "checked":
                    pending[l + "/" + layer] = urlsplit(src["url"]).hostname
            for src in lot["state_search"]:
                if src["status"] != "checked":
                    pending[l + "/state_exchange"] = urlsplit(src["url"]).hostname
        evidence = dict(
            id=k,
            pending_retry=pending,
            checked_on="2026-12-30",
            lots=lots,
            owners_count=count,
            easements=layers,
            access=a,
            county_packet=draft,
            listing={
                x: listing[x] for x in ("result", "checked_on", "sources", "radius_m")
            },
            **changes,
        )
        t.save(OUT / (k + ".json"), evidence)
        unknown = sum(x["length_m"] for x in a["crossings"] if x["winter"] == "unknown")
        mineral = " · ".join(
            l
            + " "
            + ("unknown" if v["mineral_pct"] is None else str(v["mineral_pct"]) + "%")
            for l, v in lots.items()
        )
        strongest, ce_line = easement_display(layers)
        if status == CLUB:
            ce_line = "Reject · operating resort or private club land. " + ce_line
        cards[k] = dict(
            overlap=[strongest["geometry"]] if pct else [],
            lines=[
                f"Owner class · {owner}. Resort screen · {status}.",
                ce_line,
                f"Federal mineral overlap · {mineral}. Deed, patent and exchange limits unknown.",
                f'Winter service unknown on {unknown} m of {a["total_m"]} m. Legal access unverified. A mapped road does not establish rights.',
                f'Sale unknown · no match in checked sources on {listing["checked_on"]}.',
            ],
        )
        print(k, after, pct, unknown, flush=True)
    t.save(OUT / "cards.json", cards)
    t.save(OUT / "inputs.json", inputs)


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    work = root / "queries"
    work.mkdir(parents=True, exist_ok=True)
    t.guard(work)
    if not (root / "UT.zip").exists():
        archive(root)
    build(root)
