"""SnowRecon terrain discovery. Never retain AMX attributes."""

import argparse
import hashlib
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely as sh
import snowrecon_honshu as honshu
import snowrecon_japan as japan
import snowrecon_resorts as resorts
import snowrecon_routes as routes
import snowrecon_screen as screen
import snowrecon_snowline as climate
import snowrecon_terrain as terrain
from pyproj import Transformer
from scipy import ndimage as nd
from shapely.affinity import scale
from shapely.ops import transform
import snowrecon_parcels_src as parcels
from snowrecon_inputs import parcel_source, stamped

REGIONS = {
    "resort_belt": {
        "prefix": "RB",
        "radius": 25000,
        "anchors": ("niseko", "rusutsu", "furano", "kiroro"),
        "exclude": ("渡島", "檜山", "岩内町"),
    }
}
PRODUCT = "data/snowrecon_resort_belt.json"
DEM_TILES = set()
TARGET_VERSION = 3
TARGET_SCREENS = {
    "open": {"open"},
    "open_except_parcels": {"no_parcel", "parcel_unknown"},
    "unknown": {"unknown", "parcel_unknown"},
    "limit": {"limit"},
}


def resolve():
    import osmium

    path = routes.CACHE / "osm/hokkaido.osm.pbf"
    matches = [
        ({"w": "way", "r": "relation", "n": "node"}[o.type_str()], o.id)
        for o in osmium.FileProcessor(path).with_filter(
            osmium.filter.TagFilter(("landuse", "winter_sports"))
        )
        if any("キロロ" in t.v or "kiroro" in t.v.lower() for t in o.tags if t.k.startswith("name"))
    ]
    ref = resorts.kiroro(matches)
    return resorts.anchors({"kiroro": ref} if ref else {})[0]


def zone(g, radius):
    crs = f"+proj=aeqd +lat_0={g.centroid.y} +lon_0={g.centroid.x} +ellps=GRS80"
    project = Transformer.from_crs(6668, crs, always_xy=True).transform
    inverse = Transformer.from_crs(crs, 6668, always_xy=True).transform
    return transform(inverse, transform(project, g).buffer(radius, quad_segs=128))


def search_area(config, anchors, features):
    belt = sh.union_all(
        [zone(anchors[k], config["radius"]) for k in config["anchors"] if k in anchors]
    )
    parts = {}
    excluded = set()
    for f in features:
        p = f["properties"]
        key = ((p["N03_002"] or "").removesuffix("振興局").removesuffix("総合"), p["N03_004"])
        g = sh.geometry.shape(f["geometry"])
        if not belt.intersects(g):
            continue
        if not all(key) or key in japan.LISTED or set(key).intersection(config["exclude"]):
            excluded.add(key[1])
            continue
        parts.setdefault(key[1], []).append(sh.make_valid(g).intersection(belt))
    return {name: sh.union_all(gs) for name, gs in sorted(parts.items())}, sorted(excluded)


def boundaries():
    if hashlib.sha256(japan.N03.read_bytes()).hexdigest() != japan.TABLE["n03"]["sha256"]:
        raise ValueError("N03 checksum")
    with zipfile.ZipFile(japan.N03) as archive:
        return json.loads(archive.read("N03-20260101_01.geojson"))["features"]


def mosaic(url, left, top, right, bottom, decode, *, offline=False):
    # Use the bounded resort cache instead of holding the entire belt in RAM.
    z = int(url(left, top).split("/")[-3])
    grid = np.full(((bottom - top + 1) * 256, (right - left + 1) * 256), np.nan, dtype=np.float32)

    def load(key):
        x, y = key
        if offline and not (resorts.CACHE / f"{z}-{x}-{y}.png").exists():
            raise FileNotFoundError("missing GSI tile")
        DEM_TILES.add((z, x, y))
        tile = resorts.tile(z, x, y)
        if tile is None and not (resorts.CACHE / f"{z}-{x}-{y}.png").exists():
            raise ValueError(f"GSI download failed {key}")
        if tile is not None:
            i, j = (y - top) * 256, (x - left) * 256
            grid[i : i + 256, j : j + 256] = tile

    with ThreadPoolExecutor(6) as pool:
        list(
            pool.map(load, ((x, y) for x in range(left, right + 1) for y in range(top, bottom + 1)))
        )
    return grid


def runs(z, mask):
    # Steepest descent, same D8 stopping rule as the terrain diagnostic.
    y, x = np.nonzero(mask)
    p = np.pad(z, 1, constant_values=np.nan)
    target = np.full(len(y), -1, np.int32)
    idx = np.full(p.shape, -1, np.int32)
    idx[y + 1, x + 1] = np.arange(len(y))
    best = np.zeros(len(y), "f")
    h = z[y, x]
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dy or dx):
                continue
            drop = (h - p[y + 1 + dy, x + 1 + dx]) / np.hypot(dx, dy)
            use = drop > best
            best[use] = drop[use]
            target[use] = idx[y[use] + 1 + dy, x[use] + 1 + dx]
    base = np.arange(len(y), dtype=np.int32)
    base[target >= 0] = target[target >= 0]
    while True:
        b = base[base]
        if np.array_equal(b, base):
            break
        base = b
    return y, x, h, target, base


