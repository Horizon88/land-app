"""Japan: any parcel in the Ministry of Justice cadastral map (MojMap / 登記所備付地図) around the Hokkaido
target areas, ranked by its own terrain. A list Hitomi can take straight to the Legal Affairs Bureau.

Source: MojMap AMX vector tiles (source.coop smartmaps/amx-2024-04, PMTiles, z14). Each parcel has
地番区域 (town / aza) and 地番 (chiban). Only land with an official map is covered: some mountain
areas have none and simply don't show.
For each area: read every z14 tile, rebuild parcels cut by tile edges (same 地番区域 + 地番), keep
parcels of MIN_HA+, then measure each one on the terrarium DEM (scripts/terrain.py): vertical drop,
share at 20-40 degrees, north-facing share, relief within 3 km, and score like the Montana run.

Writes data/jp_cadastral.json (all measured parcels), docs/jp_parcels.geojson (top 300 outlines) and
docs/jp_parcels_for_hitomi.csv (top 200: 地番区域, 地番, hectares, metrics, map link).
Usage: python3 scripts/jp_cadastral.py [area ...]      (default: all areas)
"""
import csv, gzip, json, math, os, re, ssl, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import terrain
from snowrecon_inputs import PARCEL_SOURCES
from pmtiles.reader import Reader
import mapbox_vector_tile as mvt
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
URL = PARCEL_SOURCES["amx2024"]["url"]
OUT = os.path.join(ROOT, "data", "jp_cadastral.json")
GEO = os.path.join(ROOT, "docs", "jp_parcels.geojson")
CSV = os.path.join(ROOT, "docs", "jp_parcels_for_hitomi.csv")
Z = 14
MIN_HA = 3.0
# (name, south, west, north, east): the Niseko / Shiribeshi / Sorachi areas we have been hunting
AREAS = [("Rankoshi", 42.74, 140.38, 42.92, 140.62), ("Niseko", 42.80, 140.62, 42.92, 140.78),
         ("Kutchan", 42.84, 140.70, 43.00, 140.88), ("Kyowa", 42.92, 140.48, 43.06, 140.66),
         ("Iwanai", 42.92, 140.42, 43.02, 140.56), ("Kuromatsunai", 42.60, 140.25, 42.74, 140.42),
         ("Otaru", 43.06, 140.88, 43.22, 141.10), ("Iwamizawa", 43.12, 141.72, 43.30, 141.98)]

_ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or ("/root/.ccr/ca-bundle.crt" if os.path.exists("/root/.ccr/ca-bundle.crt") else None))

def _fetch(off, ln):
    for i in range(3):
        try:
            rq = urllib.request.Request(URL, headers={"Range": f"bytes={off}-{off + ln - 1}"})
            return urllib.request.urlopen(rq, context=_ctx, timeout=90).read()
        except Exception:
            if i == 2: raise

_dir = lru_cache(maxsize=256)(_fetch)        # directories are small and read again and again; tiles are not cached

def get_bytes(off, ln):
    return _dir(off, ln) if ln <= 65536 else _fetch(off, ln)

reader = Reader(get_bytes)

def tile_range(s, w, n, e):
    def xy(lat, lon):
        k = 2 ** Z; la = math.radians(lat)
        return int((lon + 180) / 360 * k), int((1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * k)
    x0, y0 = xy(n, w); x1, y1 = xy(s, e)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]

def read_tile(xy):
    x, y = xy
    try: t = reader.get(Z, x, y)
    except Exception: return []
    if not t: return []
    try: t = gzip.decompress(t)
    except OSError: pass
    k = 2 ** Z; out = []
    layer = mvt.decode(t).get("fude") or {}
    ext = layer.get("extent", 4096)
    def ll(p):  # tile coords (y up) -> lon, lat
        lon = (x + p[0] / ext) / k * 360 - 180
        yy = y + (ext - p[1]) / ext
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / k))))
        return (lon, lat)
    def conv(c, depth):
        return [ll(p) for p in c] if depth == 0 else [conv(q, depth - 1) for q in c]
    for f in layer.get("features", []):
        g = f["geometry"]; pr = f["properties"]
        if g["type"] not in ("Polygon", "MultiPolygon"): continue
        try:
            geom = shape({"type": g["type"], "coordinates": conv(g["coordinates"], 1 if g["type"] == "Polygon" else 2)}).buffer(0)
        except Exception: continue
        out.append(((pr.get("地番区域") or "", pr.get("地番") or ""), geom, pr))
    return out

def m2(geom):
    c = geom.centroid
    return geom.area * 111320 * math.cos(math.radians(c.y)) * 110570

