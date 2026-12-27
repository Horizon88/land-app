"""Replay Run 61/62 candidate unions before applying optional return and floor gates."""
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import shapely as sh

import snowrecon_batch as batch
import snowrecon_tohoku as tohoku
from snowrecon_batch import core, scan

KAMIKAWA = ("美瑛町", "上富良野町", "富良野市", "中富良野町")


def expand(seed, pool, strips):
    """Use the same strict whole-lot inventory and mapped gaps as the seed."""
    g = sh.union_all([r[0] for r in seed])
    crs = core.local_crs(g)
    metric = core.to_metres(g, crs)
    inventory = [r for r in pool if r[2] and r[2] == seed[0][2]]
    tree = sh.STRtree([r[0] for r in inventory])
    rows = list(seed)
    known = {r[0].wkb for r in rows}
    frontier = [g]
    for _ in range(3):
        hits = sorted(set(tree.query(frontier, predicate="dwithin", distance=.0005)[1]))
        frontier = []
        for i in hits:
            lot = inventory[i][0]
            if lot.wkb not in known and core.to_metres(lot, crs).area <= metric.area / 2:
                known.add(lot.wkb)
                rows.append(inventory[i])
                frontier.append(lot)
        if not frontier:
            break
    lots = [r[0] for r in rows]
    links = defaultdict(set)
    for i, j in batch.graph(lots, strips):
        links[i].add(j)
        links[j].add(i)

    def span(union):
        poly = core.from_metres(union, crs)
        samples = batch.terrain.elevation_grid(poly, stitch=scan.mosaic)
        if samples is None:
            return 0
        _, masks = batch.terrain.diagnose(*samples[:4])
        z = samples[0][masks["return"]]
        return float(np.ptp(z)) if len(z) else 0

    ids, best = batch.grow_return(range(len(seed)), core.to_metres(lots, crs), links, span)
    return [rows[i] for i in ids], best


def key(name, g, p):
    return name, batch.climate.mesh_code(*p["run"][0][::-1]), p["drop"], round(core.to_metres(g, core.local_crs(g)).area / 10000, 4)


def evaluate(name, g, p, lots, blocked, idx, pool, args, audit):
    preview = bool(args.floor)
    hon = name in tohoku.TOWNS.values()
    region = "Kamikawa" if preview else "Tohoku" if hon else None
    natural = p["terrain"]["return_15_25_m"]
    if natural == 150:
        natural = batch.measured_return(g)
    track = {}
    if natural < 150 and (preview or args.graded_return):
        track = batch.graded_return(g)
        audit.update({k: v for k, v in track.items() if k != "return_track"})
    variants = []
    if natural < 150 and args.grow_return:
        expanded, span = expand(lots, pool, idx[-1])
        audit["best_m"] = round(span, 4)
        if span >= 150 and len(expanded) > len(lots):
            union = sh.union_all([r[0] for r in expanded])
            sampled = scan.island_terrain(union)
            if sampled and batch.measured_return(union) >= 150:
                variants.append((union, sampled, expanded, {}))
    if natural >= 150 or track.get("return_graded_m", 0) >= 150:
        variants.append((g, p, lots, track))
    audit["status"] = "snow" if hon and tohoku.snow(p["run"][-1])["floor_v1"] != "pass" else "return"
    for poly, sample, parcels, route in variants:
        failed, row = batch.screen(
            name, poly, sample, parcels, blocked, idx, region=region,
            permit_profile=(lambda lot: tohoku.permit(lot, "05")) if hon else None,
            track=route, version="v2" if preview else None)
        if failed:
            audit["status"] = failed[0]
            continue
        grown = len(parcels) > len(lots)
        row.update(route, return_mode="graded" if route else "natural", grown=grown,
                   lane="kamikawa-v2" if preview else "natural-grown" if grown else "graded",
                   seed_count=len(lots), seed_mesh=batch.climate.mesh_code(*p["run"][0][::-1]))
        for v in (("v1", "v2") if region else ("v1",)):
            row["floor_" + v] = batch.floor(name, sample["run"][-1], region=region, version=v)
        if hon:
            row.update(region="Honshu", prefecture=tohoku.PREFS["05"], pref_forest=tohoku.VERIFY,
                       base_clear=False, district=tohoku.PREFS["05"], area_crs=core.local_crs(poly),
                       forest_office_m=None)
        audit["status"] = "duplicate"
        return row


def review_upgrades(data, additions, preview):
    """Screen the deduplicated finalists, including both floor lanes and Honshu."""
    # Replays replace only this lane's exclusions. Never recycle an HB ID.
    data["near_misses"] = [
        r for r in data["near_misses"]
        if "lane" not in r or (r["lane"] == "kamikawa-v2") != preview
    ]
    audits = {a["status"]: a for a in data.get("return_audit", [])}
    for pid, row in list(additions.items()):
        g = sh.geometry.shape(row["geometry"])
        reason = batch.lidar_upgrade(row, g)
        audit = audits.get(pid)
        if reason:
            fields = ("lane", "return_mode", "lidar_grids", "floor_v1", "floor_v2", "return_graded_m",
                      "return_track_km", "return_switchbacks", "return_max_deg", "lidar_min_deg",
                      "lidar_max_deg", "lidar_track_m", "park_zone", "special_zone_m")
            data["near_misses"].append(batch.miss(
                row, reason, reserved_id=pid, **{k: row[k] for k in fields if k in row}))
            del additions[pid]
            if audit is not None:
                audit.update(status=reason, reserved_id=pid)
        elif audit is not None and row["return_mode"] == "graded":
            for field in ("return_graded_m", "return_track_km", "return_switchbacks", "return_max_deg"):
                audit[field] = row[field]
        print(pid, reason or "DEM1A pass", row["lidar_grids"], flush=True)


