"""Validate the public Carson bundle without loading the network scanner."""

import math
import re

if __package__:
    from .check_snowrecon_privacy import coordinates, require
    from .snowrecon_inputs import payload
else:
    from check_snowrecon_privacy import coordinates, require
    from snowrecon_inputs import payload

AREAS = {
    "Washoe, NV": ("Mount Rose",),
    "Carson City, NV": ("Spooner",),
    "Douglas, NV": ("Kingsbury",),
    "Alpine, CA": ("Woodfords", "Markleeville"),
    "Mono, CA": ("Walker", "Bridgeport", "June Lake", "Mammoth"),
    "Inyo, CA": ("Bishop", "Big Pine", "Lone Pine"),
}


def check_carson(data):
    require("_inputs" in data, "missing input stamp")
    data = payload("docs/snowrecon_us/carson/index.json", data)
    areas = {
        f"{r} · {c}": c[-2:] + "-" + c.split(",")[0].upper().replace(" ", "")
        for c, ranges in AREAS.items()
        for r in ranges
    }
    require(
        set(data) == {"screened", "rows"}
        and set(data["screened"]) == {r for ranges in AREAS.values() for r in ranges},
        "Carson inventory",
    )
    for counts in data["screened"].values():
        require(
            set(counts) == {"records", "singles", "pairs", "routed"}
            and all(type(counts[k]) is int for k in counts),
            "Carson counts",
        )
    numeric = set(
        (
            "lat lon m2 road_m station_km pilot_storm_days floor_stations view_rays low high drop "
            "intermediate return_15_25_m steep_max_run_m pilot_capacity_days score deck_rank "
            "usfs_adjacent blm_adjacent public_adjacent steep_sustained lift passed resort_control"
        ).split()
    )
    optional = {"floor_m", "se_m", "vert_above_snowline_m", "ski_ac_above_floor", "private_days"}
    fields = set(
        "deck area parcel snowrecon_id station floor_verdict tier return_tier binding_gate geometry parcel_shapes cat tracked gates".split()
    )
    for v in data["rows"]:
        require(set(v) == numeric | optional | fields and v["deck"] == "carson", "Carson fields")
        require(
            v["area"] in areas
            and len(v["parcel"].split(" + ")) in (1, 2)
            and all(re.fullmatch(r"[0-9]{5,14}", pid) for pid in v["parcel"].split(" + "))
            and v["snowrecon_id"] == areas[v["area"]] + "-" + v["parcel"].replace(" + ", "--")
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["floor_verdict"] in ("pass", "fail", "unverified")
            and v["tier"] in ("pass", "discretion", "near", "fail", "unverified")
            and v["return_tier"] in ("pass", "discretion", "fail")
            and v["binding_gate"]
            in (None, "floor", "vertical", "road", "steep", "intermediate", "cat", "capacity"),
            "Carson labels",
        )
        for k in numeric | optional:
            if k in optional and v["floor_verdict"] == "unverified":
                require(v[k] is None, "Carson missing fit")
            else:
                require(type(v[k]) in (int, float, bool) and math.isfinite(v[k]), "Carson metric")
        for key in ("cat", "tracked"):
            require(
                set(v[key]) <= {"feasible", "km", "round_trip_m_per_km"}
                and all(type(n) in (int, float, bool) for n in v[key].values()),
                "Carson routes",
            )
        gates = v["gates"]
        require(
            set(gates) == set("floor vertical road steep intermediate cat capacity".split())
            and (gates["capacity"] is None or type(gates["capacity"]) is bool)
            and gates["floor"] is {"pass": True, "fail": False}.get(v["floor_verdict"])
            and all(type(b) is bool for k, b in gates.items() if k not in ("floor", "capacity")),
            "Carson gates",
        )
        require(len(v["parcel_shapes"]) == len(v["parcel"].split(" + ")), "Carson parcel count")
        for geom in [v["geometry"], *v["parcel_shapes"]]:
            require(
                set(geom) == {"type", "coordinates"}
                and geom["type"] == "Polygon"
                and coordinates(geom["coordinates"], 2),
                "Carson polygon",
            )
