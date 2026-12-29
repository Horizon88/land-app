"""Common USA gates. Run after both deck builders with the external control cache directory.

Rebuild from the repository root with requirements.txt and osmium 4 installed:
    python scripts/snowrecon_bitterroot.py /path/to/bitterroot-cache
    python scripts/snowrecon_inholdings.py
    python scripts/snowrecon_us_gates.py /path/to/control-cache
Keep the integration commit in local history for the before/after comparison.

Uses main's AWDB inventory and its unambiguous NOAA GHCN SNOTEL join. Daily WESD
is the water equivalent of snow on the ground (WTEQ), in tenths of a millimeter.
"""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
import subprocess
import sys

import numpy as np

if __package__:
    from .snowrecon_inputs import stamped
    from . import snowrecon_snowline as sl, snowrecon_core as core
else:
    from snowrecon_inputs import stamped
    import snowrecon_snowline as sl
    import snowrecon_core as core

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
        if s["stateCode"] in CFG["states"]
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
    nearby = [
        k for k, (_, _, p) in sorted(inventory().items()) if sl.distance((lat, lon), p) <= radius_km
    ]
    return fitted([annual(t) for t in nearby if annual(t)])


@lru_cache(None)
def coop_inventory():
    """NOAA USC cooperative sites with enough potential SNWD coverage for sl.metric."""
    catalog = sl.fetch("ghcnd-inventory.txt", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-inventory.txt")
    candidates = {
        line[:11] for line in catalog.splitlines()
        if line.startswith("USC") and line[31:35] == "SNWD"
        and int(line[36:40]) <= sl.END - sl.SEASONS
        and int(line[41:45]) >= sl.END - 1
    }
    metadata = sl.fetch("stations", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt")
    return {
        line[:11]: (float(line[31:37]), (float(line[12:20]), float(line[21:30])))
        for line in metadata.splitlines()
        if line[:11] in candidates and float(line[31:37]) > -999
    }


@lru_cache(None)
def coop_metric(key):
    return sl.metric(sl.ghcn((key, coop_inventory()[key][0])))


def crest_side(point, crest):
    """Signed side of a configured ridge, interpolated along its dominant axis.

    Beyond the endpoints extend along that axis. Coordinates are latitude, longitude.
    """
    axis = crest["axis"]
    nodes = crest["line"]
    return point[1-axis] >= np.interp(point[axis], [p[axis] for p in nodes], [p[1-axis] for p in nodes])


def station_ladder(lat, lon, state, crest):
    """Fixed evidence order. Only floor() supplies a gating fit. No fallback."""
    point = lat, lon
    diagnostic = CFG["diagnostics"]
    line = diagnostic["crests"][crest]
    side = crest_side(point, line)
    r0 = floor(lat, lon)
    same_side = [
        annual(k) for k, (_, _, pos) in sorted(inventory().items())
        if k.split(":")[1] == state
        and sl.distance(point, pos) <= diagnostic["r1_radius_km"]
        and crest_side(pos, line) == side and annual(k)
    ]
    nearby = [
        key for key, (_, pos) in sorted(coop_inventory().items())
        if abs(lat - pos[0]) <= CFG["radius_km"] / 110
        and sl.distance(point, pos) <= CFG["radius_km"]
    ]
    coop = [coop_metric(k) for k in nearby if coop_metric(k)]
    return {
        "R0": r0,
        "R1": fitted(same_side),
        "R2": dict(fitted(r0["stations"] + coop), coop_checked=len(nearby)),
    }


def storm_days(daily, water=False):
    gaps, depths = [], []
    months = CFG["winter_months"]
    for winter in range(sl.END - sl.SEASONS + 1, sl.END + 1):
        days = sorted(
            d for d in daily if d.month in months and d.year + (d.month == months[0]) == winter
        )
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
    # Preserve decimal differences between the published measurement and cutoff.
    margin = None if value is None else float(Decimal(str(value)) - Decimal(str(threshold)))
    if upper and margin is not None:
        margin = -margin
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
    else:
        tier = "fail"
    return floor_gate, tier


def evaluate(row):
    floor_gate, _ = floor_test(row)
    gates = dict(
        floor=floor_gate,
        road=gate(row["road_m"], CFG["road_limit_m"], True),
        steep=gate(int(row["steep_sustained"]), 0, True),
        intermediate=gate(row["return_15_25_m"], CFG["minimum_return_m"]),
        transport=gate(int(row["transport"]), 1),
        capacity=gate(row["models"][CFG["active"]]["days_without_refill"], CFG["capacity_target_days"]),
    )
    # Supported vertical already includes the relief ceiling. Keep raw relief
    # as a separate gate only when it adds evidence (notably a missing fit).
    if "drop" in row and not (
        floor_gate["pass"] is False and floor_gate["value"] <= row["drop"] < CFG["minimum_vertical_m"]
    ):
        gates["vertical"] = gate(row["drop"], CFG["minimum_vertical_m"])
    failed = [k for k, g in gates.items() if g["pass"] is False]
    unknown = [k for k, g in gates.items() if g["pass"] is None]
    tier = "pass"
    binding = None
    note = {}
    if failed:
        binding = failed[0]
        tier = "fail"
        if len(failed) == 1:
            g = gates[binding]
            if (
                binding in ("floor", "vertical", "intermediate")
                and -CFG["discretion_margin_m"] <= g["margin"] < 0
                and (binding != "floor" or g["ski_ac"] > 0)
            ):
                note["shortfall"] = dict(gate=binding, value=g["value"], threshold=g["threshold"], margin=g["margin"])
                tier = "discretion"
            elif binding == "capacity" and g["value"] >= CFG["near_capacity_ratio"] * g["threshold"]:
                tier = "near"
    if unknown and tier != "fail":
        tier, binding = "unverified", unknown[0]
    return dict(tier=tier, gates=gates, binding_gate=binding, **note)


def screening_relief_m():
    return CFG["minimum_vertical_m"] - CFG["discretion_margin_m"]


def publishable(row):
    c = row["calibration"]
    return row["drop"] >= CFG["minimum_vertical_m"] or (
        row["drop"] >= screening_relief_m()
        and c["tier"] in ("discretion", "unverified")
        and "shortfall" in c
    )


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
    row["calibration"].pop("shortfall", None)
    inputs = dict(row["calibration"])
    # A short parcel with no fitted floor still needs its measured relief note.
    if row["drop"] < CFG["minimum_vertical_m"]:
        inputs["drop"] = row["drop"]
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
            vert_above_snowline_m=inputs["vert_above_floor_m"],
        )
    # Keep the legacy gross scenario separate from the active above-floor model.
    days = inputs["gross_models"]["commercial_cat"]["days_without_refill"]
    row["pilot_capacity_days" if west else "capacity_days"] = round(days, 2)


def tier_order(row):
    return ("pass", "discretion", "near", "unverified", "fail").index(row["calibration"]["tier"])


def download(path, url):
    if not path.is_file():
        tmp = path.with_suffix(".download")
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", tmp], check=True)
        tmp.replace(path)
    return path


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def outlines(cache, inputs):
    import osmium

    for state, ids in CFG["controls"].items():
        pbf = download(
            cache / (state + ".pbf"),
            "https://download.geofabrik.de/north-america/us/" + state + "-latest.osm.pbf",
        )
        with osmium.io.Reader(str(pbf)) as reader:
            timestamp = reader.header().get("osmosis_replication_timestamp")
        inputs["geofabrik"][state] = dict(timestamp=timestamp, sha256=file_digest(pbf))
        ways = (
            osmium.FileProcessor(str(pbf))
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.TagFilter(("landuse", "winter_sports")))
        )
        found = set()
        for way in ways:
            key = str(way.id)
            if key in ids:
                if not way.is_closed():
                    raise ValueError("Open winter sports way " + key)
                from shapely.geometry import Polygon

                poly = Polygon([(n.lon, n.lat) for n in way.nodes])
                if not poly.is_valid:
                    raise ValueError("Invalid control " + key)
                inputs["ways"][key] = dict(
                    version=way.version, sha256=hashlib.sha256(poly.wkb).hexdigest()
                )
                found.add(key)
                yield ids[key], key, poly
        if found != set(ids):
            raise ValueError("Missing winter sports ways " + str(set(ids) - found))