def upgrade(data, args):
    preview = bool(args.floor)
    if preview and (args.region != "hokkaido" or not args.towns or args.upgrade_near_misses
                    or set(args.towns.split(",")) != set(KAMIKAWA)):
        raise ValueError("v2-preview requires the four Kamikawa towns")
    # Keep the original attempts as an immutable denominator. Run 63 has
    # separate registry-only attempts and reserved, withdrawn IDs.
    misses = {(r["municipality"], r["mesh"], r["vertical_m"], r["area_ha"]): r
              for r in data["near_misses"] if r["failed"] == "return"
              and r["municipality"] not in batch.VERIFY_TOWNS}
    names = set(KAMIKAWA) if preview else {k[0] for k in misses}
    # Reproduce the historical Run 64 open-only preview. BST uses all target kinds.
    kinds = ("open",) if preview else batch.KINDS
    ws = [w for w in batch.windows(batch.TARGET, kinds, preview=KAMIKAWA if preview else None)
          if w[0] in names]
    hokkaido = len(ws)
    if not preview:
        ws.extend(w for w in tohoku.targets()[0] if w[0] in names)
    data["plots"] = {pid:r for pid,r in data["plots"].items()
                     if "lane" not in r or (r["lane"] == "kamikawa-v2") != preview}
    source = dict(funnel={}, plots={}, near_misses=[])
    audits, accepted, regional = {}, [], {}
    with ProcessPoolExecutor(4) as executor:
        tasks = [executor.submit(batch.load_window, w) for w in ws]
        mask = sh.union_all([w[2].envelope.buffer(.05) for w in ws[:hokkaido]])
        sh.prepare(mask)
        indices = batch.layers(mask)
        for n, (w, task) in enumerate(zip(ws, tasks)):
            name = w[0]
            rows = task.result()
            idx = indices
            if n >= hokkaido:
                mask = sh.box(*sh.total_bounds([r[0] for r in rows]))
                context = tohoku.osm("05", mask.buffer(.03))
                idx = tohoku.indices("05", mask.buffer(.001), context)
                regional[tohoku.PREFS["05"]] = context[1:3]
            pool, seen = [], set()
            stats = source["funnel"][name] = Counter()
            for backup in (False, True):
                for g, p, lots, blocked in batch.candidates(
                    *w, idx, Counter(), rows, backup, leads=("HON-003", "HON-027") if n >= hokkaido else (),
                    include_short_returns=True, eligible=None if backup else pool):
                    identity = key(name, g, p)
                    if not preview and identity not in misses:
                        continue
                    outline = sh.normalize(g).wkb
                    if outline in seen:
                        continue
                    seen.add(outline)
                    if not preview and identity in audits:
                        raise ValueError("ambiguous source attempt")
                    audit = audits[identity] = {}
                    row = evaluate(name, g, p, lots, blocked, idx, pool, args, audit)
                    if row:
                        accepted.append((row, audit))
                        if n < hokkaido:
                            source["plots"][len(source["plots"])] = row
                            stats["passed"] += 1
            print(name, "cells", len(w[1]), "attempts", len(seen), "passes", stats["passed"], flush=True)
            if preview:
                data["funnel"][name] = dict(cells=len(w[1]), parcels=len(rows), attempts=len(seen))
    if not preview and misses.keys() != audits.keys():
        raise ValueError(f"missing source attempts {misses.keys() - audits.keys()}")
    rejected = {}
    result = batch.combine(source, dict(funnel={}, near_misses=[], plots={}),
                           existing=data["plots"], rejected=rejected)
    additions = result["plots"]
    hon = [r for r, _ in accepted if r.get("region") == "Honshu"]
    if hon:
        book = batch.read(batch.ID_BOOK)
        for pid, row in batch.number(hon, book).items():
            additions[pid] = row
            book[pid] = batch.lot_key(row)
        batch.ID_BOOK.write_text(json.dumps(book, indent=2) + "\n")
    if preview:
        anchors = scan.resorts.anchors()[0]
        for row in additions.values():
            row.update(scan.resort_view(sh.geometry.shape(row["geometry"]), anchors))
    else:
        published = {id(row): pid for pid, row in additions.items()}
        for row, audit in accepted:
            audit["status"] = published.get(id(row), rejected.get(id(row), "duplicate"))
        data["return_audit"] = [dict(mesh=misses[k]["mesh"], **audits[k]) for k in misses]
    review_upgrades(data, additions, preview)
    if data["plots"].keys() & additions.keys() or batch.excluded() & additions.keys():
        raise ValueError("reserved HB ID")
    data["plots"].update(additions)
    data["plots"] = dict(sorted(data["plots"].items()))
    batch.publish(data, regional_roads=regional)
    print("Published", list(additions), Counter(r["lane"] for r in additions.values()))
