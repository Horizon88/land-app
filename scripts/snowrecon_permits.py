"""MLIT and MAFF permit screen. Input ZIPs stay outside the repository."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

import fiona
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree

import snowrecon_japan as japan
from snowrecon_forest import load_kind
from snowrecon_inputs import ROOT, PERMITS, PLOTS, stamped
from snowrecon_honshu import CODES as HONSHU_CODES
from snowrecon_permit_rules import permit_level
from snowrecon_scan import corridor
from snowrecon_screen import checked_results


def outlines():
    lots = {pid: g for pid, (g, _) in japan.japan_lots().items()}
    for f in json.loads((ROOT / PLOTS).read_bytes())["features"]:
        if f["properties"]["deck"] in ("honshu", "resort-belt"):
            lots[f["properties"]["id"]] = shape(f["geometry"]).buffer(0)
    belt = json.loads((ROOT / "data/snowrecon_resort_belt.json").read_bytes())
    for pid, row in belt["plots"].items():
        if row["marker"]:
            lots[pid] = corridor(row["run"])
    return lots


def screen_lots():
    from snowrecon_polygons import matches_unit, clean_geom
    pool, results = checked_results()
    directory = Path(os.environ["SNOWRECON_SCREEN_LOTS"])
    for p in pool["plots"]:
        pid = p["id"]
        if "skipped" in results[pid]:
            continue
        lot = shape(clean_geom(json.loads((directory / (pid + ".json")).read_bytes())))
        if not matches_unit(lot, dict(p, m2=p["area_ha"] * 10000)):
            raise ValueError(f"{pid}: cached face mismatch")
        yield pid, lot


def projector(lot):
    c = lot.centroid
    return Transformer.from_crs(6668, f"+proj=laea +lat_0={c.y} +lon_0={c.x} +ellps=GRS80",
                                always_xy=True).transform


def profile(lot, fields, forests, cities=(), zones=()):
    """Input geometries in local metres. Count overlapping designations once."""
    def area(parts):
        return min(lot.area, unary_union([lot.intersection(g) for g in parts]).area)

    pct = 100 * area(fields) / lot.area
    ha = area(forests) / 10000
    classes = sorted({name for g, name in zones if name and lot.intersection(g).area > 0})
    return dict(permit_profile=permit_level(pct, ha), nouyouchi_pct=pct, farmland_ha=None,
                forestplan_ha=ha, rinchi_permit=ha > 1, toshi=area(cities) > 0,
                youto=" / ".join(classes) or None)


def features(path, mask):
    if path.name.startswith("A13"):
        for g in load_kind(path, "private_plan", mask, simplify=False):
            yield g, None
        return
    suffix = "06.shp" if path.name.startswith("A12") else ".shp"
    with zipfile.ZipFile(path) as archive, TemporaryDirectory() as tmp:
        names = [n for n in archive.namelist() if n.lower().endswith(suffix)]
        if not names:
            raise ValueError(f"Missing layer in {path}")
        for name in names:
            # A09 CP932 paths can contain a literal backslash. Use fixed local names.
            for ext in ("shp", "shx", "dbf", "prj"):
                (Path(tmp) / ("layer." + ext)).write_bytes(archive.read(name[:-3] + ext))
            with fiona.open(Path(tmp) / "layer.shp", encoding="cp932") as src:
                if src.crs.to_epsg() not in (4612, 6668):
                    raise ValueError(src.crs)
                for feature in src.filter(bbox=mask.bounds):
                    g = shape(feature.geometry)
                    if not g.is_valid:
                        g = g.buffer(0)
                    if g.intersects(mask):
                        yield g, (feature.properties["A29_005"] or "") if path.name.startswith("A29") else None


MAFF = ("https://services8.arcgis.com/cW9ZoPyzxXOxrpu1/arcgis/rest/services/"
        "FudePolygonTemp_2026/FeatureServer/0/query")


def farmland(lot, digest):
    # MAFF's public map generalizes field boundaries. Request no attributes.
    bounds = ",".join(map(str, lot.bounds))
    key = hashlib.sha256(bounds.encode()).hexdigest()
    # Old geometry-only caches discarded the GeoJSON transfer-limit flag.
    path = japan.CACHE / "maff2026" / "v2" / (key + ".json")
    if not path.exists():
        import requests
        response = requests.get(MAFF, params=dict(geometry=bounds, geometryType="esriGeometryEnvelope",
                                inSR=4326, outSR=4326, returnGeometry="true",
                                spatialRel="esriSpatialRelIntersects", f="geojson"), timeout=60)
        response.raise_for_status()
        data = response.json()
        if (data.get("properties", {}).get("exceededTransferLimit")
                or data.get("exceededTransferLimit") or len(data["features"]) >= 1000):
            raise ValueError("Incomplete MAFF response")
        geometries = [f["geometry"] for f in data["features"]]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(geometries, separators=(",", ":")))
    raw = path.read_bytes()
    digest.update(key.encode() + hashlib.sha256(raw).digest())
    return [shape(g).buffer(0) for g in json.loads(raw)]


def build(lots):
    mask = unary_union([g.envelope.buffer(.001) for g in lots.values()])
    sources, layers = {}, []
    for version in ("A12-15", "A13-15", "A09-18", "A29-19"):
        shapes, labels = [], []
        for code in ("01", *HONSHU_CODES):
            path = japan.CACHE / f"{version}_{code}_GML.zip"
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 ** 2), b""):
                    digest.update(chunk)
            sources[path.name] = digest.hexdigest()
            for g, label in features(path, mask):
                shapes.append(g)
                labels.append(label)
        layers.append((STRtree(shapes), labels))
    result = {"_sources": sources}
    digest = hashlib.sha256()
    for pid, lot in sorted(lots.items()):
        project = projector(lot)
        parts = []
        for tree, labels in layers:
            hits = []
            for i in tree.query(lot, predicate="intersects"):
                g = transform(project, tree.geometries[i].intersection(lot.envelope.buffer(.001)))
                hits.append((g, labels[i]) if labels[i] is not None else g)
            parts.append(hits)
        metric = transform(project, lot)
        result[pid] = profile(metric, *parts)
        fields = [transform(project, g) for g in farmland(lot, digest)]
        result[pid]["farmland_ha"] = metric.intersection(unary_union(fields)).area / 10000
    sources["MAFF-2026"] = digest.hexdigest()
    return result


if __name__ == "__main__":
    records = build({**outlines(), **dict(screen_lots())})
    (ROOT / PERMITS).write_text(json.dumps(stamped(PERMITS, records), ensure_ascii=False,
                                          indent=1, allow_nan=False) + "\n")
    print(len(records) - 1, "permit profiles")
