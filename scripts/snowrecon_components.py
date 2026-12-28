"""Run 78. Search whole clearable components before choosing a parcel chain."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import math
from snowrecon_handoff_audit import digest

import numpy as np
import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_inputs as inputs
import snowrecon_trim as trim

TOWNS = "留寿都村 赤井川村 共和町 仁木町 壮瞥町 洞爺湖町 上富良野町 美瑛町 富良野市 中富良野町 占冠村".split()
LIMITS = dict(tiles=1500, components=120)


class Budget:
    def __init__(self, tiles=1500, components=120):
        self.tiles, self.components = tiles, components
        self.keys = set()
        self.used = 0

    def reserve(self, keys, count=1):
        if len(self.keys | keys) > self.tiles or self.used + count > self.components:
            return False
        self.keys.update(keys)
        self.used += count
        return True


def tiles(g):
    left, top, right, bottom = b.lidar.tile_bounds(g, 17)
    return {(x, y) for x in range(left, right+1) for y in range(top, bottom+1)}


def groups(ids, edges):
    return sorted(sorted(group) for group in b.scan.components(list(ids), edges))


def coarse(g):
    # All interior z15 centres, avoiding sparse-grid omissions near a summit.
    grid = b.terrain.elevation_grid(g, stitch=b.scan.mosaic, allow_voids=True)
    values = grid[0][grid[1]]
    if not values.size or not np.isfinite(values).all():
        return None, grid[3]
    return float(np.ptp(values)), grid[3]


def inventory(rows, indices, public, pistes):
    lots = [r[0] for r in rows]
    clear, ski = bst.roles(lots, *indices[:2], public)
    def eligible(i):
        return not b.ski_overlap(lots[i], pistes) and b.status(lots[i], indices) in ("none", "notice")
    clear = [i for i in clear if eligible(i)]
    ski = [i for i in ski if eligible(i)]
    geoms = [lots[i] for i in clear]
    clusters = groups(clear, b.graph(geoms, indices[-1]))
    areas = dict(zip(clear, sh.area(b.core.to_metres(np.array(geoms), b.core.local_crs(lots[0]))))) if clear else {}
    stats = Counter(lots=len(rows), clearable=len(clear), components=len(clusters))
    keep = []
    for group in clusters:
        if sum(areas[i] for i in group) < 30000:
            continue
        g = sh.union_all([lots[i] for i in group])
        area = b.core.to_metres(g, b.core.local_crs(g)).area
        if area < 30000:
            continue
        stats["area"] += 1
        relief, source = coarse(g)
        if relief is None:
            stats["missing"] += 1
        elif relief >= 150:
            stats["relief"] += 1
            keep.append((relief, group, g, area, source))
    return stats, sorted(keep, key=lambda item: (-item[0], item[1])), ski


def windows(names, replay=False, *, floors=None):
    cells = b.read(inputs.GRID)["cells"]
    screens = set.union(*(b.scan.TARGET_SCREENS[k] for k in b.NORTH_KINDS))
    pins = {Path(x["url"]).name[:5]: x for x in b.read("scripts/snowrecon_moj2026.json")}
    features = b.scan.boundaries()
    for name in names:
        floor = (floors or {}).get(name, "active")
        codes = sorted(c for r in cells if r["town"] == name and r[floor] == "pass" and
                       r["screen"] in screens for c in r["codes"])
        if not codes and not replay:
            continue
        polygons = [ft for ft in features if ft["properties"]["N03_004"] == name]
        code, = {f["properties"]["N03_007"] for f in polygons}
        district, = {f["properties"]["N03_002"].removesuffix("振興局").removesuffix("総合") for f in polygons}
        if (district, name) in b.japan.LISTED:
            raise ValueError("listed town needs separate clearance")
        boundary = sh.union_all([sh.make_valid(sh.geometry.shape(f["geometry"])) for f in polygons])
        if replay:
            area = boundary
        else:
            halo = {x for c in codes for i, (x, _) in enumerate(b.climate.neighborhood(c))
                    if 1 <= i//5 <= 3 and 1 <= i%5 <= 3}
            area = sh.union_all([b.cell(x) for x in sorted(halo)])
        yield name, pins[code], area.intersection(boundary), boundary, len(codes)


def load(window):
    """Resolve Run 76 fingerprints against whole MOJ lots, even beyond today's window."""
    name, pin, area, boundary, _ = window
    seeds = b.read(inputs.SEEDS).get(name, {})
    wanted = {key for seed in seeds.values() for role in ("base", "ski") for key in seed[role]}
    sh.prepare(boundary)
    sh.prepare(area)
    rows, found = [], {}
    for row in trim.archive((pin, boundary)):
        if not boundary.covers(row[0]):
            continue
        if area.intersects(row[0]):
            rows.append(row)
        key = digest(row[0])
        if key in wanted:
            if key in found:
                raise ValueError("ambiguous seed lot")
            found[key] = row
    if found.keys() != wanted:
        raise ValueError("missing seed lot in " + name)
    return rows, {n: [[found[k] for k in seed[role]] for role in ("base", "ski")] for n, seed in seeds.items()}