def find_pods(z, inside, m, inv):
    dy, dx = np.gradient(z, m)
    angle = np.degrees(np.arctan(np.hypot(dx, dy)))
    del dx, dy
    labels, n = nd.label(inside & (angle >= 15) & (angle < 25))
    valid = np.zeros(n + 1, bool)
    for i, sl in enumerate(nd.find_objects(labels), 1):
        if sum(s.stop - s.start for s in sl) * m < 150:
            continue
        if np.ptp(z[sl][labels[sl] == i]) >= 150:
            valid[i] = True
    gentle = valid[labels]
    mask = inside & (angle >= 15) & (angle <= 35)
    pods, n = nd.label(mask)
    good = np.zeros(n + 1, bool)
    good[pods[gentle]] = True
    del labels, angle, gentle
    y, x, h, target, base = runs(z, good[pods])
    # Pointer doubling finds the end of each strictly descending chain.
    drops = h - h[base]
    seen = set()
    for j in np.argsort(-drops, kind="stable"):
        if drops[j] < 150:
            break
        pod = pods[y[j], x[j]]
        if pod in seen:
            continue
        seen.add(pod)
        path = []
        i = j
        while i >= 0:
            path.append([x[i] + 0.5, y[i] + 0.5])
            i = target[i]
        yield {
            "run": inv(np.array(path)).tolist(),
            "drop": round(float(drops[j]), 2),
            "base_m": round(float(h[base[j]]), 2),
            "top_m": round(float(h[j]), 2),
        }


def target_cells(path, kind):
    from snowrecon_inputs import GRID, TARGETS, cached_payload, dependencies, stamp
    data = json.loads(path.read_bytes())
    if data.pop("_inputs", None) != stamp(dependencies(TARGETS)):
        raise ValueError("stale scan targets")
    kinds = set(kind.split(","))
    if not kinds <= TARGET_SCREENS.keys():
        raise ValueError("invalid target kind")
    if (set(data) != {"version", "policy", "v2", *TARGET_SCREENS} or data["version"] != TARGET_VERSION
            or data["policy"] != "active"):
        raise ValueError("invalid scan targets")
    groups = cached_payload(GRID)["cells"]
    regions = {}
    for key in sorted(kinds):
        selected = {code: group["region"] for group in groups
                    if group["screen"] in TARGET_SCREENS[key] and group["active"] == "pass"
                    for code in group["codes"]}
        if any(not isinstance(c, str) or len(c) != 8 or not c.isascii() or not c.isdigit()
               or max(c[4:6]) > "7" for c in selected):
            raise ValueError("invalid target codes")
        if sorted(selected) != data[key]:
            raise ValueError("targets differ from the active grid")
        regions.update(selected)
    return regions


def target_areas(areas, codes):
    # Keep a one-cell halo for return lines. Only bases in selected cells count.
    mask = sh.union_all([scale(climate.mesh_cell(k), 3, 3) for k in sorted(codes)])
    clipped = {name: area.intersection(mask) for name, area in areas.items()}
    return {name: area for name, area in clipped.items() if area.area > 0}


def discover(areas, targets=None):
    rows = []
    for name, g in areas.items():
        pods = []
        for part in ([g] if targets is None else sh.get_parts(g)):
            if part.area <= 0:
                continue
            z, inside, m, _, _, inv, _ = terrain.elevation_grid(part, stitch=mosaic, allow_voids=True)
            pods.extend(p for p in find_pods(z, inside, m, inv) if targets is None
                        or climate.mesh_code(*p["run"][-1][::-1]) in targets)
        print(name, len(pods), flush=True)
        rows.extend(dict(p, town=name) for p in pods)
    return rows


def corridor(run):
    # For marker diagnostics only. This strip is never a parcel boundary.
    line = sh.LineString(run)
    sx = 111320 * np.cos(np.radians(line.centroid.y))
    local = scale(line, sx, 110540, origin=(0, 0))
    return scale(local.buffer(30), 1 / sx, 1 / 110540, origin=(0, 0))


REASONS = ("ok", "no_tiles", "window_truncated", "gap", "partial")


def osm_strips(rows, *, pbf=None):
    """Keep only nearby linework, including tracks ineligible for road access."""
    if not rows:
        return {}
    import osmium

    windows = sh.STRtree([sh.LineString(p["run"]).envelope.buffer(0.0002) for p in rows.values()])
    ids = list(rows)
    strips = {i: [] for i in ids}
    ways = (
        osmium.FileProcessor(pbf or routes.CACHE / "osm/hokkaido.osm.pbf")
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("highway", "waterway"))
    )
    for way in ways:
        if way.tags.get("highway") in routes.ROADS | {"track", "service", "living_street"}:
            kind = "road"
        elif way.tags.get("waterway") in {"river", "stream", "canal", "drain", "ditch"}:
            kind = "waterway"
        else:
            continue
        if len(way.nodes) >= 2:
            line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
            for j in windows.query(line, predicate="intersects"):
                strips[ids[j]].append((kind, line))
    return strips


