"""Viewshed: can you actually SEE the water (and how much of it) from a listing?

Distance-to-water isn't a view: 300 m from the sea behind a hill sees
nothing; a hillside 2 km up can see the whole bay. For each candidate listing
this casts 72 sight lines (every 5°) over open terrain-elevation tiles (AWS
Terrain Tiles, terrarium encoding, zoom 11 ≈ 55-75 m/px) and asks, per line,
whether water is visible over the terrain within 7 km from an observer 8 m
above ground (a 2-storey window). Sea pixels must be ≤ 0.5 m and on the ocean
side of the Natural Earth coastline. Austrian lakes use their own outlines and
water levels. A null coast_km means beyond 50 km, while an absent distance
leaves the coastline mask as the sole geographic test for sea.
Each line also counts as "panorama" when nothing within 1 km rises > ~2° above
eye level and it looks down onto ground ≥ 100 m below the eye (ridges, alps).
A lot counts as flat (score capped) only when the ground within 1 km varies by
less than 30 m: prominence alone reads ~0 on an even hillside.

Bare-earth terrain only: trees and buildings are not modelled, so this says
"the land allows a view", which the listing text, photos and Claude's review
then confirm or contradict.

Writes onto each row:
  view_deg     degrees of horizon with water in sight (0-360)
  view_near_km distance to the nearest visible water
  elev_m       ground elevation
  prom_m       elevation above the median of the surrounding 1.5 km
  pano_deg     degrees of horizon with an open, downhill sightline (mountain panorama)
  relief_m     highest minus lowest ground within 1 km (local relief; flat-lot test)
  view_v       3 = sea checked against the coastline at each sample
  view_retry   retry an incomplete measurement or invalid legacy water claim
  view_score   0-100: max(water view, prominence/elevation/panorama) + listing text
               + photo reviews; flat lots (relief < 30 m, see flat_lot) > 0.3 km from the sea cap at 35
Rows pinned only to their town (loc_src="town", scripts/town_geocode.py) are never measured, and
--rescore strips any view fields from them: a town-centre pin says nothing about the lot's view.
Usage: python3 scripts/viewshed.py [--missing|--rescore] [docs/listings.json] [docs/saved_plots.json]
  --rescore  recompute scores offline and withdraw invalid water claims until --missing succeeds
"""
import json, math, os, re, stat, subprocess, sys, tempfile, threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import numpy as np
from PIL import Image

if __package__:
    from . import shards
    from .view_fields import VIEW_CARRY, VIEW_FIELDS, town_pin
else:
    import shards
    from view_fields import VIEW_CARRY, VIEW_FIELDS, town_pin

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.environ.get("DEM_CACHE", "/tmp/dem_cache")
Z = 11
RAYS = 72
MAX_KM = 7.0
EYE_M = 8.0
os.makedirs(CACHE, exist_ok=True)

