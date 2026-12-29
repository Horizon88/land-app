"""Run 106. Test adjacent whole lots against unchanged lift and assembly gates."""

from collections import Counter

# Bounded cache and guard follow the Run 104 field protocol.
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import socket
import threading
import urllib.request
from contextlib import contextmanager
from functools import lru_cache
from unittest.mock import patch

import numpy as np
import shapely as sh

import snowrecon_fringe_g02_22 as fringe
from snowrecon_fringe_g02_22 import b, bst, c, inputs, resorts, require

from itertools import combinations
import snowrecon_tbar as lift

SOURCES = "scripts/snowrecon_lift_growth_sources.json"
MAX_ADDED = 3
MAX_GROWTH = 0.50
MAX_TRIALS = 40
ROOT = inputs.ROOT
MOJ = "scripts/snowrecon_moj2026.json"
BOOK = "docs/snowrecon_candidate_book.json"
LIMIT = 1024**3
MAX_CACHE = 200_000_000
GSI = re.compile(
    r"https://cyberjapandata\.gsi\.go\.jp/xyz/(?:dem5a_png|dem_png)/15/[0-9]+/[0-9]+\.png"
)
ORIGINAL = resorts.CACHE


def space():
    require(shutil.disk_usage("/").free >= 2 * 1024**3, "under 2 GiB free")


def allowed(url):
    require(GSI.fullmatch(url), "network denied")


@contextmanager
def guard():
    original = urllib.request.OpenerDirector.open
    connect = socket.socket.connect
    permitted = threading.local()

    def guarded_connect(sock, address):
        require(getattr(permitted, "active", False), "network denied")
        return connect(sock, address)

    def checked(self, url, *args, **kwargs):
        allowed(url if isinstance(url, str) else url.full_url)
        permitted.active = True
        try:
            return original(self, url, *args, **kwargs)
        finally:
            permitted.active = False

    with (
        patch.object(urllib.request.OpenerDirector, "open", checked),
        patch.object(socket.socket, "connect", guarded_connect),
        patch.object(
            subprocess, "Popen", side_effect=ValueError("nonlocal subprocess")
        ),
    ):
        yield


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


class Terrain:
    def __init__(self, path):
        self.path = path
        self.size = self.peak = 0
        self.pins = {}
        self.lock = threading.Lock()

    @lru_cache(160)
    def tile(self, z, x, y):
        require(z in (14, 15), "coarse zoom")
        key = f"{z}-{x}-{y}.png"
        p = next(
            (
                root / key
                for root in (ORIGINAL, b.routes.CACHE, self.path)
                if (root / key).exists()
            ),
            None,
        )
        if p is None and z == 15:
            space()
            raw = fringe.download(
                b.lidar.dem.GSI.format(layer="dem5a_png", z=z, x=x, y=y)
            )
            with self.lock:
                p = self.path / key
                if not p.exists():
                    self.size += len(raw)
                    require(self.size <= MAX_CACHE, "z15 cap")
                    p.write_bytes(raw)
                    self.account()
        if not p or not p.stat().st_size:
            self.pins[key] = "missing"
            return None
        self.pins[key] = digest(p)
        return b.core.read_tile(p, japan=True)

    def account(self):
        self.peak = max(self.peak, sum(p.stat().st_size for p in self.path.iterdir()))
        require(self.peak <= LIMIT, "scratch cap")

    def stitch(self, url, left, top, right, bottom, decode, **kwargs):
        z = int(url(left, top).split("/")[-3])
        grid = np.full(
            ((bottom - top + 1) * 256, (right - left + 1) * 256),
            np.nan,
            dtype=np.float32,
        )
        for x in range(left, right + 1):
            for y in range(top, bottom + 1):
                tile = self.tile(z, x, y)
                if tile is not None:
                    i, j = (y - top) * 256, (x - left) * 256
                    grid[i : i + 256, j : j + 256] = tile
        return grid


