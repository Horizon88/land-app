"""Forest status for the Japan SnowRecon cards, from MLIT A13.

The latest national land-information forest layer is A13, Heisei 27 (2015),
product spec 3.2. Hokkaido is A13-15_01 and Iwate is A13-15_03:

    https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_01_GML.zip
    https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_03_GML.zip

Layer 08 is 国有林 and layer 10 is 保安林. The zips are not committed.
Use the published plot unions, falling back to original source outlines.
Preserve original A13 results. FY2021 prefecture coverage is opt-in by
district archive and N03 municipality. Use Table 1 only for confirmed municipal absence.

    python3 scripts/snowrecon_forest.py [--doyu-polygons] [--cache DIR]
    python3 scripts/snowrecon_resorts.py
    python3 scripts/snowrecon_merge.py
"""
import argparse
from contextlib import contextmanager
from functools import lru_cache
import hashlib
from pathlib import Path
import re
import io, json, math, os, zipfile
from tempfile import TemporaryDirectory
import urllib.request

import fiona
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont
from pyproj import Transformer
from shapely import set_precision
from shapely.geometry import Point, Polygon, box, mapping, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

from snowrecon_inputs import OUTSIDE_BASIS as OUTSIDE, OUTSIDE_SOURCE, DOYU_POLYGONS, FOREST, WINNERS, OUTLINES, PLOTS, cached_payload, stamp, stamped
from snowrecon_doyu_watch import ZONES, url
from snowrecon_japan import LISTED, TABLE_SOURCE, japan_lots, screen_towns
from snowrecon_aerial import OUT_DIR, SNAPSHOT, bbox, save_jpeg
import snowrecon_core as core
from snowrecon_core import dem_tile, local_offsets as to_m, tile_xy
from snowrecon_context import paint_road
from snowrecon_outlines import draw_geom

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FOREST_PATH = os.path.join(ROOT, "data", "snowrecon_forest.json")
CONTEXT_PATH = os.path.join(ROOT, "data", "snowrecon_context.json")
A13_DIR = os.environ.get("A13_DIR", "/tmp/a13")
ZIPS = {
    "Hokkaido": "A13-15_01_GML.zip",
    "Iwate": "A13-15_03_GML.zip",
}
FONT = "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"
UA = "land-app snowrecon forest"
FRAMES = {"far": (1.6, 1.0), "region": (20.0, 12.5)}


def layer_kind(name):
    base = os.path.basename(name).lower()
    # A13 names end in 07 forest, 08 national forest, 09 private plan, 10 protection.
    if base.endswith("07.shp"):
        return "forest"
    if base.endswith("08.shp"):
        return "kokuyu"
    if base.endswith("09.shp"):
        return "private_plan"
    if base.endswith("10.shp"):
        return "hoan"
    return None


def load_kind(zip_path, kind, bounds, *, simplify=True, windowed=False):
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".shp") and layer_kind(n) == kind]
    if not names:
        raise SystemExit(f"no {kind} shapefile in {zip_path}")
    geoms = []
    if (windowed or kind == "private_plan") and bounds is not None and not simplify:
        # Individual A13 shapes can contain millions of vertices. Window them
        # before topology repair, retaining a margin around every measurement.
        import pyogrio.raw
        import shapely as sh
        windows = STRtree(sh.get_parts(bounds))
        for name in names:
            path = f"/vsizip/{Path(zip_path).resolve()}/{name}"
            raw = pyogrio.raw.read(path, columns=[], bbox=bounds.bounds)[2]
            for g in sh.from_wkb(raw):
                for i in windows.query(g):
                    piece = sh.clip_by_rect(g, *windows.geometries[i].bounds)
                    if not piece.is_empty:
                        geoms.append(piece if piece.is_valid else piece.buffer(0))
        print("loaded", kind, os.path.basename(zip_path), len(geoms), flush=True)
        return geoms
    for shp_name in names:
        with fiona.open(f"zip://{zip_path}!{shp_name}") as src:
            for feat in src.filter(bbox=bounds.bounds) if bounds is not None else src:
                if not feat.get("geometry"):
                    continue
                g = shape(feat["geometry"])
                if g.is_empty:
                    continue
                if not g.is_valid:
                    g = g.buffer(0)
                if bounds is not None and not g.intersects(bounds):
                    continue
                if simplify:
                    g = g.simplify(0.00012, preserve_topology=True)
                if not g.is_empty:
                    geoms.append(g)
    print(f"loaded {kind} {os.path.basename(zip_path)} {len(geoms)} from {len(names)} files", flush=True)
    return geoms


