"""Bounded Hokkaido opportunity screen. Only mesh codes leave the geometry pipeline."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
from statistics import median
from shapely.affinity import scale

import numpy as np
import shapely as sh

import snowrecon_core as core
import snowrecon_japan as japan
import snowrecon_landuse as landuse
import snowrecon_scan as scan
import snowrecon_snowline as snow
from snowrecon_inputs import NORTH_EXTENSION, GRID, ROOT, TARGETS, parcel_source, stamped
from snowrecon_parcel_compare import NORTH

LIMITS = dict(stage1=6000, stage2=800, tiles=1200, bytes=600000)
VERSIONS = ("v1", "v2", "active")
MISSING = "n/a (no mesh cache)"


def read(path):
    return json.loads((ROOT / path).read_bytes())


def area_grid(municipalities=None):
    anchors = scan.resolve() if not municipalities else {}
    belt = sh.union_all([scan.zone(anchors[k], 40000) for k in
                         scan.REGIONS["resort_belt"]["anchors"] if k in anchors])
    sh.prepare(belt)
    grid = {}
    for f in scan.boundaries():
        p = f["properties"]
        district = (p["N03_002"] or "").removesuffix("振興局").removesuffix("総合")
        town = p["N03_004"]
        if municipalities and town not in municipalities:
            continue
        if not town or not district or district in ("渡島", "檜山") or town == "岩内町":
            continue
        shape = sh.geometry.shape(f["geometry"])
        if not municipalities and p["N03_007"] not in NORTH and town not in NORTH_EXTENSION:
            if not belt.intersects(shape):
                continue
            shape = sh.make_valid(shape).intersection(belt)
        w, s, e, n = shape.bounds
        yy, xx = np.mgrid[int(s*120):int(n*120)+1, int((w-100)*80):int((e-100)*80)+1]
        lat, lon = (yy+.5)/120, 100+(xx+.5)/80
        sh.prepare(shape)
        inside = sh.contains_xy(shape, lon, lat)
        for a, b in zip(lat[inside], lon[inside]):
            grid[snow.mesh_code(a, b)] = (town, (district, town) in japan.LISTED)
    return grid


# MLIT G02-12 Wakkanai supplement. Keep the calibration inventory unchanged.
NORTH_MESH = {"6841": "c85e2206e231e6b7195030efedf0fde943a3e4c014a3d2265de22b99e36775f9"}


def depths(grid, fetch):
    hashes = {**snow.mesh()["sha256"], **NORTH_MESH}
    available = {tile for tile in hashes if fetch or
                 (snow.CACHE / f"G02-12_{tile}-jgd_GML.zip").is_file()}
    return snow.load_mesh({k for k in grid if k[:4] in available}, hashes)


def labels(region, fit, cm, elevation=None):
    def compare(basis, threshold, se):
        if basis == "mesh_cm" and cm is None:
            return MISSING
        return snow.verdict(cm if basis == "mesh_cm" else elevation, threshold, se) or "n/a"

    fields = snow.floor_fields(fit)
    result = {key: compare(*values) for key, values in fields.items()}
    result["active"] = result[snow.floor_policy(region)]
    return result


@lru_cache(128)
def cached_dem(z, x, y):
    for cache in (scan.resorts.CACHE, scan.routes.CACHE):
        path = cache / f"{z}-{x}-{y}.png"
        if path.exists() and path.stat().st_size:
            return core.read_tile(path, japan=True)


def sample(x, y):
    return core.elev_at(x, y, zoom=14, loader=cached_dem)


def initial(grid, cm, fits):
    seeds = [p for p in snow.plots().values() if p["deck"] in ("rankoshi", "furano", "north44")]
    rows = {}
    for code, (town, listed) in sorted(grid.items()):
        pt = snow.mesh_cell(code).centroid
        region = snow.nearest_region((pt.y, pt.x), seeds)
        fit = fits.get(region, {})
        gates = labels(region, fit, cm.get(code))
        rows[code] = dict(town=town, region=region, screen="doyu" if listed else "pending", **gates)
    return rows


def stage_one(rows, cm, fits):
    roads = scan.road_index()
    used = 0
    for code, r in rows.items():
        fit = fits.get(r["region"], {})
        elevation = any(b == "elevation_m" and t is not None
                        for b, t, _ in snow.floor_fields(fit).values())
        if not elevation and (r["screen"] == "doyu" or "pass" not in (r["v1"], r["v2"])):
            if r["screen"] == "pending":
                r["screen"] = "snow"
            continue
        if used >= LIMITS["stage1"]:
            r["screen"] = "limit"
            continue
        used += 1
        box = snow.mesh_cell(code)
        heights = core.sample_polygon(box, 150, sample=sample)
        if elevation:
            r.update(labels(r["region"], fit, cm.get(code), median(heights) if heights else None))
            if r["screen"] == "doyu":
                continue
            if "pass" not in (r["v1"], r["v2"]):
                r["screen"] = "snow"
                continue
        # The mesh identifies a base. A 150 m return can start in a neighboring cell.
        if len(heights) >= 24 and max(heights) - min(heights) < 150:
            heights += core.sample_polygon(scale(box, 3, 3), 300, sample=sample)
        if len(heights) < 24:
            r["screen"] = "unknown"
        elif max(heights) - min(heights) < 150:
            r["screen"] = "relief"
        else:
            nearby = roads.geometries.take(roads.query(box.buffer(.03)))
            crs = core.local_crs(box)
            if not np.any(sh.distance(core.to_metres(nearby, crs), core.to_metres(box, crs)) <= 2000):
                r["screen"] = "road"
    return used


def exclusions(bounds):
    trees = [scan.forest_index(bounds)]
    cache = Path(os.getenv("SNOWRECON_LANDUSE_CACHE", "/tmp/sr41"))
    parks = []
    sources = read("data/snowrecon_landuse.json")["sources"]
    for source in ("A10-15_01", "A11-15_01", "A15-15_01"):
        path = cache / (source + ".zip")
        if hashlib.sha256(path.read_bytes()).hexdigest() != sources[path.name]["sha256"]:
            raise ValueError(f"unreviewed park layer {path.name}")
        for p, geom in landuse.features(path, bounds.bounds):
            if source.startswith("A15"):
                exclude = p["A15_004"] == "2"
            else:
                exclude = landuse.LAYERS[p["LAYER_NO"]] != "park_ordinary"
            if exclude:
                parks.append(geom if geom.is_valid else geom.buffer(0))
    trees.append(sh.STRtree(parks))
    return trees


def stage_two(rows, controls=()):
    candidates = [k for k, r in rows.items() if r["screen"] == "pending"]
    # Reserve validation cells, then spread the remaining budget across JIS codes.
    controls = sorted(set(controls).intersection(candidates))
    if len(controls) > LIMITS["stage2"]:
        raise ValueError("too many validation cells")
    candidates = sorted(set(candidates) - set(controls))
    selected = np.linspace(0, len(candidates), min(len(candidates), LIMITS["stage2"] - len(controls)),
                           endpoint=False, dtype=int)
    for k in candidates + controls:
        rows[k]["screen"] = "limit"
    selected = controls + [candidates[i] for i in selected]
    if not selected:
        return 0, 0
    trees = exclusions(sh.box(*sh.total_bounds([snow.mesh_cell(k) for k in selected])))
    tiles = {}
    used = 0
    for code in selected:
        box = snow.mesh_cell(code)
        keys = scan.honshu.tiles(box)
        if len(keys | tiles.keys()) > LIMITS["tiles"]:
            continue
        used += 1
        w, s, e, n = box.bounds
        offsets = (np.arange(10)+.5)/10
        x, y = np.meshgrid(w+offsets*(e-w), s+offsets*(n-s))
        points = sh.points(x.ravel(), y.ravel())
        for tree, reason in zip(trees, ("forest", "park")):
            blocked = tree.query(points, predicate="intersects")[0]
            points = np.delete(points, np.unique(blocked))
            if not len(points):
                rows[code]["screen"] = reason
                break
        if not len(points):
            continue
        for key in sorted(keys - tiles.keys()):
            path = scan.parcels.tile_path(scan.honshu.CACHE, key)
            tiles[key] = sh.STRtree(scan.parcels.cached(scan.honshu.CACHE, key)) if path.exists() else None
        if any(tiles[k] is not None and tiles[k].query(points, predicate="intersects").size for k in keys):
            result = "open"
        else:
            result = "parcel_unknown" if any(tiles[k] is None for k in keys) else "no_parcel"
        rows[code]["screen"] = result
    return used, len(tiles)


def verified(overrides=None):
    """Replay the planner's six Japan gates on unique published cards."""
    cards = read("docs/" + read("docs/shards/manifest.json")["views"]["snowrecon"]["path"])
    lines = read("docs/snowrecon_snowline.json")["rows"]
    matches = read("docs/snowrecon_v2.json")["matches"]
    terrain = read("docs/snowrecon_terrain.json")
    routes = read("docs/snowrecon_routes.json")
    for card in cards:
        if card["cf"] != "Japan":
            continue
        pid = card["snowrecon_id"]
        pod = card.get("pod", {})
        v = {**matches.get(pid, {}), **terrain.get(pid, pod.get("terrain", {})),
             **routes.get(pid, pod.get("routes", {})), **lines.get(pid, {})}
        if pod:
            if card.get("origin") != "parcel_first":
                continue
            v.update(region=pod["region"], floor_verdict="pass")
        region = v.get("region")
        policy = snow.floor_policy(region) if overrides is None else overrides.get(region, "v1")
        floor = v.get("floor_verdict")
        if policy == "v2":
            floor = v.get("floor_verdict_v2", floor)
        road = card.get("osm_road_m")
        if road is None:
            road = (v.get("road") or {}).get("distance_m")
        if (card.get("jp_bonus", {}).get("base_clear") is True and floor == "pass"
                and v.get("steep_sustained") is False and (v.get("return_15_25_m") or 0) >= 150
                and (v.get("cat") or {}).get("feasible") is True and road is not None and road <= 1000):
            pt = v.get("base_pt") or [card["lon"], card["lat"]]
            yield region, snow.mesh_code(*pt[::-1])


