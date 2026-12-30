#!/usr/bin/env python3
"""Offline checks for SnowRecon polygon generation."""
from __future__ import annotations

import json
import math

from shapely.affinity import scale
from shapely.geometry import Point, shape
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import snowrecon_inputs as inputs
from snowrecon_inputs import BST_LANES, OUTSIDE_BASIS, OUTSIDE_SOURCE
from snowrecon_shard import read_routes, read_terrain, terrain_files

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "snowrecon_polygons.py")
ASSETS = Path(os.environ.get("SNOWRECON_ASSET_DIR", Path(ROOT) / "docs"))
PLOTS = ASSETS / "snowrecon_plots.geojson"
PARCELS = ASSETS / "snowrecon_parcels.geojson"


def fail(msg):
    print("FAIL", msg)
    return 1


def check_tbars(plots):
    folder = ASSETS / "snowrecon_tbar"
    rows = json.loads(folder.with_suffix(".json").read_bytes())
    rows.pop("_inputs", None)
    if rows.keys() != {f["properties"]["id"] for f in plots}:
        return fail("T-bar coverage")
    expected = {folder/(pid+".geojson") for pid, row in rows.items() if row["tbar_ok"] is True}
    if set(folder.iterdir()) != expected:
        return fail("T-bar shard mismatch")
    for ft in plots:
        pid = ft["properties"]["id"]
        r = rows[pid]
        if not r["tbar_ok"]:
            continue
        path = folder/(pid+".geojson")
        line = json.loads(path.read_bytes())
        if path.stat().st_size > 5000 or line["properties"] != {"id": pid, "kind": "tbar"}:
            return fail("invalid T-bar shard " + pid)
        lot = shape(ft["geometry"]).buffer(0)
        sx = 111320 * math.cos(math.radians(lot.centroid.y))
        segment = shape(line["geometry"])
        metric = scale(segment, sx, 111320, origin=(0, 0))
        if (segment.geom_type != "LineString" or len(segment.coords) != 2 or not segment.has_z
                or not lot.covers(segment)
                or scale(lot.boundary, sx, 111320, origin=(0, 0)).distance(metric) < 9.98):
            return fail("invalid T-bar corridor " + pid)
        gain = segment.coords[1][2] - segment.coords[0][2]
        avg = math.degrees(math.atan2(gain, metric.length))
        if not (300 <= r["tbar_len_m"] <= 1200 and 80 <= r["tbar_gain_m"]
                and 8 <= r["tbar_avg_deg"] <= 27 and r["tbar_max_deg"] <= 30
                and r["tbar_cross_deg"] <= 8 and abs(gain-r["tbar_gain_m"]) <= .01
                and abs(avg-r["tbar_avg_deg"]) <= .03
                and abs(metric.length/r["tbar_len_m"]-1) <= .02):
            return fail("invalid T-bar metrics " + pid)
    print("ok", len(expected), "T-bar corridors, lengths and grades")


def check_roads(routes, lots):
    from snowrecon_polygons import listings

    context = json.loads((Path(ROOT) / "data/snowrecon_context.json").read_bytes())
    context.pop("_inputs", None)
    cards = listings()
    for pid, ctx in context.items():
        card = cards.get(pid, {})
        if ctx.get("osm_road_m") is not None and (
                card.get("road_basis") != "context" or
                any(card.get(k) != ctx[k] for k in ("osm_road_m", "osm_road_class"))):
            return fail(f"changed context road for {pid}")
    for pid, row in routes.items():
        road = (row or {}).get("road") or {}
        if road == {"reason": "no_eligible_road"}:
            continue
        if road.get("distance_m") is None or not road.get("point") or road.get("road_class") == "track":
            return fail(f"missing or invalid road for {pid}")
        lot = lots[pid]
        sx = 111320 * math.cos(math.radians(lot.centroid.y))
        point = Point(road["point"])
        gap = scale(lot.boundary, sx, 110540, origin=point).distance(point)
        if abs(gap - road["distance_m"]) > 5:
            return fail(f"road distance mismatch for {pid}")
        ctx = context.get(pid, {})
        if road["basis"] == "context" and (road["point"] != ctx.get("road_pt") or
                                          road["road_class"] != ctx.get("osm_road_class")):
            return fail(f"road start differs from context for {pid}")
        # V2-only cards join the summary in snowFacts in the browser.
        if cards[pid].get("deck") not in ("orid", "ruby") and ctx.get("osm_road_m") is None:
            card = cards[pid]
            if (card.get("osm_road_m"), card.get("osm_road_class"), card.get("road_basis")) != (
                    road["distance_m"], road["road_class"], road["basis"]):
                return fail(f"route road missing from card for {pid}")
    print("ok", len(routes), "route starts and", len(context), "context roads")


# Update only after checking the new inventory against complete local sources.
SCAN_OUTLINE_SHA256 = "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"


def cached_scan_lots(rows):
    from importlib.util import find_spec
    from shapely.geometry import LineString
    import snowrecon_parcels_src as parcels
    from snowrecon_scan import fetch_lot, honshu, routes

    if find_spec("osmium") is None or not (routes.CACHE / "osm/hokkaido.osm.pbf").is_file():
        return None

    def cached_tile(key):
        # Never let a missing expansion tile trigger a network fetch in CI.
        return parcels.cached(honshu.CACHE, key, source="amx2024")

    try:
        return {pid: fetch_lot(LineString(row["run"]), load_tile=cached_tile)[0]
                for pid, row in rows.items()}
    except FileNotFoundError:
        return None


def check_assembly(row, feature):
    from snowrecon_scan import (cached_assembly, clear_islands, forest_index, island_terrain,
                                 japan, osm_strips, resorts, routes, screen, qualified)
    from importlib.util import find_spec
    from functools import partial
    from snowrecon_scan import mosaic
    import snowrecon_forest as forest

    lot = shape(feature["geometry"])
    metrics = row["terrain"]
    if (not lot.is_valid or lot.geom_type not in ("Polygon", "MultiPolygon")
            or row["marker"] or row["parcel_clear"] is not True or not qualified(row)
            or metrics["relief_m"] < 150 or metrics["return_15_25_m"] < 150
            or metrics["steep_sustained"] is not False or metrics["base_pt"] != row["run"][-1]
            or not all(lot.covers(Point(pt)) for pt in row["run"])
            or round(resorts.to_m(lot, lot.centroid.y, lot.centroid.x).area) != row["area_m2"]):
        return fail("invalid parcel-first evidence")
    try:
        if (find_spec("osmium") is None or not japan.N03.exists()
                or not (routes.CACHE / "osm/hokkaido.osm.pbf").exists()
                or not (japan.CACHE / forest.ZIPS["Hokkaido"]).exists()):
            raise FileNotFoundError
        tiles = cached_assembly(lot, source="amx2024")
        sampled = island_terrain(lot, stitch=partial(mosaic, offline=True))
    except FileNotFoundError:
        if japan.fingerprint([row, feature]) not in VERIFIED_ASSEMBLIES:
            return fail("changed assembly requires local parcel source, OSM, A13, DEM and N03")
        return
    a13 = forest_index(lot.envelope)
    strips = osm_strips({0: {"run": lot.envelope.exterior.coords}})[0]
    # Tolerance admits floating-point seam vertices to the candidate set only.
    # Equality below is exact, including holes and every excluded road strip.
    islands, _, _ = clear_islands(tiles, a13, [g for _, g in strips], area=lot.buffer(1e-12))
    if not any(g.equals(lot) and count == row["parcel_count"] for g, count in islands):
        return fail("parcel-first outline differs from clear parcel source union")
    gate = screen.forests({0: lot}, adjacency=True)[0]
    if (not qualified(gate) or gate["skithru"] != row["skithru"] or not sampled
            or any(metrics[k] != v for k, v in sampled["terrain"].items())
            or any(sampled[k] != row[k] for k in ("run", "drop", "base_m", "top_m"))):
        return fail("parcel-first forest or DEM mismatch")
    print("ok", feature["properties"]["id"], row["parcel_count"], "parcels, zero A13 overlap, DEM and forest gate")


# Pin only after the source-backed check succeeds.
VERIFIED_ASSEMBLIES = {"6a2be56da52e56a8c2b28044ceb0b9c7acb69df9bde0a126aa7a3318fe3e911f"}


