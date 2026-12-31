"""Focused follow-up. Raw ownership and reference names never leave memory."""

import gzip
import hashlib
import json
import re
import statistics
import sys
from collections import Counter

import shapely as sh
import snowrecon_rule10_us34 as base
from bs4 import BeautifulSoup
from snowrecon_rule10_us34 import IDS, SOURCES, W, get, projected, read, save

HA = 0.40468564224


def density(value, acres):
    return value / (acres * HA)


def table(n, where, fields):
    offset = 0
    while True:
        result = json.loads(
            get(
                SOURCES["OR"][:-1] + str(n) + "/query",
                {
                    "f": "json",
                    "where": where,
                    "outFields": fields,
                    "returnGeometry": "false",
                    "orderByFields": "OBJECTID",
                    "resultOffset": offset,
                    "resultRecordCount": 1000,
                },
            )
        )
        rows = result["features"]
        yield from (r["attributes"] for r in rows)
        if not result.get("exceededTransferLimit"):
            break
        if not rows:
            raise ValueError("truncated results")
        offset += len(rows)


def county():
    sizes = list(
        table(
            3,
            "Property_Class='600'",
            "Taxlot,Land_Size_Acres,Property_Class,Total_Sqft_1,Total_Sqft_2",
        )
    )
    print("class rows", len(sizes), flush=True)
    keys = sorted({a["Taxlot"] for a in sizes if a["Taxlot"] and a["Taxlot"].isdigit()})
    values = []
    for i in range(0, len(keys), 60):
        values.extend(
            table(
                7,
                "Taxlot IN ('" + "','".join(keys[i : i + 60]) + "')",
                "Taxlot,RMV_Land,RMV_Impr,AV_Total",
            )
        )
    unique = Counter(a["Taxlot"] for a in sizes)
    counts = Counter(a["Taxlot"] for a in values)
    roll = {
        a["Taxlot"]: a
        for a in values
        if counts[a["Taxlot"]] == 1 and a["AV_Total"] is not None and a["AV_Total"] >= 0
    }
    rows = {
        a["Taxlot"]: {**a, **roll[a["Taxlot"]]}
        for a in sizes
        if unique[a["Taxlot"]] == 1
        and a["Taxlot"] in roll
        and (a["Land_Size_Acres"] or 0) > 0
    }
    med = statistics.median(
        density(a["AV_Total"], a["Land_Size_Acres"]) for a in rows.values()
    )
    save(
        W / "roll",
        {
            "class_rows": len(sizes),
            "matched": len(rows),
            "median": med,
            "lots": {k: rows[k] for k in IDS["OR"]},
        },
    )
    print("matched", len(rows), med)


def footprints(st):
    lots = {
        i: projected(st, sh.geometry.shape(g))
        for i, g in read(W / (st + ".lots")).items()
    }
    pieces = {k: [] for k in lots}
    for file in sorted(W.glob(st + "*.gz")):
        with gzip.open(file) as stream:
            for line in stream:
                obj = json.loads(line)
                g = sh.geometry.shape(obj["geometry"])
                if not sh.intersects(g, extent(st)):
                    continue
                p = projected(st, sh.make_valid(g))
                for k, lot in lots.items():
                    if lot.intersects(p):
                        pieces[k].append(p.intersection(lot))
    save(W / (st + ".areas"), {k: sh.union_all(v).area for k, v in pieces.items()})


from functools import lru_cache


@lru_cache(None)
def extent(st):
    return sh.box(
        *sh.union_all(
            [sh.geometry.shape(g) for g in read(W / (st + ".lots")).values()]
        ).bounds
    )


def norm(s):
    return " ".join(re.findall("[A-Z0-9]+", s.upper()))


def postal(s):
    aliases = {
        "STREET": "ST",
        "ROAD": "RD",
        "SUITE": "STE",
        "AVENUE": "AVE",
        "BOULEVARD": "BLVD",
        "DRIVE": "DR",
        "NORTH": "N",
        "SOUTH": "S",
        "EAST": "E",
        "WEST": "W",
    }
    return " ".join(aliases.get(t, t) for t in norm(s).split())


