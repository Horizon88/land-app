"""Run 125. Four registry-lane towns on pinned whole MOJ lots."""

import argparse, csv, hashlib, io, json, os
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import numpy as np
import shapely as sh
from scipy.ndimage import distance_transform_edt
from rasterio.features import rasterize
from rasterio.transform import from_origin
import snowrecon_verified_fringe as base
from snowrecon_verified_fringe import (
    b,
    core,
    c,
    bst,
    lidar,
    mid,
    native,
    fringe,
    view,
    inputs,
    ROOT,
    require,
    previous,
)
import snowrecon_fewlot_furano as fu

TMP = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr125"))
TOWNS = dict(
    zip("夕張市 赤平市 美唄市 岩見沢市".split(), "01209 01218 01215 01210".split())
)
RULES = b.read("scripts/snowrecon_site_rules_v3.json")
LIMIT = RULES["sliver_review_max_width_m"]
PRODUCT = "docs/snowrecon_yubari_ring.json"


def setup():
    base.TMP = TMP
    TMP.mkdir(exist_ok=True)
    base.space()
    with patch.object(base, "TOWNS", TOWNS):
        pins = base.verify()
    return {k: pins[k] for k in TOWNS.values()}


original_cells = base.cells


def cells(name):
    lift = b.read(inputs.VIEW_FIRST)["lifts"]["furano"]["point"]
    zones = original_cells(name)
    for code, z in zones.items():
        p = b.cell(code).centroid
        z["km"] = core.hav_km((p.y, p.x), lift[::-1])
    return zones


def width(g):
    """Seed from half-metre EDT, refine with exact edge distances and check erosion."""
    if not g.area:
        return 0.0
    if g.geom_type != "Polygon":
        return max((width(p) for p in sh.get_parts(g) if p.area), default=0.0)
    x, y, X, Y = g.bounds
    # Maximum in a tiled raster can lie on a tile seam. Use the continuous
    # refinement below on the entire polygon, including those seams.
    lo = 0.0
    for i in range(0, int(np.ceil((X - x) * 2)), 1024):
        for j in range(0, int(np.ceil((Y - y) * 2)), 1024):
            w = min(1024, int(np.ceil((X - x) * 2)) - i)
            h = min(1024, int(np.ceil((Y - y) * 2)) - j)
            t = from_origin(x + i / 2, Y - j / 2, 0.5, 0.5)
            image = rasterize([g], out_shape=(h, w), transform=t)
            if not image.any():
                continue
            edt = distance_transform_edt(np.pad(image, 1))
            a, z = np.unravel_index(edt.argmax(), edt.shape)
            lo = max(
                lo,
                sh.Point(
                    t.c + t.a * (float(z) - 0.5), t.f + t.e * (float(a) - 0.5)
                ).distance(g.boundary),
            )
    radius = max(lo, base.width(g) / 2)
    # Keep the continuous measurement. Refine the threshold via negative
    # buffers, including overlaps narrower than one pixel.
    if radius > 0 and abs(radius - LIMIT / 2) < 0.002:
        a, bound = 0.0, max(X - x, Y - y)
        for _ in range(44):
            midpt = (a + bound) / 2
            if g.buffer(-midpt, quad_segs=128).is_empty:
                bound = midpt
            else:
                a = midpt
        if radius <= LIMIT / 2 and a > LIMIT / 2:
            radius = a
    # An open disc at the measured diameter should disappear at erosion
    # by its radius (up to the 0.5 mm radius tolerance of the refinement).
    eroded = g.buffer(-radius, quad_segs=32)
    if not eroded.is_empty:
        # Polygonal buffer arcs can leave artefacts. Only an interior
        # witness with a larger true edge distance contradicts the bound.
        point = eroded.representative_point()
        if g.contains(point):
            require(point.distance(g.boundary) <= radius + 0.0005, "width bound")
    return radius * 2


def intersections(g, env):
    idx, pistes, trees, roads = env
    clips = defaultdict(list)
    for kind, tree in trees.items():
        for i in tree.query(g, predicate="intersects"):
            clips[kind].append(g.intersection(tree.geometries[i]))
    for i in idx[3].query(g, predicate="intersects"):
        k, _, part = idx[2][i]
        if k != "name":
            clips[k].append(g.intersection(part))
    for i in pistes.query(g):
        part = pistes.geometries[i]
        if g.relate_pattern(part, "T********"):
            clips["ski"].append(g.intersection(part))
    return {k: sh.union_all(v) for k, v in clips.items()}