def check_scan_outlines(rows, features):
    """Rebuild from local sources or verify the previously checked geometry and evidence."""
    from shapely.geometry import LineString
    from snowrecon_scan import assess, japan, osm_strips, resorts

    expected = {pid: p for pid, p in rows.items() if p["marker"] is False}
    if len(features) != len(expected) or {f["properties"]["id"] for f in features} != set(expected):
        return fail("resort belt outline inventory")
    for ft in features:
        row = expected[ft["properties"]["id"]]
        if row.get("origin") == "parcel_first" and check_assembly(row, ft):
            return 1
    expected = {pid:p for pid,p in expected.items() if p.get("origin") != "parcel_first"}
    features = [ft for ft in features if ft["properties"]["id"] in expected]
    evidence = []
    for ft in features:
        pid = ft["properties"]["id"]
        row = expected[pid]
        lot = shape(ft["geometry"])
        if (lot.geom_type not in ("Polygon", "MultiPolygon") or not lot.is_valid
                or not lot.covers(Point(row["run"][0])) or row["parcel_clear"] is not True
                or resorts.to_m(lot, lot.centroid.y, lot.centroid.x).area > 5_000_000
                or "gap_m" not in row["resolution"] or row["resolution"]["reason"] != "ok"):
            return fail("invalid cadastral scan outline " + pid)
        evidence.append([ft, row["run"], row["resolution"]])

    originals = cached_scan_lots(expected) if expected else None
    if originals is None:
        if japan.fingerprint(evidence) != SCAN_OUTLINE_SHA256:
            return fail("changed scan outlines require osmium and local Hokkaido OSM and parcel source tiles")
        return
    strips = osm_strips(expected)
    for ft in features:
        pid = ft["properties"]["id"]
        row, original = expected[pid], originals[pid]
        if (original is None or not shape(ft["geometry"]).equals(original)
                or assess(LineString(row["run"]), original, strips[pid]) != row["resolution"]):
            return fail("invalid cadastral scan outline " + pid)


# Only source-verified batches may use the offline CI path.
VERIFIED_BATCH = "34d3be1a3f89cf81fd1314d06d21071081339778ac196386d3e1c595ada07873"


def check_upgrade(pid, row, g, parts):
    import numpy as np
    import shapely as sh
    from snowrecon_batch import core, track_metrics
    from snowrecon_upgrade import KAMIKAWA

    from snowrecon_inputs import lidar_failure
    if lidar_failure(row):
        return False
    lane = row["lane"]
    if lane == "kamikawa-v2" and (row["municipality"] not in KAMIKAWA or row["floor_v2"] != "pass"):
        return False
    n = row["seed_count"]
    metric = core.to_metres(g, core.local_crs(g))
    if not 0 < n <= len(parts) <= n + 3 or row["grown"] != (len(parts) > n):
        return False
    if row["grown"] and metric.area > 1.5 * core.to_metres(sh.union_all(parts[:n]), core.local_crs(g)).area:
        return False
    if row["return_mode"] == "natural":
        return lane in ("natural-grown", "kamikawa-v2", "replay-access", "replay-boundary", "component", "restation") and row["return_m"] >= 150
    if lane not in ("graded", "kamikawa-v2") or row["return_m"] >= 150 or row["return_graded_m"] < 150:
        return False
    feature = json.loads((ASSETS / "snowrecon_batch" / (pid + ".json")).read_bytes())["return_track"]
    coords = np.asarray(feature["geometry"]["coordinates"])
    xy = np.column_stack(core.transformer(4326, core.local_crs(g))(*coords[:, :2].T))
    values = track_metrics(xy, coords[:, 2], metric)
    return all(row[k] == v for k, v in values.items())


def check_bst(pid, row, parts, indices=None, public=None):
    import shapely as sh
    import snowrecon_bst as bst
    from snowrecon_batch import graph, scan, terrain_failure, core, status
    n = len(row["base_parcels"])
    base_only = row["lane"] == "doyu-outside" and not row["skithru_parcels"]
    if not n or not (0 if base_only else 1) <= len(row["skithru_parcels"]) == len(parts)-n <= 10:
        return False
    base, ski = sh.union_all(parts[:n]), sh.union_all(parts[n:])
    overlay = json.loads((ASSETS / "snowrecon_batch" / (pid + ".json")).read_bytes())
    track = overlay.get("return_track")
    if (row.get("base_clear") is not True or row["terrain_basis"] != "dem1a" or terrain_failure(row)
            or bool(track) != (row["return_mode"] == "graded")
            or bool(overlay["tbar"]) != row["tbar"]
            or (overlay["tbar"] and not base.covers(shape(overlay["tbar"])))
            or (track and not base.covers(shape(track["geometry"])))
            or not base.equals(shape(overlay["lines"]["base"]))
            or (not base_only and not ski.equals(shape(overlay["lines"]["skithru"])))):
        return False
    crs = row["area_crs"]
    a, b = [core.to_metres(g, crs).area / 10000 for g in (base, ski)]
    if a < 3 or (not base_only and not 0 < b <= 3*a) or (a, b) != (row["base_ha"], row["skithru_ha"]):
        return False
    if indices is None:
        return True  # Offline acceptance additionally requires the pinned evidence hash.
    if bst.roles(parts, *indices[:2], public) != (list(range(n)), list(range(n, len(parts)))):
        return False
    edges = graph(parts[:n], indices[-1])
    if len(scan.components(parts[:n], edges)) != 1:
        return False
    edges.extend(graph(parts, indices[-1], minimum=30))
    return (len(scan.components(parts, edges)) == 1
            and all(status(p, indices) in ("none", "notice") for p in parts))


def check_outside(parts):
    import shapely as sh
    import snowrecon_forest as forest
    import snowrecon_japan as japan
    tree = forest.load_envelope(japan.CACHE / forest.ZIPS["Hokkaido"], sh.union_all(parts).envelope)
    dop = forest.load_doyu()
    for part in parts:
        if not forest.outside(*forest.metric_window(tree, part)):
            raise ValueError("parcel within A13 forest margin")
        if dop and len(dop[0][0].query(part, predicate="intersects")):
            raise ValueError("道有林 polygon contradicts A13 clearance")


