"""Offline Japan batch scenarios. Only the report and preview CSV are writable."""
from collections import Counter
import csv
import io
import json
import sys

if __package__:
    from . import snowrecon_inputs as inputs, snowrecon_merge as merge
else:
    import snowrecon_inputs as inputs
    import snowrecon_merge as merge

ROOT = inputs.ROOT
POLICY = ROOT / inputs.POLICY
REAL = ROOT / "data/snowrecon_handoff_batch.csv"
PREVIEW = ROOT / "data/snowrecon_handoff_preview.csv"
PAIR = ("return_graded", "Kamikawa")
ALL = (*PAIR, "Tohoku")


def capacity_decision(sites, assumptions):
    """Read-only rider/lap examples for private tiers, independent of policy gates."""
    import math
    rows = {}
    for pid, site in sites.items():
        options = []
        for tier in site["tiers"][1:3]:
            days, interval = tier["capacity_days"], tier["storm_days"]
            if days is None or not interval:
                options.append(None)
                continue
            # Use the unrounded ratio of the published days, never round up to an extra lap.
            total = math.floor(assumptions["riders"] * assumptions["laps_per_day"] * days / interval)
            # Show a balanced integer example within both V2 operating limits.
            examples = [(r*l, min(r,l), r, l) for r in range(1, assumptions["riders"]+1)
                        for l in range(1, assumptions["laps_per_day"]+1) if r*l <= total]
            _, _, riders, laps = max(examples, default=(0,0,0,0))
            options.append(dict(total=total, riders=riders, laps=laps))
        rows[pid] = options
    return rows


def floor_scenarios(report, plots):
    """Yield current hand-off and conditional floor versions without changing eligibility."""
    for pid in [*report["verified_ids"], *sorted(report["plots"])]:
        row = plots[pid]
        preview = report["plots"].get(pid)
        kamikawa = preview and "Kamikawa" in preview["needed"]
        version = "v2" if kamikawa else "v1"
        recorded = row.get("floor_" + version, row["floor"])
        if recorded != row["floor"]:
            raise ValueError("unexpected floor version for " + pid)
        yield pid, "conditional" if preview else "verified", "Kamikawa" if kamikawa else "Shiribeshi", version


def lift_scenarios(report, rows):
    """Pair preview totals with both regional settings, without changing the live report."""
    results = []
    for role in ("gate", "flag"):
        for graded in (False, True):
            selected = {"return_graded"} if graded else set()
            ids = [key for key, r in rows.items() if all(r["checks"].values())
                   and (r["natural"] or graded) and inputs.lift_pass(r["fits"], {"tbar_role": role})]
            def count(keys):
                return report["baseline"] + len(ids) + sum(set(p["needed"]) <= keys for p in report["plots"].values())
            results.append(dict(role=role, graded=graded, added=ids, verified=count(selected),
                                kamikawa_v2=count(selected | {"Kamikawa"})))
    return results


def scenario(policy, switches):
    regions = dict(policy["regions"])
    result = dict(policy, regions=regions)
    for key in switches:
        if key in ("Kamikawa", "Tohoku"):
            regions[key] = "v2"
        elif key != "verify-doyu":  # A registry lookup cannot establish clearance in software.
            result[key] = True
    return result


def blockers(card, policy):
    """Mirror verifiedChecksFor and the BST hold for merged Japan batch cards."""
    v = card["batch"]
    floor = v["floor_verdict"]
    region = "Kamikawa" if v.get("lane") == "kamikawa-v2" else "Tohoku" if card["rg"] == "Honshu" else None
    if region and policy["regions"].get(region) == "v2":
        floor = v.get("floor_v2", floor)
    graded = v.get("return_mode") == "graded"
    if graded:
        descent = (policy.get("return_graded") is True and
                   all((v.get(k) or 0) >= inputs.RETURN_MIN for k in ("graded_1a", "graded_3m", "graded_5m")))
    else:
        descent = v.get("return_msr") and inputs.natural_pass(v["return_msr"])
    gates = {
        "jp_base": card["jp_bonus"].get("base_clear") is True,
        "floor": floor == "pass",
        "steep": v.get("steep_msr") and v["steep_msr"]["median"] < inputs.STEEP_LIMIT,
        "return": (v.get("terrain_basis") == "dem1a" and v.get("coverage_ratio") == 1
                   and (v.get("relief_1a") or 0) >= inputs.RETURN_MIN
                   and v.get("terrain_failure") in (None, "steep") and descent),
        "cat": (v.get("cat") or {}).get("feasible") is True,
        "road": card.get("osm_road_m") is not None and card["osm_road_m"] <= 1000,
        "bst": v.get("lane") not in inputs.BST_LANES or v.get("bst_ready") is True,
    }
    return [key for key, passed in gates.items() if not passed]