def match(owner, ref):
    name = norm(owner["entity"])
    entity = norm(ref["entity"])
    if name and name == entity:
        return "entity"
    if name and name == norm(ref.get("parent", "")):
        return "parent"

    def addresses(row):
        return {postal(a) for a in row.get("addresses", []) if postal(a)}

    if addresses(owner) & addresses(ref):
        return "address"
    if entity and entity in {norm(n) for n in owner.get("managers", [])}:
        return "manager"
    return None


def references(st):
    import osmium

    src = W / (st + ".pbf")
    assert hashlib.sha256(src.read_bytes()).hexdigest() == base.PBF[st][1]
    region = sh.union_all(
        [projected(st, sh.geometry.shape(g)) for g in read(W / (st + ".lots")).values()]
    )
    names = set()
    factory = osmium.geom.WKBFactory()

    class Handler(osmium.SimpleHandler):
        def area(self, a):
            t = a.tags
            if not (
                t.get("landuse") == "winter_sports"
                or t.get("leisure") == "resort"
                or t.get("tourism") == "resort"
                or "club" in t
                or a.orig_id() == 10414837
            ):
                return
            if t.get("disused") == "yes" or t.get("abandoned") == "yes":
                return
            polygon = sh.make_valid(sh.from_wkb(factory.create_multipolygon(a)))
            if projected(st, polygon).distance(region) <= 100000:
                names.update(
                    norm(t.get(k)) for k in ("name", "operator", "brand") if t.get(k)
                )

    Handler().apply_file(str(src), locations=True, idx="flex_mem")
    return sorted(names - {""})


def holders(st, lot):
    doc = BeautifulSoup(
        get((base.DIAL if st == "OR" else base.ELKO) + lot, {}), "html.parser"
    )
    if st == "NV":
        return [next(doc.select_one(".ownership div").stripped_strings)]
    if doc.select_one("#uxResults"):
        return [
            r[3].get_text(strip=True)
            for row in doc.select("#uxResults tbody tr")
            if len(r := row.select("td")) > 7 and r[1].get_text(strip=True) == lot
        ]
    p = next(
        p
        for p in doc.select("p.uxReportSectionHeader")
        if p.get_text(strip=True) == "Ownership"
    ).find_next_sibling()
    for x in p.select("span,a,strong,img"):
        x.decompose()
    return [next(p.stripped_strings)]


def compare(st):
    refs = references(st)
    print(st, len(refs), flush=True)
    results = {}
    for lot in IDS[st]:
        try:
            raw = holders(st, lot)
            hit = (
                any(match({"entity": n}, {"entity": r}) for r in refs for n in raw)
                if raw
                else None
            )
        except (
            base.requests.RequestException,
            AttributeError,
            StopIteration,
            IndexError,
        ):
            hit = None
        results[lot] = {"map_reference_count": len(refs), "exact_map_name_match": hit}
    save(W / (st + ".refs"), results)


TILES = {
    "OR021232013": (
        "00094",
        "21d3911844a97a3b70ccbb05edb6abfa192493a22d6b5d28c561ec0d0aa74c4a",
    ),
    "OR021232031": (
        "00112",
        "3a9e0371af25aeeb9be0c48d1bd0969024a454250e36642bef61bb81cdbe1220",
    ),
    "NV023011011": (
        "00086",
        "35de24fdf8ed3435fa2a53f99b4f8f7b1174975d32932e38c4f2c1b9fcce34b9",
    ),
}


def tile_url(key):
    return (
        "https://minedbuildings.z5.web.core.windows.net/global-buildings/2026-02-03/global-buildings.geojsonl/RegionName=UnitedStates/quadkey="
        + key[2:]
        + "/part-"
        + TILES[key][0]
        + "-4feead82-d499-422b-94cb-c036c212127a.c000.csv.gz"
    )