def neighbourhood(name, seeds):
    bases = [sh.union_all([r[0] for r in base]) for base, _ in seeds.values()]
    for pid, record in b.read(inputs.TRIM)["parents"].items():
        if record["municipality"] == name and record["bases_3ha"]:
            bases.append(b.japan.japan_lots()[pid][0])
    return sh.union_all([b.scan.zone(base.centroid, 1000) for base in bases])


def reason(stats):
    return next((k for k in ("limit", "geometry", "blocked", "not_uphill") if stats[k]),
                next((k for k in bst.GATES if not stats[k]), "passed"))


def replay(name, seeds, indices, public, pistes, budget, *, comparison=True):
    """Compare only the clear bases. The upper lots are protected by design."""
    expected = b.read(inputs.SEEDS)[name]
    members = []
    for key, (base, ski) in seeds.items():
        parts = [r[0] for r in base+ski]
        clear, protected = bst.roles(parts, *indices[:2], public)
        if clear != list(range(len(base))) or protected != list(range(len(base), len(parts))):
            raise ValueError("Run 76 lot roles changed")
        g = sh.union_all(parts)
        stats = Counter()
        if not budget.reserve(tiles(g)):
            raise ValueError("historical replay budget")
        bst.evaluate(name, base, ski, indices, pistes, stats)
        gate = reason(stats)
        if gate != expected[key]["gate"]:
            raise ValueError(f"changed Run 76 verdict {name} {key} {gate}")
        old = b.lidar.msr(g) if comparison and stats["coverage"] else None
        members.append((key, base, gate, old))
        print("Matched", name, key, gate, flush=True)
    return members


def resumed_source(window):
    return b.load_window(window), {}


def source_data(ws, *, resumed=False):
    with ProcessPoolExecutor(4) as pool:
        pending = {w[0]: pool.submit(resumed_source if resumed else load, w) for w in ws}
        mask = sh.union_all([w[2].envelope.buffer(.05) for w in ws])
        sh.prepare(mask)
        indices = b.layers(mask)
        public, pistes = bst.public_index(mask), b.ski_index()
        for name, future in pending.items():
            rows, seeds = future.result()
            yield name, rows, seeds, indices, public, pistes


def spans(metrics):
    stats = (metrics or {}).get("return_msr")
    return [round(stats[k], 2) for k in ("median", "p25")] if stats else None