def check_batch(features):
    import shapely as sh
    from snowrecon_batch import (
        access,
        core,
        excluded,
        filter_lots,
        floor,
        graph,
        handoff,
        japan,
        layers,
        routes,
        scan,
        status,
        measured_return, lidar_relief, verify_cells, VERIFY_TOWNS, legacy_companion, ski_index, review_gate,
        ID_BOOK, KINDS, TARGET, TARGET_SHA, TOWNS, NORTHERN, NORTH_KINDS, town_targets, BELT_TOWNS, resumed_cells,
        forest_margins, lot_key, read, seam_overlap, verify_xml,
    )
    from snowrecon_inputs import BATCH, TRIM, cached_payload, terrain_failure, parcel_refs

    data = cached_payload(BATCH)
    rows = data["plots"]
    from snowrecon_inputs import RESTATION, POLICY_REPORT
    report = cached_payload(RESTATION)
    if report["controls"] != {pid: rows[pid]["road_m"] for pid in read(POLICY_REPORT)["verified_ids"]}:
        return fail("station controls changed")
    for row in report["rows"]:
        if (row["town"] in VERIFY_TOWNS) != (row["lane"] == "verify-doyu"):
            return fail("station registry lane")
    print("Checked station controls", len(report["controls"]), "road rows", len(report["rows"]))
    from snowrecon_batch_rank import verify
    verify(rows, {f["properties"]["id"]: sh.geometry.shape(f["geometry"]) for f in features},
           inputs.policy())
    if data["companion"] != legacy_companion():
        return fail("legacy parcel evidence mismatch")
    import hashlib
    book = read(ID_BOOK)
    if (hashlib.sha256(TARGET.read_bytes()).hexdigest() != TARGET_SHA
            or data["sources"]["targets"] != TARGET_SHA
            or any(book.get(pid) != lot_key(row) for pid, row in rows.items())):
        return fail("HB target or identity mismatch")
    targets = read(TARGET)
    belt = data.get("belt_resume", {})
    if list(belt) != BELT_TOWNS:
        return fail("resumed municipality order")
    for name, counts in belt.items():
        if counts["cells"] != len(set(resumed_cells([name]))):
            return fail("resumed target coverage " + name)
    northern = data.get("northern", {})
    if list(northern) != NORTHERN:
        return fail("northern municipality order")
    for name, counts in northern.items():
        if counts["cells"] != len(town_targets(targets, NORTH_KINDS, [name])):
            return fail("northern target coverage " + name)
    from snowrecon_batch import outside_cells
    from snowrecon_opportunity import OUTSIDE_TOWNS
    outside = data["outside"]
    if list(outside) != OUTSIDE_TOWNS:
        return fail("A13 priority towns")
    for name, counts in outside.items():
        if (counts["cells"] != len(outside_cells([name]))
                or not counts.get("moj", 0) >= counts.get("outside", 0) == counts.get("parcels", 0)
                or counts.get("clear", 0) + counts.get("protection", 0) > counts.get("parcels", 0)):
            return fail("A13 funnel " + name)
    # The historical base-only funnels cover their original 20 towns.
    original = {k: len(town_targets(targets["v2"], [k], TOWNS)) for k in KINDS}
    for group in ("funnel", "backup"):
        if any(sum(town.get(k, 0) for town in data[group].values()) != original[k] for k in KINDS):
            return fail("HB target coverage")
        for name in VERIFY_TOWNS:
            if data[group].get(name, {}).get("cells") != len(verify_cells([name])):
                return fail("incomplete verify targets " + name)
    seen = set()
    lots = {f["properties"]["id"]: shape(f["geometry"]) for f in features}
    if lots.keys() != rows.keys() or len(features) != len(rows) or excluded() & lots.keys():
        return fail("batch coverage")
    import snowrecon_handoff_audit as audit
    import snowrecon_trim as trim
    reports = audit.inputs.load_audit()
    trims = cached_payload(TRIM)["parents"]
    trim.validate(trims, rows, reports)
    import snowrecon_components as components
    components.validate(cached_payload(components.inputs.COMPONENTS), rows, reports)
    print("Checked trim lineage", len(trims), "parents")
    if reports.keys() != audit.scope(rows).keys():
        return fail("handoff audit scope")
    for pid, report in reports.items():
        row = rows[pid]
        if report["input_sha256"] != audit.inputs.parcel_digest(row):
            return fail("stale handoff audit " + pid)
        if report["status"] not in audit.inputs.PASSING:
            continue
        refs = [audit.key(p) for p in parcel_refs(row)]
        sha = report["sha256"]
        if (row.get("chiban_source") != f"MOJ 2026 XML {sha}" or sha not in audit.MANIFEST
                or report["archive"] != Path(audit.MANIFEST[sha]).name
                or report["errors"] or not refs or not all(map(all, refs))
                or len(set(refs)) != len(refs) or len(refs) != report["parcels"]
                or len(refs) != len(row["parcel_geometries"])
                or report["hashes"] != [audit.digest(shape(g)) for g in row["parcel_geometries"]]
                or report["outline_pct"] > .5 or report["centroid_m"] > 1
                or max(report["area_pct"], report["recorded_area_pct"]) > 1
                or (report["old_pct"] > 1 and report["status"] != "re-survey flag")):
            return fail("invalid handoff audit " + pid)
    print("Checked handoff audit", len(reports), "plots")
    if (Path(ROOT) / "data/snowrecon_handoff_batch.csv").read_text() != handoff(rows):
        return fail("batch handoff mismatch")
    import csv
    if "reviewed_" + "relief" in (Path(ROOT) / "scripts/snowrecon_batch.py").read_text():
        return fail("selective LiDAR review")
    import inspect
    from snowrecon_lidar import summary, accepted_bound, gap_eligible, gap_verdict, bound_failures
    policy = inputs.policy()
    pending = read("scripts/snowrecon_forest_dem.json")["pending"]
    audit = data.get("bounded_audit", {})
    if len(audit) != len(pending):
        return fail("missing gap decisions")
    for target in pending:
        key = f'{target["town"]}/{target["base_ordinal"]}'
        report = audit[key]
        ratio, patches = report["coverage_ratio"], report["patches"]
        diagnosed = all("no diagnosis" not in report[k]["failures"] for k in ("low", "high") if k in report)
        if (ratio != target["coverage"]["dem1a_png"] or report["dem1a_sha256"] != target["sha256"]["dem1a_png"]
                or report["eligible"] != (gap_eligible(ratio, patches) and diagnosed)
                or report["gap_m2"] != round(sum(p["area_m2"] for p in patches), 2)):
            return fail("gap evidence " + key)
        verdict = "ineligible"
        if "low" in report:
            for side in ("low", "high"):
                r = report[side]
                if r["failures"] != ["no diagnosis"] and r["failures"] != bound_failures(r):
                    return fail("gap gates " + key)
            if report["eligible"]:
                verdict = gap_verdict(report["low"]["failures"], report["high"]["failures"])
        if report["verdict"] != verdict:
            return fail("gap verdict " + key)
    for pid, row in rows.items():
        if "bounded" in row and not accepted_bound(row, policy):
            return fail("unapproved bounded terrain " + pid)
    verdict = inspect.getsource(terrain_failure)
    if "return_msr" not in verdict or "return_single_3m" in verdict or "return_1a" in verdict:
        return fail("single-grid verdict")
    for entry in csv.DictReader(handoff(rows).splitlines()):
        r = rows[entry["id"]]
        if (r["terrain_basis"] != "dem1a" or (r["coverage_ratio"] != 1 and not accepted_bound(r, policy))
                or r["steep_msr"]["median"] >= 100
                or (r.get("return_mode") != "graded" and
                    (r["return_msr"]["median"] < 150 or r["return_msr"]["p25"] < 135))):
            return fail("MSR handoff " + entry["id"])
        if terrain_failure(rows[entry["id"]]):
            return fail("ineligible handoff " + entry["id"])
    for pid, row in rows.items():
        if row["terrain_basis"] == "dem1a":
            for key, single in (("return_msr", "return_single_3m"), ("steep_msr", "steep_1a")):
                values = row[key]["estimates"]
                if len(values) != 16 or values[4] != row[single] or summary(values) != row[key]:
                    return fail("invalid grid statistics " + pid)
        if row["terrain_failure"] != terrain_failure(row):
            return fail("inconsistent DEM1A verdict " + pid)
    manifest = json.loads((Path(ROOT) / "scripts/snowrecon_moj2026.json").read_bytes())
    sources = {"MOJ 2026 XML " + r["sha256"] for r in manifest}
    for pid, lead in data["honshu_leads"].items():
        if not lead["parcels"]:
            continue
        parts = [shape(p) for p in lead["parcel_geometries"]]
        code = {"HON-003": "05210", "HON-027": "20561"}[pid]
        if (
            len(parts) != len(lead["parcels"])
            or lead["chiban_source"]
            not in {
                "MOJ 2026 XML " + r["sha256"] for r in manifest if Path(r["url"]).name.startswith(code + "-")
            }
            or any(
                not g.is_valid
                or g.is_empty
                or round(core.to_metres(g, core.local_crs(g)).area, 2) != lot["area_m2"]
                for g, lot in zip(parts, lead["parcels"])
            )
        ):
            return fail("lead XML reference " + pid)
    parcels = {}
    for pid, g in lots.items():
        r = rows[pid]
        if r.get("region") == "Honshu" and (
            r.get("pref_forest") != "verify via registry"
            or r.get("base_clear") is not False
            or r.get("floor_v1") not in ("pass", "fail", "marginal")
            or r.get("floor_v2") not in ("pass", "fail", "marginal")
        ):
            return fail("HB prefecture or floor " + pid)
        parts = [shape(p) for p in r["parcel_geometries"]]
        parcels[pid] = parts
        bst = r.get("lane") in BST_LANES
        if bst and not check_bst(pid, r, parts):
            return fail("invalid BST construction or geometry " + pid)
        if not bst and "lane" in r and not check_upgrade(pid, r, g, parts):
            return fail("invalid return or preview evidence " + pid)
        verify = r.get("handoff_lane") == "verify-doyu"
        exempt = r.get("lane") == "doyu-outside"
        if exempt and (r.get("doyu_basis") != OUTSIDE_BASIS or r.get("doyu_pct") != 0
                       or r.get("doyu_src") != OUTSIDE_SOURCE
                       or reports.get(pid, {}).get("status") not in audit.inputs.PASSING):
            return fail("missing A13 proof or audit " + pid)
        if verify and (
            r.get("base_clear") != "unverified" or r.get("pref_forest") != "verify via registry"
            or r["municipality"] not in VERIFY_TOWNS
            or any(r[k] is not None and r[k] < 150 for k in ("lidar_return_5m", "lidar_return_10m"))
            or (r["lidar_m"] is None) != (r["lidar_coverage"] == "absent")
            or (r["lidar_m"] is not None and r["lidar_m"] < 150)
            or len(scan.components(parts, graph(parts, sh.STRtree([])))) != 1
        ):
            return fail("invalid registry evidence " + pid)
        refs = {(r["municipality"], p["所在"], p["地番"]) for p in parcel_refs(r)}
        if len(refs) != len(parts) or refs & seen or seam_overlap(parts, core.local_crs(g)):
            return fail("duplicate or overlapping HB lot " + pid)
        seen.update(refs)
        if (
            not g.is_valid
            or not g.equals(sh.union_all(parts))
            or len(parts) != len(parcel_refs(r))
            or r["chiban_source"] not in sources
            or ((r["district"], r["municipality"]) in japan.LISTED) != (verify or exempt)
            or (not bst and r["terrain"]["relief_m"] < 150)
            or r["vertical_m"] < 150
            or (r["return_m"] < 150 and r.get("return_mode") != "graded")
            or r["terrain"]["steep_sustained"]
            or r["steep_m"] >= 100
            or r["permit"] not in ("standard", "light")
            or r["land_use"] not in ("none", "notice")
            or not r["cat"]
            or not inputs.lift_pass(r["tbar"], inputs.policy())
            or r["road_m"] > 1000
            or r["floor"] != "pass"
        ):
            return fail("HB evidence " + pid)
        crs = core.local_crs(g)
        if r["area_crs"] != crs or any(
            round(core.to_metres(p, crs).area, 2) != ref["area_m2"] for p, ref in zip(parts, parcel_refs(r))
        ):
            return fail("HB parcel area " + pid)
    if not lots:
        return
    # Keep the original XML/terrain proof intact. Planner evidence is checked
    # separately above and must never affect gate membership.
    gates = {pid: {k: v for k, v in row.items() if k not in ("planner", "planner_rank")}
             for pid, row in rows.items()}
    # Keep the original XML proof independent of the separately pinned replay.
    from snowrecon_inputs import RDCL, require_replay_policy
    require_replay_policy(rows.values(), policy)
    manifest = read(RDCL)
    results = [(i, r["replayed"]) for i, r in enumerate(data["near_misses"]) if "replayed" in r]
    if japan.fingerprint([manifest, results]) != "a764b7da4d85e077c1cf708f3163eb041c8017e328e68393ab8a8135cd30b404":
        return fail("changed road tiles or replay verdicts require source review")
    for pid, row in rows.items():
        road = row["routes"]["road"]
        if row.get("road_src") == "gsi_rdcl" or road.get("basis") == "gsi_rdcl":
            if (not scan.public_rdcl(road) or row.get("rdCtg") != road["rdCtg"]
                    or road.get("road_src") != row.get("road_src") or not road.get("point")
                    or manifest.get(road.get("tile")) != road.get("sha256") or road["distance_m"] > 1000
                    or round(road["distance_m"], 2) != row["road_m"]):
                return fail("GSI access " + pid)
            line = sh.LineString([row["run"][-1], road["point"]])
            if abs(core.to_metres(line, core.local_crs(sh.Point(row["run"][-1]))).length - road["distance_m"]) > .01:
                return fail("GSI access point " + pid)
        if " / " in row["municipality"]:
            from snowrecon_replay import municipalities, source_map
            _, polygons = source_map(lots[pid])
            keys = {key[1]: key for key in polygons}
            result = municipalities([(g, keys.get(p.get("municipality"))) for g, p in
                                     zip(parcels[pid], parcel_refs(row))], polygons, policy=policy)
            if not result or any(row.get(k) != v for k, v in result.items()):
                return fail("mixed municipalities " + pid)
    misses = [{k: v for k, v in r.items() if k != "replayed"} for r in data["near_misses"]]
    proof = japan.fingerprint([dict(data, plots=gates, near_misses=misses), features])
    if not (
        japan.N03.exists()
        and (routes.CACHE / "osm/hokkaido.osm.pbf").exists()
        and (japan.CACHE / "A12-15_01_GML.zip").exists()
    ):
        if proof != VERIFIED_BATCH:
            return fail("changed HB evidence requires local sources")
        return
    # The pinned proof covers the complete, grouped XML geometries. A changed
    # parcel cache must replay every sheet, even if the union still matches.
    if proof != VERIFIED_BATCH:
        verify_xml(data)
    # Parent-first adjacency and dropped lots are properties of the full XML
    # neighbourhood, which cannot be inferred from the retained child alone.
    trim_overlays = {}
    if any(r.get("lane") == trim.LANE for r in rows.values()):
        replayed, candidates = trim.screen(*trim.inventory())
        for candidate in candidates:
            parent = candidate["parent_id"]
            child = trims[parent].get("child")
            if child:
                if (replayed[parent]["outline_sha256"] != trims[parent]["outline_sha256"]
                        or lot_key(candidate) != lot_key(rows[child])):
                    return fail("trim growth replay " + child)
                trim_overlays[child] = candidate["overlay"]
    hon = {pid: g for pid, g in lots.items() if rows[pid].get("region") == "Honshu"}
    import snowrecon_tohoku as region

    if data["sources"].get("tohoku_osm") != region.OSM_SHA:
        return fail("Tohoku OSM pin")
    if (region.CACHE / "A13-15_05_GML.zip").exists():
        for pid, lead in data["honshu_leads"].items():
            if lead["parcels"]:
                parts = [shape(p) for p in lead["parcel_geometries"]]
                pref = {"HON-003": "05", "HON-027": "20"}[pid]
                g = sh.union_all(parts)
                trees, farm, _ = region.layers(pref, g.envelope.buffer(0.001))
                if (
                    any(len(filter_lots(parts, tree, farm)[0]) != len(parts) for tree in trees)
                    or region.permit(g, pref)["permit_profile"] != lead["permit"]
                ):
                    return fail("lead A13 or permit " + pid)
    from snowrecon_batch import lidar_upgrade, verify_terrain
    for pid, g in lots.items():
        if rows[pid].get("lane") in BST_LANES:
            continue  # Replayed below with the base, road and forest indices.
        if "lane" not in rows[pid]:
            replay = rows[pid].copy()
            verify_terrain(replay, g)
            if replay != rows[pid]:
                return fail("DEM1A replay " + pid)
            continue
        replay = rows[pid].copy()
        overlay = json.loads((ASSETS / "snowrecon_batch" / (pid + ".json")).read_bytes())
        if "return_track" in overlay:
            replay["return_track"] = overlay["return_track"]
        if (lidar_upgrade(replay, g) or replay.pop("return_track", None) != overlay.get("return_track")
                or replay != rows[pid]):
            return fail("DEM1A grid or return replay " + pid)
    if hon:
        boundaries = region.towns()
        for pid, g in hon.items():
            r = rows[pid]
            (code,) = [k for k, name in region.TOWNS.items() if name == r["municipality"]]
            pref = code[:2]
            mask = g.envelope.buffer(0.03)
            idx = region.indices(pref, mask, region.osm(pref, mask))
            clean, _ = filter_lots(parcels[pid], *idx[:2])
            sampled = scan.island_terrain(g)
            if (
                len(clean) != len(parcels[pid])
                or not boundaries[code].covers(g)
                or r["prefecture"] != region.PREFS[pref]
                or len(scan.components(parcels[pid], graph(parcels[pid], idx[-1]))) != 1
                or any(status(p, idx) not in ("none", "notice") for p in parcels[pid])
                or status(g, idx) != r["land_use"]
                or region.permit(g, pref)["permit_profile"] != r["permit"]
                or not sampled
                or sampled["terrain"] != r["terrain"]
                or (r.get("return_mode") != "graded" and measured_return(g) < 150)
                or sampled["run"] != r["run"]
                or sampled["drop"] != r["vertical_m"]
                or floor(r["municipality"], r["run"][-1], region="Tohoku") != "pass"
                or any(r[k] != v for k, v in region.snow(r["run"][-1]).items())
                or round(access(r["run"][-1], idx[4])[0], 2) != r["road_m"]
            ):
                return fail("HB Honshu sources " + pid)
        lots = {pid:g for pid,g in lots.items() if pid not in hon}
    ski = ski_index()
    margins = forest_margins(lots)
    mask = sh.union_all([g.envelope.buffer(0.01) for g in lots.values()])
    indices = layers(mask)
    towns = japan.screen_towns({k: (g, False) for k, g in lots.items()})
    for pid, g in lots.items():
        r, parts = rows[pid], parcels[pid]
        if r.get("lane") in BST_LANES:
            import snowrecon_bst as bst
            if not check_bst(pid, r, parts, indices, bst.public_index(mask)):
                return fail("BST forest or connectivity " + pid)
            records = [(p, ref, r["chiban_source"].split()[-1]) for p, ref in zip(parts, parcel_refs(r))]
            n = len(r["base_parcels"])
            is_trim = r["lane"] == trim.LANE
            diagnostic = dict(lane=trim.LANE, region=trims[r["parent_id"]]["region"]) if is_trim else None
            exempt = r["lane"] == "doyu-outside"
            if exempt:
                if towns[pid][0] != (r["district"], r["municipality"]):
                    return fail("A13 listed municipality " + pid)
                check_outside(parts)
            replay = bst.evaluate(r["municipality"], records[:n], records[n:], indices, ski, bst.Counter(),
                                  trim=diagnostic, outside=exempt,
                                  road_tiles={} if r.get("road_src") == "gsi_rdcl" else None)
            if not replay:
                return fail("BST replay " + pid)
            overlay = replay.pop("overlay")
            if is_trim:
                if towns[pid][0] != (r["district"], r["municipality"]):
                    return fail("trim municipality " + pid)
                replay.update({k: r[k] for k in ("lane", "parent_id", "added_base", "added_ski", "approximate")})
                if pid not in trim_overlays:
                    return fail("trim parent replay " + pid)
                if "dropped" in trim_overlays[pid]["lines"]:
                    overlay["lines"]["dropped"] = trim_overlays[pid]["lines"]["dropped"]
            replay.pop("geometry")
            replay.update(forest_office_m=margins[pid], overlay_sha256=r["overlay_sha256"])
            classes = []
            if r.get("road_src") != "gsi_rdcl":
                replay["routes"]["road"] = access(replay["run"][-1], scan.road_index(classes=classes), classes)
            if (json.loads(json.dumps(replay)) != gates[pid] or json.loads(json.dumps(overlay)) !=
                    json.loads((ASSETS / "snowrecon_batch" / (pid + ".json")).read_bytes())):
                return fail("BST evidence mismatch " + pid)
            continue
        clean, _ = filter_lots(parts, *indices[:2])
        preview = r.get("lane") == "kamikawa-v2"
        if preview and any(r["floor_" + v] != floor(r["municipality"], r["run"][-1],
                                                    region="Kamikawa", version=v) for v in ("v1", "v2")):
            return fail("Kamikawa floor " + pid)
        replay = r.copy()
        if review_gate(replay, g, ski) or replay != r:
            return fail("ski overlap, park or DEM1A return mismatch " + pid)
        if r.get("handoff_lane") == "verify-doyu" and lidar_relief(g, optional=True) != (
            r["lidar_m"], r["lidar_coverage"]
        ):
            return fail("DEM1A mismatch " + pid)
        sampled = scan.island_terrain(g)
        if r.get("lane") in {"replay-access", "replay-boundary"}:
            from snowrecon_replay import municipalities, source_map
            sources, polygons = source_map(g)
            town = sources.get(r["chiban_source"].split()[-1])
            match = municipalities([(part, town) for part in parts], polygons, policy=policy)
            if not match or any(r.get(k) != v for k, v in match.items()) or town[0] != r["district"]:
                return fail("HB replay centroid " + pid)
        elif towns[pid][0] != (r["district"], r["municipality"]):
            return fail("HB municipality " + pid)
        roads = indices[4]
        if r.get("road_src") == "gsi_rdcl":
            gsi = scan.gsi_road_index(scan.zone(sh.Point(r["run"][-1]), 1005))
            if access(r["run"][-1], gsi, details=True) != r["routes"]["road"]:
                return fail("HB road tile " + pid)
            roads = scan.combined_roads(roads, gsi)
        if r.get("lane") == "restation":
            from snowrecon_restation import screen_station
            lots_for_station = list(zip(parts, r["parcels"], [r["chiban_source"]]*len(parts)))
            failed, evidence = screen_station(r["municipality"], g, sampled, lots_for_station, indices)
            if (failed or evidence["station"] != r["run"][-1] or evidence["votes"] != r["station_votes"]
                    or evidence["construction"][0] != r["run"][0] or evidence["road_m"] != r["road_m"]):
                return fail("DEM1A station replay " + pid)
            sampled["run"] = r["run"]
        if (
            margins[pid] != r["forest_office_m"]
            or len(clean) != len(parts)
            or len(scan.components(parts, graph(parts, indices[-1]))) != 1
            or any(status(p, indices) not in ("none", "notice") for p in parts)
            or status(g, indices) != r["land_use"]
            or not sampled
            or sampled["terrain"] != r["terrain"]
            or (r.get("lane") != "restation" and r.get("return_mode") != "graded" and measured_return(g) < 150)
            or sampled["drop"] != r["vertical_m"]
            or sampled["run"] != r["run"]
            or (not preview and floor(r["municipality"], sampled["run"][-1]) != "pass")
            or round(access(sampled["run"][-1], roads)[0], 2) != r["road_m"]
        ):
            return fail("HB source mismatch " + pid)
    print("Verified HB parcels, N03, A13, A12, water, parks, terrain and road", proof)


