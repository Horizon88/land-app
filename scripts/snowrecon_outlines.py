"""Lot outlines for SnowRecon aerials and slope maps.

Geometry already stored with a plot in the private SnowRecon checkout is
used first (the scored footprint, or the lots of a multi-lot unit). Other
Japan plots are matched to the public MOJ map tiles by lot number and
locality, or by the parcel that contains the pin. Montana plots come from
the Montana State Library cadastral service: the parcel at the pin, plus
any other lots named on the card. Only the boundary is written into this
repo. A card with no boundary keeps a marker.

    python3 scripts/snowrecon_outlines.py

Re-running repaints the close aerial, the wide aerial, and the slope map.
"""
import csv, gzip, json, math, os, re, subprocess, sys, time, urllib.parse, urllib.request
from collections import defaultdict

from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon, shape, mapping
from shapely.ops import transform, unary_union
from pmtiles.reader import Reader
import mapbox_vector_tile

from snowrecon_inputs import PARCEL_SOURCES
from snowrecon_aerial import OUT_DIR, SNAPSHOT, bbox, save_jpeg

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUTLINES = os.path.join(ROOT, "data", "snowrecon_outlines.geojson")
SNOW = os.environ.get("SNOWRECON", "/agent/repos/snowrecon")

PMTILES = PARCEL_SOURCES["amx2024"]["url"]
MT_QUERY = (
    "https://gisservice.mt.gov/arcgis/rest/services/"
    "msdi_cadastral_map_v1/MapServer/1/query"
)
UA = "land-app snowrecon outlines"
CYAN = (0, 229, 255)
HALO = (0, 0, 0)
NEAR = (0.35, 0.22, "near")
FAR = (1.6, 1.0, "far")


def http_bytes(url, offset=None, length=None, tries=4):
    headers = {"User-Agent": UA}
    if offset is not None:
        headers["Range"] = f"bytes={offset}-{offset + length - 1}"
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=50) as r:
                return r.read()
        except Exception as e:
            last = e
    raise last


def pmtiles_reader():
    def get_bytes(offset, length):
        return http_bytes(PMTILES, offset, length, tries=4)
    return Reader(get_bytes)


def norm_chiban(s):
    s = str(s or "")
    s = s.replace("番", "-").replace("－", "-").replace("ー", "-").replace("_", "")
    s = re.sub(r"\s+", "", s)
    return s


def norm_place(s):
    return re.sub(r"[\s_]+", "", str(s or ""))


def wanted_chiban(plot, scored):
    keys = []
    if scored and scored.get("lots"):
        for part in re.split(r"[+＋,、/]", scored["lots"]):
            part = norm_chiban(part)
            if part and any(ch.isdigit() for ch in part):
                keys.append(part)
    name = plot["name"]
    for tok in re.findall(r"\d+(?:-\d+)+", name):
        keys.append(norm_chiban(tok))
    return list(dict.fromkeys(keys))


def oaza_of(plot, scored):
    loc = ""
    if scored and scored.get("locality"):
        loc = scored["locality"]
    elif plot.get("locality"):
        loc = plot["locality"]
    loc = norm_place(loc)
    m = re.search(r"字(.+)$", loc)
    return m.group(1) if m else ""


def xyz(lat, lon, z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    s = math.sin(math.radians(lat))
    y = int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n)
    return x, y


def ring_ll(ring, z, tx, ty, extent=4096):
    n = 2 ** z
    out = []
    for px, py in ring:
        gx = (tx + px / extent) / n
        gy = (ty + py / extent) / n
        lon = gx * 360.0 - 180.0
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy))))
        out.append((lon, lat))
    return out


def mvt_shape(geom, z, tx, ty):
    c = geom["coordinates"]
    if geom["type"] == "Polygon":
        return Polygon(ring_ll(c[0], z, tx, ty), [ring_ll(r, z, tx, ty) for r in c[1:]])
    if geom["type"] == "MultiPolygon":
        polys = []
        for poly in c:
            polys.append(Polygon(ring_ll(poly[0], z, tx, ty), [ring_ll(r, z, tx, ty) for r in poly[1:]]))
        return unary_union(polys)
    return None


