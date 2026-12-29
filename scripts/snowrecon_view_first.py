"""Run 104. Coarse summit queue, with no native or cadastral downloads."""

import argparse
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
from snowrecon_fringe_g02_22 import b, bst, c, inputs, old, resorts, require

TOWNS = "赤井川村,小樽市,仁木町,余市町,京極町,倶知安町,喜茂別町,蘭越町,ニセコ町,真狩村,伊達市,豊浦町,留寿都村".split(
    ","
)
ROOT = inputs.ROOT
MOJ = "scripts/snowrecon_moj2026.json"
BOOK = "docs/snowrecon_candidate_book.json"
LIMIT = 3 * 1024**3 // 2
MAX_CACHE = 300_000_000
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
    folder = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr104"))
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


def cells(names):
    currency = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    result = {n: {} for n in names}
    for k, r in old.scope(names).items():
        name, region, _, cm, _, verdict = currency["cells"][k][:6]
        if verdict == "pass":
            require(name == r["town"] and region == r["region"], k)
            fit = currency["regions"][region]["G02-22"]
            result[name][k] = cm - (fit["mesh_cm_star"] + fit["mesh_se_cm"])
    return result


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
    return used, hashes


def archives(names, depths):
    towns = {k: dict(codes=sorted(depths[k])) for k in names}
    root = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj"))
    for name, pin, _, boundary, _ in old.windows(towns):
        path = root / Path(pin["url"]).name
        verified = (
            path.is_file()
            and path.stat().st_size == pin["bytes"]
            and digest(path) == pin["sha256"]
        )
        yield (
            name,
            dict(
                archive=path.name,
                sha256=pin["sha256"],
                registry=towns[name]["registry"],
                verified=verified,
            ),
            path,
            boundary,
        )


def component_pool(names, terrain):
    depths = cells(names)
    inventory = list(archives(names, depths))
    require([n for n, *_ in inventory] == names, "municipality census")
    used, hashes = claimed()
    print(
        "inventory",
        [(n, p["verified"], len(depths[n])) for n, p, *_ in inventory],
        flush=True,
    )
    mask = sh.union_all(
        [boundary.envelope.buffer(0.03) for _, _, _, boundary in inventory]
    )
    sh.prepare(mask)
    # Avoid materialising island-wide road linework. The existing filters
    # still see every way within the town boundaries and their border belt.
    roads = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: roads(mask=mask)):
        idx = b.layers(mask)
    public = bst.public_index(mask)
    pistes = b.ski_index()
    for name, pin, path, boundary in inventory:
        space()
        print("town", name, flush=True)
        codes = sorted(depths[name])
        boxes = [b.cell(k) for k in codes]
        tree = sh.STRtree(boxes)
        area = sh.union_all(boxes)
        sh.prepare(area)
        sh.prepare(boundary)
        stats = dict(pin, cells=len(codes))
        pool = []
        if pin["verified"]:
            lots = [
                (g, p, pin["sha256"])
                for g, p in b.whole_lots(fringe.stream(path))
                if area.intersects(g) and boundary.covers(g)
            ]
            counts, studies, _ = c.inventory(lots, idx, public, pistes)
            stats.update(counts)
            stats["shared"] = 0
            for relief, group, g, m2, source in studies:
                parts = [lots[i] for i in group]
                ids = [c.digest(x[0]) for x in parts]
                if hashes.intersection(ids) or used.intersection(
                    bst.parcel_keys(name, [x[1] for x in parts])
                ):
                    stats["shared"] += 1
                    continue
                hits = sorted(codes[i] for i in tree.query(g, predicate="intersects"))
                pool.append(
                    (
                        g,
                        dict(
                            fingerprint=c.digest(g),
                            lots=ids,
                            ha=m2 / 1e4,
                            relief=relief,
                            dem=source,
                            codes=hits,
                        ),
                    )
                )
        else:
            for code, g in zip(codes, boxes):
                relief, source = c.coarse(g)
                pool.append(
                    (
                        g,
                        dict(
                            fingerprint=c.digest(g),
                            lots=[],
                            ha=None,
                            relief=relief,
                            dem=source,
                            codes=[code],
                        ),
                    )
                )
        print(name, stats, len(pool), flush=True)
        yield (
            name,
            stats,
            pool,
            depths[name],
            idx,
            pistes,
            ({c.digest(r[0]): r for r in lots} if pin["verified"] else {}),
        )


# Only the two unmerged sources need projections. Commit IDs document
# provenance and are never resolved during a build.
SOURCES = "scripts/snowrecon_view_first_sources.json"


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


