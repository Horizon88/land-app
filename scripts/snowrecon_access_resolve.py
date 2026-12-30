"""Replay a read-only public records check from the 30 December snapshots."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import snowrecon_access_rights as a
from shapely.geometry import LineString, shape
from shapely.ops import substring, transform, unary_union

DATE = "2026-12-30"
DRAFT = a.ROOT / "docs/snowrecon_records_requests"
ROAD = "https://gisp.itd.idaho.gov/server/rest/services/GDWarehouse/LocalRoadInventory/MapServer/1"
COUNTIES = ["Benewah", "Missoula", "Meagher", "Rich", "Boundary", "Boundary"]
PAGES = [
    (
        "https://benewahcountyid.gov/wp-json/wp/v2/pages?slug=public-works&_fields=content",
        "Public Works describes three districts. No segment plow list, priority or closure in the page.",
    ),
    (
        "https://www.missoulacounty.gov/government/public-works/road-division/",
        "HTTP 403. County inventory does not resolve the approach.",
    ),
    (
        "https://www.meagherco.org/road-department",
        "Connection failed. County inventory does not establish winter service.",
    ),
    (
        "https://www.richcountyut.org/road-department/",
        "TLS check failed. State seasonal closure retained separately.",
    ),
    (
        "https://boundarycountyid.org/departments/road-bridge/road-bridge-winter-operations/",
        "Seven maintenance areas. General dispatch policy does not extend mapped assignments.",
    ),
]


def fetch(work):
    """GET only. Download no party fields, and abort before writing unexpected fields."""
    import requests

    def query(name, endpoint, fields, **params):
        response = requests.get(
            endpoint + "/query",
            params=dict(f="geojson", outSR=4326, outFields=",".join(fields), **params),
            timeout=45,
        )
        response.raise_for_status()
        data = response.json()
        for feature in data["features"]:
            if set(feature["properties"]) != set(fields):
                raise ValueError("Unexpected public schema")
        a.save(work / (name + ".geo"), data)

    def envelope(geom):
        return {
            "geometry": ",".join(map(str, geom.bounds)),
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
        }

    for i, k in enumerate(a.TOP):
        if k not in a.IDS:
            continue
        record = a.read(a.filename(k))
        line = LineString(
            [
                xy
                for s in record["winter_road_evidence"]["path"]["segments"]
                for xy in s["line"]
            ]
        )
        query(
            "road" + str(i),
            ROAD,
            ["OBJECTID", "LRI_Jurisdiction_Primary"],
            **envelope(line.buffer(0.001)),
        )
        for source in ("row", "acq"):
            codes = [
                c
                for c, v in record["legal_access"]["cases"].items()
                if v["source"] == source and v["disposition"] == "Authorized"
            ]
            if codes:
                query(
                    source + str(i),
                    a.MAPS[source][0],
                    [
                        "OBJECTID",
                        "CSE_NR",
                        "CSE_TYPE_NR",
                        "BLM_PROD",
                        "CSE_DISP",
                        "CSE_DISP_DT",
                    ],
                    where="CSE_NR IN ('" + "','".join(codes) + "')",
                )
    area = shape(features(work, "acq0")[0]["geometry"])
    query("sections", a.MAPS["plss"][0], ["FRSTDIVID"], **envelope(area))


def features(work, name):
    data = a.read(work / (name + ".geo"))
    if data.get("exceededTransferLimit") or (data.get("properties") or {}).get(
        "exceededTransferLimit"
    ):
        raise ValueError("Incomplete source")
    return data["features"]


def inventory(work, i, w):
    project = a.proj(32611)[0]
    roads = features(work, "road" + str(i))
    code = 50 if i == 0 else 110
    network = []
    for f in roads:
        p = f["properties"]
        if p["LRI_Jurisdiction_Primary"] != code:
            raise ValueError("Check district")
        network.append(
            (p["OBJECTID"], transform(project, shape(f["geometry"])).buffer(15))
        )
    for s in w["segments"]:
        if "path_index" not in s or s["jurisdiction"] == "state highway":
            continue
        line = transform(
            project, LineString(w["path"]["segments"][s["path_index"]]["line"])
        )
        part = substring(line, s["start_fraction"], s["end_fraction"], normalized=True)
        hits = [(id_, g) for id_, g in network if g.intersects(part)]
        s["itd_screen"] = {
            "primary_code": code if hits else None,
            "object_ids": sorted(k for k, g in hits),
            "within_15m": part.intersection(unary_union([g for _, g in hits])).length
            if hits
            else 0,
        }
    w["sources"]["local_inventory"] = {
        "url": ROAD,
        "date": DATE,
        "query": f"15 m proximity to ITD primary jurisdiction {code} ({COUNTIES[i]} County). Crossings count as proximity only. No inference of public use or plowing.",
        "status": "checked",
    }


def grants(work, i, legal):
    evidence = {}
    for source in ("acq", "row"):
        codes = {
            k
            for k, v in legal["cases"].items()
            if v["source"] == source and v["disposition"] == "Authorized"
        }
        if not codes:
            continue
        for f in features(work, source + str(i)):
            p = f["properties"]
            k = p["CSE_NR"]
            codes.remove(k)
            assert (
                p["CSE_DISP"] == "Authorized"
                and legal["cases"][k]["type"] == p["BLM_PROD"]
            )
            ev = evidence[k] = {
                "object_id": p["OBJECTID"],
                "type_code": p["CSE_TYPE_NR"],
                "disposition_date_utc": datetime.fromtimestamp(
                    p["CSE_DISP_DT"] / 1000,
                    timezone.utc,  # noqa: UP017
                )
                .date()
                .isoformat()
                if p["CSE_DISP_DT"]
                else "unknown",
                "holder_class": "unknown",
                "authority": "unknown",
                "effective": "unknown",
                "expiry": "unknown",
                "action_history": "unknown",
                "abstract_or_decision": "not located in public index",
                "draft": "IDID105932189.md" if i == 0 else "boundary_grants.md",
            }
            if k == "IDID105932189":
                project = a.proj(32611)[0]
                footprint = transform(project, shape(f["geometry"])).buffer(0)
                ev["land_description"] = (
                    "Instrument unknown. Mapped core in Boise Meridian T46N R1E sections 4, 8, 9 and 17. Sub-square-metre contacts listed separately by area."
                )
                ev["plss_overlap_m2"] = {
                    s["properties"]["FRSTDIVID"]: n
                    for s in features(work, "sections")
                    if (
                        n := transform(project, shape(s["geometry"]))
                        .buffer(0)
                        .intersection(footprint)
                        .area
                    )
                    > 0
                }
        assert not codes
    if evidence:
        legal["grant_review"] = evidence
        legal["sources"]["public_reports"] = {
            "url": "https://reports.blm.gov/reports/MLRS",
            "date": DATE,
            "status": "checked",
            "query": "Public report catalogue and MLRS map attributes by serial. No third-party clause verified. Disposition date is not a grant start date.",
        }


HEADER = """# DRAFT ONLY — unsent