def describe(g, env):
    idx, pistes, trees, roads = env
    crs = core.local_crs(g)
    area = core.to_metres(g, crs).area
    land = b.status(g, idx)
    overlaps = {}
    blocks = []
    review = []
    for k, part in intersections(g, env).items():
        local = core.to_metres(part, crs)
        if not local.area and k != "ski":
            continue
        if not local.is_valid:
            local = sh.make_valid(local)
        w = width(local)
        overlaps[k] = [local.area, 100 * local.area / area, w]
        if (
            k in trees
            or k == "ski"
            or (
                land not in ("none", "notice")
                and (
                    k in ("OSM", "W09")
                    or b.land.LEVELS.get(k) in ("blocked", "unknown", "permit")
                )
            )
        ):
            (review if w <= LIMIT else blocks).append(k)
    if not blocks and not review and not b.filter_lots([g], *idx[:2])[0]:
        blocks.append("forest_hold")
    return dict(
        area=area,
        overlaps=overlaps,
        land=land,
        blocks=sorted(blocks),
        review=sorted(review),
        road=bool(len(roads.query(g, predicate="intersects"))),
    )


def inventory(name, pin, env):
    with patch.object(base, "describe", describe), patch.object(base, "cells", cells):
        parts, records = base.town_data(name, pin, env)
    keys = sorted(k for k, v in records.items() if not v["blocks"])
    print(name, len(records), len(keys), "clear or review", flush=True)
    graph = fu.graph(keys, {k: parts[k][0] for k in keys}, env[0][-1])
    return parts, records, graph


def candidates(records, graph):
    # A connected three-lot set above 3 ha has at least one member >=1 ha.
    # Grow from every such member. The edge graph also reconstructs all smaller sets.
    level = [(k,) for k in sorted(graph) if records[k]["area"] >= 10000]
    for n in range(1, 4):
        for group in level:
            if sum(records[k]["area"] for k in group) >= 30000:
                yield group
        if n < 3:
            level = fu.grow(level, graph)


def profile(g, cache):
    z, inside, m, *_ = b.terrain.elevation_grid(
        g, stitch=cache.stitch, allow_voids=True
    )
    vals = z[inside]
    if not vals.size:
        return {}
    if not np.isfinite(vals).all():
        return {"void": True}
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, m))))
    return dict(
        low=float(vals.min()),
        high=float(vals.max()),
        gentle=int(np.count_nonzero(inside & (slope >= 15) & (slope <= 25))),
    )


def coarse(name, items, env, cache):
    parts, records, graph = items
    sets = list(candidates(records, graph))
    print(name, len(sets), "sets", flush=True)
    zones = cells(name)
    if not graph:
        return dict(cells=zones, records=records, edges={}, rows=[])
    keys = sorted(graph)
    geoms = [parts[k][0] for k in keys]
    crs = core.local_crs(geoms[0])
    tree = env[3]
    extent = sh.box(*sh.total_bounds(geoms)).buffer(0.06)
    roads = sh.STRtree(core.to_metres(tree.geometries.take(tree.query(extent)), crs))
    for k, g in zip(keys, geoms):
        local = core.to_metres(g, crs)
        records[k]["near"] = local.distance(roads.geometries[roads.nearest(local)])
    rows = []
    t = dict(
        cells=zones,
        records=records,
        edges={k: sorted(v) for k, v in graph.items()},
        rows=rows,
    )
    for keys in sets:
        rows.append(evaluate_coarse(t, keys, parts, cache))
    print(name, Counter(x["gate"] for x in rows), flush=True)
    return t


def evaluate_coarse(t, keys, parts, cache):
    records = t["records"]
    dist = min(records[k]["near"] for k in keys)
    g = sh.union_all([parts[k][0] for k in keys])
    area = core.to_metres(g, core.local_crs(g)).area
    row = dict(
        lots=list(keys),
        area=area,
        near=dist,
        review=[k for k in keys if records[k]["review"]],
    )
    if area < 30000:
        gate = "area"
    elif dist > 1500:
        gate = "coarse_road"
    else:
        for k in keys:
            if "profile" not in records[k]:
                records[k]["profile"] = profile(parts[k][0], cache)
        profiles = [records[k]["profile"] for k in keys]
        vals = [p for p in profiles if p.get("high") is not None]
        relief = None
        if vals and not any(p.get("void") for p in profiles):
            relief = float(
                np.float32(max(p["high"] for p in vals) - min(p["low"] for p in vals))
            )
        if relief is None or relief >= 140:
            with patch.object(b.scan, "mosaic", cache.stitch):
                relief, _ = c.coarse(g)
        row["relief"] = relief
        gate = (
            "void" if relief is None else "coarse_relief" if relief < 150 else "native"
        )
    row["gate"] = gate
    return row


class Terrain(view.Terrain):
    """Allow the standard DEM10B fill of z15 voids, only from GSI."""

    @lru_cache(256)
    def tile(self, z, x, y):
        import re

        key = f"{z}-{x}-{y}.png"
        if z == 14 and not any(
            (p / key).is_file() for p in (self.path, view.ORIGINAL, b.routes.CACHE)
        ):
            base.space()
            with patch.object(
                previous,
                "COARSE",
                re.compile(
                    r"https://cyberjapandata\.gsi\.go\.jp/xyz/dem_png/14/[0-9]+/[0-9]+\.png"
                ),
            ):
                raw = fringe.download(
                    b.lidar.dem.GSI.format(layer="dem_png", z=z, x=x, y=y)
                )
            (self.path / key).write_bytes(raw)
        return super().tile(z, x, y)


