"""Reconstruct road misses from pinned whole-lot XML and measure native return stations."""
from collections import Counter
import json
import re
import numpy as np
import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_inputs as inputs


def recover(rows, wanted, roads):
    """Resolve summary-only singles and pairs uniquely without relying on XML ordering."""
    if not rows or any(not sha for _, _, sha in rows):
        raise ValueError("pinned MOJ XML required")
    found = {i: [] for i in wanted}
    parts = np.array([r[0] for r in rows])
    areas = sh.area(b.core.to_metres(parts, b.core.local_crs(parts[0])))
    minimum = min(r["area_ha"] for r in wanted.values()) * 10000 - 1
    def match(ids):
        g = sh.union_all(parts[ids])
        area = round(b.core.to_metres(g, b.core.local_crs(g)).area / 10000, 4)
        for i, row in wanted.items():
            if (area, len(ids)) != (row["area_ha"], row["parcel_count"]):
                continue
            p = b.scan.island_terrain(g)
            if (p and p["drop"] == row["vertical_m"]
                    and b.climate.mesh_code(*p["run"][0][::-1]) == row["mesh"]
                    and round(b.access(p["run"][-1], roads)[0], 2) == row["road_m"]):
                found[i].append((ids, g, p))
    for j in np.flatnonzero(areas >= minimum):
        match([int(j)])
    for j, k in sh.STRtree(parts).query(parts, predicate="intersects").T:
        if j < k and areas[j] + areas[k] >= minimum:
            match([int(j), int(k)])
    for i, matches in found.items():
        if len(matches) != 1:
            raise ValueError(f"road row {i} matched {len(matches)} assemblies")
        yield i, *matches[0]


def nearest(candidates, roads):
    hits = [(b.access(c["point"], roads), c) for c in candidates]
    return min(hits, key=lambda k: (k[0][0], -k[1]["votes"], k[1]["point"]), default=None)


def screen_station(name, g, p, parcels, indices, *, policy=None, region=None, reserve=None):
    b.lidar.prefetch(g)
    source = b.lidar.surface(g)
    evidence = {}
    t = b.lidar.verify(g, source=source, evidence=evidence, graded=b.graded_return, graded_within=p.get("base"))
    msr = t["return_msr"]
    record = dict(coverage=t["coverage_ratio"], dem=t["dem1a_sha256"],
                  median=round(msr["median"], 2) if msr else None,
                  p25=round(msr["p25"], 2) if msr else None,
                  graded=[t["graded_3m"], t["graded_5m"]])
    if not msr or not inputs.natural_pass(msr):
        if (t["graded_1a"] or 0) >= inputs.RETURN_MIN:
            record["graded_road_m"] = [
                round(b.access(evidence[key]["geometry"]["coordinates"][-1][:2], indices[4])[0], 2)
                for key in ("return_track", "graded_5m_track")
            ]
        return ["return" if msr else "coverage"], record
    trials = []
    candidates = b.lidar.stations(g, source=source, diagnostics=trials)
    if "base" in p:
        candidates = [c for c in candidates if p["base"].covers(sh.Point(c["point"]))]
    roads = indices[4]
    record["max_votes"] = max((x["votes"] for x in trials), default=0)
    best = nearest(trials, roads)
    if best and best[0][1]:
        record.update(trial_m=round(best[0][0], 2), trial_votes=best[1]["votes"], trial=best[1]["point"])
    chosen = nearest(candidates, roads)
    if not chosen:
        return ["consensus"], record
    (distance, road), station = chosen
    low = station["point"]
    crs = b.core.local_crs(g)
    grid, dst = evidence["grid"], evidence["dst"]
    y, x = np.unravel_index(np.where(evidence["inside"], grid, -np.inf).argmax(), grid.shape)
    top = list(b.core.transformer(crs, 4326)(*(dst * (x+.5, y+.5))))
    lift = bst.lift_line(b.core.to_metres(g, crs), grid, dst, crs, low, fixed_base=True)
    if reserve:
        if distance > 1000 or not road:
            return ["road"], record
        if not reserve(bst.cat_window(low, top, crs), bst.cat_window(road, low, crs)):
            return ["limit"], record
    cat = bst.cat_route(low, top, crs)
    approach = bst.cat_route(road, low, crs) if road else None
    clear, _ = b.filter_lots([r[0] for r in parcels], *indices[:2])
    floor = b.floor(name, low, region=region, version=policy["regions"].get(region),
                    source=policy.get("mesh_src", b.climate.MESH_SRC)) if policy else b.floor(name, low)
    gates = dict(road=distance <= 1000, snow=floor == "pass",
                 tbar=bool(lift and bst.contained(g, lift[1], None)),
                 cat=all(bool(c and c["feasible"]) for c in (approach, cat)),
                 steep=not t["sustained_1a"], relief=t["relief_1a"] >= 150,
                 forest=len(clear) == len(parcels), land_use=b.status(g, indices) in ("none", "notice"),
                 chiban=all(h and f.get("地番") and f.get("所在") for _, f, h in parcels))
    record.update(station=low, votes=station["votes"], road_m=round(distance, 2) if road else None,
                  gates=gates)
    failed = [key for key, ok in gates.items() if not ok
              and not (key == "tbar" and not lift and inputs.lift_pass(False, policy if policy is not None else inputs.policy()))]
    if not failed:
        record["construction"] = (top, cat, lift, evidence)
    return failed, record


