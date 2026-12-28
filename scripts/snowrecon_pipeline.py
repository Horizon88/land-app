"""Replay the Run 80 priority cohort. Keep all gate decisions in the stage CLIs."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import snowrecon_batch as batch
import snowrecon_bst as bst
import snowrecon_inputs as inputs
import snowrecon_opportunity as grid

ROOT = inputs.ROOT
TOWNS = bst.PROVEN
BEFORE = "0fb6699962ddfff2049b3f394385530a8a55313da1b975fdf64ea4b4a63103ec"
MANIFEST = "scripts/snowrecon_moj2026.json"
PREVIOUS_BATCH = "e6ff9e19b0940efd0cd01bce53752a03e1e31f203f0e87125e086d66fc651bda"


def cohort(rows):
    """Reconstruct the pre-Run 80 grid, preserving the belt and A13 screens."""
    before = {}
    counts = {town: Counter() for town in TOWNS}
    for code, current in rows.items():
        r = current.copy()
        before[code] = r
        if r["town"] not in counts:
            continue
        if r["screen"] in ("limit", "unknown"):
            raise ValueError("unfinished cell " + code)
        if "resumed_from" not in r:
            continue
        c = counts[r["town"]]
        c[r["resumed_from"]] += 1
        c[r["screen"]] += 1
        r["screen"] = r.pop("resumed_from")
        r.pop("elev_src", None)
    if hashlib.sha256(grid.encode(sorted(before.items()))).hexdigest() != BEFORE:
        raise ValueError("changed cell outside the reviewed Run 80 cohort")
    return counts


def blocking(screens, stats):
    """Name the first empty stage, retaining the precise losses in BST counters."""
    if not stats["cells"]:
        return max(("forest", "park", "road", "relief"), key=lambda k: screens.get(k, 0))
    for key in ("parcels", "clear", "bases", "adjacent", "grown", *bst.GATES):
        if not stats.get(key):
            if key == "grown" and stats.get("shared_parcel"):
                return "shared_parcel"
            if key == "coverage" and not stats.get("pending"):
                return "blocked" if stats.get("blocked") else "geometry"
            return key
    if stats["tbar"] == stats.get("graded_only", 0) + stats.get("policy_hold", 0):
        return "graded_only" if stats.get("graded_only") else "policy_hold"
    return None


def preservation(previous, current):
    for pid, old in previous.items():
        if grid.encode(current.get(pid)) != grid.encode(old):
            raise ValueError("existing plot or rank changed " + pid)
    used = set()
    for pid, row in current.items():
        keys = bst.parcel_keys(row["municipality"], inputs.parcel_refs(row))
        if keys & used:
            raise ValueError("shared HB parcel " + pid)
        used.update(keys)


def cli(stage, *args, python=sys.executable, env=None):
    print("Running", stage, flush=True)
    subprocess.run([python, ROOT / "scripts" / ("snowrecon_" + stage + ".py"), *args],
                   cwd=ROOT, env=env, check=True)


def station_stage():
    cli("batch", "--region", "hokkaido", "--restation", "road", "--all-road")
    return "ran"


def refresh_belt():
    """Run 80 changes no Run 78 town, seed, HB plot or historic trim."""
    import snowrecon_components as components
    report = batch.read(inputs.COMPONENTS)
    stamps = inputs.stamp(inputs.dependencies(inputs.COMPONENTS))
    changed = {p: report["_inputs"][p] for p in stamps if stamps[p] != report["_inputs"][p]}
    if not changed:
        return
    if set(TOWNS) & set(components.TOWNS) or changed != {
        inputs.GRID: "29d3fb16742bf3a8fc82c3ce9b625721034c523c7c17d82089d49283a194c47f",
        inputs.TRIM: "746ea8df1298ad6287ff9314c621a140c17a78cd329f379d44edd6c226f71b43",
        inputs.BATCH: PREVIOUS_BATCH,
        MANIFEST: "f9cea9dc14a7972fd5007024a4a074b1d4deb3c31f9de580aeacd74b8c291173",
    }:
        raise ValueError("replay the historical component inventory")
    report["_inputs"] = stamps
    (ROOT / inputs.COMPONENTS).write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=1)+"\n")


def refresh_trim():
    """Reuse Run 74 only for the reviewed input transition with identical HB plots."""
    trim = batch.read(inputs.TRIM)
    stamps = inputs.stamp(inputs.dependencies(inputs.TRIM))
    changed = {p: trim["_inputs"][p] for p in stamps if stamps[p] != trim["_inputs"][p]}
    if not changed:
        return
    allowed = {inputs.BATCH: PREVIOUS_BATCH,
               MANIFEST: "f9cea9dc14a7972fd5007024a4a074b1d4deb3c31f9de580aeacd74b8c291173"}
    if changed != allowed:
        raise ValueError("replay trim before publishing")
    trim["_inputs"] = stamps
    (ROOT / inputs.TRIM).write_text(json.dumps(trim, ensure_ascii=False, indent=1)+"\n")


def run(model, rank_python):
    names = ",".join(TOWNS)
    previous = batch.read(inputs.BATCH)["plots"]
    cli("opportunity", "--municipalities", names, "--resume", "limit,unknown")
    grid.check_products()
    counts = cohort(grid.extend({}, batch.read(inputs.GRID)))
    with TemporaryDirectory() as temp:
        path = Path(temp) / "bst.json"
        cli("batch", "--region", "hokkaido", "--mode", "bst", "--towns", names,
            "--targets-since", "v3", "--funnel-output", path)
        funnel = json.loads(path.read_bytes())
        output = Path(temp) / "components.json"
        cli("components", "--towns", names, "--pipeline-output", output)
        components = json.loads(output.read_bytes())
    station = station_stage()
    cli("handoff_audit")
    env = os.environ.copy()
    if "SNOWRECON_RANK_PYTHONPATH" in env:
        env["PYTHONPATH"] = env["SNOWRECON_RANK_PYTHONPATH"]
    cli("batch_rank", model, python=rank_python, env=env)
    current = inputs.cached_payload(inputs.BATCH)["plots"]
    preservation(previous, current)
    if previous.keys() != current.keys():
        cli("trim")
    else:
        refresh_trim()
        refresh_belt()
    cli("handoff_audit")
    cli("policy_report")
    replay = inputs.cached_payload(inputs.RESTATION)
    road_rows = Counter(r["town"] for r in replay["rows"])
    audit = inputs.load_audit()
    policy = inputs.policy()
    additions = Counter()
    for pid in current.keys() - previous.keys():
        row = current[pid]
        if (row["terrain_basis"] != "dem1a" or row["coverage_ratio"] != 1
                or not inputs.ready(row, policy) or audit[pid]["status"] not in inputs.PASSING
                or audit[pid]["input_sha256"] != inputs.parcel_digest(row)):
            raise ValueError("unverified addition " + pid)
        additions[row["municipality"]] += 1
    towns = {}
    for name in TOWNS:
        stats = funnel[name]
        if stats["cells"] != len(set(batch.resumed_cells([name]))):
            raise ValueError("wrong target inventory " + name)
        towns[name] = dict(screens=counts[name], bst=stats, blocking_gate=blocking(counts[name], stats),
                           components=components["towns"][name], station=station,
                           station_rows=road_rows[name], published=additions[name])
        print(name, json.dumps(towns[name], ensure_ascii=False))
    product = inputs.stamped(inputs.PIPELINE, dict(
        towns=towns, audit=len(audit), ranked=len(current), station_rows=len(replay["rows"]),
        budget={k: components[k] for k in ("tiles", "measurements", "full_tiles")}))
    (ROOT / inputs.PIPELINE).write_text(json.dumps(product, ensure_ascii=False, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--towns", default=",".join(TOWNS))
    parser.add_argument("--model", type=Path)
    parser.add_argument("--rank-python", default=sys.executable)
    parser.add_argument("--objective", choices=("default", "preview"), default="default")
    args = parser.parse_args()
    if args.objective == "preview":
        import snowrecon_preview_search as search
        search.run()
        raise SystemExit
    if not args.model:
        parser.error("--model required for the default pipeline")
    if args.towns.split(",") != TOWNS:
        parser.error("expected the complete Run 80 cohort in priority order")
    run(args.model.resolve(), args.rank_python)


def current_inventory(name, rows, indices, public, pistes):
    """Both whole-lot search paths, without the live pipeline's publication step."""
    import snowrecon_components as components
    counts, studies, _ = components.inventory(rows, indices, public, pistes)
    growth = Counter()
    paths = list(bst.assemblies(rows, indices, public, growth, name=name, preview=True))
    if any(upper for _, upper in paths):
        raise ValueError("preview cannot enable ski-through")
    return dict(counts), dict(growth), studies, [path for path, _ in paths]
