"""Run 105. Replay the complement of Run 104 with a fixed native cache."""

import argparse
from collections import Counter
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from functools import lru_cache
import shutil
import socket
import subprocess
from unittest.mock import patch

import numpy as np
import shapely as sh

import snowrecon_fringe_g02_22 as fringe
from snowrecon_fringe_g02_22 import b, bst, c, inputs, resorts, require
from snowrecon_niseko_g02_22 import gaps

COMMIT = "71cd38ba9ed4ea65414d2f00fc9964e88db79117"
REPORT = "docs/snowrecon_view_first.json"
PIN = "33edda5a0897585dfd8ba6c19a044a6982d9e78340bc9edc4879034a49a843c1"
BUILDER = "scripts/snowrecon_view_first.py"
SOURCES = "scripts/snowrecon_view_first_sources.json"
GROUPS = ("view-blocked", "relief-band")
LIMIT = 2**30
SLOTS = 120


def pinned(path, sha):
    # Only local git objects. Never resolve a missing commit over the network.
    file = inputs.ROOT / path
    raw = file.read_bytes() if file.exists() else b""
    if hashlib.sha256(raw).hexdigest() != sha:
        raw = subprocess.check_output(
            ["git", "--no-lazy-fetch", "show", COMMIT + ":" + path], cwd=inputs.ROOT
        )
    require(hashlib.sha256(raw).hexdigest() == sha, "Run 104 drift: " + path)
    return raw


def reference(folder):
    report = json.loads(pinned(REPORT, PIN))
    for path in (BUILDER, SOURCES):
        (folder / Path(path).name).write_bytes(pinned(path, report["_inputs"][path]))
    spec = importlib.util.spec_from_file_location("view_first_104", folder / Path(BUILDER).name)
    v = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v)
    v.SOURCES = folder / Path(SOURCES).name
    v.LIMIT = LIMIT
    return v, report


def widened(rows, indices, public, pistes):
    """Same whole-lot clustering as components.inventory. Only admission to the queue changes."""
    lots = [r[0] for r in rows]
    clear, ski = bst.roles(lots, *indices[:2], public)

    def eligible(i):
        return not b.ski_overlap(lots[i], pistes) and b.status(lots[i], indices) in ("none", "notice")

    clear = [i for i in clear if eligible(i)]
    ski = [i for i in ski if eligible(i)]
    geoms = [lots[i] for i in clear]
    clusters = c.groups(clear, b.graph(geoms, indices[-1]))
    areas = (
        dict(zip(clear, sh.area(b.core.to_metres(np.array(geoms), b.core.local_crs(lots[0])))))
        if clear
        else {}
    )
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
        relief, source = c.coarse(g)
        if relief is None:
            stats["missing"] += 1
        elif relief >= 130:
            stats["relief"] += 1
            keep.append((relief, group, g, area, source))
    return stats, sorted(keep, key=lambda item: (-item[0], item[1])), ski


def priority(row):
    return (
        GROUPS.index(row["group"]),
        -row["margin_cm"],
        min(row["km"].values()),
        -row["relief"],
        row["fingerprint"],
    )


