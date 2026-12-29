"""Run 100. Bounded, read-only search of the Furano-side registry pool."""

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
import snowrecon_tile_plan as plan
import snowrecon_g02_22_resume as resume
import snowrecon_parcels_src as xml
import snowrecon_resorts as resorts
from snowrecon_g02_22_resume import old, b, bst, c, grid, inputs

ROOT = inputs.ROOT
SOURCE = "G02-22"
TOWNS = ("芦別市", "赤平市")
CAPS = (120, 1500)
BOOK = "docs/snowrecon_candidate_book.json"
MOJ = "scripts/snowrecon_moj2026.json"
MB = 1000000


def require(ok, why):
    if not ok:
        raise ValueError(why)


def guard():
    free = shutil.disk_usage("/").free
    require(
        free >= 600 * MB, f"Run 100 needs 600 MB free on /, found {free / MB:.1f} MB"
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
        require(0 < limit <= 300 * MB, "DEM1A cap")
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
        self.cache = Cache(int(os.getenv("SNOWRECON_TILE_CACHE_MAX_MB", "300")) * MB)

    def account(self):
        size = sum(p.stat().st_size for p in self.path.iterdir() if p.is_file())
        self.peak = max(self.peak, size)
        require(size <= 400 * MB, "scratch exceeded 400 MB")


@contextmanager
def workspace():
    guard()
    path = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr100"))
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
    currency = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    fit = currency["regions"]["Kamikawa"][SOURCE]
    lift = b.read(inputs.DECISION_PROOF)["lifts"]["furano"]
    require(
        lift["way"] == dict(old.deck.lift_areas())["furano"]["base_lift"], "lift drift"
    )
    result = {}
    for code, row in old.scope(TOWNS).items():
        town, region, cm12, cm22, _, verdict = currency["cells"][code][:6]
        if row["screen"] != "doyu" or verdict != "pass":
            continue
        require(town == row["town"] and region == row["region"] == "Kamikawa", code)
        center = b.cell(code).centroid
        result[code] = dict(
            town=town,
            code=code,
            source="doyu",
            cm12=cm12,
            cm22=cm22,
            margin_cm=cm22 - (fit["mesh_cm_star"] + fit["mesh_se_cm"]),
            furano_km=b.core.hav_km((center.y, center.x), lift["point"][::-1]),
        )
    require(
        Counter(v["town"] for v in result.values()) == dict(zip(TOWNS, [303, 26])),
        "census drift",
    )
    return result


def schedule(rows):
    groups = [
        [r["code"] for r in sorted(rows.values(), key=plan.priority) if r["town"] == n]
        for n in TOWNS
    ]
    windows = {k: plan.keys(plan.halo(k)) for k in rows}
    greedy = plan.order(groups, windows, CAPS[1])
    snow = plan.order(groups, windows, CAPS[1], greedy=False)
    return greedy, snow, windows


def relief():
    rows = census()
    for i, (code, r) in enumerate(rows.items()):
        r["relief_5a"], r["dem"] = c.coarse(b.cell(code))
        if i % 40 == 0:
            print("Relief", i, flush=True)
    return rows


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
    require(town["registry"], "registry drift")
    area = sh.union_all([plan.halo(k) for k in codes]).intersection(boundary)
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


# Freeze site exclusions for PRs not yet on main. The snapshots supply
# evidence only. No code from another revision runs during the build.
PRIOR = [
    (
        "bfa1c9c1606e8af1224fad20455caca599386502",
        "docs/snowrecon_furano_roads.json",
        "e342b104339348b30d4cb6f97d6a6293005c8d47295c4d955bebddd78e524f73",
    ),
    (
        "ccb6e8fceb2ff097120ab442e043518f5e4c5084",
        "docs/snowrecon_rankoshi_resume.json",
        "6632131a23b3071f78f60335c47285ccb1fc6b87f4b9eacf6166447dd2804366",
    ),
    (
        "14f2045807850ecf8fb2b20ecf394687cf50fe97",
        "docs/snowrecon_fringe_g02_22.json",
        "838eb420bc8068bce85bc3fb8f11c4308c0a0789d323fd1054baeccef1f488e4",
    ),
]


def pinned(commit, path, digest):
    proc = subprocess.run(
        ["git", "show", commit + ":" + path], cwd=ROOT, capture_output=True
    )
    raw = (
        proc.stdout
        if not proc.returncode
        else subprocess.check_output(
            [
                "curl",
                "-fsSL",
                "--retry",
                "2",
                "--max-time",
                "90",
                f"https://raw.githubusercontent.com/Horizon88/land-app/{commit}/{path}",
            ]
        )
    )
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(path)
    return json.loads(raw)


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
    require(not set(TOWNS).intersection(prior[-1]["towns"]), "overlap with R99 surveys")
    prior.append(inputs.cached_payload(inputs.NISEKO_SEARCH))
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
        self.policy = dict(self.policy, regions={"Kamikawa": "v1"})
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
            region="Kamikawa",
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
            result = self.restation(name, row, base, geom, roads, "Kamikawa", m)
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
        if miss:
            row["gate"] = "unverified"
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
        row.update(gate="find", cat=True, tbar=bool(result["lift"]))
        require(not miss and card["lane"] == "verify-doyu", "registry hold")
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
                    "https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_ashibetsu_g02_22.html#"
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
        r["stage1"] = r["screen"]
        r["box"] = sh.geometry.mapping(box)
    rows = {r["code"]: r for r in town["cells"]}
    town["stage2"], town["parcel_tiles"] = grid.stage_two(rows, ordered=True)


def survey(cell, budget):
    # Native cell observations are not assembly MSRs. Charge all unique tiles.
    geom = plan.halo(cell["code"])
    keys = c.tiles(geom)
    if not budget.reserve(keys, 0):
        return dict(gate="limit", reason="group tile budget")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda k: b.lidar.load(*k, 17) is not None, sorted(keys)))
    _, _, ratio, span, sha = b.lidar.surface(geom)
    return dict(
        gate="observed" if ratio else "no data", ratio=ratio, relief_m=span, sha256=sha
    )


