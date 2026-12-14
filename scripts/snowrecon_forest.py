"""Forest status for the Japan SnowRecon cards, from MLIT A13.

The latest national land-information forest layer is A13, Heisei 27 (2015),
product spec 3.2. Hokkaido is A13-15_01 and Iwate is A13-15_03:

    https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_01_GML.zip
    https://nlftp.mlit.go.jp/ksj/gml/data/A13/A13-15/A13-15_03_GML.zip

Layer 08 is 国有林 and layer 10 is 保安林. The zips are not committed.
Lot outlines are the ones drawn on the cards (data/snowrecon_outlines.geojson).
docs/jp_parcels.geojson is an older 300-parcel set and does not contain these
61 lots, so it is not the geometry used here.

    python3 scripts/snowrecon_forest.py
    python3 scripts/snowrecon_merge.py
"""
import io, json, math, os, zipfile
import urllib.request

import fiona
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont
from shapely.geometry import Point, box, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

from snowrecon_aerial import OUT_DIR, SNAPSHOT, bbox, save_jpeg, tile_xy
from snowrecon_context import paint_road
from snowrecon_outlines import draw_geom, load_outlines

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
    zf = zipfile.ZipFile(zip_path)
    names = [n for n in zf.namelist() if n.lower().endswith(".shp") and layer_kind(n) == kind]
    if not names:
        raise SystemExit(f"no {kind} shapefile in {zip_path}")
    import tempfile
    out = tempfile.mkdtemp(prefix="a13-")
    geoms = []
    for shp_name in names:
        stem = os.path.splitext(shp_name)[0]
        for n in zf.namelist():
            if n.startswith(stem + "."):
                dest = os.path.join(out, os.path.basename(n))
                with zf.open(n) as src, open(dest, "wb") as dst:
                    dst.write(src.read())
        shp = os.path.join(out, os.path.basename(shp_name))
        with fiona.open(shp) as src:
            for feat in src:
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


def main():
    plots = [p for p in json.load(open(SNAPSHOT, encoding="utf-8"))["plots"] if p.get("country") == "Japan"]
    outlines = load_outlines()
    ctxs = {}
    if os.path.isfile(CONTEXT_PATH):
        ctxs = json.load(open(CONTEXT_PATH, encoding="utf-8"))
    layers = {}
    for region, name in ZIPS.items():
        path = os.path.join(A13_DIR, name)
        if not os.path.isfile(path):
            raise SystemExit(f"missing {path}")
        group = [p for p in plots if (p["region"] == "Iwate") == (region == "Iwate")]
        pad = 0.04
        minx = min(p["lon"] for p in group) - pad
        maxx = max(p["lon"] for p in group) + pad
        miny = min(p["lat"] for p in group) - pad
        maxy = max(p["lat"] for p in group) + pad
        bounds = box(minx, miny, maxx, maxy)
        layers[region] = {
            "hoan": index_of(load_kind(path, "hoan", bounds)),
            "kokuyu": index_of(load_kind(path, "kokuyu", bounds)),
        }
    out = {}
    for i, plot in enumerate(plots, 1):
        lot = outlines.get(plot["id"])
        if lot is None or lot.is_empty:
            print("no outline", plot["id"], flush=True)
            continue
        if not lot.is_valid:
            lot = lot.buffer(0)
        pack = layers["Iwate" if plot["region"] == "Iwate" else "Hokkaido"]
        row, _koku = measure(plot, lot, pack["hoan"], pack["kokuyu"])
        out[plot["id"]] = row
        print(
            f"{i}/{len(plots)} {plot['id']} hoan {row['hoan_pct']} kokuyu {row['kokuyu_pct']} "
            f"touch {row['kokuyu_touch']} above {row['kokuyu_above']} {row['kokuyu_above_ha']}",
            flush=True,
        )
    text = json.dumps(out, ensure_ascii=False)
    for banned in ("登記", "地番", "所有者", "owner", "Owner", "lien"):
        if banned in text:
            raise SystemExit(f"refusing to write forest file: found {banned}")
    json.dump(out, open(FOREST_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(FOREST_PATH, "a").write("\n")
    for plot in plots:
        pack = layers["Iwate" if plot["region"] == "Iwate" else "Hokkaido"]
        paint(plot, outlines.get(plot["id"]), pack["kokuyu"], ctxs.get(plot["id"]))
        print("paint", plot["id"], flush=True)
    print("forest", len(out), flush=True)


if __name__ == "__main__":
    main()
