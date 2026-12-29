"""Closed public schemas and outline checks for the two mountain-window decks."""

import json
import math
import re

EAST = "east-or"
CASCADES = "warners-east-cascades"
COUNTIES = {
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
    "Wallowa": r"\d{6}-\d{1,5}",
    "Modoc": r"\d{3}-\d{3}-\d{3}-\d{3}",
    "Deschutes": r"\d{10,16}",
    "Klamath": r"R-\d{4}-[A-Z0-9]{5}-\d{5}-[0-9A-Z]{3}",
    "Kittitas": r"[0-9-]{8,20}",
    "Chelan": r"\d{8,18}",
    "Okanogan": r"\d{8,18}",
}
REGIONS = {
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
    numbers = NUMBERS | ({"covered_return_m"} if slug == CASCADES else set())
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
    region, location, state = row["area"].split(", ")
    require(
        region in REGIONS and location == c + " Co." and state in {"OR", "WA", "CA"}
    )
    ids = row["parcel"].split(" + ")
    require(1 <= len(ids) <= 2 and all(taxlot(c, pid) for pid in ids))
    prefix = "EOR" if slug == EAST else "WEC"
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


def check_privacy(docs, coordinates):
    for slug, counties in COUNTIES.items():
        folder = docs / "snowrecon_us" / slug
        if not folder.exists():
            continue
        require(
            {p.name for p in folder.iterdir()}
            == {"index.json", "index.html", "neighbors"}
        )
        data = json.loads((folder / "index.json").read_bytes())
        require(
            set(data)
            == (
                {"rows", "screened", "also_in"}
                if slug == EAST
                else {"rows", "screened"}
            )
        )
        require(set(data["screened"]) == counties)
        for areas in data["screened"].values():
            require(set(areas) <= REGIONS)
            for stats in areas.values():
                require(
                    set(stats)
                    == {
                        "singles",
                        "pairs",
                        "relief",
                        "missing",
                        "prefiltered",
                        "published",
                        "tiers",
                    }
                )
                require(set(stats["tiers"]) <= TIERS | {"fail"})
                require(all(type(x) is int for x in stats["tiers"].values()))
                require(all(type(x) is int for k, x in stats.items() if k != "tiers"))
        if slug == EAST:
            require(set(data["also_in"]) == counties)
            for county, old in data["also_in"].items():
                for pid, ids in old.items():
                    require(
                        taxlot(county, pid)
                        and all(re.fullmatch(r"ORID-[0-9]{3}", s) for s in ids)
                    )
        neighbors = folder / "neighbors"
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
        rows = json.loads((folder / "index.json").read_bytes())["rows"]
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
