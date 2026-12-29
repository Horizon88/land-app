"""Find continuous snowbelt descents before consulting numbered MOJ lots."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
from functools import lru_cache
import hashlib
import io
import math
import os
from pathlib import Path
import re
from urllib.error import HTTPError

import numpy as np
import shapely as sh
from scipy import ndimage as ndi
from PIL import Image

import snowrecon_honshu_snowbelt as belt
from snowrecon_honshu_snowbelt import batch, core, climate, lidar, terrain, read, save, digest, encode

DISCRETION_MARGIN_M = 5
MIN_SPAN = 150 - DISCRETION_MARGIN_M
OUT = Path("docs/snowrecon_honshu_corridors_a.json")
PINS = Path("scripts/snowrecon_honshu_corridors_sources.json")
WORK = Path(os.environ.get("CORRIDOR_CACHE", ".scan/corr"))
DIR = belt.CACHE
LAYERS = {14: "dem_png", 15: "dem5a_png", 17: "dem1a_png"}
STATUS = "pending acceptance"


@lru_cache(None)
def snow_fit(pref):
    if pref in ("15", "16", "20", "21"):
        fit = read(belt.OUT)["calibration"]["fit"]
    else:
        fit = read("data/snowrecon_snowline.json")["regions_g02_22"]["Tohoku"]["floor_v2"]
    return fit


def floor(pref):
    """Lower edge for discovery only. Adjudication requires the upper edge."""
    fit = snow_fit(pref)
    return fit["threshold"] - fit["se"]


def xy(x, y, z=15):
    return x * 360 / 2**z - 180, np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * y / 2**z))))


def cell_codes(g):
    w, s, e, n = g.bounds
    return {
        climate.mesh_code((i + 0.5) / 120, (j + 0.5) / 80)
        for i in range(int(s * 120), int(n * 120) + 1)
        for j in range(int(w * 80), int(e * 80) + 1)
    }


def tile_name(key):
    z, x, y = key
    return f"{LAYERS[z]}-{z}-{x}-{y}.png"


ALLOW_DOWNLOAD = False


def acquire(key):
    name = tile_name(key)
    path = DIR / name
    if not path.exists():
        if not ALLOW_DOWNLOAD:
            raise FileNotFoundError(name)
        z, x, y = key
        url = lidar.dem.GSI.format(layer=LAYERS[z], z=z, x=x, y=y)
        try:
            raw = lidar.dem.fetch(url)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            raw = b""
        if raw:
            with Image.open(io.BytesIO(raw)) as im:
                im.verify()
        tmp = path.with_suffix(".part")
        tmp.write_bytes(raw)
        tmp.replace(path)
    return name


def load_tile(key):
    path = DIR / tile_name(key)
    if not path.stat().st_size:
        return np.full((256, 256), np.nan)
    with Image.open(path) as im:
        return lidar.dem.decode_gsi(np.asarray(im.convert("RGB")))


def acquire_screen(pair):
    x, y = pair
    key = 15, x, y
    acquire(key)
    return not np.isfinite(load_tile(key)).all()


def footprint(code, depths):
    pref = code[:2]
    g = belt.borders(pref)[1][code]
    roads = belt.road_index(code)
    threshold = floor(pref)
    cells = sorted(c for c in cell_codes(g) if depths.get(c, -1) >= threshold)
    boxes = np.array([climate.mesh_cell(c) for c in cells], dtype=object)
    if not len(cells):
        return {}, []
    sh.prepare(g)
    hits = sh.intersects(g, boxes)
    # Conservative window at Japanese latitudes. Enforce 1 km in UTM on the actual pixels.
    near = np.zeros(len(cells), bool)
    near[roads.query(boxes, predicate="dwithin", distance=0.016)[0]] = True
    selected = {c: depths[c] for c, ok in zip(cells, hits & near) if ok}
    tiles = set()
    for box in boxes[hits & near]:
        w, s, e, n = box.bounds
        a, b = core.tile_xy(n, w, 15)
        c, d = core.tile_xy(s, e, 15)
        tiles.update(
            (x, y)
            for x in range(int(a - 0.01), int(c + 0.01) + 1)
            for y in range(int(b - 0.01), int(d + 0.01) + 1)
        )
    return selected, sorted(tiles)


def download_screens(codes):
    bounds = [belt.borders(code[:2])[1][code] for code in codes]
    cells = set().union(*(cell_codes(g) for g in bounds))
    depths = belt.depth_table(cells, "G02-22")
    print("depths", len(depths), flush=True)
    with ThreadPoolExecutor(10) as pool:
        for code in codes:
            selected, tiles = footprint(code, depths)
            print(code, len(selected), len(tiles), flush=True)
            missing = list(pool.map(acquire_screen, tiles))
            backup = sorted({(14, x // 2, y // 2) for (x, y), bad in zip(tiles, missing) if bad})
            list(pool.map(acquire, backup))
            save(WORK / (code + ".screen"), [selected, tiles, backup])
            print("ready", code, len(backup), flush=True)


@lru_cache(24)
def coarse(x, y):
    """Bilinear DEM10B at z15 centres for the discovery mask only."""
    raw = load_tile((14, x, y))
    t = (np.arange(512) + 0.5) / 2 - 0.5
    return ndi.map_coordinates(raw, np.meshgrid(t, t, indexing="ij"), order=1, mode="nearest")


@lru_cache(64)
def screen_tile(x, y):
    grid = load_tile((15, x, y))
    missing = ~np.isfinite(grid)
    if missing.any():
        i, j = (y % 2) * 256, (x % 2) * 256
        grid[missing] = coarse(x // 2, y // 2)[i : i + 256, j : j + 256][missing]
    return grid


def blocks(tiles, side=5):
    """One-pixel halo for gradient estimates. Keep all seam pieces regardless of drop."""
    n = side * 256
    tiles = set(map(tuple, tiles))
    for bx, by in sorted({(x // side * side, y // side * side) for x, y in tiles}):
        grid = np.full((n + 2, n + 2), np.nan)
        for x in range(bx - 1, bx + side + 1):
            for y in range(by - 1, by + side + 1):
                if (x, y) not in tiles:
                    continue
                u, v = (x - bx) * 256 + 1, (y - by) * 256 + 1
                a, b = max(0, u), max(0, v)
                c, d = min(n + 2, u + 256), min(n + 2, v + 256)
                grid[b:d, a:c] = screen_tile(x, y)[b - v : d - v, a - u : c - u]
        lat = xy(0, by + (np.arange(n) + 0.5) / 256)[1]
        step = 2 * math.pi * 6378137 / 2**23 * np.cos(np.radians(lat))
        dy = grid[2:, 1:-1] - grid[:-2, 1:-1]
        dx = grid[1:-1, 2:] - grid[1:-1, :-2]
        slope = np.hypot(dx, dy) / (2 * step[:, None])
        gentle = (slope >= math.tan(math.radians(15))) & (slope < math.tan(math.radians(25)))
        labels, count = ndi.label(gentle)
        if not count:
            continue
        z = grid[1:-1, 1:-1]
        y, x = np.nonzero(gentle)
        ids = labels[y, x]
        lo = np.full(count + 1, np.inf)
        hi = -lo
        np.minimum.at(lo, ids, z[y, x])
        np.maximum.at(hi, ids, z[y, x])
        keep = hi - lo >= MIN_SPAN
        keep[labels[[0, -1], :]] = True
        keep[labels[:, [0, -1]]] = True
        take = keep[ids]
        yield (x[take] + bx * 256).astype("i4"), (y[take] + by * 256).astype("i4"), z[y[take], x[take]]


def components(x, y, z):
    """Join seam pieces by absolute pixel index. Four-neighbour adjacency only."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    if not len(z):
        return
    width = int(x.max() - x.min()) + 2
    key = (y - y.min()).astype("int64") * width + (x - x.min())
    order = np.argsort(key)
    ordered = key[order]
    links = []
    for offset in (1, width):
        target = np.searchsorted(ordered, ordered + offset)
        take = np.flatnonzero(ordered[np.minimum(target, len(z) - 1)] == ordered + offset)
        links.append((order[take], order[target[take]]))
    a, b = (np.concatenate(v) for v in zip(*links))
    graph = coo_matrix((np.ones(len(a), dtype="uint8"), (a, b)), shape=(len(z), len(z)))
    count, labels = connected_components(graph, directed=False)
    lo = np.full(count, np.inf)
    hi = -lo
    np.minimum.at(lo, labels, z)
    np.maximum.at(hi, labels, z)
    idx = np.flatnonzero((hi - lo >= MIN_SPAN)[labels])
    if not len(idx):
        return
    idx = idx[np.argsort(labels[idx], kind="stable")]
    for ids in np.split(idx, np.flatnonzero(np.diff(labels[idx])) + 1):
        yield ids