def diagnose_voids(report):
    """Replay only explicit 404s. Never fill a missing tile or waive coverage."""

    def missing(x, y, z):
        require(report["native"][f"{z}/{x}/{y}"] == "404", "not a recorded void")
        return None

    with patch.object(b.lidar, "load", missing):
        for t in report["towns"].values():
            for cell in t["cells"]:
                native = cell["native"]
                if native["ratio"] != 0:
                    continue
                geom = plan.halo(cell["code"])
                if not all(
                    report["native"][f"17/{x}/{y}"] == "404" for x, y in plan.keys(geom)
                ):
                    continue
                row = dict(
                    dem1a_sha256=native["sha256"], town=cell["town"], stage="survey"
                )
                native["voids"] = gaps(geom, row, False)
                require(
                    "bounds" not in native["voids"], "no bounds for missing surface"
                )


def worklist(town, rows, studies, paths):
    cells = [plan.halo(r["code"]) for r in town["cells"]]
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
        "furano", site["km"]["furano"], site["view_clear_m"]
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
                # Preserve the explicit null mode of indeterminate diagnostic rows.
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
            [k for k in row["cells"] if plan.halo(k).intersects(g)],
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


def run(scratch, survey_only=False):
    rows = relief()
    order, baseline, windows = schedule(rows)
    selected = [r for r in order if r["selected"]]
    count = sum(r["selected"] for r in baseline)
    require(len(selected) > count, "no gain; inspect contiguous clusters")
    print(
        "tile-aware",
        len(selected),
        "baseline",
        count,
        selected[-1]["cumulative"],
        flush=True,
    )
    towns = {
        name: dict(
            region="Kamikawa",
            cells=[
                dict(rows[x["code"]])
                for x in selected
                if rows[x["code"]]["town"] == name
            ],
        )
        for name in TOWNS
    }
    towns = {k: v for k, v in towns.items() if v["cells"]}
    pins = {}
    runner = Search(towns, pins)
    budget = runner.budget
    osm = b.scan.road_index()
    for name, t in towns.items():
        screen(t, osm)
        print(name, "stage two", Counter(x["screen"] for x in t["cells"]), flush=True)
        for i, cell in enumerate(t["cells"]):
            cell["native"] = survey(cell, budget)
            require("sha256" in cell["native"], "selected window omitted")
            if i % 5 == 0:
                print("survey", i + 1, len(budget.keys), flush=True)
    require(len(budget.keys) == selected[-1]["cumulative"], "tile math drift")
    for name, t in towns.items():
        if survey_only:
            t["codes"] = [r["code"] for r in t["cells"]]
            ((_, pin, _, _, _),) = old.windows({name: t})
            require(t["registry"], "registry drift")
            t.update(expected_xml=pin["sha256"], trials=[])
            t["funnel"] = summarize(t)
            continue
        lots_in_window, mask = lots(name, t, scratch)
        print(name, "whole lots", len(lots_in_window), flush=True)
        sh.prepare(mask)
        idx = b.layers(mask)
        pistes = b.ski_index()
        inventory = old.pipeline.current_inventory(
            name, lots_in_window, idx, bst.public_index(mask), pistes
        )
        search(name, t, lots_in_window, idx, pistes, inventory, runner)
        t["funnel"] = summarize(t)
        print(name, t["funnel"], flush=True)
    sites = runner.sites
    for s in sites:
        for name in ("furano", "tokachidake"):
            if name in book()["targets"]:
                sight_line(s, budget, name)
        s["id"] = "R100-" + s["fingerprint"][:12]
    sites.sort(key=resume.rank_key)
    for x in order:
        k = x["code"]
        x.update(
            rows[k],
            keys=sorted(windows[k]),
            gate="measured" if x["selected"] else "limit",
        )
    scratch.account()
    require(
        set(scratch.cache.pins) <= {f"17/{x}/{y}" for x, y in budget.keys},
        "unbudgeted tile",
    )
    return dict(
        status="archive_pending" if survey_only else "complete",
        census=dict(Counter(x["town"] for x in rows.values())),
        order=order,
        baseline=count,
        measured=len(selected),
        planned=selected[-1]["cumulative"],
        slots=budget.used,
        tiles=len(budget.keys),
        towns=towns,
        sites=sites,
        road_tiles=pins,
        native=scratch.cache.pins,
        missing_z17=sorted(k for k, v in scratch.cache.pins.items() if v == "404"),
        peak_bytes=scratch.peak,
        cache_bytes=scratch.cache.peak,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--survey-only",
        action="store_true",
        help="Stop before XML and mark downstream stages pending",
    )
    args = parser.parse_args()
    with workspace() as scratch:
        report = run(scratch, args.survey_only)
    diagnose_voids(report)
    (ROOT / inputs.ASHIBETSU_PACKET).write_text(packet(report["sites"]))
    (ROOT / inputs.ASHIBETSU).write_text(
        encode(inputs.stamped(inputs.ASHIBETSU, report))
    )
    print(
        report["measured"],
        "measured",
        report["tiles"],
        "tiles",
        len(report["sites"]),
        "sites",
        report["status"],
        report["peak_bytes"],
        "scratch bytes",
    )


if __name__ == "__main__":
    main()