def grow(t, parts, cache):
    rows = t["rows"]
    records = t["records"]

    def levels(k):
        if "profile" not in records[k]:
            records[k]["profile"] = profile(parts[k][0], cache)
        return records[k]["profile"]

    seen = {tuple(x["lots"]) for x in rows}
    seeds = [x for x in rows if (x.get("relief") or 0) >= 140]
    for x in sorted(rows, key=lambda x: (-(x.get("relief") or 0), base.order(t, x)))[
        :5
    ]:
        if x not in seeds:
            seeds.append(x)
    groups = {tuple(x["lots"]) for x in seeds}
    for x in seeds:
        x["seed"] = True
    for n in range(1, RULES["site_lots_max"]):
        for group in sorted(g for g in groups if len(g) == n):
            adjacent = sorted(set().union(*(t["edges"][k] for k in group)) - set(group))
            good = [k for k in adjacent if "high" in levels(k)]
            vals = [levels(k) for k in group if "high" in levels(k)]
            choices = {}
            if good and vals:
                top = max(good, key=lambda k: levels(k)["high"])
                low = min(good, key=lambda k: levels(k)["low"])
                gentle = max(good, key=lambda k: levels(k)["gentle"])
                if levels(top)["high"] > max(v["high"] for v in vals):
                    choices["upper"] = top
                if levels(low)["low"] < min(v["low"] for v in vals):
                    choices["base"] = low
                if levels(gentle)["gentle"]:
                    choices["return"] = gentle
            if adjacent:
                road = min(adjacent, key=lambda k: records[k]["near"])
                if records[road]["near"] < min(records[k]["near"] for k in group):
                    choices["road"] = road
            for k in sorted(set(choices.values())):
                added = tuple(sorted((*group, k)))
                groups.add(added)
                if len(added) <= 3 or added in seen:
                    continue
                seen.add(added)
                row = evaluate_coarse(t, added, parts, cache)
                row["growth"] = dict(
                    added=k, roles=[role for role, v in choices.items() if v == k]
                )
                rows.append(row)
    print(
        "growth",
        len(seeds),
        Counter(x["gate"] for x in rows if "growth" in x),
        flush=True,
    )


def native_screen(name, t, budget, pin):
    with patch.object(base, "TOWNS", TOWNS):
        base.screen({name: t}, {TOWNS[name]: pin}, budget)
    for x in t["rows"]:
        if x["gate"] == "missing":
            x["gate"] = "dem1a_pending"


PINNED = {
    "furano_verified": (
        "d16afce781d0daea49437c767fc1a3a67828620c",
        "6fe520f6847b54cb240df8859cb309d65c6a7d8406ee69713937741d1314733f",
    ),
    "sapporo_verified": (
        "2399ffa89ccae4f431de3d100961af5243bee22e",
        "3d51184223a187376a367399867c58d578dc131c4be25ce8db70cddf09c7a413",
    ),
}


def prior():
    import subprocess

    out = {}
    for name, (rev, pin) in PINNED.items():
        filename = "docs/snowrecon_" + name + ".json"
        p = ROOT / filename
        raw = (
            p.read_bytes()
            if p.exists() and view.digest(p) == pin
            else subprocess.check_output(
                ["git", "--no-lazy-fetch", "show", rev + ":" + filename], cwd=ROOT
            )
        )
        require(hashlib.sha256(raw).hexdigest() == pin, "prior revision")
        out[name] = json.loads(raw)
    out["verified_fringe"] = b.read(inputs.VERIFIED_FRINGE)
    out["sweetgrass_niseko"] = b.read(inputs.SWEETGRASS_NISEKO)
    return out


