"""Read public case identifiers and land classes only. No party fields."""

from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timezone
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
import snowrecon_sale_title as t
import snowrecon_glo as glo

HUB = "https://services1.arcgis.com/KbxwQRRfWyEYLgp4/arcgis/rest/services/"
ESTATE = {
    "MT": (
        HUB + "BLM_MT_SSME_Subsurface_Minerals_Polygon/FeatureServer/2",
        "PD_SUBSURFACE_RIGHTS,ACQ_SUBSURFACE_RIGHTS",
    ),
    "OR": (HUB + "BLM_OR_Subsurface_Rights_Polygon_Hub/FeatureServer/2", "SUBSURFACE_RIGHTS"),
    "UT": (
        "https://gis.blm.gov/utarcgis/rest/services/Lands/BLM_UT_Federal_Minerals/FeatureServer/0",
        "ALL_MIN,Oil_Gas,Coal,Oil_Shale,Potash_Pot,Sodium,Phosphate,Geo_Steam,Gilsonite,Unknown_",
    ),
}
ESTATE["WA"] = ESTATE["OR"]
FED = {
    k: t.MLRS.replace("Acquisitions/FeatureServer/1", suffix + "/FeatureServer/0")
    for k, suffix in [
        ("oil_gas", "Oil_and_Gas_Leases"),
        ("mining", "Mining_Claims_Not_Closed"),
        ("geothermal", "Geothermal_Leases"),
    ]
}
STATE = {
    "MT": (
        "https://services2.arcgis.com/DRQySz3VhPgOv7Bo/arcgis/rest/services/MMB_Oil_and_Gas_Active_Lease/FeatureServer/1",
        "AgreementNumber",
        "1=1",
    ),
    "ID": (
        "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/Land_Use_Activities/FeatureServer/14",
        "Code,Type,Status",
        "TypeGroup='Leases'",
    ),
    "UT": (
        "https://gis.trustlands.utah.gov/mapping/rest/services/Contracts_All_Energy_Minerals/FeatureServer/0",
        "classvalue,nbr,expiredt",
        "1=1",
    ),
}


def sites():
    rows = t.inventory()
    key = "FSE-291-ID-49468D04D3066FF9"
    ben = t.deck("docs/snowrecon_us/fs-edge/id-counties.json")[key]
    rows.append(dict(id=key, state="ID", lots=[ben["parcel"]], parts=[ben["geometry"]]))
    for key, row in t.deck("docs/snowrecon_us/owner-blocks/west/wa/layouts.json").items():
        if (t.DD / (key + ".json")).exists():
            rows.append(
                dict(
                    id=key,
                    state="WA",
                    lots=t.read(t.DD / (key + ".json"))["parcels"],
                    parts=row["parcel_shapes"],
                )
            )
    return rows


def window(p):
    c = p.centroid
    crs = f"+proj=aeqd +lon_0={c.x} +lat_0={c.y} +datum=WGS84 +units=m"
    project = Transformer.from_crs(4326, crs, always_xy=True).transform
    back = Transformer.from_crs(crs, 4326, always_xy=True).transform
    shape = transform(project, p)
    return transform(back, shape.buffer(1010)).bounds, project, shape


def queries(state, p):
    bounds, _, _ = window(p)
    for key, url in FED.items():
        yield key, (url, "CSE_NR,CSE_DISP,BLM_PROD" + ("" if key == "mining" else ",EFF_DT"), bounds)
    if state in ESTATE:
        yield "estate", (*ESTATE[state], p.bounds)
    if state in STATE:
        url, fields, where = STATE[state]
        yield "state", (url, fields, bounds, where)


def acquire(work):
    shapes = t.lots(work, sites())
    cash = {
        x["lot"]
        for k in t.read(t.DATA / "sites.json")
        for x in t.read(t.DD / (k + ".title.json"))["title_history"]["lots"]
        if x["patents"].get("records")
    }
    jobs = [
        ("plss", (t.PLSS, "PLSSID,FRSTDIVNO,FRSTDIVTYP", p.bounds))
        for (_, k), p in shapes.items()
        if k in cash
    ]
    jobs.extend(job for (st, k), p in shapes.items() for job in queries(st, p))

    def fetch(job):
        name, args = job
        return name, t.query(work, *args).get("error")

    counts = Counter()
    with ThreadPoolExecutor(5) as pool:
        for i, item in enumerate(pool.map(fetch, jobs)):
            counts[item] += 1
            if i % 75 == 0:
                print(i, len(jobs), counts, flush=True)
    print(counts)