MARGIN_M = 30


def load_envelope(zip_path, bounds):
    """Index raw forest geometry. Buffer once in the target's metric CRS."""
    import shapely as sh
    path = Path(zip_path)
    pins = json.loads((Path(ROOT)/"data/snowrecon_permits.json").read_bytes())["_sources"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != pins[ZIPS["Hokkaido"]]:
        raise ValueError("unreviewed A13 envelope")
    # Keep a margin even at the edge of the source window.
    windows = sh.union_all([g.envelope.buffer(.002) for g in sh.get_parts(bounds)])
    parts = []
    for kind in ("forest", "kokuyu", "private_plan"):
        parts.extend(load_kind(path, kind, windows, simplify=False, windowed=True))
    if not parts:
        raise ValueError("no A13 coverage")
    return STRtree(parts)


def metric_window(tree, lot):
    """Clip complex A13 polygons before projection, well beyond the 30 m test."""
    import shapely as sh
    crs = core.local_crs(lot)
    window = lot.envelope.buffer(.001)
    pieces = []
    for i in tree.query(window):
        clipped = sh.clip_by_rect(tree.geometries[i], *window.bounds)
        if not clipped.is_empty:
            pieces.append(clipped if clipped.is_valid else clipped.buffer(0))
    layer = core.to_metres(sh.union_all(pieces), crs)
    return core.to_metres(lot, crs), layer if layer.is_valid else layer.buffer(0)


def outside(lot, layer):
    if lot.is_empty or not lot.is_valid or not layer.is_valid:
        return False
    return layer.is_empty or (not lot.intersects(layer) and lot.distance(layer) > MARGIN_M)


def cell_screen(cell, layer):
    if outside(cell, layer):
        return "whole"
    return "inside" if layer.buffer(MARGIN_M).covers(cell) else "partial"


def index_of(geoms):
    if not geoms:
        return None, []
    return STRtree(geoms), geoms


def hits(tree, geoms, target):
    if tree is None:
        return []
    out = []
    for i in tree.query(target):
        g = geoms[int(i)]
        if g.intersects(target):
            out.append(g)
    return out


def area_ha(geom, lat, lon):
    if geom is None or geom.is_empty:
        return 0.0
    return to_m(geom, lat, lon).area / 10000.0


def pct(part, whole):
    if whole <= 0:
        return 0
    return int(round(100.0 * part / whole))


# Deprecated for one release. Frozen forest measurements use DEM10B at z13.
def elev_at(lon, lat, z=13):
    return core.elev_at(lon, lat, z, loader=lambda level, x, y: dem_tile(x, y, level))


def sample_elev(geom, step_m, lat):
    return core.sample_polygon(geom, step_m, lat, elev_at)


def above_ha(lot, kokuyu_hits, lat, lon):
    """Hectares of national forest within 2 km that sits upslope of the lot."""
    cos = math.cos(math.radians(lat))
    buf = lot.buffer(2000.0 / (111320.0 * cos))
    # buffer() in degrees is not isotropic. Rebuild an approximate degree buffer.
    dx = 2000.0 / (111320.0 * cos)
    dy = 2000.0 / 110540.0
    ring = []
    for a in range(0, 360, 12):
        rad = math.radians(a)
        c = lot.centroid
        ring.append((c.x + dx * math.cos(rad), c.y + dy * math.sin(rad)))
    # Use the lot bounds expanded by 2 km, intersected with a buffer of the lot.
    minx, miny, maxx, maxy = lot.bounds
    zone = box(minx - dx, miny - dy, maxx + dx, maxy + dy).difference(lot)
    outside = []
    for g in kokuyu_hits:
        if g.intersects(zone):
            outside.append(g.intersection(zone))
    if not outside:
        return 0.0
    forest = unary_union(outside)
    if forest.is_empty:
        return 0.0
    lot_vals = sample_elev(lot, 60, lat)
    if not lot_vals:
        return 0.0
    lot_hi = float(np.percentile(lot_vals, 70))
    step = 80.0
    sx = step / (111320.0 * cos)
    sy = step / 110540.0
    prepared = prep(forest)
    n = 0
    y = miny - dy
    while y <= maxy + dy:
        x = minx - dx
        while x <= maxx + dx:
            if prepared.contains(Point(x, y)):
                v = elev_at(x, y)
                if v is not None and v > lot_hi + 15:
                    n += 1
            x += sx
        y += sy
    return n * (step * step) / 10000.0


def measure(plot, lot, hoan, kokuyu):
    lat, lon = float(plot["lat"]), float(plot["lon"])
    lot_ha = area_ha(lot, lat, lon)
    cos = math.cos(math.radians(lat))
    dx = 2200.0 / (111320.0 * cos)
    dy = 2200.0 / 110540.0
    minx, miny, maxx, maxy = lot.bounds
    near = box(minx - dx, miny - dy, maxx + dx, maxy + dy)
    hoan_g = hits(*hoan, lot)
    koku_near = hits(*kokuyu, near)
    hoan_inter = unary_union([g.intersection(lot) for g in hoan_g if g.intersects(lot)]) if hoan_g else None
    koku_on = [g for g in koku_near if g.intersects(lot)]
    koku_inter = unary_union([g.intersection(lot) for g in koku_on]) if koku_on else None
    touch = False
    if koku_inter is not None and not koku_inter.is_empty and area_ha(koku_inter, lat, lon) > 0.02:
        touch = True
    elif koku_near and lot.distance(unary_union(koku_near)) * 111320.0 * cos < 25:
        touch = True
    up = above_ha(lot, koku_near, lat, lon)
    return {
        "hoan_pct": pct(area_ha(hoan_inter, lat, lon), lot_ha),
        "kokuyu_pct": pct(area_ha(koku_inter, lat, lon), lot_ha),
        "kokuyu_touch": bool(touch),
        "kokuyu_above": bool(up >= 1),
        "kokuyu_above_ha": int(round(up)) if up >= 1 else 0,
    }, koku_near


def xy(lon, lat, bounds, w, h):
    from snowrecon_outlines import project
    fx, fy = project(lon, lat, bounds, True)
    return fx * w, fy * h


def shade(image, geoms, bounds):
    frame = box(*bounds)
    polys = []
    for g in geoms:
        if not g.intersects(frame):
            continue
        part = g.intersection(frame)
        if part.is_empty:
            continue
        if part.geom_type == "Polygon":
            polys.append(part)
        elif part.geom_type == "MultiPolygon":
            polys.extend(part.geoms)
        elif part.geom_type == "GeometryCollection":
            for piece in part.geoms:
                if piece.geom_type == "Polygon":
                    polys.append(piece)
                elif piece.geom_type == "MultiPolygon":
                    polys.extend(piece.geoms)
    if not polys:
        return False
    w, h = image.size
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    for poly in polys:
        pts = [xy(x, y, bounds, w, h) for x, y in poly.exterior.coords]
        if len(pts) >= 3:
            md.polygon(pts, fill=255)
    green = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    green.putalpha(mask.point(lambda v: 88 if v else 0))
    tint = Image.new("RGBA", (w, h), (32, 150, 58, 255))
    tint.putalpha(green.getchannel("A"))
    base = image.convert("RGBA")
    image.paste(Image.alpha_composite(base, tint).convert("RGB"))
    hatch = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hatch)
    for i in range(-h, w + h, 10):
        hd.line([(i, 0), (i + h, h)], fill=(8, 60, 20, 170), width=1)
    hatch.putalpha(ImageChops.multiply(hatch.getchannel("A"), mask))
    image.paste(Image.alpha_composite(image.convert("RGBA"), hatch).convert("RGB"))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 18)
    draw.rounded_rectangle((8, 8, 132, 40), radius=4, fill=(0, 0, 0))
    draw.rectangle((16, 16, 36, 32), fill=(32, 150, 58))
    draw.text((44, 12), "国有林", font=font, fill=(255, 255, 255))
    return True


