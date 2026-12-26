"""SnowRecon terrain discovery. Never retain AMX attributes."""

import argparse
import hashlib
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import ndimage as nd
from pyproj import Transformer
import shapely as sh
from shapely.ops import transform
from shapely.affinity import scale

import snowrecon_japan as japan
import snowrecon_resorts as resorts
import snowrecon_routes as routes
import snowrecon_screen as screen
import snowrecon_snowline as climate
import snowrecon_terrain as terrain
import snowrecon_honshu as honshu
from snowrecon_inputs import stamped

REGIONS = {
    "resort_belt": dict(
        prefix="RB",
        radius=25000,
        anchors=("niseko", "rusutsu", "furano", "kiroro"),
        exclude=("渡島", "檜山", "岩内町"),
    )
}
PRODUCT = "data/snowrecon_resort_belt.json"


def resolve():
    import osmium

    path = routes.CACHE / "osm/hokkaido.osm.pbf"
    matches = [
        ({"w": "way", "r": "relation", "n": "node"}[o.type_str()], o.id)
        for o in osmium.FileProcessor(path).with_filter(
            osmium.filter.TagFilter(("landuse", "winter_sports"))
        )
        if any("キロロ" in t.v or "kiroro" in t.v.lower() for t in o.tags if t.k.startswith("name"))
    ]
    ref = resorts.kiroro(matches)
    return resorts.anchors({"kiroro": ref} if ref else {})[0]


def zone(g, radius):
    crs = f"+proj=aeqd +lat_0={g.centroid.y} +lon_0={g.centroid.x} +ellps=GRS80"
    project = Transformer.from_crs(6668, crs, always_xy=True).transform
    inverse = Transformer.from_crs(crs, 6668, always_xy=True).transform
    return transform(inverse, transform(project, g).buffer(radius, quad_segs=128))


def search_area(config, anchors, features):
    belt = sh.union_all([zone(anchors[k], config["radius"]) for k in config["anchors"] if k in anchors])
    parts = {}
    excluded = set()
    for f in features:
        p = f["properties"]
        key = ((p["N03_002"] or "").removesuffix("振興局").removesuffix("総合"), p["N03_004"])
        g = sh.geometry.shape(f["geometry"])
        if not belt.intersects(g):
            continue
        if not all(key) or key in japan.LISTED or set(key).intersection(config["exclude"]):
            excluded.add(key[1])
            continue
        parts.setdefault(key[1], []).append(sh.make_valid(g).intersection(belt))
    return {name: sh.union_all(gs) for name, gs in sorted(parts.items())}, sorted(excluded)


def boundaries():
    if hashlib.sha256(japan.N03.read_bytes()).hexdigest() != japan.TABLE["n03"]["sha256"]:
        raise ValueError("N03 checksum")
    with zipfile.ZipFile(japan.N03) as archive:
        return json.loads(archive.read("N03-20260101_01.geojson"))["features"]


def mosaic(url, left, top, right, bottom, decode):
    # Use the bounded resort cache instead of holding the entire belt in RAM.
    z = int(url(left, top).split("/")[-3])
    grid = np.full(((bottom - top + 1) * 256, (right - left + 1) * 256), np.nan, dtype=np.float32)

    def load(key):
        x, y = key
        tile = resorts.tile(z, x, y)
        if tile is None and not (resorts.CACHE / f"{z}-{x}-{y}.png").exists():
            raise ValueError(f"GSI download failed {key}")
        if tile is not None:
            i, j = (y - top) * 256, (x - left) * 256
            grid[i : i + 256, j : j + 256] = tile

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(load, ((x, y) for x in range(left, right + 1) for y in range(top, bottom + 1))))
    return grid


def runs(z, mask):
    # Steepest descent, same D8 stopping rule as the terrain diagnostic.
    y, x = np.nonzero(mask)
    p = np.pad(z, 1, constant_values=np.nan)
    target = np.full(len(y), -1, np.int32)
    idx = np.full(p.shape, -1, np.int32)
    idx[y + 1, x + 1] = np.arange(len(y))
    best = np.zeros(len(y), "f")
    h = z[y, x]
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dy or dx):
                continue
            drop = (h - p[y + 1 + dy, x + 1 + dx]) / np.hypot(dx, dy)
            use = drop > best
            best[use] = drop[use]
            target[use] = idx[y[use] + 1 + dy, x[use] + 1 + dx]
    base = np.arange(len(y), dtype=np.int32)
    base[target >= 0] = target[target >= 0]
    while True:
        b = base[base]
        if np.array_equal(b, base):
            break
        base = b
    return y, x, h, target, base