def tile_xy(lat, lon, z=Z):
    n = 2 ** z
    la = math.radians(lat)
    return ((lon + 180) / 360 * n, (1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * n)

def tile_path(x, y): return os.path.join(CACHE, f"{Z}_{x}_{y}.png")

def download(xy):
    x, y = xy; p = tile_path(x, y)
    if os.path.exists(p) and os.path.getsize(p) > 100: return
    subprocess.run(["curl", "-s", "-m", "40", "-o", p,
                    f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png"])

_lru = OrderedDict(); _lock = threading.Lock()
def tile(x, y):
    k = (x, y)
    with _lock:
        if k in _lru: _lru.move_to_end(k); return _lru[k]
    p = tile_path(x, y)
    if not os.path.exists(p): download(k)
    try:
        with Image.open(p) as image:
            if image.size != (256, 256): raise ValueError("Incomplete terrain tile")
            a = np.asarray(image.convert("RGB"), dtype=np.float32)
        e = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
    except (OSError, ValueError):
        # A truncated image or an HTTP error body must not block the next download.
        try: os.unlink(p)
        except FileNotFoundError: pass
        e = None
    with _lock:
        _lru[k] = e
        if len(_lru) > 400: _lru.popitem(last=False)
    return e

def elev(fx, fy):
    x, y = int(fx), int(fy)
    t = tile(x, y)
    if t is None: return None
    px = min(255, max(0, int((fx - x) * 256))); py = min(255, max(0, int((fy - y) * 256)))
    return float(t[py, px])

# ---- Austrian lakes: flat surfaces at their own level ----
LAKES = []
def load_lakes():
    p = os.path.join(ROOT, "scripts", "geo", "austria_lakes.json")
    if not os.path.exists(p): return
    with open(p) as f:
        LAKES[:] = json.load(f)
    _masks.clear()

_masks = {}
def lake_level(L):
    """Water level = median ground elevation along the lake's own points."""
    if L.get("level") is None:
        vals = []
        for la, lo in L["pts"][:: max(1, len(L["pts"]) // 30)]:
            fx, fy = tile_xy(la, lo); v = elev(fx, fy)
            if v is None: return None
            vals.append(v)
        L["level"] = float(np.median(vals))
    return L["level"]

def lake_mask(x, y):
    """256×256 water level mask of lake pixels for tile (x, y), from the lake outlines
    (polygons) and hand-drawn axes (polyline ± half-width). Cached per tile."""
    if (x, y) in _masks: return _masks[(x, y)]
    n = 2 ** Z
    px = (np.arange(256) + 0.5) / 256
    lon = (x + px) / n * 360 - 180                                   # per column
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + px) / n))))  # per row
    LON, LAT = np.meshgrid(lon, lat)
    lo0, lo1, la0, la1 = lon.min(), lon.max(), lat.min(), lat.max()
    mask = np.full((256, 256), np.nan, dtype=np.float32)
    for L in LAKES:
        P = np.array(L["pts"])                      # (lat, lon)
        if P[:, 1].max() < lo0 - .05 or P[:, 1].min() > lo1 + .05 or P[:, 0].max() < la0 - .05 or P[:, 0].min() > la1 + .05:
            continue
        if L.get("hw", 0) > 0:                       # axis: within half-width of the polyline
            kx = 111320 * np.cos(np.radians(LAT)); ky = 110540
            best = np.full(LAT.shape, 1e12)
            for (a0, b0), (a1, b1) in zip(P[:-1], P[1:]):
                ax, ay = (b0 - LON) * kx, (a0 - LAT) * ky
                bx, by = (b1 - LON) * kx, (a1 - LAT) * ky
                vx, vy = bx - ax, by - ay
                t = np.clip(-(ax * vx + ay * vy) / np.maximum(vx * vx + vy * vy, 1e-9), 0, 1)
                dx_, dy_ = ax + t * vx, ay + t * vy
                best = np.minimum(best, dx_ * dx_ + dy_ * dy_)
            inside = best <= (L["hw"] * 1000) ** 2
        else:                                        # polygon: even-odd ray casting
            inside = np.zeros(LAT.shape, dtype=bool)
            ys, xs = P[:, 0], P[:, 1]
            for i in range(len(P) - 1):
                y0, x0, y1, x1 = ys[i], xs[i], ys[i + 1], xs[i + 1]
                if y0 == y1: continue
                cond = (LAT >= min(y0, y1)) & (LAT < max(y0, y1))
                xint = x0 + (LAT - y0) * (x1 - x0) / (y1 - y0)
                inside ^= cond & (LON < xint)
        if inside.any():
            level = lake_level(L)
            if level is None: return None
            mask[inside] = level
    _masks[(x, y)] = mask
    return mask