def compare(name):
    budget = Budget(**LIMITS)
    for _, rows, seeds, indices, public, pistes in source_data(list(windows([name], replay=True))):
        previous = replay(name, seeds, indices, public, pistes, budget)
        # Compare on the full historical base and the clear lots in its 1 km
        # neighbourhood. Do not silently pull the old ski-through into the base.
        cache = {}
        tree = sh.STRtree([row[0] for row in rows])
        for key, base, gate, old in previous:
            footprint = sh.union_all([r[0] for r in base])
            mask = b.scan.zone(footprint.centroid, 1000)
            ids = sorted(tree.query(mask.union(footprint), predicate="intersects"))
            nearby = [rows[i] for i in ids]
            clean, _ = b.filter_lots([r[0] for r in nearby], *indices[:2])
            clean = [i for i in clean if not b.ski_overlap(nearby[i][0], pistes)
                     and b.status(nearby[i][0], indices) in ("none", "notice")]
            keys = {digest(r[0]) for r in base}
            matches = [part for part in groups(clean, b.graph([nearby[i][0] for i in clean], indices[-1]))
                       if keys <= {digest(nearby[i][0]) for i in part}]
            result, trimmed = "no clear superset", None
            if matches:
                group = sh.union_all([nearby[i][0] for i in matches[0]])
                g = group.intersection(mask).union(footprint)
                token = (digest(g), digest(group))
                if token not in cache:
                    if not budget.reserve(tiles(g)):
                        cache[token] = ("limit", None)
                    else:
                        b.lidar.prefetch(g)
                        info = {}
                        metrics = b.lidar.verify(g, evidence=info)
                        result = spans(metrics) or "coverage"
                        if natural(metrics):
                            trimmed, _ = retest(name, nearby, matches[0], g, info, indices, pistes, budget,
                                               inputs.policy().get("return_graded") is True)
                        cache[token] = (result, trimmed)
                result, trimmed = cache[token]
                if trimmed:
                    print("Replay trim", key, trimmed, flush=True)
            print("Compare", name, key, gate, spans(old), bool(matches), result,
                  "trim", trimmed["gate"] if trimmed else None, flush=True)
    print("Replay tiles", len(budget.keys), "measurements", budget.used)


def study_keys(g):
    """Only omit tiles beyond the coarsest grid's interpolation and gradient halo."""
    def corner(x, y):
        n = 2**17
        return 360*x/n-180, math.degrees(math.atan(math.sinh(math.pi*(1-2*y/n))))
    halo = b.scan.zone(g, 25)
    sh.prepare(halo)
    return {(x, y) for x, y in tiles(g) if halo.intersects(sh.box(*corner(x, y), *corner(x+1, y+1)))}


def measure(g, budget, graded=False):
    from concurrent.futures import ThreadPoolExecutor
    keys = study_keys(g)
    if not budget.reserve(keys):
        return None, {}
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda k: b.lidar.load(*k, 17) is not None, sorted(keys)))
    source = b.lidar.surface(g, tile_keys=keys)
    info = {}
    metrics = b.lidar.verify(g, graded=b.graded_return if graded else None, evidence=info, source=source)
    return metrics, info


def corridor(g, info):
    from snowrecon_bst_publish import return_outline
    crs = b.core.local_crs(g)
    track = info.get("return_track")
    path = track["geometry"] if track else return_outline(info, crs, g)
    if not path:
        raise ValueError("no return corridor on reference grid")
    return b.core.to_metres(sh.geometry.shape(path), crs).buffer(50)


def trims(lots, strips, band, crs):
    """Enumerate connected expansions in increasing lot count, whole lots only."""
    local = b.core.to_metres(np.array(lots), crs)
    required = frozenset(np.flatnonzero(sh.intersects(local, band)).tolist())
    if not required:
        return
    links = trim.components(list(range(len(lots))), lots, strips)
    frontier = {required}
    while frontier:
        for ids in sorted(frontier, key=lambda x: tuple(sorted(x))):
            if len(list(trim.groups(ids, links))) == 1 and sh.union_all(local[list(ids)]).area >= 30000:
                yield sorted(ids)
        frontier = {ids | {j} for ids in frontier for i in ids for j in links[i] - ids}


def natural(metrics):
    return bool(metrics.get("return_msr") and inputs.natural_pass(metrics["return_msr"]))


def retest(name, rows, group, g, info, indices, pistes, budget, graded, *, trials=None):
    lots = [rows[i][0] for i in group]
    outcome = dict(gate="base")
    for selected in trims(lots, indices[-1], corridor(g, info), b.core.local_crs(g)):
        base = [rows[group[i]] for i in selected]
        shape = sh.union_all([lot[0] for lot in base])
        if not budget.reserve(tiles(shape)):
            return dict(gate="limit"), None
        stats = Counter()
        details = dict(region="Shiribeshi", lane="component")
        result = bst.evaluate(name, base, [], indices, pistes, stats, trim=details, component=dict(graded=graded),
                              reserve=lambda window: budget.reserve(tiles(window), count=0))
        outcome = dict(gate=reason(stats), lots=len(base), outline=digest(shape),
                       hectares=round(b.core.to_metres(shape, b.core.local_crs(shape)).area/10000, 4),
                       **{k: v for k, v in details.items() if k not in ("region", "lane")})
        if trials is not None:
            trials.append(outcome)
        if result:
            return outcome, (base, result)
        if outcome["gate"] != "tbar":
            break
    return outcome, None


