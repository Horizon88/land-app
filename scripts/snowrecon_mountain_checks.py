"""Closed public schemas and outline checks for the mountain-window decks."""

import json
import math
import re

EAST = "east-or"
CASCADES = "warners-east-cascades"
CENTRAL = "central-cascades"
COUNTIES = {
    CENTRAL: {
        "Lane",
        "Lane south",
        "Lane west",
        "Lane divide",
        "Marion",
        "Linn",
        "Linn crest",
        "Klamath",
        "Klamath crest",
        "Deschutes north",
        "Jefferson",
    },
    EAST: {"Baker", "Union", "Grant", "Harney", "Wallowa"},
    CASCADES: {
        "Lake",
        "Modoc",
        "Deschutes",
        "Klamath",
        "Chelan",
        "Okanogan",
        "Kittitas",
    },
}
PATTERN = {
    "Lane": r"\d{13}",
    "Jefferson": r"[0-9A-Z ]{10,22}",
    "Linn": r"\d{2}S\d{2}E[A-Z0-9 ]{7,10}",
    "Marion": r"\d{13,15}",
    "Wallowa": r"\d{6}-\d{1,5}",
    "Modoc": r"\d{3}-\d{3}-\d{3}-\d{3}",
    "Deschutes": r"\d{10,16}",
    "Klamath": r"R-\d{4}-[A-Z0-9]{5}-\d{5}-[0-9A-Z]{3}",
    "Kittitas": r"[0-9-]{8,20}",
    "Chelan": r"\d{8,18}",
    "Okanogan": r"\d{8,18}",
}
REGIONS = {
    "Central Cascades",
    "Blue Mountains",
    "Elkhorn / Blue",
    "Wallowas",
    "Steens",
    "Baker foothills",
    "Warners",
    "East Cascades",
}
TIERS = {"pass", "discretion", "near", "unverified"}
GATES = {"floor", "road", "steep", "intermediate", "cat", "capacity", "vertical"}
NUMBERS = {
    "m2",
    "lat",
    "lon",
    "road_m",
    "station_km",
    "pilot_storm_days",
    "floor_stations",
    "floor_m",
    "se_m",
    "pilot_capacity_days",
    "vert_above_snowline_m",
    "ski_ac_above_floor",
    "capacity_days",
    "low",
    "high",
    "drop",
    "intermediate",
    "return_15_25_m",
    "steep_max_run_m",
    "deck_rank",
    "view_rays",
    "shortfall_m",
}
FLAGS = {
    "usfs_adjacent",
    "blm_adjacent",
    "public_adjacent",
    "steep_sustained",
    "lift",
    "passed",
}
OTHER = {
    "deck",
    "snowrecon_id",
    "county",
    "area",
    "parcel",
    "station",
    "floor_verdict",
    "binding_gate",
    "tier",
    "return_tier",
    "gates",
    "cat",
    "tracked",
    "geometry",
    "score",
}


def require(ok):
    if not ok:
        raise ValueError("Invalid public mountain deck field or outline")


def taxlot(county, value):
    return re.fullmatch(
        PATTERN.get(county, r"\d{2}[NS]\d{2}V?E[A-Z0-9]{3,12}"), value, re.ASCII
    )