def score(t, rel):
    return round(max(0, min(100, min(45, t["vert"] / 10) + min(20, t["ski"] * 50) + 10 * t["north"] * min(1, t["ski"] * 4)
                            + min(15, max(0, rel - t["vert"]) / 60) + min(10, t["slope"] / 2))))

def area_parcels(name, s, w, n, e):
    tiles = tile_range(s, w, n, e)
    pieces = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(read_tile, tiles):
            for key, g, pr in res:
                pieces.setdefault(key, ([], pr))[0].append(g)
    out = []
    for (ku, ch), (gs, pr) in pieces.items():
        if not ch or ch.startswith("("): continue          # merged / unnumbered pieces
        g = unary_union(gs) if len(gs) > 1 else gs[0]
        a = m2(g)
        if a >= MIN_HA * 10000:
            out.append({"area": name, "ku": ku, "chiban": ch, "ha": round(a / 10000, 2), "geom": g,
                        "accuracy": pr.get("精度区分"), "survey": pr.get("座標値種別"), "map": pr.get("地図名")})
    print(f"jp-cadastral: {name}: {len(tiles)} tiles, {len(pieces)} parcels, {len(out)} of {MIN_HA}+ ha", file=sys.stderr)
    return out

def measure(p):
    g = p["geom"]; t = terrain.parcel_stats(g, z=14); c = g.centroid; rel = terrain.relief(c.y, c.x)
    return dict({k: v for k, v in p.items() if k != "geom"}, lat=round(c.y, 5), lon=round(c.x, 5), terrain=t, relief3=rel,
                score=score(t, rel), geom=mapping(g.simplify(0.00002)))

def place(ku):
    return " ".join(x for x in ku.split("_") if x)

def main(names):
    areas = [a for a in AREAS if not [n for n in names if not n.startswith("--")] or a[0] in names]
    old = json.load(open(OUT)) if os.path.exists(OUT) else []
    if "--rewrite" in names:                       # only rebuild the outputs from data/jp_cadastral.json
        areas, keep, res = [], old, []
    else:
        keep = [p for p in old if p["area"] not in {a[0] for a in areas}]
        parcels = [p for a in areas for p in area_parcels(*a)]
        print(f"jp-cadastral: measuring {len(parcels)} parcels", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=6) as ex:
            res = list(ex.map(measure, parcels))
    # one row per parcel (the areas overlap), numbered land only (skips 水 waterways, 道 roads, unnumbered strips)
    seen, allp = set(), []
    for p in sorted(keep + res, key=lambda p: -p["score"]):
        k = (p["ku"], p["chiban"])
        if k in seen or not re.match(r"[0-9０-９]", p["chiban"]): continue
        seen.add(k); allp.append(p)
    for p in allp[1000:]: p.pop("geom", None)       # keep the file small: outlines only for the top 1000
    json.dump(allp, open(OUT, "w"), separators=(",", ":"), ensure_ascii=False)
    feats = [{"type": "Feature", "geometry": p["geom"], "properties": {"area": p["area"], "place": place(p["ku"]), "chiban": p["chiban"], "ha": p["ha"],
              "score": p["score"], "vert": p["terrain"]["vert"], "ski": p["terrain"]["ski"], "north": p["terrain"]["north"]}} for p in allp[:300]]
    json.dump({"type": "FeatureCollection", "features": feats}, open(GEO, "w"), separators=(",", ":"), ensure_ascii=False)
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Rank", "Search area", "地番区域 (place)", "地番 (chiban)", "Hectares", "Vertical m", "% at 20-40°", "% of steep facing north",
                    "Relief within 3 km (m)", "Score", "Top / bottom elevation (m)", "Map accuracy (精度区分)", "Lat", "Lon", "Google Maps"])
        for i, p in enumerate(allp[:200], 1):
            t = p["terrain"]
            w.writerow([i, p["area"], place(p["ku"]), p["chiban"], p["ha"], t["vert"], round(t["ski"] * 100), round(t["north"] * 100), p["relief3"],
                        p["score"], f"{t['top']} / {t['bottom']}", p.get("accuracy") or "", p["lat"], p["lon"],
                        f"https://www.google.com/maps/search/?api=1&query={p['lat']},{p['lon']}"])
    print(f"jp-cadastral: {len(allp)} parcels measured; top: " + "; ".join(f"{place(p['ku'])} {p['chiban']} ({p['ha']} ha, {p['terrain']['vert']} m, score {p['score']})" for p in allp[:5]), file=sys.stderr)

if __name__ == "__main__":
    main(sys.argv[1:])
