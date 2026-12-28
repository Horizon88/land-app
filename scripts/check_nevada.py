"""Validate the public Nevada bundle without loading the network scanner."""

import json
from pathlib import Path
import math
import re

if __package__:
    from .check_snowrecon_privacy import coordinates, require
    from .snowrecon_inputs import payload
else:
    from check_snowrecon_privacy import coordinates, require
    from snowrecon_inputs import payload

CFG = json.loads(Path(__file__).with_name("snowrecon_us_gates.json").read_bytes())

AREAS = {
    "Elko": ("Ruby", "East Humboldt", "Jarbidge", "Independence"),
    "Lander": ("Toiyabe North",),
    "Nye": ("Toiyabe South", "Toquima", "Monitor"),
    "Humboldt": ("Santa Rosa",),
}


def check_nevada(data):
    require("_inputs" in data, "missing input stamp")
    data = payload("docs/nevada/index.json", data)
    areas = {f"{r} · {c}, NV": c for c, ranges in AREAS.items() for r in ranges}
    require(
        set(data) == {"screened", "rows"}
        and set(data["screened"]) == {r for ranges in AREAS.values() for r in ranges},
        "Nevada inventory",
    )
    for counts in data["screened"].values():
        require(
            set(counts) == {"records", "singles", "pairs", "also_in"}
            and all(type(counts[k]) is int for k in ("records", "singles", "pairs")),
            "Nevada counts",
        )
        for apn, ids in counts["also_in"].items():
            require(
                re.fullmatch("[0-9]{6,8}", apn) and all(re.fullmatch("RUBY-[0-9]{3}", i) for i in ids),
                "Ruby overlap",
            )
    numeric = set(
        (
            "lat lon m2 road_m station_km pilot_storm_days floor_stations view_rays low high drop "
            "intermediate return_15_25_m steep_max_run_m pilot_capacity_days score deck_rank "
            "usfs_adjacent blm_adjacent public_adjacent steep_sustained lift passed"
        ).split()
    )
    optional = {"floor_m", "se_m", "vert_above_snowline_m", "ski_ac_above_floor", "private_days"}
    fields = set(
        "deck area parcel snowrecon_id station floor_verdict tier return_tier binding_gate geometry parcel_shapes cat tracked gates".split()
    )
    for v in data["rows"]:
        require(set(v) == numeric | optional | fields and v["deck"] == "nevada", "Nevada fields")
        require(
            v["area"] in areas
            and re.fullmatch(r"[0-9]{6,8}( \+ [0-9]{6,8})?", v["parcel"])
            and v["snowrecon_id"]
            == "NV-" + areas[v["area"]].upper() + "-" + v["parcel"].replace(" + ", "-")
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["floor_verdict"] in ("pass", "fail", "unverified")
            and v["tier"] in ("pass", "discretion", "near", "fail", "unverified")
            and v["return_tier"] in ("pass", "discretion", "fail")
            and v["binding_gate"]
            in (None, "floor", "vertical", "road", "steep", "intermediate", "cat", "capacity"),
            "Nevada labels",
        )
        for k in numeric | optional:
            if k in optional and v["floor_verdict"] == "unverified":
                require(v[k] is None, "Nevada missing fit")
            else:
                require(type(v[k]) in (int, float, bool) and math.isfinite(v[k]), "Nevada metric")
        for key in ("cat", "tracked"):
            require(
                set(v[key]) <= {"feasible", "km", "round_trip_m_per_km"}
                and all(type(n) in (int, float, bool) for n in v[key].values()),
                "Nevada routes",
            )
        gates = v["gates"]
        require(
            set(gates) == set("floor vertical road steep intermediate cat capacity".split())
            and (gates["capacity"] is None or type(gates["capacity"]) is bool)
            and gates["floor"] is {"pass": True, "fail": False}.get(v["floor_verdict"])
            and all(type(b) is bool for k, b in gates.items() if k not in ("floor", "capacity")),
            "Nevada gates",
        )
        require(
            v["passed"] is (v["tier"] == "pass")
            and v["passed"] == all(value is True for value in gates.values()),
            "Nevada pass",
        )
        if v["tier"] == "discretion":
            missing = [k for k, value in gates.items() if value is not True]
            limits = {
                "vertical": (CFG["minimum_vertical_m"], v["drop"]),
                "floor": (CFG["minimum_vertical_m"], v["vert_above_snowline_m"]),
                "intermediate": (CFG["minimum_return_m"], v["return_15_25_m"]),
            }
            key = v["binding_gate"]
            require(missing == [key] and key in limits and gates[key] is False, "Nevada discretion")
            limit, value = limits[key]
            require(
                value is not None and 0 < limit - value <= CFG["discretion_margin_m"], "Nevada margin"
            )
        require(len(v["parcel_shapes"]) == len(v["parcel"].split(" + ")), "Nevada parcel count")
        for geom in [v["geometry"], *v["parcel_shapes"]]:
            require(
                set(geom) == {"type", "coordinates"}
                and geom["type"] == "Polygon"
                and coordinates(geom["coordinates"], 2),
                "Nevada polygon",
            )