def rejudge(old):
    # Run 121 measured these whole-lot elevations even when blocked before assembly.
    parcels = old["sweetgrass_niseko"]["parcels"]
    blocked = {
        k: v
        for k, v in parcels.items()
        if set(v["classes"]) - {"clearable", "verify-doyu"}
        and v.get("coverage_ratio") == 1
    }
    shapes = {k: sh.geometry.shape(v["geometry"]) for k, v in blocked.items()}
    mask = sh.union_all([g.envelope.buffer(0.005) for g in shapes.values()])
    forest = bst.forest
    with patch.object(b.scan, "road_index", lambda: sh.STRtree([])):
        idx = b.layers(mask)
    trees = {
        k: sh.STRtree(
            forest.load_kind(
                b.japan.CACHE / forest.ZIPS["Hokkaido"], k, mask, simplify=False
            )
        )
        for k in ("kokuyu", "hoan")
    }
    trees["farm"] = idx[1]
    # The original ski screen must be negative to use this overlap-only replay.
    env = idx, sh.STRtree([]), trees, sh.STRtree([])
    rows = {}
    registry = {p["sha256"] for p in b.read("scripts/snowrecon_moj2026.json")}
    for k, g in shapes.items():
        v = blocked[k]
        require(
            c.digest(g) == k
            and v["archive_sha256"] in registry
            and "ski area" not in v["classes"],
            "Run 121 source",
        )
        row = describe(g, env)
        row.update(
            town=v["town"],
            lot=k,
            archive=v["archive_sha256"],
            geometry=v["geometry"],
            low=v["min_m"],
            high=v["max_m"],
            source=317,
        )
        row["status"] = (
            "sliver_review" if row["review"] and not row["blocks"] else "fail"
        )
        rows[k] = row
    # Independently retain non-overlap holds in the earlier measured sets.
    holds = []
    for pr, source in [(323, "verified_fringe"), (331, "furano_verified")]:
        for town, t in old[source]["towns"].items():
            for x in t["rows"]:
                if "median" not in x:
                    continue
                members = [
                    k
                    for k in x["lots"]
                    if t["records"][k].get("review") or t["records"][k]["blocks"]
                ]
                if not members:
                    continue
                require(
                    x["gate"] in ("return", "road"),
                    "additional overlap-only case requires review",
                )
                holds.append(
                    dict(
                        source=pr,
                        town=town,
                        lots=x["lots"],
                        gate=x["gate"],
                        measurements={
                            k: x[k]
                            for k in (
                                "median",
                                "p25",
                                "graded_3m",
                                "graded_5m",
                                "road_m",
                                "relief_1a",
                            )
                            if k in x
                        },
                    )
                )
    return dict(
        parcels=rows,
        other_holds=holds,
        incomplete={
            k: v["coverage_ratio"]
            for k, v in parcels.items()
            if set(v["classes"]) - {"clearable", "verify-doyu"}
            and v.get("coverage_ratio") != 1
        },
    )


def decide(r, g, env, budget, route=bst.cat_route):
    from snowrecon_restation import nearest

    routes = r.pop("paths")
    mask = r.pop("mask", None)
    crs = core.local_crs(g)
    road_m, road = b.access(r["low"], env[3])
    if road_m is not None and road_m > 1000 and r["mode"] == "natural":
        station = nearest(lidar.stations(g), env[3])
        if station:
            (road_m, road), chosen = station
            r["low"] = chosen["point"]
    r["point"] = r["low"]
    r["paths"] = {k: sh.geometry.mapping(v) for k, v in routes.items()}
    if road is None:
        return "road_missing"
    r.update(road_m=road_m, road=road)
    if road_m > 1000:
        return "road"
    name = r["town"]
    version = "v1"

    def floor(source):
        return b.floor(
            name,
            r["low"],
            region="Kamikawa",
            version=version,
            source=source,
        )

    if floor("G02-22") != "pass":
        version = "v2"
    r["version"] = version
    r["floor"] = floor("G02-22")
    if r["floor"] != "pass":
        return "snow"
    budget.missing.clear()
    if not budget.reserve(c.tiles(bst.cat_window(road, r["top"], crs)), 0):
        r["missing"] = sorted(budget.missing)
        return "dem1a_pending"
    cat = route(tuple(road), tuple(r["top"]), crs)
    if not cat or not cat["feasible"] or cat["max_grade"] > 25:
        return "cat"
    routes["cat"] = sh.LineString(cat["path"])
    r.update(
        cat=True,
        cat_grade=cat["max_grade"],
        paths={k: sh.geometry.mapping(v) for k, v in routes.items()},
    )
    if mask is not None:
        require(not mask.is_empty, "empty mask")
        r["avoidance"] = base.avoid(
            mask, {k: core.to_metres(v, crs) for k, v in routes.items()}
        )
        r["steep_mask"] = sh.geometry.mapping(core.from_metres(mask, crs))
        if r["avoidance"]["verdict"] == "fail":
            return "steep"
    grid, dst, _ = lidar.resample(g, *lidar.surface(g)[:2], 3)
    lift = bst.lift_line(core.to_metres(g, crs), grid, dst, crs, road)
    r["tbar"] = bool(lift and g.covers(lift[1]))
    if r["tbar"]:
        r["lift"] = sh.geometry.mapping(lift[1])
    needs = fringe.resume.needs(r["mode"] == "natural", r["tbar"], None, True)
    r["both"] = floor("G02-12") == "pass"
    if r["both"]:
        needs.remove("mesh_src=G02-22")
    if version == "v2":
        needs.append("Kamikawa v2")
    if r["miss"]:
        needs.append("discretion")
    r.update(
        fringe.resume.efficiency(
            cat,
            r["median"]
            if r["mode"] == "natural"
            else min(r["graded_3m"], r["graded_5m"]),
        )
    )
    r["needs"] = needs
    return "eligible"