CARDS = t.CARDS.with_name("subsurface.json")
# Transcribed from GLO Details, with 100 survey descriptions per page.
GRANTS = {
    "MT200080S0060E0-05": [
        ("13258166889599564615", "SER-358631", "1913-10-07", 1809, [(3, 1), (12, 12)])
    ],
    "MT200070S0060E0-01": [
        ("13258166889599564615", "SER-358631", "1913-10-07", 1809, [(3, 2), (11, 4)]),
        ("10924863857808667329", "SER-MTMTAA 005081", "1897-07-12", 570, [(3, 1)]),
    ],
}
PROJECT = Transformer.from_crs(4326, 5070, always_xy=True).transform


def survey(work, p, lot):
    areas = Counter()
    for g, a in t.sections(work, p):
        if a["FRSTDIVTYP"] == "SN":
            areas[a["PLSSID"] + "-" + a["FRSTDIVNO"]] += transform(PROJECT, g.intersection(p)).area
    section, area = areas.most_common(1)[0]
    matches = {
        s
        for r in lot["patents"]["records"]
        if r["status"] == "section match"
        for s in r["sections_in_common"]
    }
    if not matches.issubset(areas):
        raise ValueError("PLSS section changed")
    evidence = t.cite(
        t.PLSS,
        section=section,
        overlap_share=min(1., area / transform(PROJECT, p).area),
        section_m2=dict(areas),
        legacy_matches=sorted(matches),
        dominant_matches_legacy=section in matches,
    )
    if not matches:
        if section not in GRANTS:
            raise ValueError("New section requires GLO review")
        from urllib.parse import quote

        search = f"/search?q=*&meridians={section[2:4]}&townships={section[4:9]}&ranges={section[9:14]}&sections={section[-2:]}&documenttype=Patent&geostatecodes={section[:2]}&page=1&pageSize=25"
        evidence.update(
            status="glo_matched",
            search_url=glo.PORTAL + "?searchTerm=" + quote(search, safe="*"),
            records=[
                dict(
                    url=glo.link(None, id_),
                    accession=acc,
                    signed=date,
                    description_rows=n,
                    matching_rows_by_page_100=pages,
                    authority="July 2, 1864: Grant-RR Northern Pacific (13 Stat. 365)",
                    mineral_reservations="No",
                    us_reservations="No",
                    cancelled="No",
                )
                for id_, acc, date, n, pages in GRANTS[section]
            ],
        )
    return evidence


def estate(state, p, features, url):
    lot = transform(PROJECT, sh.segmentize(p, 0.0001))
    parts = []
    codes = set()
    unknown = set()
    for g, a in features:
        if not p.intersects(g):
            continue
        clip = lot.intersection(transform(PROJECT, sh.segmentize(g, 0.0001)))
        if clip.area <= 0:
            continue
        if state == "UT":
            flags = {k for k, v in a.items() if v == "X"}
            valid = flags - {"Unknown_"}
        else:
            flags = set(a.values()) - {None, "NON"}
            valid = flags & {"ALL", "ACQ", "O&G", "OGE", "GEO"}
        unknown.update(flags - valid)
        if valid:
            codes.update(valid)
            parts.append(clip)
    share = sh.union_all(parts).area / lot.area if parts else 0.0
    return t.cite(url, share=min(share, 1.0), codes=sorted(codes), unresolved_codes=sorted(unknown))


def activity(state, key, features, url, project, shape):
    rows = {}
    for g, a in features:
        if key == "state":
            if state == "ID" and (a["Status"] != "Active" or "Mineral" not in a["Type"]):
                continue
            serial = str(a.get("AgreementNumber") or a.get("Code") or a.get("nbr"))
            kind = {"MT": "Oil and gas", "ID": "Mineral Lease", "UT": "Energy and minerals"}[state]
            status = "Active" if state != "UT" else "contract status unverified"
            year = None
        else:
            status = a["CSE_DISP"]
            if status == "Closed":
                continue
            serial = a["CSE_NR"]
            kind = a["BLM_PROD"]
            year = (
                datetime.fromtimestamp(a["EFF_DT"] / 1000, timezone.utc).year
                if a.get("EFF_DT")
                else None
            )
        geom = transform(project, g)
        distance = shape.distance(geom)
        if distance > 1000:
            continue
        row = dict(
            serial=serial,
            type=kind,
            status=status,
            effective_year=year,
            distance_m=distance,
            overlaps_lot=shape.intersection(geom).area > 0,
        )
        if serial not in rows or (distance, not row["overlaps_lot"]) < (
            rows[serial]["distance_m"],
            not rows[serial]["overlaps_lot"],
        ):
            rows[serial] = row
    return t.cite(url, records=list(sorted(rows.values(), key=lambda r: r["serial"])), radius_m=1000)


