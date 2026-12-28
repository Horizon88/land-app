"""Reconcile batch assemblies against checksum-pinned MOJ XML and the AMX baseline."""
import hashlib
import json
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.ops import transform

import snowrecon_batch as batch
import snowrecon_core as core
import snowrecon_inputs as inputs
import snowrecon_parcel_compare as compare
from snowrecon_inputs import ROOT, parcel_refs

MANIFEST = {r["sha256"]: r["url"] for r in batch.read(compare.MANIFEST)}


def scope(rows):
    policy = inputs.policy()
    return {pid: r for pid, r in rows.items() if inputs.ready(r, policy)
            or r.get("lane") or r.get("handoff_lane") or r.get("return_mode") == "graded"
            or "laser" in r.get("terrain_basis", "")}


def key(p):
    return p.get("所在"), p.get("地番")


def digest(g):
    rounded = sh.transform(g, lambda xy: np.round(xy, 6))
    return hashlib.sha256(sh.to_wkb(sh.normalize(rounded), byte_order=1)).hexdigest()


def archive(task):
    sha, rows = task
    url = MANIFEST[sha]
    folder = os.getenv("SNOWRECON_MOJ_CACHE")
    raw = ((Path(folder) / Path(url).name).read_bytes() if folder else
           subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "180", url]))
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("MOJ archive checksum changed")
    wanted = {key(p) for row in rows for p in parcel_refs(row)}
    missing = {digest(sh.geometry.shape(g)) for row in rows for p, g in
               zip(parcel_refs(row), row["parcel_geometries"]) if not all(key(p))}
    lots = compare.parcels.archive_polygons(raw, labels=True)
    return {key(p): g for g, p in batch.whole_lots(lots)
            if key(p) in wanted or (missing and digest(g) in missing)}


def match(row, source):
    refs = parcel_refs(row)
    parts = row["parcel_geometries"]
    errors, matches = [], []
    if len(parts) != len(refs) or len(parts) != row["parcel_count"] or not parts:
        errors.append("chiban missing")
    if len(set(key(p) for p in refs)) != len(refs):
        errors.append("duplicate")
    for p, part in zip(refs, parts):
        g = source.get(key(p))
        if not all(key(p)):
            # A recovered number requires updating the reserved lot identity before release.
            if any(digest(candidate) == digest(sh.geometry.shape(part)) for candidate in source.values()):
                errors.append("candidate found")
            errors.append("chiban missing")
        elif g is None or digest(g) != digest(sh.geometry.shape(part)):
            errors.append("shape mismatch")
        else:
            matches.append(g)
    return matches, sorted(set(errors))


def repair(feature, union):
    plot = sh.geometry.shape(feature["geometry"])
    project = core.japan_equal_area(union)
    a, b = (transform(project, g) for g in (plot, union))
    delta = compare.change(b, a, b)
    if delta > .5:
        feature["geometry"] = sh.geometry.mapping(union)
    return delta


def neighbors(path, row, lot):
    if path.exists():
        return False
    batch.write_neighbors(path, row, lot)
    return True


def metrics(plot, union, row):
    project = core.japan_equal_area(union)
    a, b = (transform(project, g) for g in (plot, union))
    seams = sh.union_all([compare.bounds(k).boundary for k in batch.honshu.tiles(union.buffer(.0001))])
    near = transform(project, seams).buffer(1)
    old = compare.reconstruction(union, batch.honshu.fude)
    return dict(outline_pct=compare.change(b, a, b),
                old_pct=compare.change(b, transform(project, old), b),
                seam_pct=100 * b.boundary.intersection(near).length / b.length,
                centroid_m=a.centroid.distance(b.centroid),
                area_pct=100 * abs(a.area - b.area) / b.area,
                recorded_area_pct=100 * abs(row["area_ha"] * 10000 - b.area) / b.area)


def audit(pid, row, feature, source, prior, *, preview=False):
    sha = row.get("chiban_source", "").split(" ")[-1]
    matches, errors = match(row, source)
    if sha not in MANIFEST:
        errors.append("unpinned")
    result = dict(lane=row.get("handoff_lane") or row.get("lane") or "hokkaido-batch",
                  parcels=row["parcel_count"], archive=Path(MANIFEST.get(sha, "")).name,
                  sha256=sha if sha in MANIFEST else None, input_sha256=inputs.parcel_digest(row),
                  hashes=[digest(g) for g in matches], errors=errors, fixes=[])
    if errors:
        result["status"] = "chiban pending" if "chiban missing" in errors else "mismatch"
        return result
    union = sh.union_all(matches)
    delta = repair(feature, union)
    if prior.get("input_sha256") == result["input_sha256"] and delta <= .5:
        result["fixes"] = prior["fixes"].copy()
    if delta > .5:
        result["fixes"].append(f"outline {delta:.6f}%")
    path = ROOT / f"docs/snowrecon_neighbors/{pid}.geojson"
    if not preview and neighbors(path, row, union) and "neighbors" not in result["fixes"]:
        result["fixes"].append("neighbors")
    m = metrics(sh.geometry.shape(feature["geometry"]), union, row)
    if m["outline_pct"] > .5 or m["centroid_m"] > 1 or max(m["area_pct"], m["recorded_area_pct"]) > 1:
        errors.append("placement")
    result.update({k: round(v, 6) for k, v in m.items()})
    result["status"] = ("mismatch" if errors else "re-survey flag" if m["old_pct"] > 1 else
                        "seam fixed" if any(f.startswith("outline") for f in result["fixes"]) else "ok")
    return result


def main():
    if inputs.parcel_source()["name"] != "amx2024":
        raise ValueError("Use default AMX baseline")
    rows = batch.read(inputs.BATCH)["plots"]
    selected = scope(rows)
    bundle = batch.read(inputs.PLOTS)
    features = {f["properties"]["id"]: f for f in bundle["features"]}
    groups = {}
    for pid, row in selected.items():
        groups.setdefault(row.get("chiban_source", "").split(" ")[-1], {})[pid] = row
    prior, reports = inputs.load_audit(), {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {sha: pool.submit(archive, (sha, list(group.values())))
                for sha, group in groups.items() if sha in MANIFEST}
        for sha, group in groups.items():
            source = jobs[sha].result() if sha in jobs else {}
            for pid, row in group.items():
                reports[pid] = audit(pid, row, features[pid], source, prior.get(pid, {}))
                print(pid, reports[pid]["status"], reports[pid]["errors"], flush=True)
    if any(sh.geometry.shape(f["geometry"]) != sh.geometry.shape(features[f["properties"]["id"]]["geometry"])
           for f in batch.read(inputs.PLOTS)["features"] if f["properties"]["id"] in selected):
        (ROOT / inputs.PLOTS).write_text(json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    product = inputs.stamped(inputs.HANDOFF_AUDIT, {"plots": reports})
    (ROOT / inputs.HANDOFF_AUDIT).write_text(json.dumps(product, sort_keys=True, indent=2) + "\n")
    (ROOT / "data/snowrecon_handoff_batch.csv").write_text(batch.handoff(rows))


if __name__ == "__main__":
    main()