def targets():
    import osmium

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    require(
        view.digest(path)
        == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"],
        "OSM pin",
    )
    result = {
        "furano": b.read(inputs.FURANO_FOLLOWUP)["targets"]["furano"],
        "tokachidake": b.read(inputs.FURANO_FOLLOWUP)["targets"]["tokachidake"],
    }
    names = {"夕張岳": "yubari", "芦別岳": "ashibetsu"}
    nodes = {}
    for n in (
        osmium.FileProcessor(str(path))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
        .with_filter(osmium.filter.TagFilter(("natural", "peak")))
    ):
        name = n.tags.get("name")
        if name not in names:
            continue
        k = names[name]
        require(k not in result, "ambiguous peak")
        nodes[k] = n.id
        result[k] = [n.location.lon, n.location.lat, float(n.tags["ele"])]
    require(len(nodes) == 2, "OSM peaks")
    return result, nodes


def getting_there(g, table, key):
    """Use #322's selected destinations for this footprint, never a global shortlist."""
    import snowrecon_access as access

    xy = access.origin(sh.geometry.mapping(g))
    row = table["plots"][key]
    result = {}
    for category, slot in zip(
        ("strip", "public", "airline", "major", "centre", "50k", "100k"),
        (0, 1, 3, 5, 6, 9, 10),
    ):
        point = table["points"][row[2 * slot]]
        km = access.distance(xy, point[-2:])
        require(abs(km - row[2 * slot + 1] / 10) < 0.051, "access origin drift")
        result[category] = [point[1 if slot < 6 else 0], km]
    return result


def refresh_access(d, source_dir):
    """Rebuild all evidence selections from hash-checked airfield and census pools."""
    import snowrecon_access as access

    access.sources(source_dir)
    shapes = {k: v["geometry"] for k, v in d["boundaries"].items()}
    for t in d["towns"].values():
        for x in t.get("rows", []):
            if x["lots"] in t["closest"]:
                shapes[x["id"]] = sh.geometry.mapping(sh.union_all(
                    [sh.geometry.shape(d["shapes"][k]) for k in x["lots"]]
                ))
    shapes.update({x["id"]: x["geometry"] for x in configurations(d)})
    rows = [[k, None, None, geom] for k, geom in shapes.items()]
    full = access.build(source_dir, [("yubari-ring", rows)])
    d["access_evidence"] = full
    d["travel"] = {}
    for k, geom in shapes.items():
        travel = getting_there(sh.geometry.shape(geom), full, k)
        if k in d["boundaries"]:
            d["boundaries"][k]["travel"] = travel
        elif k not in d["sites"]:
            d["travel"][k] = travel
    for x in configurations(d):
        x["travel"] = getting_there(sh.geometry.shape(x["geometry"]), full, x["id"])
        if any(x["lots"] in t.get("closest", []) for t in d["towns"].values()):
            d["travel"][x["id"]] = x["travel"]


def rank(x):
    return (
        len(x["lots"]),
        len(x["needs"]),
        bool(x["review"]),
        bool(x.get("avoidance")),
        -len(x["view"]["clear"]),
        not x["both"],
        x["km"],
        x["cat_km_per_100m"],
        x["road_m"],
        x["id"],
    )


def shortfalls(x):
    out = {}
    for field, limit in [
        ("relief", 150),
        ("relief_1a", 150),
        ("median", 150),
        ("p25", 135),
        ("graded_3m", 150),
        ("graded_5m", 150),
        ("near", 1500),
        ("road_m", 1000),
    ]:
        v = x.get(field)
        if v is None:
            continue
        road = field in ("near", "road_m")
        delta = v - limit if road else limit - v
        if 0 < delta <= (100 if road else 10):
            out[field] = delta
    return out


def status(x):
    if x["review"]:
        return "sliver_review"
    if x["gate"] == "eligible":
        if x.get("avoidance"):
            return "steep_warning"
        if x.get("miss"):
            return "discretion"
        return "conditional" if x["needs"] else "pass"
    return "near_miss" if x["shortfalls"] else "fail"


def closest(x):
    relief = x.get("relief_1a") or x.get("relief") or 0
    deficit = max(0, 150 - relief)
    if x.get("median") is not None:
        deficit = max(
            deficit,
            min(
                max(150 - x["median"], 135 - x["p25"]),
                150 - min(x.get("graded_3m") or 0, x.get("graded_5m") or 0),
            ),
        )
    return deficit, -relief, x["near"], len(x["lots"]), x["lots"]