def paint(plot, lot, kokuyu, ctx):
    tree, geoms = kokuyu
    lat, lon = float(plot["lat"]), float(plot["lon"])
    for kind, (w_km, h_km) in FRAMES.items():
        path = os.path.join(OUT_DIR, f"{plot['id']}-{kind}.jpg")
        if not os.path.isfile(path):
            continue
        bounds = bbox(lat, lon, w_km, h_km)
        shown = hits(tree, geoms, box(*bounds))
        im = Image.open(path).convert("RGB")
        if not shade(im, shown, bounds):
            continue
        draw = ImageDraw.Draw(im)
        if lot is not None and not lot.is_empty:
            draw_geom(draw, lot, bounds, True, im.width, im.height)
        paint_road(im, plot, ctx, kind)
        save_jpeg(im, path)


COPY = Path(ROOT) / DOYU_POLYGONS
POOL = "data/snowrecon_screen_pool.json"
METRIC = Transformer.from_crs(6668, 6691, always_xy=True).transform  # JGD2011 UTM 54N
GEOGRAPHIC = Transformer.from_crs(6691, 6668, always_xy=True).transform


@lru_cache(None)
def datum_transform(zone):
    from pyproj.transformer import TransformerGroup
    # PROJ can offer only a ballpark (zero shift) operation directly to
    # JGD2011. Tokyo -> JGD2000 has the published Japanese Helmert fallback.
    fallback = None
    for target in (6668, 4612):
        group = TransformerGroup(zone, target, always_xy=True, allow_ballpark=False)
        for tr in group.transformers:
            if "tky2jgd" in tr.definition.lower():
                return tr, "TKY2JGD"
            if "helmert" in tr.definition.lower() and fallback is None:
                fallback = tr
    # EPSG JGD2000 to JGD2011 (2) is an identity in Hokkaido.
    if fallback is not None:
        return fallback, "helmert"
    raise ValueError("no Tokyo datum operation available")


