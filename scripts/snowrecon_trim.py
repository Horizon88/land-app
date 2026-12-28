"""Run 74. Reconstruct protected parents from pinned whole lots, never clip a lot."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess

import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_inputs as inputs
import snowrecon_parcel_compare as compare

# Run 74 review order: the 22 protection-only parents with at most 25% overlap.
FIRST = """E01-04 W1-05 HR1-08 PF-236 W1-03 W1-01 E01-02 HR-N7 HR-N1 W1-02 HR1-16 HR1-01
SR-OSA-A13 E14-04 SR-OG063 SR-OG055 PF-215 HR1-17 IB1-02 W1-04 HR4-02 RN-04""".split()
LANE = "trim-bst"
# Include neighbouring lots as whole shapes. This is a search window only.
MARGIN = .003


def eligible(row):
    return row.get("base_clear") is False and row.get("block_basis") in ("hoan", "kokuyu+hoan")


def lane(town):
    return LANE if town and town not in b.japan.LISTED else "verify-doyu"


def parents():
    forest = inputs.cached_payload(inputs.FOREST)
    inventory = b.japan.japan_lots()
    sent = b.excluded()
    return {pid: (forest[pid], inventory[pid][0]) for pid in dict.fromkeys(FIRST + list(forest))
            if pid not in sent and eligible(forest.get(pid, {}))}


def archive(task):
    pin, mask = task
    folder = os.getenv("SNOWRECON_MOJ_CACHE")
    raw = ((Path(folder) / Path(pin["url"]).name).read_bytes() if folder else
           subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "180", pin["url"]]))
    if len(raw) != pin["bytes"] or hashlib.sha256(raw).hexdigest() != pin["sha256"]:
        raise ValueError("MOJ checksum")
    sh.prepare(mask)
    return [(g, ref, pin["sha256"]) for g, ref in
            b.whole_lots(compare.parcels.archive_polygons(raw, labels=True)) if mask.intersects(g)]


def sources(mask):
    pins = {Path(r["url"]).name[:5]: r for r in b.read(compare.MANIFEST)}
    areas = defaultdict(list)
    sh.prepare(mask)
    for ft in b.scan.boundaries():
        g = sh.geometry.shape(ft["geometry"])
        if mask.intersects(g):
            code = ft["properties"]["N03_007"]
            areas[{"01472": "01439"}.get(code, code)].append(g)
    return [(pins[c], sh.union_all(parts)) for c, parts in sorted(areas.items())]


def reconstruct(plot, lots):
    # Whole XML lots are already de-duplicated across sheets.
    selected = {i for i, lot in enumerate(lots) if compare.majority(plot, lot)}
    union = sh.union_all([lots[i] for i in sorted(selected)])
    crs = b.core.local_crs(plot)
    local = b.core.to_metres(plot, crs)
    delta = compare.change(local, local, b.core.to_metres(union, crs))
    return selected, delta


def reconstruction_gate(ids, delta):
    if not ids:
        return "no_majority"
    return "matched" if delta <= 5 else "reconstruction_mismatch"


def extensions(base, ski, inside, links, lots):
    """Connected protection parcels, inside first. Never bridge with dropped land."""
    limit = 3 * sh.union_all([lots[i] for i in base]).area
    contacts = set().union(*(links[i] for i in base)) & ski
    feasible = {i for i in contacts if lots[i].area <= limit}
    # Try every direct parent contact before considering an outside start.
    seen = set()
    for start in sorted((feasible & inside) or feasible):
        for added in chain(start, contacts, ski, inside, links, lots, limit):
            signature = frozenset(added)
            if signature not in seen:
                seen.add(signature)
                yield added


def chain(start, contacts, ski, inside, links, lots, limit):
    pending = contacts.copy()
    added = []
    while pending and len(added) < 10:
        choices = [i for i in pending if lots[i].area <= limit]
        if not choices:
            break
        nxt = min(choices, key=lambda i: (i not in inside, -lots[i].area, i)) if added else start
        added.append(nxt)
        limit -= lots[nxt].area
        pending = (pending | (links.get(nxt, set()) & ski)) - set(added)
        yield added.copy()


def grow_base(seed, clear, inside, links, lots):
    # Backup B is only for an undersized parent component.
    size = sh.union_all([lots[i] for i in seed]).area
    if size >= 30000 or size < 20000:
        return seed
    allowed = set(seed) | (set(clear) - inside)
    graph = {i: links[i] & allowed for i in allowed}
    grown, _ = b.grow_return(seed, lots, graph, lambda g: g.area)
    return grown


def components(ids, lots, strips, minimum=b.MIN_SHARED_M):
    links = defaultdict(set)
    edges = b.graph([lots[i] for i in ids], strips, minimum=minimum)
    for i, j in edges:
        links[ids[i]].add(ids[j])
        links[ids[j]].add(ids[i])
    return links


def groups(ids, links):
    seen = set()
    for start in sorted(ids):
        if start in seen:
            continue
        group = {start}
        pending = [start]
        while pending:
            neighbors = (links[pending.pop()] & ids) - group
            group.update(neighbors)
            pending.extend(neighbors)
        seen.update(group)
        yield sorted(group)


STAGES = "no_base small_base no_ski geometry blocked coverage not_uphill road floor relief return steep cat tbar registry passed".split()


def choose(options):
    return max(options, key=lambda r: (bool(r.get("result")), STAGES.index(r["verdict"]),
                                        r.get("median", 0) if r["verdict"] == "return" else 0,
                                        r.get("relief_1a") or 0, r.get("coverage_ratio", 0),
                                        -r.get("added_ski", 0), r["base_ha"]))


def geometry(rows, ids):
    return sh.union_all([rows[i][0] for i in ids])


def inventory():
    inventory = parents()
    mask = sh.union_all([g for _, g in inventory.values()]).buffer(MARGIN)
    tasks = sources(mask)
    rows = []
    boundaries = {}
    with ProcessPoolExecutor(4) as pool:
        jobs = [pool.submit(archive, (pin, mask)) for pin, _ in tasks]
        for (pin, boundary), job in zip(tasks, jobs):
            selected = job.result()
            print(Path(pin["url"]).name, len(selected), flush=True)
            rows.extend(selected)
            boundaries[pin["sha256"]] = boundary
    return inventory, rows, boundaries


def classify(plot, rows, indices, public, occupied):
    lots = [g for g, _, _ in rows]
    inside, delta = reconstruct(plot, lots)
    gate = reconstruction_gate(inside, delta)
    report = dict(reconstruction=gate, delta_pct=round(delta, 4), parent_lots=len(inside))
    if not inside:
        return report, []
    crs = b.core.local_crs(plot)
    local = b.core.to_metres(lots, crs)
    clear, ski = bst.roles(lots, *indices[:2], public)
    _, dropped = b.filter_lots(lots, public, sh.STRtree([]))
    report["dropped"] = len(set(dropped) & inside)
    report["dropped_ids"] = sorted(set(dropped) & inside)

    def usable(i):
        g = lots[i]
        return (b.status(g, indices) in ("none", "notice") and
                not any(b.scan.substantial_overlap(g, occupied.geometries[j]) for j in occupied.query(g)))

    # Only lots touching the base search area can seed a component.
    seed = {i for i in clear if i in inside and usable(i)}
    report["clear_lots"] = len(seed)
    if not seed:
        return report, []
    clear = [i for i in clear if i in seed or (i not in inside and usable(i))]
    ski = {i for i in ski if usable(i)}
    report["ski_lots"] = len(ski & inside)
    down = components(clear, lots, indices[-1])
    up = components(clear + sorted(ski), lots, indices[-1], minimum=30)
    plans = []
    for group in groups(seed, down):
        base = grow_base(group, clear, inside, down, local)
        area = sh.union_all(local[base]).area
        entry = dict(base_ha=round(area/10000, 4), added_base=len(base)-len(group),
                     base_ids=base, ski_ids=[], added_ski=0, ski_ha=0)
        if area < 30000:
            plans.append(dict(entry, verdict="small_base"))
            continue
        options = list(extensions(base, ski, inside, up, local))
        if not options:
            plans.append(dict(entry, verdict="no_ski"))
        for slope in options:
            plans.append(dict(entry, ski_ids=slope, added_ski=len(set(slope)-inside),
                              ski_ha=round(sh.union_all(local[slope]).area/10000, 4)))
    return report, plans


def prepare(inventory, rows):
    # A single multi-sheet neighbour can extend far beyond the search buffer.
    # Load designation and land-use sources for its entire footprint.
    mask = sh.union_all([g.envelope for g, _, _ in rows]).buffer(.005)
    sh.prepare(mask)
    indices, public = b.layers(mask), bst.public_index(mask)
    tree = sh.STRtree([g for g, _, _ in rows])
    protected = b.excluded() | {pid for pid, row in b.read(inputs.BATCH)["plots"].items()
                                if row.get("lane") != LANE}
    occupied = sh.STRtree([sh.geometry.shape(f["geometry"]).buffer(0)
                           for f in b.read(inputs.PLOTS)["features"] if f["properties"]["id"] in protected])
    for pid, (meta, plot) in inventory.items():
        subset = [rows[i] for i in sorted(tree.query(plot.buffer(MARGIN), predicate="intersects"))]
        report, plans = classify(plot, subset, indices, public, occupied)
        yield pid, report, plans, subset, indices


def evaluate(plan, rows, indices, pistes, name, region, mode):
    base, upper = ([rows[i] for i in plan[k]] for k in ("base_ids", "ski_ids"))
    stats = Counter()
    details = dict(lane=mode, region=region)
    result = bst.evaluate(name, base, upper, indices, pistes, stats, trim=details)
    if result:
        reason = "passed"
    elif stats["registry"]:
        reason = "registry"
    else:
        reason = next((key for key in ("geometry", "blocked", "not_uphill") if stats[key]), None)
        if reason is None:
            reason = next(k for k in GATES if not stats[k])
    return dict(plan, **details, verdict=reason, result=result,
                passed=[k for k in GATES if stats[k] or result])


GATES = bst.GATES


def screen(inventory, rows, boundaries, *, review=None):
    climates = b.climate.plots()
    towns = b.japan.screen_towns({k: (g, False) for k, (_, g) in inventory.items()})
    pistes = b.ski_index()
    reports, results = {}, []
    for pid, record, plans, subset, indices in prepare(inventory, rows):
        meta, plot = inventory[pid]
        town, label = towns[pid]
        region = climates[pid]["region"]
        mode = lane(town)
        dropped = record.pop("dropped_ids", [])
        record.update(municipality=label, lane=mode, region=region, hoan_pct=meta["hoan_pct"],
                      block_basis=meta["block_basis"], eligible=True,
                      approximate=record["reconstruction"] == "reconstruction_mismatch")
        tested = []
        options = {n: (geometry(subset, p["base_ids"] + p["ski_ids"]), False)
                   for n, p in enumerate(plans) if p["ski_ids"]}
        locations = b.japan.screen_towns(options) if options else {}
        for n, plan in enumerate(plans):
            if not plan["ski_ids"]:
                tested.append(plan)
                continue
            site = locations[n][0]
            union = options[n][0]
            archives = {subset[i][2] for i in plan["base_ids"] + plan["ski_ids"]}
            registry = (mode != LANE or site != town or len(archives) != 1 or
                        not boundaries[next(iter(archives))].covers(union))
            print(pid, n, "base", plan["base_ha"], "ski", plan["ski_ha"], flush=True)
            tested.append(evaluate(plan, subset, indices, pistes, (site or town or (None, label))[1],
                                   region, "verify-doyu" if registry else LANE))
            if review is not None:
                review(pid, n, label, union, tested[-1])
            b.lidar.dem._raw.clear()
        record["assemblies"] = len(options)
        record["stops"] = dict(Counter(p["verdict"] for p in tested if p["ski_ids"]))
        bases = {tuple(p["base_ids"]): p for p in plans}
        record["bases_3ha"] = sum(p.get("verdict") != "small_base" for p in bases.values())
        record["grown_bases"] = sum(p["added_base"] > 0 for p in bases.values())
        record["outside_base_lots"] = sum(p["added_base"] for p in bases.values())
        record["gates"] = {k: sum(k in p.get("passed", ()) for p in tested) for k in GATES}
        if tested:
            best = choose(tested)
            result = best.pop("result", None)
            best.pop("passed", None)
            record["base_count"] = len(best["base_ids"])
            record["ski_count"] = len(best["ski_ids"])
            if best["ski_ids"]:
                record["outline_sha256"] = b.japan.fingerprint([
                    [sh.to_wkb(subset[i][0], hex=True) for i in best[k]] for k in ("base_ids", "ski_ids")])
            record.update({k: v for k, v in best.items() if k not in ("base_ids", "ski_ids")})
            if result:
                result.update(lane=LANE, parent_id=pid, approximate=record["approximate"],
                              added_base=best["added_base"], added_ski=best["added_ski"])
                if dropped:
                    result["overlay"]["lines"]["dropped"] = sh.geometry.mapping(geometry(subset, dropped))
                results.append(result)
        else:
            record["verdict"] = "no_base" if record["parent_lots"] else "no_majority"
        reports[pid] = record
        print(pid, record["reconstruction"], record["lane"], record["verdict"],
              record.get("coverage_ratio"), record.get("relief_1a"), flush=True)
    return reports, results


def main():
    data = inputs.cached_payload(inputs.BATCH)
    reports, results = screen(*inventory())
    if results or any(r.get("lane") == LANE for r in data["plots"].values()):
        from snowrecon_bst_publish import publish
        current = {b.lot_key(r): pid for pid, r in data["plots"].items() if r.get("lane") == LANE}
        additions = [r for r in results if b.lot_key(r) not in current]
        if additions:
            publish(data, additions)
        for pid, row in data["plots"].items():
            if row.get("lane") != LANE:
                continue
            if not any(b.lot_key(r) == b.lot_key(row) and r["parent_id"] == row["parent_id"] for r in results):
                raise ValueError("published trim no longer reproducible")
            record = reports[row["parent_id"]]
            record.update(child=pid, verdict="published")
        for record in reports.values():
            if record["verdict"] == "passed":
                record["verdict"] = "duplicate"
    product = inputs.stamped(inputs.TRIM, dict(parents=reports))
    (b.ROOT / inputs.TRIM).write_text(json.dumps(product, ensure_ascii=False, indent=1, allow_nan=False)+"\n")
    print("Assembly stops", sum((Counter(r["stops"]) for r in reports.values()), Counter()))
    print("Trim", len(reports), Counter(r["verdict"] for r in reports.values()))


def validate(reports, plots, audits):
    """Cross-check the funnel and HB lineage without fetching any raw archives."""
    inventory = parents()
    if list(reports) != list(inventory):
        raise ValueError("trim inventory")
    children = {pid: r for pid, r in plots.items() if r.get("lane") == LANE}
    if set(children) != {r["child"] for r in reports.values() if "child" in r}:
        raise ValueError("trim coverage")
    climates = b.climate.plots()
    for parent, (source, outline) in inventory.items():
        r = reports[parent]
        counts = [r["assemblies"]] + [r["gates"][k] for k in GATES]
        expected = {gate: sum(count for stop, count in r["stops"].items()
                              if STAGES.index(stop) > STAGES.index(gate)) for gate in GATES}
        if (r["eligible"] is not True or r["block_basis"] != source["block_basis"]
                or r["hoan_pct"] != source["hoan_pct"] or r["municipality"] != source["doyu_muni"]
                or r["region"] != climates[parent]["region"]
                or r["reconstruction"] != reconstruction_gate(r["parent_lots"], r["delta_pct"])
                or r["approximate"] != (r["reconstruction"] == "reconstruction_mismatch")
                or r["gates"] != expected or sum(r["stops"].values()) != counts[0]
                or (counts[0] and not r["bases_3ha"])
                or (counts[0] and not counts[-1] and r["verdict"] != max(r["stops"], key=STAGES.index))
                or any(not 0 <= y <= x for x, y in zip(counts, counts[1:]))
                or (r["verdict"] == "published") != ("child" in r)):
            raise ValueError("trim evidence " + parent)
        if "child" not in r:
            continue
        pid = r["child"]
        row = children[pid]
        n = len(row["base_parcels"])
        parts = [sh.geometry.shape(g) for g in row["parcel_geometries"]]
        seed = [g for g in parts[:n] if compare.majority(outline, g)]
        added = sum(not compare.majority(outline, g) for g in parts[n:])
        initial = b.core.to_metres(sh.union_all(seed), row["area_crs"]).area
        digest = b.japan.fingerprint([[sh.to_wkb(g, hex=True) for g in group]
                                      for group in (parts[:n], parts[n:])])
        if (not seed or r["lane"] != LANE or row["parent_id"] != parent
                or any(r[k] != row[k] for k in ("added_base", "added_ski", "approximate"))
                or n - len(seed) != r["added_base"] or r["added_base"] > 3 or added != r["added_ski"]
                or (r["added_base"] and (initial >= 30000 or row["base_ha"] * 10000 > 1.5 * initial))
                or digest != r["outline_sha256"] or not counts[-1]
                or audits.get(pid, {}).get("status") not in inputs.PASSING):
            raise ValueError("trim child " + pid)


if __name__ == "__main__":
    main()