def finish(name, pin, t, env, budget, d, excluded, rays):
    parts = list(base.restore(pin))
    index = {c.digest(v[0]): v for v in parts}
    candidates = []
    pending = {}
    route = lru_cache(128)(bst.cat_route)
    for x in t["rows"]:
        if x["gate"] == "native":
            g = sh.union_all([index[k][0] for k in x["lots"]])
            x.update(town=name, id=c.digest(g)[:12])
            with (
                patch.object(lidar, "load", budget.load),
                patch.object(lidar, "prefetch", lambda g: None),
            ):
                x["gate"] = decide(x, g, env, budget, route)
            if x["gate"] == "eligible":
                if c.digest(g) in excluded or x["id"] in excluded:
                    x["gate"] = "existing"
                else:
                    if x["review"]:
                        x["gate"] = "sliver_review"
                    pending.update({k: index[k] for k in x["lots"]})
        x["shortfalls"] = shortfalls(x)
        x["status"] = status(x)
    if pending:
        require(mid.audit(list(pending.values())), "whole-lot audit")
    picks = sorted([x for x in t["rows"] if x["gate"] != "eligible"], key=closest)[:5]
    t["closest"] = [x["lots"] for x in picks]
    for x in t["rows"]:
        if not (
            x.get("seed")
            or x.get("growth")
            or x.get("shortfalls")
            or x.get("mode")
            or x in picks
        ):
            continue
        candidates.append(x)
        keys = x["lots"]
        g = sh.union_all([index[k][0] for k in keys])
        x.update(id=c.digest(g)[:12], town=name)
        if x["gate"] not in ("eligible", "sliver_review"):
            continue
        x.update(
            audit=True,
            refs=[index[k][1] for k in keys],
            geometry=sh.geometry.mapping(g),
            roles={},
        )
        for k in keys:
            geom = index[k][0]
            roles = ["base"]
            if geom.covers(sh.Point(x["top"])):
                roles.append("upper")
            if geom.covers(sh.Point(x["point"])):
                roles.append("station")
            if any(
                j != "cat" and geom.intersects(sh.geometry.shape(path))
                for j, path in x["paths"].items()
            ):
                roles.append("return")
            if t["records"][k]["road"]:
                roles.append("road")
            x["roles"][k] = roles
        x["km"] = core.hav_km(x["point"][::-1], d["furano"]["point"][::-1])

        def load(a, z, zoom):
            if f"{zoom}/{a}/{z}" in budget.verified:
                return budget.load(a, z, zoom)

        x["view"] = previous.old.viewpoints(g, load, rays, d["targets"])
        d["sites"].append(x)
    # One directed neighbour table per lot, including sub-threshold shared edges.
    lots = sorted(set(k for x in candidates for k in x["lots"]))
    tests = [dict(lots=[k]) for k in lots]
    with patch.object(base, "describe", describe):
        d["adjacent"].update(base.neighbours(tests, parts, env, d["shapes"]))
    t["adjoining"] = {
        k: {v: edge[k] for v, edge in x["adjacent"].items()}
        for k, x in zip(lots, tests)
    }
    t["census"] = {
        str(i): dict(Counter(x["status"] for x in t["rows"] if len(x["lots"]) == i))
        for i in range(1, 6)
    }
    t["status"] = "screened" if t["records"] else "coverage_gap"
    print(name, Counter(x["gate"] for x in t["rows"]), flush=True)


def annotate(d, old):
    """Draw the actual overlap, even on standalone held parcels, and label by source lot."""
    wanted = {
        k: v
        for t in d["towns"].values()
        for k, v in t.get("records", {}).items()
        if v["review"]
    }
    replay = {k: v for k, v in d["rejudged"]["parcels"].items() if v["review"]}
    names = set(TOWNS) | {v["town"] for v in replay.values()}
    with patch.object(base, "TOWNS", dict.fromkeys(names)):
        env = base.layers()
    details = {}

    def store(k, g, ref, v):
        clips = intersections(g, env)
        details[k] = dict(
            ref={field: ref[field] for field in ["所在", "地番"]},
            geometry=sh.geometry.mapping(g),
            clips={kind: sh.geometry.mapping(clips[kind]) for kind in v["review"]},
        )

    for k, v in replay.items():
        store(
            k,
            sh.geometry.shape(v["geometry"]),
            old["sweetgrass_niseko"]["parcels"][k],
            v,
        )
    for name, t in d["towns"].items():
        if not t.get("records"):
            continue
        for g, p, _ in base.restore(d["archives"][TOWNS[name]]):
            k = c.digest(g)
            if k in wanted:
                store(k, g, p, wanted[k])
    require(set(details) == set(wanted) | set(replay), "review geometry")
    return details