def find_pods(z, inside, m, inv):
    dy, dx = np.gradient(z, m)
    angle = np.degrees(np.arctan(np.hypot(dx, dy)))
    del dx, dy
    labels, n = nd.label(inside & (angle >= 15) & (angle < 25))
    valid = np.zeros(n + 1, bool)
    for i, sl in enumerate(nd.find_objects(labels), 1):
        if sum(s.stop - s.start for s in sl) * m < 150:
            continue
        if np.ptp(z[sl][labels[sl] == i]) >= 150:
            valid[i] = True
    gentle = valid[labels]
    mask = inside & (angle >= 15) & (angle <= 35)
    pods, n = nd.label(mask)
    good = np.zeros(n + 1, bool)
    good[pods[gentle]] = True
    del labels, angle, gentle
    y, x, h, target, base = runs(z, good[pods])
    # Pointer doubling finds the end of each strictly descending chain.
    drops = h - h[base]
    seen = set()
    for j in np.argsort(-drops, kind="stable"):
        if drops[j] < 150:
            break
        pod = pods[y[j], x[j]]
        if pod in seen:
            continue
        seen.add(pod)
        path = []
        i = j
        while i >= 0:
            path.append([x[i] + 0.5, y[i] + 0.5])
            i = target[i]
        yield dict(
            run=inv(np.array(path)).tolist(),
            drop=round(float(drops[j]), 2),
            base_m=round(float(h[base[j]]), 2),
            top_m=round(float(h[j]), 2),
        )


def discover(areas):
    rows = []
    for name, g in areas.items():
        z, inside, m, _, _, inv, _ = terrain.elevation_grid(g, stitch=mosaic, allow_voids=True)
        pods = list(find_pods(z, inside, m, inv))
        print(name, len(pods), flush=True)
        rows.extend(dict(p, town=name) for p in pods)
    return rows


def corridor(run):
    # For marker diagnostics only. This strip is never a parcel boundary.
    line = sh.LineString(run)
    sx = 111320 * np.cos(np.radians(line.centroid.y))
    local = scale(line, sx, 110540, origin=(0, 0))
    return scale(local.buffer(30), 1 / sx, 1 / 110540, origin=(0, 0))


def parcel(run):
    line = sh.LineString(run)
    keys = honshu.tiles(line.buffer(0.004))
    lot = sh.union_all([g for key in sorted(keys) for g in honshu.fude(key) if g.intersects(line)])
    if not lot.is_empty and lot.covers(line) and honshu.tiles(lot.buffer(0.00001)) <= keys:
        return lot


def qualified(gate):
    return bool(
        gate and gate.get("base_clear") is True and gate.get("doyu_basis") == "municipality-absent"
    )


def assign_ids(rows, prefix):
    def key(p):
        x, y = p["run"][0]
        return climate.mesh_code(y, x), p["area_m2"], x, y

    return {f"{prefix}-{i:03d}": p for i, p in enumerate(sorted(rows, key=key), 1)}


def funnel(areas, rows):
    regions = json.loads((japan.ROOT / "data/snowrecon_snowline.json").read_bytes())["regions"]
    counts = {
        name: dict(searched=1, pods=0, snow=0, road=0, fude=0, clear=0, published=0) for name in areas
    }
    codes = [climate.mesh_code(*p["run"][-1][::-1]) for p in rows]
    cm = climate.load_mesh(set(codes), climate.mesh()["sha256"])
    snow = {}
    for i, (p, code) in enumerate(zip(rows, codes)):
        stats = counts[p["town"]]
        stats["pods"] += 1
        # The Furano search polygon lies wholly east of 142°E, the other three west.
        region = "Kamikawa" if p["run"][-1][0] > 142 else "Shiribeshi"
        fit = regions[region]
        if climate.verdict(cm.get(code), fit["mesh_cm_star"], fit["mesh_se_cm"]) == "pass":
            stats["snow"] += 1
            snow[i] = dict(
                p,
                region=region,
                mesh_code=code,
                plot_mesh_cm=cm[code],
                mesh_cm_star=fit["mesh_cm_star"],
                mesh_se_cm=fit["mesh_se_cm"],
            )
    starts = routes.road_points(
        {i: sh.Point(p["run"][-1]).buffer(0.0000001) for i, p in snow.items()},
        regions=("hokkaido",),
        context={},
    )
    near = {i: p for i, p in snow.items() if i in starts and starts[i]["distance_m"] <= 2000}
    print("Road candidates", len(near), flush=True)
    lots = {}
    with ThreadPoolExecutor(5) as pool:
        for i, lot in zip(near, pool.map(parcel, [p["run"] for p in near.values()])):
            p = near[i]
            stats = counts[p["town"]]
            stats["road"] += 1
            stats["fude"] += int(lot is not None)
            p.update(marker=lot is None, road=starts[i])
            lots[i] = corridor(p["run"]) if lot is None else lot
    gates = screen.forests(lots) if lots else {}
    results = []
    for i, lot in lots.items():
        p = near[i]
        if not qualified(gates[i]) or not areas[p["town"]].covers(lot):
            continue
        counts[p["town"]]["clear"] += 1
        p.update(area_m2=round(resorts.to_m(lot, lot.centroid.y, lot.centroid.x).area), base_clear=True)
        results.append((p, lot))
    return counts, results


