"""Frozen Wave 2 gate fallback from #161 a8338d6c, until the shared module lands."""

from datetime import date, timedelta
from functools import lru_cache
import json
import math
from pathlib import Path
from statistics import mean, median

import numpy as np

if __package__:
    from . import snowrecon_snowline as sl
else:
    import snowrecon_snowline as sl

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads(Path(__file__).with_suffix(".json").read_bytes())
ACRE = 4046.8564224
SNOW = json.loads((ROOT / "data/snowrecon_snowline.json").read_bytes())
D_STAR = SNOW["calibration"]["D_star"]
V2 = json.loads((ROOT / "docs/snowrecon_v2.json").read_bytes())["rows"]


@lru_cache(None)
def inventory():
    sites = sl.snotel_sites()
    # Apply the same GHCN match as the public snow-line builder. Its
    # region prefix selects the unique AWDB join rather than legacy USS-only rows.
    points = {
        s["stationTriplet"]: (s["latitude"], s["longitude"])
        for s in sites
        if s["stateCode"] in {"MT", "ID", "WY", "UT", "OR", "WA", "NV"}
    }
    rows = {k: dict(point=p, region="Montana SNOTEL") for k, p in points.items()}
    result = {}
    ambiguous = set()
    for _, (key, elev, triplet) in sl.noaa(rows, sites):
        if triplet in points:
            if triplet in result:
                ambiguous.add(triplet)
            result[triplet] = (key, elev, points[triplet])
    return {k: v for k, v in result.items() if k not in ambiguous}


@lru_cache(None)
def observations(triplet):
    key, elev, _ = inventory()[triplet]
    return sl.ghcn((key, elev))


@lru_cache(None)
def annual(triplet):
    m = sl.metric(observations(triplet))
    if m:
        return dict(m, id=triplet, ghcn_id=m["id"])


def fitted(stations):
    fit = sl.fit(stations)
    height, se = sl.crossing(fit, D_STAR, "elev_m") if sl.qualifies(fit) else (None, None)
    return dict(
        floor_m=height,
        se_m=se,
        n=fit["n"],
        r2=fit["r2"],
        stations=stations,
        basis="D_star" if height is not None else "unverified",
    )


def floor(lat, lon, radius_km=CFG["radius_km"]):
    nearby = [k for k, (_, _, p) in sorted(inventory().items()) if sl.distance((lat, lon), p) <= radius_km]
    return fitted([annual(t) for t in nearby if annual(t)])


def storm_days(daily, water=False):
    gaps, depths = [], []
    months = CFG["winter_months"]
    for winter in range(sl.END - sl.SEASONS + 1, sl.END + 1):
        days = sorted(d for d in daily if d.month in months and d.year + (d.month == months[0]) == winter)
        if len(days) < CFG["min_winter_days"]:
            continue
        depths.append(median(daily[d] for d in days))
        last = prev = None
        rising = False
        for d in days:
            if prev is None or d - prev != timedelta(days=1):
                last, rising, prev = None, False, d
                continue
            delta = daily[d] - daily[prev]
            event = delta > 0 if water else delta >= CFG["snwd_gain_cm"]
            if event and not rising:
                if last:
                    gaps.append((d - last).days)
                last = d
            prev, rising = d, event
    return dict(
        interval=round(mean(gaps), 2) if gaps else None,
        pairs=len(gaps),
        winters=len(depths),
        median=round(median(depths), 2) if depths else None,
    )


@lru_cache(None)
def storm(triplet):
    key, elev, depth = observations(triplet)
    water = {}
    for row in (sl.CACHE / key).read_text().splitlines():
        if row[17:21] != "WESD":
            continue
        for i in range(31):
            cell = row[21 + i * 8 : 29 + i * 8]
            if cell[6] == " " and int(cell[:5]) >= 0:
                water[date(int(row[11:15]), int(row[15:17]), i + 1)] = int(cell[:5]) / 10
    return dict(
        triplet=triplet, ghcn_id=key, elev_m=elev, snwd=storm_days(depth), wteq=storm_days(water, True)
    )


def weather(key):
    (triplet,) = [k for k, (ghcn, _, _) in inventory().items() if ghcn == key]
    return storm(triplet)


def above_floor(terrain, floor):
    z, mask, slope, cell_m2 = terrain
    h = floor["floor_m"]
    if h is None:
        return dict(vert_above_floor_m=None, ski_ac_above_floor=None, ski_share=None)
    if not mask.any() or not np.isfinite(z[mask]).all() or not np.isfinite(slope[mask]).all():
        raise ValueError("Incomplete DEM")
    band = mask & (z >= h)
    low, high = CFG["ski_degrees"]
    ski = band & (slope >= low) & (slope <= high)
    drop = max(0.0, float(z[mask].max()) - max(float(z[mask].min()), h))
    return dict(
        vert_above_floor_m=drop,
        ski_ac_above_floor=float(ski.sum() * cell_m2 / ACRE),
        ski_share=float(ski.sum() / band.sum()) if band.any() else 0.0,
    )