def belt_bases():
    """Published run endpoints include marker clearances outside the six-gate preset."""
    bases = set()
    for plot in read(scan.PRODUCT)["plots"].values():
        code = snow.mesh_code(*plot["run"][-1][::-1])
        if code != plot["mesh_code"]:
            raise ValueError("belt base disagrees with published mesh")
        bases.add(code)
    return bases


def audit(rows, plots, belt):
    lost = sorted(k for k in belt if k not in rows or rows[k]["active"] != "pass"
                  or rows[k]["screen"] != "open")
    if lost:
        raise ValueError(f"published belt bases missing from open targets: {lost}")
    codes = [code for _, code in plots if code in rows]
    conflicts = [k for k in codes if rows[k]["active"] != "pass" or rows[k]["screen"] != "open"]
    if len(conflicts)*10 > len(codes):
        raise ValueError(f"over 10% verified inconsistencies: {conflicts} / {len(codes)}")
    return dict(verified=len(codes), belt_bases=len(belt), audited=len(set(codes).union(belt)),
                inconsistencies=sorted(conflicts))


def summarize(rows):
    groups = defaultdict(list)
    counts = {}
    targets = {kind: [] for kind in scan.TARGET_SCREENS}
    for code, r in sorted(rows.items()):
        town = r["town"]
        counts.setdefault(town, dict.fromkeys(VERSIONS, 0))
        for key in VERSIONS:
            if r["screen"] == "open" and r[key] == "pass":
                counts[town][key] += 1
        if r["active"] == "pass":
            for kind, screens in scan.TARGET_SCREENS.items():
                if r["screen"] in screens:
                    targets[kind].append(code)
        groups[tuple(r.items())].append(code)
    cells = [dict(fields, codes=codes) for fields, codes in groups.items()]
    return dict(cells=cells, counts=counts), dict(version=scan.TARGET_VERSION, policy="active", **targets)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n").encode()