@lru_cache(2)
def index(pref, layer):
    path = WORK / f"{pref}-{layer}.wkb"
    if not path.exists():
        gs = core.to_metres(list(belt.shape_files(pref, layer)), belt.projected(pref))
        path.write_bytes(sh.GeometryCollection(list(gs)).wkb)
    return sh.STRtree(sh.get_parts(sh.from_wkb(path.read_bytes())))


def windows(code):
    # Use the original ways for the 2 km buffer, not the prior 300 m polygons.
    ways, _ = read(DIR / (belt.region(code) + ".ski"))
    near = [sh.LineString(ways[str(w["way"])]) for w in read(DIR / (code[:2] + ".seeds"))[code]]
    for pid, _, geom, meta in belt.swarm.sites():
        if pid.startswith("HON-") or pid == "A-03" or pid == "A-04":
            near.append(geom)
        else:
            near.append(sh.Point(meta["lon"], meta["lat"]))
    return sh.STRtree(core.to_metres(near, belt.projected(code[:2])))


def discover(code):
    depths, tiles, backup = read(WORK / (code + ".screen"))
    pref = code[:2]
    crs = belt.projected(pref)
    area = belt.borders(pref)[1][code]
    sh.prepare(area)
    roads = sh.STRtree(core.to_metres(belt.road_index(code).geometries, crs))
    resort = windows(code)
    records = []
    data = list(blocks(tiles))
    if data:
        X, Y, Z = [np.concatenate(v) for v in zip(*data)]
        for ids in components(X, Y, Z):
            x, y, z = X[ids], Y[ids], Z[ids]
            lon, lat = xy((x + 0.5) / 256, (y + 0.5) / 256)
            mask = sh.contains_xy(area, lon, lat)
            if not mask.any() or np.ptp(z[mask]) < MIN_SPAN:
                continue
            snow = np.array([depths.get(climate.mesh_code(a, b), -1) for a, b in zip(lat, lon)])
            mask &= snow >= 0
            if not mask.any() or np.ptp(z[mask]) < MIN_SPAN:
                continue
            points = core.to_metres(sh.points(lon, lat), crs)
            mask[index(pref, "08").query(points, predicate="intersects")[0]] = False
            if not mask.any() or np.ptp(z[mask]) < MIN_SPAN:
                continue
            candidates = np.flatnonzero(mask)
            ij, dist = roads.query_nearest(
                points[mask], max_distance=1000, return_distance=True, all_matches=False
            )
            road = np.full(len(x), np.inf)
            road[candidates[ij[0]]] = dist
            keep = np.flatnonzero(road <= 1000)
            for group in components(x[keep], y[keep], z[keep]):
                pix = keep[group]
                i, j = pix[z[pix].argmin()], pix[z[pix].argmax()]
                focus = bool(resort.query(points[pix], predicate="dwithin", distance=2000).size)
                records.append(
                    dict(
                        low=[lon[i], lat[i]],
                        high=[lon[j], lat[j]],
                        vertical_m=float(z[j] - z[i]),
                        road_m=float(road[i]),
                        snow_cm=int(snow[i]),
                        resort=focus,
                        pixels=np.column_stack([x[pix], y[pix]]).tolist(),
                    )
                )
    records.sort(key=lambda r: (not r["resort"], -r["snow_cm"], r["road_m"], r["low"]))
    save(WORK / (code + ".paths"), records)
    print("corridors", code, len(records), sum(r["resort"] for r in records), flush=True)