class ParcelIndex:
    def __init__(self):
        self.reader = pmtiles_reader()
        self.tiles = {}

    def tile_features(self, z, tx, ty):
        key = (z, tx, ty)
        if key in self.tiles:
            return self.tiles[key]
        raw = self.reader.get(z, tx, ty)
        rows = []
        if raw:
            data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            decoded = mapbox_vector_tile.decode(data)
            layer = decoded.get("fude") or next(iter(decoded.values()))
            for f in layer["features"]:
                g = mvt_shape(f["geometry"], z, tx, ty)
                if g is None or g.is_empty:
                    continue
                props = f.get("properties") or {}
                rows.append((norm_chiban(props.get("地番")), norm_place(props.get("地番区域")), g.buffer(0)))
        self.tiles[key] = rows
        return rows

    def nearby(self, lat, lon, radius=2):
        z = 14
        tx, ty = xyz(lat, lon, z)
        rows = []
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                rows.extend(self.tile_features(z, tx + dx, ty + dy))
        return rows


def load_repo_footprints():
    """Geometry already next to a plot id in SnowRecon. Attributes are dropped."""
    found = {}
    site_root = "/tmp/sr-sites/search-data"
    if not os.path.isdir(site_root) and os.path.isdir(SNOW):
        os.makedirs("/tmp/sr-sites", exist_ok=True)
        raw = subprocess.check_output(
            ["git", "--git-dir", os.path.join(SNOW, ".git"), "archive", "origin/east-rescreen-11dec", "search-data"]
        )
        subprocess.run(["tar", "-x"], input=raw, cwd="/tmp/sr-sites", check=True)
    for dirpath, _, files in os.walk("/tmp/sr-sites"):
        if "sites-input.json" not in files:
            continue
        for s in json.load(open(os.path.join(dirpath, "sites-input.json"), encoding="utf-8")):
            if s.get("id") and s.get("geometry"):
                found.setdefault(s["id"], s["geometry"])
    lots_path = "/tmp/sr-sites/search-data/hitomi-rescore-2026-12-07/lots-resolved.json"
    units = {}
    if os.path.isfile(lots_path):
        raw = json.load(open(lots_path, encoding="utf-8"))
        for key, rows in raw.items():
            geoms = [r["geometry"] for r in rows if r.get("geometry")]
            if geoms:
                units[key] = geoms
    return found, units


def as_poly(geom):
    g = shape(geom).buffer(0)
    if g.geom_type == "GeometryCollection":
        g = unary_union([p for p in g.geoms if p.geom_type in ("Polygon", "MultiPolygon")])
    if g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon"):
        return None
    return g


def near_enough(g, lat, lon):
    pt = Point(lon, lat)
    if g.contains(pt) or g.intersects(pt):
        return True
    # Degrees are a rough metre check at this latitude. 3 km covers a large unit.
    return g.distance(pt) * 111_000 < 3000


def japan_from_tiles(plot, scored, index):
    keys = wanted_chiban(plot, scored)
    oaza = oaza_of(plot, scored)
    rows = index.nearby(plot["lat"], plot["lon"], 2)
    chosen = []
    if keys:
        for ch, area, g in rows:
            if ch not in keys:
                continue
            if oaza and oaza not in area and area not in oaza:
                continue
            chosen.append(g)
        if not chosen:
            for ch, area, g in rows:
                if ch in keys:
                    chosen.append(g)
    if not chosen:
        pt = Point(plot["lon"], plot["lat"])
        for ch, area, g in rows:
            if g.contains(pt):
                chosen.append(g)
                break
    if not chosen:
        return None
    return unary_union(chosen)


def mt_tokens(name):
    body = name.split(" ", 1)[1] if name.startswith("Montana ") else name
    out = []
    for tok in re.findall(r"\d[\d-]*\d", body):
        digits = tok.replace("-", "")
        if len(digits) == 13:
            digits += "0000"
        if len(digits) == 17:
            out.append(digits)
    return list(dict.fromkeys(out))