def surface_pins(g, expected):
    # Match the entire ordered little-endian height stream, including 404s.
    # Never credit a tile on a partial match or a zero-byte cache entry.
    paths = {k: native_path(k) for k in keys(g)}
    if not all(p.is_file() for p in paths.values()):
        return {}
    h = hashlib.sha256()
    found = {}
    for key, p in paths.items():
        h.update((key + ":").encode())
        if p.stat().st_size:
            h.update(
                b.core.read_tile(p, japan=True).astype("<f8", copy=False).tobytes()
            )
            found[key] = digest(p)
        else:
            h.update(b"404")
    return found if h.hexdigest() == expected else {}


def native_inventory():
    found = {}
    counts = {}

    def add(source, pairs):
        before = len(found)
        for k, v in pairs.items():
            require(found.setdefault(k, v) == v, "inconsistent native pin")
        counts[source] = counts.get(source, 0) + len(found) - before

    niseko = inputs.cached_payload(inputs.NISEKO_SEARCH)
    resume = inputs.cached_payload(inputs.RESUME)
    current = inputs.cached_payload(inputs.FRINGE)
    finish = b.read(SOURCES)
    earlier = inputs.cached_payload(inputs.RANKOSHI_RESUME)
    require(not earlier["sites"], "additional exclusions needed")
    for source, data in [("R99", current), ("R101", finish)]:
        add(
            source,
            {
                k: h
                for k, h in data["native"].items()
                if h != "404"
                and native_path(k).is_file()
                and digest(native_path(k)) == h
            },
        )
    for town in niseko["towns"].values():
        for r in town["cells"]:
            if r["native"].get("sha256"):
                add("R96", surface_pins(b.cell(r["code"]), r["native"]["sha256"]))
    for r in earlier["groups"]["rankoshi-deferred"]["rows"]:
        if r.get("sha256") and r.get("code"):
            add("R98", surface_pins(b.cell(r["code"]), r["sha256"]))
    outlines = {
        r["outline"]: r.get("dem1a_sha256")
        for group in resume["groups"].values()
        for r in group["rows"]
        if "outline" in r
    }
    for site in resume["sites"]:
        add(
            "R93",
            surface_pins(
                sh.geometry.shape(site["map"]["base"]),
                outlines.get(site["fingerprint"]),
            ),
        )
    return found, counts


def targets():
    extra = {"kiroro": ("way", 1081650641)}
    pins = {}
    for _, ref in {**resorts.ANCHORS, **extra}.values():
        path = ORIGINAL / f"{ref}.json"
        pins[path.name] = digest(path)
    areas, _ = resorts.anchors(extra)
    peaks = {}
    for k, g in areas.items():
        used = set()
        point = (
            resorts.yotei_peak(g, used) if k == "yotei" else resorts.highest(g, used)
        )
        require(point is not None, "missing target " + k)
        peaks[k] = dict(point=point, dem=sorted(used))
    return peaks, pins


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


def near_road(g, trees):
    crs = b.core.local_crs(g)
    projected = b.core.to_metres(g, crs)
    for kind, tree in zip(("osm", "gsi_rdcl"), trees):
        local = tree.geometries.take(tree.query(g.envelope.buffer(0.025)))
        if (
            len(local)
            and sh.distance(projected, b.core.to_metres(local, crs)).min() <= 1000
        ):
            return kind
    return None


def rank_key(row):
    return (
        -len(row["clear"]),
        "yotei" not in row["clear"],
        -row["margin_cm"],
        min(row["km"].values()),
        -(row["relief"] or 0),
        not row["road"],
        row["fingerprint"],
    )


def screen(name, g, row, depths, peaks, lifts, roads, verified):
    used = set()
    top = resorts.highest(g, used)
    margins = {}
    for key, t in peaks.items():
        margins[key] = (
            resorts.clearance(
                top, t["point"], lambda x, y: resorts.elevation(x, y, used)
            )
            if top
            else None
        )
    clear = sorted(
        k
        for k, v in margins.items()
        if v is not None and v >= inputs.MIN_VIEW_CLEARANCE_M
    )
    snow = max(row["codes"], key=lambda k: (depths[k], k))
    km = {
        key: b.core.hav_km((g.centroid.y, g.centroid.x), v["point"][::-1])
        for key, v in lifts.items()
    }
    row.update(
        town=name,
        observer=top,
        view_dem=sorted(used),
        margins=margins,
        clear=clear,
        snow_cell=snow,
        margin_cm=depths[snow],
        km=km,
        road=near_road(g, roads),
        outline=sh.geometry.mapping(g.simplify(0.000015)),
        bounds=list(g.bounds),
    )
    if not clear:
        row["gate"] = "view_unknown" if None in margins.values() else "blocked"
        return
    footprint = keys(g)
    missing = [k for k in footprint if k not in verified]
    row.update(
        keys=footprint,
        missing=missing,
        gate="archive_pending"
        if not row["lots"]
        else "dem1a_pending"
        if missing
        else "measure",
    )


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


