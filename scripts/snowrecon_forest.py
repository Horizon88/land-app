"""Forest status for the Japan SnowRecon cards, from MLIT A13.

The latest national land-information forest layer is A13, Heisei 27 (2015),
product spec 3.2. Hokkaido is A13-15_01 and Iwate is A13-15_03:

    https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_01_GML.zip
    https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_03_GML.zip

Layer 08 is 国有林 and layer 10 is 保安林. The zips are not committed.
Use the published plot unions, falling back to original source outlines.
Preserve original A13 results. FY2021 prefecture coverage is opt-in by
district archive and N03 municipality. Use Table 1 only for confirmed municipal absence.

    python3 scripts/snowrecon_forest.py
    python3 scripts/snowrecon_resorts.py
    python3 scripts/snowrecon_merge.py
"""
import io, json, math, os, zipfile
import urllib.request

import fiona
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

from snowrecon_inputs import FOREST, cached_payload, stamped
from snowrecon_japan import LISTED, TABLE_SOURCE, japan_lots, municipalities, screen_towns
from snowrecon_aerial import OUT_DIR, SNAPSHOT, bbox, save_jpeg, tile_xy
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
GSI = "https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png"
UA = "land-app snowrecon forest"
FRAMES = {"far": (1.6, 1.0), "region": (20.0, 12.5)}


def to_m(geom, lat0, lon0):
    cos = math.cos(math.radians(lat0))
    return transform(
        lambda x, y, z=None: ((x - lon0) * 111320.0 * cos, (y - lat0) * 110540.0),
        geom,
    )


def layer_kind(name):
    base = os.path.basename(name).lower()
    # A13 names end in 07 forest, 08 national forest, 09 private plan, 10 protection.
    if base.endswith("08.shp"):
        return "kokuyu"
    if base.endswith("10.shp"):
        return "hoan"
    return None


def load_kind(zip_path, kind, bounds):
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".shp") and layer_kind(n) == kind]
    if not names:
        raise SystemExit(f"no {kind} shapefile in {zip_path}")
    geoms = []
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
                g = g.simplify(0.00012, preserve_topology=True)
                if not g.is_empty:
                    geoms.append(g)
    print(f"loaded {kind} {os.path.basename(zip_path)} {len(geoms)} from {len(names)} files", flush=True)
    return geoms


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


_dem = {}


def dem_tile(tx, ty, z=13):
    key = (z, tx, ty)
    if key in _dem:
        return _dem[key]
    url = GSI.format(z=z, x=tx, y=ty)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
        arr = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"))
        x = (arr[:, :, 0].astype(np.int32) << 16) + (arr[:, :, 1].astype(np.int32) << 8) + arr[:, :, 2].astype(np.int32)
        elev = np.where(x >= 8388608, (x - 16777216) * 0.01, x * 0.01).astype(np.float64)
        nodata = (arr[:, :, 0] == 128) & (arr[:, :, 1] == 0) & (arr[:, :, 2] == 0)
        elev[nodata] = np.nan
    except Exception:
        elev = None
    _dem[key] = elev
    return elev


def elev_at(lon, lat, z=13):
    x, y = tile_xy(lat, lon, z)
    tx, ty = math.floor(x), math.floor(y)
    tile = dem_tile(tx, ty, z)
    if tile is None:
        return None
    px = min(255, max(0, int((x - tx) * 256)))
    py = min(255, max(0, int((y - ty) * 256)))
    v = float(tile[py, px])
    if math.isnan(v):
        return None
    return v


def sample_elev(geom, step_m, lat):
    minx, miny, maxx, maxy = geom.bounds
    cos = math.cos(math.radians(lat))
    dx = step_m / (111320.0 * cos)
    dy = step_m / 110540.0
    vals = []
    y = miny
    prepared = prep(geom)
    while y <= maxy + dy:
        x = minx
        while x <= maxx + dx:
            if prepared.contains(Point(x, y)):
                v = elev_at(x, y)
                if v is not None:
                    vals.append(v)
            x += dx
        y += dy
    if not vals:
        c = geom.representative_point()
        v = elev_at(c.x, c.y)
        if v is not None:
            vals.append(v)
    return vals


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


# FY2021 DOP district downloads, in the zones listed on the prefecture page.
ZONES = {"1991200": 30171, "1991300": 30172, "1991600": 30172,
         "1991800": 30172, "1991900": 30172, "1992100": 30172}