def inventory(v, prior, terrain):
    native = prior["native"]
    require(len(native) == sum(prior["inventory"].values()), "native census")
    for key, sha in native.items():
        require(v.digest(v.native_path(key)) == sha, "changed tile " + key)
    old = {r["fingerprint"]: r for r in prior["rows"]}
    require(len(old) == len(prior["rows"]), "duplicate source")
    by_lots = {tuple(sorted(r["lots"])): r for r in prior["rows"]}
    seen = set()
    queue = []
    for name, stats, pool, depths, idx, pistes, parts in v.component_pool(v.TOWNS, terrain):
        ref = prior["towns"][name]
        require(
            stats["verified"]
            and all(
                stats[k] == ref[k]
                for k in (
                    "archive",
                    "sha256",
                    "registry",
                    "cells",
                    "lots",
                    "clearable",
                    "components",
                    "area",
                )
            ),
            "town drift " + name,
        )
        for geom, row in pool:
            fp = row["fingerprint"]
            require(fp not in seen, "duplicate component")
            base = [parts[k] for k in row["lots"]]
            if row["relief"] >= 150:
                source = by_lots.get(tuple(sorted(row["lots"])))
                if source is None:
                    # Run 104 is authoritative for A. Match a survey rectangle only
                    # if the complete town, bounds, lot count and coarse evidence
                    # agree. Never substitute a different parcel list for a gate.
                    (source,) = [
                        r
                        for r in old.values()
                        if r["town"] == name
                        and r["bounds"] == list(geom.bounds)
                        and len(r["lots"]) == len(row["lots"])
                    ]
                    require(row["ha"] == source["ha"], "area drift")
                    changed = sorted(set(row["lots"]) - set(source["lots"]))
                    print(
                        "Rebuilt lot differences",
                        name,
                        len(changed),
                        fp,
                        row["ha"],
                        source["ha"],
                        flush=True,
                    )
                    row["lot_delta"] = dict(
                        rebuilt=changed, original=sorted(set(source["lots"]) - set(row["lots"]))
                    )
                    row["lots"] = source["lots"]
                require(
                    source["town"] == name
                    and row["codes"] == source["codes"]
                    and row["relief"] == source["relief"]
                    and list(geom.bounds) == source["bounds"],
                    ("component drift", fp, row["relief"], source["relief"]),
                )
                if fp != source["fingerprint"]:
                    row["union_digest"] = fp
                    row["rebuilt_ha"] = row["ha"]
                row.update(fingerprint=source["fingerprint"], ha=source["ha"])
                seen.add(source["fingerprint"])
                if source["clear"]:
                    continue
                group = GROUPS[0]
            else:
                require(fp not in old and 130 <= row["relief"] < 150, "band drift")
                seen.add(fp)
                group = GROUPS[1]
            cell = max(row["codes"], key=lambda k: (depths[k], k))
            center = geom.centroid
            km = {
                k: b.core.hav_km((center.y, center.x), lift["point"][::-1])
                for k, lift in prior["lifts"].items()
            }
            keys = v.keys(geom)
            missing = [k for k in keys if k not in native]
            row.update(
                group=group,
                town=name,
                keys=keys,
                missing=missing,
                snow_cell=cell,
                margin_cm=depths[cell],
                km=km,
                gate="dem1a_pending" if missing else "limit",
            )
            row["bounds_xy"] = list(geom.bounds)
            require(missing or "lot_delta" not in row, "different lots on complete footprint")
            if not missing:
                row["outline"] = sh.geometry.mapping(geom.simplify(0.000015))
            queue.append((row, geom, base))
    require(old.keys() <= seen, "Run 104 census incomplete")
    return sorted(queue, key=lambda item: priority(item[0])), idx, pistes


def pixels(geom, keys, loader):
    """Native centre census without allocating an entire town-wide rectangle."""
    sh.prepare(geom)
    offset = (np.arange(256) + 0.5) / 256
    known = total = 0
    for key in keys:
        z, x, y = map(int, key.split("/"))
        lon = (x + offset) * 360 / 2**z - 180
        lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + offset) / 2**z))))
        inside = sh.contains_xy(geom, lon[None, :], lat[:, None])
        if inside.any():
            total += int(inside.sum())
            tile = loader(x, y, z)
            if tile is not None:
                known += int(np.isfinite(tile[inside]).sum())
    require(total > 0, "no interior pixels")
    return dict(known=known, total=total, ratio=known / total)


def observers(geom, loader):
    """10 m UTM lattice. Use the native pixel at each centre, never fill voids."""
    crs = b.core.local_crs(geom)
    local = b.core.to_metres(geom, crs)
    w, s, e, n = local.bounds
    xs = np.arange(np.floor(w / 10) * 10 + 5, e, 10)
    ys = np.arange(np.floor(s / 10) * 10 + 5, n, 10)
    sh.prepare(local)
    j, i = np.where(sh.contains_xy(local, xs[None, :], ys[:, None]))
    lon, lat = b.core.transformer(crs, 4326)(xs[i], ys[j])
    points = []
    for x, y in zip(lon, lat):
        h = b.core.elev_at(x, y, zoom=17, loader=lambda z, a, b: loader(a, b, z))
        if h is not None:
            points.append((float(x), float(y), h))
    return points, len(i)


def viewpoints(geom, loader, terrain, targets):
    points, total = observers(geom, loader)

    # A single five-target fan can exceed either source loader's LRU.
    @lru_cache(1024)
    def tile(z, i, j):
        return loader(i, j, z) if z == 17 else terrain.tile(z, i, j)

    def sample(x, y):
        val = b.core.elev_at(x, y, zoom=17, loader=tile)
        return val if val is not None else b.core.elev_at(x, y, zoom=15, loader=tile)

    result = views_from(points, targets, sample)
    tile.cache_clear()
    return dict(result, lattice=total, void=total - len(points))


class Blocked(Exception):
    """The ray already intersects terrain or its safety margin."""