def matched_geometry(line, fetched):
    # Buffered MVT fragments of the same parcel overlap across tile seams.
    # Never follow a neighbour merely sharing a boundary.
    pieces = [
        (k, part)
        for k, features in fetched.items()
        for g in features
        for part in sh.get_parts(g)
        if not part.is_empty
    ]
    index = sh.STRtree([g for _, g in pieces])
    seen = set(index.query(line, predicate="intersects"))
    todo = list(seen)
    while todo:
        key, g = pieces[todo.pop()]
        for j in index.query(g):
            other, h = pieces[j]
            if j not in seen and other != key and substantial_overlap(g, h):
                seen.add(j)
                todo.append(j)
    return sh.union_all([pieces[j][1] for j in sorted(seen)])


def fetch_lot(line, *, load_tile=None):
    load_tile = load_tile or honshu.fude
    keys = honshu.tiles(line.buffer(0.004))
    fetched = {}
    for _ in range(4):
        if len(keys) > 36:
            break
        for key in sorted(keys - fetched.keys()):
            fetched[key] = load_tile(key)
        lot = matched_geometry(line, fetched)
        if lot.is_empty:
            return None, "partial" if any(fetched.values()) else "no_tiles"
        extent = honshu.tiles(lot.buffer(0.00001))
        if extent <= fetched.keys():
            return lot, "ok"
        keys |= extent
    return None, "window_truncated"


def assess(line, lot, strips):
    c = line.centroid

    def metres(g):
        return resorts.to_m(g, c.y, c.x)

    parts = list(sh.get_parts(lot))
    links = [set() for _ in parts]
    for i, part in enumerate(parts):
        for j in range(i):
            if part.intersects(parts[j]):
                links[i].add(j)
                links[j].add(i)

    # Compute differences before projection so shared edges remain exact.
    # Only OSM linework gets a proximity mask. Never modify the lot.
    gaps = [g for g in sh.get_parts(line.difference(lot)) if not g.is_empty]
    masks = [(kind, metres(g).buffer(10)) for kind, g in strips] if gaps else []
    mapped = sh.union_all([mask for _, mask in masks])
    bases = []
    total = 0
    for gap in gaps:
        segment = metres(gap)
        total += segment.length
        if not mapped.covers(segment):
            bases.append("short" if segment.length <= 30 else "unexplained")
            continue
        bases.extend(kind for kind, mask in masks if mask.intersects(segment))
        # Only a mapped crossing may connect otherwise separate polygons.
        if len(gap.boundary.geoms) == 2:
            a, b = gap.boundary.geoms
            for i, part in enumerate(parts):
                if part.distance(a) < 1e-10:
                    for j, other in enumerate(parts):
                        if other.distance(b) < 1e-10:
                            links[i].add(j)
                            links[j].add(i)
    seen = set()
    todo = [0]
    while todo:
        i = todo.pop()
        seen.add(i)
        todo.extend(links[i] - seen)
    if total > 0.05 * metres(line).length or "unexplained" in bases:
        reason = "gap"
    elif (
        not lot.covers(sh.Point(line.coords[0]))
        or resorts.to_m(lot, lot.centroid.y, lot.centroid.x).area > 5_000_000
        or len(seen) != len(parts)
        or not all(g.intersects(line) for g in parts)
    ):
        reason = "partial"
    else:
        reason = "ok"
    return {"reason": reason, "gap_m": round(total, 3), "gap_basis": sorted(set(bases))}


def parcel(run, strips=()):
    line = sh.LineString(run)
    lot, reason = fetch_lot(line)
    if lot is None:
        return None, {"reason": reason}
    result = assess(line, lot, strips)
    return (lot if result["reason"] == "ok" else None), result


def substantial_overlap(g, h):
    # Reject quantization slivers between adjacent lots. Require area/perimeter
    # greater than one z14 MVT grid step (4096 units per tile).
    overlap = g.intersection(h)
    return overlap.area > overlap.length * (360 / 2**26)


def qualified(gate):
    return bool(
        gate and gate.get("base_clear") is True and gate.get("doyu_basis") == "municipality-absent"
    )


def assign_ids(rows, prefix, previous=None):
    def key(p):
        x, y = p["run"][0]
        return climate.mesh_code(y, x), p["area_m2"], x, y

    ordered = sorted(rows, key=key)
    if not previous:
        return {f"{prefix}-{i:03d}": p for i, p in enumerate(ordered, 1)}
    by_top = {tuple(p["run"][0]): p for p in ordered}
    if len(by_top) != len(ordered):
        raise ValueError("duplicate slope top")
    result = {}
    for pid, old in previous.items():
        top = tuple(old["run"][0])
        if top not in by_top:
            raise ValueError("Published terrain marker changed: " + pid)
        result[pid] = by_top.pop(top)
    for p in by_top.values():
        result[f"{prefix}-{len(result) + 1:03d}"] = p
    return result