def datum_transform(zone):
    from pyproj.transformer import TransformerGroup
    group = TransformerGroup(zone, 6668, always_xy=True)
    for tr in group.transformers:
        if "tky2jgd" in tr.definition.lower():
            return tr, "TKY2JGD"
    from pyproj import Transformer
    return Transformer.from_crs(zone, 6668, always_xy=True), "helmert"


def load_doyu(code):
    path = os.path.join(A13_DIR, code + ".zip")
    if not os.path.isfile(path):
        return None
    tr, shift = datum_transform(ZONES[code])
    polygons = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.lower().endswith(".shp"):
                continue
            with fiona.open(f"zip://{path}!{name}") as src:
                for feature in src:
                    if not feature.geometry:
                        continue
                    g = shape(feature.geometry)
                    if g.geom_type in ("Polygon", "MultiPolygon") and not g.is_empty:
                        polygons.append(transform(tr.transform, g).buffer(0))
    if not polygons or not any(not g.is_empty for g in polygons):
        return None
    return index_of(polygons), shift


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
    private = protection.intersection(lot.buffer(500)).difference(national).difference(doyu).difference(lot)
    private = private.buffer(0)  # discard any isolated line contacts
    edge = 0 if private.is_empty else private.boundary.intersection(lot.boundary).length
    row.update(base_clear=not basis and share == 0,
               skithru=bool(edge >= 100), skithru_edge_m=round(edge, 2),
               skithru_ha=round(private.area / 10000, 4))
    return row


def screened_gate(lot, national, protection, town, polygons=None, source=None, shift=None, *, a13=None):
    absent = town is not None and town not in LISTED
    if polygons is not None:
        if absent and polygons.intersects(lot):
            raise ValueError("道有林 polygon contradicts code table")
        basis = "polygon"
    elif absent:
        polygons, source, basis = Polygon(), TABLE_SOURCE, "municipality-absent"
    else:
        basis = "unverified"
    return dict(gate(lot, national, protection, polygons, source, shift, a13=a13), doyu_basis=basis)


def main():
    lots = japan_lots()
    # Preserve the five frozen A13 metrics on the original winners.
    offline = os.environ.get("SNOWRECON_GATE_ONLY") == "1"
    old = cached_payload(FOREST) if offline else (
        json.load(open(FOREST_PATH)) if os.path.exists(FOREST_PATH) else {})
    legacy = ("hoan_pct", "kokuyu_pct", "kokuyu_touch", "kokuyu_above", "kokuyu_above_ha")
    winners = {p["id"] for p in json.load(open(SNAPSHOT))["plots"] if p["country"] == "Japan"}
    # Gate-only refreshes preserve all DEM-dependent metrics without tile requests.
    out = {pid: {k: old[pid][k] for k in legacy} for pid in lots if offline or pid in winners and pid in old}
    districts = {code: load_doyu(code) for code in ZONES}
    towns = screen_towns(lots, districts)
    coverage_codes = municipalities(lots) if any(districts.values()) else {}
    for region, name in ZIPS.items():
        iwate = region == "Iwate"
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
                code = coverage_codes.get(pid)
                coverage = districts.get(code)
                near = lot.buffer(.01)

                def local(layer):
                    return to_m(unary_union([g.intersection(near) for g in hits(*layer, near)]), c.y, c.x)

                if coverage is None and (old.get(pid, {}).get("doyu_src") or "").endswith("/2021"):
                    raise ValueError(f"{pid}: restore district archive before rebuilding polygon evidence")
                polygon_args = (local(coverage[0]), f"{code}/2021", coverage[1]) if coverage else ()
                town, label = towns[pid]
                row.update(screened_gate(to_m(lot, c.y, c.x), local(kokuyu), local(hoan),
                                         town, *polygon_args, a13=row))
                row["doyu_muni"] = label
                for kind in ("kokuyu", "hoan"):
                    assert not row[kind + "_pct"] or kind in row.get("block_basis", ""), pid
            out[pid] = row
            print(pid, row, flush=True)
    # Honshu uses separate A13 inputs and is regenerated by snowrecon_honshu.py.
    out.update({pid: row for pid, row in old.items() if pid.startswith("HON-")})
    with open(FOREST_PATH, "w", encoding="utf-8") as file:
        json.dump(stamped(FOREST, out), file, ensure_ascii=False, indent=1)
        file.write("\n")


if __name__ == "__main__":
    main()