# ---- Ocean: use the same cached Natural Earth lines as global_distances ----
@lru_cache(maxsize=1)
def coast_edges():
    if __package__:
        from . import global_distances as geo
    else:
        import global_distances as geo
    with open(geo.fetch(geo.COAST_URL, "ne_10m_coastline.geojson")) as f:
        features = json.load(f)["features"]
    edges = []
    for feature in features:
        g = feature["geometry"]
        lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        for line in lines:
            pts = np.asarray(line)[:, :2]
            edges.append(np.column_stack((pts[:-1], pts[1:])))
    return np.concatenate(edges).T

@lru_cache(maxsize=256)
def sea_mask(x, y):
    """Classify DEM pixel centres by counting crossings north to the open Arctic."""
    n = 2 ** Z
    px = (np.arange(256) + 0.5) / 256
    lon = (x + px) / n * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + px) / n))))
    x0, y0, x1, y1 = coast_edges()
    # Include distant crossings too. A tile can be entirely inland.
    keep = (np.minimum(x0, x1) <= lon[-1]) & (np.maximum(x0, x1) > lon[0])
    x0, y0, x1, y1 = x0[keep], y0[keep], x1[keep], y1[keep]
    mask = np.empty((256, 256), dtype=bool)
    for col, meridian in enumerate(lon):
        # Half-open intervals count shared vertices once and skip parallel edges.
        hit = (x0 > meridian) != (x1 > meridian)
        t = (meridian - x0[hit]) / (x1[hit] - x0[hit])
        crossings = np.sort(y0[hit] + t * (y1[hit] - y0[hit]))
        mask[:, col] = (len(crossings) - np.searchsorted(crossings, lat)) % 2 == 0
    return mask

def at_sea(fx, fy):
    x, y = int(fx), int(fy)
    return sea_mask(x, y)[int((fy - y) * 256), int((fx - x) * 256)]

COAST_PAD_KM = 0.15     # slack on coast_km (coastline vector vs DEM pixel edge)
PANO_DROP_M = 100.0     # a sight line "opens" when it looks down onto ground this far below the eye
PANO_NEAR_M = 1000.0    # ... and nothing within this range rises more than PANO_BLOCK above eye level
PANO_BLOCK = 0.035      # ~2°
RELIEF_R_M = 1000.0     # radius for relief_m
VIEW_V = 3
UNKNOWN_COAST = object()  # no distance field, unlike the explicit null beyond 50 km

def inland_m(coast_km):
    """Radius (m) around the pin inside which a ≤0.5 m pixel is flat land, not sea.
    Bare-earth tiles read ~0-1 m on flat coastal plains, so `e <= 0.5` alone turns
    inland suburbs into open ocean; the coastline can't be nearer than coast_km."""
    if coast_km is None: return math.inf
    if coast_km is UNKNOWN_COAST or coast_km <= 0.3: return 0.0
    return max(0.0, (coast_km - COAST_PAD_KM) * 1000)