def control_terrain(cache, poly, inputs):
    from rasterio.features import geometry_mask
    from rasterio.merge import merge
    from rasterio.warp import reproject, Resampling

    crs = core.local_crs(poly)
    projected = core.to_metres(poly, crs)
    bounds = core.from_metres(projected.buffer(100), crs).bounds
    left, bottom, right, top = bounds
    tiles = []
    for y in range(math.floor(bottom) + 1, math.ceil(top) + 1):
        for x in range(math.ceil(-right), math.ceil(-left) + 1):
            tile = f"n{y}w{x}"
            url = f"https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/{tile}/USGS_13_{tile}.tif"
            tiles.append(download(cache / (tile + ".tif"), url))
            if tile not in inputs["3dep"]:
                inputs["3dep"][tile] = file_digest(tiles[-1])
    data, grid = merge(tiles, bounds=bounds)
    dem, dst = reproject(
        data[0],
        src_transform=grid,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=crs,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    z = dem.squeeze()
    mask = geometry_mask([projected], z.shape, dst, invert=True)
    if not np.all(z[mask] > 0) or not mask.any():
        raise ValueError("Missing 3DEP control elevations")
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, abs(dst.e), dst.a))))
    return z, mask, slope, abs(dst.a * dst.e)


def controls(cache, inputs):
    results = {}
    for name, key, poly in outlines(cache, inputs):
        terrain = control_terrain(cache, poly, inputs)
        z, mask = terrain[:2]
        p = poly.centroid
        result = measure(terrain, p.y, p.x)
        _, tier = floor_test(result)
        results[name] = dict(
            osm_way=key,
            lat=p.y,
            lon=p.x,
            base_m=float(z[mask].min()),
            top_m=float(z[mask].max()),
            floor_tier=tier,
            **result,
        )
        print(name, tier, result["n"], result["floor_m"], flush=True)
    return results


