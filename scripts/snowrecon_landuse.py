"""Measure Japan base outlines against pinned MLIT and OpenStreetMap extracts."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

import fiona
from pyproj import Transformer
import shapely as sh
from shapely.ops import transform

from snowrecon_inputs import LANDUSE, ROOT, stamped
from snowrecon_japan import japan_lots

PREFS = "01 03 04 05 06 07 10 15 20".split()
REGIONS = "hokkaido tohoku chubu kanto".split()
LEVELS = {
    "park_protection": "blocked", "park_1": "blocked", "park_2": "permit",
    "park_3": "permit", "park_ordinary": "notice", "park_special": "unknown",
    "wildlife": "notice", "wildlife_special": "blocked",
    "conservation_special": "blocked", "conservation": "unknown",
}
LAYERS = {11: "park_ordinary", 12: "park_special", 13: "park_protection",
          14: "conservation", 15: "conservation_special", 16: "conservation_special"}


def inventory():
    lots = {k: g for k, (g, _) in japan_lots().items()}
    for f in json.loads((ROOT / "docs/snowrecon_plots.geojson").read_bytes())["features"]:
        if f["properties"]["deck"] in ("honshu", "resort-belt", "north-scan", "hokkaido-screen"):
            lots[f["properties"]["id"]] = sh.geometry.shape(f["geometry"]).buffer(0)
    for p in json.loads((ROOT / "data/snowrecon_screen_pool.json").read_bytes())["plots"]:
        lots.setdefault(p["id"], sh.Point(p["lon"], p["lat"]))
    for key, p in json.loads((ROOT / "data/snowrecon_resort_belt.json").read_bytes())["plots"].items():
        if p["marker"]:
            lots[key] = sh.Point(p["run"][0])
        elif key not in lots:
            raise ValueError("Missing scan outline " + key)
    return lots


def measure(lot, hits, area=lambda g: g.area):
    """Area callback returns square metres. Dissolve duplicates and remove nested special zones from totals."""
    grouped = defaultdict(list)
    parks, reserves = set(), set()
    point = lot.geom_type == "Point"
    for kind, name, geometry in hits:
        part = lot.intersection(geometry)
        if part.is_empty or (not point and not part.area and kind != "W01"):
            continue
        if name:
            (parks if kind == "name" else reserves).add(name)
        grouped[kind].append(part)
    parts = {k: sh.union_all(v) for k, v in grouped.items()}
    for parent, children in (("park_ordinary", ("park_special", "park_protection", "park_1", "park_2", "park_3")),
                             ("park_special", ("park_protection", "park_1", "park_2", "park_3")),
                             ("wildlife", ("wildlife_special",)), ("conservation", ("conservation_special",))):
        if parent in parts:
            parts[parent] = parts[parent].difference(sh.union_all([parts[k] for k in children if k in parts]))
    zones = sorted(k for k in LEVELS if k in parts and not parts[k].is_empty and (point or parts[k].area > 0))
    # The A10 parent and special boundaries can leave sub-metre slivers.
    # Keep standalone ordinary coverage and every positive special overlap.
    if (not point and "park_ordinary" in zones and any(k.startswith("park_") and k != "park_ordinary" for k in zones)
            and area(parts["park_ordinary"]) < 1):
        zones.remove("park_ordinary")
    sources = sorted(parts.keys() & {"OSM", "W09"})
    result = dict(parks=sorted(parks), reserves=sorted(reserves), water_sources=sources, dam_point="W01" in parts)
    if point:
        return dict(result, status="unknown", reason="no_outline", point_zones=zones)
    total = area(lot)
    if total <= 0:
        raise ValueError("Empty outline")
    water = area(sh.union_all([parts[k] for k in sources])) if sources else 0.0
    blocked = water > 500 or water > total * .001
    severity = {LEVELS[k] for k in zones}
    if blocked:
        severity.add("blocked")
    status = next((k for k in ("blocked", "permit", "unknown", "notice") if k in severity), "none")
    return dict(result, status=status, zones={k: round(area(parts[k]) / total * 100, 6) for k in zones},
                water_m2=round(water, 2), water_pct=round(water / total * 100, 6), water_block=blocked)


def features(path, bounds):
    with zipfile.ZipFile(path) as archive:
        files = [n for n in archive.namelist() if n.endswith(".shp") and "subprefecture" not in n]
    if not files:
        raise ValueError(path.name)
    for name in files:
        with fiona.open(f"zip://{path}!{name}", encoding="UTF-8" if path.name.startswith("N03") else "CP932") as src:
            for f in src.filter(bbox=bounds):
                if f.geometry:
                    yield f.properties, sh.geometry.shape(f.geometry)


def osm_water(path):
    import osmium
    factory = osmium.geom.WKBFactory()
    tags = osmium.filter.TagFilter(("natural", "water"), ("landuse", "reservoir"), ("waterway", "riverbank"))
    areas = osmium.FileProcessor(str(path)).with_locations().with_areas()
    for a in areas.with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)).with_filter(tags):
        yield sh.from_wkb(factory.create_multipolygon(a))


def build(cache, lots):
    sources, hits = {}, defaultdict(list)
    ids = list(lots)
    tree = sh.STRtree(list(lots.values()))
    bounds = tuple(sh.total_bounds(tree.geometries))

    def source(file, version):
        path = cache / file
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
        sources[file] = dict(version=version, sha256=digest.hexdigest())
        return path

    def add(g, kind, name=""):
        if not len(tree.query(g)):
            return
        if not g.is_valid:
            g = g.buffer(0)
        for i in tree.query(g, predicate="intersects"):
            hits[ids[i]].append((kind, name, g))

    names = dict(re.findall(r"<td>(\d{3})</td>\s*<td>([^<]+)</td>",
                            source("names.html", "NaturalParkNameCd-v3_0 (2010)").read_text()))
    for p, g in features(source("parks.zip", "A10-10 (2010)"), bounds):
        if len(tree.query(g)):
            add(g, "name", names[p["A10_005"]])
    for pref in PREFS:
        path = source(f"N03_{pref}.zip", "N03-20260101_" + pref)
        for _, g in features(path, bounds):
            add(g, "N03")
        for code in ("A10", "A11", "A15"):
            version = f"{code}-15_{pref}"
            for p, g in features(source(version + ".zip", version + " (2015)"), bounds):
                if code == "A15":
                    kind = {"1": "wildlife", "2": "wildlife_special"}.get(p["A15_004"])
                    if kind:
                        add(g, kind, p["A15_001"])
                else:
                    add(g, LAYERS[p["LAYER_NO"]])
    for version in ("W01-14", "W09-05"):
        for _, g in features(source(version + ".zip", version + " (20" + version[-2:] + ")"), bounds):
            add(g, version[:3])
    import osmium
    for region in REGIONS:
        file = region + ".pbf"
        with osmium.io.Reader(str(cache / file)) as reader:
            timestamp = reader.header().get("osmosis_replication_timestamp")
        for g in osm_water(source(file, "Geofabrik OSM " + timestamp)):
            add(g, "OSM")
    rows = {}
    for pid, lot in lots.items():
        if not any(k == "N03" for k, _, _ in hits[pid]):
            raise ValueError("Outside N03 coverage " + pid)
        project = Transformer.from_crs(4326, 32600 + int((lot.centroid.x + 180) // 6) + 1, always_xy=True)
        # Intersect in the source CRS before projecting each clipped area.
        rows[pid] = measure(lot, [(k, name, g) for k, name, g in hits[pid] if k != "N03"],
                            area=lambda g: transform(project.transform, g).area)
    return dict(sources=sources, plots=rows)


def publish(cache):
    data = stamped(LANDUSE, build(cache.resolve(), inventory()))
    (ROOT / LANDUSE).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(len(data["plots"]), "Japan outlines and scan leads")
    for pid, row in data["plots"].items():
        if pid.startswith("RB-"):
            print(pid, row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=os.getenv("SNOWRECON_LANDUSE_CACHE", "/tmp/sr41"))
    args = parser.parse_args()
    publish(args.cache)