def snow_roads(areas, rows, targets=None):
    regions = json.loads((japan.ROOT / "data/snowrecon_snowline.json").read_bytes())["regions"]
    counts = {
        name: dict(
            searched=1,
            pods=0,
            snow=0,
            road=0,
            fude=0,
            clear=0,
            published=0,
            **dict.fromkeys(REASONS, 0),
        )
        for name in areas
    }
    codes = [climate.mesh_code(*p["run"][-1][::-1]) for p in rows]
    cm = climate.load_mesh(set(codes), climate.mesh()["sha256"])
    snow = {}
    for i, (p, code) in enumerate(zip(rows, codes)):
        stats = counts[p["town"]]
        stats["pods"] += 1
        # The Furano search polygon lies wholly east of 142°E, the other three west.
        region = "Kamikawa" if p["run"][-1][0] > 142 else "Shiribeshi"
        policy = "v1"
        if targets is not None:
            region = targets[code]
            policy = climate.floor_policy(region)
        basis, threshold, se = climate.floor_fields(regions[region])[policy]
        if basis != "mesh_cm":
            raise ValueError("resort belt scans require a mesh floor")
        if climate.verdict(cm.get(code), threshold, se) == "pass":
            stats["snow"] += 1
            snow[i] = dict(
                p,
                region=region,
                mesh_code=code,
                plot_mesh_cm=cm[code],
                mesh_cm_star=threshold,
                mesh_se_cm=se,
            )
    starts = routes.road_points(
        {i: sh.Point(p["run"][-1]).buffer(0.0000001) for i, p in snow.items()},
        regions=("hokkaido",),
        context={},
    )
    near = {i: p for i, p in snow.items() if i in starts and starts[i]["distance_m"] <= 2000}
    print("Road candidates", len(near), flush=True)
    return counts, near, starts


def funnel(areas, rows, targets=None):
    counts, near, starts = snow_roads(areas, rows, targets)
    lots = {}
    strips = osm_strips(near)
    with ThreadPoolExecutor(5) as pool:
        matches = pool.map(parcel, (p["run"] for p in near.values()), (strips[i] for i in near))
        for i, (lot, resolution) in zip(near, matches):
            p = near[i]
            stats = counts[p["town"]]
            stats["road"] += 1
            stats[resolution["reason"]] += 1
            p["resolution"] = resolution
            stats["fude"] += int(lot is not None)
            p.update(marker=lot is None, road=starts[i])
            lots[i] = corridor(p["run"]) if lot is None else lot
    # Recheck saved marker corridors independently if their newly resolved
    # parcel fails. Never grant the parcel the corridor's forest clearance.
    existing = japan.ROOT / PRODUCT
    saved = json.loads(existing.read_bytes())["plots"] if existing.exists() else {}
    tops = {tuple(p["run"][0]) for p in saved.values() if p["marker"]}
    fallback = {
        i: corridor(p["run"])
        for i, p in near.items()
        if not p["marker"] and tuple(p["run"][0]) in tops
    }
    gates = screen.forests(lots) if lots else {}
    marker_gates = screen.forests(fallback) if fallback else {}
    results = []
    for i, lot in lots.items():
        p = near[i]
        inside = areas[p["town"]].covers(lot)
        print(i, p["town"], p["resolution"], "inside", inside, gates[i], flush=True)
        p["parcel_clear"] = None if p["marker"] else qualified(gates[i])
        if not qualified(gates[i]) or not inside:
            if (
                i not in fallback
                or not qualified(marker_gates[i])
                or not areas[p["town"]].covers(fallback[i])
            ):
                continue
            lot = fallback[i]
            p["marker"] = True
        counts[p["town"]]["clear"] += 1
        p.update(
            area_m2=round(resorts.to_m(lot, lot.centroid.y, lot.centroid.x).area), base_clear=True
        )
        results.append((p, lot))
    return counts, results


RDCL_URL = "https://cyberjapandata.gsi.go.jp/xyz/experimental_rdcl/{}.geojson"


def public_rdcl(p):
    # 市区町村道等 is a mixed class. Do not infer dedication from width.
    return (p.get("rdCtg") in {"国道", "都道府県道", "市町村道"}
            and p.get("state") in {"通常部", "橋・高架", "トンネル"}
            and not p.get("lfSpanTo"))


def road_tile(key):
    from urllib.error import HTTPError
    from urllib.request import urlopen
    cache = routes.CACHE / "gsi_rdcl" / (key + ".geojson")
    if cache.exists():
        return cache.read_bytes()
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(RDCL_URL.format(key), timeout=30) as response:
            raw = response.read()
        if json.loads(raw)["type"] != "FeatureCollection":
            raise ValueError(key)
    except HTTPError as exc:
        if exc.code != 404:
            raise
        raw = b""  # sparse layer, record absence explicitly
    cache.write_bytes(raw)
    return raw