def check_row(row, slug, coordinates):
    numbers = NUMBERS | ({"covered_return_m"} if slug in (CASCADES, CENTRAL) else set())
    if slug == CENTRAL and row.get("shortfall_m") is not None:
        from decimal import Decimal

        value = row["shortfall_m"]
        require(isinstance(value, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value))
        row = {**row, "shortfall_m": float(Decimal(value))}
    require(set(row) == numbers | FLAGS | OTHER)
    require(
        all(
            row[k] is None or (type(row[k]) in (int, float) and math.isfinite(row[k]))
            for k in numbers
        )
    )
    require(all(type(row[k]) is bool for k in FLAGS) and row["score"] is None)
    c = row["county"]
    require(c in COUNTIES[slug] and row["deck"] == slug)
    if slug == CENTRAL:
        c = c.split()[0]
    region, location, state = row["area"].split(", ")
    require(
        region in REGIONS and location == c + " Co." and state in {"OR", "WA", "CA"}
    )
    ids = row["parcel"].split(" + ")
    require(1 <= len(ids) <= 2 and all(taxlot(c, pid) for pid in ids))
    prefix = {EAST: "EOR", CASCADES: "WEC", CENTRAL: "CC"}[slug]
    if slug == CENTRAL:
        ids = [pid.replace(" ", "") for pid in ids]
    require(
        re.fullmatch(
            prefix + r"-[0-9]{5}-" + re.escape("-".join(ids)), row["snowrecon_id"]
        )
    )
    require(re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", row["station"]))
    require(
        row["tier"] in TIERS
        and (
            row["return_tier"] in {"pass", "discretion"}
            or (
                row["return_tier"] == row["tier"] == "unverified"
                and row["gates"]["intermediate"] is False
                and (row["gates"]["floor"] is None or row["gates"]["capacity"] is None)
                and row["shortfall_m"] is not None
                and row["shortfall_m"] > 0
            )
        )
    )
    require(
        row["binding_gate"] in GATES | {None}
        and row["floor_verdict"] in {"pass", "fail", "unverified"}
    )
    require(
        set(row["gates"]) == GATES
        and all(x is None or type(x) is bool for x in row["gates"].values())
    )
    for key in ("cat", "tracked"):
        route = row[key]
        require(
            set(route) <= {"feasible", "km", "round_trip_m_per_km"}
            and type(route["feasible"]) is bool
        )
        require(
            all(
                type(x) in (int, float, bool) and math.isfinite(x)
                for x in route.values()
            )
        )
    geom = row["geometry"]
    require(
        set(geom) == {"type", "coordinates"}
        and coordinates(
            geom["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[geom["type"]]
        )
    )


def check_evidence(ledger, rows):
    """Allow only historical station metrics, numeric fits and unchanged tier counts."""
    require(set(ledger) == {"stations", "cards", "tier_changes", "reference_fits"})
    stations = ledger["stations"]

    def number(x):
        return type(x) in (int, float) and math.isfinite(x)

    def fit(f, extra=()):
        require(set(f) == {"floor_m", "se_m", "n", "r2", *extra})
        require(type(f["n"]) is int and f["n"] >= 0)
        require(all(f[k] is None or number(f[k]) for k in ("r2", "floor_m", "se_m")))
        require((f["floor_m"] is None) == (f["se_m"] is None))

    for key, s in stations.items():
        coop = bool(re.fullmatch(r"USC[0-9]{8}", key))
        require(coop or re.fullmatch(r"[0-9]{1,5}:[A-Z]{2}:SNTL", key))
        expected = {"id", "point", "years", "snow_days", "max_cm", "elev_m"}
        if not coop:
            expected.add("ghcn_id")
            require(re.fullmatch("USS[0-9]{4}[A-Z][0-9]{2}S", s["ghcn_id"]))
        require(set(s) == expected and s["id"] == key)
        require(len(s["years"]) == 10 and all(type(y) is int for y in s["years"]))
        require(len(s["point"]) == 2 and all(number(x) for x in s["point"]))
        require(all(number(s[k]) for k in ("snow_days", "max_cm", "elev_m")))
    require(set(ledger["cards"]) == {v["snowrecon_id"] for v in rows})
    for v in rows:
        card = ledger["cards"][v["snowrecon_id"]]
        require(list(card) == ["R0", "R1", "R2"])
        require(
            card["R0"]["floor_m"] == v["floor_m"]
            and card["R0"]["n"] == v["floor_stations"]
        )
        for k, f in card.items():
            fit(f, ("stations", "coop_checked") if k == "R2" else ("stations",))
            require(
                len(set(f["stations"])) == len(f["stations"]) == f["n"]
                and set(f["stations"]) <= stations.keys()
            )
        require(type(card["R2"]["coop_checked"]) is int)
    counts = {t: sum(v["tier"] == t for v in rows) for t in TIERS | {"fail"}}
    require(
        ledger["tier_changes"]
        == {t: {"before": n, "after": n, "change": 0} for t, n in counts.items()}
    )
    require(set(ledger["reference_fits"]) == {"Grant", "Wallowa", "Baker", "Harney"})
    for table in ledger["reference_fits"].values():
        require(set(table) == {"60", "80", "100", "150", "100_OR"})
        for f in table.values():
            fit(f)


def check_privacy(docs, coordinates):
    for slug, counties in COUNTIES.items():
        folder = docs / "snowrecon_us" / slug
        if not folder.exists():
            continue
        data = json.loads((folder / "index.json").read_bytes())
        expected = {"index.json", "index.html", "neighbors"}
        if slug == EAST and (folder / "closeout.json").exists():
            expected.add("closeout.json")
            if (folder / "evidence_sheet.json").exists():
                expected.add("evidence_sheet.json")
        if slug == CENTRAL:
            expected = {"index.json", "README.md"}
            if data["rows"] or (folder / "neighbors").exists():
                expected.add("neighbors")
            for key in ("passes", "distinct_pass_sites"):
                require(type(data[key]) is int and 0 <= data[key] <= len(data["rows"]))
            require(
                data["distinct_pass_sites"]
                <= data["passes"]
                == sum(r["passed"] for r in data["rows"])
            )
        require({p.name for p in folder.iterdir()} == expected)
        require(
            set(data)
            == (
                {"rows", "screened", "also_in"}
                if slug == EAST
                else {"rows", "screened", "passes", "distinct_pass_sites"}
                if slug == CENTRAL
                else {"rows", "screened"}
            )
        )
        require(set(data["screened"]) == counties)
        for areas in data["screened"].values():
            require(set(areas) <= REGIONS)
            for stats in areas.values():
                require(
                    set(stats)
                    == (
                        {
                            "records",
                            "screened",
                            "private",
                            "public",
                            "tribal",
                            "invalid_id",
                            "outside_dem",
                            "above_floor",
                            "pairs",
                            "tiers",
                            "published",
                            "steep_rejects",
                        }
                        if slug == CENTRAL
                        else {
                            "singles",
                            "pairs",
                            "relief",
                            "missing",
                            "prefiltered",
                            "published",
                            "tiers",
                        }
                    )
                )
                require(set(stats["tiers"]) <= TIERS | {"fail"})
                require(all(type(x) is int for x in stats["tiers"].values()))
                require(all(type(x) is int for k, x in stats.items() if k != "tiers"))
        if slug == EAST:
            evidence = folder.parent / "east-or-evidence"
            require({p.name for p in evidence.iterdir()} == {"index.json"})
            check_evidence(
                json.loads((evidence / "index.json").read_bytes()), data["rows"]
            )
            require(set(data["also_in"]) == counties)
            for county, old in data["also_in"].items():
                for pid, ids in old.items():
                    require(
                        taxlot(county, pid)
                        and all(re.fullmatch(r"ORID-[0-9]{3}", s) for s in ids)
                    )
        neighbors = folder / "neighbors"
        if slug == CENTRAL and not data["rows"] and not neighbors.exists():
            print("Checked aggregate coverage", slug)
            continue
        for row in data["rows"]:
            check_row(row, slug, coordinates)
        require(
            {p.name for p in neighbors.iterdir()}
            == {row["snowrecon_id"] + ".json" for row in data["rows"]}
        )
        for path in neighbors.iterdir():
            lines = json.loads(path.read_bytes())
            require(
                set(lines) == {"coordinates", "type"}
                and lines["type"] == "MultiLineString"
                and coordinates(lines["coordinates"], 2)
            )
        print("Checked public fields and parcel edges", slug, len(data["rows"]))


def check_polygons(docs, check_inholdings):
    from shapely.geometry import shape
    from snowrecon_core import local_crs, to_metres

    for slug in COUNTIES:
        folder = docs / "snowrecon_us" / slug
        if not folder.exists():
            continue
        data = json.loads((folder / "index.json").read_bytes())
        rows = data["rows"]
        if slug == CENTRAL and rows == []:
            require(data["passes"] == data["distinct_pass_sites"] == 0)
            require(not any((folder / "neighbors").glob("*")))
            require(
                all(
                    a["Central Cascades"]["published"] == 0
                    for a in data["screened"].values()
                )
            )
            continue
        require(not check_inholdings(rows))
        for row in rows:
            key = row["snowrecon_id"]
            require(re.fullmatch(r"[A-Z0-9-]+", key))
            parcel = shape(row["geometry"])
            crs = local_crs(parcel)
            parcel = to_metres(parcel, crs)
            lines = shape(
                json.loads((folder / "neighbors" / (key + ".json")).read_bytes())
            )
            require(
                lines.geom_type == "MultiLineString"
                and lines.is_valid
                and not lines.is_empty
            )
            edges = to_metres(lines, crs)
            require(
                edges.difference(parcel.buffer(1)).length > 0
                and parcel.buffer(1).intersects(edges)
            )
        print("Checked surrounding lines", slug, len(rows))