def check_inholdings(rows):
    from snowrecon_core import from_metres, local_crs, to_metres

    seen = set()
    for row in rows:
        pid = row["snowrecon_id"]
        geom = shape(row["geometry"])
        if (pid in seen or geom.geom_type not in ("Polygon", "MultiPolygon")
                or geom.is_empty or not geom.is_valid):
            return fail("Western parcel outline " + pid)
        seen.add(pid)
        crs = local_crs(geom)
        parcel = to_metres(geom, crs)
        center = from_metres(parcel.centroid, crs)
        if (round(parcel.area) != row["m2"] or round(center.x, 6) != row["lon"]
                or round(center.y, 6) != row["lat"]):
            return fail("Western parcel area or centroid " + pid)
    if not seen:
        return fail("empty Western parcel bundle")
    print("Checked Western cadastral outlines", len(seen))


def check_nv_shadow(rows):
    from pyproj import Transformer
    from shapely.ops import transform, unary_union

    project = Transformer.from_crs(4326, 32611, always_xy=True).transform
    seen = set()
    for row in rows:
        pid = row["snowrecon_id"]
        parcel = transform(project, shape(row["geometry"]))
        parts = [transform(project, shape(g)) for g in row["parcel_shapes"]]
        if (pid in seen or not parcel.is_valid or parcel.geom_type != "Polygon" or parcel.is_empty
                or len(parts) != len(row["parcels"]) or len(parts) != row["lot_count"]
                or any(p.geom_type != "Polygon" or p.is_empty or not p.is_valid for p in parts)
                or parcel.symmetric_difference(unary_union(parts)).area > 0.01
                or abs(parcel.area - row["m2"]) > 0.01
                or parcel.centroid.distance(Point(*project(row["lon"], row["lat"]))) > 0.01):
            return fail("Nevada terrain geometry " + pid)
        seen.add(pid)
    print("Checked Nevada terrain-only outlines", len(seen))