def download(code, cache):
    path = cache / (code + ".zip")
    if not path.exists():
        try:
            request = urllib.request.Request(url(code), headers={"User-Agent": UA})
            with urllib.request.urlopen(request, timeout=90) as response:
                raw = response.read()
        except OSError as exc:
            raise SystemExit(f"道有林 server unreachable ({code}): {exc}") from None
        if not zipfile.is_zipfile(io.BytesIO(raw)):
            raise SystemExit(f"道有林 server unreachable ({code}): expected ZIP")
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return path


@contextmanager
def district_layer(code, path):
    """Unpack only the selected layer, including legacy Japanese ZIP names."""
    with zipfile.ZipFile(path) as archive, TemporaryDirectory() as folder:
        layers = []
        for member in archive.infolist():
            name = member.filename
            if not name.lower().endswith(".shp"):
                continue
            if not member.flag_bits & 0x800:
                name = name.encode("cp437").decode("cp932", errors="replace")
            stem = Path(name).stem.lower()
            if not re.search("小班|shohan|syohan|shouhan|syouhan", stem) and (
                    re.search("管理区|kanri", stem) or stem == code):
                layers.append((member.filename, name))
        if len(layers) != 1:
            raise ValueError(f"{code}: ambiguous or missing 管理区 layer")
        original, name = layers[0]
        for member in archive.infolist():
            base, ext = os.path.splitext(member.filename)
            if base == original[:-4] and ext.lower() in (".shp", ".shx", ".prj", ".dbf", ".cpg"):
                (Path(folder) / ("district" + ext.lower())).write_bytes(archive.read(member))
        yield Path(folder) / "district.shp", name


