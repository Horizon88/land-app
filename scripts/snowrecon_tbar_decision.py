"""Run 84. Rebuild the recorded Run 82 terminal whole lots. Never write the HB deck."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import shapely as sh
import snowrecon_batch as b
import snowrecon_batch_rank as rank
import snowrecon_bst as bst
import snowrecon_components as components
import snowrecon_handoff_audit as audit
import snowrecon_inputs as inputs
from snowrecon_policy_report import lift_scenarios
from snowrecon_tbar import CLEARANCE, profile_metrics

SEEDS = "scripts/snowrecon_tbar_seeds.json"


def inventory():
    history = inputs.cached_payload(inputs.RETURN_SCALE)["history"]
    stops = [r for r in history if r["stop"] == "tbar"]
    targets = {r["row"]: r for r in stops if r["kind"] != "study"}
    pins = b.read(SEEDS)
    if targets.keys() != pins.keys() or any(
            not any(s["study"] == r["row"] for s in pins.values())
            for r in stops if r["kind"] == "study"):
        raise ValueError("unresolved historical T-bar stop")
    return targets, pins, [r["row"] for r in stops if r["kind"] == "study"]


def restore(targets, pins):
    """Resolve normalized whole-lot hashes from pinned XML before checking the union hash."""
    archives = {r["sha256"]: r for r in b.read("scripts/snowrecon_moj2026.json")}
    wanted = defaultdict(set)
    for p in pins.values():
        wanted[p["archive"]].update(p["base"] + p["ski"])
    lots = {}
    boundaries = b.scan.boundaries()
    for sha, keys in wanted.items():
        pin = archives[sha]
        code = Path(pin["url"]).name[:5]
        mask = sh.union_all([sh.make_valid(sh.geometry.shape(f["geometry"])) for f in boundaries
                             if f["properties"]["N03_007"] == code])
        for item in components.trim.archive((pin, mask)):
            key = audit.digest(item[0])
            if key in keys:
                if (sha, key) in lots:
                    raise ValueError("ambiguous MOJ lot")
                lots[sha, key] = item
    for pid, pin in pins.items():
        lower, upper = ([lots[pin["archive"], k] for k in pin[role]] for role in ("base", "ski"))
        geom = sh.union_all([r[0] for r in lower + upper])
        if audit.digest(geom) != pid:
            raise ValueError("Run 82 outline mismatch")
        yield pid, (targets[pid]["town"], lower, upper, geom)


def efficiency(cat, vertical):
    # Every edge is constrained by routes.shortest_path(..., limit=25).
    if not cat or cat.get("feasible") is not True or cat["max_grade"] > 25 or vertical <= 0:
        raise ValueError("no feasible cat route")
    return dict(cat_km=cat["cat_route_km"], cat_km_per_100m=round(cat["cat_route_km"]*100/vertical, 4),
                cat_max_deg=cat["max_grade"], share_le25=1.0)


def evaluate(pid, target, item, indices, pistes, town):
    name, lower, upper, geom = item
    base = sh.union_all([g for g, _, _ in lower])
    crs = b.core.local_crs(geom)
    local = b.core.to_metres(base, crs)
    stats, review = Counter(), {}
    # Base-only components can continue through the flag branch without publishing.
    # The separate ski-through proposal stays disabled and stops at the historic gate.
    role = "gate" if upper else "flag"
    bst.evaluate(name, lower, upper, indices, pistes, stats, component=None if upper else dict(graded=True),
                 policy=dict(inputs.policy(), tbar_role=role), review=review)
    if (components.reason(stats) != ("tbar" if upper else "passed")
            or not stats["cat"] or review["lift"]):
        raise ValueError(f"{pid}: changed historical stop")
    m, ev = review["metrics"], review["evidence"]
    if ([m["graded_3m"], m["graded_5m"]] != target["graded"] or
            m["return_msr"]["median"] != target["median"] or m["return_msr"]["p25"] != target["p25"]
            or (not upper and (m["dem1a_sha256"] != target["dem"] or round(review["road"], 2) != target["road"]))):
        raise ValueError("changed DEM1A evidence")
    lift = bst.lift_line(local, ev["grid"], ev["dst"], crs, review["road_point"], diagnose=True)
    cat = review["cat"]
    natural = components.natural(m)
    vertical = m["return_msr"]["median"] if natural else m["graded_1a"]
    clear, _ = b.filter_lots([g for g, _, _ in lower], *indices[:2])
    track = ev["return_track"]["geometry"]
    track5 = ev["graded_5m_track"]["geometry"]
    parts = lower + upper
    sha, = {r[2] for r in parts}
    refs = [r[1] for r in parts]
    row = dict(municipality=name, parcels=refs, parcel_count=len(parts), area_ha=b.core.to_metres(geom, crs).area/10000,
               parcel_geometries=[sh.geometry.mapping(r[0]) for r in parts], chiban_source="MOJ 2026 XML "+sha)
    proof = audit.audit(pid, row, dict(geometry=sh.geometry.mapping(geom)),
                        {audit.key(ref): g for g, ref, _ in parts}, {}, preview=True)
    plans = [p for p, _ in b.permits.features(b.japan.CACHE / "A13-15_01_GML.zip", base.envelope.buffer(.001))]
    permit = b.permits.permit_level(0, local.intersection(b.core.to_metres(sh.union_all(plans), crs)).area/10000)
    location, label = town
    listed = location in b.japan.LISTED
    lane = "verify-doyu" if listed else "ski-through" if upper else "base"
    checks = dict(boundary=bool(location and location[1] == name), unlisted=not listed,
                  clear=len(clear) == len(lower), area=local.area >= 30000, base_only=not upper,
                  land_use=b.status(geom, indices) in ("none", "notice"), permit=permit in ("light", "standard"),
                  ski_exclusion=not b.ski_overlap(geom, pistes), coverage=m["coverage_ratio"] == 1,
                  snow=bool(stats["floor"]), relief=m["relief_1a"] >= 150, road=review["road"] <= 1000,
                  steep=m["steep_msr"]["median"] < 100, descent=vertical >= 150,
                  track=all(base.covers(sh.geometry.shape(t)) for t in (track, track5)),
                  cat=cat["feasible"], audit=proof["status"] in inputs.PASSING and not proof["fixes"])
    result = dict(town=name, boundary=label, lane=lane, checks=checks, audit=proof["status"],
                  lots=len(parts), base_ha=round(local.area/10000, 4), permit=permit,
                  road_m=round(review["road"], 2), dem=m["dem1a_sha256"], relief=m["relief_1a"],
                  median=m["return_msr"]["median"], p25=m["return_msr"]["p25"], steep=m["steep_msr"]["median"],
                  natural=natural, graded=target["graded"], fits=bool(review["lift"]), lift=lift,
                  **efficiency(cat, vertical))
    if all(checks.values()):
        if inputs.terrain_failure(dict(m, return_mode="natural" if natural else "graded")):
            raise ValueError("failed DEM1A gate")
        result["map"] = dict(base=sh.geometry.mapping(base), cat=cat["path"], track=track,
                             parcels=[dict(ref, geometry=g) for ref, g in zip(refs, row["parcel_geometries"])])
    print(name, pid[:12], proof["status"], lift["reason"], [k for k,v in checks.items() if not v], flush=True)
    return result


def planner_key(item):
    pid, row = item
    order = rank.order((pid, dict(row, return_msr=dict(median=row["median"]))))
    return (*order[:-1], row["cat_km_per_100m"], pid)


def build(model=None):
    targets, pins, studies = inventory()
    items = dict(restore(targets, pins))
    lots = {k: r[-1] for k, r in items.items()}
    mask = sh.union_all([g.envelope.buffer(.05) for g in lots.values()])
    sh.prepare(mask)
    indices, pistes = b.layers(mask), b.ski_index()
    towns = b.japan.screen_towns({k:(g,False) for k,g in lots.items()})
    rows = {k: evaluate(k, targets[k], item, indices, pistes, towns[k]) for k,item in items.items()}
    views = rank.batch_views(lots, endpoints=True)
    if model:
        with rank.model_directory(model):
            for pid, weather in rank.weather_data(model, lots, {k:dict(municipality=r["town"]) for k,r in rows.items()}):
                if pins[pid]["weather"] != weather:
                    raise ValueError("V2 measurements changed")
    for pid, r in rows.items():
        r["targets"] = views[pid].pop("targets")
        r["planner"] = dict(views[pid], **pins[pid]["weather"], gate="lane" if "map" in r else "pending")
    rows = dict(sorted(rows.items(), key=planner_key))
    for n, r in enumerate(rows.values(), 1):
        r["rank"] = n if "map" in r else None
    scenarios = lift_scenarios(inputs.cached_payload(inputs.POLICY_REPORT), rows)
    return dict(studies=studies, rows=rows, scenarios=scenarios)


def validate(data):
    """Recompute the decision from committed evidence, without a network or model."""
    targets, pins, studies = inventory()
    rows = data["rows"]
    if (targets.keys() != rows.keys() or studies != data["studies"]
            or list(rows.items()) != sorted(rows.items(), key=planner_key)
            or data["scenarios"] != lift_scenarios(inputs.cached_payload(inputs.POLICY_REPORT), rows)):
        raise ValueError("lift preview inventory, order or counts")
    existing = [sh.geometry.shape(f["geometry"]).buffer(0) for f in b.read(inputs.PLOTS)["features"]]
    for n, (pid, row) in enumerate(rows.items(), 1):
        target, pin = targets[pid], pins[pid]
        weather, p = pin["weather"], row["planner"]
        key = weather["station_id"]
        inputs.validate_planner(p, dict(series={key: weather["series_sha256"]},
                                        stations={key: dict(enName=weather["station"])}))
        lift = row["lift"]
        metrics = profile_metrics(lift["length"], lift["profile"], lift["sides"], lift["clear"])
        if (row["fits"] or not metrics["reason"] or any(lift[k] != v for k, v in metrics.items())
                or any(p[k] != v for k,v in weather.items()) or set(row["targets"]) != set(p["view_osm"])
                or any(row[k] != target[k] for k in ("town", "graded", "median", "p25"))):
            raise ValueError("lift profile or source evidence")
        natural = inputs.natural_pass(row)
        cat = efficiency(dict(feasible=row["checks"]["cat"], cat_route_km=row["cat_km"],
                              max_grade=row["cat_max_deg"]), row["median"] if natural else min(row["graded"]))
        gates = set("boundary unlisted clear area base_only land_use permit ski_exclusion coverage snow "
                    "relief road steep descent track cat audit".split())
        eligible = all(v is True for v in row["checks"].values())
        if (row["natural"] != natural or set(row["checks"]) != gates or any(row[k] != v for k,v in cat.items())
                or eligible != ("map" in row) or row["rank"] != (n if eligible else None)):
            raise ValueError("lift gates or cat efficiency")
        if not eligible:
            continue
        m = row["map"]
        base = sh.geometry.shape(m["base"])
        parcels = [sh.geometry.shape(r["geometry"]) for r in m["parcels"]]
        crs = b.core.local_crs(base)
        local = b.core.to_metres(base, crs)
        line = b.core.to_metres(sh.LineString(lift["line"]), crs)
        clear = local.buffer(-CLEARANCE).covers(line) and local.boundary.distance(line) >= CLEARANCE-1e-7
        if (pin["ski"] or row["lane"] != "base" or row["audit"] not in inputs.PASSING
                or row["permit"] not in ("light", "standard") or row["steep"] >= 100 or row["relief"] < 150
                or row["road_m"] > 1000 or row["road_m"] != target["road"] or row["dem"] != target["dem"]
                or (not natural and min(row["graded"]) < 150) or local.area < 30000
                or abs(local.area/10000-row["base_ha"]) > .000051 or len(parcels) != row["lots"]
                or sorted(map(audit.digest, parcels)) != sorted(pin["base"]) or audit.digest(base) != pid
                or not base.equals(sh.union_all(parcels)) or not base.covers(sh.geometry.shape(m["track"]))
                or any(b.scan.substantial_overlap(base, g) for g in existing)
                or abs(b.core.to_metres(sh.LineString(m["cat"]), crs).length-row["cat_km"]*1000) > .51
                or abs(line.length-lift["length"]) > .001 or clear != lift["clear"]):
            raise ValueError("ineligible lift preview "+pid)
        existing.append(base)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenarios", choices=["gate,flag"], default="gate,flag")
    parser.add_argument("--graded", choices=["off,on"], default="off,on")
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    data = build(args.model)
    validate(data)
    print(data["scenarios"])
    path = inputs.ROOT / inputs.TBAR_DECISION
    path.write_text(json.dumps(inputs.stamped(inputs.TBAR_DECISION, data), indent=1,
                               ensure_ascii=False, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