@contextmanager
def workspace():
    space()
    folder = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr106"))
    folder.mkdir(mode=0o700)
    terrain = Terrain(folder)
    try:
        with (
            guard(),
            patch.object(resorts, "tile", terrain.tile),
            patch.object(b.scan, "mosaic", terrain.stitch),
        ):
            yield terrain
    finally:
        terrain.tile.cache_clear()
        shutil.rmtree(folder)


def claimed():
    used = set()
    hashes = set()
    for s in b.read(inputs.BATCH)["plots"].values():
        used.update(bst.parcel_keys(s["municipality"], inputs.parcel_refs(s)))
        hashes.update(
            c.digest(sh.geometry.shape(g)) for g in s.get("parcel_geometries", [])
        )
    for path, field in [
        (inputs.DECISIONS, "cards"),
        (inputs.CURRENT_CARDS, "cards"),
        (inputs.RESUME, "sites"),
        (inputs.NISEKO_SEARCH, "sites"),
        (inputs.FRINGE, "sites"),
        (inputs.FURANO_ROADS, "sites"),
        (BOOK, "groups"),
    ]:
        for group in b.read(path)[field]:
            for site in [group, *group.get("alternatives", [])]:
                lots = site["map"]["parcels"]
                used.update(
                    bst.parcel_keys(site.get("town") or site["municipality"], lots)
                )
                hashes.update(c.digest(sh.geometry.shape(p["geometry"])) for p in lots)
    for r in b.read(inputs.WHOLELOT)["records"]:
        if r["tier"] == "discretion":
            hashes.update(p["fingerprint"] for p in r["lots"])
    # The reviewed book projection is already covered by main's lot evidence.
    require(set(b.read(SOURCES)["book_lots"]) <= hashes, "book exclusion drift")
    for site in inputs.cached_payload(inputs.CAPACITY_NEW_SITES)["sites"].values():
        hashes.update(p[0] for p in site["tiers"][0]["lots"])
    # A concurrent Run 105 may have published new exclusions since this snapshot.
    previous = ROOT / "docs/snowrecon_cache_complete.json"
    if previous.exists():
        require(
            not json.loads(previous.read_bytes())["sites"],
            "refresh exclusion snapshot for Run 105 finds",
        )
    return used, hashes


def native_path(key):
    name = "dem1a_png-" + key.replace("/", "-") + ".png"
    primary = Path(os.getenv("SNOWRECON_DEM_CACHE", "/tmp/bst125/dem")) / name
    if primary.is_file() and primary.stat().st_size:
        return primary
    # Earlier SnowRecon surveys used separate caches. Only a matching
    # manifest or a complete surface replay can qualify a tile.
    for folder in os.getenv(
        "SNOWRECON_VIEW_CACHES",
        "/tmp/r70/cache:/tmp/sr65/dem:/tmp/r75f/dem:/tmp/r74/lidar:/tmp/r73/lidar:/tmp/hbnew/dem:/tmp/run64/dem:/tmp/r70/dem",
    ).split(os.pathsep):
        candidate = Path(folder) / name
        if candidate.is_file():
            return candidate
    return primary


def keys(g):
    return [f"17/{x}/{y}" for x, y in sorted(c.tiles(g), key=lambda p: p[::-1])]