def screen(work, state, lot, p):
    _, project, shape = window(p)
    sources = {}
    for key, args in queries(state, p):
        raw = t.query(work, *args)
        if raw.get("error"):
            sources[key] = t.cite(args[0], "not_checked", reason=raw["error"])
        elif key == "estate":
            sources[key] = estate(state, p, t.features(raw), args[0])
        else:
            sources[key] = activity(state, key, t.features(raw), args[0], project, shape)
    if "estate" not in sources:
        sources["estate"] = t.cite(
            "https://gis.blm.gov/" + state.lower() + "arcgis/rest/services",
            "not_checked",
            reason="No statewide federal mineral polygons located in the state BLM catalog",
        )
    if "state" not in sources:
        sources["state"] = t.cite(
            "https://www.arcgis.com/sharing/rest/search",
            "not_checked",
            reason="Outside MT, ID and UT lease review",
        )
    active = {
        r["serial"]
        for key in FED
        for r in sources[key].get("records", [])
        if r["status"] in ("Active", "Authorized")
    }
    share = sources["estate"].get("share")
    verdict = "active_federal_activity" if active else "split_estate" if share else "unknown"
    return dict(
        lot=lot,
        sources=sources,
        verdict=verdict,
        active_cases=len(active),
        basis=(
            "Mapped federal activity within 1 km"
            if active
            else (
                "Mapped federal mineral interest, BLM layer"
                if share
                else "No proof of private mineral title"
            )
        ),
    )


def reserved(lot, follow):
    records = [x for x in lot.get("patents", {}).get("records", []) if x["status"] == "section match"]
    records.extend(follow.get("records", []))
    flags = {r["mineral_reservations"] for r in records}
    return "yes" if "Yes" in flags else "no" if flags == {"No"} else "unknown"


def line(data):
    lines = []
    for x in data["subsurface"]:
        src = x["sources"]
        share = src["estate"].get("share")
        pct = (
            "unknown"
            if share is None
            else (
                "<0.01%"
                if 0 < share < 0.0001
                else ">99.99%" if 0.9999 < share < 1 else f"{share*100:.2f}%"
            )
        )
        label = {
            "active_federal_activity": "active federal activity",
            "split_estate": "possible split estate",
            "unknown": "title unknown",
        }[x["verdict"]]
        active = sorted(
            {
                key.replace("_", " ")
                for key in FED
                for r in src[key].get("records", [])
                if r["status"] in ("Active", "Authorized")
            }
        )
        n = str(x["active_cases"]) if all(src[k]["status"] == "checked" for k in FED) else "incomplete"
        state = "unknown" if src["state"]["status"] != "checked" else str(len(src["state"]["records"]))
        note = f"Minerals: {x['lot']} · {label}. Federal mineral map {pct}. Historic US mineral reservation flag {x['mineral_reserved_to_US']}. Within 1 km including the lot, federal cases {n}"
        if active:
            details = []
            for key in FED:
                for r in src[key].get("records", []):
                    if r["status"] in ("Active", "Authorized"):
                        where = "mapped on lot" if r["overlaps_lot"] else f"{r['distance_m']:.2f} m away"
                        details.append(f"{key.replace('_',' ')} {r['serial']} {where}")
            note += " (" + ", ".join(details) + ")"
        note += f", state lease records {state}."
        if "MMB_Oil" in src["state"]["url"]:
            note += " Montana state search covers oil and gas only."
        if src["estate"].get("unresolved_codes"):
            note += " Some mineral codes unresolved."
        follow = data.get("title_history", {}).get("plss_followup", {}).get(x["lot"])
        if follow and follow.get("records"):
            note += (
                f" GLO railroad grant section {follow['section']} ({100*follow['overlap_share']:.3f}% of lot), "
                + ", ".join(r["accession"] for r in follow["records"])
                + "."
            )
        elif follow and not follow["dominant_matches_legacy"]:
            note += " Historic match only in a smaller intersecting section."
        lines.append(note)
    return lines + [
        "Section maps and patent flags do not establish present mineral rights. Verify recorded instruments."
    ]


def publish(work):
    inventory = sites()
    shapes = t.lots(work, inventory)
    cache = {}
    cards = {}
    for s in inventory:
        path = t.DD / (s["id"] + ".title.json")
        doc = t.read(path) if path.exists() else {}
        history = doc.get("title_history", {})
        lots = {x["lot"]: x for x in history.get("lots", [])}
        doc["subsurface"] = []
        for lot in s["lots"]:
            key = (s["state"], lot)
            p = shapes[key]
            if key not in cache:
                cache[key] = screen(work, *key, p)
            follow = {}
            if lots.get(lot, {}).get("patents", {}).get("records"):
                follow = survey(work, p, lots[lot])
                history.setdefault("plss_followup", {})[lot] = follow
            doc["subsurface"].append(
                dict(cache[key], mineral_reserved_to_US=reserved(lots.get(lot, {}), follow))
            )
        t.save(path, doc)
        cards[s["id"]] = line(doc)
    t.save(CARDS, cards)
    print(len(cards), len(cache), Counter(x["verdict"] for x in cache.values()))


if __name__ == "__main__":
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    t.guard(work)
    acquire(work)
    publish(work)