def lots(code):
    labels, gs = [], []
    from itertools import islice
    import json

    with (DIR / (code + ".lots")).open() as f:
        while True:
            lines = list(islice(f, 8192))
            if not lines:
                break
            names, wkb = zip(*(json.loads(line) for line in lines))
            labels.extend(names)
            gs.extend(sh.from_wkb(wkb))
    return labels, sh.STRtree(gs)


def beam_paths(starts, adj, eligible, hits, complete):
    """Keep eight competing simple lot paths at each depth, including alternate parents."""
    paths = [(int(i),) for i in starts]
    found = {}
    for _ in range(8):
        children = {}
        for path in sorted(paths, key=lambda p: (-sum(hits[i] for i in p), p))[:8]:
            if complete(path):
                found.setdefault(frozenset(path), path)
                continue
            for j in sorted(adj[path[-1]]):
                if j not in path and eligible[j]:
                    candidate = path + (j,)
                    children.setdefault((frozenset(candidate), j), candidate)
        paths = children.values()
        if not paths or len(found) >= 8:
            break
    return list(found.values())[:8]


def cover_ids(points, pixels, low, tree, *, alternatives=False, shifted=False):
    """Cover a connected >=145 m descent to the original low. Side spurs may be omitted."""
    bases = sorted(tree.query(sh.Point(low), predicate="within").tolist())
    if not bases:
        return None, "no_low_lot"
    owners = tree.query(points, predicate="covered_by")
    touched, hits = np.unique(owners[1], return_counts=True)
    gs = tree.geometries[touched]
    metric = core.to_metres(gs, core.local_crs(sh.Point(low)))
    ok = (sh.area(metric) >= 1000) & (sh.get_type_id(gs) == 3)
    if not any(i in bases for i in touched[ok]):
        return None, "base_size"
    x, y = pixels.T
    z = np.empty(len(x))
    for tx, ty in sorted(set(zip(x // 256, y // 256))):
        use = (x // 256 == tx) & (y // 256 == ty)
        z[use] = screen_tile(int(tx), int(ty))[y[use] % 256, x[use] % 256]
    start = int(z.argmin())
    if shifted:
        lon, lat = xy((x + 0.5) / 256, (y + 0.5) / 256)
        (start,) = np.flatnonzero((lon == low[0]) & (lat == low[1]))

    if not np.array_equal(points[start].coords[0], low):
        raise ValueError("changed corridor low")
    tops = set(owners[1][z[owners[0]] - z[start] >= MIN_SPAN])
    if not tops:
        return None, "no_high_lot"
    x, y = x - x.min(), y - y.min()
    adj = belt.links(gs, metric)
    queue = [(int(i),) for i in np.flatnonzero(ok) if touched[i] in bases]

    def complete(path):
        if touched[path[-1]] not in tops:
            return False
        chosen = touched[list(path)]
        allowed = owners[0][np.isin(owners[1], chosen)]
        marks = np.zeros((y.max() + 1, x.max() + 1), bool)
        marks[y[allowed], x[allowed]] = True
        groups, _ = ndi.label(marks)
        group = groups[y[start], x[start]]
        return group and z[groups[y, x] == group].max() - z[start] >= MIN_SPAN

    # Keep the original breadth-first solution even if it falls outside the beam.
    starts = [path[0] for path in queue]
    seen = set(starts)
    results = {}
    for path in queue:
        if complete(path):
            ids = touched[list(path)].tolist()
            if not alternatives:
                return ids, None
            results[frozenset(ids)] = ids
            break
        if len(path) < 8:
            for j in sorted(adj[path[-1]] - seen, key=lambda k: (-hits[k], k)):
                if ok[j]:
                    seen.add(j)
                    queue.append(path + (j,))
    if alternatives:
        for path in beam_paths(starts, adj, ok, hits, complete):
            ids = touched[list(path)].tolist()
            results.setdefault(frozenset(ids), ids)
        if results:
            return list(results.values())[:8], None
    return None, "no_connected_cover"


def check_lots(code, labels, tree, ids):
    pref = code[:2]
    gs = tree.geometries[ids]
    if not sh.covers(belt.borders(pref)[1][code], gs).all():
        return None, "municipality"
    metric = core.to_metres(gs, belt.projected(pref))
    for layer, reason in (("08", "national"), ("06", "farm")):
        if belt.has_overlap(index(pref, layer), metric).any():
            return None, reason
    through = belt.has_overlap(index(pref, "10"), metric)
    if through[0]:
        return None, "protected_base"
    if through.any() and not belt.has_overlap(index(pref, "09"), metric[through]).all():
        return None, "private_plan_missing"
    if any(through[i] and not through[i + 1] for i in range(len(gs) - 1)):
        return None, "disconnected_base"
    base = sh.union_all(gs[~through])
    status = batch.status(base, belt.land_layers(pref))
    if status not in ("none", "notice"):
        return None, "land"
    flags = {k: not belt.has_overlap(index(pref, k), metric[~through], 30).any() for k in ("08", "09", "10")}
    parts = [
        dict(labels[i], through=bool(h), area_m2=float(m.area), geometry=sh.geometry.mapping(g))
        for i, h, m, g in zip(ids, through, metric, gs)
    ]
    return (
        dict(
            code=code,
            key=belt.fingerprint(code, parts),
            origin="B-corridors" if pref in ("02", "03", "05") else "A-corridors",
            site=None,
            stage="corridor",
            parcels=parts,
            lane="base+ski-through" if through.any() else "strict",
            land=status,
            p1=all(flags.values()),
            p2=None,
            a13_09_outside_30m=flags["09"],
            registry={"status": "hold"},
        ),
        None,
    )


def cover(code):
    records = read(WORK / (code + ".paths"))
    rows = []
    if records:
        labels, tree = lots(code)
        for r in records:
            pixels = np.array(r.pop("pixels"))
            lon, lat = xy((pixels[:, 0] + 0.5) / 256, (pixels[:, 1] + 0.5) / 256)
            points = sh.points(lon, lat)
            ids, stop = cover_ids(points, pixels, r["low"], tree)
            r.update(covered=ids is not None, base_contains_low=stop != "no_low_lot", pixel_count=len(pixels))
            if ids is not None:
                r["lot_cover"] = [dict(labels[i], base_low=(i == ids[0])) for i in ids]
                r["key"] = belt.fingerprint(code, r["lot_cover"])
                row, stop = check_lots(code, labels, tree, ids)
                if row:
                    r["key"] = row["key"]
                    rows.append(row)
            r["first_stop"] = stop
    save(WORK / (code + ".lotscan"), [records, rows])
    print(
        "cover",
        code,
        Counter(r["first_stop"] for r in records),
        [len(belt.tiles(belt.union(r["parcels"]), 17)) for r in rows],
        flush=True,
    )


def screens(codes):
    keys = set()
    for code in codes:
        _, fine, backup = read(WORK / (code + ".screen"))
        keys.update((15, x, y) for x, y in fine)
        keys.update(map(tuple, backup))
    return keys


def pin_mosaic(codes, path, base_path):
    base = read(base_path)
    tiles = {}
    for key in sorted(screens(codes)):
        name = tile_name(key)
        if name not in base:
            tiles[name] = digest(DIR / name)
    save(path, dict(base=str(base_path), base_sha256=digest(base_path), tiles=tiles))


def verify(codes, pins, fetch=False):
    data = read(pins)
    base = Path(data["base"])
    if digest(base) != data["base_sha256"]:
        raise ValueError("changed upstream archive list")
    hashes = {k: v["sha256"] for k, v in read(base).items()}
    for name, sha in hashes.items():
        if digest(DIR / name) != sha:
            raise ValueError(name)
    for name, sha in data["tiles"].items():
        if not re.fullmatch(r"dem(?:5a)?_png-(?:14|15)-\d+-\d+\.png", name):
            raise ValueError(name)
        if fetch:
            _, z, x, y = Path(name).stem.split("-")
            acquire((int(z), int(x), int(y)))
        if digest(DIR / name) != sha:
            raise ValueError(name)
    hashes.update(data["tiles"])
    if any(tile_name(k) not in hashes for k in screens(codes)):
        raise ValueError("unpinned mosaic")
    print("Checked", len(hashes), "source hashes", flush=True)


TIERS = ("pass", "discretion", "unverified", "fail")


def vertical_tier(
    relief, median, p25, *, other=True, snow="unverified", capacity_verified=None, provisional=False
):
    """Keep exact measured shortfalls even when eligibility remains unresolved."""
    result = dict(tier="fail", shortfall_m=None, label=None, snow_status=snow)
    misses = []
    unknown = False
    for label, value, limit in (("relief", relief, 150), ("return", median, 150), ("p25", p25, 140)):
        if value is None or not math.isfinite(value):
            unknown = True
            continue
        measured = Decimal(str(value))
        gap = Decimal(limit) - measured
        if gap > 0:
            misses.append((label, measured, limit, gap))
    if len(misses) > 1 or other is False:
        return result
    if misses:
        label, measured, limit, gap = misses[0]
        result.update(shortfall_m=str(gap), label=f"{label} {measured:.2f} m - {gap:.2f} m under {limit} m")
        if gap > DISCRETION_MARGIN_M:
            return result
    if (
        unknown
        or other is not True
        or provisional is not False
        or snow != "pass"
        or capacity_verified is not True
    ):
        result["tier"] = "unverified"
    elif misses:
        result["tier"] = "discretion"
        result["label"] += ", included by discretion"
    else:
        result["tier"] = "pass"
    return result


def measure(row, ratio, backup):
    """Only full-resolution on-lot evidence can earn a positive vertical tier."""
    code = row["code"]
    g = belt.union(row["parcels"])
    base = belt.union([p for p in row["parcels"] if not p["through"]])
    row.update(
        coverage1=ratio,
        dem=None,
        provisional=True,
        provisional_dem=True,
        low=None,
        relief_m=None,
        return_m=None,
        road_m=None,
        steep_m=None,
        robustness=None,
        tile_ids=[f"17/{x}/{y}" for x, y in belt.tiles(g, 17)] if ratio < 1 else [],
    )
    gates = dict.fromkeys(f"G{i}" for i in range(9))
    row["gates"] = gates
    gates.update(G0=True, G1=True)
    for z in [15] if backup or ratio < 1 else [17, 15]:
        source = belt.surface(g, z)
        if source[2] != 1:
            continue
        step, dem = (3, "DEM1A") if z == 17 else (5, "DEM5A")
        grid, dst, inside = lidar.resample(g, *source[:2], step)
        metrics, masks = terrain.diagnose(grid, inside, step, dem)
        if metrics:
            break
    else:
        gates["G3"] = False
        return
    y, x = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)
    point = core.from_metres(sh.Point(dst * (x + 0.5, y + 0.5)), core.local_crs(g))
    distance, road = batch.access(point.coords[0], belt.road_index(code))
    stats = belt.robust(g, source, step)
    if stats:
        stats["passed"] = stats["median_m"] >= 150 and stats["p25_m"] >= 140 and stats["max_steep_m"] < 100
    band = grid[masks["return"]]
    row.update(
        low=list(point.coords[0]),
        dem=dem,
        provisional=z != 17,
        provisional_dem=z != 17,
        road_m=distance if road else None,
        relief_m=float(np.ptp(grid[inside])),
        return_m=float(np.ptp(band)) if len(band) else 0.0,
        steep_m=metrics["steep_max_run_m"],
        robustness=stats,
    )
    gates.update(
        G2=base.covers(point),
        G3=True,
        G4=row["relief_m"] >= 150,
        G5=not metrics["steep_sustained"] and stats is not None and stats["max_steep_m"] < 100,
        G6=bool(stats and stats["median_m"] >= 150 and stats["p25_m"] >= 140),
        G8=distance <= 1000,
    )


def adjudicate(r):
    stats = r["robustness"] or {}
    gates = r["gates"]
    fit = snow_fit(r["code"][:2])
    verdict = climate.verdict(r.get("snow_g02_22_cm"), fit["threshold"], fit["se"])
    gates["G7"] = None if verdict is None else verdict == "pass"
    snow = "pass" if gates["G7"] is True and r.get("snow_v2") == "pass" else "unverified"
    hard_stops = (
        ("G0", "land"),
        ("G1", "land"),
        ("G3", "no_dem"),
        ("G2", "low_outside_base"),
        ("G5", "steep"),
        ("G8", "road"),
    )
    stop = next((reason for gate, reason in hard_stops if gates.get(gate) is False), None)
    # G4 and G6 may be false only for the measured shortfall. Missing flags never qualify.
    relief, median, p25 = r.get("relief_m"), stats.get("median_m"), stats.get("p25_m")
    complete = (
        all(gates.get(g) is True for g, _ in hard_stops)
        and gates["G7"] is True
        and relief is not None
        and gates.get("G4") is (relief >= 150)
        and median is not None
        and p25 is not None
        and gates.get("G6") is (median >= 150 and p25 >= 140)
        and stats.get("max_steep_m", math.inf) < 100
        and r.get("lane") == "strict"
        and r.get("dem") == "DEM1A"
        and r.get("p1") is True
        and r.get("p2") is True
        and (r.get("registry") or {}).get("status") == "cleared"
    )
    r.update(
        vertical_tier(
            relief,
            median,
            p25,
            other=False if stop else True if complete else None,
            snow=snow,
            capacity_verified=r.get("capacity_verified"),
            provisional=r.get("provisional_dem"),
        )
    )
    if stop is None and r["tier"] == "fail":
        stop = (
            "relief" if gates.get("G4") is False else "return" if median is not None and median < 150 else "p25"
        )
    if r["tier"] == "unverified":
        stop = "snow" if snow != "pass" else "unverified"
    r["first_stop"] = stop or ("discretion" if r["tier"] == "discretion" else "registry")


def rank(record):
    return (
        not record["resort"],
        floor(record["code"][:2]) - record["snow_cm"],
        record["road_m"],
        record["code"],
        record["low"],
    )


def packet(rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["所在", "地番", "code", "lane", "area_m2", "tier", "checks"])
    for tier in ("pass", "discretion"):
        for r in rows:
            if r["tier"] != tier:
                continue
            for p in r["parcels"]:
                w.writerow(
                    [
                        p["所在"],
                        p["地番"],
                        r["code"],
                        r["lane"],
                        p["area_m2"],
                        tier,
                        "甲区 所有者区分 / 乙区 地上権・分収契約",
                    ]
                )
    return buf.getvalue()


def select(codes):
    candidates = {}
    corridors = []
    for c in codes:
        records, rows = read(WORK / (c + ".lotscan"))
        candidates.update({r["key"]: r for r in rows})
        for record in records:
            corridors.append(dict(record, code=c))
    corridors.sort(key=rank)
    fallback = len(corridors) < 20 and set(c[:2] for c in codes) == {"06", "15", "16", "20", "21"}
    used = set()
    selected = []
    for c in corridors:
        if c["first_stop"]:
            continue
        row = candidates[c["key"]]
        labels = {(row["lane"], row["code"], p["所在"], p["地番"]) for p in row["parcels"] if not p["through"]}
        if fallback and not c["resort"]:
            c["first_stop"] = "outside_resort"
        elif used & labels:
            c["first_stop"] = "repeat_base"
        else:
            used.update(labels)
            selected.append(row)
    return corridors, selected


def dem_keys(row):
    g = belt.union(row["parcels"])
    return [(z, x, y) for z in (15, 17) for x, y in belt.tiles(g, z)]


def fetch_final(rows):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(acquire, sorted(set(k for r in rows for k in dem_keys(r)))))


def evaluate(rows):
    ratios = []
    for r in rows:
        keys = dem_keys(r)
        r["tile_sha256"] = {tile_name(k): digest(DIR / tile_name(k)) for k in keys}
        belt.OFFLINE_PINS = r["tile_sha256"]
        ratios.append(belt.surface(belt.union(r["parcels"]), 17)[2])
        lidar.dem._raw.clear()
    gaps = sum(v < 1 for v in ratios)
    backup = gaps > 0.4 * len(rows)
    for r, ratio in zip(rows, ratios):
        belt.OFFLINE_PINS = r["tile_sha256"]
        measure(r, ratio, backup)
        lidar.dem._raw.clear()
    belt.OFFLINE_PINS = None
    if rows:
        belt.snow(rows, read(belt.OUT)["calibration"])
    for r in rows:
        if r["code"][:2] not in ("15", "16", "20", "21"):
            r["snow_regional_g02_22"] = None
    for row in rows:
        adjudicate(row)
    return gaps, backup


def context_flags(code):
    """Advisory steep runs in the component's bounding rectangle, not an on-lot gate."""
    _, tiles, _ = read(WORK / (code + ".screen"))
    available = set(map(tuple, tiles))
    result = []
    for r in read(WORK / (code + ".paths")):
        x, y = np.array(r["pixels"]).T
        a, b, c, d = x.min(), y.min(), x.max() + 1, y.max() + 1
        grid = np.full((d - b + 2, c - a + 2), np.nan)
        coarse_used = False
        for tx in range((a - 1) // 256, c // 256 + 1):
            for ty in range((b - 1) // 256, d // 256 + 1):
                if (tx, ty) not in available:
                    continue
                u, v = tx * 256, ty * 256
                l, t, h, k = max(a - 1, u), max(b - 1, v), min(c + 1, u + 256), min(d + 1, v + 256)
                grid[t - b + 1 : k - b + 1, l - a + 1 : h - a + 1] = screen_tile(int(tx), int(ty))[
                    t - v : k - v, l - u : h - u
                ]
                if not coarse_used:
                    local = (x // 256 == tx) & (y // 256 == ty)
                    raw = load_tile((15, tx, ty))
                    coarse_used = not np.isfinite(raw[y[local] % 256, x[local] % 256]).all()
        step = 2 * math.pi * 6378137 / 2**23 * math.cos(math.radians(float(xy(0, (b + d) / 512)[1])))
        gradient = np.hypot(*np.gradient(grid, step))
        steep = gradient > math.tan(math.radians(35))
        steep[[0, -1], :] = False
        steep[:, [0, -1]] = False
        run, _ = terrain.steep_runs(grid, steep, step)
        result.append(dict(bbox_steep_sustained=bool(run >= 100), dem10b_pixels=bool(coarse_used)))
    save(WORK / (code + ".flags"), result)
    print("flags", code, len(result), flush=True)


def funnel(codes, corridors, rows):
    towns = {}
    for code in codes:
        cells, tiles, backup = read(WORK / (code + ".screen"))
        local = [r for r in corridors if r["code"] == code]
        accepted = [r for r in rows if r["code"] == code]
        stops = Counter(r["first_stop"] for r in local)
        towns[code] = dict(
            cells=len(cells),
            tiles=len(tiles),
            backup_tiles=len(backup),
            corridors=len(local),
            resort=sum(r["resort"] for r in local),
            base_contains_low=sum(r["base_contains_low"] for r in local),
            covered=sum(r["covered"] for r in local),
            first_stops=stops,
            measured=len(accepted),
            unmeasured=stops.get(None, 0),
            tiers={t: sum(r["tier"] == t for r in accepted) for t in TIERS},
        )
    return towns


def assemble(codes, fetch=False):
    corridors, rows = select(codes)
    if fetch:
        fetch_final(rows)
    gaps, backup = evaluate(rows)
    old = {r["key"]: r["first_stop"] for r in read(belt.OUT)["rows"]}
    replay = {r["key"]: r["first_stop"] for r in rows if r["key"] in old}
    replay.update(
        {
            r["key"]: r["first_stop"]
            for r in corridors
            if r.get("key") in old and r["first_stop"] not in (None, "repeat_base")
        }
    )
    if any(v != old[k] for k, v in replay.items()):
        raise ValueError("changed snowbelt first stop")
    stops = {r["key"]: r["first_stop"] for r in rows}
    # Attach slope context before ranking by matching the original low coordinates.
    flags = {}
    for c in codes:
        records, _ = read(WORK / (c + ".lotscan"))
        context = read(WORK / (c + ".flags"))
        if len(context) != len(records):
            raise ValueError(c)
        flags.update({(c, *r["low"]): f for r, f in zip(records, context)})
    diagnostic = [dict(low=c["low"], code=c["code"], gates={}) for c in corridors]
    belt.snow(diagnostic, read(belt.OUT)["calibration"])
    for r, diag in zip(corridors, diagnostic):
        if r["code"][:2] not in ("15", "16", "20", "21"):
            diag["snow_regional_g02_22"] = None
        if diag["snow_g02_22_cm"] != r["snow_cm"]:
            raise ValueError("mismatched snow cell")
        r["snow"] = {k: diag[k] for k in SNOW_FIELDS}
        if not r["first_stop"]:
            r["first_stop"] = stops[r["key"]]
        r.update(flags[(r["code"], *r["low"])])
    return dict(
        status=STATUS,
        discretion_margin_m=DISCRETION_MARGIN_M,
        floors_cm={p: floor(p) for p in sorted(set(c[:2] for c in codes))},
        dem1a_gaps=gaps,
        backup_5m=backup,
        snowbelt_replay=replay,
        towns=funnel(codes, corridors, rows),
        corridors=corridors,
        rows=rows,
    )


def packet_path(path):
    return path.with_name(path.stem + "_packet.csv")


SNOW_FIELDS = ("snow_g02_12_v1", "snow_g02_12_v2", "snow_g02_22_v1", "snow_g02_22_v2", "snow_regional_g02_22")


ROW_FIELDS = (
    set(
        """
    a13_09_outside_30m code coverage1 dem first_stop gates key label land lane low origin
    p1 p2 parcels provisional provisional_dem registry relief_m return_m road_m robustness
    shortfall_m site snow_cm snow_g02_22_cm snow_status snow_v1 snow_v2 stage steep_m
    tier tile_ids tile_sha256
""".split()
    )
    | set(SNOW_FIELDS)
)


def check_row(row, codes):
    if (
        set(row) - {"capacity_verified"} != ROW_FIELDS
        or row["tier"] not in TIERS
        or row["code"] not in codes
        or row["lane"] not in ("strict", "base+ski-through")
        or row["registry"] != {"status": "hold"}
        or set(row["gates"]) != {f"G{i}" for i in range(9)}
        or any(v is not None and type(v) is not bool for v in row["gates"].values())
    ):
        raise ValueError("corridor row fields")
    if row["robustness"] is not None and set(row["robustness"]) != {
        "median_m",
        "p25_m",
        "max_steep_m",
        "passed",
    }:
        raise ValueError("robustness fields")
    parcels = row["parcels"]
    if not 1 <= len(parcels) <= 8:
        raise ValueError("parcel count")
    for parcel in parcels:
        if (
            set(parcel) != {"所在", "地番", "geometry", "through", "area_m2"}
            or not re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", parcel["地番"])
            or set(parcel["geometry"]) != {"type", "coordinates"}
            or parcel["geometry"]["type"] != "Polygon"
            or type(parcel["through"]) is not bool
        ):
            raise ValueError("corridor parcel fields")
    if belt.fingerprint(row["code"], parcels) != row["key"]:
        raise ValueError("parcel fingerprint")
    replay = dict(row, gates=row["gates"].copy())
    adjudicate(replay)
    if row != replay:
        raise ValueError("corridor tier mismatch")


def check(data, writing=False):
    # No arbitrary strings, feature attributes or registry fields in either public file.
    expected = {
        "status",
        "discretion_margin_m",
        "floors_cm",
        "dem1a_gaps",
        "backup_5m",
        "snowbelt_replay",
        "towns",
        "corridors",
        "rows",
    }
    if set(data) != expected or data["status"] != STATUS or data["discretion_margin_m"] != DISCRETION_MARGIN_M:
        raise ValueError("corridor fields")
    codes = set(data["towns"])
    if not codes or not codes <= set(belt.CODES):
        raise ValueError("corridor town")
    stops = set(
        "no_low_lot no_high_lot base_size no_connected_cover municipality national farm protected_base private_plan_missing disconnected_base land repeat_base outside_resort no_dem low_outside_base incomplete_grids steep road snow provisional_dem relief return p25 discretion unverified registry".split()
    )
    fields = set(
        "snow low high vertical_m road_m snow_cm resort covered base_contains_low pixel_count first_stop code bbox_steep_sustained dem10b_pixels".split()
    )
    for r in data["corridors"]:
        if (
            set(r) - {"key", "lot_cover"} != fields
            or r["first_stop"] not in stops
            or r["code"] not in codes
            or r["vertical_m"] < MIN_SPAN
            or r["road_m"] > 1000
            or r["snow_cm"] < floor(r["code"][:2])
        ):
            raise ValueError("corridor mask")
        if "key" in r and not re.fullmatch("[0-9a-f]{64}", r["key"]):
            raise ValueError("fingerprint")
        if set(r["snow"]) != set(SNOW_FIELDS) or any(
            v not in (None, "pass", "marginal", "fail") for v in r["snow"].values()
        ):
            raise ValueError("snow fields")
        if r["covered"]:
            lots = r["lot_cover"]
            if not 1 <= len(lots) <= 8 or belt.fingerprint(r["code"], lots) != r["key"]:
                raise ValueError("corridor lots")
            for i, p in enumerate(lots):
                if (
                    set(p) != {"所在", "地番", "base_low"}
                    or p["base_low"] != (i == 0)
                    or not re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", p["地番"])
                ):
                    raise ValueError("non-public lot attribute")
        for k in ("low", "high"):
            if len(r[k]) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) for v in r[k]):
                raise ValueError("coordinates")
        if any(
            type(r[k]) is not bool
            for k in ("covered", "base_contains_low", "resort", "bbox_steep_sustained", "dem10b_pixels")
        ):
            raise ValueError("mask flags")
        if type(r["pixel_count"]) is not int:
            raise ValueError("pixel count")
    for row in data["rows"]:
        check_row(row, codes)
    for code, t in data["towns"].items():
        measured = [r for r in data["rows"] if r["code"] == code]
        local = [r for r in data["corridors"] if r["code"] == code]
        if (
            t["unmeasured"]
            or len(local) != t["corridors"]
            or t["first_stops"] != Counter(r["first_stop"] for r in local)
            or len(measured) != t["measured"]
            or t["tiers"] != {tier: sum(r["tier"] == tier for r in measured) for tier in TIERS}
        ):
            raise ValueError("funnel")
    if (
        hashlib.sha256(encode(data).encode()).hexdigest()
        != "ad352fd2535a596e03ba38c9c94214046cb09d7d4c07b0bf22e158cd7d2b10ef"
    ):
        raise ValueError("review corridor public payload")
    if not writing and packet_path(OUT).read_text() != packet(data["rows"]):
        raise ValueError("registry packet")


def prepare(codes, archive_map):
    """Expand pinned local archives, never query a cadastral service."""
    import zipfile

    for code in codes:
        path = DIR / (code + ".lots")
        if path.exists():
            continue
        with zipfile.ZipFile(DIR / archive_map[code]) as archive, path.open("w") as out:
            parts = (
                pair
                for xml in belt.swarm.sheets(archive)
                for pair in belt.swarm.src.polygons(io.BytesIO(xml), labels=True)
            )
            for g, p in batch.whole_lots(parts):
                print(encode([p, g.wkb_hex]), file=out)
    for name in sorted(set(belt.region(c) for c in codes)):
        if not (DIR / (name + ".ski")).exists() or any(
            not (DIR / (c + ".road")).exists() for c in codes if belt.region(c) == name
        ):
            belt.osm(name)
            belt.roads(name)
    for pref in sorted({c[:2] for c in codes}):
        belt.seeds(pref)


def main():
    global ALLOW_DOWNLOAD
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=Path, help="replay recovered corridor lows into a separate output")
    parser.add_argument("--prefs", default="06,15,16,20,21")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--sources", type=Path, default=PINS)
    parser.add_argument("--base-sources", type=Path, default=belt.SOURCES)
    parser.add_argument("--rebuild", action="store_true", help="regenerate corridor and lot caches")
    parser.add_argument("--acquire", action="store_true", help="fetch GSI tiles only")
    args = parser.parse_args()
    if args.seeds:
        if args.out == OUT:
            parser.error("use a separate --out for recovered seeds")
        from snowrecon_honshu_mojgaps import replay

        save(args.out, replay(read(args.seeds)))
        return
    ALLOW_DOWNLOAD = args.acquire
    WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    prefs = set(args.prefs.split(","))
    base = read(args.base_sources)
    archives = {n[:5]: n for n in base if re.fullmatch(r"\d{5}-\d+-2026\.zip", n)}
    codes = sorted(c for c in archives if c[:2] in prefs)
    if not codes or {c[:2] for c in codes} != prefs:
        parser.error("provide a pinned base inventory with all requested prefectures")
    if args.out == OUT and (
        codes != sorted(belt.CODES) or args.sources != PINS or args.base_sources != belt.SOURCES
    ):
        parser.error("use a distinct --out for other inventories or subsets")
    if args.sources == PINS and args.base_sources != belt.SOURCES:
        parser.error("use a separate --sources for another inventory")
    # Scope the upstream helpers to the selected manifest for this CLI invocation.
    belt.CODES = sorted(archives)
    belt.PREFS = tuple(sorted(prefs))
    belt.region = lambda c: "chubu" if c[:2] in ("15", "16", "20", "21") else "tohoku"

    def depths(cells, edition):
        climate.CACHE = DIR
        hashes = {k[7:11]: v["sha256"] for k, v in base.items() if k.startswith(edition + "_")}
        cells = set(cells)
        missing = {cell[:4] for cell in cells} - hashes.keys()
        if missing:
            raise ValueError(f"unpinned {edition} meshes: {sorted(missing)}")
        return climate.load_mesh(cells, hashes, source=edition)

    belt.depth_table = depths
    if args.sources.exists() and read(args.sources)["base"] != str(args.base_sources):
        raise ValueError("inventory mismatch")
    if args.rebuild or any(not (WORK / (c + ".lotscan")).exists() for c in codes):
        for name, pin in base.items():
            if digest(DIR / name) != pin["sha256"]:
                raise ValueError(name)
        prepare(codes, archives)
        if not args.acquire:
            # Missing files must stop a cache-only rebuild before any network request.
            if not args.sources.exists():
                raise ValueError("use --acquire for initial DEM retrieval")
            for name in read(args.sources)["tiles"]:
                if not (DIR / name).exists():
                    raise FileNotFoundError(name)
        download_screens(codes)
        if not args.sources.exists():
            pin_mosaic(codes, args.sources, args.base_sources)
        verify(codes, args.sources)
        for code in codes:
            discover(code)
            cover(code)
            context_flags(code)
    else:
        verify(codes, args.sources, args.acquire)
    data = assemble(codes, args.acquire)
    if args.out == OUT:
        check(data, writing=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    packet_path(args.out).write_text(packet(data["rows"]))
    save(args.out, batch.inputs.stamped(str(OUT), data) if args.out == OUT else data)


if __name__ == "__main__":
    main()