Requester ____________________
Reply details ____________________
Date ____________________

"""


def publish(work):
    DRAFT.mkdir(exist_ok=True)
    lines = a.read(a.INDEX)
    for i, k in enumerate(a.TOP):
        p = a.filename(k)
        d = a.read(p)
        w = d["winter_road_evidence"]
        legal = d["legal_access"]
        county = COUNTIES[i]
        name = county.lower() + "_roads.md"
        grants(work, i, legal)
        if k in a.IDS:
            inventory(work, i, w)
        url, msg = PAGES[min(i, 4)]
        w["sources"]["county_review"] = {
            "url": url,
            "query": "Winter maintenance, priority, closures",
            "date": DATE,
            "status": "unknown",
            "reason": msg,
        }
        if i >= 4:
            w["sources"]["closures"] = {
                "url": "https://boundarycountyid.org/departments/road-bridge/emergency-road-closures/",
                "query": "Emergency road closures",
                "status": "unknown",
                "date": DATE,
                "reason": "No segment clearance established.",
            }
        if i != 5:
            (DRAFT / name).write_text(
                HEADER
                + f"""To the {county} County Road & Bridge or responsible road department and public records office

Please identify the road authority and provide the adopted road map, acceptance or dedication records, public travel rights and any gates or restrictions for the approach below. Please mark where public rights end. For each section with unknown winter service, please supply the plow route, priority, last maintained point and seasonal closure dates. Please refer state segments to the appropriate highway office. No personal details are requested.

The route runs from the site toward the highway. Section references are map intersections, not surveyed limits. Distances are cumulative metres.
"""
            )
        rows = []
        start = 0
        for j, s in enumerate(w["segments"], 1):
            end = start + s["length_m"]
            if s["winter"] == "unknown" or s["access_status"] != "public_road":
                s["drafts"] = [name]
                if isinstance(s["mlrs"], list):
                    for code in s["mlrs"]:
                        if code in legal.get("grant_review", {}):
                            grant = legal["grant_review"][code]["draft"]
                            if grant not in s["drafts"]:
                                s["drafts"].append(grant)
                loc = ", ".join(s.get("sections", [])) or "unmapped approach gap"
                rows.append(
                    f"| {j} | {start:.2f}–{end:.2f} | {loc} | {s['access_status']} | {s['winter']} |"
                )
            start = end
        with (DRAFT / name).open("a") as out:
            out.write(
                f"\n## {k}\n\n| Segment | Metres | PLSS | Travel rights | Winter |\n|---|---|---|---|---|\n"
                + "\n".join(rows)
                + "\n"
            )
        w["status"] = a.weakest(w["segments"])
        legal["status"] = (
            "no_public_access_found"
            if any(
                s["access_status"] in ("unknown", "no_recorded_public_access_found")
                for s in w["segments"]
            )
            else "public_road_all_the_way"
        )
        if any(s["access_status"] == "terms_not_public" for s in w["segments"]):
            legal["status"] = "depends_on_unverified_row"
        lines[k] = a.card(k, d)
        pretty = p.read_text().startswith("{\n")
        p.write_text(
            json.dumps(
                d,
                ensure_ascii=False,
                indent=2 if pretty else None,
                separators=None if pretty else (",", ":"),
            )
            + "\n"
        )
    a.save(a.INDEX, lines)
    for name, keys in [("IDID105932189", a.TOP[:1]), ("boundary_grants", a.TOP[4:])]:
        codes = [
            code
            for k in keys
            for code in a.read(a.filename(k))["legal_access"]["grant_review"]
        ]
        (DRAFT / (name + ".md")).write_text(
            HEADER
            + """To the BLM Idaho State Office FOIA team

Please provide electronic copies of the grant and decision, case abstract and action history, authorizing statute, effective and expiration dates, maps and land descriptions, exhibits, stipulations, amendments, assignments and any termination records for the following serials.

"""
            + ", ".join(sorted(codes))
            + """

Please include reciprocal access provisions and any clauses governing public or third-party vehicle use, gates, winter travel, and maintenance. Please redact personal details and refer any other agency records to their custodian.

Please waive fees if the statutory criteria are met. If fees may apply, please provide an estimate and await approval before incurring costs.
"""
        )


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if work == a.ROOT or a.ROOT in work.parents:
        raise ValueError("Use external scratch")
    work.mkdir(parents=True, exist_ok=True)
    if "--fetch" in sys.argv:
        fetch(work)
    publish(work)