def deviations():
    terrain = json.loads((ROOT / "docs/snowrecon_terrain.json").read_bytes())
    for v in V2:
        key = v["snowrecon_id"]
        t = terrain[key]
        ski_ac = v["m2"] * (t["pct_15_25"] + t["pct_25_35"]) / 100 / ACRE
        estimate = capacity(ski_ac, v["drop"], "commercial_cat")
        yield dict(
            id=key,
            ski_ac=ski_ac,
            drop_m=v["drop"],
            v2_days=v["capacity_days"],
            delta_days=estimate["days_without_refill"] - v["capacity_days"],
            **estimate,
        )


def plot_id(row):
    return row["snowrecon_id"] if "snowrecon_id" in row else "BR-" + "-".join(row["ids"])


def summary(rows, legacy):
    counts = Counter()
    binding = Counter()
    for row in rows:
        if legacy:
            flags = row["gates"]
            first = next((k for k, b in flags.items() if b is False), None)
            unknown = next((k for k, b in flags.items() if b is None), None)
            tier = "fail" if first else "unverified" if unknown else "pass"
            gate_name = first or unknown
        else:
            tier = row["calibration"]["tier"]
            gate_name = row["calibration"]["binding_gate"]
        counts[tier] += 1
        binding[gate_name or "none"] += 1
    return dict(
        tiers={k: counts[k] for k in ("pass", "discretion", "near", "fail", "unverified")},
        binding=dict(binding),
    )


def control_status(tests):
    expected = {name for ways in CFG["controls"].values() for name in ways.values()}
    gaps = {}
    lost = tests.get("Lost Trail", {})
    if (
        lost.get("floor_tier") == "unverified"
        and lost.get("n") == 4
        and lost["floor_m"] is None
        and CFG["radius_km"] == 60
    ):
        gaps["Lost Trail"] = "n=4<6 within 60 km"
    accepted = set(tests) == expected and all(
        tests[name]["floor_tier"] in ("pass", "near") for name in expected - gaps.keys()
    )
    return gaps, accepted


def extrapolated_m(fit):
    height = fit["floor_m"]
    if height is None:
        return None
    elevations = [s["elev_m"] for s in fit["stations"]]
    return max(0.0, min(elevations) - height, height - max(elevations))