def bounded(data, usage):
    data["usage"] = usage
    usage["bytes"] = 0
    while usage["bytes"] != len(encode(data)):
        usage["bytes"] = len(encode(data))
    if any(usage[k] > cap for k, cap in LIMITS.items()):
        raise ValueError(f"opportunity limit exceeded: {usage}")
    return encode(data)


def extend(rows, existing):
    """Refresh membership and floor checks, retaining every prior screen."""
    for group in existing["cells"]:
        row = dict(group)
        for code in row.pop("codes"):
            if code in rows and any(rows[code][k] != row[k] for k in ("town", "region", *VERSIONS)):
                raise ValueError(f"changed grid identity or floor at {code}")
            rows[code] = row
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-mesh", action="store_true", help="fetch missing SHA-pinned G02 archives")
    parser.add_argument("--municipalities", help="Append N03 municipalities, retaining existing screens")
    args = parser.parse_args()
    names = args.municipalities.split(",") if args.municipalities else []
    if parcel_source()["name"] != "amx2024":
        parser.error("opportunity publication requires amx2024")
    fits = read("data/snowrecon_snowline.json")["regions"]
    snow.validate_policy(fits)
    grid = area_grid(names)
    if names and (len(set(names)) != len(names) or set(names) != {v[0] for v in grid.values()}):
        parser.error("expected unique Hokkaido municipalities in scope")
    cm = depths(grid, args.fetch_mesh)
    rows = initial(grid, cm, fits)
    print(f"G02 {len(cm)}/{len(grid)} ({len(cm)/len(grid):.2%})", flush=True)
    if names:
        from snowrecon_inputs import cached_payload
        existing = cached_payload(GRID)
        prior = {code for group in existing["cells"] for code in group["codes"]}
        extend(rows, existing)
        additions = {k: r for k, r in rows.items() if k not in prior}
        if not additions:
            check_products()
            print("Existing cells validated, no additions")
            return
        first = stage_one(additions, cm, fits)
        second, tiles = stage_two(additions)
        covered = sum(r["v1"] != MISSING for r in rows.values())
        for name in names:
            print(name, Counter(r["screen"] for r in rows.values() if r["town"] == name))
        return publish(rows, covered, first, second, tiles)
    # A full rebuild must not spend the original validation budget on the extension.
    original = {k: r for k, r in rows.items() if r["town"] not in NORTH_EXTENSION}
    additions = {k: r for k, r in rows.items() if r["town"] in NORTH_EXTENSION}
    first = stage_one(original, cm, fits)
    # Keep the same validation cohort when changing policy.
    preview = {name: "v2" for name, fit in fits.items() if fit["floor_v2"]["eligible"]}
    controls = {code for policy in ({}, preview) for _, code in verified(policy)}
    second, tiles = stage_two(original, controls | belt_bases())
    if additions:
        print("Original batch", dict(stage1=first, stage2=second, tiles=tiles))
        first = stage_one(additions, cm, fits)
        second, tiles = stage_two(additions)
    publish(rows, sum(r["v1"] != MISSING for r in rows.values()), first, second, tiles)


