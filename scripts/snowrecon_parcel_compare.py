"""Run 39. Explicit offline comparison or rebuild from pinned municipal archives."""
import argparse
import hashlib
import json
import math
import tempfile
from collections import defaultdict
from functools import lru_cache, partial
from pathlib import Path

import numpy as np
import shapely as sh

import snowrecon_parcels_src as parcels
import snowrecon_scan as scan
from snowrecon_inputs import PLOTS, ROOT, parcel_source

# N03 municipalities intersecting the North44 deck, pending Run 28's own mask.
NORTH = {"01219", "01220", "01221", "01468", "01472", "01512", "01514", "01560"}
MANIFEST = Path(__file__).with_name("snowrecon_moj2026.json")


def regions():
    features = scan.boundaries()
    areas, _ = scan.search_area(scan.REGIONS["resort_belt"], scan.resolve(), features)
    north = defaultdict(list)
    for f in features:
        p = f["properties"]
        if p["N03_007"] in NORTH:
            north[p["N03_004"]].append(sh.make_valid(sh.geometry.shape(f["geometry"])))
    if len(north) != len(NORTH):
        raise ValueError("check northern N03 codes")
    return areas, {n: sh.union_all(gs) for n, gs in north.items()}


def plots():
    return {f["properties"]["id"]: sh.geometry.shape(f["geometry"])
            for f in json.loads((ROOT / PLOTS).read_bytes())["features"]
            if f["properties"]["deck"] not in ("montana", "ruby", "orid")}


def bounds(key):
    x, y = key

    def lat(row):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * row / 16384))))

    return sh.box(x * 360 / 16384 - 180, lat(y + 1), (x + 1) * 360 / 16384 - 180, lat(y))


def windows(areas):
    for name, area in areas.items():
        sh.prepare(area)
        yield name, [k for k in sorted(scan.honshu.tiles(area)) if area.intersects(bounds(k))]


def batches():
    """No raw files on disk. Verify each archive before consuming any geometry."""
    import requests
    for record in json.loads(MANIFEST.read_bytes()):
        response = requests.get(record["url"], timeout=180)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != record["sha256"]:
            raise ValueError("municipal archive checksum changed")
        yield parcels.archive_polygons(response.content)


def index_tiles(keys, archives, cache):
    """Stage whole parcels in each intersected tile. Empty and absent are distinct."""
    if parcel_source()["name"] != "mojxml":
        raise ValueError("select mojxml to prepare comparison tiles")
    keys = sorted(keys)
    tree = sh.STRtree([bounds(k) for k in keys])
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        stage = Path(folder)
        for geometries in archives:
            rows = list(geometries)
            if not rows:
                continue
            hits = defaultdict(list)
            for i, j in tree.query(rows, predicate="intersects").T:
                hits[j].append(i)
            for j, ids in hits.items():
                with (stage / str(j)).open("ab") as out:
                    for i in ids:
                        out.write(sh.to_geojson(rows[i]).encode() + b"\n")
        for j, key in enumerate(keys):
            path = stage / str(j)
            lines = path.read_bytes().splitlines() if path.exists() else []
            path.write_bytes(b"[" + b",".join(lines) + b"]\n")
            path.replace(parcels.tile_path(cache, key))


def coverage(area, keys, load):
    """Sample fixed 16x16 z14 cell centres. Count a point only once."""
    total = covered = 0
    for key in keys:
        west, south, east, north = bounds(key).bounds
        grid = (np.arange(16) + 0.5) / 16
        x, y = np.meshgrid(west + grid * (east - west), south + grid * (north - south))
        points = sh.points(x, y)[sh.contains_xy(area, x, y)]
        total += len(points)
        if len(points):
            matches, _ = sh.STRtree(load(key)).query(points, predicate="intersects")
            covered += len(np.unique(matches))
    return covered, total


def majority(plot, lot):
    return lot.intersects(plot) and lot.intersection(plot).area > lot.area / 2


def reconstruction(plot, load):
    """Spatial proxy for source joins. Never try to recover parcel identifiers."""
    parts = []
    for key in sorted(scan.honshu.tiles(plot.buffer(0.00001))):
        for g in load(key):
            if majority(plot, g):
                parts.append(g)
    return sh.union_all(parts)


def change(plot, before, after):
    # Express boundary displacement and missing/new coverage in the same units.
    return 100 * before.symmetric_difference(after).area / plot.area


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    belt_areas, north = regions()
    areas = {**belt_areas, **north}
    deck = plots()
    tiles = dict(windows(areas))
    keys = set.union(*(set(v) for v in tiles.values()),
                     *(scan.honshu.tiles(g.buffer(0.00001)) for g in deck.values()))
    cache = scan.honshu.CACHE
    if args.prepare:
        # Leave space for Run 36 to follow parcels across the belt boundary.
        belt = set.union(*(set(tiles[n]) for n in belt_areas))
        keys.update((x + i, y + j) for x, y in belt
                    for i in range(-6, 7) for j in range(-6, 7))
        index_tiles(keys, batches(), cache)
        return

    # Read only the candidate cache. Missing XML tiles must never trigger AMX.
    if parcel_source()["name"] != "amx2024":
        parser.error("run the paired comparison with the default environment")
    before = lru_cache(12)(scan.honshu.fude)
    after = lru_cache(12)(partial(parcels.cached, cache, source="mojxml"))
    for name, ks in tiles.items():
        old, total = coverage(areas[name], ks, before)
        new, _ = coverage(areas[name], ks, after)
        print("Coverage", name, old, new, total, flush=True)
    for pid, plot in deck.items():
        a, b = reconstruction(plot, before), reconstruction(plot, after)
        print("Outline", pid, change(plot, a, b), change(plot, plot, a),
              change(plot, plot, b), flush=True)
    digest = hashlib.sha256()
    for key in sorted(keys):
        path = parcels.tile_path(cache, key)
        digest.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    print("amx2024", len(keys), digest.hexdigest())


if __name__ == "__main__":
    main()