def district_feature(code, path, mask):
    """Read only the management boundary. Never iterate DBF attributes."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    tr, shift = datum_transform(ZONES[code])
    parts = []
    with district_layer(code, path) as (layer, name):
        with fiona.open(layer) as src:
            print(code, digest, shift, name, src.schema, flush=True)
            if src.crs and src.crs.to_epsg() != ZONES[code]:
                raise ValueError(f"{code}: unexpected district CRS")
        with fiona.open(layer, include_fields=[]) as src:
            if not len(src):
                raise ValueError(f"{code}: empty district")
            for ft in src:
                g = shape(ft.geometry)
                if g.geom_type not in ("Polygon", "MultiPolygon") or g.is_empty:
                    raise ValueError(f"{code}: expected polygon")
                geographic = transform(tr.transform, g)
                if not box(138, 40, 147, 47).covers(geographic):
                    raise ValueError(f"{code}: outside Hokkaido")
                clipped = transform(METRIC, geographic).buffer(0).intersection(mask)
                if clipped.area:
                    parts.append(clipped)
    # A null geometry records a checked archive with no forest in the mask.
    geometry = None
    if parts:
        dissolved = unary_union(parts).simplify(2).intersection(mask).buffer(0)
        # Centimetre precision keeps serialized vertices compact.
        geographic = set_precision(transform(GEOGRAPHIC, dissolved), 1e-7)
        if geographic.is_empty:
            raise ValueError(f"{code}: lost geometry during clipping")
        geometry = mapping(geographic)
    props = dict(kanriku_code=code, vintage="R3", source_url=url(code), sha256=digest)
    return dict(type="Feature", properties=props, geometry=geometry), shift


def clip_inputs():
    return stamp((WINNERS, OUTLINES, PLOTS, POOL))


def clip_mask():
    plots = json.loads((Path(ROOT)/PLOTS).read_bytes())["features"]
    targets = [lot for lot, _ in japan_lots().values()]
    targets.extend(shape(ft["geometry"]) for ft in plots
                   if ft["properties"]["deck"] in ("honshu", "hokkaido-screen"))
    targets.extend(Point(p["lon"], p["lat"])
                   for p in json.loads((Path(ROOT)/POOL).read_bytes())["plots"])
    return unary_union([transform(METRIC, g).buffer(2000) for g in targets])


def build_copy(cache):
    archives = {code: download(code, cache) for code in ZONES}
    mask = clip_mask()
    features, shifts = zip(*(district_feature(code, path, mask) for code, path in archives.items()))
    if len(set(shifts)) != 1:
        raise ValueError("inconsistent district datum operations")
    data = dict(type="FeatureCollection", features=features, shift=shifts[0], inputs=clip_inputs())
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n"
    if len(raw.encode()) > 2_000_000:
        raise ValueError("道有林 copy exceeds 2 MB")
    return raw


def load_doyu(raw=None):
    if raw is None:
        if not COPY.exists():
            return None
        raw = COPY.read_bytes()
    data = json.loads(raw)
    if data["inputs"] != clip_inputs():
        raise ValueError("stale 道有林 clip, rebuild from district archives")
    codes = [f["properties"]["kanriku_code"] for f in data["features"]]
    if sorted(codes) != sorted(ZONES) or data["shift"] not in ("helmert", "TKY2JGD"):
        raise ValueError("incomplete 道有林 coverage")
    polygons = [shape(f["geometry"]) for f in data["features"] if f["geometry"] is not None]
    if not polygons or any(g.geom_type not in ("Polygon", "MultiPolygon") or g.is_empty
                           or not g.is_valid for g in polygons):
        raise ValueError("empty or invalid 道有林 coverage")
    return index_of(polygons), data["shift"]


def polygon_args(coverage, town, local):
    # All districts are present, so lots straddling towns can use the union.
    # screen_towns checks even the absent municipalities against every polygon.
    if coverage and (town is None or town in LISTED):
        return local(coverage[0]), "DOP/2021", coverage[1]
    return ()


def gate(lot, national, protection, doyu=None, source=None, shift=None, *, a13=None):
    """All inputs are dissolved local metre geometries. None means unknown coverage."""
    row = dict(doyu_pct=None, doyu_touch=None, doyu_src=source, doyu_shift=shift,
               base_clear="unverified", skithru="unverified", skithru_ha=None, skithru_edge_m=None)
    # A positive A13 intersection settles clearance even when the prefectural
    # boundary is missing or uncertain. Ski-through still needs that boundary.
    # Frozen winner percentages use the original card outline. For unknown
    # coverage, screen those cards at their recorded whole-percent precision.
    # Keep exact intersections for verified coverage and raw screen lots.
    basis = []
    for name, layer in (("kokuyu", national), ("hoan", protection)):
        recorded = a13 is not None and a13[name + "_pct"] > 0
        if recorded or ((a13 is None or doyu is not None) and lot.intersection(layer).area > 0):
            basis.append(name)
    if basis:
        row.update(base_clear=False, block_basis="+".join(basis))
    if doyu is None:
        return row
    share = lot.intersection(doyu).area / lot.area * 100
    row.update(doyu_pct=round(share, 4), doyu_touch=bool(not doyu.is_empty and lot.distance(doyu) <= 20))
    tolerance = 2 if shift == "TKY2JGD" else 15
    if not doyu.is_empty and lot.boundary.distance(doyu.boundary) <= tolerance:
        return row
    if share and not basis:
        row["block_basis"] = "doyu"
    private = protection.intersection(lot.buffer(500)).difference(national).difference(doyu).difference(lot)
    private = private.buffer(0)  # discard any isolated line contacts
    edge = 0 if private.is_empty else private.boundary.intersection(lot.boundary).length
    row.update(base_clear=not basis and share == 0,
               skithru=bool(edge >= 100), skithru_edge_m=round(edge, 2),
               skithru_ha=round(private.area / 10000, 4))
    return row


def screened_gate(lot, national, protection, town, polygons=None, source=None, shift=None, *, a13=None, envelope=None):
    exempt = town in LISTED and envelope is not None and outside(lot, envelope)
    absent = town is not None and town not in LISTED
    if polygons is not None:
        if exempt and polygons.intersects(lot):
            raise ValueError("道有林 polygon contradicts outside A13")
        if absent and polygons.intersects(lot):
            raise ValueError("道有林 polygon contradicts code table")
        basis = "polygon"
    elif exempt:
        row = gate(lot, national, protection, Polygon(), OUTSIDE_SOURCE, a13=a13)
        # The lot says nothing about adjacent protection forest.
        return dict(row, doyu_basis=OUTSIDE, skithru="unverified", skithru_ha=None, skithru_edge_m=None)
    elif absent:
        polygons, source, basis = Polygon(), TABLE_SOURCE, "municipality-absent"
    else:
        basis = "unverified"
    return dict(gate(lot, national, protection, polygons, source, shift, a13=a13), doyu_basis=basis)


def registry_review():
    """Recover the reviewed Run 68 conditional lead from its exact MOJ archive."""
    import snowrecon_batch as batch
    import shapely as sh
    import subprocess
    lead = batch.read("scripts/snowrecon_forest_dem.json")["registry_review"]
    pin, = [r for r in batch.read("scripts/snowrecon_moj2026.json") if r["sha256"] == lead["moj_sha256"]]
    cache = os.getenv("SNOWRECON_MOJ_CACHE")
    raw = ((Path(cache)/Path(pin["url"]).name).read_bytes() if cache else
           subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "180", pin["url"]]))
    if hashlib.sha256(raw).hexdigest() != pin["sha256"]:
        raise ValueError("MOJ checksum")
    keys = {tuple(k): role for role in ("base", "ski") for k in lead[role+"_lots"]}
    lots = {(p["所在"], p["地番"]): g for g, p in batch.whole_lots(
        batch.scan.parcels.archive_polygons(raw, labels=True)) if (p["所在"], p["地番"]) in keys}
    if keys.keys() != lots.keys():
        raise ValueError("missing registry lots")
    union = sh.union_all(list(lots.values()))
    tree = load_envelope(Path(A13_DIR)/ZIPS["Hokkaido"], union.envelope)
    return lead, [(keys[key], key, lots[key], metric_window(tree, lots[key])) for key in keys]


def write_registry(path):
    import csv
    lead, rows = registry_review()
    with path.open("w", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["municipality", "所在", "地番", "role", "a13_buffer_overlap_m2", "status"])
        for role, key, _, (plot, layer) in rows:
            writer.writerow([lead["town"], *key, role, round(plot.intersection(layer.buffer(MARGIN_M)).area, 2),
                             "unverified / graded policy pending"])


def exact_deck_lot(g, town):
    """Legacy outlines cannot establish ownership screening without full MOJ lots."""
    import snowrecon_batch as batch
    import shapely as sh
    areas = [f for f in batch.scan.boundaries() if f["properties"]["N03_004"] == town[1]
             and sh.geometry.shape(f["geometry"]).intersects(g)]
    codes = {f["properties"]["N03_007"] for f in areas}
    pinned = {Path(r["url"]).name[:5] for r in batch.read("scripts/snowrecon_moj2026.json")}
    if not codes or not codes <= pinned:
        return False
    boundary = sh.union_all([sh.make_valid(sh.geometry.shape(f["geometry"])) for f in areas])
    parts = [part for part, _, digest in batch.records(codes, g, boundary) if digest and g.covers(part)]
    return bool(parts) and g.equals(sh.union_all(parts))


def rescreen(lots, old, towns, coverage):
    """Preserve legacy measurements. The envelope can settle only listed lots."""
    import shapely as sh
    selected = {k: g for k, (g, _) in lots.items()
                if old[k].get("doyu_basis") in ("unverified", OUTSIDE)}
    if not selected:
        return
    path = Path(A13_DIR)/ZIPS["Hokkaido"]
    tree = load_envelope(path, sh.union_all([g.envelope for g in selected.values()]))
    features = []
    for pid, g in selected.items():
        row = old[pid]
        town, label = towns[pid]
        plot, layer = metric_window(tree, g)
        zone = layer.buffer(MARGIN_M)
        area = plot.intersection(zone).area
        if town in LISTED and outside(plot, layer) and exact_deck_lot(g, town):
            # Retain independent, full resolution national and protection gates.
            def local(kind):
                return core.to_metres(unary_union(load_kind(path, kind, g.envelope.buffer(.002),
                                                            simplify=False)), core.local_crs(g))
            dop = None
            if coverage:
                dop = core.to_metres(unary_union(hits(*coverage[0], g)), core.local_crs(g))
            if not coverage and row.get("doyu_basis") == OUTSIDE:
                row.pop("block_basis", None)
            row.update(screened_gate(plot, local("kokuyu"), local("hoan"), town, dop,
                                     envelope=layer, a13=row))
        elif row.get("doyu_basis") == OUTSIDE:
            raise ValueError(f"{pid}: previously outside A13, recheck sources")
        print(pid, label, round(area, 2), row["doyu_basis"], row["base_clear"], row.get("block_basis"))
        # Display geometry only. Never use the simplified layer in the gate.
        display = core.from_metres(zone.intersection(plot.envelope.buffer(60)).simplify(6), core.local_crs(g))
        features.append(dict(type="Feature", properties=dict(id=pid, overlap_m2=round(area, 2)),
                             geometry=mapping(sh.set_precision(display, 0.000001))))
    output = Path(ROOT)/"docs/evidence/run75/envelope.geojson"
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(dict(type="FeatureCollection", features=features), separators=(",", ":"))+"\n")
    print("A13 deck", len(selected), "outside", sum(old[k]["doyu_basis"] == OUTSIDE for k in selected))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry-review", action="store_true", help="Export the conditional Run 68 lookup packet")
    parser.add_argument("--doyu-polygons", action="store_true", help="fetch missing R3 coverage")
    parser.add_argument("--cache", type=Path, default=Path(A13_DIR), help="district ZIP directory")
    args = parser.parse_args()
    if args.registry_review:
        return write_registry(Path(ROOT)/"docs/evidence/run75/registry.csv")
    raw = build_copy(args.cache) if args.doyu_polygons and not COPY.exists() else None
    coverage = load_doyu(raw)
    lots = japan_lots()
    if coverage:
        # Compare the prior claims even when adding the archive invalidates the cache.
        if Path(FOREST_PATH).exists():
            prior = json.loads(Path(FOREST_PATH).read_bytes())
            for pid, (lot, _) in lots.items():
                if (prior.get(pid, {}).get("doyu_basis") == OUTSIDE
                        and len(coverage[0][0].query(lot, predicate="intersects"))):
                    raise ValueError(f"{pid}: 道有林 polygon contradicts outside A13")
        from snowrecon_inputs import BATCH
        for pid, row in json.loads((Path(ROOT)/BATCH).read_bytes())["plots"].items():
            if row.get("doyu_basis") == OUTSIDE:
                for part in row["parcel_geometries"]:
                    if len(coverage[0][0].query(shape(part), predicate="intersects")):
                        raise ValueError(f"{pid}: 道有林 polygon contradicts outside A13")
    if os.path.exists(FOREST_PATH):
        try:
            current = cached_payload(FOREST)
        except ValueError:
            current = None  # Changed inputs require a full rebuild below.
        if current is not None:
            if coverage is None and any(r.get("doyu_basis") == "polygon" for r in current.values()):
                raise ValueError("restore district archive before rebuilding polygon evidence")
            rescreen(lots, current, screen_towns(lots, {"DOP": coverage}), coverage)
            if coverage is None:
                Path(FOREST_PATH).write_text(json.dumps(stamped(FOREST, current), ensure_ascii=False, indent=1)+"\n")
                return
    # Preserve the five frozen A13 metrics on the original winners.
    offline = args.doyu_polygons or os.environ.get("SNOWRECON_GATE_ONLY") == "1"
    old = cached_payload(FOREST) if offline else (
        json.load(open(FOREST_PATH)) if os.path.exists(FOREST_PATH) else {})
    legacy = ("hoan_pct", "kokuyu_pct", "kokuyu_touch", "kokuyu_above", "kokuyu_above_ha")
    winners = {p["id"] for p in json.load(open(SNAPSHOT))["plots"] if p["country"] == "Japan"}
    # Gate-only refreshes preserve all DEM-dependent metrics without tile requests.
    out = {pid: {k: old[pid][k] for k in legacy} for pid in lots if offline or pid in winners and pid in old}
    towns = screen_towns(lots, {"DOP": coverage})
    for region, name in ZIPS.items():
        iwate = region == "Iwate"
        if iwate and offline:
            continue
        group = {pid: g for pid, (g, flag) in lots.items() if flag == iwate}
        bounds = unary_union([lot.envelope for lot in group.values()]).envelope.buffer(.04)
        path = os.path.join(A13_DIR, name)
        hoan, kokuyu = (index_of(load_kind(path, kind, bounds)) for kind in ("hoan", "kokuyu"))
        for pid, lot in group.items():
            c = lot.centroid
            row = out.get(pid)
            if row is None:
                row, _ = measure(dict(lat=c.y, lon=c.x), lot, hoan, kokuyu)
            if not iwate:
                near = lot.buffer(.01)

                def local(layer):
                    return to_m(unary_union([g.intersection(near) for g in hits(*layer, near)]), c.y, c.x)

                if coverage is None and (old.get(pid, {}).get("doyu_src") or "").endswith("/2021"):
                    raise ValueError(f"{pid}: restore district archive before rebuilding polygon evidence")
                town, label = towns[pid]
                row.update(screened_gate(to_m(lot, c.y, c.x), local(kokuyu), local(hoan),
                                         town, *polygon_args(coverage, town, local), a13=row))
                row["doyu_muni"] = label
                for kind in ("kokuyu", "hoan"):
                    assert not row[kind + "_pct"] or kind in row.get("block_basis", ""), pid
            out[pid] = row
            print(pid, row, flush=True)
    # Honshu uses separate A13 inputs and is regenerated by snowrecon_honshu.py.
    out.update({pid: row for pid, row in old.items() if pid.startswith("HON-")})
    if coverage is None:
        rescreen(lots, out, towns, None)
    if raw is not None:
        COPY.write_text(raw)
    with open(FOREST_PATH, "w", encoding="utf-8") as file:
        json.dump(stamped(FOREST, out), file, ensure_ascii=False, indent=1)
        file.write("\n")


if __name__ == "__main__":
    main()