def gsi_road_index(mask, *, manifest=None):
    import snowrecon_core as core
    from snowrecon_inputs import ROOT, RDCL
    expected = json.loads((ROOT / RDCL).read_bytes()) if (ROOT / RDCL).exists() else {}
    keys = set()
    for part in sh.get_parts(mask):
        west, south, east, north = part.bounds
        left, top = map(int, core.tile_xy(north, west, 16))
        right, bottom = map(int, core.tile_xy(south, east, 16))
        keys.update(f"16/{x}/{y}" for x in range(left, right+1) for y in range(top, bottom+1))
    lines, metadata = [], {}
    with ThreadPoolExecutor(6) as pool:
        for key, raw in zip(sorted(keys), pool.map(road_tile, sorted(keys))):
            digest = hashlib.sha256(raw).hexdigest() if raw else "404"
            if expected.get(key, digest) != digest:
                raise ValueError("changed GSI road tile " + key)
            if manifest is not None:
                manifest[key] = digest
            for feature in json.loads(raw)["features"] if raw else ():
                p = feature["properties"]
                if public_rdcl(p) and feature["geometry"]["type"] == "LineString":
                    metadata[len(lines)] = dict(rdCtg=p["rdCtg"], rnkWidth=p["rnkWidth"],
                                                state=p["state"], tile=key, sha256=digest)
                    lines.append(sh.geometry.shape(feature["geometry"]))
    tree = sh.STRtree(lines)
    tree.rdcl = metadata
    return tree


def combined_roads(osm, gsi):
    tree = sh.STRtree([*osm.geometries, *gsi.geometries])
    tree.rdcl = {len(osm.geometries)+i: m for i, m in gsi.rdcl.items()}
    return tree


def road_index(*, classes=None, pbf=None, mask=None, sources=("osm",), manifest=None):
    if "gsi" in sources:
        gsi = gsi_road_index(mask, manifest=manifest)
        osm = road_index(classes=classes, pbf=pbf, mask=mask) if "osm" in sources else None
        if classes is not None:
            classes.extend(m["rdCtg"] for m in gsi.rdcl.values())
        return combined_roads(osm, gsi) if osm is not None else gsi
    import osmium

    ways = (
        osmium.FileProcessor(pbf or routes.CACHE / "osm/hokkaido.osm.pbf")
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in routes.ROADS]))
    )
    lines = []
    for way in ways:
        if routes.eligible(way.tags) and len(way.nodes) >= 2:
            line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
            if mask is not None and not mask.intersects(line):
                continue
            lines.append(line)
            if classes is not None:
                classes.append(way.tags["highway"])
    return sh.STRtree(lines)


def slope_tiles(area, roads):
    """Test steep cell centres against the public road network in DEM metres."""
    z, inside, m, _, _, inverse, project = terrain.elevation_grid(
        area, stitch=mosaic, allow_voids=True
    )
    dy, dx = np.gradient(z, m)
    steep = inside & (np.hypot(dx, dy) >= np.tan(np.radians(15)))
    del dy, dx
    lines = roads.geometries.take(roads.query(area.envelope.buffer(0.03)))
    index = sh.STRtree(sh.transform(lines, project))
    # z14 tiles span 512 z15 pixels, aligned to the global grid.
    offset = np.rint(project(np.array([[-180.0, 0.0]]))[0]).astype(int) % 512
    keys = set()
    for y in range(offset[1] - 512, len(z), 512):
        for x in range(offset[0] - 512, z.shape[1], 512):
            j, i = max(y, 0), max(x, 0)
            r, c = np.nonzero(steep[j : y + 512, i : x + 512])
            if not len(r):
                continue
            window = sh.box(i, j, x + 512, y + 512)
            if not len(index.query(window, predicate="dwithin", distance=2000 / m)):
                continue
            xy = np.column_stack((c + i + 0.5, r + j + 0.5))
            # A sparse witness usually suffices. Exhaust the remainder on a miss.
            for samples in (xy[::256], xy):
                if len(
                    index.query(sh.multipoints(samples), predicate="dwithin", distance=2000 / m)
                ):
                    keys.update(honshu.tiles(sh.Point(inverse(xy[:1])[0])))
                    break

    return keys


def tile_budget(candidates, adjacent=None):
    keys = set.union(*candidates.values())
    print("Eligible tiles", len(keys), "overflow", max(0, len(keys) - 400), flush=True)
    if len(keys) > 400:
        if adjacent is None:
            raise ValueError("partial pod windows required")
        candidates = {n: ks & adjacent.get(n, set()) for n, ks in candidates.items()}
        keys = set.union(*candidates.values())
        print("Pod-adjacent tiles", len(keys), "overflow", max(0, len(keys) - 400), flush=True)
    selected = set(sorted(keys)[:400])
    return {name: tiles & selected for name, tiles in candidates.items()}


def components(geoms, edges):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    n = len(geoms)
    graph = (
        coo_matrix((np.ones(len(edges)), tuple(zip(*edges))), shape=(n, n))
        if edges
        else coo_matrix((n, n))
    )
    groups = {}
    for i, label in enumerate(connected_components(graph, directed=False)[1]):
        groups.setdefault(label, []).append(geoms[i])
    return list(groups.values())