def run(limit):
    pins = setup()
    old = prior()
    listed = {
        m["name"]
        for district in b.read(inputs.DOYU_TABLE)["districts"].values()
        for m in district["municipalities"]
    }
    require(set(TOWNS) <= listed, "registry lane drift")
    budget = mid.Budget(TMP, limit)
    with native.guarded(), patch.object(view, "space", base.space):
        ok = base.preflight(budget)
        peaks, nodes = targets()
        backup = rejudge(old)
    d = dict(
        archives=pins,
        towns={},
        rules=RULES,
        preflight=ok,
        manifest=budget.manifest,
        controls=sorted(budget.controls),
        prior=PINNED,
        rejudged=backup,
        sites=[],
        adjacent={},
        shapes={},
        targets=peaks,
        nodes=nodes,
        furano=b.read(inputs.VIEW_FIRST)["lifts"]["furano"],
    )
    excluded = {
        x["id"]
        for doc in old.values()
        for x in doc.get("sites", [])
        if isinstance(x, dict) and "id" in x
    }
    excluded.update(
        x for doc in old.values() for x in doc.get("sites", []) if isinstance(x, str)
    )
    if ok:
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(base.stage, [p for p in pins.values() if p["match"]]))
    with (
        native.guarded(),
        patch.object(view, "space", base.space),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
        patch.object(base, "TOWNS", TOWNS),
    ):
        cache = Terrain(TMP)
        rays = Terrain(TMP)
        if ok:
            env = base.layers()
        for name, code in TOWNS.items():
            base.space()
            pin = pins[code]
            if not ok or not pin["match"]:
                d["towns"][name] = dict(
                    cells=cells(name),
                    status="archive_unavailable"
                    if not pin["match"]
                    else "dem1a_pending",
                )
                continue
            items = inventory(name, pin, env)
            t = coarse(name, items, env, cache)
            grow(t, items[0], cache)
            native_screen(name, t, budget, pin)
            finish(name, pin, t, env, budget, d, excluded, rays)
            d["towns"][name] = t
        d.update(
            coarse=cache.pins, rays=rays.pins, downloaded=sorted(budget.downloaded)
        )
    with native.guarded():
        d["boundaries"] = annotate(d, old)
    d["sites"] = [x["id"] for x in sorted(d["sites"], key=rank)]
    return d


def configurations(d):
    byid = {
        x["id"]: x
        for t in d["towns"].values()
        for x in t.get("rows", [])
        if x["gate"] in ("eligible", "sliver_review")
    }
    return [byid[k] for k in d["sites"]]


def text_csv(rows):
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


def packet(d):
    rows = [
        "lot_count lane town outline hash 所在 地番 area_m2 archive_sha256 needs".split()
    ]
    for x in configurations(d):
        if (
            x["gate"] != "eligible"
            or not x["audit"]
            or x["review"]
            or x.get("avoidance")
            or x.get("miss")
        ):
            continue
        for k, p in zip(x["lots"], x["refs"]):
            rows.append(
                [
                    len(x["lots"]),
                    "verify-doyu",
                    x["town"],
                    x["id"],
                    k,
                    p["所在"],
                    p["地番"],
                    d["towns"][x["town"]]["records"][k]["area"],
                    d["archives"][TOWNS[x["town"]]]["sha256"],
                    "+".join(x["needs"]),
                ]
            )
    return text_csv(rows)


def reviews(d):
    rows = [
        "source town status lot_or_set layer area_m2 percent max_width_m reason".split()
    ]

    def append(source, name, k, v):
        if v["review"] and not v["blocks"]:
            for kind in v["review"]:
                rows.append(
                    [
                        source,
                        name,
                        "sliver_review",
                        k,
                        kind,
                        *v["overlaps"][kind],
                        "boundary verification required",
                    ]
                )

    for name in TOWNS:
        t = d["towns"][name]
        for k, v in sorted(t.get("records", {}).items()):
            append(125, name, k, v)
        for x in t.get("rows", []):
            if x.get("avoidance", {}).get("verdict") == "steep_warning":
                rows.append(
                    [
                        125,
                        name,
                        "steep_warning",
                        x["id"],
                        "steep",
                        x["avoidance"]["area_m2"],
                        "",
                        "",
                        fringe.encode(x["avoidance"]["paths"]).strip(),
                    ]
                )
            if x["gate"] == "sliver_review":
                for k in x["review"]:
                    v = t["records"][k]
                    for kind in v["review"]:
                        rows.append(
                            [
                                125,
                                name,
                                "sliver_review",
                                x["id"],
                                kind,
                                *v["overlaps"][kind],
                                k,
                            ]
                        )
    for k, v in sorted(d["rejudged"]["parcels"].items()):
        append(317, v["town"], k, v)
    return text_csv(rows)