def collect():
    W.mkdir(exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    county()
    for st in IDS:
        base.parcels(st)
        for key, (part, digest) in TILES.items():
            if not key.startswith(st):
                continue
            data = get(tile_url(key), {})
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("footprint checksum")
            (W / (key + ".gz")).write_bytes(data)
        footprints(st)
        p = W / (st + ".pbf")
        if not p.exists():
            if base.shutil.disk_usage(W).free < 5 * 2**30 + 300000000:
                raise RuntimeError("disk guard")
            p.write_bytes(get(base.pbf_url(st), {}))
        compare(st)


def decision(affiliation, operating_distance, plat, resort_match, missing):
    if (
        affiliation
        or (operating_distance is not None and base.inside(operating_distance))
        or base.built_out(plat, resort_match)
    ):
        return base.BLOCK
    return base.UNKNOWN if missing else base.CLEAR


def flags(value, acres, median, area, improvements):
    per_ha = density(value, acres)
    ratio = per_ha / median if median else None
    positive = [k for k, v in improvements.items() if v and v > 0]
    if area > 0:
        positive.append("Microsoft footprint")
    return {
        "value": value,
        "acres": acres,
        "per_ha": per_ha,
        "ratio": ratio,
        "high_assessed_value": ratio >= 3
        if ratio is not None
        else "not_available (field missing)",
        "built_on": "present" if positive else "none",
        "positive_fields": positive,
        "footprint_m2": area,
        "improvements": improvements,
    }


def enrich(cards):
    roll = read(W / "roll")
    if read(W / "destination.hits") or read(W / "plat.hits"):
        raise ValueError("review new county features")
    for st, site in base.SITES.items():
        card = cards[site]
        refs = read(W / (st + ".refs"))
        areas = read(W / (st + ".areas"))
        lots = read(W / (st + ".lots"))
        west = st == "OR"
        registry = (
            "egov.sos.state.or.us (CAPTCHA)"
            if west
            else "esos.nv.gov (security challenge)"
        )
        card["sources"]["follow_up"] = {
            "date": "2026-12-31",
            "registry": registry,
            "footprints": [
                {"url": tile_url(k), "sha256": v[1]}
                for k, v in TILES.items()
                if k.startswith(st)
            ],
            "valuation": {
                "class": "600",
                "rows": roll["class_rows"],
                "matched": roll["matched"],
                "median_per_ha": roll["median"],
                "tables": [SOURCES["OR"][:-1] + str(i) for i in (3, 7)],
            }
            if west
            else None,
        }
        for lot, row in card["lots"].items():
            review = "high assessed value, review improvements"
            manual = lot in {"1610000001011", "1710000000101"}
            row["unresolved"] = [
                "Affiliation not checked · " + registry,
                "USFS special-use permit boundaries unavailable (timeout), OSM only. Operating boundary unverified.",
            ]
            if not west:
                row["unresolved"].append(
                    "Elko planning, master plan and plats unavailable (403)"
                )
            row["affiliation"] = {"status": "not_checked", **refs[lot]}
            if refs[lot]["exact_map_name_match"] is not False:
                row["unresolved"].append("Direct map name comparison requires review")
            row["operating_boundary_m"] = None
            if west:
                a = roll["lots"][lot]
                d = flags(
                    a["AV_Total"],
                    a["Land_Size_Acres"],
                    roll["median"],
                    areas[lot],
                    {"RMV_Impr": a["RMV_Impr"]},
                )
                d["land_market_value"] = a["RMV_Land"]
            else:
                acres = projected(st, sh.geometry.shape(lots[lot])).area / (10000 * HA)
                d = flags(
                    row["assessor"]["assessed_value_usd"],
                    acres,
                    None,
                    areas[lot],
                    {
                        "TotalBuildingValue": 0
                        if row["assessor"]["built_on"] is False
                        else None
                    },
                )
            d["assessment_review"] = review if manual else None
            row["flags"] = d
            row["outcome"] = decision(
                row["triggers"],
                row["operating_boundary_m"],
                row["subdivision"]["plat_hits"],
                row["community"]["destination_resort_hits"],
                row["unresolved"],
            )
        card["outcome"] = base.strictest(r["outcome"] for r in card["lots"].values())
        card["land_status"] = base.STATUS[card["outcome"]]
    return cards


if __name__ == "__main__":
    if sys.argv[1:] == ["collect"]:
        collect()
    elif sys.argv[1:] == ["publish"]:
        p = base.OUT / "cards.js"
        cards = json.loads(
            p.read_text().removeprefix("export default ").strip().removesuffix(";")
        )
        p.write_text(
            "export default "
            + json.dumps(enrich(cards), indent=2, allow_nan=False)
            + ";\n"
        )
    else:
        sys.exit("collect | publish")