def clear_islands(tiles, a13, strips, *, area=None, window=None, units=None):
    """Join buffered seam duplicates before screening. Never add gap geometry."""
    pieces = [(k, g) for k, features in tiles.items() for g in features if not g.is_empty]
    geoms = [g for k, g in pieces]
    i, j = sh.STRtree(geoms).query(geoms, predicate="intersects") if geoms else ([], [])
    seams = [
        (a, b)
        for a, b in zip(i, j)
        if a < b and pieces[a][0] != pieces[b][0] and substantial_overlap(geoms[a], geoms[b])
    ]
    clear = []
    count = 0
    for group in components(geoms, seams):
        g = sh.union_all(group)
        if area is not None and (
            not area.covers(g) or not honshu.tiles(g.buffer(0.00001)) <= tiles.keys()
        ):
            continue
        if window is not None and not window.intersects(g):
            continue
        count += 1
        if not any(
            g.intersection(a13.geometries[j]).area > 0 for j in a13.query(g, predicate="intersects")
        ):
            clear.append(g)
    if not clear:
        return [], count, 0
    centre = sh.total_bounds(clear)
    factors = units or np.array([111320 * np.cos(np.radians((centre[1] + centre[3]) / 2)), 110540])
    local = sh.transform(np.array(clear), lambda xy: xy * factors)
    lines = sh.STRtree([sh.transform(g, lambda xy: xy * factors) for g in strips])
    edges = []
    for i, j in zip(*sh.STRtree(local).query(local, predicate="dwithin", distance=30)):
        if i >= j:
            continue
        gap = sh.shortest_line(local[i], local[j])
        if gap.length:
            nearby = lines.geometries.take(lines.query(gap, predicate="dwithin", distance=10))
            if not len(nearby) or not sh.union_all(sh.buffer(nearby, 10)).covers(gap):
                continue
        edges.append((i, j))
    return (
        [(sh.union_all(group), len(group)) for group in components(clear, edges)],
        count,
        len(clear),
    )


def island_terrain(island, *, stitch=mosaic):
    samples = terrain.elevation_grid(island, stitch=stitch)
    if samples is None or not samples[1].any():
        return None
    z, inside = samples[:2]
    if np.ptp(z[inside]) < 150:
        return None
    metrics, _ = terrain.diagnose(*samples[:4])
    base, point = terrain.minimum(island, samples)
    y, x = np.unravel_index(np.argmax(np.where(inside, z, -np.inf)), z.shape)
    top = float(z[y, x])
    summit = samples[5](np.array([[x + 0.5, y + 0.5]]))[0].tolist()
    return dict(
        run=[summit, point],
        base_m=round(base, 2),
        top_m=round(top, 2),
        drop=round(top - base, 2),
        terrain=metrics,
    )


def forest_index(bounds):
    import snowrecon_forest as forest

    path = japan.CACHE / forest.ZIPS["Hokkaido"]
    return sh.STRtree(
        [
            g
            for kind in ("kokuyu", "hoan")
            for g in forest.load_kind(path, kind, bounds, simplify=False)
        ]
    )


def island_rows(areas, selected, windows, counts):
    keys = sorted(set.union(*selected.values()))
    if not keys:
        return
    with ThreadPoolExecutor(5) as pool:
        tiles = dict(zip(keys, pool.map(honshu.fude, keys)))
    bounds = {
        n: sh.box(*sh.total_bounds([g for key in ks for g in tiles[key]]))
        for n, ks in selected.items()
        if any(tiles[k] for k in ks)
    }
    if not bounds:
        return
    a13 = forest_index(sh.union_all(list(bounds.values())))
    strips = osm_strips({n: dict(run=g.exterior.coords) for n, g in bounds.items()})
    for name in bounds:
        stats = counts[name]
        islands, stats["parcels"], stats["clear"] = clear_islands(
            {k: tiles[k] for k in sorted(selected[name])},
            a13,
            [g for _, g in strips[name]],
            area=areas[name],
            window=windows.get(name),
        )
        stats["islands"] = len(islands)
        for lot, size in islands:
            p = island_terrain(lot)
            if p is None:
                continue
            stats["relief"] += 1
            metrics = p.pop("terrain")
            if metrics["steep_sustained"] or metrics["return_15_25_m"] < 150:
                continue
            stats["terrain"] += 1
            yield dict(p, town=name, parcel_count=size, origin="parcel_first"), lot
        print(name, stats, flush=True)


def partial_windows(areas):
    """Replay Run 36 from cached geometry only. Never expand the parcel download budget."""

    def cached(key):
        path = parcels.tile_path(honshu.CACHE, key)
        if not path.exists():
            raise FileNotFoundError("Run the pod scan first to cache Run 36 geometry")
        return honshu.fude(key)

    _, near, _ = snow_roads(areas, discover(areas))
    strips = osm_strips(near)
    windows = {}
    for i, p in near.items():
        line = sh.LineString(p["run"])
        lot, reason = fetch_lot(line, load_tile=cached)
        if lot is not None:
            reason = assess(line, lot, strips[i])["reason"]
        if reason == "partial":
            # Run 36 also says partial when nearby tiles have fude but none touch.
            seed = lot if lot is not None else line
            windows.setdefault(p["town"], []).append(zone(seed, 1000))
    print("Partial pods", sum(map(len, windows.values())), flush=True)
    return {name: sh.union_all(gs) for name, gs in windows.items()}