def views_from(points, targets, sample):
    # An observed obstruction suffices to rule out clearance. For survivors
    # evaluate the complete #131 profile. Never treat missing data as clear.
    minimum = inputs.MIN_VIEW_CLEARANCE_M
    best = None
    counts = Counter()
    hit = unknown = 0
    for point in points:
        clear = []
        gap = False
        for name, target in targets.items():
            _, _, length = resorts.GEOD.inv(*point[:2], *target[:2])
            eye = point[2] + 1.7
            distance = 0

            def profile(x, y):
                nonlocal distance
                distance += 30
                z = sample(x, y)
                # Before curvature this is an upper bound for #131 clearance.
                if z is not None and eye + (target[2] - eye) * distance / length - z < minimum:
                    raise Blocked
                return z

            try:
                margin = resorts.clearance(point, target, profile)
            except Blocked:
                continue
            if margin is None:
                gap = True
            elif margin >= minimum:
                clear.append(name)
        counts.update(clear)
        hit += bool(clear)
        unknown += bool(gap and not clear)
        key = (len(clear), "yotei" in clear, point[2])
        if best is None or key > best[0]:
            best = key, point, sorted(clear)
    out = dict(
        samples=len(points),
        visible=hit,
        unknown=unknown,
        share=hit / len(points) if points else None,
        counts=dict(counts),
    )
    if best:
        _, point, clear = best
        margins = {k: resorts.clearance(point, t, sample) for k, t in targets.items()}
        require(
            clear == sorted(k for k, m in margins.items() if m is not None and m >= minimum),
            "ray mismatch",
        )
        out.update(point=point, clear=clear, margins=margins)
    return out


def backup(row, geom, cap):
    """Use Run 96's diagnostic-only gap report, never a gate waiver."""
    require(row["missing"] and row["gate"] == "dem1a_pending", "bounds require pending tiles")
    keys = c.study_keys(geom)
    if not cap.reserve(keys & cap.keys_available):
        return dict(verdict="limit")
    # Run 105 components contain only the base. Pin its surface for the
    # same gap diagnostic as Run 96, then release the raster before replay.
    ratio, _, sha = b.lidar.surface(geom, tile_keys=keys)[2:5]
    record = dict(town=row["town"], stage="component", dem1a_sha256=sha)
    result = gaps(geom, record, component=True)["bounds"]
    if "terrain" in result:
        # The pinned incomplete cohort has no certified return mode.
        require(result["terrain"] in ("indeterminate", "certified fail"), "review new bounds evidence")
        result["mode"] = None
    return dict(result, ratio=ratio, sha=sha)


def rank_key(site):
    view = site["view"]
    return (
        len(site["needs"]),
        -len(view["clear"]),
        "yotei" not in view["clear"],
        not site["snow_robust"],
        min(site["km"].values()),
        site["cat_km_per_100m"],
        site["road_m"],
        site["steep"],
        site["fingerprint"],
    )


def evaluate(v, prior, terrain, queue, idx, pistes):
    verified = prior["native"]
    targets = {k: r["point"] for k, r in prior["targets"].items()}
    roads, pins = v.road_index(idx[4])
    require(pins == prior["roads"], "road manifest drift")
    with patch.object(fringe, "claimed", v.claimed):
        runner = fringe.Search(prior["towns"], {})
    cap = runner.budget = v.LocalBudget(verified)
    cap.components = SLOTS
    cap.keys_available = {tuple(map(int, k.split("/")[1:])) for k in verified}
    strict = v.offline_loader(verified)

    def partial(x, y, z):
        require(z == 17, "native zoom")
        return strict(x, y, z) if (x, y) in cap.keys_available else None

    diagnostics = []
    for row, g, base in queue:
        v.space()
        if row["missing"]:
            row["coverage"] = pixels(g, row["keys"], partial)
            if row["coverage"]["ratio"] >= b.lidar.MIN_COVERAGE:
                require("lot_delta" not in row, "unresolved lots on bounds footprint")
                diagnostics.append((row, g))
            continue
        before = len(runner.sites)
        with patch.object(b.lidar, "load", strict), patch.object(
            b.scan, "gsi_road_index", lambda *a, **kw: roads[1]
        ):
            v.measure(row, base, idx, pistes, runner)
        row["view"] = viewpoints(g, partial, terrain, targets)
        for site in runner.sites[before:]:
            footprint = sh.geometry.shape(site["map"]["base"])
            site["view"] = viewpoints(footprint, partial, terrain, targets)
        print("Measured", row["town"], row["fingerprint"][:12], row["gate"], row["view"], flush=True)
    for row, g in diagnostics:
        v.space()
        with patch.object(b.lidar, "load", partial):
            row["bounds"] = backup(row, g, cap)
        if row["coverage"]["ratio"] == 1:
            row["view"] = viewpoints(g, partial, terrain, targets)
        print("Bounds", row["town"], row["fingerprint"][:12], row["bounds"], flush=True)
    return sorted(runner.sites, key=rank_key), cap.used