def search_area(rows, candidates, strips, mask):
    """Intersect only for measurement. Restore original XML lots for every trim."""
    sh.prepare(mask)
    work = []
    for parent, (_, ids, g, _, _) in enumerate(candidates):
        if not mask.intersects(g):
            continue
        active = [i for i in ids if mask.intersects(rows[i][0])]
        for part in groups(active, b.graph([rows[i][0] for i in active], strips)):
            shape = sh.union_all([rows[i][0] for i in part]).intersection(mask)
            area = b.core.to_metres(shape, b.core.local_crs(shape)).area
            if area < 30000:
                continue
            relief, source = coarse(shape)
            if relief is None:
                raise ValueError("missing neighbourhood elevation")
            if relief >= 150:
                work.append((relief, part, shape, area, source, parent))
    return sorted(work, key=lambda r: (-r[0], r[1]))


def record(item):
    relief, group, g, area, source, parent = item
    return dict(parent=parent, mesh=b.climate.mesh_code(g.centroid.y, g.centroid.x),
                lots=len(group), hectares=round(area/10000, 4), outline=digest(g),
                coarse=source, relief=round(relief, 3), gate="limit")


def one_parcel(rows, group, ski, indices):
    lots = [r[0] for r in rows]
    geom = sh.union_all([lots[i] for i in group])
    candidates = sorted(i for i in ski if geom.distance(lots[i]) <= .0005)
    crs = b.core.local_crs(geom)
    cap = 3*b.core.to_metres(geom, crs).area
    for j in candidates:
        if b.core.to_metres(lots[j], crs).area > cap:
            continue
        if any(b.graph([lots[i], lots[j]], indices[-1], minimum=30)
               for i in group if lots[i].distance(lots[j]) <= .0005):
            yield j, geom.union(lots[j])


def backup(name, rows, group, ski, indices, pistes, budget, additions):
    stats = Counter()
    for j, union in one_parcel(rows, group, ski, indices):
        stats["eligible"] += 1
        m, _ = measure(union, budget)
        if m is None:
            stats["limit"] += 1
            continue
        if not m["return_msr"]:
            stats["coverage"] += 1
            continue
        if not natural(m):
            stats["return"] += 1
            continue
        if not budget.reserve(tiles(union)):
            stats["limit"] += 1
            continue
        tested = Counter()
        result = bst.evaluate(name, [rows[i] for i in group], [rows[j]], indices, pistes, tested,
                              reserve=lambda window: budget.reserve(tiles(window), 0))
        stats["msr"] += 1
        stats[reason(tested)] += 1
        if result:
            additions.append(result)
    return dict(stats)


def component_row(name, hold, rec, indices):
    """Publish only a re-screened union of whole lots, using the existing HB path."""
    base, outcome = hold
    geom = sh.union_all([r[0] for r in base])
    town, _ = b.japan.screen_towns({0: (geom, False)})[0]
    if not town or town in b.japan.LISTED or town[1] != name:
        raise ValueError("unconfirmed component town")
    clear, blocked = b.filter_lots([r[0] for r in base], *indices[:2])
    if blocked or len(clear) != len(base):
        raise ValueError("not a complete clear base")
    sampled = b.scan.island_terrain(geom)
    if not sampled:
        raise ValueError("lost HB terrain")
    failures, row = b.screen(name, geom, sampled, base, [], indices)
    if failures:
        raise ValueError(f"lost HB verification {failures}")
    row.update(base_clear=True, doyu_basis="municipality-absent", kokuyu_pct=0, hoan_pct=0,
               lane="component", district=town[0], area_crs=b.core.local_crs(geom),
               seed_mesh=rec["mesh"], seed_count=len(base), grown=False, floor_v1=row["floor"],
               component_ha=rec["hectares"], component_hash=rec["outline"], return_mode="natural")
    if b.lidar_upgrade(row, geom) or row["terrain_failure"] or (outcome["lift"] and not bst.contained(geom, outcome["lift"][1], None)):
        raise ValueError("component trim is not eligible")
    return row