def check_swmt(folder):
    index = json.loads((folder / "index.json").read_bytes())
    if check_inholdings(index["rows"]):
        return 1
    zones = set(index["screened"])
    if {path.stem for path in folder.glob("*.geojson")} != zones:
        return fail("SW Montana zone inventory")
    outlines = {}
    for name in sorted(zones):
        rows = json.loads((folder / (name + ".json")).read_bytes())["rows"]
        geo = json.loads((folder / (name + ".geojson")).read_bytes())
        if rows and check_inholdings(rows):
            return 1
        expected = []
        for row in rows:
            key = row["snowrecon_id"]
            if row["zone"] != name or outlines.setdefault(key, row["geometry"]) != row["geometry"]:
                return fail("SW Montana conflicting outline " + key)
            expected.append(dict(type="Feature", properties=dict(id=key, tier=row["tier"]),
                                 geometry=row["geometry"]))
        if geo != dict(type="FeatureCollection", features=expected):
            return fail("SW Montana GeoJSON mismatch " + name)
    report = json.loads((folder / "report.json").read_bytes())
    for key in report["suppressed_by_failure"]:
        outlines.pop(key)
    if outlines != {row["snowrecon_id"]: row["geometry"] for row in index["rows"]}:
        return fail("SW Montana index outlines")
    print("Checked SW Montana outlines", len(outlines), "across", len(zones), "windows")