def ledger(d):
    fields = (
        "area near relief relief_1a median p25 graded_3m graded_5m road_m steep".split()
    )
    rows = [["town", "lot_count", "lots", "gate", "status", *fields, "shortfalls_m"]]
    for name in TOWNS:
        t = d["towns"][name]
        for x in t.get("rows", []):
            rows.append(
                [
                    name,
                    len(x["lots"]),
                    "+".join(x["lots"]),
                    x["gate"],
                    x["status"],
                    *[x.get(k) for k in fields],
                    fringe.encode(x["shortfalls"]).strip(),
                ]
            )
    return text_csv(rows)


def pack(d):
    """Lossless indices into sorted whole-lot hashes and shared missing tile lists."""
    result = dict(d, towns={})
    for name, t in d["towns"].items():
        result["towns"][name] = t
        if "records" not in t:
            continue
        ix = {k: i for i, k in enumerate(sorted(t["records"]))}
        edges = {
            str(ix[k]): [ix[v] for v in values] for k, values in t["edges"].items()
        }
        missing = {}
        rows = []
        for x in t["rows"]:
            row = dict(
                x, lots=[ix[k] for k in x["lots"]], review=[ix[k] for k in x["review"]]
            )
            if "missing" in row:
                seq = tuple(row["missing"])
                row["missing"] = missing.setdefault(seq, len(missing))
            rows.append(row)
        result["towns"][name] = dict(
            t, edges=edges, missing_tiles=list(missing), rows=rows
        )
    return result


def unpack(data):
    d = dict(data, towns={})
    for name, t in data["towns"].items():
        d["towns"][name] = t
        if "records" not in t:
            continue
        keys = sorted(t["records"])
        rows = []
        for x in t["rows"]:
            row = dict(
                x,
                lots=[keys[i] for i in x["lots"]],
                review=[keys[i] for i in x["review"]],
            )
            if "missing" in row:
                row["missing"] = list(t["missing_tiles"][row["missing"]])
            rows.append(row)
        d["towns"][name] = dict(
            t,
            rows=rows,
            edges={keys[int(i)]: [keys[j] for j in v] for i, v in t["edges"].items()},
        )
        d["towns"][name].pop("missing_tiles")
    return d


def decorate(d):
    """Public lot references and access evidence for the map selections."""
    d["order"] = list(TOWNS)
    d["labels"] = {}
    refresh_access(d, Path(os.environ["SNOWRECON_ACCESS_SOURCES"]))
    for name, t in d["towns"].items():
        wanted = {k for lots in t.get("closest", []) for k in lots}
        if not wanted:
            continue
        for g, ref, _ in base.restore(d["archives"][TOWNS[name]]):
            k = c.digest(g)
            if k in wanted:
                d["labels"][k] = ref
        require(wanted <= d["labels"].keys(), "closest lot references")


def overlap_groups(rows):
    """Connected by shared whole lots. These are not title groupings."""
    groups = []
    for row in rows:
        members = set(row["lots"])
        ids = {row["id"]}
        keep = []
        for lots, configurations_in_group in groups:
            if lots & members:
                members.update(lots)
                ids.update(configurations_in_group)
            else:
                keep.append((lots, configurations_in_group))
        groups = keep + [(members, ids)]
    order = {row["id"]: i for i, row in enumerate(rows)}
    return sorted(
        [sorted(ids, key=order.get) for _, ids in groups], key=lambda ids: order[ids[0]]
    )


def cards(d):
    """Route and parcel subset for Plot Swipe, without the survey census."""
    rows = configurations(d)
    members = {k for x in rows for k in x["lots"]}
    towns = {}
    wanted = set(members)
    for name, t in d["towns"].items():
        sites = [x for x in rows if x["town"] == name]
        if not sites:
            continue
        keys = {k for x in sites for k in x["lots"]}
        adj = {k: t["adjoining"][k] for k in keys}
        for v in adj.values():
            wanted.update(v)
        towns[name] = dict(
            rows=sites, adjoining=adj, records={k: t["records"][k] for k in keys}
        )
    return dict(
        towns=towns, sites=d["sites"], shapes={k: d["shapes"][k] for k in wanted}
    )


def publish(d):
    decorate(d)
    write_products(d)


def write_products(d):
    d["overlap_groups"] = overlap_groups(configurations(d))
    base.space()
    for suffix, fn in [("", packet), ("_review", reviews), ("_ledger", ledger)]:
        (ROOT / f"data/snowrecon_yubari_ring{suffix}.csv").write_text(fn(d))
    (ROOT / PRODUCT).write_text(fringe.encode(inputs.stamped(PRODUCT, pack(d))))
    deck = inputs.YUBARI_RING_CARDS
    (ROOT / deck).write_text(fringe.encode(inputs.stamped(deck, cards(d))))
    print(
        len(d["sites"]),
        "sites",
        len(d["downloaded"]),
        "new keys",
        len(d["manifest"]),
        "manifest",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--towns", choices=[",".join(TOWNS)], required=True)
    parser.add_argument("--max-new-tiles", type=int, default=6000)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 6000, "tile cap")
    publish(run(args.max_new_tiles))