def summary(rows):
    return dict(
        total=len(rows),
        complete=sum(not r["missing"] for r in rows),
        missing_keys=len({k for r in rows for k in r["missing"]}),
        gates=dict(Counter(r["gate"] for r in rows)),
    )


def packet(sites):
    import csv, io

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        "id town 所在 地番 area_m2 map_link needs lane G02-12_cm G02-22_cm best_view_targets".split()
    )
    for site in sites:
        for p in site["map"]["parcels"]:
            writer.writerow(
                [
                    site["id"],
                    site["town"],
                    p["所在"],
                    p["地番"],
                    p["area_m2"],
                    site["map_link"],
                    "+".join(site["needs"]),
                    site["lane"],
                    site["snow"]["G02-12"]["cm"],
                    site["snow"]["G02-22"]["cm"],
                    "+".join(site["view"]["clear"]),
                ]
            )
    return out.getvalue()


@contextmanager
def guarded(v):
    with v.guard(), patch.object(
        socket.socket, "connect_ex", side_effect=ValueError("network denied")
    ), patch.object(socket.socket, "sendto", side_effect=ValueError("network denied")), patch.object(
        os, "system", side_effect=ValueError("no commands")
    ):
        yield


def run(folder):
    v, prior = reference(folder)
    v.space()
    terrain = v.Terrain(folder)
    with guarded(v), patch.object(resorts, "tile", terrain.tile), patch.object(
        b.scan, "mosaic", terrain.stitch
    ), patch.object(c, "inventory", widened):
        # The earlier scratch was disposable. Recover only its pinned coarse tiles.
        def warm(item):
            key, sha = item
            if key.startswith("15-") and sha != "missing":
                terrain.tile(*map(int, key[:-4].split("-")))
                require(terrain.pins[key] == sha, "z15 drift " + key)

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(warm, prior["coarse"].items()))
        queue, idx, pistes = inventory(v, prior, terrain)
        rows = [r for r, g, base in queue]
        print("Inventory", Counter((r["group"], bool(r["missing"])) for r in rows), flush=True)
        for i, r in enumerate(rows, 1):
            r["order"] = i
        sites, slots = evaluate(v, prior, terrain, queue, idx, pistes)
        require(not sites, "Integrate audited finds with Plot Swipe before publishing")
        towns = {}
        for town, stats in prior["towns"].items():
            groups = {
                k: summary([r for r in rows if r["town"] == town and r["group"] == k]) for k in GROUPS
            }
            screened = stats.get("relief", 0) - stats["shared"]
            require(screened - stats["clear"] == groups[GROUPS[0]]["total"], "complement")
            towns[town] = dict(
                groups,
                screened=screened,
                clear=stats["clear"],
                sha256=stats["sha256"],
                registry=stats["registry"],
            )
        terrain.account()
        require(
            all(prior["coarse"].get(k, h) == h for k, h in terrain.pins.items()), "coarse source drift"
        )
        return dict(
            source=dict(commit=COMMIT, path=REPORT, sha256=PIN),
            inventory=prior["inventory"],
            native=sorted(prior["native"]),
            targets=prior["targets"],
            towns=towns,
            rows=rows,
            sites=sites,
            slots=slots,
            coarse=terrain.pins,
            peak_bytes=terrain.peak,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", required=True, choices=[",".join(GROUPS)])
    parser.parse_args()
    folder = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr105"))
    require(shutil.disk_usage("/").free >= 2**31, "under 2 GiB free")
    folder.mkdir(mode=0o700)
    try:
        data = run(folder)
    finally:
        shutil.rmtree(folder)
    (inputs.ROOT / inputs.CACHE_COMPLETE_PACKET).write_text(packet(data["sites"]))
    product = inputs.CACHE_COMPLETE
    (inputs.ROOT / product).write_text(fringe.encode(inputs.stamped(product, data)))
    print(
        "Run 105",
        summary(data["rows"]),
        len(data["sites"]),
        "finds",
        data["slots"],
        "slots",
        data["peak_bytes"],
        "scratch bytes",
    )


if __name__ == "__main__":
    main()