def candidate(name, g, lots, indices, pistes, result, seed, previous):
    """Build only after the station gates. Retain whole-lot and registry safeguards."""
    from snowrecon_bst_publish import return_outline
    top, cat, lift, evidence = result.pop("construction")
    parts = [r[0] for r in lots]
    crs = b.core.local_crs(g)
    town, _ = b.japan.screen_towns({0: (g, False)})[0]
    p = b.scan.island_terrain(g)
    if (not town or town[1] != name or not p or b.seam_overlap(parts, crs)
            or len({h for _, _, h in lots}) != 1
            or any(not re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", f["地番"]) for _, f, _ in lots)
            or len(b.scan.components(parts, b.graph(parts, sh.STRtree([])))) != 1
            or any(b.status(part, indices) not in ("none", "notice") for part in parts)
            or b.ski_overlap(g, pistes)):
        return None
    low = result["station"]
    p["run"] = [top, low]
    summary = dict(municipality=name, mesh=b.climate.mesh_code(*top[::-1]),
                   area_ha=round(b.core.to_metres(g, crs).area / 10000, 4),
                   vertical_m=p["drop"], floor="pass", road_m=result["road_m"],
                   return_m=result["median"], steep_m=p["terrain"]["steep_max_run_m"],
                   cat=True, tbar=bool(lift), land_use=b.status(g, indices), parcel_count=len(lots))
    row = b.assembly_record(summary, g, p, lots, [], None)
    row.update(lane="restation", district=town[0], area_crs=crs, floor_v1="pass",
               coarse_road_m=previous, station_votes=result["votes"], return_mode="natural",
               seed_count=seed["parcel_count"], seed_mesh=seed["mesh"], grown=bool(result["added"]),
               lift=lift[0] if lift else {"tbar_ok": False}, routes=dict(cat=cat, tracked=None),
               overlay=dict(paths=dict(cat=cat.pop("path")), tbar=sh.geometry.mapping(lift[1]) if lift else None,
                            lines={"return": return_outline(evidence, crs, g)}))
    if town in b.japan.LISTED:
        row.update(b.registry_mode())
        row["lidar_m"], row["lidar_coverage"] = b.lidar_relief(g, optional=True)
        row.update(b.scan.resort_view(g, b.scan.resorts.anchors()[0]))
    if b.review_gate(row, g, pistes) or b.lidar_upgrade(row, g) or row["terrain_failure"]:
        return None
    return row


def growth(rows, ids, g, indices, pistes):
    """Greedy road-side extension under the whole-lot, three-lot and +50% limits."""
    crs = b.core.local_crs(g)
    parts = [r[0] for r in rows]
    tree = sh.STRtree(parts)
    limit = b.core.to_metres(g, crs).area * 1.5
    roads = indices[4]
    local = b.core.to_metres(roads.geometries.take(roads.query(g.buffer(.03))), crs)
    if not len(local):
        return
    chosen = list(ids)
    for _ in range(3):
        options = []
        for j in sorted(set(tree.query(g, predicate="intersects")) - set(chosen)):
            lot = parts[j]
            if rows[j][2] != rows[ids[0]][2]:
                continue
            union = g.union(lot)
            metric = b.core.to_metres(union, crs)
            if metric.area > limit or b.seam_overlap([parts[k] for k in chosen+[j]], crs):
                continue
            if b.shared_edge(b.core.to_metres(g, crs), b.core.to_metres(lot, crs)) < b.MIN_SHARED_M:
                continue
            if not b.filter_lots([lot], *indices[:2])[0] or b.status(union, indices) not in ("none","notice"):
                continue
            if b.ski_overlap(union, pistes):
                continue
            distance = sh.distance(local, metric).min()
            if distance < sh.distance(local, b.core.to_metres(g, crs)).min():
                options.append((distance, int(j)))
        if not options:
            return
        _, j = min(options)
        chosen.append(j)
        g = sh.union_all([parts[k] for k in chosen])
        yield chosen.copy(), g


def belt_rows(window, rows, indices, public, pistes):
    """Replay the Run 76 assembly order and native base minimum (already DEM1A)."""
    name = window[0]
    stats = Counter()
    for lower, upper in bst.assemblies(rows, indices, public, stats, name=name):
        base = sh.union_all([rows[k][0] for k in lower])
        g = sh.union_all([rows[k][0] for k in lower+upper])
        if (b.seam_overlap([rows[k][0] for k in lower+upper], b.core.local_crs(g))
                or b.ski_overlap(g, pistes) or b.status(g, indices) not in ("none", "notice")):
            continue
        ev = {}
        b.lidar.prefetch(g)
        t = b.lidar.verify(g, graded=b.graded_return, graded_within=base, evidence=ev)
        if not t["return_msr"]:
            continue
        z = ev["grid"]
        if not ev["grade_mask"].any() or z[ev["grade_mask"]].max() >= z[ev["inside"]].max():
            continue
        y, x = np.unravel_index(np.where(ev["grade_mask"], z, np.inf).argmin(), z.shape)
        low = b.core.transformer(b.core.local_crs(g), 4326)(*(ev["dst"]*(x+.5,y+.5)))
        distance, _ = b.access(low, indices[4])
        if distance > 1000:
            yield stats["bases"], lower+upper, g, dict(base=base), round(distance, 2)


def verified_controls(data, roads):
    """Recheck existing stations in place. Never move or re-rank a verified plot."""
    controls = {}
    for pid in b.read(inputs.POLICY_REPORT)["verified_ids"]:
        row = data["plots"][pid]
        distance, _ = b.access(row["run"][-1], roads)
        if round(distance, 2) != row["road_m"] or distance > 1000:
            raise ValueError("verified station changed " + pid)
        controls[pid] = row["road_m"]
    return controls


def owned_access(g, attempt, roads):
    """An on-lot route needs a qualified station and cannot beat the straight line."""
    if "station" not in attempt or "road" in attempt["failed"]:
        return False
    if any(key in attempt["failed"] for key in ("forest", "chiban", "land_use")):
        return False
    point = sh.Point(attempt["station"])
    crs = b.core.local_crs(g)
    domain = b.core.to_metres(g, crs)
    start = b.core.to_metres(point, crs)
    for j in roads.query(g, predicate="intersects"):
        road = b.core.to_metres(roads.geometries[j], crs).intersection(domain)
        line = sh.shortest_line(start, road)
        if line is not None and line.length <= 1000 and domain.covers(line):
            return True
    return False


def run():
    from concurrent.futures import ProcessPoolExecutor
    data = inputs.cached_payload(inputs.BATCH)
    misses = {i:r for i,r in enumerate(data["near_misses"]) if r["failed"] == "road"}
    names = sorted({r["municipality"] for r in misses.values()})
    belt = [k for k,v in data["belt_resume"].items() if v.get("coverage",0) > v.get("road",0)]
    windows = bst.windows(names) + bst.windows(belt, resumed=True)
    results, additions = [], []
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(b.load_window, w) for w in windows]
        mask = sh.union_all([w[2].envelope.buffer(.05) for w in windows])
        sh.prepare(mask)
        indices, public, pistes = b.layers(mask), bst.public_index(mask), b.ski_index()
        controls = verified_controls(data, indices[4])
        print("Verified in place", controls, flush=True)
        for n, (w, job) in enumerate(zip(windows, jobs)):
            name, rows = w[0], job.result()
            if n < len(names):
                wanted = {i:r for i,r in misses.items() if r["municipality"] == name}
                groups = [(i,ids,g,p,wanted[i]["road_m"]) for i,ids,g,p in recover(rows,wanted,indices[4])]
            else:
                groups = list(belt_rows(w, rows, indices, public, pistes))
                if len(groups) != data["belt_resume"][name]["coverage"]-data["belt_resume"][name]["road"]:
                    raise ValueError("belt road inventory changed")
            for i, ids, g, p, old in groups:
                report = dict(row=i, town=name, source="belt" if n>=len(names) else "near",
                              lane="verify-doyu" if name in b.VERIFY_TOWNS else "restation",
                              previous_m=old, attempts=[])
                def test(keys, geom):
                    lots = [rows[j] for j in keys]
                    failures, result = b.screen(name, geom, p, lots, [], indices, station="dem1a_msr")
                    result.update(failed=failures, added=len(keys)-len(ids))
                    result["owned_access"] = owned_access(geom, result, indices[4])
                    result["added_for_access"] = [b.japan.fingerprint([sha, fields["所在"], fields["地番"]])
                                                  for _, fields, sha in lots[len(ids):]]
                    if not failures:
                        seed = wanted[i] if n < len(names) else dict(
                            mesh=b.climate.mesh_code(*result["station"][::-1]), parcel_count=len(ids))
                        row = candidate(name, geom, lots, indices, pistes, result, seed, old)
                        if not row or any(geom.intersection(sh.geometry.shape(part)).area > 0
                                          for prior in data["plots"].values() for part in prior["parcel_geometries"]):
                            failures.append("review")
                        else:
                            additions.append(row)
                    report["attempts"].append(result)
                    print(name,i,json.dumps(result,ensure_ascii=False),flush=True)
                    return failures
                failures = test(ids,g)
                if "road" in failures or "consensus" in failures:
                    for keys, geom in growth(rows,ids,g,indices,pistes):
                        if not test(keys,geom):
                            break
                results.append(report)
    if additions:
        from snowrecon_bst_publish import publish
        print("Published", publish(data, additions))
    results.sort(key=lambda r: (r["source"] == "belt", r["row"]))
    output = inputs.stamped(inputs.RESTATION, dict(controls=controls, rows=results))
    (b.ROOT / inputs.RESTATION).write_text(
        json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