def release(additions, records):
    """Use reserved IDs and require an independent XML audit for every new HB."""
    import snowrecon_handoff_audit as audit
    from snowrecon_bst_publish import publish
    data = inputs.cached_payload(inputs.BATCH)
    prior = {b.lot_key(r): pid for pid, r in data["plots"].items()}
    features = b.read(inputs.PLOTS)["features"]
    old = sh.STRtree([sh.geometry.shape(f["geometry"]).buffer(0) for f in features])
    fresh = []
    for row in additions:
        geom = sh.geometry.shape(row["geometry"])
        if b.lot_key(row) not in prior and not any(
                b.scan.substantial_overlap(geom, old.geometries[i]) for i in old.query(geom)):
            fresh.append(row)
    if fresh:
        publish(data, fresh)
    features = {f["properties"]["id"]: f for f in b.read(inputs.PLOTS)["features"]}
    for pid, row in data["plots"].items():
        if row.get("lane") != "component" and pid in prior.values():
            continue
        source = audit.archive((row["chiban_source"].split()[-1], [row]))
        proof = audit.audit(pid, row, features[pid], source, {})
        if proof["status"] not in inputs.PASSING or proof["outline_pct"] > .5:
            raise ValueError("HB audit failed " + pid)
        if row.get("lane") == "component":
            rec = records[row["component_hash"]]
            if not set(proof["hashes"]) <= set(rec["members"]):
                raise ValueError("trim outside clear component")
            rec.update(id=pid, audit=proof["status"])


def resumed_studies(name, rows, indices, public):
    # Rebuild the current BST base centroids for Run 78's 1 km mask. Never
    # include a lot already assigned to a published HB in a new component.
    used = set().union(*(bst.parcel_keys(r["municipality"], inputs.parcel_refs(r))
                         for r in b.read(inputs.BATCH)["plots"].values()))
    seeds = {}
    for lower, upper in bst.assemblies(rows, indices, public, Counter(), name=name):
        if not bst.parcel_keys(name, [rows[i][1] for i in lower + upper]) & used:
            seeds[len(seeds)] = ([rows[i] for i in lower], [rows[i] for i in upper])
    available = [r for r in rows if not bst.parcel_keys(name, [r[1]]) & used]
    return available, seeds