def capacity(ski_ac, drop_m, model=None):
    if model is None:
        return {m: capacity(ski_ac, drop_m, m) for m in CFG["models"]}
    spec = CFG["models"][model]
    if ski_ac is None or drop_m is None:
        return dict(ac_per_day=None, days_without_refill=None)
    if drop_m <= 0:
        return dict(ac_per_day=0.0, days_without_refill=0.0)
    angle = math.radians(CFG["angle_deg"])
    laps = CFG["laps"]
    if spec.get("limit_by_lift_length"):
        lift_m = drop_m / math.sin(angle)
        budget = laps * median(v["drop"] for v in V2) / math.sin(angle)
        laps = min(laps, budget / lift_m)
    acres = spec["guests"] * laps * CFG["track_m"] * drop_m / math.tan(angle) / ACRE
    return dict(ac_per_day=acres, days_without_refill=ski_ac * CFG["usable"] / acres)


def gate(value, threshold, upper=False):
    margin = None if value is None else (threshold - value if upper else value - threshold)
    return {
        "value": value,
        "threshold": threshold,
        "margin": margin,
        "pass": None if margin is None else margin >= 0,
    }


def floor_test(row):
    floor_gate = gate(row["vert_above_floor_m"], CFG["minimum_vertical_m"])
    if row["ski_ac_above_floor"] is None:
        floor_gate["pass"] = None
    elif row["ski_ac_above_floor"] == 0:
        floor_gate["pass"] = False
    floor_gate["ski_ac"] = row["ski_ac_above_floor"]
    if floor_gate["pass"] is None:
        tier = "unverified"
    elif floor_gate["pass"]:
        tier = "pass"
    elif floor_gate["ski_ac"] > 0 and floor_gate["margin"] >= -CFG["near_floor_se"] * row["se_m"]:
        tier = "near"
    else:
        tier = "fail"
    return floor_gate, tier


def evaluate(row):
    floor_gate, floor_tier = floor_test(row)
    gates = dict(
        floor=floor_gate,
        road=gate(row["road_m"], CFG["road_limit_m"], True),
        steep=gate(int(row["steep_sustained"]), 0, True),
        intermediate=gate(row["return_15_25_m"], CFG["minimum_return_m"]),
        transport=gate(int(row["transport"]), 1),
        capacity=gate(row["models"][CFG["active"]]["days_without_refill"], CFG["capacity_target_days"]),
    )
    failed = [k for k, g in gates.items() if g["pass"] is False]
    unknown = [k for k, g in gates.items() if g["pass"] is None]
    near = {"floor"} if floor_tier == "near" else set()
    if (gates["capacity"]["value"] or 0) >= CFG["near_capacity_ratio"] * CFG["capacity_target_days"]:
        near.add("capacity")
    hard = [k for k in failed if k not in near]
    tier = "fail" if hard else "unverified" if unknown else "near" if failed else "pass"
    return dict(tier=tier, gates=gates, binding_gate=next(iter(hard or unknown or failed), None))


def measure(terrain, lat, lon):
    fit = floor(lat, lon)
    metrics = above_floor(terrain, fit)
    gross = above_floor(terrain, dict(floor_m=-math.inf))
    return dict(
        **{k: v for k, v in fit.items() if k != "stations"},
        **metrics,
        models=capacity(metrics["ski_ac_above_floor"], metrics["vert_above_floor_m"]),
        gross_models=capacity(gross["ski_ac_above_floor"], gross["vert_above_floor_m"]),
    )


def apply(row):
    west = row.get("deck") == "west-us"
    inputs = dict(row["calibration"])
    if west:
        inputs.update(
            road_m=row["road_m"],
            steep_sustained=row["steep_sustained"],
            return_15_25_m=row["return_15_25_m"],
            transport=row["cat"]["feasible"],
        )
    else:
        inputs.update(
            road_m=row["road"],
            steep_sustained=row["sustained"] > 0,
            return_15_25_m=row["return_m"],
            transport=row["cat"] or row["tbar"],
        )
    result = evaluate(inputs)
    row["calibration"].update(result)
    flags = {k: g["pass"] for k, g in result["gates"].items()}
    row.update(gates=flags, passed=result["tier"] == "pass")
    if west:
        flags["cat"] = flags.pop("transport")
        flags["vertical"] = row["drop"] >= CFG["minimum_vertical_m"]
        row.update(
            floor_verdict={True: "pass", False: "fail", None: "unverified"}[flags["floor"]],
            floor_m=inputs["floor_m"],
            se_m=inputs["se_m"],
            floor_stations=inputs["n"],
            vert_above_snowline_m=(
                round(inputs["vert_above_floor_m"], 1) if inputs["floor_m"] is not None else None
            ),
        )
    # The existing UI displays a 12-person, full-site scenario. Keep it separate
    # from the active model, which only counts ski terrain above the local floor.
    days = inputs["gross_models"]["commercial_cat"]["days_without_refill"]
    row["pilot_capacity_days" if west else "capacity_days"] = round(days, 2)


def tier_order(row):
    return ("pass", "near", "unverified", "fail").index(row["calibration"]["tier"])