def options(policy, regions):
    def floor(region):
        op = regions[region]["floor_v2"]
        return dict(label=region + " v2", default=policy["regions"].get(region, "v1"),
                    meaning="Use the local operator snow floor.",
                    evidence=f'#115 · {op["n_major"]} major bases · {op["threshold"]:g} ± {op["se"]:.1f} cm')
    return {
        "return_graded": dict(label="Graded return", default=policy.get("return_graded", False),
                              meaning="Allow a switchback inside a clearable base.",
                              evidence="#122 / #126 · ≥150 m on both 3 m and 5 m grids"),
        "Kamikawa": floor("Kamikawa"),
        "Tohoku": floor("Tohoku"),
        "accept_rinya_laser": dict(label="Forestry laser", default=policy["accept_rinya_laser"],
                                   meaning="Require calibration before using forestry elevations.",
                                   evidence="#127 · no paired observations"),
        "accept_bounded_voids": dict(label="Bounded gaps", default=policy.get("accept_bounded_voids", False),
                                     meaning="Consider small enclosed LiDAR gaps.",
                                     evidence="#130 · no qualifying batch surface"),
        "access_cat_km": dict(label="Cat access ≤2 km", default=False,
                              meaning="Preview a public-road approach to the base across clear lots only.",
                              evidence="Run 77 · require a continuous grade-limited route on eligible land"),
        "verify-doyu": dict(label="道有林 registry", default="hold",
                            meaning="Keep clearance pending until title is checked.",
                            evidence="#121 / #127 · registry confirmation required"),
    }


def evaluate(cards, plots, policy, regions):
    switches = options(policy, regions)
    before = {pid: blockers(card, policy) for pid, card in cards.items()}
    baseline = sorted(pid for pid in cards if not before[pid])
    details = {}

    def measure(keys):
        trial = scenario(policy, keys)
        ids = []
        for pid, card in cards.items():
            if not before[pid] or blockers(card, trial):
                continue
            p = plots[pid]
            required = [key for key in keys if blockers(card, scenario(policy, set(keys) - {key}))]
            gates = {"return" if key == "return_graded" else "floor" for key in required}
            if set(before[pid]) != gates or not inputs.ready(p, trial):
                raise ValueError(f"Unexplained unlock: {pid}")
            ids.append(pid)
            details[pid] = dict(municipality=p["municipality"], lane=p.get("lane", "base"),
                                gates=before[pid], needed=required, floor_v1=p.get("floor_v1", p["floor"]),
                                floor_v2=p.get("floor_v2"), return_m=p["return_msr"]["median"],
                                **{k: p.get(k) for k in ("graded_3m", "graded_5m", "relief_1a",
                                                         "road_m", "return_track_km")})
        return dict(ids=sorted(ids), count=len(ids), verified=len(baseline)+len(ids),
                    municipalities=dict(Counter(plots[i]["municipality"] for i in ids)))

    for key, item in switches.items():
        item.update(measure([key]))
    combos = [dict(switches=keys, **measure(keys)) for keys in (PAIR, ALL)]
    return dict(baseline=len(baseline), verified_ids=baseline, switches=switches, combinations=combos, plots=details)


def build():
    policy = inputs.policy(ROOT)
    # Read only the published SnowRecon view, independent of hourly country rotations.
    manifest = json.loads((ROOT / inputs.VIEW_MANIFEST).read_bytes())
    previous = json.loads((ROOT / "docs" / manifest["views"]["snowrecon"]["path"]).read_bytes())
    sources = merge.load_inputs(previous)
    plots = sources["batch"]["plots"]
    cards = {r["snowrecon_id"]: r for r in merge.build_rows(sources) if r.get("deck") == "hokkaido-batch"}
    if cards.keys() != plots.keys():
        raise ValueError("Batch membership mismatch")
    regions = json.loads((ROOT / "docs/snowrecon_snowline.json").read_bytes())["regions"]
    report = evaluate(cards, plots, policy, regions)
    real = list(csv.DictReader(REAL.read_text().splitlines()))
    sent = json.loads((ROOT / "data/snowrecon_handoff.json").read_bytes())["sent"]
    if set(report["verified_ids"]) != {r["id"] for r in real}:
        raise ValueError("Verified baseline differs from audited hand-off")
    ids = report["combinations"][0]["ids"]
    rows = csv.DictReader(io.StringIO(inputs.batch_csv({i: plots[i] for i in ids}, sent, policy=scenario(policy, PAIR))))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows.fieldnames + ["switch needed"], lineterminator="\n")
    writer.writeheader()
    seen = set()
    for row in rows:
        pid = row["id"]
        seen.add(pid)
        row["switch needed"] = " + ".join(report["switches"][k]["label"] for k in report["plots"][pid]["needed"])
        writer.writerow(row)
    if seen != set(ids) or seen.intersection(report["verified_ids"]):
        raise ValueError("Preview audit or membership mismatch")
    return inputs.stamped(inputs.POLICY_REPORT, report), output.getvalue()


def generate(check=False):
    report, preview = build()
    for path, content in [(ROOT / inputs.POLICY_REPORT, json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n"),
                          (PREVIEW, preview)]:
        if check:
            if path.read_bytes() != content.encode():
                raise ValueError(f"Stale or unexpected policy output: {path.name}")
        else:
            path.write_text(content)
    print("Batch verified", report["baseline"], "· graded + Kamikawa v2", report["combinations"][0]["verified"])


if __name__ == "__main__":
    generate("--check" in sys.argv)