def build(*, pipeline=None):
    budget = Budget(**LIMITS)
    names = bst.PROVEN if pipeline else TOWNS
    ws = bst.windows(names, resumed=True) if pipeline else list(windows(names))
    counts = {w[0]: len(w[1]) if pipeline else w[-1] for w in ws}
    graded = inputs.policy().get("return_graded") is True
    report = {name: dict(cells=counts.get(name, 0), rows=[]) for name in names}
    full_tiles = set()
    backups, additions, records = [], [], {}
    for name, rows, seeds, indices, public, pistes in source_data(ws, resumed=bool(pipeline)):
        if pipeline:
            rows, seeds = resumed_studies(name, rows, indices, public)
            report[name]["seeds"] = len(seeds)
        if not rows:
            continue
        stats, candidates, ski = inventory(rows, indices, public, pistes)
        for _, _, geom, _, _ in candidates:
            full_tiles.update(tiles(geom))
        town = report[name]
        town.update(stats)
        studies = search_area(rows, candidates, indices[-1], neighbourhood(name, seeds))
        town["outside"] = len(candidates) - len({item[-1] for item in studies})
        for item in studies:
            _, group, geom, _, _, _ = item
            rec = record(item)
            town["rows"].append(rec)
            metrics, info = measure(geom, budget, graded)
            if metrics is None:
                continue
            rec.update(coverage=metrics["coverage_ratio"], dem1a=metrics["dem1a_sha256"],
                       msr=spans(metrics), steep=metrics["steep_msr"]["median"] if metrics["steep_msr"] else None)
            if not metrics["return_msr"]:
                rec["gate"] = "coverage"
            elif not natural(metrics) and not (graded and (metrics["graded_1a"] or 0) >= 150):
                rec["gate"] = "return"
                backups.append((rec, name, rows, group, ski))
            else:
                result, hold = retest(name, rows, group, geom, info, indices, pistes, budget, graded)
                rec.update(trim=result, gate=result["gate"])
                if hold:
                    # The study mask can cut a lot. Only the full clear parent
                    # supplies legally complete members for a published trim.
                    parent = candidates[item[-1]][1]
                    rec["members"] = sorted(digest(rows[i][0]) for i in parent)
                    records[rec["outline"]] = rec
                    additions.append(component_row(name, hold, rec, indices))
            print("Component", name, rec["mesh"], rec["relief"], rec["msr"], rec["gate"], flush=True)
        print("Inventory", name, stats, len(studies), flush=True)
    for rec, name, rows, group, ski in backups:
        rec["ski"] = backup(name, rows, group, ski, indices, pistes, budget, additions)
        print("One parcel", name, rec["mesh"], rec["ski"], flush=True)
    if pipeline:
        policy = inputs.policy()
        used = set()
        selected = []
        for row in additions:
            name = row["municipality"]
            keys = bst.parcel_keys(name, inputs.parcel_refs(row))
            if not inputs.ready(row, policy) or keys & used:
                report[name]["held"] = report[name].get("held", 0) + 1
                continue
            selected.append(row)
            used.update(keys)
        additions = selected
    if additions:
        release(additions, records)
    for name, town in report.items():
        town.update(funnel(town["rows"]))
        print("Town", name, {k:v for k,v in town.items() if k != "rows"})
    product = dict(towns=report, full_tiles=len(full_tiles), tiles=len(budget.keys), measurements=budget.used)
    print("Budget", len(full_tiles), len(budget.keys), budget.used)
    if pipeline:
        # The historical belt evidence remains a separate publication.
        for town in report.values():
            rows = town.pop("rows")
            town["stops"] = Counter(row["gate"] for row in rows)
            town["ski"] = sum((Counter(row.get("ski", {})) for row in rows), Counter())
        pipeline.write_text(json.dumps(product, ensure_ascii=False, allow_nan=False))
        return
    (inputs.ROOT / inputs.COMPONENTS).write_text(json.dumps(inputs.stamped(inputs.COMPONENTS, product),
        ensure_ascii=False, allow_nan=False, indent=1)+"\n")


def funnel(rows):
    return dict(study=len(rows), measured=sum("dem1a" in r for r in rows),
                covered=sum(bool(r.get("msr")) for r in rows), msr=sum("trim" in r for r in rows),
                trimmed=sum("hectares" in r.get("trim", {}) for r in rows),
                gates=sum(r["gate"] == "passed" for r in rows), limit=sum(r["gate"] == "limit" for r in rows),
                audit=sum("audit" in r for r in rows), published=sum("id" in r for r in rows))


def validate(data, plots, audits):
    if list(data["towns"]) != TOWNS or not (0 <= data["measurements"] <= LIMITS["components"]
                                           and 0 <= data["tiles"] <= LIMITS["tiles"]):
        raise ValueError("component scope or budget")
    if data["measurements"] < sum(t["measured"] + t["trimmed"] for t in data["towns"].values()):
        raise ValueError("component measurement count")
    published = set()
    for name, town in data["towns"].items():
        rows = town["rows"]
        counts = [town.get(k, 0) for k in ("lots", "clearable", "components", "area", "relief")]
        if (counts != sorted(counts, reverse=True) or any(town[k] != v for k, v in funnel(rows).items())
                or town.get("outside", 0) + len({r["parent"] for r in rows}) != counts[-1]
                or rows != sorted(rows, key=lambda r: -r["relief"])):
            raise ValueError("component funnel " + name)
        for r in rows:
            if not (0 <= r["parent"] < counts[-1] and r["hectares"] >= 3 and r["relief"] >= 150):
                raise ValueError("component coarse screen")
            if ("dem1a" not in r and r["gate"] != "limit" or
                    "dem1a" in r and (r["msr"] is None) != (r["gate"] == "coverage" and "trim" not in r) or
                    r.get("msr") and r["coverage"] != 1):
                raise ValueError("component coverage")
            if "trim" in r and r["trim"]["gate"] != r["gate"]:
                raise ValueError("component trim gate")
            ski = r.get("ski", {})
            if ski.get("eligible", 0) != sum(v for k, v in ski.items() if k not in ("eligible", "msr")):
                raise ValueError("ski-through funnel")
            if "id" not in r:
                continue
            pid = r["id"]
            row = plots[pid]
            evidence = r["trim"]
            shape = sh.union_all([sh.geometry.shape(g) for g in row["parcel_geometries"]])
            overlay = b.read(f"docs/snowrecon_batch/{pid}.json")
            if (pid in published or row["lane"] != "component" or row["municipality"] != name
                    or r["gate"] != "passed" or not row["base_clear"]
                    or row["kokuyu_pct"] != 0 or row["hoan_pct"] != 0
                    or row["doyu_basis"] != "municipality-absent"
                    or not set(audits[pid]["hashes"]) <= set(r["members"])
                    or not (evidence["cat"] and inputs.lift_pass(evidence["tbar"], inputs.policy()) and evidence["floor"] == "pass")
                    or evidence["road_m"] > 1000 or evidence["lots"] != len(audits[pid]["hashes"])
                    or row["component_hash"] != r["outline"] or digest(shape) != evidence["outline"]
                    or evidence["dem1a_sha256"] != row["dem1a_sha256"] or inputs.terrain_failure(row)
                    or bool(overlay["tbar"]) != evidence["tbar"]
                    or (overlay["tbar"] and not shape.covers(sh.geometry.shape(overlay["tbar"])))
                    or audits[pid]["status"] not in inputs.PASSING or r["audit"] != audits[pid]["status"]):
                raise ValueError("component publication " + pid)
            published.add(pid)
    if published != {i for i, r in plots.items() if r.get("lane") == "component"}:
        raise ValueError("component membership")