def parcel_first(areas, targets=None, *, boundaries=None):
    roads = road_index()
    candidates = {name: slope_tiles(g, roads) for name, g in areas.items()}
    del roads
    eligible = len(set.union(*candidates.values()))
    windows = partial_windows(areas) if eligible > 400 else {}
    adjacent = {
        n: {key for g in sh.get_parts(w) for key in honshu.tiles(g)} for n, w in windows.items()
    }
    selected = tile_budget(candidates, adjacent)
    counts = {
        n: dict(
            eligible=len(candidates[n]),
            tiles=len(ks),
            parcels=0,
            clear=0,
            islands=0,
            relief=0,
            terrain=0,
            snow=0,
            road=0,
            gate=0,
            published=0,
        )
        for n, ks in selected.items()
    }
    # Restrict tile discovery to the target halo, never clip parcel containment to it.
    rows = list(island_rows(boundaries if boundaries is not None else areas, selected, windows, counts))
    if targets is not None:
        rows = [(p, g) for p, g in rows if climate.mesh_code(*p["run"][-1][::-1]) in targets]
    snow_counts, near, starts = snow_roads(areas, [p for p, g in rows], targets)
    for name in areas:
        counts[name]["snow"] = snow_counts[name]["snow"]
    lots = {i: rows[i][1] for i in near}
    gates = screen.forests(lots, adjacency=True) if lots else {}
    results = []
    for i, p in near.items():
        stats = counts[p["town"]]
        stats["road"] += 1
        if not qualified(gates[i]):
            continue
        stats["gate"] += 1
        g = lots[i]
        p.update(
            road=starts[i],
            marker=False,
            base_clear=True,
            parcel_clear=True,
            resolution={"reason": "ok"},
            doyu_basis=gates[i]["doyu_basis"],
            skithru=gates[i]["skithru"],
            area_m2=round(resorts.to_m(g, g.centroid.y, g.centroid.x).area),
        )
        results.append((p, g))
    return dict(eligible=eligible, tiles=len(set.union(*selected.values())), funnel=counts), results


def resort_view(lot, anchors):
    used = set()
    c = lot.centroid
    edges = {
        k: resorts.to_m(v.boundary, c.y, c.x).distance(sh.Point(0, 0)) / 1000
        for k, v in anchors.items()
        if k != "yotei"
    }
    name = min(edges, key=edges.get)
    targets = [name]
    summit = anchors["yotei"]
    if resorts.GEOD.inv(c.x, c.y, summit.x, summit.y)[2] <= 40000:
        targets.append("yotei")
    observer = resorts.highest(lot, used)
    margins = {}
    for key in targets:
        peak = (
            resorts.yotei_peak(summit, used)
            if key == "yotei"
            else resorts.highest(anchors[key], used)
        )
        value = (
            resorts.clearance(observer, peak, lambda x, y: resorts.elevation(x, y, used))
            if observer and peak
            else None
        )
        margins[key] = round(value, 4) if value is not None else None
    views = [k for k, v in margins.items() if v is not None and v > 0]
    return dict(
        resort=name,
        resort_km=round(edges[name], 4),
        view_targets=views or (None if None in margins.values() else []),
        view_clear_m=margins,
    )


def diagnostics(p, lot, anchors):
    import snowrecon_tbar as tbar

    terrain_row, masks = terrain.grid(lot)
    road = p["road"]
    route = routes.calculate(lot, road["point"]) or {"cat": None, "tracked": None}
    paths = {key: r.pop("path") for key, r in route.items() if r and "path" in r}
    cat = (route.get("cat") or {}).get("feasible")
    access = paths["cat"][-1] if cat else road["point"]
    lift, line = tbar.calculate(lot, access, None)
    p.update(
        **resort_view(lot, anchors),
        terrain=dict(terrain_row, has_lines=bool(masks), has_tbar=line is not None),
        lift=lift,
        routes=route,
    )
    return {"lines": masks, "tbar": line, "paths": paths}


def cached_assembly(lot, *, source=None):
    # Publication and offline verification must never request additional tiles.
    return {
        key: parcels.cached(honshu.CACHE, key, source=source)
        for key in sorted(honshu.tiles(lot.buffer(0.00001)))
    }


def neighbors(lot):
    clip = lot.buffer(0.002)
    edges = [
        g.boundary.intersection(clip)
        for features in cached_assembly(lot).values()
        for g in features
        if g.intersects(clip)
    ]
    lines = sh.MultiLineString(
        [g for g in sh.get_parts(sh.union_all(edges)) if g.geom_type == "LineString"]
    )
    return dict(
        type="FeatureCollection",
        features=[
            dict(type="Feature", properties={"forest": False}, geometry=sh.geometry.mapping(lines))
        ],
    )


