"""Closed public schema for Washington west Cascades and Mount Hood backup."""

import json
import math
import re

from snowrecon_inputs import payload

WINDOWS = {
    "st-helens-w",
    "st-helens-e",
    "lewis-river",
    "mineral",
    "snoqualmie-w",
    "stevens-pass-w",
    "hood-west",
    "hood-south",
}
COUNTIES = {
    "Cowlitz": "53015",
    "Clark": "53011",
    "Skamania": "53059",
    "Lewis": "53041",
    "Pierce": "53053",
    "King": "53033",
    "Snohomish": "53061",
    "Clackamas": "41005",
}
TIERS = {"pass", "discretion", "near", "unverified", "fail"}
GATES = {"floor", "road", "steep", "intermediate", "transport", "capacity", "vertical"}
STATS = {
    "records",
    "screened",
    "invalid_id",
    "private",
    "public",
    "tribal",
    "outside_dem",
    "singles",
    "assemblies",
    "above_floor",
    "within_margin",
    "unknown_floor",
    "routed",
    "passes",
    "distinct_pass_sites",
    "published",
}
MEASURES = {
    "lat",
    "lon",
    "low",
    "high",
    "drop",
    "m2",
    "road_m",
    "return_15_25_m",
    "steep_max_run_m",
    "floor_stations",
    "floor_r2",
    "pilot_capacity_days",
    "station_km",
    "monument_boundary_m",
    "deck_rank",
}
OPTIONAL = {
    "floor_m",
    "se_m",
    "vert_above_snowline_m",
    "ski_ac_above_floor",
    "capacity_days",
    "pilot_storm_days",
    "shortfall_m",
}
FLAGS = {
    "usfs_adjacent",
    "blm_adjacent",
    "public_adjacent",
    "steep_sustained",
    "lift",
    "monument_intersects",
    "passed",
}
FIELDS = (
    MEASURES
    | OPTIONAL
    | FLAGS
    | {
        "county",
        "parcel",
        "area",
        "snowrecon_id",
        "deck",
        "score",
        "station",
        "winter_access",
        "tier",
        "gates",
        "binding_gate",
        "shortfall_gate",
        "cat",
        "tracked",
        "geometry",
    }
)


def require(ok):
    if not ok:
        raise ValueError("Unexpected WA west public data")


def num(x):
    return type(x) in (float, int) and math.isfinite(x)


def stats(d, allowed):
    require(set(d) <= allowed and all(type(x) is int and x >= 0 for x in d.values()))


def validate(v):
    require(set(v) == FIELDS and v["county"] in COUNTIES)
    require(v["area"] in {n + " · " + v["county"] for n in WINDOWS})
    ids = v["parcel"].split(" + ")
    require(
        1 <= len(ids) <= 2
        and all(re.fullmatch(r"(?=.*[0-9]{3})[A-Z0-9 .-]{3,40}", x) for x in ids)
    )
    require(
        v["snowrecon_id"]
        == "WW-" + COUNTIES[v["county"]] + "-" + "-".join(ids).replace(" ", "")
    )
    require(
        v["deck"] == "wa-west"
        and v["winter_access"] == "unknown"
        and v["score"] is None
    )
    require(re.fullmatch(r"USS[A-Z0-9]{8}", v["station"]))
    require(
        all(num(v[k]) for k in MEASURES)
        and all(v[k] is None or num(v[k]) for k in OPTIONAL)
    )
    require(all(type(v[k]) is bool for k in FLAGS))
    require(v["tier"] in TIERS - {"fail"} and v["passed"] == (v["tier"] == "pass"))
    require(
        v["binding_gate"] in GATES | {None}
        and v["shortfall_gate"] in {"intermediate", "vertical", "floor", None}
    )
    require(
        set(v["gates"]) <= GATES
        and all(x is None or type(x) is bool for x in v["gates"].values())
    )
    for route in (v["cat"], v["tracked"]):
        require(type(route["feasible"]) is bool)
        require(
            set(route)
            == (
                {"feasible", "km", "round_trip_m_per_km"}
                if route["feasible"]
                else {"feasible"}
            )
        )
        require(all(num(x) for k, x in route.items() if k != "feasible"))


def privacy(folder, coordinates):
    require(
        {f.name for f in folder.iterdir()}
        == {"fits.json", "report.json", "index.json", "neighbors"}
    )
    fits = json.loads((folder / "fits.json").read_bytes())
    report = json.loads((folder / "report.json").read_bytes())
    data = payload(
        "docs/snowrecon_us/wa-west/index.json",
        json.loads((folder / "index.json").read_bytes()),
    )
    require(set(data) == {"screened", "rows", "passes", "distinct_pass_sites"})
    require(set(report) == {"windows", "passes", "distinct_pass_sites"})
    require(set(fits) == set(report["windows"]) == set(data["screened"]) == WINDOWS)
    for k in ["passes", "distinct_pass_sites"]:
        require(type(data[k]) is int and data[k] == report[k])
    for n, f in fits.items():
        if n == "hood-south":
            ref = f.pop("reference_only")
            require(
                set(ref) == {"center", "n", "r2", "floor_m", "se_m"}
                and ref["center"] == [45.20, -121.60]
            )
            require(all(num(ref[k]) for k in ("n", "r2", "floor_m", "se_m")))
        require(set(f) == {"center", "bounds", "n", "r2", "floor_m", "se_m"})
        require(
            len(f["center"]) == 2
            and len(f["bounds"]) == 4
            and all(num(x) for x in f["center"] + f["bounds"])
        )
        require(all(num(f[k]) for k in ["n", "r2", "floor_m", "se_m"]))
        c = report["windows"][n]
        require(
            data["screened"][n] == {n: c}
            and set(c) == STATS | {"tiers", "binding_gates"}
        )
        stats({k: c[k] for k in STATS}, STATS)
        stats(c["tiers"], TIERS)
        stats(c["binding_gates"], GATES | {"relief"})
    expected = set()
    for v in data["rows"]:
        validate(v)
        name = v["snowrecon_id"] + ".json"
        expected.add(name)
        lines = json.loads((folder / "neighbors" / name).read_bytes())
        for g, types in [
            (lines, {"MultiLineString": 2}),
            (v["geometry"], {"Polygon": 2, "MultiPolygon": 3}),
        ]:
            require(
                set(g) == {"type", "coordinates"}
                and g["type"] in types
                and coordinates(g["coordinates"], types[g["type"]])
            )
    require(
        expected == {f.name for f in (folder / "neighbors").iterdir()}
        and len(expected) == len(data["rows"])
    )
    print("Checked Washington west public data", len(expected))


def polygons(folder, check_inholdings):
    from shapely.geometry import shape

    rows = json.loads((folder / "index.json").read_bytes())["rows"]
    if rows:
        require(not check_inholdings(rows))
    for v in rows:
        path = folder / "neighbors" / (v["snowrecon_id"] + ".json")
        lines = shape(json.loads(path.read_bytes()))
        require(
            lines.geom_type == "MultiLineString"
            and lines.is_valid
            and not lines.is_empty
        )
        require(lines.distance(shape(v["geometry"]).boundary) < 1e-5)