def viewshed(lat, lon, cf, coast_km=UNKNOWN_COAST, elev_fn=None, mpp=None, sea_fn=at_sea):
    """Terrain, metres/pixel and the ocean mask are injectable for offline tests."""
    elev_at = elev_fn or elev
    fx0, fy0 = tile_xy(lat, lon)
    e0 = elev_at(fx0, fy0)
    if e0 is None: return None
    ground = max(e0, 0.0)
    eye = ground + EYE_M
    # metres per pixel at this latitude
    if mpp is None: mpp = 40075016.686 * math.cos(math.radians(lat)) / (2 ** Z) / 256
    step = mpp; nsteps = int(MAX_KM * 1000 / step)
    use_lakes = cf == "Austria" and bool(LAKES) and elev_fn is None
    land_r = inland_m(coast_km)
    vis_rays = 0; open_rays = 0; near = None; ring = []; lo = hi = e0
    for k in range(RAYS):
        az = 2 * math.pi * k / RAYS
        dx, dy = math.sin(az), -math.cos(az)
        best = -1e9; seen = False; near_block = -1e9; drop = False
        for s in range(1, nsteps + 1):
            d = s * step
            fx = fx0 + dx * s / 256; fy = fy0 + dy * s / 256
            e = elev_at(fx, fy)
            if e is None: return None
            if 1300 <= d <= 1600: ring.append(e)
            if d <= RELIEF_R_M: lo = min(lo, e); hi = max(hi, e)
            curv = d * d / (2 * 6371000) * 0.87
            ang = (e - curv - eye) / d
            visible = ang >= best - 1e-4
            if visible and not seen:
                water = e <= 0.5 and d >= land_r and sea_fn(fx, fy)
                if not water and use_lakes:
                    tx, ty = int(fx), int(fy)
                    mask = lake_mask(tx, ty)
                    if mask is None: return None
                    lv = mask[min(255, int((fy - ty) * 256)), min(255, int((fx - tx) * 256))]
                    water = bool(lv == lv and abs(e - lv) < 2.0)  # inside the outline and at the water's level
                if water:
                    seen = True
                    if near is None or d < near * 1000: near = d / 1000
            if d <= PANO_NEAR_M: near_block = max(near_block, ang)
            elif visible and not drop and eye - e >= PANO_DROP_M: drop = True   # looking down over open ground
            if ang > best: best = ang
            if seen and d > 1500 and (drop or near_block > PANO_BLOCK): break
        vis_rays += seen
        open_rays += drop and near_block <= PANO_BLOCK
    prom = ground - float(np.median(ring)) if ring else 0.0
    return {"view_deg": round(vis_rays * 360 / RAYS), "view_near_km": round(near, 2) if near is not None else None,
            "elev_m": round(ground), "prom_m": round(prom), "pano_deg": round(open_rays * 360 / RAYS),
            "relief_m": round(hi - lo), "view_v": VIEW_V}

VIEW_WORDS = re.compile(r"sea view|ocean view|water view|views? of the|panoram|vista|seaview|oceanfront|waterfront|"
                        r"seeblick|bergblick|fernblick|海一望|海が見え|眺望|絶景|オーシャン|vue mer|vista al mar|vista mar|"
                        r"widok|tầm nhìn|วิวทะเล|sea-view|lake view|mountain view", re.I)

FLAT_PROM_M = 8          # below this the lot doesn't stand above its surroundings
FLAT_RELIEF_M = 30       # ground within 1 km varies less than this: a plain, not a hillside
FLAT_PANO_DEG = 90       # this much open downhill horizon is a view, whatever the prominence
FLAT_WATER_ELEV_M = 20   # legacy rows: standing this high while seeing valid water is a hillside
FLAT_CAP = 35            # flat, not beachfront: no real view whatever the broker says
PERK_RE = re.compile(r"sea view|ocean view|lake view|Fuji|great view|panorama|waterfront", re.I)

def invalid_water(r, v=None):
    """Legacy sea pixels on flat plains or closer than the coast need a new survey.
    Austrian lake pixels were matched to lake outlines independently of the coast.
    """
    if v is None: v = r
    near = v.get("view_near_km")
    if not v.get("view_deg") and near is None: return False
    if r.get("cf") == "Austria": return False
    coast = r.get("coast_km", UNKNOWN_COAST)
    if coast is None: return True
    if (v.get("view_v") or 0) >= VIEW_V: return False
    if coast is UNKNOWN_COAST: return True
    if coast <= 0.3: return False
    flat = v.get("elev_m") is not None and v["elev_m"] <= 2 and (v.get("prom_m") or 0) <= 5
    return (near is not None and near * 1000 < inland_m(coast)) or (flat and bool(v.get("view_deg")))