def publish(rows, covered, first, second, tiles):
    product, targets = summarize(rows)
    product.update(total=len(rows), covered=covered, **audit(rows, verified(), belt_bases()))
    usage = dict(stage1=first, stage2=second, tiles=tiles)
    raw = bounded(stamped(GRID, product), usage)
    (ROOT / GRID).write_bytes(raw)
    (ROOT / TARGETS).write_bytes(encode(stamped(TARGETS, targets)))
    print("usage", usage, "limits", LIMITS)
    print("screens", Counter(r["screen"] for r in rows.values()))
    print("open", {v: sum(c[v] for c in product["counts"].values()) for v in VERSIONS})
    print("targets", {k: len(targets[k]) for k in scan.TARGET_SCREENS})
    print("audited", product["audited"], "verified", product["verified"], "belt bases", product["belt_bases"], "inconsistencies", product["inconsistencies"])



# Offline fingerprint of all (JIS centre, N03 municipality, nearest region) tuples.
# Re-review against area_grid() if the anchor geometry, N03 or deck seeds change.
AREA_SHA256 = "ed3f99b5613b00e1fa4deeb599b77115f747ba116b119d8f8be2bb8ecc4bee27"
SCREENS = {"snow", "doyu", "relief", "road", "unknown", "forest", "park",
           "no_parcel", "parcel_unknown", "limit", "open"}


def check_products():
    """Reconstruct both products from fixed enums and reviewed geographic keys."""
    import re
    from snowrecon_inputs import cached_payload
    grid = cached_payload(GRID)
    targets = cached_payload(TARGETS)
    fits = read("docs/snowrecon_snowline.json")["regions"]
    snow.validate_policy(fits)
    rows = {}
    for group in grid["cells"]:
        row = dict(group)
        codes = row.pop("codes")
        if (set(row) != {"town", "region", "screen", *VERSIONS} or row["screen"] not in SCREENS
                or not isinstance(codes, list) or not codes):
            raise ValueError("invalid opportunity fields")
        region = row["region"]
        if (any(row[v] not in ("pass", "fail", "marginal", "n/a", MISSING) for v in VERSIONS)
                or row["active"] != row[snow.floor_policy(region)]
                or (not fits.get(region, {}).get("floor_v2", {}).get("eligible") and row["v1"] != row["v2"])
                or (region is None and row["v1"] != "n/a")):
            raise ValueError("invalid opportunity verdict")
        for code in codes:
            if not re.fullmatch(r"[0-9]{4}[0-7]{2}[0-9]{2}", code) or code in rows:
                raise ValueError("invalid or duplicate mesh code")
            rows[code] = row
    area = sorted((k, r["town"], r["region"]) for k, r in rows.items())
    if hashlib.sha256(encode(area)).hexdigest() != AREA_SHA256:
        raise ValueError("unexpected mesh, municipality or region")
    expected, contract = summarize(rows)
    usage = grid["usage"]
    if (set(usage) != set(LIMITS) or any(type(v) is not int or not 0 <= v <= LIMITS[k]
                                        for k, v in usage.items())
            or usage["bytes"] != (ROOT / GRID).stat().st_size):
        raise ValueError("invalid opportunity usage")
    expected.update(total=len(rows), covered=len(rows)-sum(r["v1"] == MISSING for r in rows.values()),
                    **audit(rows, verified(), belt_bases()), usage=usage)
    if encode(grid) != encode(expected) or encode(targets) != encode(contract):
        raise ValueError("invalid opportunity summary or targets")


if __name__ == "__main__":
    main()
