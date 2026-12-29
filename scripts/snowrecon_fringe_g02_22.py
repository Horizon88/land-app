"""Run 99. Bounded, read-only search of the southern Rusutsu fringe."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
import shutil
import subprocess
import threading
import zipfile
from collections import Counter, OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import numpy as np
import shapely as sh
from PIL import Image

from snowrecon_niseko_g02_22 import gaps
from snowrecon_pinned_json import pinned
import snowrecon_g02_22_resume as resume
import snowrecon_parcels_src as xml
import snowrecon_resorts as resorts
from snowrecon_g02_22_resume import old, b, bst, c, grid, inputs

ROOT = inputs.ROOT
SOURCE = "G02-22"
GROUP = "rusutsu-south"
DATE, TOYOU, ASHI = "伊達市", "豊浦町", "芦別市"
TOWNS = (DATE, TOYOU)
CAPS = (100, 1000)
BOOK = "docs/snowrecon_candidate_book.json"
MOJ = "scripts/snowrecon_moj2026.json"
MB = 1000000


def require(ok, why):
    if not ok:
        raise ValueError(why)


def guard():
    free = shutil.disk_usage("/").free
    require(
        free >= 600 * MB, f"Run 99 needs 600 MB free on /, found {free / MB:.1f} MB"
    )


def download(url):
    try:
        return b.lidar.dem.fetch(url)
    except HTTPError as e:
        if e.code != 404:
            raise
        return b""


def road_tile(key):
    # Never populate the shared rdcl cache. Preserve the exact #137 404 semantics.
    path = b.routes.CACHE / "gsi_rdcl" / (key + ".geojson")
    raw = path.read_bytes() if path.exists() else download(b.scan.RDCL_URL.format(key))
    require(not raw or json.loads(raw)["type"] == "FeatureCollection", key)
    return raw


class Cache:
    """Byte-bounded LRU for decoded DEM1A tiles, including explicit voids."""

    def __init__(self, limit):
        require(0 < limit <= 250 * MB, "DEM1A cap")
        self.limit = limit
        self.data = OrderedDict()
        self.size = self.peak = 0
        self.lock = threading.Lock()
        self.pins = {}

    def remember(self, key, value):
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                return self.data[key]
            size = value.nbytes if value is not None else 0
            while self.data and self.size + size > self.limit:
                _, old = self.data.popitem(last=False)
                if old is not None:
                    self.size -= old.nbytes
            if size <= self.limit:
                self.data[key] = value
                self.size += size
                self.peak = max(self.peak, self.size)
            return value

    def load(self, x, y, z, layer="dem1a_png"):
        require(z == 17 and layer == "dem1a_png", "unexpected native source")
        key = f"{z}/{x}/{y}"
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                return self.data[key]
        path = (
            Path(os.environ.get("SNOWRECON_DEM_CACHE", "."))
            / f"{layer}-{z}-{x}-{y}.png"
        )
        raw = (
            path.read_bytes()
            if path.exists()
            else download(b.lidar.dem.GSI.format(layer=layer, z=z, x=x, y=y))
        )
        pin = hashlib.sha256(raw).hexdigest() if raw else "404"
        require(self.pins.setdefault(key, pin) == pin, "native tile changed " + key)
        tile = None
        if raw:
            with Image.open(io.BytesIO(raw)) as img:
                require(img.size == (256, 256), key)
                tile = b.lidar.dem.decode_gsi(np.asarray(img.convert("RGB")))
        return self.remember(key, tile)


class Scratch:
    def __init__(self, folder):
        self.path = folder
        self.peak = 0
        self.cache = Cache(int(os.getenv("SNOWRECON_TILE_CACHE_MAX_MB", "250")) * MB)

    def account(self):
        size = sum(p.stat().st_size for p in self.path.iterdir() if p.is_file())
        self.peak = max(self.peak, size)
        require(size <= 400 * MB, "scratch exceeded 400 MB")


@contextmanager
def workspace():
    guard()
    path = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr99"))
    scratch = Scratch(path)
    path.mkdir(mode=0o700, exist_ok=False)
    original = resorts.CACHE

    # The coarse loader treats an existing empty file as a known 404.
    def coarse(z, x, y):
        file = f"{z}-{x}-{y}.png"
        existing = original / file
        if existing.exists():
            if not existing.stat().st_size:
                (path / file).touch()
            return (
                b.core.read_tile(existing, japan=True)
                if existing.stat().st_size
                else None
            )
        layer = "dem5a_png" if z == 15 else "dem_png"
        raw = download(b.lidar.dem.GSI.format(layer=layer, z=z, x=x, y=y))
        if not raw:
            (path / file).touch()
            return None
        with Image.open(io.BytesIO(raw)) as img:
            return b.lidar.dem.decode_gsi(np.asarray(img.convert("RGB")))

    # Keep cached_dem on its original read-only inputs for Run 90 parity.
    def cached(z, x, y):
        for root in (original, b.routes.CACHE):
            p = root / f"{z}-{x}-{y}.png"
            if p.exists() and p.stat().st_size:
                return b.core.read_tile(p, japan=True)

    from functools import lru_cache

    try:
        with (
            patch.object(b.scan, "road_tile", road_tile),
            patch.object(b.lidar, "load", scratch.cache.load),
            patch.object(resorts, "tile", lru_cache(96)(coarse)),
            patch.object(resorts, "CACHE", path),
            patch.object(grid, "cached_dem", lru_cache(96)(cached)),
        ):
            yield scratch
    finally:
        shutil.rmtree(path)


def census():
    depths = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    rows = old.scope((*TOWNS, ASHI))
    history = inputs.cached_payload(inputs.CURRENT_SEARCH)["groups"]
    require(
        all(not set((*TOWNS, ASHI)).intersection(g["towns"]) for g in history.values()),
        "town already searched",
    )
    result = {n: [] for n in (*TOWNS, ASHI)}
    for code, r in rows.items():
        n = r["town"]
        town, region, cm12, cm22, _, verdict = depths["cells"][code][:6]
        require(town == n and region == r["region"], code)
        if verdict != "pass":
            continue
        fit = depths["regions"][region][SOURCE]
        result[n].append(
            dict(
                code=code,
                source=r["screen"],
                cm12=cm12,
                cm22=cm22,
                margin_cm=cm22 - (fit["mesh_cm_star"] + fit["mesh_se_cm"]),
            )
        )
    return result


def deferred(rows):
    sets = [c.tiles(b.cell(r["code"])) for r in rows]
    counts = Counter(k for keys in sets for k in keys)
    minimum = math.ceil(0.6 * len(rows))
    # Even before shared tiles, any such subset needs at least this many.
    lower = sum(sorted(sum(counts[k] == 1 for k in keys) for keys in sets)[:minimum])
    return dict(
        town=ASHI,
        cells=len(rows),
        tiles=len(counts),
        minimum=minimum,
        exclusive_lower_bound=lower,
        gate="limit",
    )


def priority(r):
    return (-r["margin_cm"], min(r["km"].values()), -(r["relief_5a"] or 0), r["code"])


def window(box):
    # Buffer in precisely the same local CRS as the distance test.
    crs = b.core.local_crs(box)
    return b.core.from_metres(b.core.to_metres(box, crs).buffer(2005), crs)


def road_gate(osm, gsi, meta):
    if osm is not None and osm <= 2000:
        return "osm"
    if gsi is not None and gsi <= 2000 and b.scan.public_rdcl(meta):
        return "gsi"
    return None


def projected(tree, crs):
    return sh.STRtree(b.core.to_metres(tree.geometries, crs))


def prefilter(rows, pins):
    codes = sorted(k for k, v in rows.items() if v["source"] == "road")
    boxes = {k: b.climate.mesh_cell(k) for k in codes}
    zones = {k: window(g) for k, g in boxes.items()}
    mask = sh.GeometryCollection(list(zones.values()))
    pbf = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    with pbf.open("rb") as f:
        h = hashlib.sha256()
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    require(
        h.hexdigest() == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"],
        "OSM drift",
    )
    osm = b.scan.road_index(mask=mask.envelope.buffer(0.4))
    gsi = b.scan.gsi_road_index(mask, manifest=pins)
    (crs,) = {b.core.local_crs(g) for g in boxes.values()}
    roads, public = projected(osm, crs), projected(gsi, crs)
    results = {}
    for k, box in boxes.items():
        local = b.core.to_metres(box, crs)
        oi = roads.nearest(local)
        od = float(local.distance(roads.geometries[oi]))
        require(2000 < od < 25000, "OSM screen drift " + k)
        ix = public.nearest(local)
        meta = gsi.rdcl[ix] if ix is not None else {}
        gd = float(local.distance(public.geometries[ix])) if ix is not None else None
        w, s, e, n = zones[k].bounds
        left, top = map(int, b.core.tile_xy(n, w, 16))
        right, bottom = map(int, b.core.tile_xy(s, e, 16))
        keys = [
            f"16/{x}/{y}"
            for x in range(left, right + 1)
            for y in range(top, bottom + 1)
        ]
        absent = sum(pins[key] == "404" for key in keys)
        gate = road_gate(od, gd, meta)
        # Sparse GSI layer: 404 means no published feature in that tile.
        # Keep wholly empty windows separate and expose every partial count.
        status = gate or ("unknown" if absent == len(keys) else "beyond")
        results[k] = dict(
            rows[k],
            osm_m=od,
            gsi_m=gd,
            **meta,
            tiles=len(keys),
            absent=absent,
            road=status,
            admitted=gate is not None,
        )
        if ix is not None:
            results[k]["segment"] = sh.geometry.mapping(gsi.geometries[ix])
            link = sh.shortest_line(local, public.geometries[ix])
            results[k]["link"] = sh.geometry.mapping(b.core.from_metres(link, crs))
        results[k]["box"] = sh.geometry.mapping(box)
    return results


def stream(source):
    with zipfile.ZipFile(source) as archive:
        for member in archive.infolist():
            with archive.open(member) as f:
                if member.filename.lower().endswith(".zip"):
                    yield from stream(f)
                elif member.filename.lower().endswith(".xml"):
                    yield from xml.polygons(f, labels=True)


def lots(name, town, scratch):
    codes = [r["code"] for r in town["cells"]]
    town["codes"] = codes
    ((_, pin, _, boundary, _),) = old.windows({name: town})
    require(town["registry"] == (name == TOYOU), "registry drift")
    area = sh.union_all([b.cell(k) for k in codes]).intersection(boundary)
    sh.prepare(boundary)
    sh.prepare(area)
    path = scratch.path / Path(pin["url"]).name
    src = Path(os.getenv("SNOWRECON_MOJ_CACHE", ".")) / path.name
    try:
        if src.exists():
            shutil.copyfile(src, path)
        else:
            subprocess.run(
                ["curl", "-fsSL", "--retry", "2", "-o", str(path), pin["url"]],
                check=True,
            )
        scratch.account()
        with path.open("rb") as f:
            h = hashlib.sha256()
            for part in iter(lambda: f.read(1 << 20), b""):
                h.update(part)
        require(
            h.hexdigest() == pin["sha256"] and path.stat().st_size == pin["bytes"],
            "MOJ drift",
        )
        town["xml"] = pin["sha256"]
        rows = [
            (g, p, pin["sha256"])
            for g, p in b.whole_lots(stream(path))
            if area.intersects(g) and boundary.covers(g)
        ]
        return rows, area.envelope.buffer(0.05)
    finally:
        path.unlink(missing_ok=True)


def book():
    return b.read(BOOK)


# Snapshot exclusions for concurrent, unmerged searches.
PRIOR = [
    (
        "7b91e2f41556ba5b1c4b4fa51e17aebac427b737",
        "docs/snowrecon_niseko_g02_22.json",
        "f6b469f001ccf6c1d67692f7a6aa3eb2425260bc57ab41af5ef021f23519a6ea",
    ),
    (
        "57ee11392039d6157d057d0439abf62a4370eb6a",
        "docs/snowrecon_furano_roads.json",
        "bb0e84f977c17512ac3826296cab5ea27dc0dda323e4db8ae36fa721fb0bc540",
    ),
]


def claimed():

    used = resume.exclusions()
    hashes = {
        p["fingerprint"]
        for r in inputs.cached_payload(inputs.WHOLELOT)["records"]
        if r["tier"] == "discretion"
        for p in r["lots"]
    }
    for path, field in [(inputs.DECISIONS, "cards"), (inputs.CURRENT_CARDS, "cards")]:
        for card in inputs.cached_payload(path)[field]:
            hashes.update(
                c.digest(sh.geometry.shape(p["geometry"]))
                for p in card["map"]["parcels"]
            )
    prior = [pinned(*args) for args in PRIOR]
    cards = [r for d in prior for r in d["sites"]] + inputs.cached_payload(
        inputs.RESUME
    )["sites"]
    for group in book()["groups"]:
        cards.extend([group, *group["alternatives"]])
    for s in cards:
        parts = s["map"]["parcels"]
        used.update(bst.parcel_keys(s["town"], parts))
        hashes.update(c.digest(sh.geometry.shape(p["geometry"])) for p in parts)
    for p in b.read(inputs.BATCH)["plots"].values():
        used.update(bst.parcel_keys(p["municipality"], inputs.parcel_refs(p)))
        hashes.update(
            c.digest(sh.geometry.shape(g)) for g in p.get("parcel_geometries", [])
        )
    return used, hashes


def plus_roads(indices, mask, pins):
    items = list(indices)
    extra = b.scan.gsi_road_index(mask, manifest=pins)
    items[4] = b.scan.combined_roads(indices[4], extra)
    return items


def access(low, indices):
    tree = indices[4]
    rec = b.access(low, tree, details=True)
    pt = sh.Point(rec["point"])
    rec["segment"] = sh.geometry.mapping(tree.geometries[tree.nearest(pt)])
    return rec


def display_masks(geom, grid, inside, dst):
    """Show the natural patch even on graded cards. Keep isolated steep pixels
    visually distinct from the sustained-run veto."""
    _, masks = b.terrain.diagnose(grid, inside, 3, "DEM1A")
    dy, dx = np.gradient(grid, 3)
    return {
        k: resume.return_outline(
            dict(return_mask=mask, dst=dst), b.core.local_crs(geom), geom
        )
        for k, mask in (
            ("steep", masks["steep"]),
            ("band", masks["return"]),
            ("above35", inside & (np.degrees(np.arctan(np.hypot(dx, dy))) > 35)),
        )
    }


class Search(old.Search):
    def __init__(self, towns, pins):
        super().__init__(towns)
        used, self.hashes = claimed()
        self.used.update(used)
        # Only the current v1 cohort is eligible. Preview grading and lift flags
        # stay in memory and are stripped back to the minimal needs on each card.
        self.policy = dict(self.policy, regions={"Shiribeshi": "v1"})
        slots, tiles = CAPS
        self.budget = c.Budget(tiles=tiles, components=slots)
        self.pins = pins

    def test(self, row, base, indices, pistes):
        name = row["town"]
        geom = sh.union_all([v[0] for v in base])
        key = c.digest(geom)
        row.update(outline=key, gate="limit", lots=len(base))
        if key in self.tested:
            row["gate"] = "repeat"
            return
        if not self.budget.reserve(c.tiles(geom)):
            return
        self.tested.add(key)
        stats, review = Counter(), {}
        detail = dict(
            region="Shiribeshi",
            lane="verify-doyu" if self.towns[name]["registry"] else "component",
        )
        result = bst.evaluate(
            name,
            base,
            [],
            indices,
            pistes,
            stats,
            trim=detail,
            road_tiles=self.pins,
            policy=self.policy,
            component=dict(graded=True),
            review=review,
            reserve=lambda g: self.budget.reserve(c.tiles(g), 0),
        )
        row.update(
            gate=c.reason(stats),
            **{k: v for k, v in detail.items() if k not in ("lane", "region")},
        )
        m = review.get("metrics")
        if not m or "low" not in review:
            return
        row["low"] = review["low"]
        row["base_cell"] = b.climate.mesh_code(*review["low"][::-1])
        row["road_m"] = review["road"]
        mode = "natural" if c.natural(m) else "graded"
        miss = None
        station = False
        low = review["low"]
        if row["gate"] == "road" and c.natural(m):
            roads = plus_roads(indices, b.scan.zone(geom, 1005), self.pins)
            result = self.restation(name, row, base, geom, roads, "Shiribeshi", m)
            if not result:
                return
            station = True
            low = result["low"]
        elif result or (row["gate"] in ("relief", "return") and resume.exception(m)):
            roads = plus_roads(
                indices,
                b.scan.zone(sh.Point(low), min(1000, review["road"]) + 5),
                self.pins,
            )
            if not result:
                mode, miss = resume.exception(m)
                row["miss"] = miss
                result, row["gate"] = resume.construction(
                    name, base, geom, roads, review, self.budget, mode
                )
        if not result:
            return
        road = access(low, roads)
        require(
            abs(result["distance"] - road["distance_m"]) < 0.006
            and road["distance_m"] <= 1000,
            "road drift",
        )
        result["distance"] = road["distance_m"]
        keys = bst.parcel_keys(name, [p for _, p, _ in base])
        hashes = {c.digest(g) for g, _, _ in base}
        if self.used & keys or self.hashes & hashes:
            row["gate"] = "shared_lot"
            return
        clear, _ = b.filter_lots([g for g, _, _ in base], *indices[:2])
        require(len(clear) == len(base), "forest veto")
        card = resume.card(
            name,
            base,
            geom,
            result,
            self.towns[name],
            mode,
            miss,
            low if station else road["point"],
            station,
        )
        if (
            not card
            or card["tier"] == "unverified"
            or card["snow"][SOURCE]["verdict"] != "pass"
        ):
            row["gate"] = "audit_hold"
            return
        ev = result["evidence"]
        card["map"].update(display_masks(geom, ev["grid"], ev["inside"], ev["dst"]))
        card["audit"]["lane"] = card["lane"]
        card.update(
            access=road,
            road_src=road["road_src"],
            km=old.distances(geom, self.lifts, self.areas),
            ha=b.core.to_metres(geom, b.core.local_crs(geom)).area / 10000,
        )
        for kind in ("kokuyu", "hoan"):
            layer = bst.forest.load_kind(
                b.japan.CACHE / bst.forest.ZIPS["Hokkaido"],
                kind,
                geom.envelope.buffer(0.001),
                simplify=False,
            )
            overlap = sh.union_all(layer).intersection(geom)
            require(not overlap.area, "protected overlap")
            card[kind + "_pct"] = 100 * overlap.area / geom.area
        row.update(
            gate="discretion" if miss else "find", cat=True, tbar=bool(result["lift"])
        )
        self.sites.append(card)
        self.used.update(keys)
        self.hashes.update(hashes)


def packet(sites):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "town",
            "所在",
            "地番",
            "area_m2",
            "map_link",
            "needs",
            "lane",
            "G02-12_cm",
            "G02-22_cm",
            "median_m",
            "p25_m",
            "road_m",
            "road_src",
        ]
    )
    for s in sites:
        for p in s["map"]["parcels"]:
            writer.writerow(
                [
                    s["id"],
                    s["town"],
                    p["所在"],
                    p["地番"],
                    p["area_m2"],
                    "https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_fringe_g02_22.html#"
                    + s["id"],
                    "+".join(s["needs"]),
                    s["lane"],
                    s["snow"]["G02-12"]["cm"],
                    s["snow"]["G02-22"]["cm"],
                    s["median"],
                    s["p25"],
                    s["road_m"],
                    s["road_src"],
                ]
            )
    return out.getvalue()


def encode(obj):
    return (
        json.dumps(
            obj,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )


def screen(town, roads):
    for r in town["cells"]:
        code = r["code"]
        box = grid.snow.mesh_cell(code)
        heights = b.core.sample_polygon(box, 150, sample=grid.sample)
        r["screen"] = "pending"
        grid.terrain_screen(r, box, heights, roads, grid.sample)
        if r["screen"] == "unknown":
            r["screen"] = "pending"
            grid.resample_unknown(code, r, roads)
        if r["source"] == "road":
            # Only union-admitted roads reach this function.
            if r["screen"] == "road":
                r["screen"] = "pending"
        r["stage1"] = r["screen"]
        r["box"] = sh.geometry.mapping(box)
        r["relief_5a"] = c.coarse(box)[0]
    town["cells"].sort(
        key=lambda r: (
            {"open": 0, "snow": 1, "road": 2}.get(r["source"], 0),
            priority(r),
        )
    )
    rows = {r["code"]: r for r in town["cells"]}
    town["stage2"], town["parcel_tiles"] = grid.stage_two(rows, ordered=True)


def survey(cell, budget):
    # Native cell observations are not assembly MSRs. Charge all unique tiles.
    geom = b.cell(cell["code"])
    keys = c.tiles(geom)
    if not budget.reserve(keys, 0):
        return dict(gate="limit", reason="group tile budget")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda k: b.lidar.load(*k, 17) is not None, sorted(keys)))
    _, _, ratio, span, sha = b.lidar.surface(geom)
    return dict(
        gate="observed" if ratio else "no data", ratio=ratio, relief_m=span, sha256=sha
    )


def worklist(town, rows, studies, paths):
    cells = [b.cell(r["code"]) for r in town["cells"]]
    tree = sh.STRtree(cells)
    work = []
    for stage, groups in (("bst", paths), ("component", [item[1] for item in studies])):
        for ids in groups:
            base = [rows[i] for i in ids]
            g = sh.union_all([p[0] for p in base])
            hits = sorted(tree.query(g, predicate="intersects").tolist())
            relief = c.coarse(g)[0]
            work.append((hits[0], -(relief or 0), stage, c.digest(g), base, g, hits))
    return sorted(work, key=lambda w: w[:4])


def sight_line(site, budget, name):
    """Reserve a complete #131 ray or report an explicit limit, never a partial view."""
    used = set(site.get("dem_layers", []))
    if "observer" not in site:
        g = sh.geometry.shape(site["map"]["base"])
        site.update(
            observer=resorts.batch_highest(g, used), view_clear_m={}, view_status={}
        )
        site["map"]["rays"] = {}
    observer = site["observer"]
    target = book()["targets"][name]
    margin = None
    status = "missing"
    if observer and target:
        az, _, length = resorts.GEOD.inv(*observer[:2], *target[:2])
        keys = set()
        for distance in range(30, math.ceil(length), 30):
            lon, lat, _ = resorts.GEOD.fwd(*observer[:2], az, distance)
            keys.add(tuple(map(math.floor, b.core.tile_xy(lat, lon, 17))))
        if budget.reserve(keys, 0):
            with ThreadPoolExecutor(8) as pool:
                list(pool.map(lambda k: b.lidar.load(*k, 17) is not None, sorted(keys)))
            margin = resorts.clearance(
                observer, target, lambda x, y: resorts.batch_elevation(x, y, used)
            )
            if margin is not None:
                status = "measured"
                site["map"]["rays"][name] = [observer, target]
        else:
            status = "limit"
    site["view_clear_m"][name] = margin
    site["view_status"][name] = status
    site["dem_layers"] = sorted(used)
    site["view_targets"] = inputs.view_flags(
        "rusutsu", site["km"]["rusutsu"], site["view_clear_m"]
    )["view_targets"]