def check_bundle():
    plots = json.loads(PLOTS.read_text(encoding="utf-8"))
    if any(f["properties"].get("deck") == "landsale" or f["properties"].get("id", "").startswith("LS-")
           for f in plots["features"]):
        return fail("municipality leads cannot have map geometry")
    if ASSETS.resolve() == (Path(ROOT) / "docs").resolve():
        if check_nv_shadow(json.loads((ASSETS / "nevada/terrain_shadow.json").read_bytes())["rows"]):
            return 1
        if check_inholdings(json.loads((ASSETS / "nevada/index.json").read_bytes())["rows"]):
            return 1
        if check_inholdings(json.loads((ASSETS/"snowrecon_us/carson/index.json").read_bytes())["rows"]):
            return 1
        if check_inholdings(json.loads((ASSETS/"snowrecon_us/utah/index.json").read_bytes())["rows"]):
            return 1
        northwest = ASSETS / "snowrecon_us/panhandle/index.json"
        if northwest.exists():
            from snowrecon_panhandle import check_neighbors
            check_neighbors(json.loads(northwest.read_bytes())["rows"])
        if check_inholdings(json.loads((ASSETS / "snowrecon_inholdings.json").read_bytes())["rows"]):
            return 1
        if check_inholdings(json.loads((ASSETS/"snowrecon_us/plateaus/index.json").read_bytes())["rows"]):
            return 1
        from shapely.ops import unary_union
        truckee = json.loads((ASSETS / "snowrecon_us/truckee/plots.json").read_bytes())["rows"]
        assemblies = ASSETS / "snowrecon_us/nvca-assemblies"
        cards = json.loads((assemblies / "index.json").read_bytes())["rows"]
        if [r["snowrecon_id"] for r in cards] != json.loads((assemblies / "report.json").read_bytes())["new_ids"]:
            return fail("Nevada assembly inventory mismatch")
        if cards and check_inholdings(cards):
            return 1
        for row in cards:
            edges = shape(row["neighbors"])
            if edges.geom_type != "MultiLineString" or not edges.is_valid or edges.is_empty:
                return fail("Nevada assembly linework " + row["snowrecon_id"])
        sierra = ASSETS / "snowrecon_us/sierra-west"
        west_rows = json.loads((sierra / "plots.json").read_bytes())["rows"]
        if [r["snowrecon_id"] for r in west_rows] != json.loads((sierra / "report.json").read_bytes())["new_ids"]:
            return fail("Sierra West inventory mismatch")
        if west_rows and check_inholdings(west_rows):
            return 1
        if check_inholdings(truckee):
            return 1
        for row in truckee:
            parts = [shape(part) for part in row["parcels"]]
            if (len(parts) != len(row["parcel"].split(" + "))
                    or any(p.geom_type != "Polygon" or not p.is_valid or p.is_empty for p in parts)
                    or unary_union(parts).symmetric_difference(shape(row["geometry"])).area >= 1e-12):
                return fail("Truckee member outlines " + row["snowrecon_id"])
        if (ASSETS / "snowrecon_us/wa-west").exists():
            from check_wa_west import polygons as wa_west_polygons
            wa_west_polygons(ASSETS / "snowrecon_us/wa-west", check_inholdings)
        from snowrecon_south_checks import polygons as south_polygons
        if (ASSETS / "snowrecon_us/south-cascades").exists():
            south_polygons(ASSETS / "snowrecon_us/south-cascades", check_inholdings)
        from snowrecon_wy_sweep import check_geometry as check_wy_sweep
        check_wy_sweep(json.loads((ASSETS / "snowrecon_us/wy-sweep/index.json").read_bytes())["rows"])
        from snowrecon_bigbelt import check_geometry
        check_geometry(json.loads((ASSETS / "snowrecon_us/bigbelt-seam/index.json").read_bytes())["rows"])
        nv_rows = json.loads((ASSETS / "snowrecon_us/nv-sweep/index.json").read_bytes())["rows"]
        if nv_rows and check_inholdings(nv_rows):
            return 1
        for row in nv_rows:
            lines = shape(row["neighbors"])
            if lines.geom_type != "MultiLineString" or not lines.is_valid:
                return fail("Nevada sweep neighbors " + row["snowrecon_id"])
        from snowrecon_clearwater import check_geometry as check_clearwater
        check_clearwater(json.loads((ASSETS / "snowrecon_us/clearwater/index.json").read_bytes())["rows"])
        from snowrecon_mtid_gaps import check_geometry as check_mtid
        check_mtid(json.loads((ASSETS / "snowrecon_us/mtid-gaps/index.json").read_bytes())["rows"])
        from snowrecon_id_sweep import check_geometry as check_id_sweep
        check_id_sweep(json.loads((ASSETS / "snowrecon_us/id-sweep/index.json").read_bytes())["rows"])
        if (ASSETS / "snowrecon_us/alaska/matsu.json").exists():
            from check_ak_matsu import check as check_matsu
            check_matsu(ASSETS / "snowrecon_us/alaska")
        if (ASSETS / "snowrecon_us/alaska/fairbanks.json").exists():
            from check_ak_terrain_first import check as check_ak_terrain
            for borough in ("fairbanks","anchorage"):
                check_ak_terrain(borough, ASSETS / "snowrecon_us/alaska")
        if (ASSETS / "snowrecon_us/mt-assemblies-3").exists():
            from snowrecon_mt_assemblies3 import check_geometry as check_mt_wave3
            check_mt_wave3(ASSETS / "snowrecon_us/mt-assemblies-3")
        if (ASSETS / "snowrecon_us/mt-assemblies-2").exists():
            from snowrecon_mtidwy_assemblies import check_geometry as check_mt_wave2
            check_mt_wave2(ASSETS / "snowrecon_us/mt-assemblies-2")
        if (ASSETS / "snowrecon_us/mtidwy-assemblies").exists():
            from snowrecon_mtidwy_assemblies import check_geometry as check_assemblies
            check_assemblies(ASSETS / "snowrecon_us/mtidwy-assemblies")
        if (ASSETS / "snowrecon_us/idwy-assemblies-2").exists():
            from snowrecon_mtidwy_assemblies import check_geometry as check_assemblies
            check_assemblies(ASSETS / "snowrecon_us/idwy-assemblies-2")
        if (ASSETS / "snowrecon_us/idwy-assemblies-3").exists():
            from snowrecon_idwy_assemblies3 import check_geometry as check_idwy3
            check_idwy3(ASSETS / "snowrecon_us/idwy-assemblies-3")
        if (ASSETS / "snowrecon_us/idwy-newsites").exists():
            from snowrecon_idwy_newsites import check_geometry as check_newsites
            check_newsites(ASSETS / "snowrecon_us/idwy-newsites")
        if (ASSETS / "snowrecon_us/mtidwy-recovery").exists():
            from snowrecon_mtidwy_recovery import check_geometry as check_recovery
            check_recovery(json.loads((ASSETS / "snowrecon_us/mtidwy-recovery/index.json").read_bytes())["rows"])
        if (ASSETS / "snowrecon_us/pnw-sweep").exists():
            from check_pnw_sweep import check_geometry as check_pnw
            check_pnw(json.loads((ASSETS / "snowrecon_us/pnw-sweep/index.json").read_bytes())["rows"])
            wave3 = ASSETS / "snowrecon_us/orwa-assemblies-3/index.json"
            if wave3.exists():
                cards = json.loads(wave3.read_bytes())
                check_pnw(cards["rows"] + cards["rejected"])
            if (ASSETS / "snowrecon_us/pnw-recovery").exists():
                check_pnw(json.loads((ASSETS / "snowrecon_us/pnw-recovery/index.json").read_bytes())["rows"])
            if (ASSETS / "snowrecon_us/pnw-assemblies/index.json").exists():
                check_pnw(json.loads((ASSETS / "snowrecon_us/pnw-assemblies/index.json").read_bytes())["rows"])
            if (ASSETS / "snowrecon_us/orwa-assemblies-2/index.json").exists():
                check_pnw(json.loads((ASSETS / "snowrecon_us/orwa-assemblies-2/index.json").read_bytes())["rows"])
        if check_swmt(ASSETS / "snowrecon_us/swmt"):
            return 1
        from snowrecon_wyoming_map import check as check_wyoming
        check_wyoming(ASSETS / "snowrecon_us/wyoming")
        from snowrecon_landuse import inventory
        land = json.loads((Path(ROOT) / "data/snowrecon_landuse.json").read_bytes())["plots"]
        lots = inventory()
        if land.keys() != lots.keys():
            return fail("Japan land-use coverage")
        for pid, lot in lots.items():
            row = land[pid]
            if lot.geom_type == "Point":
                if row.get("reason") != "no_outline" or row.get("status") != "unknown":
                    return fail("missing point-only reason " + pid)
            elif not {"zones", "water_m2", "status"} <= row.keys() or "reason" in row:
                return fail("unmeasured Japan outline " + pid)
    parcels = json.loads(PARCELS.read_text(encoding="utf-8"))
    hb = [ft for ft in plots["features"] if ft["properties"]["deck"]=="hokkaido-batch"]
    if ASSETS.resolve()==(Path(ROOT)/"docs").resolve() and check_batch(hb):
        return 1
    plots["features"] = [ft for ft in plots["features"] if ft["properties"]["deck"]!="hokkaido-batch"]
    scan = [ft for ft in plots["features"] if ft["properties"]["deck"] == "resort-belt"]
    if scan and ASSETS.resolve() != (Path(ROOT) / "docs").resolve():
        return fail("scan outlines require the resort belt inventory")
    plots["features"] = [ft for ft in plots["features"] if ft["properties"]["deck"] != "resort-belt"]
    ids = {ft["properties"]["id"] for ft in plots["features"]}
    evidence = Path(ROOT) / "data/snowrecon_snowline.json"
    if evidence.exists() or (ASSETS / "snowrecon_snowline.json").exists():
        lines = json.loads(evidence.read_bytes())
        winners = json.loads((Path(ROOT) / "data/snowrecon_winners.json").read_bytes())
        # Some published legacy cards have no verified polygon.
        if set(lines["plots"]) != ids | {r["id"] for r in winners["plots"] if r["status"] == "live"}:
            return fail("snow-line IDs differ from published plots")
        for name, region in lines["regions"].items():
            crossing = region["floor_m"] is not None or region.get("mesh_cm_star") is not None
            if region["n"] != len(region["stations"]) or (crossing and
                    (region["n"] < 6 or region["r2"] < .4 or region["slope"] <= 0)):
                return fail(f"invalid snow-line fit for {name}")
        from snowrecon_snowline import mesh_code, verdict, plots as snow_plots, plot_results, operator_fit
        audit = json.loads((Path(ROOT) / "data/snowrecon_floor_check.json").read_bytes())["regions"]
        published = json.loads((ASSETS / "snowrecon_snowline.json").read_bytes())["rows"]
        original = plot_results(snow_plots(), lines["regions"], lambda pid, pt: lines["plots"][pid].get("route_m"))
        for name, fit in lines["regions"].items():
            op = fit["floor_v2"]
            if op != operator_fit(audit[name]) or (op["eligible"] and op["n_major"] < 6):
                return fail(f"invalid operator reference for {name}")
        for pid, row in lines["plots"].items():
            op = lines["regions"].get(row["region"], {}).get("floor_v2", {})
            if not (published[pid]["floor_verdict"] == row["verdict"] == original[pid]["verdict"]
                    and published[pid]["floor_verdict_v2"] == row["verdict_v2"]
                    and (op.get("eligible") or row["verdict_v2"] == row["verdict"])):
                return fail(f"invalid floor policy for {pid}")
        terrain = json.loads((Path(ROOT) / "data/snowrecon_terrain.json").read_bytes())
        for pid, row in lines["plots"].items():
            if row.get("basis") != "mesh":
                continue
            pt = terrain.get(pid, {}).get("base_pt")
            if (row["mesh_code"] != (mesh_code(*pt[::-1]) if pt else None)
                    or row["verdict"] != verdict(row["plot_mesh_cm"], row["mesh_cm_star"], row["mesh_se_cm"])):
                return fail(f"invalid mesh verdict for {pid}")
    for needed in ("RN-17", "FN-02", "MT-O08", "E01-04", "MP-01", "N44-02"):
        if needed not in ids:
            return fail(f"missing plot {needed}")

    if ASSETS.resolve() == (Path(ROOT) / "docs").resolve():
        from snowrecon_japan import (CACHE, LISTED, N03, TABLE, fingerprint, inventory,
                                      japan_lots, municipalities, screen_towns)
        from snowrecon_screen import allowed, checked_results, failed_gates
        from snowrecon_scan import corridor, REGIONS, search_area, boundaries
        from snowrecon_resorts import anchors
        belt = json.loads((Path(ROOT) / "data/snowrecon_resort_belt.json").read_bytes())
        from snowrecon_permits import outlines, projector, screen_lots
        from snowrecon_permit_rules import check_permits
        from shapely.ops import transform as project
        permits = check_permits(json.loads((Path(ROOT) / "data/snowrecon_permits.json").read_bytes()))
        lots = outlines()
        pool = json.loads((Path(ROOT) / "data/snowrecon_screen_pool.json").read_bytes())
        areas = {p["id"]: p["area_ha"] * 1.02 for p in pool["plots"]}
        if os.environ.get("SNOWRECON_SCREEN_LOTS"):
            lots.update(screen_lots())
        areas.update({pid: project(projector(g), g).area / 10000 for pid, g in lots.items()})
        for pid, row in permits.items():
            if pid not in areas or max(row["forestplan_ha"], row["farmland_ha"]) > areas[pid] + 1e-8:
                return fail("permit outline mismatch " + pid)
        print("ok", len(permits), "Japan permit profiles")
        markers = belt["plots"]
        if check_scan_outlines(markers, scan):
            return 1
        shapes = {ft["properties"]["id"]: shape(ft["geometry"]) for ft in scan}
        if (ids.intersection(markers) or set(markers) != {f"RB-{i+1:03d}" for i in range(len(markers))} or
                sum(v["published"] for mode in (belt, belt["parcel_first"]) for v in mode["funnel"].values()) != len(markers)):
            return fail("resort marker inventory")
        for pid, row in markers.items():
            if (type(row["marker"]) is not bool or row["base_clear"] is not True or
                    row["town"] in {name for _, name in LISTED} | {"岩内町"} or
                    not 0 <= row["resort_km"] <= 25 or row["drop"] < 150 or
                    row["road"]["distance_m"] > 2000 or
                    verdict(row["plot_mesh_cm"], row["mesh_cm_star"], row["mesh_se_cm"]) != "pass" or
                    mesh_code(*row["run"][-1][::-1]) != row["mesh_code"]):
                return fail("ineligible terrain marker " + pid)
        if N03.exists() and all((CACHE / "resorts" / f"{ref}.json").exists()
                                for ref in belt["anchors"].values()):
            extra = {"kiroro": ("way", belt["anchors"]["kiroro"])} if "kiroro" in belt["anchors"] else {}
            areas, excluded = search_area(REGIONS["resort_belt"], anchors(extra)[0], boundaries())
            if set(areas) != set(belt["funnel"]) or excluded != belt["excluded"]:
                return fail("resort belt municipality inventory")
            for pid, row in markers.items():
                geom = corridor(row["run"]) if row["marker"] else shapes[pid]
                if not areas[row["town"]].covers(geom):
                    return fail("resort corridor outside eligible area " + pid)
        elif fingerprint(markers) != "684d42f6ceb8aaf629801d1641d585b3c1ec3caab361311cc6211b4a81608e83":
            return fail("changed resort markers require pinned N03 and resort polygons")
        print("ok", len(markers) - len(scan), "resort belt markers,", len(scan), "cadastral outlines")
        pool, results = checked_results()
        promoted = {pid for pid, r in results.items() if r["promoted"]}
        screened = {f["properties"]["id"]: shape(f["geometry"]) for f in plots["features"]
                    if f["properties"]["deck"] == "hokkaido-screen"}
        if screened.keys() != promoted:
            return fail("screened outlines differ from promotions")
        if N03.exists():
            points = {r["id"]: (Point(r["lon"], r["lat"]), False) for r in pool["plots"]}
            points.update({pid: (g, False) for pid, g in screened.items()})
            if any(not allowed(town) for town, _ in screen_towns(points).values()):
                return fail("excluded or unresolved screen municipality")
        elif promoted:
            return fail("promoted outlines require N03")
        if promoted:
            from shards import read_json
            cards = {r["snowrecon_id"]: r for r in read_json(str(ASSETS / "listings.json"))
                     if r.get("deck") == "hokkaido-screen"}
            terrain_rows = json.loads((ASSETS / "snowrecon_terrain.json").read_bytes())
            routes = json.loads((ASSETS / "snowrecon_routes.json").read_bytes())
            for pid in promoted:
                card = cards[pid]
                facts = dict(terrain_rows[pid], base_clear=card["jp_bonus"]["base_clear"],
                             floor_verdict=lines["plots"][pid]["verdict"],
                             cat_ok=routes[pid]["cat"]["feasible"], osm_road_m=card["osm_road_m"])
                if failed_gates(facts) or not card["screen"] or card["screen_score"] != results[pid]["score"]:
                    return fail("unverified screen promotion")
        records = inventory(plots)
        honshu = {ft["properties"]["id"] for ft in plots["features"]
                  if ft["properties"]["deck"] == "honshu"}
        for name, expected in (("forest", records.keys() | honshu),
                               ("resorts", records.keys() | {"_sources"})):
            rows = json.loads((Path(ROOT)/f"data/snowrecon_{name}.json").read_bytes())
            if rows.keys() - {"_inputs"} != expected:
                return fail(f"{name} IDs differ from Japan outlines")
            if name == "forest":
                forest = rows
        evidence = {pid: (r["doyu_muni"], r["doyu_basis"])
                    for pid, r in forest.items() if "doyu_basis" in r}
        coverage = None
        copy = Path(ROOT) / "data/snowrecon_doyu_polygons.geojson"
        if copy.exists():
            from shapely.strtree import STRtree
            data = json.loads(copy.read_bytes())
            polygons = [shape(f["geometry"]) for f in data["features"] if f["geometry"] is not None]
            if not polygons or any(g.is_empty or not g.is_valid for g in polygons):
                return fail("empty or invalid 道有林 coverage")
            tree, shift = STRtree(polygons), data["shift"]
            coverage = (tree, polygons), shift
            for pid, geometry in {**records, **screened}.items():
                row = forest.get(pid, results.get(pid))
                if row.get("doyu_basis") == "polygon" and pid in forest and row["doyu_shift"] != shift:
                    return fail(f"{pid}: inconsistent 道有林 datum")
                if row.get("base_clear") is True or row.get("doyu_basis") == "municipality-absent":
                    lot = geometry if pid in screened else shape(geometry)
                    if len(tree.query(lot, predicate="intersects")):
                        return fail(f"{pid}: 道有林 intersects cleared or absent lot")
        elif any(basis == "polygon" for _, basis in evidence.values()):
            return fail("missing 道有林 polygons")
        listed_names = {name for _, name in LISTED}
        for pid, (label, basis) in evidence.items():
            row = forest[pid]
            reason = row.get("block_basis")
            if reason == "doyu" and (basis != "polygon" or not row["doyu_touch"]):
                return fail(f"{pid}: missing 道有林 evidence")
            if row["base_clear"] is False:
                if reason not in ("kokuyu", "hoan", "kokuyu+hoan", "doyu"):
                    return fail(f"{pid}: missing or invalid forest block basis")
            elif "block_basis" in row:
                return fail(f"{pid}: unexpected forest block basis")
            for kind in ("kokuyu", "hoan"):
                if row[kind + "_pct"] > 0 and kind not in (reason or ""):
                    return fail(f"{pid}: {kind} overlap must block clearance")
            if row["base_clear"] is True and basis not in ("polygon", "municipality-absent", OUTSIDE_BASIS):
                return fail(f"{pid}: unsupported forest clearance")
            if basis == OUTSIDE_BASIS:
                if label not in listed_names or not N03.exists():
                    return fail(f"{pid}: outside A13 requires listed N03 municipality")
                from snowrecon_forest import exact_deck_lot
                lot = shape(records[pid]).buffer(0)
                check_outside([lot])
                if not exact_deck_lot(lot, (None, label)):
                    return fail(f"{pid}: A13 requires exact MOJ 2026 lots")
            if basis == "municipality-absent" and (not label or " / " in label or label in listed_names):
                return fail(f"{pid}: invalid municipal absence")
        # Offline CI can replay only the exact overlay checked with the pinned N03.
        municipal = {pid: (label, "unverified" if basis == "polygon" else basis)
                     for pid, (label, basis) in evidence.items()}
        proof = fingerprint([records, TABLE, municipal])
        if N03.exists():
            towns = screen_towns(japan_lots(), {"DOP": coverage})
            if towns.keys() != evidence.keys():
                return fail("Hokkaido evidence IDs differ from N03 inventory")
            for pid, (town, label) in towns.items():
                name, basis = evidence[pid]
                absent = town is not None and town not in LISTED
                if basis == OUTSIDE_BASIS and town not in LISTED:
                    return fail(f"{pid}: ambiguous A13 municipality")
                if name != label or (basis != "polygon" and (basis == "municipality-absent") != absent):
                    return fail(f"{pid}: N03 municipality mismatch")
        elif proof != "633c01cadb22e5651ddbe5f3f4520db4bf7b24ca0bac382b712a7f949dad3d90":
            return fail(f"changed municipality evidence requires {N03}")
        # Offline proof for this exact inventory. Changed rings require a fresh N03 overlay.
        verified = "8f01294627f7d874ec187c0e9f14e366fc81c93b403e9686574d93665be9cba1"
        if (CACHE/"n03.zip").exists() or fingerprint(records) != verified:
            if not (CACHE/"n03.zip").exists():
                return fail("changed Japan outlines require N03-20250101_01_GML.zip as A13_DIR/n03.zip")
            municipalities(japan_lots())

    if (ASSETS / "snowrecon_terrain.geojson").exists():
        return fail("obsolete terrain monolith")
    metrics = json.loads((ASSETS / "snowrecon_terrain.json").read_bytes())
    terrain = []
    for file in terrain_files(ASSETS, ids):
        features = read_terrain(file)["features"]
        if not features or any(ft["properties"]["id"] != file.stem for ft in features):
            return fail(f"terrain ID mismatch for {file.stem}")
        terrain.extend(features)
    clips, lots = {}, {}
    for ft in plots["features"]:
        raw = shape(ft["geometry"])
        pid = ft["properties"]["id"]
        if pid.startswith("HON-"):
            if (not raw.is_valid or raw.is_empty or raw.geom_type not in ("Polygon", "MultiPolygon")
                    or raw.bounds[3] > 41.4 or ft["properties"]["deck"] != "honshu"):
                return fail(f"invalid Honshu outline {pid}")
            lines = json.loads((ASSETS / f"snowrecon_lifts/{pid}.geojson").read_bytes())["features"]
            if len(lines) != 1 or lines[0]["properties"] != {"id": pid}:
                return fail(f"missing lift footprint {pid}")
            lift = shape(lines[0]["geometry"])
            if (not lift.is_valid or lift.geom_type != "MultiLineString"
                    or lift.bounds[3] > 41.4 or not raw.intersects(lift)):
                return fail(f"disjoint Honshu outline {pid}")
            nearby = json.loads((ASSETS / f"snowrecon_neighbors/{pid}.geojson").read_bytes())
            # Only these AMX 2024 plots have empty neighbour files. Other gaps are regressions.
            empty = {4, 6, 7, 8, 12, 13, 17, 21, 23, 25, 28, 30, 35, 36}
            if (not nearby["features"]) != (int(pid[4:]) in empty):
                return fail(f"neighbor coverage changed for {pid}")
            for edge in nearby["features"]:
                g = shape(edge["geometry"])
                if not g.is_valid or g.geom_type != "MultiLineString" or g.bounds[3] > 41.4:
                    return fail(f"invalid neighbors {pid}")
        poly = raw.buffer(0)
        row = metrics.get(pid)
        if not row or not all(type(row.get(k)) is int for k in ("base_m", "top_m", "relief_m")):
            return fail(f"missing terrain elevations for {pid}")
        span = row["top_m"] - row["base_m"]
        if span < 0 or abs(span - row["relief_m"]) > 1:
            return fail(f"inconsistent terrain relief for {pid}")
        pt = row.get("base_pt")
        if not isinstance(pt, list) or len(pt) != 2 or not poly.contains(Point(pt)):
            return fail(f"invalid terrain base point for {pid}")
        lots[ft["properties"]["id"]] = poly.buffer(0.000001)
        # Local equirectangular metres, matching the plot's latitude.
        sx = 111320 * math.cos(math.radians(poly.centroid.y))
        clips[ft["properties"]["id"]] = (sx, scale(poly, sx, 111320, origin=(0, 0)).buffer(1300))
    for ft in terrain:
        pid = ft["properties"]["id"]
        if pid not in ids:
            return fail(f"unknown terrain plot {pid}")
        sx, clip = clips[pid]
        geom = shape(ft["geometry"])
        if (geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty
                or not geom.is_valid or not clip.covers(scale(geom, sx, 111320, origin=(0, 0)))):
            return fail(f"invalid terrain or outside 1.3 km clip for {pid}")

    for ft in parcels["features"]:
        label = str((ft.get("properties") or {}).get("label") or "")
        if any(s in label for s in ("Eagles Roost", "Bourne Ridge", " Rd,", " Ln,")):
            return fail(f"address-like parcel label: {label}")

    if check_tbars(plots["features"]):
        return 1
    routes = read_routes(ASSETS)
    if set(routes) != ids:
        return fail("route IDs differ from plotted IDs")
    if check_roads(routes, lots):
        return 1
    for pid, row in routes.items():
        for route in (row["cat"], row["tracked"]):
            if route and route["feasible"] and not lots[pid].covers(Point(route["path"][-1])):
                return fail(f"route ends outside {pid}")
    print("ok", len(ids), "plots", len(parcels["features"]), "parcels")
    return 0


