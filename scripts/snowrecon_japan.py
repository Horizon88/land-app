"""Japan plot inventory and MLIT N03 municipality checks."""
import hashlib
import json
import os
from pathlib import Path
import zipfile

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("A13_DIR", "/tmp/a13"))
DECKS = {"japan", "rankoshi", "furano", "north44", "multiparcel"}

TABLE = json.loads((ROOT/"data/snowrecon_doyu_municipalities.json").read_bytes())
N03 = CACHE/TABLE["n03"]["source"].split("/")[-1]
LISTED = {("オホーツク" if m["region"] == "網走" else m["region"], m["name"])
          for d in TABLE["districts"].values() for m in d["municipalities"]}
TABLE_SOURCE = "code-table:" + TABLE["sha256"][:8]


def contained_town(lot, candidates):
    """Metres. Reject ambiguous overlaps, holes and edges within 50 m."""
    matches = [(key, geom) for key, geom in candidates if lot.distance(geom) <= 50]
    if len(matches) == 1:
        key, geom = matches[0]
        if all(key) and geom.covers(lot) and lot.distance(geom.boundary) > 50:
            return key
    return None


def screen_towns(lots, districts=None):
    if hashlib.sha256(N03.read_bytes()).hexdigest() != TABLE["n03"]["sha256"]:
        raise ValueError("N03 checksum mismatch")
    with zipfile.ZipFile(N03) as archive:
        features = json.loads(archive.read("N03-20260101_01.geojson"))["features"]
    keys, shapes = [], []
    for feature in features:
        p = feature["properties"]
        region = (p["N03_002"] or "").removesuffix("振興局").removesuffix("総合")
        keys.append((region, p["N03_004"]))
        shapes.append(shape(feature["geometry"]))
    if not LISTED.issubset(keys):
        raise ValueError("unmatched code table municipality")
    tree = STRtree(shapes)
    for coverage in (districts or {}).values():
        if coverage:
            (forest_tree, _), _ = coverage
            for key, geom in zip(keys, shapes):
                if key not in LISTED and len(forest_tree.query(geom, predicate="intersects")):
                    raise ValueError(f"道有林 polygon contradicts code table in {key}")
    result = {}
    for pid, (lot, iwate) in lots.items():
        if iwate:
            continue
        c = lot.centroid
        near = lot.envelope.buffer(.002)
        pieces = {}
        for i in tree.query(near, predicate="intersects"):
            pieces.setdefault(keys[i], []).append(shapes[i].intersection(near))
        project = Transformer.from_crs(6668, f"+proj=aeqd +lat_0={c.y} +lon_0={c.x} +ellps=GRS80",
                                       always_xy=True).transform
        metric = transform(project, lot)
        candidates = [(key, transform(project, unary_union(parts))) for key, parts in pieces.items()]
        town = contained_town(metric, candidates)
        names = sorted({key[1] for key, g in candidates if key[1] and metric.distance(g) <= 50})
        result[pid] = town, " / ".join(names) or None
    return result


# Preserve the original conservative district assignment for polygon coverage.
# Parenthesised entries and 渡島 remain excluded from ZIP assignment only.
DISTRICTS = {
    f"199{d['code']}00": {m["name"] for m in d["municipalities"]
                         if m["region"] != "渡島" and m["name"] not in ("千歳市", "苫小牧市")}
    for d in TABLE["districts"].values() if d["code"] in (12, 13, 16, 18, 19, 21)
}


def inventory(plots):
    winners = {p["id"]: p["region"] for p in json.loads(
        (ROOT/"data/snowrecon_winners.json").read_bytes())["plots"] if p["country"] == "Japan"}
    # Four original cards still have source outlines only. Published unions take precedence.
    outlines = {f["properties"]["id"]: f["geometry"] for f in json.loads(
        (ROOT/"data/snowrecon_outlines.geojson").read_bytes())["features"]
        if f["properties"]["id"] in winners}
    outlines.update({f["properties"]["id"]: f["geometry"] for f in plots["features"]
                     if f["properties"]["deck"] in DECKS})
    return {pid: (geometry, winners.get(pid) == "Iwate") for pid, geometry in outlines.items()}


def japan_lots():
    plots = json.loads((ROOT/"docs/snowrecon_plots.geojson").read_bytes())
    return {pid: (shape(g).buffer(0), iwate) for pid, (g, iwate) in inventory(plots).items()}


def municipalities(lots):
    with zipfile.ZipFile(CACHE/"n03.zip") as archive:
        features = json.loads(archive.read("N03-20250101_01.geojson"))["features"]
    tree = STRtree([shape(f["geometry"]) for f in features])
    codes = {town: code for code, towns in DISTRICTS.items() for town in towns}
    result = {}
    for pid, (lot, iwate) in lots.items():
        if iwate:
            continue
        matches = tree.query(lot, predicate="intersects")
        if not len(matches):
            raise ValueError(f"{pid} outside Hokkaido")
        for i in matches:
            p = features[i]["properties"]
            if p["N03_002"].startswith(("渡島", "檜山")) or p["N03_004"] == "岩内町":
                raise ValueError(f"{pid} in excluded municipality")
        nearby = tree.query(lot.buffer(.007), predicate="intersects")
        districts = {codes.get(features[i]["properties"]["N03_004"]) for i in nearby}
        if len(districts) == 1:
            result[pid] = districts.pop()
    return result


def fingerprint(records):
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