def road_index(osm):
    lines = []
    checked = {}
    metadata = {}
    pins = {}
    for manifest in (
        b.read(inputs.RDCL),
        b.read(inputs.FURANO_ROADS_RDCL),
        b.read(inputs.FRINGE_RDCL),
        b.read(inputs.RANKOSHI_MANIFEST),
        b.read(inputs.FRINGE)["road_tiles"],
    ):
        for key, value in manifest.items():
            require(pins.setdefault(key, value) == value, "conflicting road pin")
    for key, h in sorted(pins.items()):
        path = b.routes.CACHE / "gsi_rdcl" / (key + ".geojson")
        if h == "404" or not path.is_file() or digest(path) != h:
            continue
        checked[key] = h
        for ft in json.loads(path.read_bytes())["features"]:
            if ft["geometry"]["type"] == "LineString" and b.scan.public_rdcl(
                ft["properties"]
            ):
                meta = ft["properties"]
                metadata[len(lines)] = dict(
                    rdCtg=meta["rdCtg"],
                    rnkWidth=meta["rnkWidth"],
                    state=meta["state"],
                    tile=key,
                    sha256=h,
                )
                lines.append(sh.geometry.shape(ft["geometry"]))
    tree = sh.STRtree(lines)
    tree.rdcl = metadata
    return (osm, tree), checked


def offline_loader(verified):
    @lru_cache(64)
    def load(x, y, z, layer="dem1a_png"):
        key = f"{z}/{x}/{y}"
        require(
            z == 17 and layer == "dem1a_png" and key in verified,
            "uncertified native tile " + key,
        )
        path = native_path(key)
        require(digest(path) == verified[key], "native cache drift")
        return b.core.read_tile(path, japan=True)

    return load


class LocalBudget(c.Budget):
    def __init__(self, verified):
        super().__init__(tiles=len(verified), components=float("inf"))
        self.verified = verified
        self.missing = set()

    def reserve(self, keys, count=1):
        out = {f"17/{x}/{y}" for x, y in keys} - self.verified.keys()
        if out:
            self.missing.update(out)
            return False
        return super().reserve(keys, count)


def verified_tiles(pins):
    return {
        k: h
        for k, h in pins.items()
        if native_path(k).is_file() and digest(native_path(k)) == h
    }


def lift_test(g, access):
    grid = lift.elevation_grid(sh.make_valid(g), stitch=b.scan.mosaic)
    if grid is None:
        return dict(reason="no_data", fits=None)
    z, _, scale, source, pixels, inverse, project = grid
    point = project(np.array([access]))[0] * scale

    def height(a):
        return lift.map_coordinates(
            z, np.moveaxis(a[..., ::-1] / scale - 0.5, -1, 0), order=1
        )

    result, detail = lift.search(
        sh.transform(pixels, lambda a: a * scale), height, point, diagnose=True
    )
    out = dict(fits=bool(result), dem=source, reason=detail["reason"])
    if result:
        metrics, xy, _ = result
        out.update(metrics, line=inverse(xy / scale).tolist())
    elif "xy" in detail:
        out.update(line=inverse(np.array(detail["xy"]) / scale).tolist())
    return out


def resolve(seed, rows):
    index = {c.digest(g): i for i, (g, p, h) in enumerate(rows)}
    return [rows[index[h]] for h in seed["lots"]]


def shape(parts):
    return sh.union_all([x[0] for x in parts])


def lot(row, crs):
    g, p, _ = row
    return dict(
        fingerprint=c.digest(g),
        所在=p["所在"],
        地番=p["地番"],
        geometry=sh.geometry.mapping(g),
        area_m2=b.core.to_metres(g, crs).area,
    )


def eligibility(g, idx, pistes):
    return b.status(g, idx) in ("none", "notice") and not b.ski_overlap(g, pistes)


def extension(g, base, line):
    axis = line[1] - line[0]
    axis /= np.linalg.norm(axis)
    a = sh.get_coordinates(g) @ axis
    b0 = sh.get_coordinates(base) @ axis
    return max(0, float(a.max() - b0.max()), float(b0.min() - a.min()))