def measure(row, base, idx, pistes, runner):
    record = {}
    cap = runner.budget
    cap.missing.clear()
    choices = fringe.resume.component(record, base, cap, idx[-1])
    trials = record.setdefault("trims", [])
    for subset in choices or ():
        result = dict(town=row["town"], stage="trim")
        runner.test(result, [base[i] for i in subset], idx, pistes)
        trials.append(result)
        # #138 retest expands a connected trim only for a failed lift fit.
        if result["gate"] != "tbar":
            break
    row["measurement"] = record
    row["gate"] = trials[-1]["gate"] if trials else record["gate"]
    if cap.missing:
        row["extra_missing"] = sorted(cap.missing)
        if row["gate"] == "limit":
            row["gate"] = "dem1a_pending"
    print("MSR", row["fingerprint"][:12], record, flush=True)


def classify_views(rows):
    """Flag close rays for review without changing any clearance or rank."""
    cutoff = inputs.MIN_VIEW_CLEARANCE_M
    band = b.read("scripts/snowrecon_us_gates.json")["discretion_margin_m"]
    targets = {k for row in rows for k in row["margins"]}
    available = {k for row in rows for k, m in row["margins"].items() if m is not None}
    for row in rows:
        margins = row["margins"]
        row["discretion"] = {
            k: m - cutoff
            for k, m in margins.items()
            if m is not None and abs(m - cutoff) <= band
        }
        if not row["clear"]:
            complete = available and all(margins[k] is not None for k in available)
            row["gate"] = "blocked" if complete else "view_unknown"
    return sorted(targets - available)


def run(names, terrain):
    verified, counts = native_inventory()
    print("verified native", len(verified), counts, flush=True)
    peaks, anchors = targets()
    lifts = b.read(inputs.DECISION_PROOF)["lifts"]
    towns = {}
    rows = []
    roads = None
    with patch.object(fringe, "claimed", claimed):
        runner = fringe.Search(towns, {})
    runner.budget = LocalBudget(verified)
    for name, stats, pool, depths, idx, pistes, parts in component_pool(names, terrain):
        stats.update(region="Shiribeshi", clear=0, measured=0)
        towns[name] = stats
        if roads is None:
            roads, road_pins = road_index(idx[4])
        for g, row in pool:
            space()
            screen(name, g, row, depths, peaks, lifts, roads, verified)
            rows.append(row)
            if row["clear"]:
                stats["clear"] += 1
            if row["gate"] == "measure":
                stats["measured"] += 1
                with (
                    patch.object(b.lidar, "load", offline_loader(verified)),
                    patch.object(
                        b.scan, "gsi_road_index", lambda *args, **kw: roads[1]
                    ),
                ):
                    measure(row, [parts[k] for k in row["lots"]], idx, pistes, runner)
        print(name, "clear", stats["clear"], "measured", stats["measured"], flush=True)
    queue = sorted([row for row in rows if row["clear"]], key=rank_key)
    for i, row in enumerate(queue, 1):
        row["rank"] = i
    terrain.account()
    require(
        not runner.sites,
        "audited find requires Plot Swipe integration before publication",
    )
    return dict(
        towns=towns,
        rows=rows,
        targets=peaks,
        lifts=lifts,
        native=verified,
        inventory=counts,
        snapshots=b.read(SOURCES)["sources"],
        unavailable_targets=classify_views(rows),
        coarse=terrain.pins,
        anchors=anchors,
        roads=road_pins,
        peak_bytes=terrain.peak,
        cache_bytes=terrain.size,
        sites=runner.sites,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--towns", required=True)
    names = parser.parse_args().towns.split(",")
    require(names == TOWNS, "expected the 13 belt towns in priority order")
    with workspace() as terrain:
        report = run(names, terrain)
    space()
    (ROOT / inputs.VIEW_FIRST_PACKET).write_text(fringe.packet(report["sites"]))
    (ROOT / inputs.VIEW_FIRST).write_text(
        fringe.encode(inputs.stamped(inputs.VIEW_FIRST, report))
    )
    print(
        len(report["rows"]),
        "screened",
        sum(t["clear"] for t in report["towns"].values()),
        "clear",
        report["peak_bytes"],
        "scratch bytes",
    )


if __name__ == "__main__":
    main()