def publish(config, anchors, excluded, counts, results, *, islands=False):
    from snowrecon_shard import encode

    folder = japan.ROOT / "docs/snowrecon_belt"
    folder.mkdir(exist_ok=True)
    existing = japan.ROOT / PRODUCT
    old = json.loads(existing.read_bytes()) if existing.exists() else {}
    previous = old.get("plots", {})
    preserved = {
        pid: p for pid, p in previous.items() if (p.get("origin") == "parcel_first") != islands
    }
    results = results + [(p, None) for p in preserved.values()]
    rows = assign_ids([p for p, g in results], config["prefix"], previous)
    shapes = {tuple(p["run"][0]): g for p, g in results}
    outlines = []
    shards = {}
    linework = {}
    for pid, p in rows.items():
        if pid in preserved:
            continue
        geom = shapes[tuple(p["run"][0])]
        if not p["marker"]:
            outlines.append(
                {
                    "type": "Feature",
                    "properties": {"id": pid, "label": pid, "deck": "resort-belt"},
                    "geometry": sh.geometry.mapping(geom),
                }
            )
        if islands:
            linework[pid] = encode(neighbors(geom))
        overlay = diagnostics(p, geom, anchors)
        if p["resort_km"] > config["radius"] / 1000:
            raise ValueError("outside resort belt")
        shards[pid] = encode(overlay)
        p["overlay_sha256"] = hashlib.sha256(shards[pid]).hexdigest()
        (counts["funnel"] if islands else counts)[p["town"]]["published"] += 1
    refs = {k: v[1] for k, v in resorts.ANCHORS.items()}
    if "kiroro" in anchors:
        refs["kiroro"] = 1081650641
    product = stamped(
        PRODUCT,
        {
            "anchors": refs,
            "excluded": excluded,
            "funnel": old["funnel"] if islands else counts,
            "plots": rows,
        },
    )
    if islands or "parcel_first" in old:
        product["parcel_first"] = counts if islands else old["parcel_first"]
    raw = json.dumps(product, ensure_ascii=False, allow_nan=False, indent=1) + "\n"
    plots = japan.ROOT / "docs/snowrecon_plots.geojson"
    bundle = json.loads(plots.read_bytes())
    others = [
        f
        for f in bundle["features"]
        if f["properties"]["deck"] != "resort-belt" or f["properties"]["id"] in preserved
    ]
    if outlines or len(others) != len(bundle["features"]):
        bundle["features"] = others + outlines
        plots.write_text(
            json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        )
    for pid, data in linework.items():
        (folder.parent / "snowrecon_neighbors" / f"{pid}.geojson").write_bytes(data)
    for pid, data in shards.items():
        (folder / f"{pid}.json").write_bytes(data)
    (japan.ROOT / PRODUCT).write_text(raw)
    print("Published", list(rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("region", choices=REGIONS, nargs="?")
    parser.add_argument("--mode", choices=("pod_first", "parcel_first"), default="pod_first")
    # Dry runs skip publish() but still fetch and cache tiles as usual.
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--targets", type=Path, help="active opportunity scan targets")
    parser.add_argument("--open-kind", default="open",
                        help="comma-separated target kinds: " + ", ".join(TARGET_SCREENS))
    parser.add_argument("--landuse-cache", type=Path, help="Measure final scan outlines after publication")
    args = parser.parse_args()
    if args.region is None:
        if not args.targets or not args.dry_run or args.mode != "parcel_first":
            parser.error("region required except for a parcel-first target diagnostic")
        from snowrecon_batch import diagnostic
        return diagnostic(args.targets, args.open_kind.split(","))
    source = parcel_source()
    if source["name"] != "amx2024" and not args.dry_run:
        parser.error("comparison sources require --dry-run")
    print("Parcel source", source, flush=True)
    config = REGIONS[args.region]
    resorts.CACHE.mkdir(parents=True, exist_ok=True)
    honshu.CACHE.mkdir(parents=True, exist_ok=True)
    anchors = resolve()
    areas, excluded = search_area(config, anchors, boundaries())
    print("Excluded", excluded, flush=True)
    islands = args.mode == "parcel_first"
    DEM_TILES.clear()
    codes = target_cells(args.targets, args.open_kind) if args.targets else None
    search = areas if codes is None else target_areas(areas, codes)
    if codes is not None:
        print("Targets", args.open_kind, len(codes), "intersecting municipalities", len(search))
        if not search:
            parser.error("no target cells in the search area")
        # Test whole parcel containment against the original municipal mask.
        areas = {name: areas[name] for name in search}
    counts, results = (parcel_first(search, codes, boundaries=areas) if islands
                       else funnel(areas, discover(search, codes), codes))
    print("Unique DEM tile requests", len(DEM_TILES), flush=True)
    if args.dry_run:
        print("Cleared base meshes", sorted(p["mesh_code"] for p, _ in results))
        print(json.dumps(dict(source=source, funnel=counts), ensure_ascii=False))
        return
    publish(config, anchors, excluded, counts, results, islands=islands)
    if args.landuse_cache:
        import snowrecon_landuse
        snowrecon_landuse.publish(args.landuse_cache)
    else:
        print("Run python3 scripts/snowrecon_landuse.py before merge.")


if __name__ == "__main__":
    main()
