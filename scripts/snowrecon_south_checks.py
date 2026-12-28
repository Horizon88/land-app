"""Offline allowlist and TIGER exclusion checks for South Cascades."""

import json
import math
import re

SLUG = "south-cascades"
COUNTIES = {
    "Klickitat": ("53039", "Mount Adams", r"[0-9]{14}"),
    "Skamania": ("53059", "Mount Adams", r"[0-9]{8}(?:[0-9]{6})?"),
    "Yakima": ("53077", "White Pass / Naches", r"[0-9]{11}"),
    "Hood River": ("41027", "Mount Hood east", r"[0-9]{2}[NS][0-9]{2}E[0-9A-Z]{5,12}"),
    "Wasco": (
        "41065",
        "Mount Hood east",
        r"[0-9]{1,2}[NS] [0-9]{1,2}E [A-Z0-9 ]{1,20}",
    ),
}
GATES = {"vertical", "floor", "transport", "steep", "capacity", "intermediate", "road"}
TIERS = {"pass", "discretion", "near", "unverified"}
NUMBERS = {
    "m2",
    "lat",
    "lon",
    "road_m",
    "station_km",
    "pilot_storm_days",
    "floor_stations",
    "floor_r2",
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
    "covered_return_m",
    "steep_max_run_m",
    "deck_rank",
    "view_rays",
}
FLAGS = {
    "usfs_adjacent",
    "blm_adjacent",
    "public_adjacent",
    "local_fee_adjacent",
    "gorge_nsa",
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
    "discretion",
}


def require(ok):
    if not ok:
        raise ValueError("Unexpected South Cascades data or geometry")


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate(row, coordinates):
    require(set(row) == NUMBERS | FLAGS | OTHER)
    require(all(row[k] is None or number(row[k]) for k in NUMBERS))
    require(all(type(row[k]) is bool for k in FLAGS))
    require(row["deck"] == SLUG and row["score"] is None)
    county = row["county"]
    code, area, pattern = COUNTIES[county]
    state = "WA" if code.startswith("53") else "OR"
    require(row["area"] == f"{area}, {county} Co., {state}")
    ids = row["parcel"].split(" + ")
    require(1 <= len(ids) <= 2 and all(re.fullmatch(pattern, p) for p in ids))
    require(row["snowrecon_id"] == "SC-" + code + "-" + "-".join(ids).replace(" ", "_"))
    require(re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", row["station"]))
    require(
        row["tier"] in TIERS
        and row["return_tier"] in {"pass", "discretion"}
        and (row["return_tier"] == "pass" or row["tier"] == "discretion")
    )
    require(
        row["binding_gate"] in GATES | {None}
        and row["floor_verdict"] in {"pass", "fail", "unverified"}
    )
    require(
        set(row["gates"]) == GATES
        and all(x is None or type(x) is bool for x in row["gates"].values())
    )
    require(row["passed"] == (row["tier"] == "pass"))
    d = row["discretion"]
    if row["tier"] == "discretion":
        require(set(d) == {"gate", "value", "threshold", "shortfall_m"})
        require(
            d["gate"] in {"floor", "vertical", "intermediate"}
            and d["gate"] == row["binding_gate"]
        )
        require(all(number(d[k]) for k in ("value", "threshold", "shortfall_m")))
        require(all(flag is (k != d["gate"]) for k, flag in row["gates"].items()))
    else:
        require(d is None)
    for key in ("cat", "tracked"):
        route = row[key]
        require(
            set(route) <= {"feasible", "km", "round_trip_m_per_km"}
            and type(route["feasible"]) is bool
        )
        require(all(number(x) for k, x in route.items() if k != "feasible"))
    check_geometry(row["geometry"], coordinates)


def check_geometry(geom, coordinates):
    require(
        set(geom) == {"type", "coordinates"}
        and coordinates(
            geom["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[geom["type"]]
        )
    )


def privacy(folder, coordinates):
    require(
        {p.name for p in folder.iterdir()}
        == {"index.json", "index.html", "neighbors", "reservations.json"}
    )
    check_geometry(json.loads((folder / "reservations.json").read_bytes()), coordinates)
    data = json.loads((folder / "index.json").read_bytes())
    require(set(data) == {"rows", "screened", "audit"})
    require(set(data["screened"]) == set(data["audit"]) == set(COUNTIES))
    for county, info in data["audit"].items():
        require(
            set(info) == {"parcel_count", "reservation_exclusions", "fee_count", "fit"}
        )
        require(all(type(x) is int for k, x in info.items() if k != "fit"))
        require(
            set(info["fit"]) == {"n", "r2", "floor_m", "se_m"}
            and all(x is None or number(x) for x in info["fit"].values())
        )
        areas = data["screened"][county]
        require(set(areas) == {COUNTIES[county][1]})
        for stats in areas.values():
            require(
                set(stats)
                == {
                    "singles",
                    "pairs",
                    "relief",
                    "missing",
                    "prefiltered",
                    "tiers",
                    "published",
                }
            )
            require(
                set(stats["tiers"]) <= TIERS | {"fail"}
                and all(type(x) is int for x in stats["tiers"].values())
            )
            require(all(type(x) is int for k, x in stats.items() if k != "tiers"))
    for row in data["rows"]:
        validate(row, coordinates)
    neighbors = folder / "neighbors"
    require(
        {p.name for p in neighbors.iterdir()}
        == {v["snowrecon_id"] + ".json" for v in data["rows"]}
    )
    for p in neighbors.iterdir():
        lines = json.loads(p.read_bytes())
        require(
            set(lines) == {"type", "coordinates"}
            and lines["type"] == "MultiLineString"
            and coordinates(lines["coordinates"], 2)
        )
    print("Checked South Cascades public fields and neighbors", len(data["rows"]))


def polygons(folder, check_inholdings):
    from shapely.geometry import shape
    from snowrecon_core import local_crs, to_metres

    rows = json.loads((folder / "index.json").read_bytes())["rows"]
    require(not check_inholdings(rows))
    excluded = shape(json.loads((folder / "reservations.json").read_bytes()))
    require(excluded.is_valid and not excluded.is_empty)
    for row in rows:
        key = row["snowrecon_id"]
        require(re.fullmatch(r"[A-Z0-9_-]+", key))
        g = shape(row["geometry"])
        require(g.disjoint(excluded))
        crs = local_crs(g)
        p = to_metres(g, crs)
        lines = shape(json.loads((folder / "neighbors" / (key + ".json")).read_bytes()))
        require(
            lines.geom_type == "MultiLineString"
            and lines.is_valid
            and not lines.is_empty
        )
        edges = to_metres(lines, crs)
        require(
            edges.difference(p.buffer(1)).length > 0 and p.buffer(1).intersects(edges)
        )
    print(
        "Checked South Cascades reservation exclusion and surrounding lines", len(rows)
    )
