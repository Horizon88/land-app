"""Run 101. Only the surveys and belt assemblies deferred by Run 98."""

import hashlib
import io
import os
import shutil
import tempfile
import threading
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import numpy as np
import snowrecon_rankoshi_resume as prev
from PIL import Image
from snowrecon_rankoshi_resume import b, c, inputs, old, prior, require, resume

A, B = prev.A, prev.B
CAPS = {A: (120, 2600), B: (60, 1200)}
R98 = "ccb6e8fceb2ff097120ab442e043518f5e4c5084"
R99 = "381e4d972db2bc7afa4e4a5bc63a0dc634a63f0a"
PINS = {
    R98: (inputs.RANKOSHI_RESUME, "6632131a23b3071f78f60335c47285ccb1fc6b87f4b9eacf6166447dd2804366"),
    R99: (
        "docs/snowrecon_fringe_g02_22.json",
        "8e104e758d81edfe2e55df0030d28b8d7b620a627cd6fd7992a6a6eae6698186",
    ),
}
MB = 10**6


def guard():
    require(shutil.disk_usage(inputs.ROOT).free >= 1500 * MB, "less than 1.5 GB free")


class Tiles:
    """Read shared PNGs without writing. Bound the private decoded LRU by bytes."""

    def __init__(self, limit):
        require(0 < limit <= 400 * MB, "tile cache limit")
        self.limit = limit
        self.size = self.peak = 0
        self.cache = OrderedDict()
        self.pins = {}
        self.lock = threading.Lock()

    def load(self, x, y, z, layer="dem1a_png"):
        require(z == 17 and layer == "dem1a_png", "native DEM only")
        key = f"{z}/{x}/{y}"
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        guard()
        file = Path(os.getenv("SNOWRECON_DEM_CACHE", ".")) / f"{layer}-{z}-{x}-{y}.png"
        try:
            raw = (
                file.read_bytes()
                if file.exists()
                else b.lidar.dem.fetch(b.lidar.dem.GSI.format(layer=layer, x=x, y=y, z=z))
            )
        except HTTPError as exc:
            if exc.code != 404:
                raise
            raw = b""
        pin = hashlib.sha256(raw).hexdigest() if raw else "404"
        tile = None
        if raw:
            with Image.open(io.BytesIO(raw)) as image:
                require(image.size == (256, 256), key)
                tile = b.lidar.dem.decode_gsi(np.asarray(image.convert("RGB")))
        with self.lock:
            require(self.pins.setdefault(key, pin) == pin, "tile changed")
            if key not in self.cache:
                size = tile.nbytes if tile is not None else 0
                while self.cache and self.size + size > self.limit:
                    _, evicted = self.cache.popitem(last=False)
                    if evicted is not None:
                        self.size -= evicted.nbytes
                if size <= self.limit:
                    self.cache[key] = tile
                    self.size += size
                    self.peak = max(self.peak, self.size)
        return tile


def scope():
    require(hashlib.sha256(prev.REPORT.read_bytes()).hexdigest() == PINS[R98][1], "Run 98 drift")
    groups = inputs.cached_payload(inputs.RANKOSHI_RESUME)["groups"]
    a, belt = [[r.copy() for r in groups[k]["rows"] if r["gate"] == "limit"] for k in (A, B)]
    require(Counter(r["stage"] for r in a) == {"survey": 103}, "A census")
    require(Counter(r["stage"] for r in belt) == {"component": 9, "bst": 8}, "B census")
    return a, belt


def priority(r):
    if "code" in r:
        return -r["cm22"], r["niseko_km"], -(r["relief_5a"] or 0), r["code"]
    return -r["priority_cm"], r["km"]["niseko"], -r["coarse_m"], r["outline"], r["stage"]


def greedy(work, cap):
    remaining = list(work)
    while remaining:
        i = min(
            range(len(remaining)),
            key=lambda j: (len(remaining[j][1] - cap.keys), priority(remaining[j][0])),
        )
        row, keys, *args = remaining.pop(i)
        row.update(order=len(work) - len(remaining), keys=sorted(keys), new_keys=len(keys - cap.keys))
        yield row, args


def surveys(rows, cap, pins):
    work = [(r, c.tiles(b.cell(r["code"]))) for r in rows]
    out = []
    for row, _ in greedy(work, cap):
        guard()
        row.update(prior.survey(row, cap))
        if "ratio" in row:
            ratio = row["coverage_ratio"] = row.pop("ratio")
            if ratio < 1 or row["relief_m"] >= inputs.RETURN_MIN:
                if ratio >= b.lidar.MIN_COVERAGE:
                    require(cap.reserve(set()), "cell slots")
                row.update(prev.survey_terrain(row))
        out.append(row)
        print(A, row["order"], row["code"], row["gate"], len(cap.keys), flush=True)
    # Read missing keys from the loader's pinned responses rather than
    # downloading every evicted survey tile a second time.
    missing = [(x, y) for x, y in sorted(cap.keys) if pins[f"17/{x}/{y}"] == "404"]
    return {
        "rows": out,
        "funnel": prev.funnel(out),
        "tiles": len(cap.keys),
        "slots": cap.used,
        "missing_z17": missing,
    }, []


