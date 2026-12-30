"""Run 114. Survey Furano AMX footprints without a cadastral lookup or a policy change."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import shapely as sh
import snowrecon_view_clear_dem1a as native
import snowrecon_backlog_105 as prev
from snowrecon_backlog_105 import view, b, c, inputs, fringe, require, resorts, old
from snowrecon_fringe_g02_22 import bst

TOWNS = "美瑛町 上富良野町 富良野市 中富良野町 南富良野町 占冠村".split()
URL = inputs.PARCEL_SOURCES["amx2024"]["url"]
CAP = 2500
AMX_LIMIT = 300_000_000
CACHE = native.CACHE / "amx114"
PINS = {
    "fewlot": (
        "842185dcd84e4ffd0cde048795d2e6d54ef82c62",
        "fdbd2bc230e8af7005456b4e02ffb4cf049e1585a34368da1883ecdd454015bd",
    ),
    "lot_min": (
        "fcc8e22f8a868d952c70e6213214f615f44d1b79",
        "0fccc30c8e46d601757c32b0c7c6cc1844750f8510138c1daf85844ac5dc1ccf",
    ),
}


def allowed(url):
    require(url == URL or prev.GSI.fullmatch(url), "network denied")


@contextmanager
def guarded():
    with old.guarded(view), patch.object(view, "allowed", allowed):
        yield


def scope():
    snow = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    lift = b.read(inputs.DECISION_PROOF)["lifts"]["furano"]["point"]
    cells = {}
    for code, v in snow["cells"].items():
        if v[0] not in TOWNS or "pass" not in (v[5], v[8]):
            continue
        require(v[1] == "Kamikawa", "region")
        centre = b.cell(code).centroid
        cells[code] = dict(
            town=v[0],
            version="v1" if v[5] == "pass" else "v2",
            cm=v[3],
            km=b.core.hav_km((centre.y, centre.x), lift[::-1]),
        )
    return dict(sorted(cells.items(), key=lambda p: (p[1]["version"], p[1]["km"], p[0])))


def tile_keys(cells, z):
    keys = set()
    for code in cells:
        w, s, e, n = b.cell(code).bounds
        a, t = map(int, b.core.tile_xy(n, w, z))
        r, d = map(int, b.core.tile_xy(s, e, z))
        keys.update((x, y) for x in range(a, r + 1) for y in range(t, d + 1))
    return sorted(keys)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Archive:
    """One range per directory or compressed tile. Refuse redirects and partial reads."""

    def __init__(self):
        from pmtiles.reader import Reader

        self.reader = Reader(self.read)
        self.lock = threading.Lock()
        self.pins = {}
        self.header = self.read(0, 127)
        self.meta = self.reader.metadata()
        (layer,) = self.meta["vector_layers"]
        self.z = int(layer["minzoom"])
        require(
            layer["id"] == "fude"
            and self.z == self.reader.header()["min_zoom"] == 14
            and "筆ID" not in layer["fields"],
            "AMX schema",
        )
        self.root = CACHE / sha(
            self.header
            + self.reader.get_bytes(
                self.reader.header()["metadata_offset"], self.reader.header()["metadata_length"]
            )
        )
        self.root.mkdir(parents=True, exist_ok=True)
        self.size = sum(p.stat().st_size for p in CACHE.rglob("*") if p.is_file())
        require(self.size <= AMX_LIMIT, "AMX cache")

    @lru_cache(32)
    def read(self, offset, size):
        require(0 < size <= AMX_LIMIT and offset >= 0, "range")
        key = f"{offset}-{offset+size-1}"
        for i in range(4):
            view.space()
            try:
                req = urllib.request.Request(
                    URL, headers={"Range": "bytes=" + key, "Accept-Encoding": "identity"}
                )
                with urllib.request.urlopen(req, timeout=35) as r:
                    require(
                        r.status == 206
                        and r.geturl() == URL
                        and r.getheader("Content-Range", "").startswith("bytes " + key + "/"),
                        "AMX range",
                    )
                    raw = r.read(size + 1)
                require(len(raw) == size, "AMX length")
                return raw
            except (ValueError, OSError) as exc:
                if i == 3:
                    raise RuntimeError("AMX range unavailable") from exc
                time.sleep(2**i)

    def tile(self, xy):
        x, y = xy
        name = f"{self.z}-{x}-{y}"
        dest = self.root / name
        if dest.is_file():
            raw = dest.read_bytes()
        else:
            raw = self.reader.get(self.z, x, y) or b""
            with self.lock:
                view.space()
                require(self.size + len(raw) <= AMX_LIMIT, "AMX cache")
                self.size += len(raw)
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(raw)
                tmp.replace(dest)
        self.pins[name] = sha(raw) if raw else None
        return dest

    def fetch(self, cells):
        todo = tile_keys(cells, self.z)
        print("AMX", len(todo), "ranges", flush=True)
        with ThreadPoolExecutor(4) as pool:
            for i, _ in enumerate(pool.map(self.tile, todo), 1):
                if i % 100 == 0:
                    print("AMX", i, self.size, flush=True)
        return todo


def preflight():
    controls = inputs.cached_payload(inputs.BACKLOG_105)["preflight"]
    pins = {}
    for key in controls:
        raw = native.fetch(key)
        require(raw, "GSI preflight")
        pins[key] = sha(raw)
    require(len(pins) == 3, "preflight")
    print("GSI controls", list(pins), flush=True)
    return pins


def prior_products():
    out = []
    for name, (commit, h) in PINS.items():
        path = f"docs/snowrecon_{name}.json"
        local = inputs.ROOT / path
        raw = (
            local.read_bytes()
            if local.exists() and view.digest(local) == h
            else subprocess.check_output(
                ["git", "show", commit + ":" + path],
                cwd=inputs.ROOT,
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
            )
        )
        require(sha(raw) == h, "prior digest")
        out.append(json.loads(raw))
    policy = subprocess.check_output(
        ["git", "show", PINS["lot_min"][0] + ":scripts/snowrecon_lot_policy.json"],
        cwd=inputs.ROOT,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
    )
    require(json.loads(policy)["pitch_max_lots"] == 9, "pitch policy")
    return out


def excluded(external):
    shapes = {}

    def visit(x):
        if isinstance(x, dict):
            if x.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in x:
                g = sh.geometry.shape(x)
                if not g.is_empty:
                    shapes[c.digest(g)] = g if g.is_valid else g.buffer(0)
            else:
                for v in x.values():
                    visit(v)
        elif isinstance(x, list):
            for v in x:
                visit(v)

    visit(external)
    visit(b.read(inputs.BATCH)["plots"])
    for path in (
        inputs.CURRENT_CARDS,
        inputs.DECISIONS,
        inputs.RESUME,
        inputs.RANKOSHI_RESUME,
        inputs.WHOLELOT,
        inputs.NISEKO_SEARCH,
        inputs.FRINGE,
        inputs.FURANO_ROADS,
        inputs.LIFT_GROWTH,
        inputs.BACKLOG_106,
        inputs.BACKLOG_105,
        inputs.SKITHROUGH_PREVIEW,
        inputs.VIEW_CLEAR,
        inputs.CAPACITY_NEW_SITES,
        view.BOOK,
    ):
        visit(b.read(path))
    for site in b.read(inputs.TBAR_DECISION)["rows"].values():
        if site.get("map"):
            visit(site["map"].get("parcels"))
    return sh.STRtree(list(shapes.values()))


def fragments(path, xy, z):
    import mapbox_vector_tile
    from snowrecon_outlines import mvt_shape

    raw = path.read_bytes()
    if not raw:
        return
    layer = mapbox_vector_tile.decode(gzip.decompress(raw), default_options={"y_coord_down": True})[
        "fude"
    ]
    require(layer["extent"] == 4096, "scale")
    x, y = xy
    for ft in layer["features"]:
        # PMTiles feature IDs identify pieces within this snapshot only.
        fid = ft.get("id")
        require(fid, "missing tile feature id")
        shape = ft["geometry"]
        g = mvt_shape(shape, z, x, y)
        if g is None:
            continue
        a, t, r, d = sh.geometry.shape(shape).bounds
        neighbors = set()
        # Tippecanoe's 5px buffer at 4096 units is 80 units per side.
        for hit, key in (
            (a <= -80, (x - 1, y)),
            (t <= -80, (x, y - 1)),
            (r >= 4176, (x + 1, y)),
            (d >= 4176, (x, y + 1)),
        ):
            if hit:
                neighbors.add(key)
        yield fid, g, neighbors, tuple(ft["properties"].get(k) for k in ("地番区域", "地番"))


def assemble(archive, keys, area):
    parts = defaultdict(dict)
    refs = {}
    bad = set()
    visited = set()
    needed = defaultdict(set)
    todo = keys
    while todo:
        view.space()
        with ThreadPoolExecutor(4) as pool:
            for xy, path in zip(todo, pool.map(archive.tile, todo)):
                visited.add(xy)
                for fid, g, neighbors, ref in fragments(path, xy, archive.z):
                    if fid not in parts and not area.intersects(g):
                        continue
                    if refs.setdefault(fid, ref) != ref or not g.is_valid or xy in parts[fid]:
                        bad.add(fid)
                    parts[fid][xy] = g
                    needed[fid].update(neighbors)
        todo = sorted(set().union(*needed.values()) - visited)
        # Revisit buffered pieces first encountered before their in-scope neighbor.
        if not todo:
            break
    retry = set().union(*(needed[f] - parts[f].keys() for f in parts))
    for xy in sorted(retry):
        for fid, g, neighbors, ref in fragments(archive.tile(xy), xy, archive.z):
            if fid in parts and xy not in parts[fid]:
                if ref != refs[fid] or not g.is_valid:
                    bad.add(fid)
                parts[fid][xy] = g
                needed[fid].update(neighbors)
    lots = {}
    for fid, tiles in parts.items():
        if fid in bad or not needed[fid] <= tiles.keys():
            continue
        g = sh.union_all(list(tiles.values()))
        if g.is_valid and not g.is_empty and g.area > 0:
            lots[c.digest(g)] = g
    print("AMX footprints", len(parts), len(lots), len(visited), flush=True)
    return lots, dict(seen=len(parts), whole=len(lots), held=len(parts) - len(lots))


def layers(mask):
    roads = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: roads(mask=mask)):
        idx = b.layers(mask)
    trees, pins = view.road_index(idx[4])
    return idx, b.ski_index(), trees[1], pins


def inventory(cells, lots, idx, pistes, conflicts):
    codes = list(cells)
    tree = sh.STRtree([b.cell(k) for k in codes])
    bounds = defaultdict(list)
    for f in b.scan.boundaries():
        name = f["properties"]["N03_004"]
        if name in TOWNS:
            bounds[name].append(sh.make_valid(sh.geometry.shape(f["geometry"])))
    borders = {n: sh.union_all(bounds[n]) for n in TOWNS}
    for g in borders.values():
        sh.prepare(g)
    ids = sorted(lots)
    clear, _ = b.filter_lots([lots[i] for i in ids], *idx[:2])
    towns = {n: {} for n in TOWNS}
    skipped = Counter()
    for j in clear:
        key = ids[j]
        g = lots[key]
        hits = sorted(
            i
            for i in tree.query(g, predicate="intersects")
            if borders[cells[codes[i]]["town"]].covers(g)
        )
        if not hits:
            skipped["boundary"] += 1
            continue
        if any(g.relate_pattern(conflicts.geometries[p], "T********") for p in conflicts.query(g)):
            skipped["existing"] += 1
            continue
        if b.ski_overlap(g, pistes) or b.status(g, idx) not in ("none", "notice"):
            skipped["land"] += 1
            continue
        code = codes[hits[0]]
        towns[cells[code]["town"]][key] = code
    print("Clear", [(n, len(v)) for n, v in towns.items()], skipped, flush=True)
    cell_lots = {n: Counter() for n in TOWNS}
    clearset = set(clear)
    for j, i in enumerate(ids):
        g = lots[i]
        names = {cells[codes[k]]["town"] for k in tree.query(g, predicate="intersects")}
        for name in names:
            cell_lots[name]["intersecting"] += 1
            if j in clearset:
                cell_lots[name]["forest_farm_clear"] += 1
    return towns, dict(skipped, forest_farm=len(ids) - len(clear), by_cell_town=cell_lots)


def grow(groups, edges):
    return sorted(
        {
            tuple(sorted((*group, j)))
            for group in groups
            for i in group
            for j in edges[i]
            if j not in group
        }
    )


def graph(ids, lots, strips):
    keys = sorted(ids)
    edges = {k: set() for k in keys}
    for i, j in b.graph([lots[k] for k in keys], strips):
        edges[keys[i]].add(keys[j])
        edges[keys[j]].add(keys[i])
    return edges


def initial(edges):
    a = [(i,) for i in sorted(edges)]
    pairs = grow(a, edges)
    return a + pairs + grow(pairs, edges)


def preference(r):
    return r["lot_count"], r["version"], r["km"], r["lots"]


def ranking(s):
    clear = s["view"]["clear"]
    return (
        s["lot_count"],
        len(s["needs"]),
        *(t not in clear for t in ("yotei", "niseko", "rusutsu", "furano")),
        not s["snow_robust"],
        min(s["distances"].values()),
        s["cat_km_per_100m"],
        s["road_m"],
        s["steep"],
        s["fingerprint"],
    )


def best(r):
    return max(r.get("median") or 0, min(r.get("graded_3m") or 0, r.get("graded_5m") or 0))


def prefilter(town, ids, groups, lots, cells, roads, stats):
    if not groups:
        return []
    keys = sorted(ids)
    crs = b.core.local_crs(lots[keys[0]])
    projected = dict(zip(keys, b.core.to_metres([lots[k] for k in keys], crs)))
    areas = {k: g.area for k, g in projected.items()}
    road = {}
    order = {k: i for i, k in enumerate(cells)}
    batch = []
    for j, group in enumerate(groups):
        if j % 250 == 0:
            view.space()
        k = len(group)
        s = stats[town][k - 1]
        s["connected"] += 1
        if sum(areas[i] for i in group) < 30000:
            continue
        geom = sh.union_all([lots[i] for i in group])
        area = b.core.to_metres(geom, crs).area
        if area < 30000:
            continue
        s["area"] += 1
        for i in group:
            if i not in road:
                p = projected[i]
                road[i] = float(p.distance(roads.geometries[roads.nearest(p)]))
        distance = min(road[i] for i in group)
        if distance > 1500:
            s["road"] += 1
            continue
        relief, source = c.coarse(geom)
        if relief is None:
            s["coarse_void"] += 1
            continue
        if relief < 150:
            s["relief"] += 1
            continue
        code = min((ids[i] for i in group), key=order.get)
        cell = cells[code]
        s["prefiltered"] += 1
        batch.append(
            dict(
                town=town,
                lot_count=k,
                lots=list(group),
                version=cell["version"],
                cell=code,
                km=cell["km"],
                ha=area / 10000,
                near_m=distance,
                coarse_m=relief,
                source=source,
                fingerprint=c.digest(geom),
            )
        )
    return batch


def empty():
    return {
        n: [
            dict(
                lot_count=k,
                connected=0,
                area=0,
                road=0,
                relief=0,
                coarse_void=0,
                prefiltered=0,
                measured=0,
                passed=0,
                pending=0,
            )
            for k in range(1, 6)
        ]
        for n in TOWNS
    }


def coarse_keys(g):
    w, s, e, n = g.bounds
    a, t = b.core.tile_xy(n, w, 15)
    r, d = b.core.tile_xy(s, e, 15)
    return {
        (x, y)
        for x in range(int(a - 1 / 256), int(r + 1 / 256) + 1)
        for y in range(int(t - 1 / 256), int(d + 1 / 256) + 1)
    }


def prepare(cells, terrain, external):
    area = sh.union_all([b.cell(k) for k in cells])
    sh.prepare(area)
    a = Archive()
    keys = a.fetch(cells)
    lots, summary = assemble(a, keys, area)
    require(lots, "empty AMX")
    mask = sh.box(*sh.total_bounds(list(lots.values()))).buffer(0.05)
    sh.prepare(mask)
    idx, pistes, rdcl, pins = layers(mask)
    towns, skipped = inventory(cells, lots, idx, pistes, excluded(external))
    info = dict(
        archive=URL,
        header=sha(a.header),
        metadata=sha(a.read(a.reader.header()["metadata_offset"], a.reader.header()["metadata_length"])),
        zoom=a.z,
        amx=a.pins,
        amx_bytes=a.size,
        footprints=summary,
        skipped=skipped,
        roads=pins,
        clear={n: len(v) for n, v in towns.items()},
        census=empty(),
    )
    (crs,) = {b.core.local_crs(lots[k]) for v in towns.values() for k in v}
    roads = sh.STRtree(b.core.to_metres(b.scan.combined_roads(idx[4], rdcl).geometries, crs))
    graphs = {}
    rows = []
    # Fetch only missing coarse tiles under the same four-worker guard.
    candidates = [lots[i] for ids in towns.values() for i in ids]
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                lambda xy: terrain.tile(15, *xy) is not None,
                sorted(set().union(*(coarse_keys(g) for g in candidates))),
            )
        )
    for n, ids in towns.items():
        graphs[n] = graph(ids, lots, idx[-1])
        batch = prefilter(n, ids, initial(graphs[n]), lots, cells, roads, info["census"])
        print(n, "prefilter", len(batch), info["census"][n][:3], flush=True)
        rows.extend(batch)
    return info, rows, lots, towns, graphs, idx, pistes, rdcl, roads


class Budget(native.Budget):
    def __init__(self, folder, controls):
        super().__init__({}, CAP, folder)
        # The brief caps newly requested keys, including 404s and controls.
        # Cached tiles are pinned separately, not charged again.
        self.components = float("inf")
        self.manifest.update(controls)
        self.cached = {}
        self.voids = {}
        self.tiles = float("inf")
        for k, h in controls.items():
            path = prev.cached(k)
            require(path.is_file() and view.digest(path) == h, "control drift")
            self.paths[k] = path
            self.verified[k] = h

    def acquire(self, keys):
        keys = set(keys)
        for k in keys - self.verified.keys() - self.manifest.keys():
            path = view.native_path(k)
            if path.exists() and path.stat().st_size:
                self.cached[k] = self.verified[k] = view.digest(path)
                self.paths[k] = path
        with patch.object(native, "CACHE", self.dest):
            super().acquire(keys)

    @property
    def dest(self):
        path = CACHE.parent / "furano114"
        path.mkdir(exist_ok=True)
        return path

    def cached_or_fetch(self, key):
        # Replays still charge Run 114's downloads against the 2500 cap.
        p = self.dest / ("dem1a_png-" + key.replace("/", "-") + ".png")
        if p.exists():
            return p.read_bytes()
        return native.fetch(key)


def unavailable(r, budget):
    r["missing"] = sorted(budget.missing)
    r["gate"] = "no_data" if any(budget.manifest.get(k) == "404" for k in r["missing"]) else "pending"


def study(r, lots, idx, pistes, roads, budget):
    import snowrecon_restation as station

    name = r["town"]
    base = [(lots[i], {}, None) for i in r["lots"]]
    g = sh.union_all([p[0] for p in base])
    budget.missing.clear()
    if not budget.reserve(c.tiles(g)):
        unavailable(r, budget)
        return
    # A native void strictly inside a member remains a void in the union.
    # Recheck the exact native centre against each new union. No coverage
    # ratio, relief or MSR is inferred from a subset.
    for i in r["lots"]:
        if i in budget.voids:
            point, parent = budget.voids[i]
            if g.contains(point):
                r.update(gate="coverage", void_parent=parent)
                return
    policy = inputs.policy(preview=True, source="G02-22")
    stats, review = Counter(), {}
    detail = dict(region="Kamikawa", lane="component")
    result = bst.evaluate(
        name,
        base,
        [],
        idx,
        pistes,
        stats,
        trim=detail,
        road_tiles={},
        policy=policy,
        component=dict(graded=True),
        review=review,
        reserve=lambda window: budget.reserve(c.tiles(window), 0),
    )
    r.update(
        gate=c.reason(stats),
        **{k: v for k, v in detail.items() if k not in ("region", "lane", "road_m")},
    )
    if budget.missing:
        unavailable(r, budget)
        return
    if r.get("coverage_ratio", 1) < 1:
        import numpy as np

        raw, src, _, _, _, _, gaps = b.lidar.surface(g, masks=True)
        ys, xs = np.nonzero(gaps)
        if len(xs):
            left, top, *_ = b.lidar.tile_bounds(g, 17)
            lon = ((left + (xs + 0.5) / 256) * 360 / 2**17) - 180
            lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (top + (ys + 0.5) / 256) / 2**17))))
            for i in r["lots"]:
                hits = np.flatnonzero(sh.contains_xy(lots[i], lon, lat))
                if len(hits):
                    j = hits[0]
                    budget.voids[i] = (sh.Point(lon[j], lat[j]), r["fingerprint"])
                    r.setdefault("voids", {})[i] = [int(left * 256 + xs[j]), int(top * 256 + ys[j])]
    if "low" not in review:
        return
    m = review["metrics"]
    natural = c.natural(m)
    low = review["low"]
    r.update(low=low, road_m=review["road"] if review["road"] < float("inf") else None)
    miss = None
    if r["gate"] == "road" and natural:
        failed, record = station.screen_station(
            name,
            g,
            {"base": g},
            base,
            roads,
            policy=policy,
            region="Kamikawa",
            reserve=lambda a, d: budget.reserve(c.tiles(a) | c.tiles(d), 0),
        )
        r["station_stop"] = failed
        if budget.missing:
            unavailable(r, budget)
            return
        if failed != ["chiban"]:
            return
        # Station has passed every physical gate. Leave the unsatisfied identity
        # check visible and reconstruct map evidence from that exact station.
        low = record["station"]
        crs = b.core.local_crs(g)
        raw, src, *_ = b.lidar.surface(g)
        grid, dst, inside = b.lidar.resample(g, raw, src, 3)
        import numpy as np

        y, x = np.unravel_index(np.where(inside, grid, -np.inf).argmax(), grid.shape)
        top = list(b.core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))
        lift = bst.lift_line(b.core.to_metres(g, crs), grid, dst, crs, low, fixed_base=True)
        result = dict(cat=bst.cat_route(low, top, crs), lift=lift, evidence={})
        r.update(low=low, road_m=b.access(low, roads[4])[0], cat=True, tbar=bool(lift), floor="pass")
    elif not result and r["gate"] in ("relief", "return") and fringe.resume.exception(m):
        _, miss = fringe.resume.exception(m)
        natural = True  # Discretion tests only the natural route, even on a median miss.
        result, r["gate"] = fringe.resume.construction(name, base, g, roads, review, budget, "natural")
        if budget.missing:
            unavailable(r, budget)
            return
        if result:
            r.update(cat=True, tbar=True)
    if not result:
        return
    ev = result["evidence"]
    if not natural and not all(
        k in ev and g.covers(sh.geometry.shape(ev[k]["geometry"]))
        for k in ("return_track", "graded_5m_track")
    ):
        r["gate"] = "track"
        return
    if not g.covers(sh.Point(low)):
        r["gate"] = "placement"
        return
    registry = ("上川", name) in b.japan.LISTED
    if miss and registry:
        r["gate"] = "discretion_hold"
        return
    version = (
        "v1" if b.floor(name, low, region="Kamikawa", version="v1", source="G02-22") == "pass" else "v2"
    )
    require(b.floor(name, low, region="Kamikawa", version=version, source="G02-22") == "pass", "snow")
    lift = result["lift"]
    needs = fringe.resume.needs(natural, bool(lift), miss, registry)
    if version == "v2" or r["version"] == "v2":
        needs.append("Kamikawa v2")
    needs.append("moj2026_audit")
    r.update(
        gate="pending_moj",
        lane="pending_moj",
        forest_clear=len(b.filter_lots([p[0] for p in base], *idx[:2])[0]) == len(base),
        land_clear=all(b.status(p[0], idx) in ("none", "notice") for p in base),
        ski_clear=not b.ski_overlap(g, pistes),
        tier="discretion" if miss else "unaudited",
        miss=miss,
        needs=needs,
        registry=registry,
        natural=natural,
        snow_version=version,
        snow_robust=b.floor(name, low, region="Kamikawa", version=version, source="G02-12") == "pass",
        distances={
            k: b.core.hav_km(low[::-1], v["point"][::-1])
            for k, v in b.read(inputs.DECISION_PROOF)["lifts"].items()
        },
        paths=dict(
            cat=result["cat"]["path"],
            tbar=list(lift[1].coords) if lift else None,
            track=None if natural else ev["return_track"]["geometry"],
        ),
        **fringe.resume.efficiency(
            result["cat"], m["return_msr"]["median"] if natural else m["graded_1a"]
        ),
    )


def survey(folder, external):
    controls = preflight()
    cells = scope()
    budget = Budget(folder, controls)
    terrain = view.Terrain(folder)
    data = dict(
        pitch_max_lots=9,
        controls=controls,
        cells=cells,
        sources=PINS,
        identity="AMX 2024 · geometry only · MOJ 2026 identity pending",
        network=[URL, prev.GSI.pattern],
    )
    with patch.object(b.scan, "mosaic", terrain.stitch), patch.object(resorts, "tile", terrain.tile):
        info, batch, lots, towns, graphs, idx, pistes, rdcl, roads = prepare(cells, terrain, external)
        data.update(info)
        combined = list(idx)
        combined[4] = b.scan.combined_roads(idx[4], rdcl)
        rows = []
        used = set()
        with patch.object(b.lidar, "load", budget.load), patch.object(
            b.scan, "gsi_road_index", lambda *a, **kw: rdcl
        ):
            for stage in (3, 4, 5):
                groups = defaultdict(list)
                for j, r in enumerate(sorted(batch, key=preference)):
                    view.space()
                    if used.intersection(r["lots"]):
                        # A prior discovery of equal or lower lot count uses this lot.
                        r["gate"] = "shared_lot"
                    else:
                        study(r, lots, idx, pistes, combined, budget)
                    if r["lot_count"] == stage and best(r) >= 130:
                        groups[r["town"]].append(tuple(r["lots"]))
                    s = data["census"][r["town"]][r["lot_count"] - 1]
                    s["measured"] += int("coverage_ratio" in r)
                    s["pending"] += int(r["gate"] == "pending")
                    if r["gate"] == "pending_moj":
                        used.update(r["lots"])
                        s["passed"] += 1
                        print(
                            "Provisional",
                            r["lot_count"],
                            r["town"],
                            r["fingerprint"],
                            r["needs"],
                            flush=True,
                        )
                    rows.append(r)
                    if j % 10 == 0:
                        print("Gate", len(rows), r["town"], r["gate"], len(budget.manifest), flush=True)
                # Same fallback as Run 112. Only extend when 1–3 lots found nothing.
                if stage == 5 or used:
                    break
                batch = []
                for n, cores in groups.items():
                    candidates = grow(cores, graphs[n])
                    batch.extend(prefilter(n, towns[n], candidates, lots, cells, roads, data["census"]))
                if not batch:
                    break
            print("Gates complete", len(rows), Counter(r["gate"] for r in rows), flush=True)
            peaks = {
                k: v["point"] for k, v in inputs.cached_payload(inputs.VIEW_FIRST)["targets"].items()
            }

            def loader(x, y, z):
                return budget.load(x, y, z) if f"{z}/{x}/{y}" in budget.verified else None

            # Expensive rays and overlays belong to finds and the best measured
            # examples shown by the survey. They never affect terrain admission.
            examples = set()
            for k in range(1, 6):
                measured = [r for r in rows if r["lot_count"] == k and "median" in r]
                if measured:
                    for key in (
                        lambda r: r["median"],
                        lambda r: min(r["graded_3m"] or 0, r["graded_5m"] or 0),
                    ):
                        examples.add(max(measured, key=key)["fingerprint"])
            for r in rows:
                if r["gate"] != "pending_moj" and r["fingerprint"] not in examples:
                    continue
                g = sh.union_all([lots[i] for i in r["lots"]])
                print("View", r["fingerprint"], flush=True)
                r["view"] = prev.viewpoints(g, loader, terrain, peaks)
                raw, src, *_ = b.lidar.surface(g)
                grid, dst, inside = b.lidar.resample(g, raw, src, 3)
                r["masks"] = fringe.display_masks(g, grid, inside, dst)
        terrain.account()
        data.update(
            rows=rows,
            sites=[
                s["fingerprint"]
                for s in sorted((r for r in rows if r["gate"] == "pending_moj"), key=ranking)
            ],
            parcels={i: sh.geometry.mapping(lots[i]) for r in rows for i in r["lots"]},
            native=budget.manifest,
            cached=budget.cached,
            coarse=terrain.pins,
            peak_bytes=terrain.peak + budget.peak,
        )
        require(data["peak_bytes"] <= view.LIMIT and len(budget.manifest) <= CAP, "caps")
        return data


def packet(data):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["lot_count", "town", "footprint", "lane", "source", "needs", "link"])
    by = {r["fingerprint"]: r for r in data["rows"]}
    for key in data["sites"]:
        r = by[key]
        writer.writerow(
            [
                r["lot_count"],
                r["town"],
                key,
                r["lane"],
                "AMX 2024 (unaudited) · geometry only",
                "+ ".join(r["needs"]),
                "index.html?plot=AMX-" + key[:16] + "#snowrecon-furano-amx",
            ]
        )
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-lots", type=int, choices=[3], required=True)
    parser.add_argument("--max-new-tiles", type=int, choices=[CAP], required=True)
    parser.parse_args()
    folder = Path(os.environ["SNOWRECON_SCRATCH"])
    require(folder == Path("/tmp/sr114"), "dedicated scratch")
    view.space()
    external = prior_products()
    folder.mkdir(mode=0o700)
    try:
        with guarded():
            data = survey(folder, external)
    finally:
        shutil.rmtree(folder)
    (inputs.ROOT / inputs.FEWLOT_FURANO_PACKET).write_text(packet(data))
    (inputs.ROOT / inputs.FEWLOT_FURANO).write_text(
        fringe.encode(inputs.stamped(inputs.FEWLOT_FURANO, data))
    )
    print(
        "Run 114",
        len(data["rows"]),
        Counter(r["gate"] for r in data["rows"]),
        len(data["sites"]),
        "pending MOJ",
        len(data["native"]),
        "charged native keys",
        data["peak_bytes"],
        "scratch bytes",
    )


if __name__ == "__main__":
    main()
