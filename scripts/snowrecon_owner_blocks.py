"""Montana parcel components. The DNRC comparison field never leaves memory."""

import json
import re
import shutil
import subprocess
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fiona
import requests
import shapely as sh
import snowrecon_colorado as co
from shapely.ops import transform
from snowrecon_colorado import mt, us

ROOT = us.ROOT
WORK = Path("/tmp/ownC30")
SWEET = "MT-510D28D0A6A517B8"
OUT = ROOT / "data/snowrecon_us_owner_blocks.json"
DNRC_FIELDS = ("PARCELID", "OwnerName")


def guard():
    if shutil.disk_usage(ROOT).free <= 5 * 2**30:
        raise RuntimeError("disk guard")


def seeds():
    d = json.loads((ROOT / "data/snowrecon_us_lidar_audit_mtwy.json").read_bytes())
    return [
        r
        for r in d["rows"]
        if r["area"].endswith(", MT")
        and r["rule"] == "R0"
        and r["lidar_check"]["status"] in ("confirmed", "weakened")
    ]


def normalize(value):
    if not isinstance(value, str):
        return None
    name = " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))
    return (
        name
        if name
        not in (
            "",
            "unknown",
            "na",
            "n a",
            "no data",
            "redacted",
            "withheld",
            "unavailable",
            "none",
            "private",
            "multiple",
        )
        else None
    )


def fetch(url, params):
    for i in range(4):
        try:
            res = requests.get(url + "/query", params=params, timeout=60)
            res.raise_for_status()
            data = res.json()
            if "error" not in data:
                return data
        except (ValueError, requests.RequestException):
            pass
        time.sleep(1 + i)
    raise RuntimeError("Failed public layer request") from None