def diagnostics(p, lot, anchors):
    import snowrecon_tbar as tbar

    terrain_row, masks = terrain.grid(lot)
    road = p["road"]
    route = routes.calculate(lot, road["point"]) or {"cat": None, "tracked": None}
    paths = {key: r.pop("path") for key, r in route.items() if r and "path" in r}
    cat = (route.get("cat") or {}).get("feasible")
    access = paths["cat"][-1] if cat else road["point"]
    lift, line = tbar.calculate(lot, access, None)
    used = set()
    c = lot.centroid
    edges = {
        k: resorts.to_m(v.boundary, c.y, c.x).distance(sh.Point(0, 0)) / 1000
        for k, v in anchors.items()
        if k != "yotei"
    }
    name = min(edges, key=edges.get)
    targets = [name]
    summit = anchors["yotei"]
    if resorts.GEOD.inv(c.x, c.y, summit.x, summit.y)[2] <= 40000:
        targets.append("yotei")
    observer = resorts.highest(lot, used)
    margins = {}
    for key in targets:
        peak = (
            resorts.yotei_peak(summit, used) if key == "yotei" else resorts.highest(anchors[key], used)
        )
        value = (
            resorts.clearance(observer, peak, lambda x, y: resorts.elevation(x, y, used))
            if observer and peak
            else None
        )
        margins[key] = round(value, 4) if value is not None else None
    views = [k for k, v in margins.items() if v is not None and v > 0]
    p.update(
        resort=name,
        resort_km=round(edges[name], 4),
        view_targets=views or (None if None in margins.values() else []),
        view_clear_m=margins,
        terrain=dict(terrain_row, has_lines=bool(masks), has_tbar=line is not None),
        lift=lift,
        routes=route,
    )
    return dict(lines=masks, tbar=line, paths=paths)


def publish(config, anchors, excluded, counts, results):
    from snowrecon_shard import encode

    folder = japan.ROOT / "docs/snowrecon_belt"
    folder.mkdir(exist_ok=True)
    rows = assign_ids([p for p, g in results], config["prefix"])
    shapes = {tuple(p["run"][0]): g for p, g in results}
    # A changed ordering must not silently attach saved notes to different runs.
    existing = japan.ROOT / PRODUCT
    if existing.exists():
        for pid, old in json.loads(existing.read_bytes())["plots"].items():
            if pid not in rows or old["run"][0] != rows[pid]["run"][0]:
                raise ValueError("Published terrain marker changed: " + pid)
    shards = {}
    for pid, p in rows.items():
        if not p["marker"]:
            raise ValueError(
                "Parcel coverage changed: rebuild parcel inventory before publishing a verified outline"
            )
        overlay = diagnostics(p, shapes[tuple(p["run"][0])], anchors)
        if p["resort_km"] > config["radius"] / 1000:
            raise ValueError("outside resort belt")
        shards[pid] = encode(overlay)
        p["overlay_sha256"] = hashlib.sha256(shards[pid]).hexdigest()
        counts[p["town"]]["published"] += 1
    refs = {k: v[1] for k, v in resorts.ANCHORS.items()}
    if "kiroro" in anchors:
        refs["kiroro"] = 1081650641
    product = stamped(PRODUCT, dict(anchors=refs, excluded=excluded, funnel=counts, plots=rows))
    raw = json.dumps(product, ensure_ascii=False, allow_nan=False, indent=1) + "\n"
    for pid, data in shards.items():
        (folder / f"{pid}.json").write_bytes(data)
    (japan.ROOT / PRODUCT).write_text(raw)
    print("Published", list(rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("region", choices=REGIONS)
    config = REGIONS[parser.parse_args().region]
    resorts.CACHE.mkdir(parents=True, exist_ok=True)
    honshu.CACHE.mkdir(parents=True, exist_ok=True)
    anchors = resolve()
    areas, excluded = search_area(config, anchors, boundaries())
    print("Excluded", excluded, flush=True)
    publish(config, anchors, excluded, *funnel(areas, discover(areas)))


if __name__ == "__main__":
    main()
