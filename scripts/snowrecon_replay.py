"""Replay historical gate failures without relaxing the live batch policy."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import numpy as np
import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_inputs as inputs
from snowrecon_scan import japan
from snowrecon_inputs import ROOT, BATCH, RDCL


def municipalities(lots, polygons, *, policy=None):
    """Live acceptance requires explicit adoption of the boundary rule."""
    if (policy or {}).get("allow_near_miss_replay") is not True:
        return None
    return preview_municipalities(lots, polygons)


def preview_municipalities(lots, polygons):
    """Source keys come from the municipality code of each whole-lot XML archive."""
    keys = set()
    for geom, source in lots:
        hits = {town for town, poly in polygons.items() if poly.contains(geom.centroid)}
        if hits != {source}:
            return None
        keys.add(source)
    union = sh.union_all([g for g, _ in lots])
    if not 1 <= len(keys) <= 2 or not sh.union_all([polygons[k] for k in keys]).covers(union):
        return None
    return dict(municipality=" / ".join(sorted(k[1] for k in keys)),
                handoff_lane="verify-doyu" if keys & japan.LISTED else None)


def access_ok(hit):
    return hit is not None and hit["distance_m"] <= 1000


def annotate(row, gate):
    return dict(row, replayed=dict(verdict="rejected" if gate else "passed", gate=gate))


def recover(window, rows, indices, wanted):
    """The historical summaries have no lot IDs. Require one unique measured match."""
    name = window[0]
    eligible, found = [], defaultdict(dict)
    # Replay island growth for larger assemblies. Singles and pairs can be
    # matched directly from complete touching lots, without a DEM for every pair.
    if any(r["parcel_count"] > 2 for r in wanted):
        groups = b.candidates(*window, indices, Counter(), rows, eligible=eligible)
    else:
        groups = ()
    def match(lots, result=None):
        geom = sh.union_all([x[0] for x in lots])
        area = round(b.core.to_metres(geom, b.core.local_crs(geom)).area / 10000, 4)
        for i, row in enumerate(wanted):
            if (len(lots), area) != (row["parcel_count"], row["area_ha"]):
                continue
            p = result or b.scan.island_terrain(geom)
            if not p or p["drop"] != row["vertical_m"]:
                continue
            failures, old = b.screen(name, geom, p, lots, [], indices, summary_only=True)
            if failures not in ([], ["road"]) or not old:
                continue
            if b.miss(old, "road" if failures else "boundary") == row:
                found[i][b.lot_key(dict(municipality=name, parcels=[x[1] for x in lots]))] = geom, p, lots
    for _, p, lots, _ in groups:
        if len(lots) > 2:
            match(lots, p)
    geoms = np.array([r[0] for r in rows])
    areas = sh.area(b.core.to_metres(geoms, b.core.local_crs(window[2])))
    minimum = min(r["area_ha"] for r in wanted)*10000 - 1
    for i in np.flatnonzero(areas >= minimum):
        match([rows[i]])
    for i, j in sh.STRtree(geoms).query(geoms, predicate="intersects").T:
        if i < j and areas[i]+areas[j] >= minimum:
            match([rows[i], rows[j]])
    for i, row in enumerate(wanted):
        if len(found[i]) != 1:
            raise ValueError(f"{name} {row['mesh']} {row['area_ha']} has {len(found[i])} matches")
    return [next(iter(found[i].values())) for i in range(len(wanted))], eligible


def growth(eligible, matches, *, review=None):
    geoms = [r[0] for r in eligible]
    links = defaultdict(set)
    for i, j in b.graph(geoms, sh.STRtree([])):
        links[i].add(j)
        links[j].add(i)
    def measure(g):
        b.lidar.prefetch(g)
        stats = b.lidar.msr(g)
        return stats["return_msr"]["median"] if stats else -1
    for n, (_, _, lots) in enumerate(matches):
        if len(lots) != 1:
            continue
        seed = [eligible.index(lots[0])]
        ids, span = b.grow_return(seed, geoms, links, measure)
        if review is not None:
            if len(ids) > 1 and span >= 0:
                review(n, [eligible[i] for i in ids])
            continue
        print("Growth", lots[0][1]["地番"], "added", len(ids)-1, "median", span if span >= 0 else None,
              flush=True)


def source_map(mask):
    by_code, parts = {}, defaultdict(list)
    for f in b.scan.boundaries():
        props = f["properties"]
        key = ((props["N03_002"] or "").removesuffix("振興局").removesuffix("総合"), props["N03_004"])
        by_code[props["N03_007"]] = key
        g = sh.geometry.shape(f["geometry"])
        if g.intersects(mask):
            parts[key].append(sh.make_valid(g))
    archives = {r["sha256"]: by_code[Path(r["url"]).name[:5]]
                for r in b.read("scripts/snowrecon_moj2026.json") if Path(r["url"]).name[:5] in by_code}
    return archives, {key: sh.union_all(gs) for key, gs in parts.items()}


def restore(window):
    rows = b.load_window(window)
    if not rows or any(not h for _, _, h in rows):
        raise ValueError("Replay requires pinned MOJ archives")
    return rows


def run(gates, towns, *, review=None):
    if not gates or gates - {"road", "boundary"}:
        raise ValueError("expected road,boundary")
    data = b.read(BATCH)
    previous = data.pop("_inputs")
    for key, digest in inputs.stamp([p for p in inputs.dependencies(BATCH) if p != RDCL]).items():
        if previous.get(key) != digest:
            raise ValueError("stale batch input " + key)
    wanted = defaultdict(list)
    for i, row in enumerate(data["near_misses"]):
        if row["failed"] in gates and row["municipality"] in towns:
            wanted[row["municipality"]].append((i, {k: v for k, v in row.items() if k != "replayed"}))
    if not wanted:
        raise ValueError("no matching near misses")
    windows = [w for verify in (None, b.VERIFY_TOWNS)
               for w in b.windows(b.TARGET, b.KINDS, verify) if w[0] in wanted]
    if set(wanted) != {w[0] for w in windows}:
        raise ValueError("missing source window")
    mask = sh.union_all([w[2].envelope.buffer(.05) for w in windows])
    sh.prepare(mask)
    policy = b.read("scripts/snowrecon_policy.json")
    additions = []
    with ProcessPoolExecutor(4) as pool:
        pending = {w[0]: pool.submit(restore, w) for w in windows}
        indices = b.layers(mask)
        sources, polygons = source_map(mask)
        pistes = b.ski_index()
        manifest = b.read(RDCL) if (ROOT / RDCL).exists() else {}
        for w in windows:
            name = w[0]
            rows = pending[name].result()
            matches, eligible = recover(w, rows, indices, [r for _, r in wanted[name]])
            area = sh.union_all([b.scan.zone(sh.Point(p["run"][-1]), 2010) for _, p, _ in matches])
            gsi = b.scan.gsi_road_index(area, manifest=manifest)
            for (i, row), (geom, p, lots) in zip(wanted[name], matches):
                result = evaluate(row, geom, p, lots, rows, indices, sources, polygons, pistes, gsi)
                if review is not None:
                    review(i, result)
                    continue
                # Preserve the historical what-if verdicts even with publication disabled.
                if not result["gate"] and policy.get("allow_near_miss_replay") is True:
                    candidate = build_candidate(row, geom, p, lots, rows, indices, sources, pistes, gsi, result)
                    if any(geom.intersection(sh.geometry.shape(part)).area > 0
                           for prior in [*data["plots"].values(), *additions] for part in prior["parcel_geometries"]):
                        result["gate"] = "duplicate"
                    else:
                        additions.append(candidate)
                print("Replay", i, json.dumps(result, ensure_ascii=False), flush=True)
                data["near_misses"][i] = annotate(row, result["gate"])
            if eligible and name == "ニセコ町":
                if review is None:
                    growth(eligible, matches)
                else:
                    def grown(n, lots):
                        i, row = wanted[name][n]
                        geom = sh.union_all([lot[0] for lot in lots])
                        sample = b.scan.island_terrain(geom)
                        review(f"{i}/growth", evaluate(row, geom, sample, lots, rows, indices,
                                                       sources, polygons, pistes, gsi))
                    growth(eligible, matches, review=grown)
    if review is not None:
        return
    (ROOT / RDCL).write_text(json.dumps(dict(sorted(manifest.items())), indent=1)+"\n")
    if additions:
        from snowrecon_bst_publish import publish
        print("New HB plots", publish(data, additions))
        return
    (ROOT / BATCH).write_text(json.dumps(inputs.stamped(BATCH, data), ensure_ascii=False,
                                         allow_nan=False, indent=1)+"\n")


def cat_access(road, low, crs, rows, indices):
    """Test the existing grade-limited path to the base, including both endpoints."""
    route = bst.cat_route(road, low, crs)
    if not route or not route["feasible"]:
        return "no feasible path"
    line = sh.LineString([road, *route["path"], low])
    length = b.core.to_metres(line, crs).length
    if length > 2000:
        return "over 2 km"
    parts = [g for g, _, _ in rows if g.intersects(line)]
    clear, _ = b.filter_lots(parts, *indices[:2])
    domain = sh.union_all([parts[i] for i in clear if b.status(parts[i], indices) in ("none", "notice")])
    return "clear" if domain.covers(line) else "unproven corridor"


def evaluate(row, geom, p, lots, rows, indices, sources, polygons, pistes, gsi):
    low = p["run"][-1]
    osm = b.access(low, indices[4], details=True)
    public = b.access(low, gsi, details=True)
    hit = min((x for x in (osm, public) if x), key=lambda x: x["distance_m"])
    parts = [g for g, _, _ in lots]
    town = preview_municipalities([(g, sources[h]) for g, _, h in lots], polygons)
    crs = b.core.local_crs(geom)
    b.lidar.prefetch(geom)
    evidence = {}
    t = b.lidar.verify(geom, graded=b.graded_return, evidence=evidence)
    cat = bst.cat_route(hit["point"], p["run"][0], crs)
    lift = None
    if "grid" in evidence:
        lift = bst.lift_line(b.core.to_metres(geom, crs), evidence["grid"], evidence["dst"], crs, hit["point"])
    clear, _ = b.filter_lots(parts, *indices[:2])
    gates = {
        "boundary": town is not None,
        "seam": not b.seam_overlap(parts, crs),
        "shared_edge": len(b.scan.components(parts, b.graph(parts, sh.STRtree([])))) == 1,
        "forest": len(clear) == len(parts),
        "land_use": all(b.status(g, indices) in ("none", "notice") for g in parts+[geom]),
        "active_resort": not b.ski_overlap(geom, pistes),
        "snow": b.floor(row["municipality"], low) == "pass",
        "road": access_ok(hit),
        "coverage": t["terrain_basis"] == "dem1a",
        "relief": (t["relief_1a"] or 0) >= 150,
        "steep": t["sustained_1a"] is False,
        "return": bool(t["return_msr"] and inputs.natural_pass(t["return_msr"])),
        "cat": bool(cat and cat["feasible"]),
        "tbar": bool(lift and bst.contained(geom, lift[1], None)),
    }
    if not gates["coverage"]:
        for key in ("steep", "return", "tbar"):
            gates[key] = None
    failed = [k for k, passed in gates.items() if passed is False]
    proposal = None
    if "road" in failed and hit["distance_m"] <= 2000:
        proposal = cat_access(hit["point"], low, crs, rows, indices)
    return dict(mesh=row["mesh"], town=row["municipality"], area=row["area_ha"], osm=row["road_m"],
                gsi=public if public and public["distance_m"] <= 2000 else None, access=hit,
                median=(t["return_msr"] or {}).get("median"), p25=(t["return_msr"] or {}).get("p25"),
                steep=(t["steep_msr"] or {}).get("median"), coverage=t["coverage_ratio"],
                graded=[t["graded_3m"], t["graded_5m"]], cat=gates["cat"],
                tbar=gates["tbar"] if "grid" in evidence else None, cat_access=proposal,
                lane=town and town["handoff_lane"], failed=failed, gate=failed[0] if failed else None)


def build_candidate(row, geom, p, lots, rows, indices, sources, pistes, gsi, result):
    """Recheck standard HB publication gates before reserving any ID."""
    lane = "replay-access" if row["failed"] == "road" else "replay-boundary"
    inputs.require_replay_policy([dict(row, lane=lane)], b.read("scripts/snowrecon_policy.json"))
    blocked = [g for g, _, _ in rows if g.intersects(geom) and b.filter_lots([g], *indices[:2])[1]]
    roads = b.scan.combined_roads(indices[4], gsi)
    failures, candidate = b.screen(row["municipality"], geom, p, lots, blocked,
                                   (*indices[:4], roads, indices[5]))
    if failures:
        raise ValueError(f"lost HB gates {failures}")
    candidate.update(lane=lane,
                     district=sources[lots[0][2]][0], area_crs=b.core.local_crs(geom),
                     seed_count=len(lots), seed_mesh=row["mesh"], grown=False,
                     floor_v1=row["floor"], return_mode="natural")
    if result["lane"]:
        candidate.update(b.registry_mode())
        candidate["lidar_m"], candidate["lidar_coverage"] = b.lidar_relief(geom, optional=True)
        candidate.update(b.scan.resort_view(geom, b.scan.resorts.anchors()[0]))
    if b.review_gate(candidate, geom, pistes) or b.lidar_upgrade(candidate, geom) or candidate["terrain_failure"]:
        raise ValueError("lost HB review gate")
    access = result["access"]
    if access["road_src"] == "gsi_rdcl":
        candidate.update(road_src="gsi_rdcl", rdCtg=access["rdCtg"], replay_road=access)
    return candidate