def options(seed, base, rows, idx, pistes, exclude):
    geom = shape(base)
    crs = b.core.local_crs(geom)
    local = b.core.to_metres(geom, crs)
    line = np.array(
        b.core.to_metres(sh.LineString(seed["attempt"]), crs).coords, dtype=float
    )[:, :2]
    near = geom.buffer(0.0005)
    used, hashes = exclude
    neighbors = [
        r
        for r in rows
        if near.intersects(r[0])
        and c.digest(r[0]) not in hashes
        and not used.intersection(bst.parcel_keys(seed["town"], [r[1]]))
    ]
    geoms = [x[0] for x in base + neighbors]
    edges = b.graph(geoms, idx[-1])
    touch = sorted({j for i, j in edges if i < len(base) <= j})
    clear, _ = b.filter_lots(geoms, *idx[:2])
    require(set(range(len(base))) <= set(clear), "seed forest")
    pool = []
    for j in touch:
        row = neighbors[j - len(base)]
        g = row[0]
        area = b.core.to_metres(g, crs).area
        if (
            j not in clear
            or area > MAX_GROWTH * local.area
            or not eligibility(g, idx, pistes)
        ):
            continue
        fp = c.digest(g)
        along = extension(b.core.to_metres(g, crs), local, line)
        priority = 0 if fp in seed["gap"] else 1 if along > 0 else 2
        pool.append(((priority, -along, fp), row, area))
    return crs, local.area, sorted(pool, key=lambda x: x[0])


def choose(pool, area):
    # Keep every singleton ahead of larger combinations in its priority class.
    for priority in range(3):
        for n in range(1, MAX_ADDED + 1):
            for group in combinations(pool, n):
                if (
                    group[0][0][0] == priority
                    and sum(x[2] for x in group) <= MAX_GROWTH * area
                ):
                    yield [x[1] for x in group]


def inventory(seeds):
    pins = {Path(r["url"]).name: r for r in b.read(MOJ)}
    boundaries = b.scan.boundaries()
    zones = {}
    for s in seeds:
        name = s["town"]
        if name in zones:
            continue
        features = [f for f in boundaries if f["properties"]["N03_004"] == name]
        require(
            {f["properties"]["N03_007"] for f in features} == {s["archive"][:5]},
            "archive town",
        )
        zones[name] = sh.union_all(
            [sh.make_valid(sh.geometry.shape(f["geometry"])) for f in features]
        )
    mask = sh.union_all([g.envelope.buffer(0.03) for g in zones.values()])
    sh.prepare(mask)
    roads = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: roads(mask=mask)):
        idx = b.layers(mask)
    pistes = b.ski_index()
    (_, rdcl), road_pins = road_index(idx[4])
    for name, border in zones.items():
        space()
        group = [s for s in seeds if s["town"] == name]
        (archive,) = {s["archive"] for s in group}
        path = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj")) / archive
        pin = pins[archive]
        require(
            path.stat().st_size == pin["bytes"]
            and digest(path) == pin["sha256"]
            and {s["sha256"] for s in group} == {pin["sha256"]},
            "archive drift",
        )
        sh.prepare(border)
        print("Reading", name, flush=True)
        lots = [
            (g, p, pin["sha256"])
            for g, p in b.whole_lots(fringe.stream(path))
            if border.covers(g)
        ]
        for seed in group:
            yield seed, lots, idx, pistes, rdcl, road_pins


def assess(seed, base, idx, pistes, runner):
    # The seed is intentionally reused. Other groups were excluded before growth.
    runner.used.clear()
    runner.hashes.clear()
    runner.sites.clear()
    runner.budget.missing.clear()
    detail = dict(town=seed["town"])
    runner.test(detail, base, idx, pistes)
    missing = sorted(runner.budget.missing)
    if missing:
        detail.update(gate="dem1a_pending", missing=missing)
        return detail, None
    if not runner.sites:
        return detail, None
    (site,) = runner.sites
    detail["needs"] = site["needs"]
    if not improves(seed, site):
        detail["gate"] = "no_reduction"
        return detail, None
    detail["gate"] = "improved"
    return detail, site