def check_resume():
    from shapely import union_all
    import snowrecon_g02_22_resume as resume
    sites = json.loads(resume.REPORT.read_bytes())["sites"]
    if resume.packet(sites).encode() != resume.PACKET.read_bytes():
        raise ValueError("Run 93 parcel packet mismatch")
    for site in sites:
        base = shape(site["map"]["base"])
        parts = [shape(p["geometry"]) for p in site["map"]["parcels"]]
        if (not parts or any(not g.is_valid or g.area <= 0 for g in parts)
                or not base.equals(union_all(parts)) or resume.c.digest(base) != site["fingerprint"]):
            raise ValueError("Run 93 lot geometry mismatch")
    print("Checked Run 93 outlines and packet", len(sites))


def main():
    check_resume()
    from snowrecon_mountain_checks import check_polygons
    check_polygons(ASSETS, check_inholdings)
    from snowrecon_capacity_frontier import check as check_capacity
    check_capacity()
    from snowrecon_decision_deck import generate
    generate(check=True)
    from snowrecon_opportunity import check_products
    check_products()
    import snowrecon_floor_currency as currency
    currency.build(check=True)
    import snowrecon_g02_22_search as current
    current.check_packets()
    import snowrecon_current_cards as current_cards
    report = current.inputs.cached_payload(current.inputs.CURRENT_SEARCH)
    from snowrecon_hb_discretion import hokkaido
    evidence = current.inputs.cached_payload(current.inputs.CURRENT_CARDS)
    if evidence["discretion"] != hokkaido(report):
        raise ValueError("stale Hokkaido discretion review")
    current_cards.validate(report, evidence["cards"])
    current.validate(report)
    print("Checked G02-22 search, preview gates and hand-off holds")
    import snowrecon_tbar_decision as lift
    lift.validate(lift.inputs.cached_payload(lift.inputs.TBAR_DECISION))
    import snowrecon_preview_search as search
    search.validate(search.inputs.cached_payload(search.inputs.PREVIEW_SEARCH))
    print("Checked preview search gates, budgets and eight scenarios")
    import snowrecon_iwate_shinrinbo as iwate
    iwate.validate()
    print("Checked Iwate coverage holds and Morioka-area map geometry")
    bundle = PLOTS.exists() or PARCELS.exists() or (ASSETS / "snowrecon_neighbors").exists()
    if bundle or "SNOWRECON_ASSET_DIR" in os.environ:
        if not (PLOTS.is_file() and PARCELS.is_file()):
            return fail("incomplete SnowRecon bundle")
        if check_bundle():
            return 1
    else:
        from snowrecon_polygons import scan_mt_parcels
        scan_mt_parcels(os.path.join(ROOT, "docs", "mt_parcels.geojson"), [])
        print("ok Montana source, no map bundle deployed")

    # Exercise the missing-input path only in a disposable tree. In particular,
    # developer scan paths must never turn this negative check into a real build.
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("scripts", "data", "docs"):
            os.mkdir(os.path.join(tmp, folder))
        for path in (SCRIPT, os.path.join(ROOT, "scripts", "shards.py"),
                     os.path.join(ROOT, "data", "snowrecon_outlines.geojson")):
            shutil.copy(path, os.path.join(tmp, os.path.relpath(path, ROOT)))
        for path in (PLOTS, PARCELS):
            if path.exists():
                shutil.copy(path, Path(tmp) / "docs")
        env = {k: v for k, v in os.environ.items()
               if not (k.startswith("SNOWRECON_") and k.endswith("_GEOJSON"))}
        proc = subprocess.run(
            [sys.executable, os.path.join(tmp, "scripts", "snowrecon_polygons.py")],
            cwd=tmp, env=env, capture_output=True, text=True,
        )
        if proc.returncode == 0 or "candidate scans not provided" not in proc.stderr:
            return fail("expected missing candidate scans")
        for path in (PLOTS, PARCELS):
            copy = Path(tmp) / "docs" / path.name
            if path.exists() != copy.exists() or (copy.exists() and path.read_bytes() != copy.read_bytes()):
                return fail("failed generation changed " + path.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