def features(url, b, where, fields):
    params = {
        "geometry": ",".join(map(str, b)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "outSR": 4326,
        "where": where,
    }
    ids = sorted(
        fetch(url, dict(params, f="json", returnIdsOnly="true"))["objectIds"] or []
    )
    chunk = 160 if url == co.DNRC else 40
    for start in range(0, len(ids), chunk):
        group = ids[start : start + chunk]
        page = fetch(
            url,
            {
                "objectIds": ",".join(map(str, group)),
                "outSR": 4326,
                "f": "geojson",
                "outFields": ",".join(fields),
                "geometryPrecision": 9,
            },
        )["features"]
        if len(page) != len(group):
            raise RuntimeError("incomplete response")
        for f in page:
            if set(f["properties"]) != set(fields):
                raise ValueError("field mismatch")
            yield f


def projected(f):
    return transform(mt.project, sh.geometry.shape(f["geometry"]))


def private(b):
    with fiona.open("zip://" + str(co.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribes = sh.STRtree([projected(f) for f in src.filter(bbox=b)])
    lots = {}
    names = {}
    seen = set()
    for f in features(
        co.DNRC, b, "PropType IN ('Vacant Land','Improved Property')", DNRC_FIELDS
    ):
        a = f["properties"]
        pid = a["PARCELID"]
        if not re.fullmatch(r"\d{17}", pid or ""):
            continue
        if pid in seen:
            lots.pop(pid, None)
            names.pop(pid, None)
            continue
        seen.add(pid)
        name = normalize(a["OwnerName"])
        if not name or not f["geometry"]:
            continue
        p = projected(f)
        if p.is_empty or not p.is_valid or p.geom_type != "Polygon":
            continue
        if len(tribes.query(p, predicate="intersects")):
            continue
        lots[pid] = p
        names[pid] = name
    return lots, names


def edges(lots):
    ids = sorted(lots)
    tree = sh.STRtree([lots[k] for k in ids])
    graph = {k: set() for k in ids}
    for i, k in enumerate(ids):
        for j in tree.query(lots[k], predicate="touches"):
            if j > i and lots[k].intersection(lots[ids[j]]).length > 0:
                graph[k].add(ids[j])
                graph[ids[j]].add(k)
    return graph


def component(seed, graph, names):
    result = {seed}
    stack = [seed]
    while stack:
        k = stack.pop()
        for other in graph[k] - result:
            if names[k] and names[k] == names[other]:
                result.add(other)
                stack.append(other)
    return result


def discover(r):
    guard()
    key = r["id"]
    file = WORK / (key + ".safe")
    if file.exists():
        return
    if file.with_suffix(".inventory").exists():
        return boundary_scan(
            file, json.loads(file.with_suffix(".inventory").read_text())
        )
    base = next(
        x
        for x in json.loads((ROOT / r["file"]).read_bytes())["rows"]
        if x["snowrecon_id"] == key
    )
    p = transform(mt.project, sh.geometry.shape(base["geometry"]))
    roots = set(r["parcels"])
    while True:
        zone = p.envelope.buffer(5000, cap_style="square", join_style="mitre")
        b = transform(mt.inverse, zone).bounds
        lots, names = private(b)
        if not roots <= lots.keys():
            raise ValueError("missing eligible seed " + key)
        graph = edges(lots)
        blocks = {tuple(sorted(component(k, graph, names))) for k in roots}
        owned = set().union(*blocks)
        print(key, len(owned), len(lots), flush=True)
        if all(zone.contains(lots[k].buffer(1)) for k in owned):
            break
        p = sh.union_all([lots[k] for k in owned])
    # Full matching components plus one adjacent mixed comparison ring at the seed.
    pool = owned.union(*(graph[k] for k in roots))
    del names
    safe = {
        "blocks": sorted(blocks),
        "lots": {k: sh.geometry.mapping(lots[k]) for k in sorted(pool)},
    }
    file.with_suffix(".inventory").write_text(json.dumps(safe))
    boundary_scan(file, safe)
    return


def overlap(p, g):
    if g.area <= 0:
        return None
    low, high = 0.0, max(p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1])
    while high - low > 0.000001:
        mid = (low + high) / 2
        if p.buffer(-mid, quad_segs=128).intersects(g):
            low = mid
        else:
            high = mid
    # Conservative diagnostic only. Even a sliver is subtracted from the terrain.
    fraction = g.area / p.area
    narrow = (
        g.area < p.area
        and p.buffer(-5, quad_segs=128).intersection(g).area == 0
        and all(x.intersects(p.boundary) for x in sh.get_parts(g) if x.area)
    )
    return {
        "area_m2": g.area,
        "max_depth_m": low,
        "fraction": fraction,
        "bounds_utm12": list(g.bounds),
        "status": "strip" if narrow else "boundary_review",
    }


def boundary_scan(file, safe):
    lots = {k: sh.geometry.shape(g) for k, g in safe["lots"].items()}
    b = transform(
        mt.inverse, sh.union_all(list(lots.values())).envelope.buffer(200)
    ).bounds
    pad = [
        sh.make_valid(projected(f))
        for f in features(
            mt.west.PAD, b, "Own_Type <> 'PVT' OR Own_Type IS NULL", ("OBJECTID",)
        )
        if f["geometry"]
    ]
    tree = sh.STRtree(pad)
    overlaps = {}
    cuts = {}
    for k, p in lots.items():
        g = sh.union_all([p.intersection(tree.geometries[j]) for j in tree.query(p)])
        if g.area:
            overlaps[k] = overlap(p, g)
            cuts[k] = sh.geometry.mapping(g)
    guard()
    file.write_text(json.dumps(dict(safe, overlaps=overlaps, cuts=cuts)))
    print("complete", file.stem, len(lots), len(overlaps), flush=True)


import math

import numpy as np
import rasterio as rio
import snowrecon_lidar_audit_mtwy as audit
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject

SWEET_IDS = [
    "40111708101010000",
    "40111705101010000",
    "40111707101010000",
    "40111709101010000",
    "40111717101010000",
]


def read(r):
    safe = json.loads((WORK / (r["id"] + ".safe")).read_bytes())
    lots = {k: sh.geometry.shape(g) for k, g in safe["lots"].items()}
    cuts = {k: sh.geometry.shape(g) for k, g in safe["cuts"].items()}
    if r["id"] == SWEET:
        # Use the same published DNRC/PAD-US snapshots and grid as the Sweet Grass replay.
        public = sh.union_all(
            [
                sh.make_valid(projected(f))
                for f in mt.layer(
                    "co-crazy-south", co.bounds("crazy-south", 0.03), True
                )
                if f["properties"]["Own_Type"] != "PVT"
            ]
        )
        for f in co.parcels("crazy-south"):
            k = f["properties"]["PARCELID"]
            if k in SWEET_IDS:
                lots[k] = projected(f)
                cuts[k] = lots[k].intersection(public)
    conflicts = {k: overlap(lots[k], g) for k, g in cuts.items() if g.area}
    usable = {
        k: sh.make_valid(p.difference(sh.make_valid(cuts[k]))) if k in conflicts else p
        for k, p in lots.items()
        if conflicts.get(k, {}).get("status") != "boundary_review"
    }
    usable = {k: sh.set_precision(p, 0.000001) for k, p in usable.items()}
    return safe["blocks"], usable, conflicts


def groups(graph, roots=None):
    """All connected subsets, including connections supplied by low or road lots."""
    level = {frozenset([k]) for k in (graph if roots is None else roots)}
    for n in range(1, 6):
        yield from (tuple(sorted(g)) for g in level)
        if n < 5:
            level = {g | {v} for g in level for k in g for v in graph[k] - g}


def roads(lots):
    area = sh.box(*sh.total_bounds(list(lots.values()))).buffer(10000)
    b = transform(mt.inverse, area).bounds
    files = {
        p.name: p
        for root in [mt.CACHE, co.CACHE]
        for p in root.glob("tl_2025_30*_roads.zip")
    }
    lines = []
    for file in files.values():
        with fiona.open("zip://" + str(file)) as src:
            if sh.box(*src.bounds).intersects(sh.box(*b)):
                lines.extend(
                    projected(f)
                    for f in src.filter(bbox=b)
                    if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                )
    return sh.STRtree(lines)


def road(p, tree):
    return p.distance(tree.geometries[tree.nearest(p)])


def pixels(p):
    x, y, X, Y = [
        (math.floor if i < 2 else math.ceil)(v / 10) * 10
        for i, v in enumerate(p.buffer(40).bounds)
    ]
    grid = Affine(10, 0, x, 0, -10, Y)
    z = np.full(((Y - y) // 10, (X - x) // 10), np.nan, np.float32)
    for key in mt.tiles(transform(mt.inverse, p).bounds):
        f = mt.CACHE / "dem" / f"USGS_13_{key}.tif"
        if not f.exists():
            continue
        with rio.open(f) as src:
            reproject(
                rio.band(src, 1),
                z,
                dst_transform=grid,
                dst_crs=mt.CRS,
                dst_nodata=np.nan,
                init_dest_nodata=False,
                resampling=Resampling.bilinear,
            )
    return z, grid


def metrics(p, grid, floor):
    z, t = grid
    m = geometry_mask([p], z.shape, t, invert=True)
    angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    if not m.any() or not np.isfinite(angle[m]).all():
        raise ValueError("incomplete grid")
    return {
        "low": float(z[m].min()),
        "high": float(z[m].max()),
        "steep_m2": int((m & (angle >= 25) & (angle < 35) & (z >= floor)).sum())
        * t.a**2,
        "gentle_m2": int((m & (angle >= 15) & (angle < 25) & (z >= floor)).sum())
        * t.a**2,
        "exposure_pct": 100 * float((angle[m] >= 35).mean()),
    }


def extensions(roots, graph, blocks, stats):
    # A seed supplies the lower approach. Test all neighbours and pair the two
    # highest upper lots that have usable 25–35 degree acreage above the floor.
    adjacent = set().union(*(graph[k] for k in roots)) - roots
    extra = {}
    for k in sorted(adjacent):
        g = roots | {k}
        extra["neighbor-" + k] = {
            "parcels": sorted(g),
            "same_owner": any(g <= set(b) for b in blocks),
        }
    upper = [
        k
        for k in adjacent
        if any((roots | {k}) <= set(b) for b in blocks) and stats[k]["steep_m2"] > 0
    ]
    upper.sort(key=lambda k: (-stats[k]["high"], -stats[k]["steep_m2"], k))
    if len(upper) >= 2 and len(roots) + 2 <= 5:
        extra["high_corner"] = {
            "parcels": sorted(roots | set(upper[:2])),
            "same_owner": True,
        }
    return extra


def shortlist(r):
    blocks, lots, conflicts = read(r)
    graph = edges(lots)
    tree = roads(lots)
    roots = set(r["parcels"])
    stats = {}
    for k, p in lots.items():
        try:
            stats[k] = dict(metrics(p, pixels(p), r["floor_m"]), road_m=road(p, tree))
        except ValueError:
            raise ValueError("incomplete grid " + k) from None
    picks = {}
    counts = Counter()
    for g in groups(graph):
        same = any(set(g) <= set(b) for b in blocks)
        rooted = roots <= set(g)
        if not same and not rooted:
            continue
        if len(g) == 1:
            counts["singles"] += 1
            continue
        counts["same" if same else "mixed"] += 1
        # Whole-union min distance, extrema and areas are composable on aligned, disjoint lots.
        q = [stats[k] for k in g]
        distance = min(x["road_m"] for x in q)
        high = max(x["high"] for x in q)
        low = min(x["low"] for x in q)
        steep = sum(x["steep_m2"] for x in q)
        gentle = sum(x["gentle_m2"] for x in q)
        v = max(0, high - max(low, r["floor_m"]))
        priority = (
            distance > us.CFG["road_limit_m"],
            v < us.CFG["minimum_vertical_m"],
            len(g),
            -v,
            -steep,
            -gentle,
            g,
        )

        def add(kind, key=priority, g=g, same=same):
            if kind not in picks or key < picks[kind][0]:
                picks[kind] = (key, g, same)

        if same and rooted and set(g) != roots:
            add("extension")
        if not same:
            add("mixed")
        if same and not rooted:
            add("block")
        if same and rooted and len(g) >= 3:
            # Distinct roles when available: road approach, steep upper and lower gentle return.
            access = min(range(len(q)), key=lambda i: q[i]["road_m"])
            upper = max(
                (i for i in range(len(q)) if i != access),
                key=lambda i: q[i]["steep_m2"],
            )
            lower = max(
                (i for i in range(len(q)) if i not in (upper, access)),
                key=lambda i: q[i]["gentle_m2"],
            )
            balanced = min(q[upper]["steep_m2"], q[lower]["gentle_m2"])
            add(
                "balanced",
                (
                    priority[0],
                    q[lower]["low"] >= q[upper]["high"],
                    -balanced,
                    len(g),
                    -v,
                    g,
                ),
            )
    selected = {
        kind: {"parcels": g, "same_owner": same} for kind, (_, g, same) in picks.items()
    }
    selected.update(extensions(roots, graph, blocks, stats))
    if r["id"] == SWEET:
        for label, prior in load(WORK / "sweetgrass.json")["rows"].items():
            g = sorted(prior["parcels"])
            assert any(set(g) <= set(b) for b in blocks)
            selected[label] = {"parcels": g, "same_owner": True}
    plan = {
        "counts": counts,
        "selected": selected,
        "blocks": blocks,
        "conflicts": conflicts,
        "ordering": stats,
    }
    print(
        r["id"],
        counts,
        {
            k: v["parcels"]
            for k, v in selected.items()
            if k in ("extension", "balanced", "mixed", "block")
        },
        flush=True,
    )
    (WORK / (r["id"] + ".plan")).write_text(json.dumps(plan))


import threading
from http.server import ThreadingHTTPServer


def planned():
    index = {}
    for r in seeds():
        plan = json.loads((WORK / (r["id"] + ".plan")).read_bytes())
        _, lots, _ = read(r)
        for kind, item in plan["selected"].items():
            ids = tuple(item["parcels"])
            g = sh.union_all([lots[k] for k in ids])
            if g.geom_type != "Polygon":
                print("multipart", ids, g.geom_type, flush=True)
            key = ids
            if key not in index:
                lon, lat = mt.inverse(g.centroid.x, g.centroid.y)
                index[key] = {
                    "parcels": list(ids),
                    "same_owner": item["same_owner"],
                    "lon": lon,
                    "lat": lat,
                    "geometry": sh.geometry.mapping(transform(mt.inverse, g)),
                    "rule": "R0",
                    "origins": {},
                }
            assert index[key]["same_owner"] == item["same_owner"]
            index[key]["origins"].setdefault(r["id"], []).append(kind)
    return [
        dict(index[k], snowrecon_id="OB-" + str(i).zfill(3))
        for i, k in enumerate(sorted(index), 1)
    ]


def acquire_lidar(items, folder=None):
    root = folder or WORK
    root.mkdir(exist_ok=True)
    audit.WORK = root
    audit.guard = guard
    audit.LIMIT = 4 * 2**30
    clusters = []
    for r in items:
        if set(r["parcels"]) <= set(SWEET_IDS):
            continue
        _, p, _ = audit.route.project(r)
        for c in clusters:
            union = c["p"].union(p)
            if (
                p.intersects(c["p"])
                and max(np.ptp(union.bounds[::2]), np.ptp(union.bounds[1::2])) < 6800
            ):
                c["p"] = union
                c["keys"].append(r["snowrecon_id"])
                break
        else:
            clusters.append({"p": p, "keys": [r["snowrecon_id"]]})
    jobs = [
        {
            "snowrecon_id": "window-" + c["keys"][0],
            "lon": mt.inverse(c["p"].centroid.x, c["p"].centroid.y)[0],
            "geometry": sh.geometry.mapping(transform(mt.inverse, c["p"])),
            "keys": c["keys"],
        }
        for c in clusters
    ]
    print("windows", len(jobs), flush=True)
    (root / "windows.json").write_text(json.dumps(jobs))

    def job(r):
        file = root / (r["snowrecon_id"] + ".source")
        if file.exists():
            return
        audit.metadata(r)
        with (
            ThreadingHTTPServer(("127.0.0.1", 0), audit.Meter) as server,
            rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_MULTIRANGE="YES",
                GDAL_HTTP_MAX_RETRY="0",
                GDAL_HTTP_MULTIPLEX="NO",
                GDAL_CACHEMAX=64000000,
            ),
        ):
            server.urls, server.sizes, server.failure = {}, {}, None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                source, grid = audit.window(r, server)
            finally:
                server.shutdown()
            if server.failure:
                raise server.failure
            guard()
            if grid:
                z, t = grid
                np.savez(file.with_suffix(".npz"), z=z, t=tuple(t))
            file.write_text(json.dumps(source))
            print(
                file.stem,
                source.get("reason", "ready"),
                (root / "bytes").read_text(),
                flush=True,
            )

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(job, jobs))


EXCHANGE = "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/EastCrazyMountains_LandExchange/FeatureServer/"
LAYERS = {
    "state_easement": mt.MT + "0",
    "state_public": mt.MT + "2",
    "land_trust": "https://services3.arcgis.com/mtA9zsG1MSKLQNza/arcgis/rest/services/MLR_CE_Property_Boundaries_view/FeatureServer/0",
    "exchange_federal": EXCHANGE + "162",
    "exchange_nonfederal": EXCHANGE + "163",
    "forest": mt.west.PAD,
}


def context(key):
    file = WORK / (key + ".context")
    if file.exists() and (key != "state_public" or (WORK / "statecuts.json").exists()):
        return
    url = LAYERS[key]
    meta = requests.get(url, params={"f": "json"}, timeout=45).json()
    oid = meta["objectIdField"]
    lots = {}
    for path in sorted(WORK.glob("*.safe")):
        lots.update(
            {
                k: sh.geometry.shape(g)
                for k, g in json.loads(path.read_bytes())["lots"].items()
            }
        )
    clusters = {}
    for k, p in lots.items():
        clusters.setdefault(
            (int(p.centroid.x // 20000), int(p.centroid.y // 20000)), []
        ).append(k)
    result = {}
    cuts = {}
    for ids in clusters.values():
        bound = transform(
            mt.inverse, sh.box(*sh.total_bounds([lots[k] for k in ids])).buffer(250)
        ).bounds
        where = "Own_Name = 'USFS'" if key == "forest" else "1=1"
        polygons = [
            sh.make_valid(projected(f))
            for f in features(url, bound, where, (oid,))
            if f["geometry"]
        ]
        tree = sh.STRtree(polygons)
        for k in ids:
            p = lots[k]
            if key == "forest":
                result[k] = bool(len(tree.query(p.buffer(10), predicate="intersects")))
            else:
                g = sh.union_all([p.intersection(polygons[j]) for j in tree.query(p)])
                result[k] = g.area
                if key == "state_public" and g.area:
                    cuts[k] = sh.geometry.mapping(g)
    if key == "state_public":
        (WORK / "statecuts.json").write_text(json.dumps(cuts))
    print(key, len(result), sum(v > 0 for v in result.values()), flush=True)
    file.write_text(json.dumps(result))


def load(p):
    return json.loads(p.read_bytes())


def safe_route(line, p, sustained, t):
    if not line:
        return False
    local = transform(mt.project, sh.LineString(line["polyline"]))
    hits = geometry_mask([local], sustained.shape, t, invert=True, all_touched=True)
    return bool(p.covers(local) and not sustained[hits].any())


def classify(result, clear_cat, clear_return):
    # Keep the measured steep gate in the audit. Only discount it for
    # classification when both mapped routes avoid sustained steep cells.
    if not (clear_cat and clear_return):
        return "fail", result.get("shortfall")
    g = result["gates"]
    steep = g["steep"]["pass"] is False
    if not steep:
        if all(v["pass"] is True for v in g.values()):
            return "pass", None
        return ("discretion" if result["status"] == "weakened" else "fail"), result.get(
            "shortfall"
        )
    row = dict(
        vert_above_floor_m=g["floor"]["value"],
        ski_ac_above_floor=g["floor"]["ski_ac"],
        road_m=g["road"]["value"],
        steep_sustained=False,
        return_15_25_m=g["intermediate"]["value"],
        transport=g["transport"]["value"],
        models={us.CFG["active"]: {"days_without_refill": g["capacity"]["value"]}},
    )
    if "vertical" in g:
        row["drop"] = g["vertical"]["value"]
    decision = us.evaluate(row)
    tier = {"pass": "steep terrain review", "discretion": "discretion"}.get(
        decision["tier"], "fail"
    )
    return tier, decision.get("shortfall")


def checked(r, p, z, t, prior=None):
    # Work on the common UTM grid. Keep a halo for slope gradients.
    w = rio.windows.from_bounds(*p.buffer(12).bounds, t).round_offsets().round_lengths()
    z = z[w.toslices()].copy()
    t = rio.windows.transform(w, t)
    mask = geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    if not np.isfinite(slope[mask]).all():
        return {"tier": "unverified", "reason": "incomplete coverage"}
    _, sus = audit.route.terrain.steep_runs(z, mask & (slope > 35), t.a)
    # Reuse the Sweet Grass analysis only where the extra state clip leaves
    # every mask cell and every route unchanged.
    reused = False
    if prior:
        original = transform(mt.project, sh.geometry.shape(r["geometry"]))
        same = np.array_equal(mask, geometry_mask([original], z.shape, t, invert=True))
        reused = same and all(
            not prior[k]
            or p.covers(transform(mt.project, sh.LineString(prior[k]["polyline"])))
            for k in ("return_line", "cat", "tracked")
        )
    v = (
        prior
        if reused
        else audit.analyse(
            dict(r, geometry=sh.geometry.mapping(transform(mt.inverse, p))), (z, t)
        )
    )
    cat, ret = v["cat"], v["return_line"]
    clear_cat = safe_route(cat, p, sus, t)
    clear_return = safe_route(ret, p, sus, t)
    if not clear_cat and cat and ret and set(v["failed"]) == {"steep"}:
        x, y = mt.project(*ret["polyline"][-1])
        base = np.ravel_multi_index(rio.transform.rowcol(t, x, y), z.shape)
        high = int(np.where(mask, z, -np.inf).argmax())
        graph = audit.route.links(z, mask & ~sus, p, t)
        alt = audit.route.describe(
            audit.route.ascent(graph, z, base, high, 25), z, t, p, mt.inverse
        )
        if safe_route(alt, p, sus, t):
            cat = alt
            clear_cat = True
    result = {
        k: v[k]
        for k in (
            "gates",
            "steep_max_run_m",
            "return_m",
            "vertical_m",
            "days",
            "shortfall",
        )
    }
    tier, result["shortfall"] = classify(v, clear_cat, clear_return)
    return dict(
        **result,
        tier=tier,
        cat_clear=clear_cat,
        return_clear=clear_return,
        cat_line=cat["polyline"] if cat else [],
        descent=ret["polyline"] if ret else [],
        reused=reused,
        drop=float(z[mask].max() - z[mask].min()),
        pct_25_35=100 * float(((slope[mask] >= 25) & (slope[mask] < 35)).mean()),
        pct_35_plus=100 * float((slope[mask] >= 35).mean()),
        ski_25_35_ac=float(
            (mask & (slope >= 25) & (slope < 35) & (z >= r["floor_m"])).sum()
            * 9
            / us.ACRE
        ),
    )


def windows():
    files = {}
    if (WORK / "primary.json").exists():
        for base, key in ((WORK, "primary.json"), (WORK / "extra", "windows.json")):
            for job in load(base / key):
                for k in job["keys"]:
                    files[k] = base / job["snowrecon_id"]
        return files
    for base, key in ((WORK, "windows.json"),):
        for job in load(base / key):
            for k in job["keys"]:
                files[k] = base / job["snowrecon_id"]
    return files


def revised(r, lots, state):
    clipped = {}
    for k in r["parcels"]:
        p = lots[k]
        if k in state:
            g = sh.geometry.shape(state[k])
            if g.area >= 0.95 * p.area:
                return None, "public exclusion"
            if (
                overlap(p, p.intersection(g))
                and p.buffer(-5, quad_segs=128).intersection(g).area > 0
            ):
                return None, "boundary review"
            p = sh.make_valid(p.difference(g))
        clipped[k] = p
    joined = sh.union_all(list(clipped.values()))
    if joined.geom_type != "Polygon":
        main = max(sh.get_parts(joined), key=lambda q: q.area)
        if joined.area - main.area < 1 and all(
            main.intersection(v).area > 0 for v in clipped.values()
        ):
            joined = main
    return joined, None


def process():
    from unittest.mock import patch

    sweet = load(WORK / "sweetgrass.json")
    known = {tuple(sorted(x["parcels"])): x for x in sweet["rows"].values()}
    state = load(WORK / "statecuts.json")
    plans = {r["id"]: read(r)[1] for r in seeds()}
    windows_by_id = windows()
    for r in load(WORK / "all.json"):
        guard()
        key = r["snowrecon_id"]
        file = WORK / (key + ".measurement")
        if file.exists():
            continue
        lots = plans[next(iter(r["origins"]))]
        p, reason = revised(r, lots, state)
        if reason:
            file.write_text(json.dumps({"reason": reason, "tier": "excluded"}))
            continue
        if p.geom_type != "Polygon":
            file.write_text(
                json.dumps(
                    {"reason": "split after clipping", "tier": "boundary review"}
                )
            )
            continue
        prior = known.get(tuple(r["parcels"]))
        path = windows_by_id.get(key, WORK / "grid")
        if not path.with_suffix(".npz").exists():
            if path.with_suffix(".source").exists():
                file.write_text(
                    json.dumps(
                        {
                            "reason": load(path.with_suffix(".source"))["reason"],
                            "tier": "unverified",
                        }
                    )
                )
            continue
        with patch.object(
            us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()
        ):
            floor = (
                sweet["rows"]["base"]["floor_m"]
                if path.name == "grid"
                else us.floor(r["lat"], r["lon"])["floor_m"]
            )
        if floor is None:
            file.write_text(
                json.dumps({"reason": "unverified R0 floor", "tier": "unverified"})
            )
            continue
        distance = road(p, roads({0: p}))
        with np.load(path.with_suffix(".npz")) as ds:
            info = checked(
                dict(r, road_m=distance, floor_m=floor),
                p,
                ds["z"],
                Affine(*ds["t"]),
                prior,
            )
        info.update(road_m=distance, floor_m=floor, area_m2=p.area)
        print(key, info["tier"], info.get("return_m"), info.get("reused"), flush=True)
        file.write_text(json.dumps(info, allow_nan=False))


def rejected():
    for path in audit.deck_files():
        d = load(path)
        if not isinstance(d, dict):
            continue
        for x in d.get("rows", []) + d.get("rejected", []):
            if (
                isinstance(x, dict)
                and x.get("area", "").endswith("MT")
                and x.get("binding_gate") == "steep"
                and [k for k, v in x["gates"].items() if not v] == ["steep"]
            ):
                yield {
                    "snowrecon_id": x["snowrecon_id"],
                    "geometry": x["geometry"],
                    "parcels": sorted(k.strip() for k in x["parcel"].split("+")),
                    "lat": x["lat"],
                    "lon": x["lon"],
                    "floor_m": x["floor_m"],
                    "area": x["area"],
                    "rule": "R0",
                }


def prior_terrain():
    """Recheck steep-only published examples. Never overwrite the original decisions."""
    folder = WORK / "old"
    for r in rejected():
        key = r["snowrecon_id"]
        path = folder / (key + ".review")
        if path.exists():
            continue
        job = next(x for x in load(folder / "windows.json") if key in x["keys"])
        root = folder / job["snowrecon_id"]
        if not root.with_suffix(".source").exists():
            continue
        if not root.with_suffix(".npz").exists():
            path.write_text(
                json.dumps(
                    {
                        "tier": "unverified",
                        "reason": load(root.with_suffix(".source"))["reason"],
                    }
                )
            )
            continue
        _, p, _ = audit.route.project(r)
        b = transform(mt.inverse, p.envelope.buffer(250)).bounds
        lots, names = private(b)
        if not set(r["parcels"]) <= lots.keys():
            path.write_text(
                json.dumps({"tier": "excluded", "reason": "private status unverified"})
            )
            continue
        same = all(names[k] == names[r["parcels"][0]] for k in r["parcels"])
        del names
        layers = [
            (mt.west.PAD, "Own_Type <> 'PVT' OR Own_Type IS NULL"),
            (mt.MT + "2", "1=1"),
        ]
        public = []
        for url, where in layers:
            oid = requests.get(url, params={"f": "json"}, timeout=40).json()[
                "objectIdField"
            ]
            public.extend(
                sh.make_valid(projected(f))
                for f in features(url, b, where, (oid,))
                if f["geometry"]
            )
        parts = []
        conf = {}
        for k in r["parcels"]:
            q = lots[k]
            g = sh.union_all([v.intersection(q) for v in public if v.intersects(q)])
            if g.area:
                conf[k] = overlap(q, g)
                q = q.difference(g)
            parts.append(q)
        p = sh.union_all(parts)
        if (
            any(x["status"] == "boundary_review" for x in conf.values())
            or p.geom_type != "Polygon"
        ):
            out = {"tier": "boundary review", "reason": "public conflict or split"}
        else:
            r.update(road_m=road(p, roads({0: p})))
            with np.load(root.with_suffix(".npz")) as ds:
                out = checked(r, p, ds["z"], Affine(*ds["t"]))
        out.update(conflicts=conf, same_owner=same)
        path.write_text(json.dumps(out, allow_nan=False))
        print(key, out["tier"], flush=True)


SWEET_PIN = "e76654841ce4707f58880756a7c1979112774ab2"
DECK = ROOT / "docs/snowrecon_us/owner-blocks/layouts.json"
TIERS = [
    "pass",
    "discretion",
    "steep terrain review",
    "unverified",
    "fail",
    "boundary review",
    "excluded",
]


def rank(row):
    # No composite score. Keep verified routes first, then apply the stated preferences.
    return (
        not row["same_owner"],
        TIERS.index(row["tier"]),
        len(row["parcel_shapes"]),
        -row["vertical_m"],
        -row["ski_25_35_ac"],
        not row["forest"],
        -row["return_m"],
        row["snowrecon_id"],
    )


def report():
    guard()
    inventory = {}
    blocks = []
    plans = {}
    site_lots = {}
    contexts = {k: load(WORK / (k + ".context")) for k in LAYERS}
    state = load(WORK / "statecuts.json")
    for r in seeds():
        key = r["id"]
        raw = load(WORK / (key + ".safe"))
        plan = load(WORK / (key + ".plan"))
        _, site_lots[key], conf = read(r)
        ids = []
        for b in plan["blocks"]:
            if b not in blocks:
                blocks.append(b)
            ids.append(1 + blocks.index(b))
        plans[key] = {
            "seed": r["parcels"],
            "block_ids": ids,
            "enumerated": plan["counts"],
            "floor_m": r["floor_m"],
        }
        for k, g in raw["lots"].items():
            p = sh.geometry.shape(g)
            state_hit = overlap(p, sh.geometry.shape(state[k])) if k in state else None
            disputed = [
                a
                for a in (conf.get(k), state_hit)
                if a and a["status"] == "boundary_review"
            ]
            inventory[k] = {
                "area_m2": p.area,
                "pad": conf.get(k),
                "state": state_hit,
                "order_10m": plan["ordering"].get(k),
                "context": {l: d[k] for l, d in contexts.items()},
                "outcome": "boundary review" if disputed else "ordering only",
            }
    review = {}
    cards = []
    comparisons = []
    sweet = load(WORK / "sweetgrass.json")
    grid_for = windows()
    for r in load(WORK / "all.json"):
        ids = r["parcels"]
        key = r["snowrecon_id"]
        v = load(WORK / (key + ".measurement"))
        seed = next(iter(r["origins"]))
        path = grid_for.get(key, WORK / "grid")
        record = dict(
            parcels=ids,
            same_owner=r["same_owner"],
            origins=r["origins"],
            window=path.name,
            **{k: x for k, x in v.items() if k not in ("cat_line", "descent")},
        )
        if set(ids) == set(SWEET_IDS[:3]):
            code = sweet["card"]["snowrecon_id"]
        elif ids == [SWEET_IDS[0]]:
            code = SWEET
        else:
            code = "MB-" + "-".join(ids)
        record["id"] = code
        for k in ids:
            if inventory[k]["outcome"] != "boundary review":
                inventory[k]["outcome"] = "shortlisted"
        comparisons.append(record)
        if "reason" in v:
            continue
        assert all(inventory[k]["outcome"] != "boundary review" for k in ids)
        lots = site_lots[seed]
        p, _ = revised(r, lots, state)

        def geo(g):
            return sh.geometry.mapping(transform(mt.inverse, g))

        def total(layer, ids=ids):
            return sum(contexts[layer][k] for k in ids)

        strips = [
            dict(parcel=k, layer=layer, **inventory[k][layer])
            for k in ids
            for layer in ("pad", "state")
            if inventory[k][layer]
        ]
        row = dict(
            snowrecon_id=code,
            parcel=" + ".join(ids),
            lat=r["lat"],
            lon=r["lon"],
            geometry=geo(p),
            parcel_shapes=[
                geo(
                    sh.union_all(
                        [
                            part
                            for part in sh.get_parts(lots[k].intersection(p))
                            if part.area
                        ]
                    )
                )
                for k in ids
            ],
            area=" / ".join(sorted({COUNTY[k[:2]] for k in ids})) + ", MT",
            m2=p.area,
            same_owner=r["same_owner"],
            strips=strips,
            state_easement_m2=total("state_easement"),
            land_trust_m2=total("land_trust"),
            exchange_m2=total("exchange_federal") + total("exchange_nonfederal"),
            forest=any(contexts["forest"][k] for k in ids),
            sweet_restriction=SWEET_IDS[0] in ids,
            **v,
        )
        cards.append(row)
    for r in rejected():
        review[r["snowrecon_id"]] = dict(
            parcels=r["parcels"], **load(WORK / "old" / (r["snowrecon_id"] + ".review"))
        )
    cards.sort(key=rank)
    counts = {
        label: dict(Counter(x["tier"] for x in comparisons if x["same_owner"] == same))
        for label, same in [("same", True), ("mixed", False)]
    }
    raw = {
        f["properties"]["PARCELID"]: f["geometry"]
        for f in co.parcels("crazy-south")
        if f["properties"]["PARCELID"] in SWEET_IDS
    }
    review_ids = [k for k, v in inventory.items() if v["outcome"] == "boundary review"]
    report = {
        "benchmark_parcels": raw,
        "boundary_review": review_ids,
        "seeds": plans,
        "blocks": blocks,
        "lots": inventory,
        "layouts": comparisons,
        "counts": counts,
        "outcomes": dict(Counter(x["outcome"] for x in inventory.values())),
        "steep_replay": review,
        "steep_reviews": [
            r["id"]
            for r in comparisons
            if r["tier"] in ("steep terrain review", "discretion")
            and r["gates"]["steep"]["pass"] is False
        ],
        "sources": {p.stem: load(p) for p in WORK.rglob("*.source")},
        "reserved_bytes": sum(int(p.read_text()) for p in WORK.rglob("bytes")),
    }
    report["sources"]["grid"] = sweet["source"]
    from check_owner_blocks import validate

    data = {"rows": cards}
    validate(report, data)
    DECK.parent.mkdir(exist_ok=True)
    for path, d in [(OUT, report), (DECK, data)]:
        path.write_text(json.dumps(d, allow_nan=False, separators=(",", ":")) + "\n")
    print(counts, report["outcomes"])


COUNTY = {
    "06": "Gallatin",
    "25": "Madison",
    "40": "Sweet Grass",
    "43": "Broadwater",
    "47": "Meagher",
    "49": "Park",
}


def run():
    """Rebuild in empty scratch, with the shared Sweet Grass audit grid if available."""
    guard()
    WORK.mkdir(exist_ok=True)
    path = "docs/snowrecon_us/sweetgrass/sweetgrass.json"
    if not (WORK / "sweetgrass.json").exists():
        (WORK / "sweetgrass.json").write_bytes(
            subprocess.check_output(["git", "show", SWEET_PIN + ":" + path], cwd=ROOT)
        )
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(discover, seeds()))
        list(pool.map(context, LAYERS))
    for r in seeds():
        shortlist(r)
    items = planned()
    (WORK / "all.json").write_text(json.dumps(items))
    # Recover the pinned five-section grid from verified COG windows if UsaA's
    # working raster is gone. Preserve the original signed route measurements.
    if not (WORK / "grid.npz").exists():
        source = load(WORK / "sweetgrass.json")
        g = sh.union_all(
            [sh.geometry.shape(q["geometry"]) for q in source["lots"].values()]
        )
        request = {
            "snowrecon_id": "grid",
            "lon": g.centroid.x,
            "geometry": sh.geometry.mapping(g),
        }
        (WORK / "grid.json").write_text(json.dumps(source["source"]["products"]))
        audit.WORK = WORK
        audit.guard = guard
        with (
            ThreadingHTTPServer(("127.0.0.1", 0), audit.Meter) as server,
            rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_MULTIRANGE="YES",
                GDAL_HTTP_MAX_RETRY="0",
                GDAL_HTTP_MULTIPLEX="NO",
            ),
        ):
            server.urls, server.sizes, server.failure = {}, {}, None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                info, grid = audit.window(request, server)
            finally:
                server.shutdown()
            if not grid or info["bounds"] != source["source"]["bounds"]:
                raise RuntimeError("shared grid unavailable")
            np.savez(WORK / "grid.npz", z=grid[0], t=tuple(grid[1]))
    acquire_lidar(items)
    process()
    acquire_lidar(list(rejected()), WORK / "old")
    prior_terrain()
    report()


if __name__ == "__main__":
    run()
