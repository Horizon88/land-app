"""Run 62. N03-clipped Honshu windows for the shared parcel screen."""

from collections import defaultdict, Counter
from pathlib import Path
import hashlib
import json
import os
import re
import zipfile

import numpy as np
import shapely as sh
import snowrecon_batch as batch
from snowrecon_batch import climate, core, honshu, read, scan, cell

CACHE = Path(os.getenv("SNOWRECON_HONSHU_BATCH_CACHE", "/tmp/hon62"))
TOWNS = {
    "03214": "八幡平市",
    "05210": "由利本荘市",
    "05213": "北秋田市",
    "03301": "雫石町",
    "03216": "滝沢市",
    "03201": "盛岡市",
    "20561": "山ノ内町",
}
PREFS = {"03": "岩手県", "05": "秋田県", "20": "長野県"}
VERIFY = "verify via registry"
# Geofabrik Japan, tohoku-261226.osm.pbf (2026-12-26T21:21:21Z).
OSM_SHA = "def27b7468799e3a981ffb32bef91132b58c193570013b5555c00b216b3c99cc"


def checked(name):
    path = CACHE / name
    if name.startswith("W") and not path.exists():
        path = Path(os.getenv("SNOWRECON_LANDUSE_CACHE", "/tmp/sr41")) / name
    expected = OSM_SHA if name == "tohoku.pbf" else read("data/snowrecon_permits.json")["_sources"].get(name)
    if not expected:
        expected = read("data/snowrecon_landuse.json")["sources"][name.replace("_GML", "")]["sha256"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(name)
    return path


def towns():
    parts = defaultdict(list)
    for pref in PREFS:
        with zipfile.ZipFile(checked(f"N03_{pref}.zip")) as z:
            for f in json.loads(z.read(f"N03-20260101_{pref}.geojson"))["features"]:
                p = f["properties"]
                code = p["N03_007"]
                if code in TOWNS:
                    if p["N03_004"] != TOWNS[code]:
                        raise ValueError(code)
                    parts[code].append(sh.make_valid(sh.geometry.shape(f["geometry"])))
    if parts.keys() != TOWNS.keys():
        raise ValueError("N03 coverage")
    return {k: sh.union_all(parts[k]) for k in TOWNS}


def snow_cells(area):
    """Use JIS cell centres and direct G02 depth. The SE applies at the final gate."""
    west, south, east, north = area.bounds
    sh.prepare(area)
    codes = [
        climate.mesh_code((y + 0.5) / 120, (x + 0.5) / 80)
        for y in range(int(south * 120), int(north * 120) + 1)
        for x in range(int(west * 80), int(east * 80) + 1)
        if area.covers(sh.Point((x + 0.5) / 80, (y + 0.5) / 120))
    ]
    depths = climate.load_mesh(set(codes), climate.mesh()["sha256"])
    fit = read("data/snowrecon_snowline.json")["regions"]["Tohoku"]
    thresholds = [fit["mesh_cm_star"], fit["floor_v2"]["threshold"]]
    print(
        "G02 cells / maximum cm / v1 / v2",
        len(depths),
        max(depths.values(), default=None),
        *[sum(v >= t for v in depths.values()) for t in thresholds],
        flush=True,
    )
    return {c: cell(c).intersection(area) for c in sorted(depths) if depths[c] >= min(thresholds)}


def morioka(station):
    lat, lon = station
    return snow_cells(scan.zone(sh.Point(lon, lat), 15000))


def corridor(ways, card):
    lines = [sh.LineString([(v["lon"], v["lat"]) for v in ways[i]["geometry"]]) for i in card["osm_ids"]]
    return scan.zone(sh.union_all(lines), 50)


def targets():
    ways, station = honshu.seeds()
    boundaries = towns()
    cards = {
        r["snowrecon_id"]: r for r in read("data/snowrecon_decks.json")["cards"] if r["deck"] == "honshu"
    }
    leads = {
        "HON-027": corridor(ways, cards["HON-027"]),
        "HON-003": next(
            sh.geometry.shape(f["geometry"])
            for f in read("docs/snowrecon_plots.geojson")["features"]
            if f["properties"]["id"] == "HON-003"
        ),
    }
    buffers = []
    for pid, r in cards.items():
        pt = sh.Point(r["lon"], r["lat"])
        if any(g.covers(pt) for k, g in boundaries.items() if k != "20561"):
            print(pid, flush=True)
            buffers.append(scan.zone(pt, 3000))
    cells = morioka(station)
    region = sh.union_all(buffers + list(cells.values()))
    shizukuishi = snow_cells(boundaries["03301"])
    windows = []
    tiles = set()
    for code, boundary in boundaries.items():
        area = (leads["HON-027"] if code == "20561" else region).intersection(boundary)
        ids = [c for c, g in cells.items() if g.intersects(boundary)]
        if code == "03301":
            area = sh.union_all([area, *shizukuishi.values()])
            ids = sorted(set(ids) | set(shizukuishi))
        keys = tile_keys(area)
        tiles.update(keys)
        print(code, len(keys), len(ids), flush=True)
        windows.append((TOWNS[code], ids, area, boundary, [code]))
    enforce_budget(tiles)
    return windows, leads


def enforce_budget(tiles):
    if len(tiles) > 600:
        raise ValueError("MOJ tile budget")


def layers(pref, mask):
    from snowrecon_forest import load_kind
    from snowrecon_batch import land, permits

    forest = checked(f"A13-15_{pref}_GML.zip")
    trees = [sh.STRtree(load_kind(forest, k, mask, simplify=False)) for k in ("kokuyu", "hoan")]
    farm = sh.STRtree([g for g, _ in permits.features(checked(f"A12-15_{pref}_GML.zip"), mask)])
    zones = []
    for name in [f"{v}-15_{pref}_GML.zip" for v in ("A10", "A11", "A15")] + ["W01-14.zip", "W09-05.zip"]:
        for p, g in land.features(checked(name), mask.bounds):
            if name.startswith("A15"):
                kind = {"1": "wildlife", "2": "wildlife_special"}.get(p["A15_004"])
            elif name.startswith("W"):
                kind = name[:3]
            else:
                kind = land.LAYERS[p["LAYER_NO"]]
            if kind and g.intersects(mask):
                zones.append((kind, "", g if g.is_valid else g.buffer(0)))
    return trees, farm, zones


def match(pid, g, outline):
    if pid == "HON-003":
        return g.intersection(outline).area > g.area / 2
    return g.intersects(outline)


def osm(pref, mask):
    pbf = checked("chubu.pbf" if pref == "20" else "tohoku.pbf")
    sh.prepare(mask)
    water = [("OSM", "", g.buffer(0)) for g in batch.land.osm_water(pbf) if mask.intersects(g)]
    classes = []
    roads = scan.road_index(pbf=pbf, classes=classes, mask=mask)
    strips = scan.osm_strips(
        {i: dict(run=g.envelope.exterior.coords) for i, g in enumerate(sh.get_parts(mask))}, pbf=pbf
    )
    return water, roads, classes, sh.STRtree([g for lines in strips.values() for _, g in lines])


def indices(pref, mask, context):
    trees, farm, zones = layers(pref, mask)
    water, roads, _, strips = context
    zones.extend(water)
    return (
        sh.STRtree([g for tree in trees for g in tree.geometries]),
        farm,
        zones,
        sh.STRtree([g for _, _, g in zones]),
        roads,
        strips,
    )


def snow(point):
    return {"floor_" + v: batch.floor("", point, region="Tohoku", version=v) for v in ("v1", "v2")}


def permit(g, pref):
    from snowrecon_permits import features, profile, projector, transform

    project = projector(g)
    parts = []
    for version in ("A12-15", "A13-15", "A09-18", "A29-19"):
        layer = []
        for poly, label in features(checked(f"{version}_{pref}_GML.zip"), g.envelope.buffer(0.001)):
            part = transform(project, poly.intersection(g.envelope.buffer(0.001)))
            layer.append((part, label) if label is not None else part)
        parts.append(layer)
    return profile(transform(project, g), *parts)


def lot_fields(rows):
    return [dict(p, area_m2=round(core.to_metres(g, core.local_crs(g)).area, 2)) for g, p, _ in rows]


def resolve(pid, outline, rows, idx, pref):
    matches = [row for row in rows if match(pid, row[0], outline)]
    result = dict(matched=len(matches), parcels=[], pref_forest=VERIFY, failed="no_moj")
    if not matches:
        return result
    clear, blocked = batch.filter_lots([g for g, _, _ in matches], *idx[:2])
    result.update(forest=len(blocked), farm=len(matches) - len(clear) - len(blocked), failed="parcel")
    kept = [matches[i] for i in clear if batch.status(matches[i][0], idx) in {"none", "notice"}]
    if pid == "HON-027":
        kept = [r for r in kept if not sustained(r[0])]
    if not kept:
        return result
    result["parcels"] = lot_fields(kept)
    result["parcel_geometries"] = [sh.geometry.mapping(g) for g, _, _ in kept]
    result["chiban_source"] = "MOJ 2026 XML " + kept[0][2]
    gs = [g for g, _, _ in kept]
    groups = scan.components(gs, batch.graph(gs, idx[-1]))
    result["components"] = len(groups)
    g = sh.union_all(gs)
    result.update(
        area_ha=round(core.to_metres(g, core.local_crs(g)).area / 10000, 4),
        land_use=batch.status(g, idx),
        permit=permit(g, pref)["permit_profile"],
    )
    samples = batch.terrain.elevation_grid(g, stitch=scan.mosaic)
    if samples is None or not samples[1].any():
        return dict(result, failed="no_dem")
    terrain, _ = batch.terrain.diagnose(*samples[:4])
    _, point = batch.terrain.minimum(g, samples)
    distance, road = batch.access(point, idx[4])
    result.update(
        **snow(point),
        vertical_m=terrain["relief_m"],
        return_m=terrain["return_15_25_m"],
        steep_m=terrain["steep_max_run_m"],
        road_m=round(distance, 2) if road else None,
    )
    if road:
        import snowrecon_tbar as tbar

        result["tbar"] = bool(tbar.calculate(g, road, None, stitch=scan.mosaic)[0]["tbar_ok"])
        batch.routes.prefetch({0: g}, {0: road})
        cat = (batch.routes.calculate(g, road) or {}).get("cat")
        result["cat"] = bool(cat and cat["feasible"])
    if len(groups) > 1:
        result["failed"] = "disconnected"
    elif np.ptp(samples[0][samples[1]]) < 150:
        result["failed"] = "relief"
    else:
        result["failed"] = "assembly_screen"
    return result


def sustained(g):
    grid = batch.terrain.elevation_grid(g, stitch=scan.mosaic)
    return grid is None or not grid[1].any() or batch.terrain.diagnose(*grid[:4])[0]["steep_sustained"]


def tile_keys(area):
    return {
        k
        for g in sh.get_parts(area)
        if not g.is_empty
        for k in honshu.tiles(g)
        if batch.bounds(k).intersects(g)
    }


def run(windows, leads, loaded):
    results, near, funnel, details, regional = [], [], {}, {}, {}
    contexts = {}
    for w, rows in zip(windows, loaded):
        name, ids, area, boundary, [code] = w
        pref = code[:2]
        stats = Counter(
            cells=len(ids),
            tiles=len(tile_keys(area)),
            parcels=len(rows),
            eligible=0,
            assemblies=0,
            relief_pass=0,
            passed=0,
            published=0,
        )
        funnel[name] = stats
        pid = {"05210": "HON-003", "20561": "HON-027"}.get(code)
        if not rows:
            if pid in leads:
                details[pid] = resolve(pid, leads[pid], [], None, pref)
            continue
        region = "chubu" if pref == "20" else "tohoku"
        if region not in contexts:
            mask = sh.union_all(
                [
                    sh.box(*sh.total_bounds([g for g, _, _ in records])).buffer(0.03)
                    for win, records in zip(windows, loaded)
                    if records and (win[4][0][:2] == "20") == (pref == "20")
                ]
            )
            contexts[region] = osm(pref, mask)
        context = contexts[region]
        regional[PREFS[pref]] = context[1:3]
        mask = sh.box(*sh.total_bounds([g for g, _, _ in rows])).buffer(0.001)
        idx = indices(pref, mask, context)
        if pid in leads:
            details[pid] = resolve(pid, leads[pid], rows, idx, pref)
            print(pid, details[pid]["failed"], flush=True)
        if code == "20561":
            rows = [r for r in rows if not sustained(r[0])]
        seen = set()
        for backup in (False, True):
            counts = Counter()
            for g, p, lots, blocked in batch.candidates(
                *w, idx, counts, rows, backup, leads=leads, include_short_returns=True
            ):
                key = sh.normalize(g).wkb
                if key in seen:
                    stats["repeat"] += 1
                    continue
                seen.add(key)
                stats["relief_pass"] += 1
                failed, row = batch.screen(
                    name,
                    g,
                    p,
                    lots,
                    blocked,
                    idx,
                    region="Tohoku",
                    permit_profile=lambda lot: permit(lot, pref),
                )
                if failed and failed[0] == "return":
                    stats["pair_return" if backup else "primary_return"] += 1
                if not failed and not all(
                    re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", f["地番"]) for f in row["parcels"]
                ):
                    stats["unnumbered"] += 1
                    continue
                stats[failed[0] if failed else "passed"] += 1
                if row:
                    row.update(
                        **snow(p["run"][-1]),
                        region="Honshu",
                        prefecture=PREFS[pref],
                        pref_forest=VERIFY,
                        base_clear=False,
                    )
                    if failed:
                        near.append(row)
                    else:
                        row.update(district=PREFS[pref], area_crs=core.local_crs(g), forest_office_m=None)
                        results.append(row)
            if not backup:
                for k in ("forest", "farm", "land_use", "eligible", "components", "no_dem", "relief"):
                    stats[k] = counts[k]
            else:
                stats["combinations"] = counts["combinations"]
                stats.setdefault("pair_return", 0)
                stats["pair_relief"] = counts["relief"]
        # Components and backup singles/pairs are attempts, not unique sites.
        # Both passes now reach the same screen. Count identical unions once.
        stats["assemblies"] = stats["components"] + stats["combinations"]
        print(name, dict(stats), flush=True)
    return results, near, funnel, details, regional


def build(args, data):
    import signal, time
    from concurrent.futures import ProcessPoolExecutor

    start = time.monotonic()
    if set(args.leads.split(",")) != {"HON-003", "HON-027"}:
        raise ValueError("Run 62 requires both lead IDs")
    if not args.prepare and "honshu_leads" in data:
        if data["sources"].get("tohoku_osm") != OSM_SHA:
            raise ValueError("stale Tohoku roads")
        for name in TOWNS.values():
            print(name, data["funnel"][name])
        return

    def expire(*_):
        raise TimeoutError("Honshu exceeded 60 minutes")

    signal.signal(signal.SIGALRM, expire)
    signal.alarm(3600)
    windows, leads = targets()
    with ProcessPoolExecutor(4) as pool:
        pending = [pool.submit(batch.load_window, w) if not w[2].is_empty else None for w in windows]
        loaded = [job.result() if job else [] for job in pending]
    print("Loaded XML", list(map(len, loaded)), flush=True)
    additions = publish(data, *run(windows, leads, loaded))
    signal.alarm(0)
    print(
        "Published",
        len(additions),
        "Honshu sites",
        len(set().union(*(tile_keys(w[2]) for w in windows))),
        "tiles",
        round(time.monotonic() - start, 1),
        "seconds",
    )


def publish(data, results, near, funnel, details, regional):
    data["plots"] = {k: v for k, v in data["plots"].items() if v.get("region") != "Honshu"}
    data["near_misses"] = [v for v in data["near_misses"] if v.get("region") != "Honshu"] + near
    data["funnel"].update(funnel)
    data["honshu_leads"] = details
    data["sources"]["tohoku_osm"] = OSM_SHA
    used = []
    keys = set()
    accepted = []
    for row in sorted(results, key=lambda r: (-r["vertical_m"], r["parcel_count"])):
        g = sh.geometry.shape(row["geometry"])
        labels = {(row["municipality"], p["所在"], p["地番"]) for p in row["parcels"]}
        if batch.seam_overlap([sh.geometry.shape(p) for p in row["parcel_geometries"]], core.local_crs(g)):
            funnel[row["municipality"]]["seam"] += 1
            continue
        if keys & labels or any(g.intersection(other).area for other in used):
            funnel[row["municipality"]]["duplicate"] += 1
            continue
        used.append(g)
        keys.update(labels)
        accepted.append(row)
    book = batch.read(batch.ID_BOOK)
    additions = batch.number(accepted, book)
    for pid, row in additions.items():
        if pid in batch.excluded():
            raise ValueError("reserved HB id")
        data["plots"][pid] = row
        book[pid] = batch.lot_key(row)
        funnel[row["municipality"]]["published"] += 1
    if additions:
        batch.ID_BOOK.write_text(json.dumps(dict(sorted(book.items())), indent=2) + "\n")
    batch.publish(data, regional_roads=regional)
    return additions
