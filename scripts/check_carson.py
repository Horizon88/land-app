"""Validate the public Carson bundle without loading the network scanner."""

import math
import re

if __package__:
    from .check_snowrecon_privacy import coordinates, require
    from .snowrecon_inputs import payload
    from . import snowrecon_us_gates as us
else:
    from check_snowrecon_privacy import coordinates, require
    from snowrecon_inputs import payload
    import snowrecon_us_gates as us

AREAS = {
    "Washoe, NV": ("Mount Rose",),
    "Carson City, NV": ("Spooner",),
    "Douglas, NV": ("Kingsbury",),
    "Alpine, CA": ("Woodfords", "Markleeville"),
    "Mono, CA": ("Walker", "Bridgeport", "June Lake", "Mammoth"),
    "Inyo, CA": ("Bishop", "Big Pine", "Lone Pine"),
}


CFG = us.CFG


def classify(v):
    """Recompute every label from measurements, ignoring supplied gates."""
    minimum = CFG["minimum_vertical_m"]
    vert = v["vert_above_snowline_m"]
    days = v["private_days"]
    ret = v["return_15_25_m"]
    cat = v["cat"]
    result = us.evaluate(
        dict(
            vert_above_floor_m=vert,
            ski_ac_above_floor=v["ski_ac_above_floor"] if vert is not None else None,
            se_m=v["se_m"],
            road_m=v["road_m"],
            steep_sustained=v["steep_sustained"],
            return_15_25_m=ret,
            transport=cat["feasible"],
            models={CFG["active"]: dict(days_without_refill=days)},
        )
    )
    gates = {("cat" if k == "transport" else k): g["pass"] for k, g in result["gates"].items()}
    gates["vertical"] = v["drop"] >= minimum
    # "cat" is the Western transport gate. Gross relief and above-floor
    # vertical stay separate. Only one measured cutoff may miss by up to 5 m.
    failed = [k for k, ok in gates.items() if ok is False]
    unknown = [k for k, ok in gates.items() if ok is None]
    shortfalls = {
        "vertical": minimum - v["drop"],
        "intermediate": CFG["minimum_return_m"] - ret,
    }
    if vert is not None and v["ski_ac_above_floor"] > 0:
        shortfalls["floor"] = minimum - vert
    binding = next(iter(failed or unknown), None)
    exception = len(failed) == 1 and 0 < shortfalls.get(binding, 0) <= CFG["discretion_margin_m"]
    # Above-floor vertical cannot exceed gross relief. When both are short
    # they are two failed gates, so neither can receive discretion.
    if unknown and failed and not exception:
        # A floor near miss cannot mask a larger shortfall with missing capacity.
        tier = "fail"
    elif exception:
        tier = "unverified" if unknown else "discretion"
        if unknown:
            binding = unknown[0]
    elif not gates["vertical"]:
        tier = "fail"
        binding = "vertical"
    else:
        tier = result["tier"]
        binding = result["binding_gate"]
        if binding == "transport":
            binding = "cat"
    return dict(
        gates=gates,
        tier=tier,
        passed=tier == "pass",
        binding_gate=binding,
        floor_verdict={True: "pass", False: "fail", None: "unverified"}[gates["floor"]],
        return_tier=(
            "pass" if gates["intermediate"] else "discretion" if tier == "discretion" else "fail"
        ),
    )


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
        "deck area parcel snowrecon_id station floor_verdict tier return_tier binding_gate geometry parcel_shapes neighbors cat tracked gates".split()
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
            if k == "private_days" and v[k] is None:
                continue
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
        expected = classify(v)
        require(
            type(v["passed"]) is bool
            and expected["tier"] != "fail"
            and all(v[k] == value for k, value in expected.items()),
            "Carson tier",
        )
        require(isinstance(v["neighbors"], list) and v["neighbors"], "Carson context")
        for line in v["neighbors"]:
            require(
                set(line) == {"type", "coordinates"}
                and line["type"] == "LineString"
                and coordinates(line["coordinates"], 1)
                and len(line["coordinates"]) >= 2,
                "Carson neighbor",
            )
        require(len(v["parcel_shapes"]) == len(v["parcel"].split(" + ")), "Carson parcel count")
        for geom in [v["geometry"], *v["parcel_shapes"]]:
            require(
                set(geom) == {"type", "coordinates"}
                and geom["type"] == "Polygon"
                and coordinates(geom["coordinates"], 2),
                "Carson polygon",
            )
