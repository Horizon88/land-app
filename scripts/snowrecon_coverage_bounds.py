"""Run 94. Read-only DEM1A certificates, independent of the live policy."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from rasterio.features import shapes
from scipy import ndimage as nd

import snowrecon_g02_22_search as old
import snowrecon_hb_discretion as discretion
from snowrecon_g02_22_search import b, bst, c, grid, inputs, preview
from snowrecon_tbar_decision import efficiency

lidar = b.lidar
REPORT = inputs.ROOT / inputs.COVERAGE_BOUNDS
PACKET = inputs.ROOT / inputs.COVERAGE_PACKET
RESUME = "4137d75db2110f164713379d8614ca798d6b7048"
SHA = "6edd79dea660d344d29f3034fd246fa77daeccdd671b5644d0cb6a0ae30ee1d6"
SOURCES = "r93,r90,r80,r78,r77,batch"
KERNEL = np.ones((3, 3), bool)


def pinned(commit, path, digest):
    proc = subprocess.run(["git", "show", commit + ":" + path], cwd=inputs.ROOT, capture_output=True)
    raw = (
        proc.stdout
        if not proc.returncode
        else subprocess.check_output(
            ["curl", "-fsSL", f"https://raw.githubusercontent.com/Horizon88/land-app/{commit}/{path}"]
        )
    )
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(path)
    return json.loads(raw)


def known_mask(grid, missing_fraction=None):
    valid = np.isfinite(grid)
    if missing_fraction is not None:
        valid &= missing_fraction == 0
    return ~nd.maximum_filter(~valid, size=3)


def band_span(z, band):
    labels, n = nd.label(band)
    if not n:
        return 0.0, band
    ids = np.arange(1, n + 1)
    spans = nd.maximum(z, labels, ids) - nd.minimum(z, labels, ids)
    return float(spans.max()), labels == spans.argmax() + 1


def bounded_diagnose(elev, inside, known, metres, evidence=None):
    """Known includes the D8 halo. All nine heights are fixed at known sources."""
    dy, dx = np.gradient(elev, metres)
    angle = np.degrees(np.arctan(np.hypot(dx, dy)))
    fixed = inside & known
    unknown = inside & ~known
    band = fixed & (angle >= 15) & (angle < 25)
    span, winner = band_span(elev, band)
    steep = fixed & (angle > 35)
    run, _ = b.terrain.steep_runs(elev, steep, metres)
    upper = run
    if unknown.any():
        # Replacing holes by steep flags alone is unsafe. D8 can redirect.
        # A descending path visits each unknown at most once. Between unknowns
        # it has fixed runs, each no longer than the known maximum. Also cap
        # by the number of distinct vertices in its 8-connected component.
        labels, _ = nd.label(steep | unknown, KERNEL)
        sizes = np.bincount(labels.ravel())
        count = np.bincount(labels[unknown], minlength=len(sizes))
        step = math.sqrt(2) * metres
        upper = max(
            run, np.minimum((sizes - 1) * step, (count + 1) * run + 2 * count * step)[count > 0].max()
        )
    if evidence is not None:
        evidence.update(band=band, winner=winner, steep=steep, unknown=unknown)
    return dict(
        return_lb=span,
        steep_ub=math.floor(upper),
        steep_lb=math.floor(run),
        relief_lb=float(np.ptp(elev[fixed])) if fixed.any() else 0.0,
    )


def bounded_msr(geom, source=None, evidence=None):
    source = lidar.surface(geom, masks=True) if source is None else source
    raw, src, ratio, _, _, inside, gaps = source
    missing = (~np.isfinite(raw)).astype(float)
    samples = []
    for step in (2, 3, 4, 5):
        for offset in lidar.OFFSETS:
            z, dst, mask = lidar.resample(geom, raw, src, step, offset)
            fraction = lidar.resample(geom, missing, src, step, offset)[0]
            known = known_mask(z, fraction)
            info = {} if evidence is not None and step in (3, 5) and offset == (0, 0) else None
            samples.append(bounded_diagnose(z, mask, known, step, info))
            if info is not None:
                evidence[step] = dict(info, z=z, dst=dst, mask=mask, known=known)
    return dict(
        relief_lb=float(np.ptp(raw[inside & ~gaps])),
        **{key: lidar.summary([s[key] for s in samples]) for key in ("return_lb", "steep_lb", "steep_ub")},
    )


def polygons(mask, dst):
    return sh.union_all(
        [sh.geometry.shape(p) for p, _ in shapes(mask.astype("uint8"), mask=mask, transform=dst)]
    )


def bounded_graded(geom, evidence):
    """Same inset, A* and track checks as graded_multi. Remove closed unknown
    footprints from the allowed polygon before edge containment tests."""
    crs = b.core.local_crs(geom)
    out = {}
    for step in (3, 5):
        e = evidence[step]
        dst = e["dst"]
        mask = e["known"] & e["mask"]
        allowed = b.core.to_metres(geom, crs).difference(polygons(e["unknown"], dst))

        def inverse(points):
            return np.column_stack(b.core.transformer(crs, 4326)(*(dst * tuple(points.T))))

        track = {}
        if mask.any() and np.ptp(e["z"][mask]) >= inputs.RETURN_MIN - discretion.MARGIN:
            track = b.graded_return(
                b.core.from_metres(allowed, crs), samples=(e["z"], mask, step, "DEM1A", None, inverse)
            )
        e["track"] = track.get("return_track")
        out[f"graded_{step}m"] = track.get("return_graded_m")
    return out


def eligible(ratio, patches, station):
    if not (ratio == 1 and not patches) and not lidar.gap_eligible(ratio, patches):
        return "patch size" if ratio >= lidar.MIN_COVERAGE else "coverage"
    if not station:
        return "base void"


def classify(m):
    if m["steep_lb"]["median"] >= inputs.STEEP_LIMIT:
        return "certified fail", None, None
    if m["steep_ub"]["median"] < inputs.STEEP_LIMIT:
        waiver = None
        for mode in ("natural", "graded"):
            fields = discretion.terrain(
                dict(m, return_mode=mode, relief_1a=m["relief_lb"], return_msr=m["return_lb"])
            )
            if any(v is None for v, _ in fields.values()):
                continue
            review = discretion.review(fields, floor=None, other_gates=None)
            if not review:
                return "certified pass", mode, None
            if review["tier"] == "unverified" and not waiver:
                waiver = ("margin", mode, review["misses"][0])
        if waiver:
            return waiver
    # A low lower bound never proves failure.
    return "indeterminate", None, None


def capacity_gate(outline):
    """Use only a measured refill comparison for the exact base, never town averages."""
    results = set()
    for product in (inputs.CURRENT_CARDS, inputs.DECISIONS):
        for card in inputs.cached_payload(product)["cards"]:
            if c.digest(sh.geometry.shape(card["map"]["base"])) != outline:
                continue
            days, interval = card.get("capacity_days"), card.get("storm_days")
            if (
                days is not None
                and interval is not None
                and card.get("lasts_to_refill") is (days >= interval)
            ):
                results.add(days >= interval)
    return results.pop() if len(results) == 1 else None


def margin_review(row):
    """Only completed gates can turn a potential shortfall into discretion."""
    gates = row["gates"]
    required = {
        "whole",
        "area",
        "seams",
        "forest_farm",
        "land_use",
        "ski",
        "road",
        "summit",
        "cat",
        "boundary",
        "permit",
        "audit",
        "capacity",
    }
    if row["mode"] == "graded":
        required.add("tracks")
    checks = [gates.get(k) for k in required]
    other = False if False in checks else True if all(checks) else None
    fields = discretion.terrain(
        dict(row, return_mode=row["mode"], relief_1a=row["relief_lb"], return_msr=row["return_lb"])
    )
    result = discretion.review(fields, floor=row["floor"], other_gates=other)
    if result["misses"] != [row["miss"]]:
        raise ValueError("inconsistent shortfall")
    return result["tier"]


def selections(resume):
    result = {}
    controls = Counter()
    for group, data in resume["groups"].items():
        for r in data["rows"]:
            if (
                r.get("coverage_ratio") == 1
                and r["stage"] == "bst"
                and r["town"] in ("小樽市", "赤井川村")
                and controls[r["town"]] < 11
            ):
                controls[r["town"]] += 1
            elif r["gate"] != "coverage" or r["coverage_ratio"] < lidar.MIN_COVERAGE:
                continue
            result.setdefault(r["town"], []).append(("r93", group, r))
    for group, data in inputs.cached_payload(inputs.CURRENT_SEARCH)["groups"].items():
        for town, info in data["towns"].items():
            for r in info["trials"]:
                if r["gate"] == "coverage" and r["coverage_ratio"] >= lidar.MIN_COVERAGE:
                    result.setdefault(town, []).append(("r90", group, r))
    return result


def item(run, group, town, stage, geom, base, record=None, upper=()):
    r = record or {}
    key = c.digest(geom)
    if key != r.get("outline", key):
        raise ValueError("outline changed")
    return (
        dict(
            run=run,
            group=group,
            town=town,
            stage=stage,
            outline=key,
            ratio=r.get("coverage_ratio", r.get("coverage")),
            sha=r.get("dem1a_sha256", r.get("dem1a")),
        ),
        geom,
        base,
        upper,
    )


def current(name, rows, studies, paths, selected):
    indexed = {}
    for _, ids, g, *_ in studies:
        indexed["component", c.digest(g)] = g, [rows[i] for i in ids]
    for path in paths:
        base = [rows[i] for i in path]
        geom = sh.union_all([p[0] for p in base])
        indexed["bst", c.digest(geom)] = geom, base
    for run, group, r in selected:
        geom, base = indexed[r["stage"], r["outline"]]
        yield item(run, group, name, r["stage"], geom, base, r)


def historic(run, name, rows, studies, seeds):
    if run == "r78":
        by_key = {c.digest(g): (ids, g) for _, ids, g, *_ in studies}
        for r in inputs.cached_payload(inputs.COMPONENTS)["towns"][name]["rows"]:
            if r["gate"] == "coverage" and r["coverage"] >= lidar.MIN_COVERAGE:
                ids, g = by_key[r["outline"]]
                yield item(run, run, name, "study", g, [rows[i] for i in ids], r)
        return
    # Run 80 retained aggregates only. Rebuild all original studies and BST
    # bases and require the same numbers of incomplete native observations.
    counts = inputs.cached_payload(inputs.PIPELINE)["towns"][name]
    pending = Counter()
    trials = [("study", g, [rows[i] for i in ids], []) for _, ids, g, *_ in studies]
    trials += [("bst", sh.union_all([r[0] for r in low + high]), low, high) for low, high in seeds.values()]
    for stage, g, base, upper in trials:
        src = lidar.surface(g, tile_keys=c.study_keys(g) if stage == "study" else None)
        if src[2] < 1:
            pending[stage] += 1
            yield item(run, run, name, stage, g, base, upper=upper)
    if pending["study"] != counts["components"]["stops"].get("coverage", 0) or pending["bst"] != counts[
        "bst"
    ].get("partial_coverage", 0):
        raise ValueError((name, pending))


def near(window, rows, indices):
    import snowrecon_replay as replay

    name = window[0]
    records = [r for r in inputs.cached_payload(inputs.BATCH)["near_misses"] if r["municipality"] == name]
    wanted = [
        {k: v for k, v in r.items() if k != "replayed"}
        for r in records
        if r.get("replayed", {}).get("gate") == "coverage"
    ]
    if wanted:
        matches, _ = replay.recover(window, rows, indices, wanted)
        for g, _, base in matches:
            yield item("r77", "r77", name, "boundary", g, base)
    for r in records:
        if r.get("lidar_coverage") != "partial":
            continue
        geoms = np.array([p[0] for p in rows])
        areas = sh.area(b.core.to_metres(geoms, b.core.local_crs(window[2])))
        found = []
        tree = sh.STRtree(geoms)
        for i in np.flatnonzero(areas >= r["area_ha"] * 10000 / r["parcel_count"] - 1):
            for j in ([i] if r["parcel_count"] == 1 else tree.query(geoms[i], predicate="intersects")):
                base = [rows[k] for k in sorted({i, j})]
                if len(base) != r["parcel_count"]:
                    continue
                g = sh.union_all([x[0] for x in base])
                if round(b.core.to_metres(g, b.core.local_crs(g)).area / 10000, 4) != r["area_ha"]:
                    continue
                p = b.scan.island_terrain(g)
                if (
                    p
                    and p["drop"] == r["vertical_m"]
                    and round(b.access(p["run"][-1], indices[4])[0], 2) == r["road_m"]
                ):
                    found.append((g, base))
        ((g, base),) = found
        yield item("batch", "batch", name, "bst", g, base)


def reconstruct(resume):
    selection = selections(resume)
    groups = inputs.cached_payload(inputs.CURRENT_SEARCH)["groups"]
    towns = {name: old.result_town(groups, name).copy() for name in selection}
    for name, rows, _, studies, paths, *_ in old.inventory(towns):
        yield from current(name, rows, studies, paths, selection[name])
    pipeline = inputs.cached_payload(inputs.PIPELINE)["towns"]
    names = [
        n
        for n, r in pipeline.items()
        if r["bst"].get("partial_coverage") or r["components"]["stops"].get("coverage")
    ]
    # During the G-space outage, recover Noboribetsu from Run 87's pinned
    # complete XML geometry/role index. No labels are available. Require both
    # incomplete outlines to be below the ratio floor before using this path.
    if os.getenv("SNOWRECON_FRONTIER_CACHE") and "登別市" in names:
        import snowrecon_capacity_frontier as cap

        town = "登別市"
        names.remove(town)
        gs, roles, _, data, pin = cap.town_data(town)
        (window,) = [w for w in bst.windows(bst.PROVEN, resumed=True) if w[0] == town]
        if sorted(window[1]) != sorted(data["ids"]):
            raise ValueError("changed cell set")
        idx = b.layers(window[2].envelope.buffer(0.05))
        pub = sh.STRtree(gs[roles == 3])
        lots = [(g, {}, pin) for g in gs]
        seeds = {
            i: ([lots[j] for j in low], [lots[j] for j in high])
            for i, (low, high) in enumerate(bst.assemblies(lots, idx, pub, Counter(), name=town))
        }
        _, cand, _ = c.inventory(lots, idx, pub, b.ski_index())
        studies = c.search_area(lots, cand, idx[-1], c.neighbourhood(town, seeds))
        for task in historic("r80", town, lots, studies, seeds):
            if surface(task[0], task[1])[2] >= lidar.MIN_COVERAGE:
                raise ValueError("need original XML for eligible lots")
            yield task
    for run, windows in (
        ("r80", [w for w in bst.windows(bst.PROVEN, resumed=True) if w[0] in names]),
        ("r78", list(c.windows(c.TOWNS))),
    ):
        for n, rows, seeds, idx, pub, pistes in c.source_data(windows, resumed=run == "r80"):
            if run == "r80":
                rows, seeds = c.resumed_studies(n, rows, idx, pub)
            if not rows:
                continue
            _, candidates, _ = c.inventory(rows, idx, pub, pistes)
            studies = c.search_area(rows, candidates, idx[-1], c.neighbourhood(n, seeds))
            yield from historic(run, n, rows, studies, seeds)
    wanted = {
        r["municipality"]
        for r in inputs.cached_payload(inputs.BATCH)["near_misses"]
        if r.get("lidar_coverage") == "partial" or r.get("replayed", {}).get("gate") == "coverage"
    }
    for v in (None, b.VERIFY_TOWNS):
        for w in b.windows(b.TARGET, b.KINDS, v):
            if w[0] in wanted:
                yield from near(w, b.load_window(w), b.layers(w[2].envelope.buffer(0.05)))


def patches(source, crs):
    raw, src, _, _, _, inside, gaps = source
    labels, parts = lidar.void_patches(gaps, inside, 1)
    tiles = [[] for _ in parts]
    for shape, i in shapes(labels, mask=gaps, transform=src):
        tiles[int(i) - 1].append(sh.geometry.shape(shape))
    outlines = []
    for row, pieces in zip(parts, tiles):
        poly = b.core.to_metres(sh.union_all(pieces), crs, 3857)
        row["area_m2"] = math.ceil(poly.area * 100) / 100
        outlines.append(poly)
    return parts, outlines


def station(e, crs, base):
    from rasterio.features import rasterize

    z, dst = e["z"], e["dst"]
    mask = rasterize([b.core.to_metres(base, crs)], out_shape=z.shape, transform=dst).astype(bool)

    def point(domain, sign):
        valid = domain & np.isfinite(z)
        if not valid.any():
            return None
        y, x = np.unravel_index(np.where(valid, z * sign, np.inf).argmin(), z.shape)
        if not e["known"][y, x]:
            return None
        return list(b.core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))

    return point(e["mask"] & mask, 1), point(e["mask"], -1)


def surface(row, geom):
    keys = c.study_keys(geom) if row["stage"] in ("study", "component") else None
    source = lidar.surface(geom, masks=True, tile_keys=keys)
    if row["sha"] not in (None, source[4]) or row["ratio"] not in (None, source[2]):
        raise ValueError(("DEM drift", row["outline"], row["sha"], source[4], row["ratio"], source[2]))
    return source


def measure(task):
    row, geom, base, upper = task
    row = row.copy()
    src = surface(row, geom)
    row.update(sha=src[4], ratio=src[2])
    crs = b.core.local_crs(geom)
    lower = sh.union_all([r[0] for r in base]).intersection(geom)
    row.update(base=sh.geometry.mapping(geom), lower=sh.geometry.mapping(lower) if upper else None)
    if src[2] < lidar.MIN_COVERAGE:
        return dict(row, verdict="ineligible", reason="coverage"), {}
    ev = {}
    metrics = bounded_msr(geom, src, ev)
    # Run 90 also logged coverage stops where every native interior pixel
    # existed but the exterior gradient collar prevented a diagnosis.
    if src[2] == 1 and row["run"] == "r93":
        ref = lidar.msr(geom, source=src[:5])
        if not ref or ref["return_msr"] != metrics["return_lb"] or ref["steep_msr"] != metrics["steep_ub"]:
            raise ValueError(("control", row["outline"]))
        return dict(row, verdict="control", **metrics), {}
    parts, outlines = patches(src, crs)
    low, top = station(ev[3], crs, lower)
    why = eligible(src[2], parts, low)
    row.update(metrics, patches=parts, low=low, top=top)
    if why:
        return dict(row, verdict="ineligible", reason=why), {}
    row.update(bounded_graded(geom, ev))
    verdict, mode, miss = classify(row)
    row.update(terrain=verdict, mode=mode, miss=miss)
    return row, ev


def bridge(e, outlines):
    """Minimum number of unknown 3 m cells from the largest-span band to
    another known band that extends its range. Free travel inside a band.
    This locates a resurvey. No bridge can by itself prove an MSR pass.
    """
    from collections import deque

    band, unknown, best, z = (e[k] for k in ("band", "unknown", "winner", "z"))
    if not best.any():
        return dict(status="no known band")
    labels, n = nd.label(band)
    start = int(labels[best][0])
    lo, hi = z[best].min(), z[best].max()
    goals = set(np.unique(labels[band & ((z < lo) | (z > hi))]))
    edge = {}
    for y, x in np.argwhere(unknown):
        key = (int(y), int(x))
        edge.setdefault(key, [])
        for i, j in ((y - 1, x), (y, x - 1), (y + 1, x), (y, x + 1)):
            if 0 <= i < z.shape[0] and 0 <= j < z.shape[1]:
                if labels[i, j]:
                    label = int(labels[i, j])
                    edge[key].append(label)
                    edge.setdefault(label, []).append(key)
                if unknown[i, j]:
                    edge[key].append((int(i), int(j)))
    queue = deque([start])
    parent = {start: None}
    while queue:
        node = queue.popleft()
        if node in goals:
            cells = []
            while node != start:
                if isinstance(node, tuple):
                    cells.append(node)
                node = parent[node]
            footprint = sh.union_all(
                [sh.box(*e["dst"] * (x - 1, y - 1), *e["dst"] * (x + 2, y + 2)) for y, x in cells]
            )
            return dict(
                status="extends known span",
                unknown_cells=len(cells),
                patches=[i for i, g in enumerate(outlines) if footprint.intersects(g)],
                start_xy_m=e["dst"] * (cells[-1][1] + 0.5, cells[-1][0] + 0.5),
            )
        for nxt in edge.get(node, []):
            if nxt not in parent:
                parent[nxt] = node
                (queue.appendleft if isinstance(nxt, int) else queue.append)(nxt)
    return dict(status="no extending bridge")


def backup(task, e, roads):
    record, geom, base, upper = task
    src = surface(record, geom)
    crs = b.core.local_crs(geom)
    parts, outlines = patches(src, crs)
    winner = polygons(e["winner"], e["dst"])
    for g, p in zip(outlines, parts):
        p["to_return_m"] = round(winner.distance(g), 2) if not winner.is_empty else None
    lower = sh.union_all([p[0] for p in base]) if upper else geom
    region = "Kamikawa" if record["town"] in bst.PREVIEW else "Shiribeshi"
    try:
        preview130 = lidar.verify_bounded(geom, lower, record["town"], roads, source=src, region=region)
    except ValueError as error:
        if str(error) != "missing gap reference":
            raise
        # DEM10B can itself have holes. Never manufacture the reference
        # needed to put an error interval around a fill.
        preview130 = dict(
            verdict="missing gap reference", eligible=False, dem1a_sha256=src[4], coverage_ratio=src[2]
        )
    return dict(
        bridge=bridge(e, outlines),
        patches=parts,
        preview130={k: v for k, v in preview130.items() if k not in ("patches",)},
    )


def snowfall(name, low):
    cell = b.climate.mesh_code(*low[::-1])
    region = "Kamikawa" if name in bst.PREVIEW else "Shiribeshi"
    snow = {}
    for src in ("G02-12", "G02-22"):
        snow[src] = dict(
            cm=grid.depths({cell}, True, source=src).get(cell),
            v1=b.floor(name, low, region=region, version="v1", source=src),
        )
        if region == "Kamikawa":
            snow[src]["v2"] = b.floor(name, low, region=region, version="v2", source=src)
    return snow


def no_seams(parts, crs):
    # Skip disjoint pairs before applying the unchanged seam test.
    i, j = sh.STRtree(parts).query(parts, predicate="intersects")
    return not any(
        b.seam_overlap([parts[y], parts[x]], crs)
        for x, y in zip(i, j)
        if x > y and not parts[x].touches(parts[y])
    )


def screen(task, row, ev, indices, pistes):
    """Use BST's non-terrain checks directly. evaluate() must stop at a
    partial surface and must never receive synthetic full-coverage metadata.
    """
    _, g, base, upper = task
    name = row["town"]
    crs = b.core.local_crs(g)
    parts = [p[0] for p in base]
    whole = sh.union_all(parts)
    local = b.core.to_metres(whole, crs)
    clear, _ = b.filter_lots(parts, *indices[:2])
    listed = any(t == name for _, t in b.japan.LISTED)
    land = b.status(g, indices)
    gates = dict(
        whole=not upper and whole.equals(g),
        area=local.area >= 30000,
        seams=no_seams(parts, crs),
        forest_farm=len(clear) == len(parts),
        land_use=land in ("none", "notice"),
        ski=not b.ski_overlap(g, pistes),
    )
    row.update(
        gates=gates,
        lane="verify-doyu" if listed else "base",
        land_use=land,
        lots=len(base),
        audit="not reached",
    )
    low, top = row.get("low"), row.get("top")
    if not low:
        return
    snow = snowfall(name, low)
    version = "v1" if snow[old.SOURCE]["v1"] == "pass" else "v2" if "v2" in snow[old.SOURCE] else "v1"
    distance, road = b.access(low, indices[4])
    row.update(
        snow=snow,
        snow_robust=all(r[version] == "pass" for r in snow.values()),
        road_m=distance if road else None,
    )
    floor = snow[old.SOURCE][version]
    gates.update(snow=floor == "pass", road=distance <= 1000, summit=bool(top))
    if row.get("miss"):
        row["floor"] = floor
        gates["capacity"] = capacity_gate(row["outline"])
        if floor not in ("pass", "fail"):
            gates["snow"] = None
    if not ev or not road or distance > 1000 or not top:
        return
    e = ev[3]
    cat = bst.cat_route(road, top, crs)
    gates["cat"] = bool(cat and cat["feasible"])
    lift = bst.lift_line(
        b.core.to_metres(g, crs), np.where(e["known"], e["z"], np.nan), e["dst"], crs, road
    )
    fits = bool(lift and g.covers(lift[1]))
    row["tbar"] = fits
    if gates["cat"]:
        span = (
            min(row["graded_3m"], row["graded_5m"])
            if row["mode"] == "graded"
            else row["return_lb"]["median"]
        )
        row.update(efficiency(cat, span) if span else dict(cat_km=cat["cat_route_km"]))
    if False in gates.values() or not row["mode"]:
        return
    if row["mode"] == "graded":
        gates["tracks"] = all(g.covers(sh.geometry.shape(ev[s]["track"]["geometry"])) for s in (3, 5))
    location, _ = b.japan.screen_towns({row["outline"]: (g, False)})[row["outline"]]
    gates["boundary"] = bool(location and location[1] == name and (location in b.japan.LISTED) == listed)
    if False in gates.values():
        return
    plans = [
        p for p, _ in b.permits.features(b.japan.CACHE / "A13-15_01_GML.zip", g.envelope.buffer(0.001))
    ]
    permit = b.permits.permit_level(
        0, local.intersection(b.core.to_metres(sh.union_all(plans), crs)).area / 10000
    )
    gates["permit"] = permit in ("standard", "light")
    parcels = [
        dict(
            所在=p["所在"],
            地番=p["地番"],
            geometry=sh.geometry.mapping(geom),
            area_m2=round(b.core.to_metres(geom, crs).area, 2),
        )
        for geom, p, _ in base
    ]
    (sha,) = {h for _, _, h in base}
    audit_row = dict(
        municipality=name,
        parcels=[{k: p[k] for k in ("所在", "地番")} for p in parcels],
        parcel_count=len(base),
        area_ha=local.area / 10000,
        parcel_geometries=[p["geometry"] for p in parcels],
        chiban_source="MOJ 2026 XML " + sha,
    )
    audit = preview.audit.audit(
        row["outline"],
        audit_row,
        dict(geometry=row["base"]),
        {preview.audit.key(p): geom for geom, p, _ in base},
        {},
        preview=True,
    )
    row.update(audit=audit["status"], archive=sha)
    gates["audit"] = row["audit"] in inputs.PASSING and not audit["fixes"]
    if not all(gates.values()):
        return
    if row["miss"] and margin_review(row) != "discretion":
        return
    needs = ["coverage_certified", "mesh_src=G02-22"]
    if row["mode"] == "graded":
        needs.append("return_graded")
    if not fits:
        needs.append("tbar_flag")
    if version == "v2":
        needs.append("Kamikawa_v2")
    if row["miss"]:
        needs.append("discretion")
    if listed:
        needs.append("verify-doyu")
    row.update(
        needs=needs,
        flag=not fits,
        map=dict(
            base=row["base"],
            parcels=parcels,
            cat=cat["path"],
            tbar=list(lift[1].coords) if fits else None,
            track=e["track"]["geometry"] if row["mode"] == "graded" else None,
        ),
    )


def exclusions(resume):
    used = old.Search({}).used
    path = "docs/snowrecon_discretion.json"
    data = pinned("be38ba1e141e8065d9689fdd871218989ff5a6f1", path, resume["discretion_sha256"])
    for r in data["records"]:
        if r["tier"] == "discretion":
            used.update(bst.parcel_keys(r["town"], r["lots"]))
    for r in inputs.cached_payload(inputs.CURRENT_SEARCH)["sites"] + resume["sites"]:
        used.update(bst.parcel_keys(r["town"], r.get("lots") or r["map"]["parcels"]))
    for card in inputs.cached_payload(inputs.DECISIONS)["cards"]:
        used.update(bst.parcel_keys(card["municipality"], card["map"]["parcels"]))
    return used


def stamp(*, fieldwork=False, packet=None):
    product = inputs.COVERAGE_BOUNDS
    paths = inputs.dependencies(product)
    if fieldwork or packet is not None:
        # The output packet may not exist yet on the first field run.
        paths = tuple(p for p in paths if p != inputs.COVERAGE_PACKET)
    stamps = inputs.stamp(paths, product=product)
    if packet is not None:
        stamps[inputs.COVERAGE_PACKET] = hashlib.sha256(packet.encode()).hexdigest()
    return stamps


def rank_key(row):
    return (
        len(row["needs"]),
        not row["snow_robust"],
        not row["view_targets"],
        min(row["km"].values()),
        row["cat_km_per_100m"],
        row["road_m"],
        row["steep_ub"]["median"],
        row["outline"],
    )


def overlay(row):
    geom = sh.geometry.shape(row["base"])
    crs = b.core.local_crs(geom)
    raw, src, *_ = source = surface(row, geom)
    z, dst, mask = lidar.resample(geom, raw, src, 3)
    known = known_mask(z, lidar.resample(geom, (~np.isfinite(raw)).astype(float), src, 3)[0])
    e = {}
    bounded_diagnose(z, mask, known, 3, e)

    def mapped(g):
        return sh.geometry.mapping(b.core.from_metres(g, crs))

    layers = {k: mapped(polygons(e[k], dst)) for k in ("winner", "unknown", "steep")}
    layers["void"] = mapped(sh.union_all(patches(source, crs)[1]))
    return layers


def packet(sites):
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow("id town 所在 地番 area_m2 lane tier needs G02-12_cm G02-22_cm audit map".split())
    for s in sites:
        url = (
            "https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_coverage_bounds.html#" + s["id"]
        )
        for p in s["map"]["parcels"]:
            out.writerow(
                [
                    s["id"],
                    s["town"],
                    p["所在"],
                    p["地番"],
                    p["area_m2"],
                    s["lane"],
                    s["tier"],
                    " ".join(s["needs"]),
                    s["snow"]["G02-12"]["cm"],
                    s["snow"]["G02-22"]["cm"],
                    s["audit"],
                    url,
                ]
            )
    return buf.getvalue()


def finish(rows, resume, views):
    search = old.Search({})
    used = exclusions(resume)
    order = list(resume["groups"]) + list(old.GROUPS) + ["r80", "r78", "r77", "batch"]
    rows.sort(key=lambda r: (order.index(r["group"]), -r["ratio"], r["outline"]))
    controls = []
    records = []
    for r in rows:
        r["id"] = r["run"] + "-" + r["outline"][:12]
        if r.get("verdict") == "control":
            controls.append(r)
            continue
        records.append(r)
        r.update(km=old.distances(sh.geometry.shape(r["base"]), search.lifts, search.areas))
        r.update(views[r["outline"]])
        r["verdict"] = r.get("verdict") or r["terrain"]
        if r["verdict"] == "margin":
            tier = margin_review(r)
            if tier == "unverified":
                r.update(verdict=tier, tier=tier)
            else:
                r["verdict"] = "discretion" if tier == "discretion" else "rejected"
                if tier == "fail":
                    r["reason"] = "other gates"
        if r["verdict"] in ("certified pass", "discretion") and not r.get("needs"):
            r.update(verdict="rejected", reason="other gates")
    sites = []
    for r in sorted((r for r in records if r.get("needs")), key=rank_key):
        refs = bst.parcel_keys(r["town"], r["map"]["parcels"])
        if refs & used:
            r.update(verdict="rejected", reason="shared lot")
            del r["needs"], r["map"]
            continue
        used.update(refs)
        sites.append(r)
        r.update(rank=len(sites), tier="discretion" if r["miss"] else "conditional")
        r["map"]["rays"] = {
            k: [r["observer"], p]
            for k, p in r["targets"].items()
            if p and r["observer"] and r["view_clear_m"][k] is not None
        }
    examples = []
    for group in resume["groups"]:
        sample = max(
            (r for r in records if r["group"] == group and r["verdict"] == "indeterminate"),
            key=lambda r: r["return_lb"]["median"],
            default=None,
        )
        if sample:
            examples.append(sample)
    for r in sites + examples:
        r["layers"] = overlay(r)
        if "map" in r and r["mode"] == "natural":
            r["map"]["natural"] = r["layers"]["winner"]
    return dict(
        preview_only={"coverage_certified": False, "accept_bounded_voids": False},
        resume_commit=RESUME,
        resume_sha256=SHA,
        discretion_sha256=resume["discretion_sha256"],
        controls=controls,
        rows=records,
        sites=[r["id"] for r in sites],
        examples=[r["id"] for r in examples],
    )


def serialize(data):
    return json.dumps(
        data,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        default=lambda x: x.item() if isinstance(x, np.generic) else list(x),
    )


def evaluate(tasks):
    mask = sh.union_all([g.envelope.buffer(0.05) for _, g, _, _ in tasks])
    sh.prepare(mask)
    idx, pistes = b.layers(mask), b.ski_index()
    for task in sorted(tasks, key=lambda t: -(t[0]["ratio"] or 0)):
        r, ev = measure(task)
        if ev:
            screen(task, r, ev, idx, pistes)
            if r["terrain"] == "indeterminate":
                r.update(backup(task, ev[3], idx[4]))
        print(r["run"], r["town"], r["outline"][:12], r.get("terrain", r.get("verdict")), flush=True)
        yield r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", choices=[SOURCES], default=SOURCES)
    parser.add_argument("--min-ratio", type=float, choices=[lidar.MIN_COVERAGE], default=lidar.MIN_COVERAGE)
    parser.parse_args()
    resume = pinned(RESUME, "docs/snowrecon_g02_22_resume.json", SHA)
    from snowrecon_resorts import batch_views

    # Optional external checkpoint for long field runs. No checkpoint is
    # trusted by the checker, which always loads the actual DEM tiles.
    work = os.getenv("SNOWRECON_BOUNDS_WORK")
    if work and Path(work).is_file():
        checkpoint = json.loads(Path(work).read_bytes())
        if checkpoint["inputs"] != stamp(fieldwork=True) or checkpoint["resume"] != SHA:
            raise ValueError("stale bounds checkpoint")
        rows, views = checkpoint["rows"], checkpoint["views"]
        print("Resuming", len(rows), "field measurements")
    else:
        rows = list(evaluate(list(reconstruct(resume))))
        views = batch_views(
            {r["outline"]: sh.geometry.shape(r["base"]) for r in rows if r.get("verdict") != "control"},
            endpoints=True,
        )
        if work:
            Path(work).write_text(
                serialize(dict(inputs=stamp(fieldwork=True), resume=SHA, rows=rows, views=views))
            )
    report = finish(rows, resume, views)

    publish(report, resume)


def publish(report, resume):
    rows = report["rows"]
    sites = sorted((r for r in rows if "rank" in r), key=rank_key)
    print(
        Counter(r["run"] for r in rows),
        Counter(r["verdict"] for r in rows),
        len(report["controls"]),
        "controls",
        len(sites),
        "sites",
    )
    from check_snowrecon_coverage_bounds import check_scope

    content = packet(sites)
    report = dict(_inputs=stamp(packet=content), **report)
    check_scope(report, resume, packet=content)
    PACKET.write_bytes(content.encode())
    REPORT.write_text(serialize(report) + "\n")


if __name__ == "__main__":
    main()
