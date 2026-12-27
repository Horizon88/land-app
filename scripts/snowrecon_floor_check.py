"""Read-only regional lift-base audit. Raw OpenStreetMap and DEM downloads stay local."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import statistics

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import nearest_points, unary_union

import snowrecon_context as context
import snowrecon_dem as dem
import snowrecon_snowline as snow

CACHE = Path(context.CACHE) / "floor"
JAPAN = snow.MESH_REGIONS | {"Iwate"}
LIFTS = ("chair_lift", "gondola", "drag_lift", "t-bar", "platter", "mixed_lift")


def radius(name):
    return 30 if name in JAPAN else 60


def query(name, points):
    lat, lon = zip(*points)
    pad = (radius(name) + 6) / 110
    dx = pad / math.cos(math.radians(max(lat) + pad))
    box = f"({min(lat)-pad:.5f},{min(lon)-dx:.5f},{max(lat)+pad:.5f},{max(lon)+dx:.5f})"
    q = (f'[out:json][timeout:90];(wr["landuse"="winter_sports"]{box};'
         f'way["aerialway"~"^({"|".join(LIFTS)})$"]{box};);out geom;')
    path = CACHE / (hashlib.sha256(q.encode()).hexdigest() + ".json")
    if not path.exists():
        CACHE.mkdir(exist_ok=True, parents=True)
        data = context.overpass(q, 110)
        if "remark" in data:
            raise ValueError(data["remark"])
        path.write_text(json.dumps(data))
    return json.loads(path.read_text())


def regions():
    groups = defaultdict(list)
    for row in snow.plots().values():
        if row["region"]:
            groups[row["region"]].append(row["point"])
    return groups


def active(tags):
    return not context.closed(tags) and not any(
        tags.get(key) == "yes" or any(k.startswith(key + ":") for k in tags)
        for key in ("construction", "proposed", "removed", "demolished", "razed"))


def geometry(el):
    return [(v["lon"], v["lat"]) for v in el["geometry"]]


def polygon(el):
    if el["type"] == "way":
        coords = geometry(el)
        return Polygon(coords).buffer(0) if coords[0] == coords[-1] else Polygon()
    if el["tags"].get("type") != "multipolygon":
        return Polygon()  # site relations aggregate individual resorts
    from shapely.ops import polygonize
    from shapely.geometry import LineString

    def rings(role):
        return unary_union(list(polygonize([LineString(geometry(m)) for m in el["members"]
                                            if m["type"] == "way" and m["role"] == role])))
    return rings("outer").difference(rings("inner"))


def in_range(poly, points, km):
    # Project locally so longitude and latitude have comparable distance scales.
    from shapely.affinity import scale
    factor = math.cos(math.radians(poly.centroid.y))
    flat = scale(poly, xfact=factor, origin=(0, 0))
    for lat, lon in points:
        pt = Point(lon * factor, lat)
        if flat.distance(pt) > km / 100:
            continue
        near = nearest_points(flat, pt)[0]
        if snow.distance((lat, lon), (near.y, near.x / factor)) <= km:
            return True
    return False


def candidates(elements, points, km):
    lifts = [e for e in elements if e["type"] == "way" and
             e["tags"].get("aerialway") in LIFTS and active(e["tags"])]
    matches = []
    membership = defaultdict(set)
    for el in elements:
        if el["tags"].get("landuse") != "winter_sports" or not active(el["tags"]):
            continue
        poly = polygon(el)
        if poly.is_empty or not in_range(poly, points, km):
            continue
        ways = []
        for w in lifts:
            inside = {i for i, p in enumerate(endpoints(w)) if poly.covers(Point(p))}
            if inside:
                ways.append((w, inside))
                membership[w["id"]].update(inside)
        matches.append((el, ways))
    for el, ways in matches:
        # A transfer spanning two polygons must not import a neighbour's valley station.
        local = [w for w, inside in ways if inside == membership[w["id"]]]
        if local:
            yield el, local


def tile(point, jp):
    lon, lat = point
    z = 14 if jp else 15
    x, y = dem.tile_xy(lat, lon, z)
    url = (dem.GSI if jp else dem.TERRARIUM).format(layer="dem_png", z=z, x=int(x), y=int(y))
    return url, int(y*256) % 256, int(x*256) % 256


def download(url):
    path = CACHE / "-".join(url.split("/")[-4:])
    if not path.exists():
        path.write_bytes(dem.fetch(url))
    return path


def collect():
    snapshots = {}
    tiles = set()
    for name, points in regions().items():
        data = query(name, points)
        areas = list(candidates(data["elements"], points, radius(name)))
        snapshots[name] = data["osm3s"]["timestamp_osm_base"], areas
        print(name, len(areas), flush=True)
        for _, ways in areas:
            for w in ways:
                for p in endpoints(w):
                    tiles.add(tile(p, name in JAPAN)[0])
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(download, sorted(tiles)))
    return snapshots


def endpoints(way):
    coords = geometry(way)
    return coords[0], coords[-1]


def elevation(point, jp):
    from PIL import Image
    url, row, col = tile(point, jp)
    with Image.open(download(url)) as img:
        pixel = np.asarray(img.convert("RGB"))[row:row+1, col:col+1]
    decode = dem.decode_gsi if jp else dem.decode_terrarium
    value = float(decode(pixel)[0, 0])
    if not math.isfinite(value):
        raise ValueError(f"Missing station elevation in {url}")
    return round(value, 8)


def extremes(ways, sample):
    # Direction is unreliable. A resort's highest lift may be above a feeder.
    lifts = [sorted((sample(p), w["id"], p) for p in endpoints(w)) for w in ways]
    return min(pair[0] for pair in lifts), max(pair[1] for pair in lifts)


def station_reference(point, height, stations, locations):
    nearby = [(snow.distance(point[::-1], locations[s["id"]]), s["id"], s)
              for s in stations if s["elev_m"] <= height and s.get("snow_days") is not None]
    if not nearby:
        return None
    km, key, station = min(nearby)
    return dict(id=key, km=round(km, 2), elev_m=station["elev_m"], snow_days=station["snow_days"])


def assess(height, cm, fit):
    if "mesh_src" in fit:
        return snow.verdict(cm, fit["mesh_cm_star"], fit["mesh_se_cm"])
    return snow.verdict(height, fit.get("floor_m"), fit.get("se_m"))


def area_record(el, ways, jp, fit, locations):
    ref = f'{el["type"]}/{el["id"]}'
    row = dict(name=context.ski_name(el["tags"]) or ref, osm=ref, lifts=len(ways))
    base, top = extremes(ways, lambda p: elevation(p, jp))
    for prefix, (height, lift, point) in zip(("base", "top"), (base, top)):
        row[prefix + "_lift"] = lift
        row[prefix + "_m"] = height
        if jp:
            row[prefix + "_cell"] = snow.mesh_code(*point[::-1])
    if not jp and fit.get("floor_m") is None:
        row["snotel"] = station_reference(base[2], base[0], fit["stations"], locations)
    return row


def operator_floor(heights):
    if not heights:
        return None, None
    values = sorted(heights)
    draws = np.random.default_rng(5253).choice(values, size=(10000, len(values)))
    return float(np.percentile(values, 25)), float(np.std(np.percentile(draws, 25, axis=1), ddof=1))


def summary(areas, plots, reference_only):
    heights = [a["base_m"] for a in areas]
    passing = [a["base_m"] for a in areas if a["base_verdict"] == "pass"]
    floor, se = operator_floor(heights)
    counts = {v: sum(a["base_verdict"] == v for a in areas) for v in ("pass", "marginal", "fail")}
    pairs = [(old, snow.verdict(height, floor, se)) for old, height in plots
             if old is not None and height is not None and floor is not None and not reference_only]
    return dict(count=len(areas), reference_only=reference_only, **counts,
                median_base_m=statistics.median(heights) if heights else None,
                lowest_pass_m=min(passing, default=None),
                floor_suspect=bool(areas) and counts["fail"] * 2 >= len(areas),
                operator_floor_m=floor, operator_se_m=se, compared=len(pairs),
                flips=sum(old != new for old, new in pairs))


def iwate_mesh(stations, target):
    """Independent #95 sensitivity check. Iwate's published fit uses metres."""
    sites = json.loads(snow.fetch("amedas", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"))
    cells = {}
    for station in stations:
        key = station["id"]
        site = sites[key]
        cells[key] = snow.mesh_code(*(site[k][0] + site[k][1]/60 for k in ("lat", "lon")))
    values = snow.load_mesh(set(cells.values()), snow.mesh()["sha256"])
    rows = [dict(s, mesh_code=cells[s["id"]], mesh_max_cm=values.get(cells[s["id"]])) for s in stations]
    return snow.fit_mesh(rows, target)


def build():
    evidence = json.loads((snow.ROOT / "data/snowrecon_snowline.json").read_bytes())
    plots = snow.plots()
    locations = {s["stationTriplet"]: (s["latitude"], s["longitude"]) for s in snow.snotel_sites()}
    results = {}
    codes = set()
    for name, (timestamp, areas) in collect().items():
        fit = evidence["regions"][name]
        rows = [area_record(el, ways, name in JAPAN, fit, locations) for el, ways in areas]
        results[name] = dict(osm_as_of=timestamp, radius_km=radius(name), areas=rows)
        if name in JAPAN:
            codes.update(a[key] for a in rows for key in ("base_cell", "top_cell"))
    depths = snow.load_mesh(codes, snow.mesh()["sha256"])
    for name, result in results.items():
        fit = evidence["regions"][name]
        mesh = "mesh_src" in fit
        reference = not mesh and fit.get("floor_m") is None
        result.update(basis="mesh_cm" if mesh else "reference" if reference else "elevation_m",
                      threshold=fit.get("mesh_cm_star" if mesh else "floor_m"),
                      se=fit.get("mesh_se_cm" if mesh else "se_m"))
        for a in result["areas"]:
            for end in ("base", "top"):
                cm = depths.get(a.get(end + "_cell"))
                if name in JAPAN:
                    a[end + "_mesh_cm"] = cm
                a[end + "_verdict"] = assess(a[end + "_m"], cm, fit)
        if name == "Iwate":
            diagnostic = iwate_mesh(fit["stations"], evidence["calibration"]["D_star"])
            for a in result["areas"]:
                for end in ("base", "top"):
                    a[end + "_mesh_verdict"] = assess(None, a[end + "_mesh_cm"], diagnostic)
            counts = {v: sum(a["base_mesh_verdict"] == v for a in result["areas"])
                      for v in ("pass", "marginal", "fail")}
            result["experimental_mesh"] = dict(diagnostic, **counts)
        current = [(row["verdict"], row.get("route_m", plots[pid]["base"]))
                   for pid, row in evidence["plots"].items() if row["region"] == name]
        result.update(summary(result["areas"], current, reference))
    return dict(calibration=evidence["calibration"], regions=results)


if __name__ == "__main__":
    from snowrecon_inputs import stamped
    audit = build()
    fields = ("count", "pass", "fail", "floor_suspect", "lowest_pass_m", "radius_km", "reference_only")
    compact = {"regions": {name: {k: r[k] for k in fields} for name, r in audit["regions"].items()}}
    for folder, data in (("data", audit), ("docs", compact)):
        path = folder + "/snowrecon_floor_check.json"
        (snow.ROOT / path).write_text(json.dumps(stamped(path, data), indent=2, ensure_ascii=False,
                                                 allow_nan=False) + "\n")
