"""Shared SnowRecon helpers. Coordinates are lon, lat except tile_xy and hav_km.

Keep imports light for snapshot and map scripts. DEM loading is lazy because
snowrecon_dem also uses the aerial frame bounds.
"""
from functools import lru_cache
import hashlib
from http.client import IncompleteRead
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
import urllib.parse
import urllib.request


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y


def hav_km(a, b):
    """Great-circle km between two (latitude, longitude) pairs."""
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = math.radians(b[0] - a[0]), math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, h)))


def transformer(source, target):
    from pyproj import Transformer
    return Transformer.from_crs(source, target, always_xy=True).transform


def local_crs(geom):
    """WGS84 UTM EPSG code selected once for a group of nearby geometries."""
    c = geom.centroid
    zone = min(60, int((c.x + 180) // 6) + 1)
    return (32600 if c.y >= 0 else 32700) + zone


def to_metres(geom, crs, source=4326):
    """Project one geometry or a PAD-US array with Shapely 2.0 or later."""
    import numpy as np
    from shapely import transform
    project = transformer(source, crs)

    def coordinates(xy):
        # pyproj 3.6 treats length-one arrays as scalars on NumPy 2.
        if len(xy) == 1:
            return np.array([project(*xy[0])])
        return np.column_stack(project(*xy.T))

    return transform(geom, coordinates)


def from_metres(geom, crs):
    return to_metres(geom, 4326, source=crs)


def japan_equal_area(lot):
    """Retain JGD2011 and the permit screen's equal-area projection."""
    c = lot.centroid
    return transformer(6668, f"+proj=laea +lat_0={c.y} +lon_0={c.x} +ellps=GRS80")


def local_offsets(geom, lat0, lon0):
    """Legacy road and forest measurements relative to a fixed origin."""
    from shapely.ops import transform
    cos = math.cos(math.radians(lat0))
    return transform(
        lambda x, y, z=None: ((x - lon0) * 111320.0 * cos, (y - lat0) * 110540.0),
        geom,
    )


def _dem():
    if __package__:
        from . import snowrecon_dem
    else:
        import snowrecon_dem
    return snowrecon_dem


def read_tile(path, japan):
    import numpy as np
    from PIL import Image
    dem = _dem()
    with Image.open(path) as image:
        return (dem.decode_gsi if japan else dem.decode_terrarium)(np.asarray(image.convert("RGB")))


@lru_cache(maxsize=256)
def dem_tile(tx, ty, z=13, *, japan=True, layer="dem_png"):
    dem = _dem()
    url = (dem.GSI if japan else dem.TERRARIUM).format(layer=layer, z=z, x=tx, y=ty)
    arr = dem.png_array(url)
    if arr is None:
        return None
    return (dem.decode_gsi if japan else dem.decode_terrarium)(arr)


def elev_at(lon, lat, zoom=None, *, used=None, loader=None):
    """Metres or None. Explicit coarse zooms retain their native resolution."""
    japan = lon >= 0  # SnowRecon covers Japan and the western US.
    z = _dem().Z if zoom is None else zoom
    levels = (z, z - 1) if z == 15 else (z,)
    for level in levels:
        x, y = tile_xy(lat, lon, level)
        tx, ty = math.floor(x), math.floor(y)
        layer = "dem5a_png" if level == 15 else "dem_png"
        tile = (loader(level, tx, ty) if loader else
                dem_tile(tx, ty, level, japan=japan, layer=layer))
        if tile is None:
            continue
        value = float(tile[int(y * 256) % 256, int(x * 256) % 256])
        if math.isfinite(value):
            if used is not None:
                used.add(("DEM5A" if level == 15 else "DEM10B") if japan else "Terrarium")
            return value
    return None


def sample_line(line, step_m, sample=elev_at):
    """Elevations including both endpoints. Keep voids to preserve spacing."""
    if step_m <= 0:
        raise ValueError("step_m must be positive")
    crs = local_crs(line)
    metric = to_metres(line, crs)
    inverse = transformer(crs, 4326)
    values = []
    for i in range(math.ceil(metric.length / step_m) + 1):
        point = metric.interpolate(min(i * step_m, metric.length))
        values.append(sample(*inverse(point.x, point.y)))
    return values


def sample_polygon(geom, step_m, lat=None, sample=elev_at):
    """Interior grid with the original forest spacing and small-lot fallback."""
    from shapely.geometry import Point
    from shapely.prepared import prep
    if step_m <= 0:
        raise ValueError("step_m must be positive")
    if lat is None:
        lat = geom.centroid.y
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
                v = sample(x, y)
                if v is not None:
                    vals.append(v)
            x += dx
        y += dy
    if not vals:
        c = geom.representative_point()
        v = sample(c.x, c.y)
        if v is not None:
            vals.append(v)
    return vals


UA = "land-app snowrecon context"
OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def osm_object(kind, ref):
    """Pinned resort objects require the OSM API full member tree."""
    suffix = "" if kind == "node" else "/full"
    return _dem().fetch(f"https://api.openstreetmap.org/api/0.6/{kind}/{ref}{suffix}.json")


def _validate_mirror(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path != "/api/interpreter":
        raise ValueError("invalid Overpass mirror")


def post(url, data, timeout=90):
    _validate_mirror(url)
    body = urllib.parse.urlencode({"data": data}).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except (IncompleteRead, ConnectionResetError):
            if attempt == 2:
                raise
            time.sleep(1.5 * 2**attempt)


def overpass(query, timeout=90, *, cache=Path("/tmp/sr-context/overpass"),
             max_age=7 * 86400):
    """Cache by exact query for max_age seconds. None pins even legacy snapshots."""
    path = Path(cache) / (hashlib.sha256(query.encode()).hexdigest() + ".json")
    if path.exists():
        cached = json.loads(path.read_bytes())
        fetched = cached.pop("_fetched_at", None)
        if max_age is None or (fetched is not None and 0 <= time.time() - fetched < max_age):
            return cached
    last = ValueError("no Overpass mirrors configured")
    for endpoint in OVERPASS:
        _validate_mirror(endpoint)
        for attempt in range(3):
            try:
                result = post(endpoint, query, timeout=timeout)
                if (not isinstance(result, dict) or result.get("remark")
                        or not isinstance(result.get("elements"), list)):
                    raise ValueError("incomplete Overpass response")
            except (IncompleteRead, ConnectionResetError) as exc:
                last = exc
                break  # post exhausted its retries on this mirror.
            except (OSError, ValueError) as exc:
                last = exc
                if attempt < 2:
                    time.sleep(1.5)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(json.dumps(dict(result, _fetched_at=time.time())).encode())
            Path(tmp.name).replace(path)
            return result
    raise last