def search(name, town, rows, idx, pistes, inventory, runner):
    stats, growth, studies, paths = inventory
    budget = runner.budget
    trials = []
    queue = deque()

    def run(stage, base, g, codes, parent=None):
        row = dict(stage=stage, town=name, cells=codes, outline=c.digest(g))
        if parent:
            row["parent"] = parent
        if stage == "component":
            trims = resume.component(row, base, budget, idx[-1])
            row.pop("trims", None)
            if trims:
                queue.append((row, base, trims))
        else:
            runner.test(row, base, idx, pistes)
        if row["gate"] == "coverage":
            if (row.get("coverage_ratio") or 0) >= 0.99 and budget.reserve(set()):
                # Run 96's read-only diagnostics check the surface digest.
                # Retain the Run 99 subset without changing the coverage hold.
                info = gaps(g, row, stage == "component")["bounds"]
                # Run 96 omits mode. Run 99 explicitly records null where
                # neither return mode could be certified.
                if info.get("terrain") in ("indeterminate", "certified fail"):
                    info["mode"] = None
                row["bounds_info"] = {
                    k: info[k]
                    for k in (
                        "verdict",
                        "reason",
                        "terrain",
                        "mode",
                        "return_lb",
                        "steep_ub",
                    )
                    if k in info
                }
        trials.append(row)
        print(name, stage, row["gate"], budget.used, len(budget.keys), flush=True)
        return row

    for _, _, stage, key, base, g, hits in worklist(town, rows, studies, paths):
        run(stage, base, g, [town["cells"][i]["code"] for i in hits])
    while queue:
        row, base, trims = queue.popleft()
        ids = next(trims, None)
        if ids is None:
            continue
        subset = [base[i] for i in ids]
        g = sh.union_all([r[0] for r in subset])
        trial = run(
            "trim",
            subset,
            g,
            [k for k in row["cells"] if b.cell(k).intersects(g)],
            row["outline"],
        )
        if trial["gate"] not in ("find", "discretion", "shared_lot", "limit"):
            queue.append((row, base, trims))
    town.update(
        inventory=stats,
        growth=growth,
        paths=len(paths),
        trials=trials,
    )


