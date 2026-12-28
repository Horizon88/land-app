"""Runs 61–64. Japan parcel-first screen. Keep raw MOJ data in memory."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
import shapely as sh
import snowrecon_core as core
import snowrecon_lidar as lidar
import snowrecon_landuse as land
import snowrecon_permits as permits
import snowrecon_scan as scan
from snowrecon_scan import climate, honshu, japan, routes, terrain
import snowrecon_inputs as inputs
from snowrecon_inputs import BST_LANES, NORTHERN, parcel_refs, ROOT, DOYU_POLYGONS, TARGETS, companion, PARK, TOYA_PARK, exclusion_csv, lidar_failure, terrain_failure
from snowrecon_parcel_compare import bounds

TOWNS = "伊達市 壮瞥町 洞爺湖町 枝幸町 共和町 赤井川村 仁木町 小樽市 留寿都村 幌加内町 泊村 浜頓別町 登別市 札幌市 積丹町 室蘭市 神恵内村 古平町 白老町 余市町".split()
NORTH_KINDS = ("open", "open_except_parcels")
TARGET = ROOT / TARGETS
KINDS = ("open", "open_except_parcels", "limit")


def read(path):
    return json.loads((ROOT / path).read_bytes())


def cell(code):
    centre = dict(climate.neighborhood(code))[code]
    x, y = centre
    return sh.box(x - 1 / 160, y - 1 / 240, x + 1 / 160, y + 1 / 240)


BELT_TOWNS = "留寿都村 赤井川村 共和町 仁木町 壮瞥町 洞爺湖町 上富良野町 美瑛町 富良野市".split()

# Version 3 includes the complete active v2 lists for historical replay.
TARGET_SHA = "a63380a3782143c374babca9cdbcba84a55b26794d0cbde857b0d0d92814af1d"


VERIFY_TOWNS = "ニセコ町 倶知安町 蘭越町 真狩村 喜茂別町 京極町 黒松内町 寿都町".split()


def verify_cells(towns):
    # v2 excludes doyu at stage one, before relief or parcel sampling.
    return [code for row in read("docs/snowrecon_opportunity.json")["cells"]
            if row["town"] in towns and (row["screen"] == "doyu" or "doyu_screen" in row) and row["active"] == "pass"
            for code in row["codes"]]


def preview_cells(towns, kinds):
    """Apply the same target categories to the unadopted Kamikawa floor."""
    screens = set().union(*(scan.TARGET_SCREENS[k] for k in kinds))
    return [code for row in read("docs/snowrecon_opportunity.json")["cells"]
            if row["town"] in towns and row["region"] == "Kamikawa"
            and row.get("resumed_from", row["screen"]) in screens and row["v2"] == "pass"
            for code in row["codes"]]


def town_targets(data, kinds, towns):
    from snowrecon_inputs import GRID
    allowed = {code for group in read(GRID)["cells"] if group["town"] in towns
               for code in group["codes"]}
    return [c for k in kinds for c in data[k] if c in allowed]


def resumed_cells(towns):
    """Only newly open screens. Kamikawa remains a separate v2 preview."""
    from snowrecon_inputs import GRID
    from snowrecon_bst import PREVIEW
    screens = set().union(*(scan.TARGET_SCREENS[k] for k in NORTH_KINDS))
    for group in read(GRID)["cells"]:
        town = group["town"]
        if town not in towns or "resumed_from" not in group or group["screen"] not in screens:
            continue
        if town in PREVIEW:
            if group["region"] != "Kamikawa" or group["v2"] != "pass":
                continue
        elif group["active"] != "pass":
            continue
        yield from group["codes"]


def outside_cells(names):
    return [code for row in read("docs/snowrecon_opportunity.json")["cells"]
            if row["town"] in names and row.get("doyu_screen") in ("partial", "whole")
            and row["screen"] in ("doyu_partial", "open", "no_parcel", "parcel_unknown")
            and row["active"] == "pass" for code in row["codes"]]


def windows(path, kinds, verify=None, *, preview=None, northern=None, resumed=None, current=False, outside=None):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != TARGET_SHA:
        raise ValueError("unreviewed v3 targets")
    data = json.loads(raw)
    if data["version"] != scan.TARGET_VERSION or data["policy"] != "active":
        raise ValueError("require active v3 targets")
    towns = outside or resumed or northern or preview or verify or TOWNS
    if resumed:
        targets = list(resumed_cells(resumed))
    elif outside:
        targets = outside_cells(outside)
    elif preview:
        targets = preview_cells(preview, kinds)
    elif verify:
        targets = verify_cells(verify)
    else:
        targets = town_targets(data if current else data["v2"], kinds, towns)
    cells = {c: cell(c) for c in targets}
    codes = list(cells)
    tree = sh.STRtree([g.centroid for g in cells.values()])
    groups = defaultdict(list)
    for f in scan.boundaries():
        p = f["properties"]
        name = p["N03_004"]
        if name in towns:
            district = (p["N03_002"] or "").removesuffix("振興局").removesuffix("総合")
            if ((district, name) in japan.LISTED) == bool(verify or outside):
                groups[name].append((p["N03_007"], sh.make_valid(sh.geometry.shape(f["geometry"]))))
    todo = set(codes)
    for name in towns:
        boundary = sh.union_all([g for _, g in groups[name]])
        ids = sorted(codes[i] for i in tree.query(boundary, predicate="contains"))
        if ids:
            todo.difference_update(ids)
            area = sh.union_all([cells[c] for c in ids])
            region = scan.zone(area, 1000).intersection(boundary)
            codes_in_area = sorted({k for k, g in groups[name] if g.intersects(region)})
            if northern:
                # MOJ retains the municipality codes from before subprefecture transfers.
                codes_in_area = [{"01472": "01439", "01520": "01488"}.get(c, c) for c in codes_in_area]
            yield (
                name,
                ids,
                region,
                boundary,
                codes_in_area,
            )

    if todo:
        raise ValueError(f"{len(todo)} targets outside the municipal inventory")


def layers(mask):
    cache = Path(os.getenv("SNOWRECON_LANDUSE_CACHE", "/tmp/sr41"))
    pbf = routes.CACHE / "osm/hokkaido.osm.pbf"
    paths = [cache / f"{k}-15_01.zip" for k in ("A10", "A11", "A15")]
    paths.append(cache / "W09-05.zip")
    sources = read("data/snowrecon_landuse.json")["sources"]
    for path in paths:
        if hashlib.sha256(path.read_bytes()).hexdigest() != sources[path.name]["sha256"]:
            raise ValueError(path.name)
    if hashlib.sha256(pbf.read_bytes()).hexdigest() != sources["hokkaido.pbf"]["sha256"]:
        raise ValueError("unreviewed Hokkaido OSM snapshot")
    hashes = read("data/snowrecon_permits.json")["_sources"]
    for key in ("A12-15_01_GML.zip", "A13-15_01_GML.zip"):
        if hashlib.sha256((japan.CACHE / key).read_bytes()).hexdigest() != hashes[key]:
            raise ValueError(key)
    forest = scan.forest_index(mask)
    if (ROOT / DOYU_POLYGONS).exists():
        forest = sh.STRtree(
            [
                *forest.geometries,
                *[sh.geometry.shape(f["geometry"]) for f in read(DOYU_POLYGONS)["features"]],
            ]
        )
    farm = sh.STRtree([g for g, _ in permits.features(japan.CACHE / "A12-15_01_GML.zip", mask)])
    zones = []
    for path in paths:
        for p, g in land.features(path, mask.bounds):
            if path.name.startswith("A15"):
                kind = {"1": "wildlife", "2": "wildlife_special"}.get(p["A15_004"])
            elif path.name.startswith("W09"):
                kind = "W09"
            else:
                kind = land.LAYERS[p["LAYER_NO"]]
            if kind and g.intersects(mask):
                zones.append((kind, "", g if g.is_valid else g.buffer(0)))
    zones.extend(("OSM", "", g.buffer(0)) for g in land.osm_water(pbf) if g.intersects(mask))
    roads = scan.road_index()
    strips = scan.osm_strips(
        {i: dict(run=g.envelope.exterior.coords) for i, g in enumerate(sh.get_parts(mask))}
    )
    return (
        forest,
        farm,
        zones,
        sh.STRtree([g for _, _, g in zones]),
        roads,
        sh.STRtree([g for lines in strips.values() for _, g in lines]),
    )


def overlap(g, tree):
    return sh.union_all([tree.geometries[i].intersection(g) for i in tree.query(g, predicate="intersects")])


MIN_SHARED_M = 10


def shared_edge(a, b, *, replay=False):
    # Subtract any double-mapped sheet seam before measuring adjacency.
    area = a.intersection(b).area
    if not replay and 0 < area < 0.005 and a.geom_type != "GeometryCollection" and b.geom_type != "GeometryCollection":
        # At sub-rounding seams, clipping one side can lose coincident
        # segments to floating point noise. Require both boundary traces.
        return min(a.boundary.intersection(b).length, b.boundary.intersection(a).length)
    if area:
        b = b.difference(a)
    # AMX seam differences may include isolated linework. Only polygon
    # boundaries contribute to a usable shared edge.
    if a.geom_type == "GeometryCollection":
        a = a.buffer(0)
    if b.geom_type == "GeometryCollection":
        b = b.buffer(0)
    return a.boundary.intersection(b.boundary).length


def graph(geoms, strips, *, replay=False, minimum=MIN_SHARED_M):
    if not geoms:
        return []
    crs = core.local_crs(geoms[0])
    local = core.to_metres(np.array(geoms), crs)
    # Projecting long, nearly coincident AMX seam segments can create
    # self-intersections. Repair the metric graph copy only.
    invalid = ~sh.is_valid(local)
    local[invalid] = sh.buffer(sh.make_valid(local[invalid]), 0)
    lines = sh.STRtree(
        core.to_metres(
            strips.geometries.take(strips.query(sh.box(*sh.total_bounds(geoms)).buffer(0.001))), crs
        )
    )
    # Both ends of a covered gap must be within 10 m of a mapped strip.
    # Limit the more expensive distance search to those parcels.
    near = np.unique(lines.query(local, predicate="dwithin", distance=10)[0])
    edges = []
    tree = sh.STRtree(local)
    touching = tree.query(local, predicate="intersects").T
    for i, j in touching:
        if i < j and shared_edge(local[i], local[j], replay=replay) >= minimum:
            edges.append((int(i), int(j)))
    for i, j in near[sh.STRtree(local[near]).query(local[near], predicate="dwithin", distance=30)].T:
        if i >= j:
            continue
        gap = sh.shortest_line(local[i], local[j])
        if not gap.length:
            continue
        hits = lines.query(gap, predicate="dwithin", distance=10)
        if not len(hits) or not sh.union_all(sh.buffer(lines.geometries.take(hits), 10)).covers(gap):
            continue
        edges.append((int(i), int(j)))
    return edges


def amx(area):
    keys = sorted({k for g in sh.get_parts(area) for k in honshu.tiles(g) if bounds(k).intersects(g)})
    with scan.ThreadPoolExecutor(6) as pool:
        parts = [
            (k, g)
            for k, gs in zip(keys, pool.map(honshu.fude, keys))
            for g in gs
            if not g.is_empty and area.intersects(g)
        ]
    gs = [g for k, g in parts]
    if not gs:
        return []
    seams = [
        (i, j)
        for i, j in sh.STRtree(gs).query(gs, predicate="intersects").T
        if i < j and parts[i][0] != parts[j][0] and scan.substantial_overlap(gs[i], gs[j])
    ]
    return [
        g
        for group in scan.components(gs, seams)
        for g in [sh.union_all(group)]
        if honshu.tiles(g.buffer(0.00001)) <= set(keys)
    ]


def status(g, layers):
    _, _, zones, index, _, _ = layers
    crs = core.local_crs(g)
    hits = index.query(g)
    sh.prepare(index.geometries[hits])
    matched = hits[sh.intersects(index.geometries[hits], g)]
    if not len(matched):
        return "none"
    return land.measure(g, [zones[i] for i in matched], area=lambda p: core.to_metres(p, crs).area)["status"]


def floor(name, point, *, region=None, version=None, source=climate.MESH_SRC):
    region = region or ("Kamikawa" if name == "南富良野町" else "North44" if name in NORTHERN else "Shiribeshi")
    policy = inputs.policy()
    version = version or policy.get("regions", {}).get(region, policy["SNOWRECON_FLOOR_POLICY"])
    fit = read("data/snowrecon_snowline.json")[climate.region_key(source)][region]
    if fit["mesh_src"] != source:
        raise ValueError("mixed floor source")
    code = climate.mesh_code(*point[::-1])
    # Like the opportunity grid, include Wakkanai tile 6841. Previously the
    # batch looked only in the fit inventory and could not resolve that tile.
    # Fetch a missing pinned archive on demand, including the G02-12 supplement.
    from snowrecon_opportunity import depths
    cm = depths({code}, True, source=source).get(code)
    threshold, se = fit["mesh_cm_star"], fit["mesh_se_cm"]
    if version == "v2":
        op = fit["floor_v2"]
        if not op["eligible"] or op["basis"] != "mesh_cm":
            raise ValueError(region)
        threshold, se = op["threshold"], op["se"]
    elif version != "v1":
        raise ValueError(version)
    return climate.verdict(cm, threshold, se)


def access(point, roads, classes=None, *, details=False):
    base = sh.Point(point)
    crs = core.local_crs(base)
    p = core.to_metres(base, crs)
    hits = roads.query(base.buffer(0.025))
    nearby = roads.geometries.take(hits)
    if not len(nearby):
        if details:
            return None
        return float("inf"), None
    local = core.to_metres(nearby, crs)
    nearest = sh.distance(local, p).argmin()
    line = sh.shortest_line(p, local[nearest])
    meta = getattr(roads, "rdcl", {}).get(hits[nearest])
    if details or (meta and classes is not None):
        return dict(distance_m=line.length, road_src="gsi_rdcl" if meta else "osm",
                    basis="gsi_rdcl" if meta else "routes_osm",
                    point=list(core.from_metres(sh.Point(line.coords[-1]), crs).coords[0]),
                    **(meta or {}))
    if classes is not None:
        return dict(
            distance_m=round(line.length),
            road_class=classes[hits[nearest]],
            basis="routes_osm",
            point=list(core.from_metres(sh.Point(line.coords[-1]), crs).coords[0]),
        )
    return line.length, list(core.from_metres(sh.Point(line.coords[-1]), crs).coords[0])


def diagnostic(path, kinds):
    ws = list(windows(path, kinds, current=True))
    mask = sh.union_all([g.envelope.buffer(0.05) for _, _, g, _, _ in ws])
    sh.prepare(mask)
    indices = layers(mask)
    forest, farm, _, _, roads, strips = indices
    for name, ids, area, boundary, _ in ws:
        sh.prepare(area)
        lots = [g for g in amx(area) if boundary.covers(g)]
        counts = Counter(cells=len(ids), parcels=len(lots), no_parcels=int(not lots))
        islands = scan.components(lots, graph(lots, strips))
        counts["islands"] = len(islands)
        total = touch = 0
        for group in islands:
            lot = sh.union_all(group)
            crs = core.local_crs(lot)
            total += core.to_metres(lot, crs).area
            part = overlap(lot, forest)
            if part.area:
                touch += core.to_metres(part, crs).area
                reason = "A13"
            else:
                p = scan.island_terrain(lot)
                if not p:
                    reason = "relief_or_no_sample"
                elif p["terrain"]["steep_sustained"] or p["terrain"]["return_15_25_m"] < 150:
                    reason = "terrain"
                elif floor(name, p["run"][-1]) != "pass":
                    reason = "snow"
                elif access(p["run"][-1], roads)[0] > 1000:
                    reason = "road"
                elif status(lot, indices) not in {"none", "notice"}:
                    reason = "land_use"
                elif overlap(lot, farm).area:
                    reason = "permit"
                else:
                    reason = "remaining"
            counts[reason] += 1
        counts["A13_pct"] = round(100 * touch / total, 2) if total else None
        print(name, json.dumps(counts), flush=True)


def excluded():
    return set(read("data/snowrecon_handoff.json")["sent"]) | {"RB-002", "RN-07"}


ID_BOOK = ROOT / "scripts/snowrecon_batch_ids.json"


def lot_key(row):
    refs = sorted((p["所在"], p["地番"]) for p in parcel_refs(row))
    return japan.fingerprint([row.get("municipality"), refs])


def number(rows, book=None):
    """Keep reserved IDs even if their site is absent in a later run."""
    book = {} if book is None else book
    assigned = {digest: pid for pid, digest in book.items()}
    next_id = max((int(pid[3:]) for pid in book), default=0) + 1
    result = {}
    for row in sorted(rows, key=lambda r: (r["mesh"], r["area_ha"], lot_key(r))):
        pid = assigned.get(lot_key(row))
        if not pid:
            pid = f"HB-{next_id:03}"
            next_id += 1
        if pid in result:
            raise ValueError("duplicate cadastral assembly")
        result[pid] = row
    return dict(sorted(result.items()))


def filter_lots(lots, forest, farm):
    def positives(tree):
        # Positive interior intersection, including arbitrarily small slivers.
        if not lots:
            return set()
        arr = np.array(lots)
        sh.prepare(tree.geometries)
        i, j = tree.query(arr)
        hit = sh.intersects(tree.geometries[j], arr[i])
        i, j = i[hit], j[hit]
        within = sh.contains_properly(tree.geometries[j], arr[i])
        result = set(i[within])
        for a, b in zip(i[~within], j[~within]):
            if a not in result and not tree.geometries[b].touches(arr[a]):
                result.add(a)
        return result

    blocked = positives(forest)
    return sorted(set(range(len(lots))) - blocked - positives(farm)), sorted(blocked)


def edge(lot, forest):
    return lot.boundary.intersection(sh.union_all(forest)).length


def grow(group, links, heights, *, start=None, minimum=150):
    """Emit connected downhill prefixes, never add a parcel just for area."""
    if start is None:
        start = max(group, key=lambda i: (heights[i][1], -i))
    top = heights[start][1]
    chosen = [start]
    base = heights[start][0]
    pending = set(links[start])
    while True:
        if top - base >= minimum:
            yield chosen.copy()
        if not pending:
            break
        nxt = min(pending, key=lambda i: (heights[i][0], i))
        if heights[nxt][0] >= base:
            break
        chosen.append(nxt)
        pending.update(links[nxt])
        pending.difference_update(chosen)
        base = heights[nxt][0]


def whole_lots(surfaces):
    """Resolve every numbered lot across all sheets before any spatial filter."""
    groups = defaultdict(list)
    for g, p in surfaces:
        key = p["所在"], p["地番"]
        if all(key) and re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", key[1]):
            groups[key].append(g)
    for (place, number), parts in sorted(groups.items()):
        yield (parts[0] if len(parts) == 1 else sh.union_all(parts)), {"所在": place, "地番": number}


def records(codes, area, boundary):
    import subprocess

    manifest = {Path(r["url"]).name[:5]: r for r in read("scripts/snowrecon_moj2026.json")}
    for code in codes:
        if code not in manifest:
            for g in amx(area):
                if boundary.covers(g):
                    yield g, {}, None
            continue
        r = manifest[code]
        cache = os.getenv("SNOWRECON_MOJ_CACHE")
        archive = Path(cache) / Path(r["url"]).name if cache else None
        raw = (archive.read_bytes() if archive and archive.exists() else
               subprocess.check_output(["curl", "-fsSL", "--max-time", "180", "--retry", "2", r["url"]]))
        if hashlib.sha256(raw).hexdigest() != r["sha256"]:
            raise ValueError("changed MOJ archive")
        for g, p in whole_lots(scan.parcels.archive_polygons(raw, labels=True)):
            if area.intersects(g) and boundary.covers(g):
                yield g, p, r["sha256"]


def heights_for(lots):
    result = {}
    # Share a window across small adjacent lots. Final gates always resample
    # the exact union with the standard terrain rasterizer.
    buckets = defaultdict(list)
    for i, g in enumerate(lots):
        buckets[climate.mesh_code(g.centroid.y, g.centroid.x)].append(i)
    for ids in buckets.values():
        window = sh.box(*sh.total_bounds([lots[i] for i in ids]))
        samples = terrain.elevation_grid(window, stitch=scan.mosaic, allow_voids=True)
        grid = samples[0]
        for i in ids:
            poly = sh.transform(lots[i], samples[6])
            a, b, c, d = map(int, poly.bounds)
            x, y = np.arange(a, c + 1) + 0.5, np.arange(b, d + 1) + 0.5
            inside = sh.contains_xy(poly, x[None, :], y[:, None])
            z = grid[b : d + 1, a : c + 1][inside]
            if len(z) and np.isfinite(z).all():
                result[i] = (float(z.min()), float(z.max()))
    return result


def load_window(w):
    name, ids, area, boundary, codes = w
    sh.prepare(area)
    sh.prepare(boundary)
    return list(records(codes, area, boundary))


def candidates(
    name,
    ids,
    area,
    boundary,
    codes,
    indices,
    stats,
    rows,
    backup=False,
    *,
    leads=(),
    include_short_returns=False,
    eligible=None,
):
    forest, farm, _, _, _, strips = indices
    sh.prepare(area)
    sh.prepare(boundary)

    lots = [g for g, p, h in rows]
    stats.update(cells=len(ids), parcels=len(lots), amx=sum(h is None for _, _, h in rows))
    targets = read(TARGET)["v2"]
    for k in KINDS:
        stats[k] = len(set(ids).intersection(targets[k]))
    print(name, "parcels", len(lots), flush=True)
    clear, blocked = filter_lots(lots, forest, farm)
    stats["forest"] = len(blocked)
    stats["farm"] = len(lots) - len(clear) - len(blocked)
    clear = [i for i in clear if status(lots[i], indices) in {"none", "notice"}]
    stats["land_use"] = len(lots) - len(clear) - stats["forest"] - stats["farm"]
    prior = excluded()
    published = [
        f
        for f in read("docs/snowrecon_plots.geojson")["features"]
        if (f["properties"]["deck"] != "hokkaido-batch" and f["properties"]["id"] not in leads)
        or f["properties"]["id"] in prior
    ]
    old = sh.STRtree([sh.geometry.shape(f["geometry"]).buffer(0) for f in published])
    clear = [
        i
        for i in clear
        if not any(scan.substantial_overlap(lots[i], old.geometries[j]) for j in old.query(lots[i]))
    ]
    if backup:
        clear = [i for i in clear if all(rows[i][1].get(k) for k in ("所在", "地番")) and rows[i][2]]
    stats["eligible"] = len(clear)
    print(name, "eligible", len(clear), flush=True)
    if eligible is not None:
        eligible.extend(rows[i] for i in clear)
    gs = [lots[i] for i in clear]
    if backup:
        # A second pass over verified lots. Evaluate individual bases and
        # adjacent slopes even when the island summit drained elsewhere.
        heights = heights_for(gs)
        candidates = {(i,) for i, (lo, hi) in heights.items() if hi - lo >= 150}
        local = core.to_metres(np.array(gs), core.local_crs(area)) if gs else []
        if len(local):
            for i, j in sh.STRtree(local).query(local, predicate="dwithin", distance=30).T:
                if i >= j or i not in heights or j not in heights:
                    continue
                lo, hi = heights[i]
                low, high = heights[j]
                span = max(hi, high) - min(lo, low)
                if span < 150 or span <= max(hi - lo, high - low):
                    continue
                if not graph([gs[i], gs[j]], strips, replay=True):
                    continue
                candidates.add((int(i), int(j)))
        stats["combinations"] = len(candidates)
        print(name, "combinations", len(candidates), flush=True)
        for pair in sorted(candidates, key=lambda v: (len(v), v)):
            g = sh.union_all([gs[i] for i in pair])
            result = scan.island_terrain(g)
            if not result:
                stats["relief"] += 1
            elif result["terrain"]["return_15_25_m"] < 150 and not include_short_returns:
                stats["return"] += 1
            else:
                yield g, result, [rows[clear[i]] for i in pair], [lots[i] for i in blocked]
        return
    # Replay the historical seed inventory before independent final seam checks.
    edges = graph(gs, strips, replay=True)
    groups = scan.components(list(range(len(gs))), edges)
    links = defaultdict(set)
    for i, j in edges:
        links[i].add(j)
        links[j].add(i)
    stats["components"] = len(groups)
    heights = heights_for(gs)
    for group in groups:
        group = [i for i in group if i in heights]
        if not group:
            stats["no_dem"] += 1
            continue
        members = set(group)
        best = None
        for selected in grow(group, {i: links[i] & members for i in group}, heights):
            g = sh.union_all([gs[i] for i in selected])
            result = scan.island_terrain(g)
            if not result:
                continue
            if result["terrain"]["steep_sustained"]:
                if best is None:
                    best = selected, g, result
                break
            best = selected, g, result
        if best is None:
            stats["relief"] += 1
            continue
        selected, g, result = best
        yield g, result, [rows[clear[i]] for i in selected], [lots[i] for i in blocked]


def screen(name, g, p, parcels, blocked, indices, *, region=None, permit_profile=None, track=None, version=None,
           summary_only=False, station="coarse"):
    if station == "dem1a_msr":
        from snowrecon_restation import screen_station
        return screen_station(name, g, p, parcels, indices)
    if station != "coarse":
        raise ValueError("unknown station method")
    import snowrecon_tbar as tbar

    t = p["terrain"]
    start = p["run"][-1]
    distance, road = access(start, indices[4])
    verdict = floor(name, start, region=region, version=version)
    use = status(g, indices)
    hashes = {h for _, _, h in parcels}
    verified = (
        len(hashes) == 1
        and None not in hashes
        and all(fields.get("所在") and fields.get("地番") for _, fields, _ in parcels)
    )
    return_m = t["return_15_25_m"]
    if (region == "Tohoku" or track is not None) and return_m == 150:
        return_m = measured_return(g)
    tests = {
        "steep": not t["steep_sustained"],
        "return": return_m >= 150 or (track or {}).get("return_graded_m", 0) >= 150,
        "snow": verdict == "pass",
        "road": distance <= 1000,
        "land_use": use in {"none", "notice"},
        "chiban": verified,
    }
    failures = [k for k, v in tests.items() if not v]
    # Retain the first binding gate even for multi-gate Honshu failures.
    # Missing downstream checks are null, never asserted false.
    if len(failures) > 1 and region != "Tohoku":
        return failures, None
    lift_ok = cat_ok = None
    if len(failures) <= 1:
        lift, _ = tbar.calculate(g, road, None, stitch=scan.mosaic)
        lift_ok = bool(lift["tbar_ok"])
        if not inputs.lift_pass(lift["tbar_ok"], inputs.policy()):
            failures.append("tbar")
    if len(failures) <= 1:
        if road:
            routes.prefetch({0: g}, {0: road})
        cat = (routes.calculate(g, road) or {}).get("cat")
        cat_ok = bool(cat and cat["feasible"])
        if not cat_ok:
            failures.append("cat")
    if len(failures) > 1 and region != "Tohoku":
        return failures, None
    crs = core.local_crs(g)
    metric = core.to_metres(g, crs)
    summary = dict(
        municipality=name,
        mesh=climate.mesh_code(*p["run"][0][::-1]),
        area_ha=round(metric.area / 10000, 4),
        vertical_m=p["drop"],
        floor=verdict,
        road_m=round(distance, 2) if road else None,
        return_m=return_m,
        steep_m=t["steep_max_run_m"],
        cat=cat_ok,
        tbar=lift_ok,
        land_use=use,
        parcel_count=len(parcels),
    )
    if failures:
        return failures, dict(summary, failed=failures[0])
    if summary_only:
        return [], summary
    return [], assembly_record(summary, g, p, parcels, blocked, permit_profile)


def assembly_record(summary, g, p, parcels, blocked, permit_profile=None):
    crs = core.local_crs(g)
    metric = core.to_metres(g, crs)
    hashes = {h for _, _, h in parcels}
    # A12 has already been eliminated parcel by parcel. A13 private plan
    # hectares distinguish standard from light permits on the final union.
    if permit_profile is None:
        private = [
            part for part, _ in permits.features(japan.CACHE / "A13-15_01_GML.zip", g.envelope.buffer(0.001))
        ]
        project = permits.projector(g)
        ha = permits.transform(project, g.intersection(sh.union_all(private))).area / 10000
    else:
        profile = permit_profile(g)
        if profile["nouyouchi_pct"] or profile["permit_profile"] not in ("light", "standard"):
            raise ValueError("contradictory A12 gate")
        ha = profile["forestplan_ha"]
    fields = [dict(f, area_m2=round(core.to_metres(lot, crs).area, 2)) for lot, f, _ in parcels]
    nearby = [core.to_metres(lot, crs) for lot in blocked if lot.intersects(g)]
    return dict(
        summary,
        permit=permits.permit_level(0, ha),
        forestplan_ha=round(ha, 5),
        parcels=fields,
        chiban_source="MOJ 2026 XML " + hashes.pop(),
        ski_through_edge_m=round(edge(metric, nearby), 2),
        terrain=p["terrain"],
        run=p["run"],
        geometry=sh.geometry.mapping(g),
        parcel_geometries=[sh.geometry.mapping(lot) for lot, _, _ in parcels],
    )


def run(ws):
    """Scan both strategies on the same whole lots and layers."""
    import signal
    from concurrent.futures import ProcessPoolExecutor

    def expire(*_):
        raise TimeoutError("municipality exceeded 45 minutes")

    signal.signal(signal.SIGALRM, expire)
    outputs = [dict(funnel={}, near_misses=[], plots={}) for _ in range(2)]
    with ProcessPoolExecutor(3) as pool:
        pending = [pool.submit(load_window, w) for w in ws]
        mask = sh.union_all([w[2].envelope.buffer(0.05) for w in ws])
        sh.prepare(mask)
        indices = layers(mask)
        for w, future in zip(ws, pending):
            signal.alarm(2700)
            name = w[0]
            for backup, out in enumerate(outputs):
                stats = Counter()
                for g, p, lots, blocked in candidates(*w, indices, stats, future.result(), bool(backup)):
                    failures, row = screen(name, g, p, lots, blocked, indices)
                    stats[failures[0] if failures else "passed"] += 1
                    if len(failures) == 1:
                        out["near_misses"].append(row)
                    elif not failures:
                        out["plots"][len(out["plots"])] = row
                out["funnel"][name] = dict(stats)
                print(name, json.dumps(stats), flush=True)
            signal.alarm(0)
    return outputs


# A z15 pixel is about 3.5 m here. Snap a 30 m stride to the nearest
# available centre (within half a pixel diagonal).
STRIDE_TOLERANCE = 2.6


def shortest_track(xy, z, inset, checks=()):
    """A* over descending DEM centres, with horizontal distance as cost."""
    import heapq
    from scipy.spatial import cKDTree

    if len(z) < 2:
        return None
    top, base = int(z.argmax()), int(z.argmin())
    if top == base:
        return None
    low, high = np.tan(np.radians([8, 25]))
    direct = np.linalg.norm(xy - xy[base], axis=1)
    limit = direct[top] * 4
    bound = np.maximum(direct, (z - z[base]) / high)
    tree = cKDTree(xy)
    sh.prepare(inset)
    cost = np.full(len(z), np.inf)
    cost[top] = 0
    parent = {}
    queue = [(bound[top], 0, top)]
    while queue:
        _, distance, i = heapq.heappop(queue)
        if distance > cost[i]:
            continue
        if i == base:
            path = [base]
            while path[-1] != top:
                path.append(parent[path[-1]])
            return path[::-1]
        js = np.array(tree.query_ball_point(xy[i], 30 + STRIDE_TOLERANCE))
        lengths = np.linalg.norm(xy[js] - xy[i], axis=1)
        drop = z[i] - z[js]
        new = distance + lengths
        viable = ((lengths >= 30 - STRIDE_TOLERANCE) & (drop >= low * lengths)
                  & (drop <= high * lengths) & (new < cost[js]) & (new + bound[js] <= limit))
        if checks:
            _, lower, upper = checks
            viable &= (lower[i] - upper[js] >= low * lengths) & (upper[i] - lower[js] <= high * lengths)
        js, new = js[viable], new[viable]
        if not len(js):
            continue
        edges = sh.linestrings(np.stack([np.broadcast_to(xy[i], (len(js), 2)), xy[js]], axis=1))
        for j, d, inside in zip(js, new, sh.covers(inset, edges)):
            if inside:
                cost[j], parent[j] = d, i
                heapq.heappush(queue, (d + bound[j], d, j))
    return None


def track_metrics(xy, z, outline):
    delta = np.diff(xy, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    if (not len(lengths) or np.any(abs(lengths - 30) > STRIDE_TOLERANCE)
            or lengths.sum() > 4 * np.linalg.norm(xy[-1] - xy[0])
            or not outline.buffer(-5).covers(sh.LineString(xy))):
        raise ValueError("track extent")
    grades = np.degrees(np.arctan(-np.diff(z) / lengths))
    if not np.all((grades >= 8) & (grades <= 25)):
        raise ValueError("track grade")
    unit = delta / lengths[:, None]
    turns = (unit[:-1] * unit[1:]).sum(axis=1) < -0.5
    return dict(return_graded_m=float(z[0] - z[-1]), return_track_km=round(float(lengths.sum()) / 1000, 4),
                return_max_deg=round(float(grades.max()), 4), return_switchbacks=int(turns.sum()))


def graded_return(g, lidar=None, *, samples=None):
    if samples is None:
        samples = terrain.elevation_grid(g, stitch=scan.mosaic)
    if samples is None:
        return {}
    elev, mask = samples[:2]
    crs = core.local_crs(g)
    outline = core.to_metres(g, crs)
    inset = outline.buffer(-5)
    lonlat = samples[5](np.argwhere(mask)[:, ::-1] + .5)
    if len(lonlat) < 2:
        return {}
    xy = np.column_stack(core.transformer(4326, crs)(*lonlat.T))
    keep = sh.contains_xy(inset, *xy.T)
    xy, z = xy[keep], elev[mask][keep].astype(float)
    checks = () if lidar is None else lidar(lonlat[keep])
    path = shortest_track(xy, z, inset, checks)
    if not path:
        return {}
    metrics = track_metrics(xy[path], z[path], outline)
    if checks:
        if checks[1][path[0]] - checks[2][path[-1]] < 150:
            return {}
        mean, lower, upper = (surface[path] for surface in checks)
        metrics["lidar_track_m"] = float(mean[0] - mean[-1])
        lengths = np.linalg.norm(np.diff(xy[path], axis=0), axis=1)
        metrics.update(
            lidar_min_deg=float(np.degrees(np.arctan(((lower[:-1] - upper[1:]) / lengths).min()))),
            lidar_max_deg=float(np.degrees(np.arctan(((upper[:-1] - lower[1:]) / lengths).max()))),
        )
    track = dict(type="Feature", properties=dict(kind="return_track"),
                 geometry=dict(type="LineString", coordinates=np.column_stack([lonlat[keep][path], z[path]]).tolist()))
    return dict(metrics, return_track=track)


def grow_return(seed, lots, links, measure):
    """Expand both ends, keeping the best connected band at each depth."""
    chosen = list(seed)
    initial = sh.union_all([lots[i] for i in seed])
    maximum = initial.area * 1.5
    best = chosen, measure(initial)
    for _ in range(3):
        frontier = set().union(*(links[i] for i in chosen)) - set(chosen)
        options = []
        for j in sorted(frontier):
            union = sh.union_all([lots[i] for i in chosen + [j]])
            if union.area <= maximum:
                options.append((measure(union), -lots[j].area, j))
        if not options:
            break
        span, _, j = max(options)
        chosen = chosen + [j]
        if span > best[1]:
            best = chosen, span
    return best


def measured_return(g):
    samples = terrain.elevation_grid(g, stitch=scan.mosaic)
    _, masks = terrain.diagnose(*samples[:4])
    return float(np.ptp(samples[0][masks["return"]]))


def lidar_relief(g, *, optional=False):
    _, _, ratio, relief, _ = lidar.surface(g)
    if optional:
        return relief, "full" if ratio == 1 else "partial" if ratio else "absent"
    if ratio != 1:
        raise ValueError("incomplete DEM1A coverage")
    return relief


def forest_margins(geoms):
    """Distance to A13 layer 08 within the five-metre referral band."""
    import snowrecon_forest as forest

    if not geoms:
        return {}
    mask = sh.union_all([g.envelope.buffer(0.001) for g in geoms.values()])
    tree = sh.STRtree(
        forest.load_kind(japan.CACHE / forest.ZIPS["Hokkaido"], "kokuyu", mask, simplify=False)
    )
    margins = {}
    for pid, g in geoms.items():
        roi = g.envelope.buffer(0.001)
        crs = core.local_crs(g)
        metric = core.to_metres(g, crs)
        edges = [sh.clip_by_rect(tree.geometries[i], *roi.bounds) for i in tree.query(roi)]
        distance = min(
            (metric.distance(core.to_metres(e, crs)) for e in edges if not e.is_empty), default=float("inf")
        )
        margins[pid] = round(distance, 2) if distance <= 5 else None
    return margins


def seam_overlap(parts, crs):
    # Ignore only sub-rounding noise at the reported 0.01 m² precision.
    return any(
        core.to_metres(a.intersection(b), crs).area >= 0.005 for i, a in enumerate(parts) for b in parts[:i]
    )


def lidar_returns(g):
    return [r["return_m"] if r["cells"] and r["valid"] == r["cells"] else None
            for r in lidar.lidar_grids(g)[0]]


def lidar_upgrade(row, g):
    """Gate the selected whole assembly before any policy can promote it."""
    if row["land_use"] == "notice":
        row.update(park_evidence(g))
    verify_terrain(row, g)
    grids, sample = lidar.lidar_grids(g)
    row["lidar_grids"] = grids
    reason = lidar_failure(row)
    if reason and reason != "lidar_track":
        return reason
    if row["return_mode"] == "graded":
        # Keep DEM5A endpoints and require every edge on DEM5A/10B and
        # across the entire range of tied native DEM1A samples.
        track = graded_return(g, sample)
        if not track:
            # Preserve the rejected DEM5A route's LiDAR diagnostics, not its
            # geometry or any cadastral reference, in the exclusion ledger.
            original = np.array(row["return_track"]["geometry"]["coordinates"])[:, :2]
            xy = np.column_stack(core.transformer(4326, core.local_crs(g))(*original.T))
            heights = sample(original)[0]
            if np.isfinite(heights).all():
                pitch = np.degrees(np.arctan(-np.diff(heights) / np.linalg.norm(np.diff(xy, axis=0), axis=1)))
                row.update(lidar_min_deg=float(pitch.min()), lidar_max_deg=float(pitch.max()),
                           lidar_track_m=float(heights[0] - heights[-1]))
            return "lidar_track"
        row.update(track)
    row["terrain_failure"] = terrain_failure(row)
    return lidar_failure(row)


def ski_index():
    """Index mapped pistes and lift ways in the pinned Hokkaido snapshot."""
    import osmium

    path = routes.CACHE / "osm/hokkaido.osm.pbf"
    if hashlib.sha256(path.read_bytes()).hexdigest() != read("data/snowrecon_landuse.json")["sources"]["hokkaido.pbf"]["sha256"]:
        raise ValueError("unreviewed Hokkaido OSM snapshot")
    ways = osmium.FileProcessor(str(path)).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)
    ).with_filter(osmium.filter.KeyFilter("piste:type", "aerialway"))
    features = []
    for way in ways:
        if not (way.tags.get("piste:type") or way.tags.get("aerialway")):
            continue
        points = [(n.lon, n.lat) for n in way.nodes]
        if len(points) < 2:
            continue
        if way.tags.get("area") == "yes" and way.is_closed():
            features.append(sh.make_valid(sh.Polygon(points)))
        else:
            features.append(sh.LineString(points))
    if not features:
        raise ValueError("missing OSM ski features")
    return sh.STRtree(features)


def ski_overlap(g, index):
    return any(g.relate_pattern(index.geometries[i], "T********") for i in index.query(g))


def park_evidence(g):
    """Identify the A10 ordinary zone and measure its adjoining special zone."""
    path = Path(os.getenv("SNOWRECON_LANDUSE_CACHE", "/tmp/sr41")) / "A10-15_01.zip"
    zones = {p["OBJECTID"]: f for p, f in land.features(path, g.buffer(.005).bounds)
             if (p["LAYER_NO"], p["OBJECTID"]) in {(11, 32040), (12, 53915), (11, 38660), (12, 62927)}}
    crs = core.local_crs(g)
    for ordinary, special, name in ((32040, 53915, PARK), (38660, 62927, TOYA_PARK)):
        if ordinary in zones and zones[ordinary].intersects(g):
            distance = (core.to_metres(g, crs).distance(core.to_metres(zones[special], crs))
                        if special in zones else None)
            return dict(park_zone=name, special_zone_m=round(distance, 1) if distance is not None else None)
    return {}


def review_gate(row, g, ski):
    active = ski_overlap(g, ski)
    if row.get("handoff_lane") == "verify-doyu":
        if row["land_use"] == "notice":
            row.update(park_evidence(g))
        spans = lidar_returns(g)
        row["lidar_return_5m"], row["lidar_return_10m"] = spans
        # diagnose returns a span only for a complete resampled grid.
        # Missing native pixels need not leave holes after area averaging.
        if not active and any(v is not None and v < 150 for v in spans):
            return "lidar_return"
    return "active_resort" if active else None


def registry_mode():
    if (ROOT / DOYU_POLYGONS).exists():
        raise ValueError("Use snowrecon_forest.py --doyu-polygons before registry screening")
    watch = read("data/snowrecon_doyu_watch.json")
    if watch["dns_ok"] and 200 in watch["http"].values():
        raise ValueError("DOP available, refresh polygons before screening")
    return dict(pref_forest="verify via registry", base_clear="unverified", handoff_lane="verify-doyu")


def miss(row, reason, **changes):
    keys = ("municipality", "mesh", "area_ha", "vertical_m", "floor", "road_m",
            "return_m", "steep_m", "cat", "tbar", "land_use", "parcel_count")
    return dict({k: row[k] for k in keys}, failed=reason, **changes)


def combine(primary, extra, verify=False, *, existing=None, rejected=None):
    from snowrecon_tbar import calculate

    def reject(row, reason):
        if rejected is not None:
            rejected[id(row)] = reason

    label = registry_mode() if verify else {}
    anchors = scan.resorts.anchors()[0] if verify else {}
    inputs = []
    book = read(ID_BOOK)
    reserved = set(book.values())
    reserved_ids = {digest: pid for pid, digest in book.items()}
    ski = ski_index()
    for source in (primary, extra):
        for r in source["plots"].values():
            stats = source["funnel"][r["municipality"]]
            if any(not re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", f["地番"]) for f in r["parcels"]):
                # Waterways, roads and unidentified strips are mapped objects
                # but are not numbered cadastral lots for the handoff.
                reject(r, "unnumbered")
                stats["unnumbered"] = stats.get("unnumbered", 0) + 1
                continue
            g = sh.geometry.shape(r["geometry"])
            parts = [sh.geometry.shape(p) for p in r["parcel_geometries"]]
            if seam_overlap(parts, core.local_crs(g)):
                reject(r, "seam")
                stats["seam"] = stats.get("seam", 0) + 1
                continue
            if verify and len(scan.components(parts, graph(parts, sh.STRtree([])))) != 1:
                source["near_misses"].append(miss(r, "shared_edge"))
                stats["shared_edge"] = stats.get("shared_edge", 0) + 1
                continue
            if verify:
                relief, coverage = lidar_relief(g, optional=True)
                r.update(lidar_m=relief, lidar_coverage=coverage)
                if coverage == "full" and relief < 150:
                    stats["passed"] -= 1
                    reject(r, "lidar")
                    stats["lidar"] = stats.get("lidar", 0) + 1
                    source["near_misses"].append(miss(r, "relief", vertical_m=relief))
                    continue
            # Run 77 rounds to whole metres for display. Resolve marginal
            # passes with the actual vertical of the connected return.
            if r["return_m"] == 150 and measured_return(g) < 150:
                stats["passed"] -= 1
                stats["return"] = stats.get("return", 0) + 1
                source["near_misses"].append(miss(r, "return", return_m=round(measured_return(g), 4)))
                continue
            inputs.append((r, g, stats))
    towns = japan.screen_towns({i: (g, False) for i, (_, g, _) in enumerate(inputs)}) if inputs else {}
    rows, used, labels = [], [], set()
    for r in (existing or {}).values():
        labels.update((r["municipality"], p["所在"], p["地番"]) for p in parcel_refs(r))
        used.extend(sh.geometry.shape(g) for g in r["parcel_geometries"])
    # Keep eligible reviewed footprints first. Do not count variants
    # sharing a parcel (or a repeated public lot reference) as new sites.
    order = sorted(
        range(len(inputs)),
        key=lambda i: (
            lot_key(inputs[i][0]) not in reserved,
            inputs[i][0].get("return_mode") == "graded",
            -inputs[i][0]["vertical_m"],
            inputs[i][0]["parcel_count"],
            lot_key(inputs[i][0]),
        ),
    )
    evaluated = set()
    for i in order:
        row, g, stats = inputs[i]
        town, _ = towns[i]
        keys = {(row["municipality"], f["所在"], f["地番"]) for f in row["parcels"]}
        if not town or (town in japan.LISTED) != verify or town[1] != row["municipality"]:
            if verify:
                primary["near_misses"].append(miss(row, "boundary"))
            reject(row, "boundary")
            stats["boundary"] = stats.get("boundary", 0) + 1
            continue
        if lot_key(row) in evaluated or labels & keys or any(g.intersection(other).area > 0 for other in used):
            stats["duplicate"] = stats.get("duplicate", 0) + 1
            continue
        evaluated.add(lot_key(row))
        row.update(label)
        reason = review_gate(row, g, ski)
        if reason:
            reject(row, reason)
            stats[reason] = stats.get(reason, 0) + 1
            details = {k: row[k] for k in ("lidar_coverage", "lidar_return_5m", "lidar_return_10m",
                                            "park_zone", "special_zone_m") if k in row}
            if lot_key(row) in reserved_ids:
                details["reserved_id"] = reserved_ids[lot_key(row)]
            primary["near_misses"].append(miss(row, reason, **details))
            continue
        labels.update(keys)
        row["district"] = town[0]
        row["lift"], _ = calculate(g, None, None, stitch=scan.mosaic)
        if not inputs.lift_pass(row["lift"]["tbar_ok"], inputs.policy()):
            raise ValueError("lost T-bar")
        if verify:
            row.update(scan.resort_view(g, anchors))
        rows.append(row)
        used.append(g)
        stats["published"] = stats.get("published", 0) + 1
    near = primary["near_misses"] + extra["near_misses"]
    plots = number(rows, book)
    geoms = {key: sh.geometry.shape(row["geometry"]) for key, row in plots.items()}
    margins = forest_margins(geoms)
    for key, row in plots.items():
        row["forest_office_m"] = margins[key]
        row["area_crs"] = core.local_crs(geoms[key])
    for key, row in plots.items():
        book[key] = lot_key(row)
    ID_BOOK.write_text(json.dumps(dict(sorted(book.items())), indent=2) + "\n")
    return dict(
        funnel=primary["funnel"],
        backup=extra["funnel"],
        sources=dict(
            targets=TARGET_SHA,
            osm=read("data/snowrecon_landuse.json")["sources"]["hokkaido.pbf"]["sha256"],
        ),
        near_misses=list({json.dumps(r, sort_keys=True): r for r in near}.values()),
        plots=plots,
    )


def verify_terrain(row, geom):
    row.update(lidar.verify(geom, graded=graded_return))
    for name, old in (("relief", "vertical_m"), ("return", "return_m"), ("steep", "steep_m"),
                      ("graded", "return_graded_m")):
        value = row[name + "_1a"]
        row[name + "_delta_m"] = round(value - row[old], 4) if (
            row["terrain_basis"] == "dem1a" and value is not None and old in row) else None
    row["terrain_failure"] = terrain_failure(row)


def write_gap_map(reports, outlines):
    features = []
    for key, report in reports.items():
        for patch, geom in zip(report["patches"], outlines[key]):
            props = dict(assembly=key, coverage=report["coverage_ratio"],
                         verdict=report["verdict"], **patch)
            features.append(dict(type="Feature", properties=props, geometry=sh.geometry.mapping(geom)))
    path = ROOT / "docs/evidence/run70/gaps.geojson"
    path.write_text(json.dumps(dict(type="FeatureCollection", features=features), ensure_ascii=False,
                               separators=(",", ":"), allow_nan=False) + "\n")


def bounded_audit():
    """Replay Run 68 scan ordinals. These are pre-publication candidates without HB IDs."""
    import snowrecon_bst as bst
    pending = read("scripts/snowrecon_forest_dem.json")["pending"]
    targets = {(r["town"], r["base_ordinal"]): r for r in pending}
    reports, outlines = {}, {}

    def audit(name, ordinal, lower, upper, indices, pistes):
        target = targets.get((name, ordinal))
        if not target:
            return
        parts = [g for g, _, _ in lower + upper]
        geom = sh.union_all(parts)
        base = sh.union_all(parts[:len(lower)])
        crs = core.local_crs(geom)
        if (list(geom.bounds) != target["bounds"] or
                round(core.to_metres(base, crs).area/10000, 4) != target["base_ha"] or
                round(core.to_metres(sh.union_all(parts[len(lower):]), crs).area/10000, 4) != target["ski_ha"] or
                seam_overlap(parts, crs) or
                ski_overlap(geom, pistes) or status(geom, indices) not in ("none", "notice")):
            raise ValueError("changed pending assembly")
        evidence = {}
        report = lidar.verify_bounded(geom, base, name, indices[4], evidence=evidence)
        outlines[f"{name}/{ordinal}"] = evidence["outlines"]
        if (report["dem1a_sha256"] != target["sha256"]["dem1a_png"] or
                report["coverage_ratio"] != target["coverage"]["dem1a_png"]):
            raise ValueError("re-audit changed Run 68 surface")
        reports[f"{name}/{ordinal}"] = report
        print(name, ordinal, report["verdict"], flush=True)
        lidar.dem._raw.clear()

    bst.run(list(dict.fromkeys(t for t, _ in targets)), audit=audit)
    if len(reports) != len(targets):
        raise ValueError("incomplete pending replay")
    write_gap_map(reports, outlines)
    return reports


def reverify(*, pending=False):
    from snowrecon_inputs import BATCH, PLOTS, stamped, stamp, dependencies
    data = read(BATCH)
    previous = data.pop("_inputs")
    # Permit migration from the pre-LiDAR schema, never refresh stale upstream evidence.
    expected = stamp(dependencies(BATCH))
    policy_path = inputs.POLICY
    policy = inputs.policy()
    opposite = dict(policy, accept_bounded_voids=not policy.get("accept_bounded_voids"))
    if previous.get(policy_path) == hashlib.sha256(inputs.policy_bytes(BATCH, opposite)).hexdigest():
        previous[policy_path] = expected[policy_path]
    if {k: v for k, v in previous.items() if not k.startswith(("dem1a/", "gap-mask/"))} != expected:
        raise ValueError("stale batch inputs")
    outlines = {f["properties"]["id"]: sh.geometry.shape(f["geometry"])
                for f in read(PLOTS)["features"] if f["properties"]["deck"] == "hokkaido-batch"}
    if outlines.keys() != data["plots"].keys():
        raise ValueError("HB outline mismatch")
    for pid, row in data["plots"].items():
        if row.get("lane") in BST_LANES:
            base = sh.union_all([sh.geometry.shape(p) for p in
                                 row["parcel_geometries"][:len(row["base_parcels"])]])
            if "bounded" in row:
                report = lidar.verify_bounded(outlines[pid], base, row["municipality"], scan.road_index())
                if report != row["bounded"]:
                    raise ValueError("rebuild changed BST bounds with --mode bst")
                row["terrain_failure"] = terrain_failure(row)
                continue
            metrics = lidar.verify(outlines[pid], graded=graded_return, graded_within=base)
            # A changed surface also invalidates the access and lift evidence.
            if metrics["dem1a_sha256"] != row["dem1a_sha256"]:
                raise ValueError("rebuild changed BST assemblies with --mode bst")
            row.update(metrics)
            row["terrain_failure"] = terrain_failure(row)
        else:
            verify_terrain(row, outlines[pid])
        print(pid, row["terrain_failure"] or "terrain pass", flush=True)
    if pending:
        data["bounded_audit"] = bounded_audit()
    csv = handoff(data["plots"])
    (ROOT / BATCH).write_text(json.dumps(stamped(BATCH, data), ensure_ascii=False, allow_nan=False, indent=1) + "\n")
    (ROOT / "data/snowrecon_handoff_batch.csv").write_text(csv)


def handoff(plots):
    from snowrecon_inputs import batch_csv

    return batch_csv(plots, excluded())


def write_neighbors(path, r, lot, *, surrounding=None):
    from snowrecon_shard import encode
    is_honshu = r.get("region") == "Honshu"
    clip = lot.buffer(0.002)
    lines = [sh.geometry.shape(g).boundary for g in r["parcel_geometries"]]
    if surrounding is None:
        surrounding = (g for k in sorted(honshu.tiles(clip)) for g in honshu.fude(k)) if not is_honshu else ()
    for g in surrounding:
        if clip.intersects(g) and not scan.substantial_overlap(g, lot):
            lines.append(g.boundary.intersection(clip))
    linework = sh.MultiLineString(
        [g for g in sh.get_parts(sh.union_all(lines)) if g.geom_type == "LineString"]
    )
    path.write_bytes(
        encode(
            dict(
                type="FeatureCollection",
                features=[
                    dict(
                        type="Feature",
                        properties=dict(forest=False),
                        geometry=sh.geometry.mapping(linework),
                    )
                ],
            )
        )
    )


def publish(data, *, regional_roads=None):
    from snowrecon_inputs import require_replay_policy
    require_replay_policy(data["plots"].values(), inputs.policy())
    from snowrecon_inputs import BATCH, PLOTS, stamped
    from snowrecon_shard import encode

    bundle = read(PLOTS)
    # Only fresh rows include geometry. Preserve evidence of the other region.
    additions = {pid for pid, r in data["plots"].items() if "geometry" in r}
    features = [
        f
        for f in bundle["features"]
        if f["properties"]["deck"] != "hokkaido-batch"
        or (f["properties"]["id"] in data["plots"] and f["properties"]["id"] not in additions)
    ]
    neighbors = ROOT / "docs/snowrecon_neighbors"
    from snowrecon_tbar import calculate

    overlay_dir = ROOT / "docs/snowrecon_batch"
    overlay_dir.mkdir(exist_ok=True)
    hokkaido_classes = []
    if any(data["plots"][pid].get("region") != "Honshu" for pid in additions):
        hokkaido_roads = scan.road_index(classes=hokkaido_classes)
    for pid, r in data["plots"].items():
        if pid not in additions:
            continue
        is_honshu = r.get("region") == "Honshu"
        if is_honshu:
            roads, classes = regional_roads[r["prefecture"]]
        else:
            roads, classes = hokkaido_roads, hokkaido_classes
        geom = r.pop("geometry")
        features.append(
            dict(type="Feature", properties=dict(id=pid, label=pid, deck="hokkaido-batch"), geometry=geom)
        )
        lot = sh.geometry.shape(geom)
        if r.get("lane") in (*BST_LANES, "restation"):
            overlay = r.pop("overlay")
            if r.get("road_src") != "gsi_rdcl":
                r["routes"]["road"] = access(r["run"][-1], roads, classes)
        else:
            verify_terrain(r, lot)
            road = r.pop("replay_road", None) or access(r["run"][-1], roads, classes)
            routes.prefetch({pid: lot}, {pid: road["point"]})
            route = routes.calculate(lot, road["point"])
            if not route or not (route["cat"] or {}).get("feasible"):
                raise ValueError("lost cat route")
            paths = {k: v.pop("path") for k, v in route.items() if v and "path" in v}
            r["routes"] = dict(route, road=road)
            r["lift"], line = calculate(lot, paths["cat"][-1], None, stitch=scan.mosaic)
            if not inputs.lift_pass(r["lift"]["tbar_ok"], inputs.policy()):
                raise ValueError("lost T-bar at cat endpoint")
            _, masks = terrain.grid(lot, stitch=scan.mosaic)
            overlay = dict(paths=paths, tbar=line, lines=masks)
            if "return_track" in r:
                overlay["return_track"] = r.pop("return_track")
        raw = encode(overlay)
        r["overlay_sha256"] = hashlib.sha256(raw).hexdigest()
        (overlay_dir / f"{pid}.json").write_bytes(raw)
        write_neighbors(neighbors / f"{pid}.geojson", r, lot)
    current = ROOT / inputs.CURRENT_CARDS
    decision_ids = {c["id"] for c in read(current)["cards"]} if current.exists() else set()
    for path in [*neighbors.glob("HB-*.geojson"), *overlay_dir.glob("HB-*.json")]:
        if path.stem not in data["plots"] and not (path.parent == neighbors and path.stem in decision_ids):
            path.unlink()
    bundle["features"] = features
    (ROOT / PLOTS).write_text(json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    (ROOT / BATCH).write_text(
        json.dumps(stamped(BATCH, data), ensure_ascii=False, allow_nan=False, indent=1) + "\n"
    )
    (ROOT / "data/snowrecon_handoff_exclusions.csv").write_text(exclusion_csv(data["near_misses"]))
    (ROOT / "data/snowrecon_handoff_batch.csv").write_text(handoff(data["plots"]))


def verify_archive(task):
    """Re-open the pinned public XML. Match each labelled surface exactly."""
    import subprocess

    source, rows = task
    digest = source.split()[-1]
    (record,) = [r for r in read("scripts/snowrecon_moj2026.json") if r["sha256"] == digest]
    raw = subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "180", record["url"]])
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("MOJ checksum")
    needed = {
        (p["所在"], p["地番"], sh.geometry.shape(g).wkb)
        for row in rows
        for p, g in zip(parcel_refs(row), row["parcel_geometries"])
    }
    count = len(needed)
    for g, p in whole_lots(scan.parcels.archive_polygons(raw, labels=True)):
        needed.discard((p["所在"], p["地番"], g.wkb))
    if needed:
        raise ValueError("unmatched MOJ geometry or cadastral reference")
    return count


def verify_xml(data):
    from concurrent.futures import ProcessPoolExecutor

    by_archive = defaultdict(list)
    for r in [*data["plots"].values(), *data.get("honshu_leads", {}).values()]:
        if not parcel_refs(r):
            continue
        by_archive[r["chiban_source"]].append(r)
    with ProcessPoolExecutor(3) as pool:
        print("Verified XML parcels", sum(pool.map(verify_archive, by_archive.items())))


def legacy_companion():
    """Expose legacy references only for exact, fully labelled parcel unions."""
    cards = read("data/snowrecon_decks.json")["cards"]
    forest = read("data/snowrecon_forest.json")
    plots = {f["properties"]["id"]: f for f in read("docs/snowrecon_plots.geojson")["features"]}
    parts = defaultdict(list)
    for f in read("docs/snowrecon_parcels.geojson")["features"]:
        p = f["properties"]
        if p.get("kind") == "parcel" and p.get("chiban"):
            parts[p["id"]].append((p["chiban"], sh.geometry.shape(f["geometry"])))
    exact = set()
    for card in cards:
        pid = card["snowrecon_id"]
        refs = card.get("metrics", {}).get("chiban") or []
        if not refs or pid not in parts or pid not in plots:
            continue
        numbers, geoms = zip(*parts[pid])
        if sorted(numbers) != sorted(x.split()[-1] for x in refs):
            continue
        outline = sh.geometry.shape(plots[pid]["geometry"])
        if outline.buffer(0).equals(sh.union_all([g.buffer(0) for g in geoms])):
            exact.add(pid)
    return companion(forest, cards, exact)


def replace_towns(data, update, towns):
    """Refresh only the requested municipalities, retaining all other evidence."""
    for key in ("funnel", "backup"):
        if set(update[key]) != set(towns):
            raise ValueError("incomplete scan")
        data[key].update(update[key])
    keep = {k: r for k, r in data["plots"].items() if r["municipality"] not in towns}
    data["plots"] = dict(sorted({**keep, **update["plots"]}.items()))
    near = [r for r in data["near_misses"] if r["municipality"] not in towns]
    data["near_misses"] = near + update["near_misses"]
    data["companion"] = legacy_companion()
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay-near-misses")
    parser.add_argument("--mode", choices=["bst"])
    parser.add_argument("--terrain-source", choices=["dem1a", "rinya-laser"], default="dem1a")
    parser.add_argument("--reverify", action="store_true")
    parser.add_argument("--upgrade-near-misses", action="store_true")
    parser.add_argument("--graded-return", action="store_true")
    parser.add_argument("--grow-return", action="store_true")
    parser.add_argument("--floor", choices=["v2-preview"])
    parser.add_argument("--region", choices=["hokkaido", "honshu", "japan"])
    parser.add_argument("--prepare", action="store_true", help="Rebuild from pinned source archives")
    parser.add_argument(
        "--verify-xml", action="store_true", help="Replay the source archives without publishing"
    )
    parser.add_argument("--prefforest", choices=["iwate"])
    parser.add_argument("--leads", default="HON-003,HON-027")
    parser.add_argument("--scan", choices=["tohoku-resorts"], default="tohoku-resorts")
    parser.add_argument("--doyu-mode", choices=["exclude", "verify", "outside"])
    parser.add_argument("--towns", help="Comma-separated municipalities in scan order")
    parser.add_argument("--funnel-output", type=Path, help="Write Run 80 BST counters")
    parser.add_argument("--targets-since", choices=["v2", "v3"],
                        help="Resumed BST targets (v2 for Run 76, v3 for Run 80)")
    parser.add_argument("--restation", choices=["road"])
    parser.add_argument("--all-road", action="store_true")
    parser.add_argument("--preview", choices=["minyurin-2014"], help="Explain the Run 83 calibration hold")
    parser.add_argument("--objective", choices=("default", "preview"), default="default")
    args = parser.parse_args()
    if args.objective == "preview":
        import snowrecon_preview_search as search
        search.run()
        return
    if args.preview:
        parser.error("minyurin-2014 unavailable: Run 83 failed Test A. Keep registry checks.")
    if args.prefforest:
        import snowrecon_iwate_shinrinbo as iwate
        ids = args.leads.split(",")
        if args.region != "honshu" or set(ids) != iwate.leads().keys():
            parser.error("Iwate requires Honshu and all leads within 80 km of Morioka")
        return iwate.holds(ids)
    if args.doyu_mode == "outside" and args.mode != "bst":
        parser.error("--doyu-mode outside requires --mode bst")
    if args.restation or args.all_road:
        if not (args.restation and args.all_road and args.region == "hokkaido" and not args.mode):
            parser.error("use --region hokkaido --restation road --all-road")
        from snowrecon_restation import run
        return run()
    from snowrecon_inputs import BATCH, cached_payload

    if args.funnel_output and args.targets_since != "v3":
        parser.error("--funnel-output requires --targets-since v3")
    if args.targets_since and (args.mode != "bst" or not args.towns):
        parser.error("--targets-since requires --mode bst and --towns")
    if args.replay_near_misses:
        from snowrecon_replay import run as replay
        if args.region != "hokkaido" or not args.towns:
            parser.error("replay needs --region hokkaido and --towns")
        return replay(set(args.replay_near_misses.split(",")), set(args.towns.split(",")))
    if args.terrain_source == "rinya-laser":
        if not args.reverify or args.mode:
            parser.error("use --reverify for the Forestry audit")
        from snowrecon_forest_dem import audit
        audit()
    if args.mode == "bst":
        import snowrecon_bst as bst
        if args.region != "hokkaido":
            parser.error("--mode bst requires --region hokkaido")
        from snowrecon_opportunity import OUTSIDE_TOWNS
        names = args.towns.split(",") if args.towns else bst.TOWNS
        if args.doyu_mode == "outside" and args.targets_since:
            parser.error("outside and belt resume are separate scans")
        if len(names) != len(set(names)):
            parser.error("expected unique towns")
        if args.doyu_mode == "outside":
            names = names if args.towns else OUTSIDE_TOWNS
            if set(names) - set(OUTSIDE_TOWNS):
                parser.error("expected A13 priority towns")
        if args.targets_since == "v3":
            if names != bst.PROVEN:
                parser.error("expected the complete Run 80 town order")
            counts = bst.run(names, resumed=True, pipeline=True)
            if args.funnel_output:
                args.funnel_output.write_text(json.dumps(counts, ensure_ascii=False))
            return
        belt = set(names) == set(BELT_TOWNS) and len(names) == len(BELT_TOWNS)
        if args.targets_since and (set(names) - set(BELT_TOWNS) or len(names) != len(set(names))):
            parser.error("expected unique priority belt towns")
        if args.targets_since or belt:
            # Publish only the complete reviewed cohort in canonical order.
            return bst.run(BELT_TOWNS if belt else names, resumed=True)
        if args.doyu_mode in (None, "outside"):
            listed = [n for n in OUTSIDE_TOWNS if n in names or not args.towns]
            names = [n for n in names if n not in listed]
            if listed:
                bst.run(listed, outside=True)
                if not names:
                    return
        if args.doyu_mode == "exclude":
            names = [n for n in names if n not in {t for _, t in japan.LISTED}]
            if not names:
                print("No unlisted towns selected")
                return
        return bst.run(names, northern=bool(args.towns and set(names) <= set(NORTHERN)))
    if args.reverify:
        return reverify(pending=True)
    if args.upgrade_near_misses or args.floor:
        from snowrecon_upgrade import upgrade
        return upgrade(cached_payload(BATCH), args)
    if not args.region or args.grow_return or args.graded_return:
        parser.error("specify --region or --upgrade-near-misses")
    if args.verify_xml:
        return verify_xml(cached_payload(BATCH))
    # A regional rebuild retains rows from the other region. Never re-stamp
    # them after a dependency changed. Only a full rebuild can do that.
    if args.region == "japan":
        if not args.prepare:
            parser.error("use --region japan --prepare to refresh both regions")
        import snowrecon_tohoku

        registry_mode()
        data = combine(*run(list(windows(TARGET, KINDS))))
        update = combine(*run(list(windows(TARGET, KINDS, VERIFY_TOWNS))), verify=True)
        return snowrecon_tohoku.build(args, replace_towns(data, update, VERIFY_TOWNS))

    data = cached_payload(BATCH)
    if args.region == "honshu":
        import snowrecon_tohoku

        return snowrecon_tohoku.build(args, data)
    if args.doyu_mode == "verify":
        registry_mode()
        towns = args.towns.split(",") if args.towns else VERIFY_TOWNS
        if set(towns) - set(VERIFY_TOWNS) or len(set(towns)) != len(towns):
            parser.error("expected unique listed Shiribeshi towns")
        update = combine(*run(list(windows(TARGET, KINDS, towns))), verify=True)
        data = replace_towns(data, update, towns)
    elif args.towns:
        parser.error("--towns requires --doyu-mode verify")
    elif args.prepare:
        update = combine(*run(list(windows(TARGET, KINDS))))
        data = replace_towns(data, update, list(update["funnel"]))
    else:
        for row in data["plots"].values():
            if row.get("region") != "Honshu" and "lane" not in row:
                row["geometry"] = sh.geometry.mapping(
                    sh.union_all([sh.geometry.shape(g) for g in row["parcel_geometries"]])
                )
    publish(data)
    print("Published", len(data["plots"]), "assemblies across both lanes")


if __name__ == "__main__":
    main()
