"""Validate the public Utah bundle without loading the network scanner."""

import json
from pathlib import Path
import math
import re

if __package__:
    from . import snowrecon_us_gates as us
    from .check_snowrecon_privacy import coordinates, require
    from .snowrecon_inputs import payload
else:
    import snowrecon_us_gates as us
    from check_snowrecon_privacy import coordinates, require
    from snowrecon_inputs import payload

AREAS = {
    "Summit": ("Park City", "Uinta North", "Uinta Northeast"),
    "Wasatch": ("Heber West", "Heber East"),
    "Morgan": ("East Canyon",),
    "Weber": ("Ogden Valley",),
    "Cache": ("Cache East",),
    "Duchesne": ("Uinta South",),
    "Grand": ("La Sal North",),
    "San Juan": ("La Sal South",),
}


EXCLUDED = "not a lead: resort or club land"
WEBER_FILE = "docs/snowrecon_us/ut-verify/UT-WEBER-230440009--230440010.json"


def resort_match(v, checks=None):
    if not v.get("area", "").endswith(" · Weber, UT"):
        return False
    if checks is None:
        checks = json.loads((Path(__file__).resolve().parents[1] / WEBER_FILE).read_bytes())["rule10"]["lots"]
    return any(checks.get(i, {}).get("mail_unit_match") for i in v["parcel"].split(" + "))


def classify(v):
    """Use the shared decision, translating transport to the deck's cat label."""
    vert = v["vert_above_snowline_m"]
    result = us.evaluate(
        dict(
            drop=v["drop"],
            vert_above_floor_m=vert,
            ski_ac_above_floor=v["ski_ac_above_floor"] if vert is not None else None,
            road_m=v["road_m"],
            steep_sustained=v["steep_sustained"],
            return_15_25_m=v["return_15_25_m"],
            transport=v["cat"]["feasible"],
            models={us.CFG["active"]: dict(days_without_refill=v["private_days"])},
        )
    )
    gates = {("cat" if k == "transport" else k): g["pass"] for k, g in result["gates"].items()}
    tier = EXCLUDED if resort_match(v) else result["tier"]
    binding = result["binding_gate"]
    return dict(
        gates=gates,
        tier=tier,
        passed=tier == "pass",
        binding_gate="cat" if binding == "transport" else binding,
        floor_verdict={True: "pass", False: "fail", None: "unverified"}[gates["floor"]],
        return_tier=(
            "pass" if gates["intermediate"] else "discretion" if tier == "discretion" else "fail"
        ),
    )


def check_utah(data):
    require("_inputs" in data, "missing input stamp")
    data = payload("docs/snowrecon_us/utah/index.json", data)
    areas = {f"{r} · {c}, UT": c for c, ranges in AREAS.items() for r in ranges}
    require(
        set(data) == {"screened", "rows"}
        and set(data["screened"]) == {r for ranges in AREAS.values() for r in ranges},
        "Utah inventory",
    )
    for counts in data["screened"].values():
        require(
            set(counts) == {"records", "singles", "pairs", "routed"}
            and all(type(counts[k]) is int for k in counts),
            "Utah counts",
        )
    numeric = set(
        (
            "lat lon m2 road_m station_km pilot_storm_days floor_stations view_rays low high drop "
            "intermediate return_15_25_m steep_max_run_m pilot_capacity_days score deck_rank "
        ).split()
    )
    flags = set("usfs_adjacent blm_adjacent public_adjacent steep_sustained lift passed".split())
    optional = {"floor_m", "se_m", "vert_above_snowline_m", "ski_ac_above_floor", "private_days"}
    fields = set(
        "deck area parcel snowrecon_id station floor_verdict tier return_tier binding_gate geometry parcel_shapes cat tracked gates".split()
    )
    require(data["rows"] == sorted(data["rows"], key=resort_match), "Utah resort ordering")
    for v in data["rows"]:
        require(set(v) == numeric | flags | optional | fields and v["deck"] == "utah", "Utah fields")
        require(
            v["area"] in areas
            and len(v["parcel"].split(" + ")) in (1, 2)
            and all(re.fullmatch(r"(?=.*[0-9])[A-Z0-9-]{2,40}", pid) for pid in v["parcel"].split(" + "))
            and v["snowrecon_id"]
            == "UT-" + areas[v["area"]].upper().replace(" ", "") + "-" + v["parcel"].replace(" + ", "--")
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["floor_verdict"] in ("pass", "fail", "unverified")
            and v["tier"] in ("pass", "discretion", "near", "fail", "unverified", EXCLUDED)
            and v["return_tier"] in ("pass", "discretion", "fail")
            and v["binding_gate"]
            in (None, "floor", "vertical", "road", "steep", "intermediate", "cat", "capacity"),
            "Utah labels",
        )
        require(all(type(v[k]) is bool for k in flags), "Utah flags")
        for k in numeric | optional:
            if k in optional and v["floor_verdict"] == "unverified":
                require(v[k] is None, "Utah missing fit")
            else:
                require(type(v[k]) in (int, float) and math.isfinite(v[k]), "Utah metric")
        for key in ("cat", "tracked"):
            require(
                set(v[key]) <= {"feasible", "km", "round_trip_m_per_km"}
                and all(type(n) in (int, float, bool) for n in v[key].values()),
                "Utah routes",
            )
        gates = v["gates"]
        require(
            set(gates) - {"vertical"} == set("floor road steep intermediate cat capacity".split())
            and (gates["capacity"] is None or type(gates["capacity"]) is bool)
            and gates["floor"] is {"pass": True, "fail": False}.get(v["floor_verdict"])
            and all(type(b) is bool for k, b in gates.items() if k not in ("floor", "capacity")),
            "Utah gates",
        )
        expected = classify(v)
        require(expected["tier"] != "fail" and all(v[k] == value for k, value in expected.items()), "Utah tier")
        require(len(v["parcel_shapes"]) == len(v["parcel"].split(" + ")), "Utah parcel count")
        for geom in [v["geometry"], *v["parcel_shapes"]]:
            require(
                set(geom) == {"type", "coordinates"}
                and geom["type"] == "Polygon"
                and coordinates(geom["coordinates"], 2),
                "Utah polygon",
            )