def inventory(rows):
    work, towns = [], {}
    for group in ("kiroro-side", "niseko-registry"):
        scope = {n: t for n, t in resume.scope(group).items() if any(r["town"] == n for r in rows)}
        for name, lots, _, studies, paths, idx, _, pistes in old.inventory(scope):
            lookup = {("component", c.digest(g)): ids for _, ids, g, *_ in studies}
            for ids in paths:
                lookup["bst", c.digest(prev.geom([lots[i] for i in ids]))] = ids
            for r in rows:
                if r["town"] != name:
                    continue
                base = [lots[i] for i in lookup[r["stage"], r["outline"]]]
                g = prev.geom(base)
                require(c.digest(g) == r["outline"], "MOJ drift")
                keys = c.study_keys(g) if r["stage"] == "component" else c.tiles(g)
                work.append((r, keys, base, idx, pistes))
        towns.update(scope)
    require(len(work) == len(rows), "incomplete inventory")
    return towns, work


def measure_rejected(row, geom):
    """The slot and keys were reserved before BST rejected the outline."""
    require(row["gate"] in {"geometry", "blocked"} and "coverage_ratio" not in row, "early gate")
    require(set(map(tuple, row["keys"])) == c.tiles(geom), "reservation drift")
    b.lidar.prefetch(geom)
    _, _, ratio, span, digest = b.lidar.surface(geom)
    row.update(coverage_ratio=ratio, relief_1a=span, dem1a_sha256=digest, native_only=True)


def belt(rows, cap):
    used = prev.exclusions()
    for commit, pair in PINS.items():
        used.update(prior.book_hashes(prior.bounds.pinned(commit, *pair)["sites"]))
    towns, work = inventory(rows)
    roads = [item[3][4] for item in work]
    manifest = {}
    access = b.access

    def nearest(point, tree, classes=None, *, details=False):
        if any(tree is osm for osm in roads):
            distance, _ = access(point, tree)
            mask = b.scan.zone(prev.sh.Point(point), min(1000, distance) + 5)
            tree = b.scan.combined_roads(tree, b.scan.gsi_road_index(mask, manifest=manifest))
        return access(point, tree, classes, details=details)

    def ordered():
        for row, args in greedy(work, cap):
            guard()
            yield row["order"], row, *args

    with patch.object(b, "access", nearest):
        group, sites = prev.belt(used, cap, (towns, ordered()))
    # Early geometry stops consume their original reserved slot. Record
    # native relief on the exact rejected outline without retrying any gate.
    for row, _, base, *_ in work:
        if row["gate"] in {"geometry", "blocked"}:
            measure_rejected(row, prev.geom(base))
    group["funnel"] = prev.funnel(group["rows"])
    group["road_tiles"] = manifest
    return group, sites


def stamp():
    product = inputs.RANKOSHI_FINISH
    return inputs.stamp(
        [p for p in inputs.dependencies(product) if p != inputs.FINISH_PACKET], product=product
    )


def packet(sites):
    return prev.packet(sites).replace("rankoshi_resume.html", "rankoshi_finish.html")


def main():
    guard()
    before = stamp()
    cache = Tiles(int(os.getenv("SNOWRECON_TILE_CACHE_MAX_MB", "400")) * MB)
    a, seeds = scope()
    groups = {}
    with patch.object(b.lidar, "load", cache.load), ThreadPoolExecutor(1) as pool:
        future = pool.submit(belt, seeds, c.Budget(*reversed(CAPS[B])))
        groups[A], _ = surveys(a, c.Budget(*reversed(CAPS[A])), cache.pins)
        groups[B], sites = future.result()
    prior.enrich(sites)
    for s in sites:
        s.update(id="R101-" + s["fingerprint"][:12], road_src=s["access"]["road_src"])
        if s["road_src"] == "gsi_rdcl":
            s["road_class"] = s["access"]["rdCtg"]
        if s["lane"] != "verify-doyu":
            s.pop("alternative_needs", None)
    sites.sort(key=prev.rank)
    require(len(sites) == groups[B]["funnel"]["total"]["finds"], "audit count")
    guard()
    require(before == stamp(), "inputs changed")
    csv = packet(sites)
    data = {
        "_inputs": {**before, inputs.FINISH_PACKET: hashlib.sha256(csv.encode()).hexdigest()},
        "pins": PINS,
        "groups": groups,
        "sites": sites,
        "native": dict(sorted(cache.pins.items())),
        "cache_peak_bytes": cache.peak,
    }
    text = prior.bounds.serialize(data) + "\n"
    require(len(text.encode()) + len(csv.encode()) + cache.peak <= 500 * MB, "scratch cap")
    with tempfile.TemporaryDirectory(dir=inputs.ROOT) as folder:
        for path, value in [(inputs.FINISH_PACKET, csv), (inputs.RANKOSHI_FINISH, text)]:
            tmp = Path(folder) / Path(path).name
            tmp.write_text(value)
            tmp.replace(inputs.ROOT / path)
    print("Run 101 complete", len(sites), "leads", cache.peak, "peak cache bytes")


if __name__ == "__main__":
    main()
