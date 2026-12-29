"""Validate the public Southern Utah bundle without loading the network scanner."""

import math
import re

if __package__:
    from .check_snowrecon_privacy import coordinates, require
    from .snowrecon_inputs import payload
else:
    from check_snowrecon_privacy import coordinates, require
    from snowrecon_inputs import payload

AREAS = {
    "Beaver": ("Tushar West",),
    "Piute": ("Tushar East", "Sevier Plateau"),
    "Iron": ("Markagunt West",),
    "Garfield": ("Markagunt East", "Sevier South"),
    "Sevier": ("Fish Lake",),
    "Sanpete": ("Wasatch West",),
    "Emery": ("Wasatch East",),
}


def check_plateaus(data):
    require("_inputs" in data, "missing input stamp")
    data = payload("docs/snowrecon_us/plateaus/index.json", data)
    areas = {f"{r} · {c}, UT": c for c, ranges in AREAS.items() for r in ranges}
    require(
        set(data) == {"screened", "rows"}
        and set(data["screened"]) == {r for ranges in AREAS.values() for r in ranges},
        "Southern Utah inventory",
    )
    for counts in data["screened"].values():
        require(
            set(counts) == {"records", "singles", "pairs", "routed"}
            and all(type(counts[k]) is int for k in counts),
            "Southern Utah counts",
        )
    numeric = set(
        (
            "lat lon m2 road_m station_km pilot_storm_days floor_stations view_rays low high drop "
            "intermediate return_15_25_m steep_max_run_m pilot_capacity_days score deck_rank "
        ).split()
    )
    flags = set("usfs_adjacent blm_adjacent public_adjacent steep_sustained lift passed".split())
    fit_fields = {"r2", "min_station_m", "max_station_m"}
    optional = {"floor_m", "se_m", "vert_above_snowline_m", "ski_ac_above_floor", "private_days"}
    fields = set(
        "deck area parcel snowrecon_id station floor_verdict tier return_tier binding_gate geometry parcel_shapes cat tracked gates".split()
    )
    for v in data["rows"]:
        require(
            set(v) == numeric | flags | fit_fields | optional | fields and v["deck"] == "plateaus",
            "Southern Utah fields",
        )
        require(
            v["area"] in areas
            and len(v["parcel"].split(" + ")) in (1, 2)
            and all(re.fullmatch(r"(?=.*[0-9])[A-Z0-9-]{2,40}", pid) for pid in v["parcel"].split(" + "))
            and v["snowrecon_id"]
            == "UT-" + areas[v["area"]].upper().replace(" ", "") + "-" + v["parcel"].replace(" + ", "--")
            and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"])
            and v["floor_verdict"] in ("pass", "fail", "unverified")
            and v["tier"] in ("pass", "discretion", "near", "fail", "unverified")
            and v["return_tier"] in ("pass", "discretion", "fail")
            and v["binding_gate"]
            in (None, "floor", "vertical", "road", "steep", "intermediate", "cat", "capacity"),
            "Southern Utah labels",
        )
        require(all(type(v[k]) is bool for k in flags), "Southern Utah flags")
        for k in fit_fields:
            require(v[k] is None or (type(v[k]) in (float, int) and math.isfinite(v[k])), "Fit metric")
        for k in numeric | optional:
            if k in optional and v["floor_verdict"] == "unverified":
                require(v[k] is None, "Southern Utah missing fit")
            else:
                require(type(v[k]) in (int, float) and math.isfinite(v[k]), "Southern Utah metric")
        for key in ("cat", "tracked"):
            require(
                set(v[key]) <= {"feasible", "km", "round_trip_m_per_km"}
                and all(type(n) in (int, float, bool) for n in v[key].values()),
                "Southern Utah routes",
            )
        gates = v["gates"]
        require(
            set(gates) == set("floor vertical road steep intermediate cat capacity".split())
            and (gates["capacity"] is None or type(gates["capacity"]) is bool)
            and gates["floor"] is {"pass": True, "fail": False}.get(v["floor_verdict"])
            and all(type(b) is bool for k, b in gates.items() if k not in ("floor", "capacity")),
            "Southern Utah gates",
        )
        require(len(v["parcel_shapes"]) == len(v["parcel"].split(" + ")), "Southern Utah parcel count")
        for geom in [v["geometry"], *v["parcel_shapes"]]:
            require(
                set(geom) == {"type", "coordinates"}
                and geom["type"] == "Polygon"
                and coordinates(geom["coordinates"], 2),
                "Southern Utah polygon",
            )