def funnel(rows):
    return dict(resume.funnel(rows), finds=sum(r["gate"] == "find" for r in rows))


def summarize(town):
    rows = town["trials"]
    cells = town["cells"]
    return dict(
        cells=len(cells),
        windows=1,
        stage1=dict(Counter(r["stage1"] for r in cells)),
        stage2=dict(Counter(r["screen"] for r in cells if r["stage1"] == "pending")),
        native_cells=sum("sha256" in r["native"] for r in cells),
        native_full=sum(r["native"].get("ratio") == 1 for r in cells),
        cell_limits=[r["code"] for r in cells if r["native"]["gate"] == "limit"],
        stages={
            stage: funnel([r for r in rows if r["stage"] == stage])
            for stage in ("bst", "component", "trim")
        },
        all=funnel(rows),
    )


def run(scratch):
    guard()
    raw = census()
    proof = deferred(raw[ASHI])
    require(proof["exclusive_lower_bound"] > CAPS[1], "revisit Backup A")
    pins = {}
    roads = prefilter({r["code"]: r for r in raw[DATE]}, pins)
    manifest = ROOT / inputs.FRINGE_RDCL
    if manifest.exists():
        require(pins == b.read(inputs.FRINGE_RDCL), "rdcl drift")
    else:
        manifest.write_text(encode(pins))
    towns = {
        n: dict(
            region="Shiribeshi",
            cells=[
                r
                for r in raw[n]
                if r["source"] in ("open", "snow", "doyu", "doyu_partial")
                or roads.get(r["code"], {}).get("admitted")
            ],
        )
        for n in TOWNS
    }
    final = {}
    runner = Search(towns, final)
    budget = runner.budget
    osm = b.scan.road_index()
    guard()
    for n, t in towns.items():
        before = budget.keys.copy()
        start = budget.used
        for r in t["cells"]:
            km = old.distances(b.cell(r["code"]), runner.lifts, runner.areas)
            r["km"] = {k: km[k] for k in ("rusutsu", "furano")}
        screen(t, osm)
        print(n, "stage two", Counter(r["screen"] for r in t["cells"]), flush=True)
        if n == DATE:
            for r in t["cells"]:
                r["native"] = survey(r, budget)
        rows, mask = lots(n, t, scratch)
        print(n, len(rows), "lots", flush=True)
        sh.prepare(mask)
        idx = b.layers(mask)
        pistes = b.ski_index()
        inventory = old.pipeline.current_inventory(
            n, rows, idx, bst.public_index(mask), pistes
        )
        search(n, t, rows, idx, pistes, inventory, runner)
        t["slots"] = budget.used - start
        t["tiles"] = len(budget.keys - before)
        t["missing_z17"] = sorted(
            f"17/{x}/{y}"
            for x, y in budget.keys - before
            if scratch.cache.pins.get(f"17/{x}/{y}") == "404"
        )
        print(n, "assemblies", funnel(t["trials"]), flush=True)
    sites = runner.sites
    # Do assembly work in both towns before allocating tiles to sight lines.
    # Rusutsu is the local priority. Fill remaining survey slots in cell order.
    view_start = len(budget.keys)
    for site in sites:
        sight_line(site, budget, "rusutsu")
    view_tiles = len(budget.keys) - view_start
    for n, t in towns.items():
        for cell in t["cells"]:
            if "native" not in cell:
                before = budget.keys.copy()
                cell["native"] = survey(cell, budget)
                t["tiles"] += len(budget.keys - before)
                t["missing_z17"].extend(
                    sorted(
                        f"17/{x}/{y}"
                        for x, y in budget.keys - before
                        if scratch.cache.pins.get(f"17/{x}/{y}") == "404"
                    )
                )
        t["funnel"] = summarize(t)
        print(n, t["funnel"], flush=True)
        print(
            [
                (
                    s["fingerprint"],
                    s["needs"],
                    s["low"],
                    s["ha"],
                    s["median"],
                    s["view_targets"],
                )
                for s in runner.sites
            ],
            flush=True,
        )
    view_start = len(budget.keys)
    for target in ("yotei", "niseko", "furano"):
        for site in sites:
            sight_line(site, budget, target)
    view_tiles += len(budget.keys) - view_start
    require(len(scratch.cache.pins) <= len(budget.keys), "unbudgeted sample")
    sites.sort(
        key=lambda s: (*resume.rank_key(s)[:5], s["road_src"], *resume.rank_key(s)[5:])
    )
    for s in sites:
        s["id"] = "R99-" + s["fingerprint"][:12]
    scratch.account()
    return dict(
        census={n: dict(Counter(r["source"] for r in rows)) for n, rows in raw.items()},
        deferred=proof,
        roads=roads,
        towns=towns,
        sites=sites,
        group=GROUP,
        slots=budget.used,
        tiles=len(budget.keys),
        native=scratch.cache.pins,
        view_tiles=view_tiles,
        road_tiles=final,
        peak_bytes=scratch.peak,
        cache_bytes=scratch.cache.peak,
        funnel=funnel([r for t in towns.values() for r in t["trials"]]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--groups", choices=[GROUP, GROUP + ",furano-west"], default=GROUP
    )
    parser.parse_args()
    with workspace() as scratch:
        data = run(scratch)
    (ROOT / inputs.FRINGE_PACKET).write_text(packet(data["sites"]))
    (ROOT / inputs.FRINGE).write_text(encode(inputs.stamped(inputs.FRINGE, data)))
    print(data["funnel"], data["deferred"], data["peak_bytes"])
