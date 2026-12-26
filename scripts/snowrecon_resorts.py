"""Display-only OSM resort distances and terrain-only GSI sight lines."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from tempfile import NamedTemporaryFile
from threading import Lock
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError

import numpy as np
from PIL import Image
from pyproj import Geod
from shapely import contains_xy, prepare
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, polygonize, unary_union

from snowrecon_context import drive
from snowrecon_dem import GSI, decode_gsi, fetch, tile_xy
from snowrecon_forest import A13_DIR, ROOT, to_m
from snowrecon_inputs import stamped
from snowrecon_japan import japan_lots

ROUTER = Lock()
CACHE = Path(A13_DIR) / "resorts"
ANCHORS = {"niseko": ("relation", 14756845), "furano": ("way", 598421263),
           "rusutsu": ("way", 1081650975), "yotei": ("node", 204683948)}
GEOD = Geod(ellps="WGS84")


def anchor(elements, kind, ref):
    by_id = {(e["type"], e["id"]): e for e in elements}
    obj = by_id.get((kind, ref), {})
    key, value = ("natural", "volcano") if kind == "node" else ("landuse", "winter_sports")
    if obj.get("tags", {}).get(key) != value:
        raise SystemExit(f"missing or changed OSM {kind}/{ref}")
    if kind == "node":
        return Point(obj["lon"], obj["lat"])
    members = obj["members"] if kind == "relation" else [{"role": "outer", "ref": ref}]
    lines = {"outer": [], "inner": []}
    for member in members:
        way = by_id["way", member["ref"]]
        nodes = [by_id["node", n] for n in way["nodes"]]
        lines[member["role"]].append(LineString([(n["lon"], n["lat"]) for n in nodes]))
    outer, inner = (unary_union(list(polygonize(parts))) for parts in lines.values())
    result = outer.difference(inner)
    if result.is_empty or not result.is_valid:
        raise SystemExit(f"invalid resort {ref}")
    return result


def kiroro(matches):
    """Only the unique, pinned winter_sports way from the Hokkaido extract."""
    return ("way", 1081650641) if set(matches) == {("way", 1081650641)} else None


def anchors(extra=None):
    out, sources = {}, {}
    for name, (kind, ref) in {**ANCHORS, **(extra or {})}.items():
        path = CACHE / f"{ref}.json"
        if not path.exists():
            suffix = "" if kind == "node" else "/full"
            path.write_bytes(fetch(f"https://api.openstreetmap.org/api/0.6/{kind}/{ref}{suffix}.json"))
        out[name] = anchor(json.loads(path.read_bytes())["elements"], kind, ref)
        sources[name] = dict(type=kind, id=ref, date=datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc).date().isoformat())
    return out, sources


@lru_cache(maxsize=256)
def tile(z, x, y):
    layer = "dem5a_png" if z == 15 else "dem_png"
    path = CACHE / f"{z}-{x}-{y}.png"
    if not path.exists():
        try:
            raw = fetch(GSI.format(layer=layer, z=z, x=x, y=y))
            with NamedTemporaryFile(dir=CACHE, delete=False) as temp:
                temp.write(raw)
            Path(temp.name).replace(path)
        except HTTPError as exc:
            if exc.code != 404:
                return None
            path.touch()
        except OSError:
            return None
    if not path.stat().st_size:
        return None
    with Image.open(path) as image:
        return decode_gsi(np.asarray(image.convert("RGB")))


def elevation(lon, lat, used):
    for z, name in ((15, "DEM5A"), (14, "DEM10B")):
        x, y = tile_xy(lat, lon, z)
        arr = tile(z, int(x), int(y))
        if arr is not None:
            v = arr[int(y*256)%256, int(x*256)%256]
            if np.isfinite(v):
                used.add(name)
                return float(v)
    return None


def highest(poly, used):
    prepare(poly)
    west, south, east, north = poly.bounds
    x0, y0 = tile_xy(north, west, 15)
    x1, y1 = tile_xy(south, east, 15)
    best = None
    for x in range(int(x0), int(x1)+1):
        for y in range(int(y0), int(y1)+1):
            t = (np.arange(256)+0.5)/256
            lon = (x+t)*360/32768-180
            lat = np.degrees(np.arctan(np.sinh(np.pi*(1-2*(y+t)/32768))))
            i, j = np.where(contains_xy(poly, lon[None, :], lat[:, None]))
            if not len(i):
                continue
            fine = tile(15, x, y)
            values = fine[i,j] if fine is not None else np.full(len(i), np.nan)
            missing = ~np.isfinite(values)
            if not missing.all():
                used.add("DEM5A")
            if missing.any():
                coarse = tile(14, x//2, y//2)
                if coarse is None:
                    return None
                values[missing] = coarse[(y%2)*128+i[missing]//2, (x%2)*128+j[missing]//2]
                if not np.isfinite(values).all():
                    return None
                used.add("DEM10B")
            k = values.argmax()
            if best is None or values[k] > best[2]:
                px, py = lon[j[k]], lat[i[k]]
                if missing[k]:
                    # A fallback cell spans 2x2 fine pixels. Use its native centre
                    # when inside the parcel, even at a mixed-resolution seam.
                    cx = (x+(j[k]//2+.5)/128)*360/32768-180
                    cy = np.degrees(np.arctan(np.sinh(np.pi*(1-2*(y+(i[k]//2+.5)/128)/32768))))
                    if contains_xy(poly, cx, cy):
                        px, py = cx, cy
                best = (float(px), float(py), float(values[k]))
    return best


def clearance(observer, target, sample):
    az, _, distance = GEOD.inv(*observer[:2], *target[:2])
    start = observer[2] + 1.7
    minimum = math.inf
    for d in range(30, math.ceil(distance), 30):
        lon, lat, _ = GEOD.fwd(*observer[:2], az, d)
        ground = sample(lon, lat)
        if ground is None:
            return None
        curve = (1-0.13)*d*(distance-d)/(2*6371000)
        minimum = min(minimum, start+(target[2]-start)*d/distance-ground-curve)
    return minimum if math.isfinite(minimum) else None


def measure(lot, resorts, peaks):
    c = lot.centroid
    edges = {k: to_m(v.boundary, c.y, c.x) for k, v in resorts.items() if k != "yotei"}
    origin = Point(0, 0)
    name = min(edges, key=lambda k: edges[k].distance(origin))
    km = edges[name].distance(origin)/1000
    dest = nearest_points(c, resorts[name].boundary)[1]
    route = CACHE / f"drive-{c.x}-{c.y}-{name}.json"
    if not route.exists():
        with ROUTER:
            result = drive(dict(lon=c.x, lat=c.y), dict(ski_lon=dest.x, ski_lat=dest.y))
            route.write_text(json.dumps(result))
            time.sleep(1)
    used = set()
    observer = highest(lot, used)
    targets = [name]
    summit = resorts["yotei"]
    if GEOD.inv(c.x, c.y, summit.x, summit.y)[2] <= 40000:
        targets.append("yotei")
    margins = {}
    for key in targets:
        target, layers = peaks[key]
        used.update(layers)
        margins[key] = clearance(observer, target, lambda x,y: elevation(x,y,used)) if observer and target else None
    views = [k for k,v in margins.items() if v is not None and v > 0]
    return dict(resort=name, resort_km=round(km, 4),
                resort_drive_km=json.loads(route.read_text()).get("ski_drive_km"),
                view_targets=views or (None if None in margins.values() else []),
                view_clear_m={k: round(v, 4) if v is not None else None for k,v in margins.items()},
                dem=sorted(used) or None)


def yotei_peak(node, used):
    # The volcano node lies in the crater. Search the rim without moving
    # the OSM anchor used for the 40 km eligibility check.
    search = Polygon([GEOD.fwd(node.x, node.y, azimuth, 1000)[:2]
                      for azimuth in range(360)])
    return highest(search, used)


def main():
    CACHE.mkdir(exist_ok=True, parents=True)
    resorts, sources = anchors()
    peaks = {}
    for name, geom in resorts.items():
        used = set()
        if name == "yotei":
            peak = yotei_peak(geom, used)
        else:
            peak = highest(geom, used)
        peaks[name] = peak, used
        print(name, peak, used, flush=True)
    out = {"_sources": sources}
    def compute(item):
        pid, (lot, iwate) = item
        return pid, None if iwate else measure(lot, resorts, peaks)
    with ThreadPoolExecutor(6) as pool:
        for pid, result in pool.map(compute, japan_lots().items()):
            out[pid] = result
            print(pid, result, flush=True)
    (Path(ROOT)/"data/snowrecon_resorts.json").write_text(json.dumps(stamped("data/snowrecon_resorts.json", out), indent=1)+"\n")


if __name__ == "__main__":
    main()
