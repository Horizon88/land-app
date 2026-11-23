"""Shared terrain helpers: AWS terrarium elevation at any zoom, and slope / aspect stats over a parcel polygon.

  elev(lat, lon, z)            metres above sea level (None off the map)
  parcel_stats(poly, z=13)     poly is a shapely (Multi)Polygon in lon/lat. Returns vertical drop, share of
                               the parcel at 20-40 degrees (the skiable band), share of that steep ground that
                               faces north (NW-NE, holds snow), mean slope, top / bottom elevation and the
                               sample spacing used.
  relief(lat, lon, km)         highest minus lowest ground within km (z11), i.e. the mountain around the parcel
"""
import math, os, subprocess, threading
from collections import OrderedDict
import numpy as np
from PIL import Image

CACHE = os.environ.get("DEM_CACHE", "/tmp/dem_cache")
os.makedirs(CACHE, exist_ok=True)
_lru = OrderedDict(); _lock = threading.Lock()

def _xy(lat, lon, z):
    n = 2 ** z; la = math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * n

def _tile(z, x, y):
    k = (z, x, y)
    with _lock:
        if k in _lru: _lru.move_to_end(k); return _lru[k]
    p = os.path.join(CACHE, f"{z}_{x}_{y}.png")
    if not (os.path.exists(p) and os.path.getsize(p) > 100):
        subprocess.run(["curl", "-s", "-m", "40", "-o", p, f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"])
    try:
        a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
        e = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
    except Exception:
        e = None
    with _lock:
        _lru[k] = e
        if len(_lru) > 600: _lru.popitem(last=False)
    return e

def elev(lat, lon, z=13):
    fx, fy = _xy(lat, lon, z); x, y = int(fx), int(fy)
    t = _tile(z, x, y)
    if t is None: return None
    return float(t[min(255, int((fy - y) * 256)), min(255, int((fx - x) * 256))])

def parcel_stats(poly, z=13, max_pts=2500):
    from shapely.geometry import Point
    from shapely.prepared import prep
    c = poly.centroid; lat0 = c.y
    mx, my = 111320 * math.cos(math.radians(lat0)), 110570          # metres per degree
    area = poly.area * mx * my
    step = max(12.0, math.sqrt(area / max_pts))
    x0, y0, x1, y1 = poly.bounds
    nx, ny = int((x1 - x0) * mx / step) + 1, int((y1 - y0) * my / step) + 1
    pp = prep(poly); grid = {}
    for i in range(nx + 1):
        for j in range(ny + 1):
            lo, la = x0 + i * step / mx, y0 + j * step / my
            if not pp.contains(Point(lo, la)): continue
            e = elev(la, lo, z)
            if e is not None and e > -500: grid[(i, j)] = e
    if len(grid) < 4:                                 # tiny parcel: fall back to the centre
        e = elev(c.y, c.x, z)
        return {"vert": 0, "ski": 0, "north": 0, "slope": 0, "top": e, "bottom": e, "step_m": round(step), "n": len(grid)}
    steep = north = total = 0; slopes = []
    for (i, j), e in grid.items():
        ex, ey = grid.get((i + 1, j)), grid.get((i, j + 1))
        if ex is None or ey is None: continue
        gx, gy = (ex - e) / step, (ey - e) / step     # rise to the east, rise to the north
        deg = math.degrees(math.atan(math.hypot(gx, gy))); slopes.append(deg); total += 1
        if 20 <= deg <= 40:
            steep += 1
            aspect = (math.degrees(math.atan2(-gx, -gy)) + 360) % 360     # direction the slope faces
            if aspect >= 315 or aspect <= 45: north += 1
    es = list(grid.values())
    return {"vert": round(max(es) - min(es)), "ski": round(steep / total, 2) if total else 0,
            "north": round(north / steep, 2) if steep else 0, "slope": round(sum(slopes) / len(slopes), 1) if slopes else 0,
            "top": round(max(es)), "bottom": round(min(es)), "step_m": round(step), "n": len(grid)}

def relief(lat, lon, km=3.0, z=11):
    es = []
    for i in range(-10, 11):
        for j in range(-10, 11):
            if i * i + j * j > 100: continue
            la = lat + j * km / 10 / 110.57; lo = lon + i * km / 10 / (111.32 * math.cos(math.radians(lat)))
            e = elev(la, lo, z)
            if e is not None: es.append(e)
    return round(max(es) - min(es)) if es else 0