def report(cache):
    cache.mkdir(exist_ok=True, parents=True)
    inputs = {"geofabrik": {}, "ways": {}, "3dep": {}}
    tests = controls(cache, inputs)
    gaps, accepted = control_status(tests)
    anchor = fitted(SNOW["regions"]["McCall"]["stations"])
    decks, stations, fits = {}, set(), {}
    for name, path in (
        ("bitterroot", "docs/bitterroot/index.json"),
        ("west-us", "docs/snowrecon_inholdings.json"),
    ):
        before = json.loads(
            subprocess.check_output(["git", "show", CFG["baseline"] + ":" + path], cwd=ROOT)
        )["rows"]
        bundle = json.loads((ROOT / path).read_bytes())
        rows = bundle["rows"]
        screened = (
            sum(bundle["screened"].values())
            if "screened" in bundle
            else (bundle["counts"]["singles"] + bundle["counts"]["pairs"])
        )
        previous = set(map(plot_id, before))
        assert previous <= set(map(plot_id, rows))
        assert all(plot_id(r) in previous or ("shortfall" in r["calibration"] and publishable(r)) for r in rows)
        decks[name] = dict(
            screened=screened,
            published=len(rows),
            before=summary(before, True),
            after=summary(rows, False),
            passes=[plot_id(r) for r in rows if r["passed"]],
            discretion=[plot_id(r) for r in rows if r["calibration"]["tier"] == "discretion"],
        )
        for r in rows:
            fit = floor(r["lat"], r["lon"])
            if fit["floor_m"] != r["calibration"]["floor_m"]:
                raise ValueError("Stale fit " + plot_id(r))
            key = ",".join(s["id"] for s in fit["stations"])
            fits.setdefault(key, dict(**fit, plots=[]))["plots"].append(plot_id(r))
            stations.add(r.get("station") or r["site"])
    for name, r in tests.items():
        fit = floor(r["lat"], r["lon"])
        key = ",".join(s["id"] for s in fit["stations"])
        fits.setdefault(key, dict(**fit, plots=[]))["plots"].append(name)
    result = dict(
        baseline=CFG["baseline"],
        active=CFG["active"],
        D_star=D_STAR,
        anchor=anchor,
        controls=tests,
        control_inputs=inputs,
        known_gaps=gaps,
        controls_accepted=accepted,
        decks=decks,
        fits=[dict(f, extrapolated_m=extrapolated_m(f)) for f in fits.values()],
        storms=[weather(k) for k in sorted(stations)],
        v2_deviations=list(deviations()),
        sources=CFG["sources"],
        changes=[
            "The previous deck is retained. One shortfall within the configured discretion margin keeps its note even when missing evidence prevents discretion. Use the unrounded return and vertical measurements.",
            "Controls use OpenStreetMap winter sports polygons via Geofabrik and 10 m grids from USGS 3DEP. Only the documented Lost Trail station gap is exempt from acceptance. Gross controls are reported separately from snow-supported capacity.",
            "Use AWDB stations matched to GHCN and the unchanged McCall D-star crossing within 60 km of each centroid. Remove Bitterroot minimum station elevation and Western zone-wide floors.",
            "Require at least 150 m above the fitted line with positive 15–35 degree acreage. Unqualified fits have no floor or snow-supported capacity.",
            "Apply the configured three-day target to four private riders on terrain above the floor. Bitterroot previously gated twelve on all terrain. Integrated West previously used capacity for scoring only.",
            "Standardize the Western descent angle from 20 to 22 degrees and use unrounded DEM area. Gross commercial values remain separate from active capacity.",
            "Use complete December–March windows, 110 valid days instead of West 115, and break intervals at missing observations. WTEQ positive gains are diagnostic only.",
            "The old binary decks had no near tier. Prior binding means first failed gate in published order, then unknown. New binding prioritizes hard misses, then missing evidence, then near misses.",
            "V2 comparison uses the existing Terrarium slope percentages, plot area and route drop. It is an independent estimate, not a reconstruction of the external model.",
        ],
    )
    result = stamped("data/snowrecon_us_calibration.json", result)
    (ROOT / "data/snowrecon_us_calibration.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    print(decks)
    if not result["controls_accepted"]:
        print(
            "Acceptance pending",
            {k: v["floor_tier"] for k, v in tests.items() if v["floor_tier"] not in ("near", "pass")},
            file=sys.stderr,
        )


if __name__ == "__main__":
    report(Path(sys.argv[1]))