def mt_query(params):
    url = MT_QUERY + "?" + urllib.parse.urlencode(params)
    last = None
    for i in range(6):
        raw = http_bytes(url, tries=3)
        data = json.loads(raw)
        if data.get("error"):
            last = data["error"].get("message")
            time.sleep(0.4 * (i + 1))
            continue
        geoms = []
        for f in data.get("features") or []:
            g = f.get("geometry")
            if not g:
                continue
            # Drop every attribute. The response was limited to the parcel id.
            geoms.append(shape(g))
        return geoms
    raise RuntimeError(last or "parcel query failed")


def montana_geom(plot):
    geoms = []
    try:
        geoms.extend(mt_query({
            "geometry": f"{plot['lon']},{plot['lat']}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "PARCELID",
            "returnGeometry": "true",
            "f": "geojson",
        }))
    except Exception:
        pass
    for pid in mt_tokens(plot["name"]):
        try:
            geoms.extend(mt_query({
                "where": f"PARCELID='{pid}'",
                "outFields": "PARCELID",
                "returnGeometry": "true",
                "f": "geojson",
            }))
        except Exception:
            continue
    if not geoms:
        return None
    return unary_union([g.buffer(0) for g in geoms if not g.is_empty])


def round_geom(g):
    return transform(lambda x, y, z=None: (round(x, 6), round(y, 6)), g)


def collect():
    plots = json.load(open(SNAPSHOT, encoding="utf-8"))["plots"]
    scored = {}
    # Lot numbers stay in this process. They are not written out.
    csv_path = os.path.join("/tmp", "scored-all.csv")
    if not os.path.isfile(csv_path):
        raw = subprocess.check_output([
            "git", "--git-dir", os.path.join(SNOW, ".git"), "show",
            "origin/east-rescreen-11dec:output/east-rescreen-2026-12-11/scored-all.csv",
        ])
        open(csv_path, "wb").write(raw)
    for row in csv.DictReader(open(csv_path, encoding="utf-8")):
        scored[row["id"]] = row
    footprints, units = load_repo_footprints()
    index = ParcelIndex()
    features = []
    stats = defaultdict(lambda: defaultdict(int))
    for plot in plots:
        region = plot["region"]
        g = None
        how = "marker"
        if plot["id"] in footprints:
            g = as_poly(footprints[plot["id"]])
            if g is not None and near_enough(g, plot["lat"], plot["lon"]):
                how = "outline"
            else:
                g = None
        if g is None and plot["id"].startswith("HR-N") and plot["id"][3:] in units:
            parts = [as_poly(x) for x in units[plot["id"][3:]]]
            parts = [p for p in parts if p is not None]
            if parts:
                g = unary_union(parts)
                if near_enough(g, plot["lat"], plot["lon"]):
                    how = "outline"
                else:
                    g = None
        if g is None and plot["country"] == "Japan":
            try:
                g = japan_from_tiles(plot, scored.get(plot["id"]), index)
            except Exception as e:
                print(f"japan {plot['id']}: {e}", flush=True)
                g = None
            if g is not None and not g.is_empty:
                how = "outline"
            else:
                g = None
        if g is None and plot["country"] == "USA":
            try:
                g = montana_geom(plot)
            except Exception as e:
                print(f"montana {plot['id']}: {e}", flush=True)
                g = None
            if g is not None and not g.is_empty:
                how = "outline"
            else:
                g = None
        stats[region][how] += 1
        if g is None:
            print(f"marker {plot['id']} {region}", flush=True)
            continue
        # Reject a runaway union.
        if g.area > 2:  # degrees squared, far larger than any unit
            stats[region]["outline"] -= 1
            stats[region]["marker"] += 1
            print(f"marker {plot['id']} oversized", flush=True)
            continue
        g = round_geom(g)
        features.append({
            "type": "Feature",
            "properties": {"id": plot["id"]},
            "geometry": mapping(g),
        })
        print(f"outline {plot['id']} {region}", flush=True)
    doc = {"type": "FeatureCollection", "features": features}
    text = json.dumps(doc, ensure_ascii=False)
    for banned in ("登記", "地番", "所有者", "owner", "Owner", "lien"):
        if banned in text:
            raise SystemExit(f"refusing to write outlines: found {banned}")
    json.dump(doc, open(OUTLINES, "w", encoding="utf-8"), ensure_ascii=False)
    open(OUTLINES, "a").write("\n")
    print("wrote", len(features), "outlines", dict(stats), flush=True)
    return {f["properties"]["id"]: shape(f["geometry"]) for f in features}, stats