def regression():
    """Rebuild the merged Run 76 assemblies before replaying their gate decisions."""
    pins = b.read(inputs.SEEDS)
    belt = b.read(inputs.BATCH)["belt_resume"]
    if {name: counts["grown"] for name, counts in belt.items() if counts.get("grown")} != {
            name: len(rows) for name, rows in pins.items()}:
        raise ValueError("Run 76 assembly counts changed")
    sources = {w[0]: w for w in windows(pins, replay=True)}
    ws = []
    for name, ids, area, boundary, codes in bst.windows(list(pins), resumed=True):
        pin = sources[name][1]
        if codes != [Path(pin["url"]).name[:5]] or len(ids) != belt[name]["cells"]:
            raise ValueError("Run 76 window changed " + name)
        ws.append((name, pin, area, boundary, len(ids)))
    budget = Budget(**LIMITS)
    for name, rows, _, indices, public, pistes in source_data(ws):
        stats = Counter()
        rebuilt = {}
        for lower, upper in bst.assemblies(rows, indices, public, stats, name=name):
            key = str(stats["bases"])
            base, ski = [rows[i] for i in lower], [rows[i] for i in upper]
            for role, lots in (("base", base), ("ski", ski)):
                if [digest(r[0]) for r in lots] != pins[name][key][role]:
                    raise ValueError(f"changed Run 76 {role} {name} {key}")
            rebuilt[key] = (base, ski)
        if rebuilt.keys() != pins[name].keys():
            raise ValueError("Run 76 ordinals changed " + name)
        replay(name, rebuilt, indices, public, pistes, budget, comparison=False)
    if budget.used != sum(map(len, pins.values())):
        raise ValueError("incomplete Run 76 regression")
    print("Run 76 regression", budget.used, "assemblies", len(budget.keys), "tiles")


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--towns", default=",".join(TOWNS))
    group.add_argument("--replay-grown", choices=list(b.read(inputs.SEEDS)))
    group.add_argument("--regression", action="store_true")
    parser.add_argument("--pipeline-output", type=Path)
    parser.add_argument("--objective", choices=("default", "preview"), default="default")
    args = parser.parse_args()
    if args.objective == "preview":
        import snowrecon_preview_search as search
        search.run()
        return
    if args.pipeline_output:
        if args.towns.split(",") != bst.PROVEN or args.regression or args.replay_grown:
            parser.error("expected the complete resumed Run 80 cohort")
        return build(pipeline=args.pipeline_output)
    if args.regression:
        return regression()
    if args.replay_grown:
        return compare(args.replay_grown)
    if args.towns.split(",") != TOWNS:
        parser.error("generate all 11 towns in priority order")
    build()


if __name__ == "__main__":
    main()