def flat_lot(r, v, water):
    """Flat, not beachfront: caps the score and mutes broker view tags. Prominence
    is ~0 on an even slope, so a hillside is told apart by local relief or, on rows
    measured before relief_m, by an open panorama or by seeing water from up high."""
    coast = r.get("coast_km")
    if not v or (coast is not None and coast <= 0.3): return False
    if r.get("cf") == "Austria" and v.get("view_near_km") is not None: return False
    if (v.get("prom_m") or 0) >= FLAT_PROM_M or (v.get("pano_deg") or 0) >= FLAT_PANO_DEG: return False
    if v.get("relief_m") is not None: return v["relief_m"] < FLAT_RELIEF_M
    return not (water > 0 and (v.get("elev_m") or 0) >= FLAT_WATER_ELEV_M)

def score(r, v, review):
    """0-100 from stored fields only (no network): the better of water view and
    terrain panorama, a bit for having both, then listing text and photo review."""
    wet = bool(v and v.get("elev_m") is not None and v["elev_m"] <= 0.5)   # pin lands in the water: arc/prominence unreliable
    if wet: v = dict(v, prom_m=0)
    water = terrain = 0.0
    if v and not invalid_water(r, v):
        deg = v.get("view_deg") or 0; nk = v.get("view_near_km")
        water = min(45, deg / 180 * 45)
        if nk is not None:
            water += 15 if nk <= 0.3 else 12 if nk <= 1 else 8 if nk <= 3 else 4
    if v:
        p = v.get("prom_m") or 0; el = v.get("elev_m") or 0
        terrain += 35 if p >= 200 else 30 if p >= 120 else 24 if p >= 60 else 16 if p >= 30 else 8 if p >= 12 else 0
        terrain += 10 if el >= 1500 else 7 if el >= 1000 else 4 if el >= 600 else 0
        pano = v.get("pano_deg")
        if pano is None: pano = min(180, max(0, p) * 1.5)        # pre-panorama rows: prominence as a proxy
        terrain += min(35, pano / 240 * 35)
    s = min(80, max(water, terrain) + 0.4 * min(water, terrain))
    flat = flat_lot(r, v, water)
    txt = " ".join([r.get("name") or "", " ".join(r.get("perks") or [])])
    if any(PERK_RE.search(p) for p in (r.get("perks") or [])):
        s += 5 if flat else 15         # a broker's 眺望 tag on a flat suburb is noise
    elif VIEW_WORDS.search(txt):
        s += 3 if flat else 10
    if r.get("v") in ("beachfront", "waterfront", "sea_view"): s += 6
    if review:
        s += 15 if review.get("thumb") == "up" else -30 if review.get("thumb") == "down" else 0
    if flat and not (review and review.get("thumb") == "up"): s = min(s, FLAT_CAP)
    if wet: s = min(s, 75)
    if r.get("loc_approx"): s = min(s, 55)          # can't trust a town-centre pin for a view claim
    return max(0, min(100, round(s)))

def withdraw_water(r):
    # The detail panel uses the presence of a score to show the water measurement.
    for key in ("view_deg", "view_near_km", "view_score"):
        r.pop(key, None)
    r["view_retry"] = True

def rescore_row(r, review=None):
    """Recompute view_score from the row's stored viewshed fields. No network."""
    if town_pin(r):                # a town-centre pin measures the town, not the property
        for key in VIEW_CARRY: r.pop(key, None)
        return None
    if invalid_water(r):
        withdraw_water(r)
        return None
    if r.get("view_deg") is None:
        r.pop("view_score", None)
        return None
    v = {k: r.get(k) for k in VIEW_FIELDS}
    if v["elev_m"] is not None and v["elev_m"] <= 0.5: r["prom_m"] = None
    r["view_score"] = score(r, v, review)
    return r["view_score"]

def write_rows(path, rows):
    """Publish only after the full JSON file has been written and closed (docs/listings.json: the shards)."""
    if shards.store_for(path) is not None:
        shards.write_json(path, rows)
        return
    formatting = {"separators": (",", ":")} if os.fspath(path).endswith("listings.json") else {"indent": 4}
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(path), delete=False)
    try:
        with tmp:
            json.dump(rows, tmp, ensure_ascii=False, **formatting)
        os.chmod(tmp.name, stat.S_IMODE(os.stat(path).st_mode))
        os.replace(tmp.name, path)
    except BaseException:
        os.unlink(tmp.name)
        raise