def project(lon, lat, bounds, merc):
    minlon, minlat, maxlon, maxlat = bounds
    if merc:
        def mx(lo):
            return (lo + 180.0) / 360.0
        def my(la):
            s = math.sin(math.radians(la))
            return 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)
        x0, x1 = mx(minlon), mx(maxlon)
        y0, y1 = my(maxlat), my(minlat)
        return (mx(lon) - x0) / (x1 - x0), (my(lat) - y0) / (y1 - y0)
    return (lon - minlon) / (maxlon - minlon), (maxlat - lat) / (maxlat - minlat)


def draw_geom(draw, geom, bounds, merc, w, h):
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    for poly in polys:
        rings = [poly.exterior] + list(poly.interiors)
        for ring in rings:
            pts = []
            for lon, lat in ring.coords:
                fx, fy = project(lon, lat, bounds, merc)
                pts.append((fx * w, fy * h))
            if len(pts) < 2:
                continue
            draw.line(pts, fill=HALO, width=11, joint="curve")
            draw.line(pts, fill=CYAN, width=6, joint="curve")


def draw_marker(draw, w, h):
    cx, cy, r = w // 2, h // 2, 8
    draw.ellipse((cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2), fill=HALO)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255))
    draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(20, 20, 20))


def frame_hits(geom, bounds):
    from shapely.geometry import box
    minlon, minlat, maxlon, maxlat = bounds
    return geom.intersects(box(minlon, minlat, maxlon, maxlat))


def decorate(image, plot, kind, outlines):
    """Draw the lot outline, or a marker when this card has no boundary.
    A huge lot whose edge misses this frame still gets the marker so the pin
    stays visible."""
    w_km, h_km = (0.35, 0.22) if kind == "near" else (1.6, 1.0)
    bounds = bbox(float(plot["lat"]), float(plot["lon"]), w_km, h_km)
    merc = plot["country"] == "Japan"
    draw = ImageDraw.Draw(image)
    geom = outlines.get(plot["id"]) if outlines is not None else None
    if geom is not None and not geom.is_empty:
        draw_geom(draw, geom, bounds, merc, image.width, image.height)
        if not frame_hits(geom, bounds):
            draw_marker(draw, image.width, image.height)
    else:
        draw_marker(draw, image.width, image.height)


def paint(outlines):
    plots = json.load(open(SNAPSHOT, encoding="utf-8"))["plots"]
    n = 0
    for plot in plots:
        for w_km, h_km, kind in (NEAR, FAR):
            path = os.path.join(OUT_DIR, f"{plot['id']}-{kind}.jpg")
            im = Image.open(path).convert("RGB")
            decorate(im, plot, kind, outlines)
            save_jpeg(im, path)
            n += 1
        print(f"painted {plot['id']}", flush=True)
    print(f"painted {n} aerials", flush=True)


_loaded = None


def load_outlines():
    global _loaded
    if _loaded is not None:
        return _loaded
    if not os.path.isfile(OUTLINES):
        _loaded = {}
        return _loaded
    doc = json.load(open(OUTLINES, encoding="utf-8"))
    _loaded = {f["properties"]["id"]: shape(f["geometry"]) for f in doc["features"]}
    return _loaded


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "--paint":
        paint(load_outlines())
        return
    outlines, stats = collect()
    if mode != "--geometry":
        paint(outlines)
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