def run(terrain):
    src = b.read(SOURCES)
    verified = verified_tiles(src["native"])
    print("Native", len(verified), flush=True)
    exclude = claimed()
    towns = {
        s["town"]: dict(
            region="Shiribeshi", registry=any(n == s["town"] for _, n in b.japan.LISTED)
        )
        for s in src["seeds"]
    }
    with patch.object(fringe, "claimed", lambda: (set(), set())):
        runner = fringe.Search(towns, {})
    runner.budget = LocalBudget(verified)
    result = []
    for seed, rows, idx, pistes, rdcl, road_pins in inventory(src["seeds"]):
        space()
        base = resolve(seed, rows)
        crs, area, pool = options(seed, base, rows, idx, pistes, exclude)
        trials = []
        control = lift_test(shape(base), seed["low"])
        parent = dict(
            seed,
            control=control,
            base=[lot(r, crs) for r in base],
            area_m2=area,
            registry=towns[seed["town"]]["registry"],
            neighbors=len(pool),
            variants=trials,
        )
        result.append(parent)
        print(seed["id"], "neighbors", len(pool), flush=True)
        for extra in choose(pool, area):
            space()
            full = base + extra
            g = shape(full)
            if b.seam_overlap([r[0] for r in full], crs) or not eligibility(
                g, idx, pistes
            ):
                continue
            added = [lot(r, crs) for r in extra]
            growth = sum(x["area_m2"] for x in added) / area
            require(growth <= MAX_GROWTH, "growth cap")
            footprint = keys(g)
            missing = [k for k in footprint if k not in verified]
            lift_record = lift_test(g, seed["low"])
            row = dict(
                fingerprint=c.digest(g),
                added=added,
                growth=growth,
                lift=lift_record,
                keys=footprint,
                missing=missing,
            )
            trials.append(row)
            if missing:
                row["review"] = dict(gate="dem1a_pending")
            else:
                with (
                    patch.object(b.lidar, "load", offline_loader(verified)),
                    patch.object(b.scan, "gsi_road_index", lambda *a, **kw: rdcl),
                ):
                    review, site = assess(seed, full, idx, pistes, runner)
                row["review"] = review
                if site:
                    row["site"] = site
            row["missing"] = sorted(
                set(missing) | set(row["review"].pop("missing", []))
            )
            if len(trials) >= MAX_TRIALS:
                break
        parent["best"] = best(trials)
    terrain.account()
    return dict(
        seeds=result,
        verified=len(verified),
        coarse=terrain.pins,
        roads=road_pins,
        peak_bytes=terrain.peak,
        cache_bytes=terrain.size,
    )


def improves(seed, site):
    return not site["miss"] and set(site["needs"]) < set(seed["needs"])


def best(trials):
    """Diagnostic priority only. Never infer a smaller needs set from a coarse fit."""
    if not trials:
        return None
    return min(
        trials,
        key=lambda v: (
            v["lift"]["fits"] is not True,
            v["review"]["gate"] != "dem1a_pending",
            len(v["added"]),
            len(v["missing"]),
            v["growth"],
        ),
    )["fingerprint"]


def main():
    with workspace() as terrain:
        report = run(terrain)
    rows = [v for s in report["seeds"] for v in s["variants"]]
    sites = [r["site"] for r in rows if "site" in r]
    require(
        not sites,
        "Rank audited improvements and integrate in Plot Swipe before publication",
    )
    report["sites"] = sites
    (ROOT / inputs.LIFT_GROWTH_PACKET).write_text(fringe.packet(sites))
    (ROOT / inputs.LIFT_GROWTH).write_text(
        fringe.encode(inputs.stamped(inputs.LIFT_GROWTH, report))
    )
    print(
        len(rows),
        "variants",
        sum(r["lift"]["fits"] is True for r in rows),
        "coarse fits",
        Counter(r["review"]["gate"] for r in rows),
        len(sites),
        "improvements",
        terrain.peak,
        "peak scratch bytes",
    )


if __name__ == "__main__":
    main()