def candidate(r):
    if r.get("lat") is None or r.get("lon") is None or town_pin(r): return False
    if r.get("view_retry") or invalid_water(r): return True
    if MISSING and r.get("view_deg") is not None: return False
    if r.get("tp") in ("apartment", "abandoned_ski", "penthouse"): return False
    c = r.get("coast_km")
    return (c is not None and c <= 8) or r.get("cf") == "Austria" or \
           (r.get("ski_km") is not None and r["ski_km"] <= 10) or r.get("user_added")

def main(files):
    if not RESCORE:
        load_lakes()
        # Cache failed downloads only within one run, to avoid repeated requests per pin.
        with _lock:
            for key in [k for k, value in _lru.items() if value is None]:
                del _lru[key]
    reviews = {}
    rp = os.path.join(ROOT, "docs", "reviews.json")
    if os.path.exists(rp):
        with open(rp) as source: reviews = json.load(source).get("reviews", {})
    for f in files:
        d = shards.read_json(f)
        if RESCORE:    # recompute view_score from stored viewshed fields (after score() tweaks / new reviews), offline
            rows = [r for r in d if r.get("view_deg") is not None or r.get("view_score") is not None or r.get("view_near_km") is not None]
            for r in rows: rescore_row(r, reviews.get(r.get("u")))
            write_rows(f, d)
            print(f"{f}: rescored {len(rows)}", file=sys.stderr); continue
        rows = [r for r in d if candidate(r)]
        # pre-download every tile the sight lines can touch (parallel), then work tile-by-tile
        need = set()
        for r in rows:
            fx, fy = tile_xy(r["lat"], r["lon"])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1): need.add((int(fx) + dx, int(fy) + dy))
        need = [t for t in need if not os.path.exists(tile_path(*t))]
        print(f"{f}: {len(rows)} candidates · downloading {len(need)} terrain tiles", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=12) as ex:
            for i, _ in enumerate(ex.map(download, need), 1):
                if i % 500 == 0: print(f"  tiles {i}/{len(need)}", file=sys.stderr)
        rows.sort(key=lambda r: tuple(int(c) for c in tile_xy(r["lat"], r["lon"])))
        measured = []
        for r in rows:
            v = viewshed(r["lat"], r["lon"], r.get("cf"), r.get("coast_km", UNKNOWN_COAST))
            if v is None:
                if invalid_water(r):
                    withdraw_water(r)
                elif r.get("view_deg") is not None:
                    r["view_retry"] = True
                continue
            r.update(v)
            r.pop("view_retry", None)
            r["view_score"] = score(r, v, reviews.get(r.get("u")))
            measured.append(r)
            if len(measured) % 1000 == 0: print(f"  viewshed {len(measured)}/{len(rows)}", file=sys.stderr)
        write_rows(f, d)
        top = sorted(measured, key=lambda r: -r["view_score"])[:8]
        print(f"{f}: view_score set on {len(measured)}/{len(rows)} rows; top:", file=sys.stderr)
        for r in top:
            print(f"   {r.get('view_score'):3} {r.get('code','')} {r.get('cf')}/{r.get('rg')} "
                  f"{r.get('view_deg')}° water · near {r.get('view_near_km')} km · +{r.get('prom_m')} m · "
                  f"{r.get('pano_deg')}° panorama", file=sys.stderr)

RESCORE = "--rescore" in sys.argv
MISSING = "--missing" in sys.argv    # new rows and pending retries
if __name__ == "__main__":
    sys.argv = [a for a in sys.argv if a not in ("--rescore", "--missing")]
    main(sys.argv[1:] or [os.path.join(ROOT, "docs", "saved_plots.json"), os.path.join(ROOT, "docs", "listings.json")])
