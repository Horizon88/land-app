"""Run 123. Furano AMX audit and pinned MOJ growth. Adapted from Run 122 (33854837)."""

from snowrecon_batch import core, lidar, terrain
from snowrecon_niseko_midlot import hb
import snowrecon_route_layers as rl
from concurrent.futures import ProcessPoolExecutor
import argparse, csv, hashlib, io, json, os, shutil
from collections import Counter, defaultdict
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import numpy as np
import shapely as sh
import snowrecon_niseko_midlot as mid
from snowrecon_niseko_midlot import (
    ROOT,
    b,
    bst,
    c,
    inputs,
    view,
    native,
    previous,
    ring,
    fringe,
    require,
)
import snowrecon_handoff_audit as audit

TOWNS = dict(
    zip(
        "美瑛町 上富良野町 中富良野町 南富良野町 占冠村 新得町".split(),
        "01459 01460 01461 01462 01463 01636".split(),
    )
)
CACHE = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj"))
TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr123"))
RULES = {
    "steep": "warn_if_cat_and_one_return_avoid",
    "steep_touch": "enters_steep_cell",
    "steep_buffer_m": 0,
    "site_lots_preferred": 3,
    "site_lots_max": 5,
    "source": "Edmund 2026-12-30 Sweet Grass lesson, refined",
}


def space():
    require(shutil.disk_usage("/").free > 3 * 1024**3, "3 GiB floor")
    require(
        sum(p.stat().st_size for p in TMP.rglob("*") if p.is_file()) < 2 * 1024**3,
        "scratch cap",
    )


def verify():
    pins = {}
    for rec in b.read("scripts/snowrecon_moj2026.json"):
        name = Path(rec["url"]).name
        code = name[:5]
        if code not in TOWNS.values():
            continue
        path = CACHE / name
        actual = view.digest(path) if path.is_file() else None
        pins[code] = dict(
            filename=name,
            sha256=rec["sha256"],
            match=actual == rec["sha256"],
            actual=actual,
        )
    require(set(pins) == set(TOWNS.values()), "missing archive pin")
    return pins


def stage(pin):
    space()
    require(pin["match"], "archive_unavailable")
    path = CACHE / pin["filename"]
    require(view.digest(path) == pin["sha256"], "archive changed")
    dest = TMP / pin["sha256"]
    with native.guarded(), dest.open("w") as f:
        for i, (g, ref) in enumerate(b.whole_lots(fringe.stream(path))):
            if i % 5000 == 0:
                space()
            f.write(
                json.dumps(
                    [sh.to_wkb(g, hex=True), ref["所在"], ref["地番"]],
                    ensure_ascii=False,
                )
                + "\n"
            )
    print(pin["filename"], i + 1, flush=True)


def restore(pin):
    require(pin["match"], "archive_unavailable")
    with (TMP / pin["sha256"]).open() as f:
        for line in f:
            w, place, num = json.loads(line)
            yield sh.from_wkb(w), {"所在": place, "地番": num}, pin["sha256"]


@lru_cache(None)
def destinations():
    import osmium

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    require(view.digest(path) == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"], "OSM")
    out = {}
    for item in (
        osmium.FileProcessor(path)
        .with_locations()
        .with_filter(osmium.filter.KeyFilter("natural", "aerialway"))
    ):
        if item.is_node() and item.tags.get("name") == "トマム山" and item.tags.get("ele"):
            out["peak"] = [item.location.lon, item.location.lat, float(item.tags["ele"])]
            out["node"] = item.id
        if item.is_way() and item.tags.get("name") == "トマムエキスペレス":
            out["ends"] = [[n.lon, n.lat] for n in [item.nodes[0], item.nodes[-1]]]
            out["way"] = item.id
    out["furano"] = b.read(inputs.VIEW_FIRST)["lifts"]["furano"]["point"]
    if "ends" in out:
        cache = view.Terrain(TMP)
        heights = [core.elev_at(*point, loader=cache.tile) for point in out["ends"]]
        out.update(heights=heights, pins=cache.pins)
        if None not in heights:
            out["tomamu"] = out["ends"][int(np.argmin(heights))]
    return out


def km(name, point):
    lifts = destinations()
    return min(
        core.hav_km(point[::-1], lifts[k][::-1])
        for k in ("furano", "tomamu")
        if k == "furano" or (name == "新得町" and k in lifts)
    )


@lru_cache(None)
def cells(name):
    floor = b.read(inputs.FLOOR_CURRENCY)
    result = {}
    for code, v in floor["cells"].items():
        if v[0] != name or "pass" not in (v[5], v[8]):
            continue
        fit = floor["regions"][v[1]]["G02-22"]
        threshold = (
            fit["mesh_cm_star"] + fit["mesh_se_cm"]
            if v[5] == "pass"
            else sum(fit["floor_v2"][k] for k in ("threshold", "se"))
        )
        p = b.cell(code).centroid
        result[code] = dict(
            version="v1" if v[5] == "pass" else "v2",
            margin=v[3] - threshold,
            km=km(name, [p.x, p.y]),
        )
    return result


def preflight(budget):
    controls = b.read(inputs.FEWLOT_FURANO)["controls"]
    budget.controls = set(controls)
    try:
        budget.acquire(budget.controls)
    except (OSError, RuntimeError):
        space()
        return False
    return all(budget.verified.get(k) == v for k, v in controls.items())


def layers():
    with patch.object(ring, "TOWNS", list(TOWNS)):
        bounds = ring.boundaries()
    idx, pistes, roads, pins = ring.layers(bounds)
    require(pins == b.read(inputs.VIEW_FIRST)["roads"], "road manifest")
    mask = sh.union_all([g.envelope.buffer(0.04) for g in bounds.values()])
    forest = bst.forest
    trees = {
        k: sh.STRtree(forest.load_kind(b.japan.CACHE / forest.ZIPS["Hokkaido"], k, mask, simplify=False))
        for k in ("kokuyu", "hoan")
    }
    trees["farm"] = idx[1]
    return idx, pistes, trees, b.scan.combined_roads(idx[4], roads[1])


# Run 122 (faefc9d2), measured in the local projected CRS.
def width(clip):
    """Largest inscribed diameter per component. Polylabel bound of 0.5 mm in radius."""
    best = 0.0
    for p in sh.get_parts(clip):
        if not p.area:
            continue
        if p.geom_type != "Polygon":
            best = max(best, width(p) / 2)
            continue
        boundary = p.boundary
        sh.prepare(p)
        best = max(best, p.representative_point().distance(boundary))
        x, y, X, Y = p.bounds
        h = max(X - x, Y - y) / 2
        centres = np.array([[(x + X) / 2, (y + Y) / 2]])
        while len(centres):
            points = sh.points(centres)
            dist = sh.distance(points, boundary)
            signed = np.where(sh.contains(p, points), dist, -dist)
            best = max(best, float(signed.max()))
            # Distance is 1-Lipschitz. Discard squares that cannot improve the bound.
            centres = centres[signed + np.sqrt(2) * h > best + 0.0005]
            h /= 2
            centres = (centres[:, None, :] + h * np.array([[-1, -1], [-1, 1], [1, -1], [1, 1]])).reshape(
                -1, 2
            )
    return 2 * best


def describe(g, env):
    idx, pistes, trees, roads = env
    crs = b.core.local_crs(g)
    area = b.core.to_metres(g, crs).area
    limits = defaultdict(list)
    for kind, tree in trees.items():
        for i in tree.query(g, predicate="intersects"):
            limits[kind].append(tree.geometries[i])
    for i in idx[3].query(g, predicate="intersects"):
        kind, _, geo = idx[2][i]
        if kind != "name":
            limits[kind].append(geo)
    ski = b.ski_overlap(g, pistes)
    ski_length = 0
    if ski:
        for i in pistes.query(g, predicate="intersects"):
            piste = pistes.geometries[i]
            if piste.area:
                limits["ski"].append(piste)
            else:
                ski_length += core.to_metres(g.intersection(piste), crs).length
    overlaps = {}
    slivers = {}
    for kind, parts in limits.items():
        clips = [g.intersection(p) for p in parts]
        local = b.core.to_metres(sh.union_all(clips), crs)
        a = local.area
        if a:
            overlaps[kind] = [a, 100 * a / area, width(local)]
            if overlaps[kind][2] <= 5:
                slivers[kind] = overlaps[kind]
    land = b.status(g, idx)
    blocks = sorted(set(overlaps) & set(trees))
    if land not in ("none", "notice"):
        blocks.append(land)
    if ski:
        blocks.append("ski")
    if not blocks and not b.filter_lots([g], *idx[:2])[0]:
        blocks.append("forest_hold")
    return dict(
        area=area,
        overlaps=overlaps,
        slivers=slivers,
        land=land,
        blocks=blocks,
        ski_length=ski_length,
        road=bool(len(roads.query(g, predicate="intersects"))),
    )


def town_data(name, pin, env):
    items = list(restore(pin))
    zone = cells(name)
    codes = sorted(zone, key=lambda k: (zone[k]["version"], zone[k]["km"], -zone[k]["margin"], k))
    tree = sh.STRtree([b.cell(k) for k in codes])
    parts = {}
    records = {}
    sh.prepare(env[0][0].geometries)
    for g, p, h in items:
        ids = tree.query(g, predicate="intersects")
        if not len(ids):
            continue
        key = c.digest(g)
        require(key not in parts, "duplicate whole lot")
        parts[key] = (g, p, h)
        records[key] = dict(cell=codes[min(ids)], **describe(g, env))
    return parts, records


def coarse_groups(parts, records, env, terrain, *, review=False):
    import snowrecon_fewlot_furano as fu
    from concurrent.futures import ThreadPoolExecutor

    keys = sorted(k for k, v in records.items() if not v["blocks"] or (review and sliver_review(v)))
    if not keys:
        return {}, []
    geoms = {k: parts[k][0] for k in keys}
    graph = fu.graph(keys, geoms, env[0][-1])
    groups = fu.initial(graph)
    if review:
        groups = [g for g in groups if any(records[k]["blocks"] for k in g)]
    print("Clear", len(keys), "connected", len(groups), flush=True)
    crs = b.core.local_crs(geoms[keys[0]])
    extent = sh.box(*sh.total_bounds(list(geoms.values()))).buffer(0.05)
    tree = env[3]
    roads = sh.STRtree(b.core.to_metres(tree.geometries.take(tree.query(extent)), crs))
    for k, g in geoms.items():
        local = b.core.to_metres(g, crs)
        records[k]["near"] = local.distance(roads.geometries[roads.nearest(local)])
    todo = [
        group
        for group in groups
        if sum(records[k]["area"] for k in group) >= 30000
        and min(records[k]["near"] for k in group) <= 1500
    ]
    print("Area/roads", len(todo), flush=True)
    with ThreadPoolExecutor(4) as pool:
        tiles = set().union(*(fu.coarse_keys(geoms[k]) for k in {k for group in todo for k in group}))
        list(pool.map(lambda xy: terrain.tile(15, *xy) is not None, sorted(tiles)))
    rows = []
    for group in groups:
        area = sum(records[k]["area"] for k in group)
        dist = min(records[k]["near"] for k in group)
        row = dict(lots=list(group), area=area, near=dist)
        if area < 30000:
            gate = "area"
        elif dist > 1500:
            gate = "coarse_road"
        else:
            g = sh.union_all([geoms[k] for k in group])
            row["area"] = b.core.to_metres(g, crs).area
            row["relief"], source = c.coarse(g)
            gate = (
                "area"
                if row["area"] < 30000
                else (
                    "void"
                    if row["relief"] is None
                    else "coarse_relief" if row["relief"] < 150 else "native"
                )
            )
        row["gate"] = gate
        rows.append(row)
    return graph, rows


def prepare(pins, env, terrain, *, review=False):
    towns = {}
    with patch.object(b.scan, "mosaic", terrain.stitch):
        for name, code in TOWNS.items():
            space()
            if not pins[code]["match"]:
                towns[name] = dict(status="archive_unavailable")
                continue
            print(name, flush=True)
            parts, records = town_data(name, pins[code], env)
            graph, rows = coarse_groups(parts, records, env, terrain, review=review)
            print(name, len(parts), Counter(r["gate"] for r in rows), flush=True)
            towns[name] = dict(
                status="screened",
                cells=cells(name),
                records=records,
                rows=rows,
                edges={k: sorted(v) for k, v in graph.items()},
            )

    return towns


def agreement(a, bgeom):
    crs = b.core.local_crs(a)
    common = b.core.to_metres(a.intersection(bgeom), crs).area
    return common / b.core.to_metres(a.union(bgeom), crs).area


def vertical(r):
    options = []
    for mode in ("natural", "graded"):
        vals = hb.terrain(dict(r, return_mode=mode))
        if any(v is None for v, _ in vals.values()):
            continue
        check = hb.review(vals, floor="pass", other_gates=True)
        if not check:
            return mode, None
        if len(check["misses"]) == 1:
            options.append((mode, check["misses"][0]))
    return min(options, key=lambda pair: float(pair[1]["shortfall_m"]), default=(None, None))


def graph_for(g, tree, parts, strips):
    # Use every positive shared edge for disclosure, including sub-threshold slivers.
    nearby = sorted(tree.query(g, predicate="dwithin", distance=0.0005))
    local = [g] + [parts[i][0] for i in nearby]
    crs = core.local_crs(g)
    metres = core.to_metres(local, crs)
    # Same strip coverage test as batch.graph, without testing unrelated pairs.
    a = metres[0]
    lines = sh.STRtree(
        core.to_metres(strips.geometries.take(strips.query(g.envelope.buffer(0.001))), crs)
    )
    edges = {}
    for j, z in zip(nearby, metres[1:]):
        if parts[j][0] is g:
            continue
        if not z.is_valid:
            z = sh.make_valid(z).buffer(0)
        gap = sh.shortest_line(a, z)
        if gap.length > 30:
            continue
        edge = 0
        if not gap.length:
            edge = b.shared_edge(a, z)
            if edge <= 0:
                continue
        else:
            hits = lines.query(gap, predicate="dwithin", distance=10)
            if not len(hits) or not sh.union_all(sh.buffer(lines.geometries.take(hits), 10)).covers(gap):
                continue
        edges[j] = dict(edge_m=edge, gap_m=gap.length)
    return edges


def avoid(mask, paths):
    """The cat and at least one mapped descent must avoid the sustained cells."""
    tests = {
        name: dict(
            distance_m=line.distance(mask),
            crossing_m=line.intersection(mask).length,
            touches=line.intersects(mask),
        )
        for name, line in paths.items()
        if not line.is_empty
    }
    clear = (
        "cat" in tests
        and not tests["cat"]["touches"]
        and any(not path["touches"] for name, path in tests.items() if name != "cat")
    )
    return dict(area_m2=mask.area, paths=tests, verdict="steep_warning" if clear else "fail")


def steep_geometry(g, src):
    from rasterio.features import shapes

    # Use the union of all sustained cells across the same sixteen MSR grids.
    pieces = []
    for step in (2, 3, 4, 5):
        for origin in lidar.OFFSETS:
            grid, dst, inside = lidar.resample(g, *src[:2], step, origin)
            _, masks = terrain.diagnose(grid, inside, step, "DEM1A")
            mask = masks["steep"]
            pieces.extend(
                sh.geometry.shape(geo)
                for geo, _ in shapes(mask.astype("uint8"), mask=mask, transform=dst)
            )
    return sh.union_all(pieces)


@lru_cache(192)
def read(path, pin):
    require(view.digest(Path(path)) == pin, "tile drift")
    return core.read_tile(Path(path), japan=True)


def measure(job):
    g, base, tiles = job

    def load(x, y, z):
        return read(*tiles[f"{z}/{x}/{y}"])

    def denied(url):
        raise ValueError("offline worker")

    with native.guarded(), patch.object(view, "allowed", denied), patch.object(
        lidar, "load", load
    ), patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        src = lidar.surface(g)
        evidence = {}
        m = lidar.verify(g, source=src, graded=b.graded_return, graded_within=base, evidence=evidence)
        r = {
            k: m[k]
            for k in (
                "coverage_ratio",
                "relief_1a",
                "graded_3m",
                "graded_5m",
                "dem1a_sha256",
            )
        }
        if m["coverage_ratio"] != 1 or not m["return_msr"]:
            return dict(r, gate="coverage")
        r.update(
            median=m["return_msr"]["median"],
            p25=m["return_msr"]["p25"],
            steep=m["steep_msr"]["median"],
        )
        mode, miss = vertical(r)
        if not mode or (
            miss
            and hb.review(hb.terrain(dict(r, return_mode=mode)), floor="pass", other_gates=True)["tier"]
            != "discretion"
        ):
            return dict(r, gate="return", miss=miss)
        grid, dst, inside, mask = (evidence[k] for k in ("grid", "dst", "inside", "grade_mask"))
        if not mask.any() or (not g.equals(base) and grid[mask].max() >= grid[inside].max()):
            return dict(r, gate="not_uphill")
        crs = core.local_crs(g)

        def point(i):
            y, x = np.unravel_index(i, grid.shape)
            return list(core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))

        low = point(np.where(mask, grid, np.inf).argmin())
        top = point(np.where(inside, grid, -np.inf).argmax())
        if not base.covers(sh.Point(low)):
            return dict(r, gate="station")
        paths = {}
        if mode == "graded":
            for key in ("return_track", "graded_5m_track"):
                line = sh.geometry.shape(evidence[key]["geometry"])
                if not base.covers(line):
                    return dict(r, gate="track")
                paths[key] = sh.force_2d(line)
        else:
            coords = rl.descent(grid, evidence["return_mask"], dst)
            if len(coords) < 2:
                return dict(r, gate="track")
            paths["natural"] = core.from_metres(sh.LineString(coords[:, :2]), crs)
        r.update(mode=mode, miss=miss, low=low, top=top, paths=paths)
        if m["sustained_1a"]:
            r["mask"] = steep_geometry(g, src)
        return r


def order(t, r):
    z = min(
        (t["cells"][t["records"][k]["cell"]] for k in r["lots"]),
        key=lambda z: (z["version"], z["km"], -z["margin"]),
    )
    return z["version"], len(r["lots"]), z["km"], -z["margin"], r["lots"]


def screen(towns, pins, budget):
    jobs = []
    rows = []
    for name, t in towns.items():
        todo = sorted(
            [r for r in t.get("rows", []) if r["gate"] == "native" and "coverage_ratio" not in r],
            key=lambda r: order(t, r),
        )
        if not todo:
            continue
        wanted = {k for r in todo for k in r["lots"]}
        parts = {c.digest(g): g for g, _, _ in restore(pins[TOWNS[name]]) if c.digest(g) in wanted}
        for r in todo:
            g = sh.union_all([parts[k] for k in r["lots"]])
            if b.seam_overlap([parts[k] for k in r["lots"]], core.local_crs(g)):
                clips = [
                    core.to_metres(parts[k].intersection(parts[j]), core.local_crs(g))
                    for i, k in enumerate(r["lots"])
                    for j in r["lots"][:i]
                ]
                r["seams"] = [[z.area, 100 * z.area / r["area"], width(z)] for z in clips if z.area > 0]
                r["gate"] = "seam_review" if all(a[2] <= 5 for a in r["seams"]) else "seam_overlap"
                continue
            keys = view.keys(g)
            budget.acquire(keys)
            missing = sorted(set(keys) - budget.verified.keys())
            if missing:
                r.update(gate="missing", missing=missing)
                continue
            jobs.append((g, g, {k: (str(budget.paths[k]), budget.verified[k]) for k in keys}))
            rows.append(r)
        print(name, len(jobs), len(budget.manifest), len(budget.downloaded), flush=True)
    with ProcessPoolExecutor(6) as pool:
        for i, (r, res) in enumerate(zip(rows, pool.map(measure, jobs))):
            r.update(res)
            if i % 50 == 0:
                print(i, res.get("gate"), flush=True)
    print(
        Counter(r["gate"] for t in towns.values() for r in t.get("rows", [])),
        flush=True,
    )


def neighbours(rows, parts, env, shapes):
    tree = sh.STRtree([p[0] for p in parts])
    index = {c.digest(p[0]): i for i, p in enumerate(parts)}

    @lru_cache(None)
    def edges(k):
        return graph_for(parts[index[k]][0], tree, parts, env[0][-1])

    details = {}
    for row in rows:
        adj = {}
        for k in row["lots"]:
            shapes[k] = sh.geometry.mapping(parts[index[k]][0])
            for i, edge in edges(k).items():
                g = parts[i][0]
                key = c.digest(g)
                if key in row["lots"]:
                    continue
                if key not in details:
                    details[key] = describe(g, env)
                    shapes[key] = sh.geometry.mapping(g)
                adj.setdefault(key, {})[k] = edge
        row["adjacent"] = adj
    return details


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
        return "missing"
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
        r["avoidance"] = avoid(mask, {k: core.to_metres(v, crs) for k, v in routes.items()})
        r["steep_mask"] = sh.geometry.mapping(core.from_metres(mask, crs))
        if r["avoidance"]["verdict"] == "fail":
            return "steep"
    grid, dst, _ = lidar.resample(g, *lidar.surface(g)[:2], 3)
    lift = bst.lift_line(core.to_metres(g, crs), grid, dst, crs, road)
    r["tbar"] = bool(lift and g.covers(lift[1]))
    if r["tbar"]:
        r["lift"] = sh.geometry.mapping(lift[1])
    needs = fringe.resume.needs(r["mode"] == "natural", r["tbar"], None, name in b.VERIFY_TOWNS)
    r["both"] = floor("G02-12") == "pass"
    if r["both"]:
        needs.remove("mesh_src=G02-22")
    if version == "v2":
        needs.append("Kamikawa v2")
    if r["miss"]:
        needs.append("discretion")
    r.update(
        fringe.resume.efficiency(
            cat, r["median"] if r["mode"] == "natural" else min(r["graded_3m"], r["graded_5m"])
        )
    )
    r["needs"] = needs
    return "eligible"


def audit_rows(rows, items):
    """Run #128 against a separate decode of the pinned archive."""
    if not rows:
        return
    payload = [
        dict(
            parcel_count=len(r["lots"]),
            parcels=[items[k][1] for k in r["lots"]],
            parcel_geometries=[sh.geometry.mapping(items[k][0]) for k in r["lots"]],
        )
        for r in rows
    ]
    digest = items[rows[0]["lots"][0]][2]
    with patch.dict(os.environ, SNOWRECON_MOJ_CACHE=str(CACHE)):
        source = audit.archive((digest, payload))
    for r, entry in zip(rows, payload):
        matches, errors = audit.match(entry, source)
        r.update(audit=not errors and len(matches) == len(r["lots"]), audit_errors=errors)
        if r["audit"]:
            r.update(refs=entry["parcels"], archive=digest)
        else:
            r["gate"] = "audit"


def amx(pins):
    prior = b.read(inputs.FURANO_FOLLOWUP)
    first = b.read(inputs.FEWLOT_FURANO)
    last = b.read(inputs.FURANO_MIDLOT)
    require(
        {r["fingerprint"] for r in prior["cards"] if not r.get("parent")} == set(first["sites"]),
        "AMX inventory",
    )
    require(not last["sites"] and not last["backup"]["sites"], "new Run 119 inventory")
    history = {
        294: first["rows"],
        306: prior["sweep"]["rows"] + [t for r in prior["cards"] for t in r["trials"]],
        312: last["seeds"] + last["variants"] + last["backup"]["variants"],
    }
    steep = {
        str(n): [r["fingerprint"] for r in batch if "steep" in str(r.get("gate", ""))]
        for n, batch in history.items()
    }
    require(not any(steep.values()), "upstream steep census changed")
    audits = []
    for name in dict.fromkeys(r["town"] for r in prior["cards"]):
        pin = pins[TOWNS[name]]
        parts = list(restore(pin)) if pin["match"] else []
        tree = sh.STRtree([p[0] for p in parts])
        matches = {}
        for old in prior["cards"]:
            if old["town"] != name:
                continue
            r = dict(
                town=name,
                source=306 if old.get("parent") else 294,
                amx=old["hash"],
                needs=old["needs"],
                gate="unmatched" if parts else "archive_unavailable",
                agreement=[],
                lots=[],
            )
            audits.append(r)
            if not parts:
                continue
            for k, geom in zip(old["lots"], old["base"]):
                g = sh.geometry.shape(geom)
                require(c.digest(g) == k, "AMX shape")
                if k not in matches:
                    matches[k] = max(
                        (
                            (agreement(g, parts[i][0]), int(i))
                            for i in tree.query(g, predicate="intersects")
                        ),
                        default=(0, None),
                    )
                fraction, i = matches[k]
                r["agreement"].append(fraction)
                if fraction >= 0.95:
                    r["lots"].append(c.digest(parts[i][0]))
            if len(set(r["lots"])) == len(old["lots"]):
                r["gate"] = "matched"
                r["lots"], r["agreement"] = map(list, zip(*sorted(zip(r["lots"], r["agreement"]))))
        batch = [r for r in audits if r["town"] == name and r["gate"] == "matched"]
        audit_rows(batch, {c.digest(p[0]): p for p in parts})
        for r in batch:
            if r["audit"]:
                r["needs"] = [k for k in r["needs"] if k != "moj2026_audit"]
    return audits, steep


def sliver_review(record):
    # A polygon no wider than 5 m cannot contain a disc of radius >2.5 m.
    # Preserve independent hard conflicts when only one layer has a sliver.
    blocks = set(record["blocks"])
    if record.get("ski_length"):
        return False
    if record.get("land") in blocks:
        restricted = {
            k
            for k in record["overlaps"]
            if k in ("OSM", "W09") or b.land.LEVELS.get(k) in ("blocked", "permit", "unknown")
        }
        if restricted and restricted <= record["slivers"].keys():
            blocks.remove(record["land"])
    return bool(record["blocks"]) and blocks <= set(record["slivers"])


def promising(r):
    if r.get("gate") == "native" or r.get("amx"):
        return True
    if r.get("coverage_ratio") != 1 or "median" not in r:
        return False
    for mode in ("natural", "graded"):
        vals = hb.terrain(dict(r, return_mode=mode))
        if all(v is not None and limit - v <= hb.MARGIN for v, limit in vals.values()):
            return True
    return False


def expand(towns, pins, env, cache, audits):
    """One role-driven growth proposal per core. Keep the full adjacency inventory separately."""
    for name, t in towns.items():
        if not t.get("rows"):
            continue
        rows = t["rows"]
        by_lots = {tuple(r["lots"]): r for r in rows}
        items = {c.digest(p[0]): p for p in restore(pins[TOWNS[name]])}
        records = t["records"]
        graph = t["edges"]

        def propose(keys, reason):
            group = tuple(sorted(keys))
            if group not in by_lots:
                g = sh.union_all([items[k][0] for k in group])
                area = core.to_metres(g, core.local_crs(g)).area
                dist = min(records[k]["near"] for k in group)
                relief, _ = c.coarse(g)
                gate = (
                    "area"
                    if area < 30000
                    else (
                        "coarse_road"
                        if dist > 1500
                        else "void" if relief is None else "coarse_relief" if relief < 150 else "native"
                    )
                )
                row = dict(
                    lots=list(group), area=area, near=dist, relief=relief, gate=gate, growth=reason
                )
                rows.append(row)
                by_lots[group] = row
            return by_lots[group]

        for a in audits:
            if a["town"] != name or not a.get("audit"):
                continue
            if any(k not in graph for k in a["lots"]):
                a["hold"] = "outside_clear_inventory"
                continue
            connected = set(a["lots"][:1])
            for _ in a["lots"]:
                connected.update(i for k in list(connected) for i in graph[k] if i in a["lots"])
            if connected != set(a["lots"]):
                a["hold"] = "adjacency"
                continue
            propose(a["lots"], "audit")["amx"] = a["amx"]
        seeds = [r for r in rows if promising(r)]

        @lru_cache(None)
        def interval(k):
            g = items[k][0]
            grid, inside, *_ = terrain.elevation_grid(g, stitch=cache.stitch, allow_voids=True)
            values = grid[inside]
            if not len(values) or not np.isfinite(values).all():
                return None
            return float(np.min(values)), float(np.max(values))

        for r in seeds:
            r["seed"] = True
            keys = r["lots"]
            candidates = sorted(set(i for k in keys for i in graph[k]) - set(keys))
            # A role must improve a site endpoint or shorten the public-road approach.
            # Prefer the highest upper, lowest runout and closest road, in that order.
            existing = [interval(k) for k in keys if interval(k)]
            profiles = [k for k in candidates if interval(k)]
            roles = {}
            if profiles and existing:
                upper = max(profiles, key=lambda k: interval(k)[1])
                lower = min(profiles, key=lambda k: interval(k)[0])
                if interval(upper)[1] > max(h for l, h in existing):
                    roles["upper"] = upper
                if interval(lower)[0] < min(l for l, h in existing):
                    roles["return"] = lower
            if candidates:
                access = min(candidates, key=lambda k: records[k]["near"])
                if records[access]["near"] < r["near"]:
                    roles["access"] = access
            r["proposal"] = dict(
                candidates=len(candidates), no_profile=len(candidates) - len(profiles), roles=roles
            )
            chosen = list(dict.fromkeys(roles.values()))[: RULES["site_lots_max"] - len(keys)]
            if chosen:
                variant = propose(keys + chosen, "roles")
                r["proposal"]["lots"] = variant["lots"]
        print("Growth", name, len(seeds), len(rows), Counter(r.get("growth") for r in rows), flush=True)


def exclusion_pins():
    import subprocess
    import snowrecon_fewlot_furano as fu

    pinned = {
        "verified_fringe": (
            "faefc9d22cca126b124a8a71f039c3f638f3694d",
            "b32c34d8de4256f989f6cd8bd83f46c8b71ba199a6abe2383a2a42c466f0262c",
        ),
        "sweetgrass_niseko": (
            "fa7f504fd304385fee0c677620ccdae2dc194e1c",
            "f710010c2f29ec5d885ad6b84b41188592a22c7418a87e8360c6658433e71715",
        ),
    }
    prior = [
        b.read(p)
        for p in (
            inputs.CANDIDATE_BOOK,
            inputs.DISCRETION_SWEEP,
            inputs.NISEKO_MIDLOT,
            inputs.FURANO_MIDLOT,
            inputs.FURANO_FOLLOWUP,
            inputs.FEWLOT_FURANO,
        )
    ]
    for name, (rev, pin) in pinned.items():
        path = "docs/snowrecon_" + name + ".json"
        raw = subprocess.check_output(["git", "--no-lazy-fetch", "show", rev + ":" + path], cwd=ROOT)
        require(hashlib.sha256(raw).hexdigest() == pin, "exclusion changed")
        prior.append(json.loads(raw))
    tree = fu.excluded(prior)
    return {c.digest(g) for g in tree.geometries}, pinned


def targets():
    result = {
        k: v
        for k, v in b.read(inputs.FURANO_FOLLOWUP)["targets"].items()
        if k in ("furano", "tokachidake", "asahidake")
    }
    if "peak" in destinations():
        result["tomamu"] = destinations()["peak"]
    # The shared Run 105 ray selector also requires the original Yotei tie-break target.
    result["yotei"] = b.read(inputs.VIEW_FIRST)["targets"]["yotei"]["point"]
    return result


def listed():
    return {
        m["name"]
        for district in b.read(inputs.DOYU_TABLE)["districts"].values()
        for m in district["municipalities"]
    }


def status(r):
    if r["gate"] == "eligible":
        return (
            "discretion"
            if r.get("miss")
            else "steep_warning" if r.get("avoidance") else "conditional" if r["needs"] else "pass"
        )
    if r["gate"].endswith("review"):
        return r["gate"]
    if r["gate"] in ("missing", "void", "coverage"):
        return "unverified"
    if (
        any(
            0 < limit - r[key] <= 10
            for key, limit in (
                ("relief", 150),
                ("relief_1a", 150),
                ("median", 150),
                ("p25", 135),
                ("graded_3m", 150),
                ("graded_5m", 150),
            )
            if r.get(key) is not None
        )
        or 1000 < r.get("road_m", 0) <= 1100
        or 1500 < r.get("near", 0) <= 1600
    ):
        return "near_miss"
    return "fail"


def rank(r):
    return (
        len(r["lots"]),
        len(r["needs"]),
        bool(r.get("avoidance")),
        -len(r["view"]["clear"]),
        not r["both"],
        r["km"],
        r["cat_km_per_100m"],
        r["road_m"],
        r["id"],
    )


def align(rows, parts):
    for r in rows:
        r["roles"] = {}
        for k in r["lots"]:
            g = parts[k][0]
            roles = ["base"]
            if g.covers(sh.Point(r["point"])):
                roles.append("access")
            if g.covers(sh.Point(r["top"])):
                roles.append("upper")
            if any(n != "cat" and g.intersects(sh.geometry.shape(p)) for n, p in r["paths"].items()):
                roles.append("return")
            r["roles"][k] = roles


def finish(d, env, budget, excluded):
    route = lru_cache(128)(bst.cat_route)
    targets123 = targets()
    rays = mid.RayCache()
    d.update(targets=targets123, rays=rays.pins, adjacent={}, shapes={})

    def load(x, y, z):
        if f"{z}/{x}/{y}" in budget.verified:
            return budget.load(x, y, z)

    for name, t in d["towns"].items():
        picks = [r for r in t.get("rows", []) if promising(r) or r.get("seed")]
        if not picks:
            continue
        print("Checking", name, len(picks), flush=True)
        parts = list(restore(d["archives"][TOWNS[name]]))
        index = {c.digest(p[0]): p for p in parts}
        d["adjacent"].update(neighbours(picks, parts, env, d["shapes"]))
        for k in {k for r in picks for k in r["adjacent"]}:
            d["adjacent"][k]["ref"] = index[k][1]
        eligible = []
        for i, r in enumerate(sorted(picks, key=lambda r: order(t, r))):
            g = sh.union_all([index[k][0] for k in r["lots"]])
            r.update(town=name, id=c.digest(g)[:16])
            if r["gate"] != "native":
                continue
            with patch.object(lidar, "load", budget.load), patch.object(
                lidar, "prefetch", lambda g: None
            ):
                r["gate"] = decide(r, g, env, budget, route)
            if r["gate"] == "eligible":
                if c.digest(g) in excluded and not r.get("amx"):
                    r["gate"] = "previous"
                    continue
                if name in d["listed"] and "verify-doyu" not in r["needs"]:
                    r["needs"].append("verify-doyu")
                r["km"] = km(name, r["point"])
                eligible.append(r)
            if i % 50 == 0:
                print(name, i, len(picks), len(eligible), flush=True)
        print("Ready for audit", name, len(eligible), flush=True)
        audit_rows(eligible, index)
        align(eligible, index)

        # The observer lattice is anchored in UTM. Cache the sight lines for repeated lots.
        @lru_cache(None)
        def observer(k):
            return previous.viewpoints(index[k][0], load, rays, targets123)

        for r in eligible:
            views = [observer(k) for k in r["lots"] if observer(k).get("point")]
            require(views, "no native viewpoint")
            r["view"] = max(
                views, key=lambda v: (len(v["clear"]), v["point"][2] if v.get("point") else -np.inf)
            )
        print("Audited", name, len(eligible), flush=True)
    d.update(
        downloaded=sorted(budget.downloaded),
        controls=sorted(budget.controls),
        manifest=budget.manifest,
        network_bytes=budget.network_bytes,
    )


def combine(d, review):
    """Keep the review search separate from the clear-lot graph and lookup packet."""
    for name, t in d["towns"].items():
        extra = review["towns"][name]
        if "rows" not in t:
            continue
        t["records"] = extra["records"]
        for r in extra["rows"]:
            r["review"] = {k: t["records"][k]["slivers"] for k in r["lots"] if t["records"][k]["blocks"]}
            require(r["review"], "review set has no disputed boundary")
            if r["gate"] == "eligible":
                r["gate"] = "sliver_review"
                r["needs"].append("boundary_review")
        t["rows"].extend(extra["rows"])
    for section in ("shapes", "adjacent", "rays", "coarse", "manifest"):
        d[section].update(review[section])
    d["downloaded"] = sorted(set(d["downloaded"]) | set(review["downloaded"]))
    require(len(d["downloaded"]) <= 6000, "combined tile budget")
    return d


def station_snow(r, currency):
    """Retain the underlying two normals at the actual low point, including marginal stops."""
    code = b.climate.mesh_code(*r["point"][::-1])
    cell = currency["cells"][code]
    region = currency["regions"][cell[1]]["G02-22"]
    _, threshold, se = b.climate.floor_fields(region)[r["version"]]
    require(
        cell[1] == "Kamikawa" and b.climate.verdict(cell[3], threshold, se) == r["floor"],
        "station floor",
    )
    return dict(code=code, old_cm=cell[2], current_cm=cell[3], required_cm=threshold + se)


def shortfalls(r):
    """Signed comparisons use the exact recorded decimal values. Do not round a miss into a pass."""
    gaps = {}
    for key, floor in (
        ("relief", inputs.RETURN_MIN),
        ("relief_1a", inputs.RETURN_MIN),
        ("median", inputs.RETURN_MIN),
        ("p25", inputs.RETURN_P25_MIN),
        ("graded_3m", inputs.RETURN_MIN),
        ("graded_5m", inputs.RETURN_MIN),
    ):
        if r.get(key) is not None and r[key] < floor:
            gaps[key + "_m"] = str(Decimal(str(floor)) - Decimal(str(r[key])))
    for key, limit in (("road_m", 1000), ("near", 1500)):
        if r.get(key) is not None and r[key] > limit:
            gaps[key + "_excess_m"] = str(Decimal(str(r[key])) - limit)
    if r.get("snow") and r["snow"]["current_cm"] is not None and r["floor"] != "pass":
        gaps["snow_cm"] = str(
            Decimal(str(r["snow"]["required_cm"])) - Decimal(str(r["snow"]["current_cm"]))
        )
    return gaps


def select(d):
    currency = b.read(inputs.FLOOR_CURRENCY)
    for v in d["adjacent"].values():
        v["status"] = "sliver_review" if sliver_review(v) else "restricted" if v["blocks"] else "clear"
    candidates = []
    by_amx = {a["amx"]: a for a in d["audits"]}
    for name, t in d["towns"].items():
        t.pop("edges", None)
        rows = t.get("rows", [])
        t["census"] = {
            str(n): dict(Counter(r["gate"] for r in rows if len(r["lots"]) == n)) for n in range(1, 6)
        }
        for v in t.get("records", {}).values():
            v["status"] = (
                "sliver_review" if sliver_review(v) else "restricted" if v["blocks"] else "clear"
            )
        for r in rows:
            r["status"] = status(r)
            if "floor" in r:
                r["snow"] = station_snow(r, currency)
            if r["status"] == "near_miss" or r["gate"] in ("return", "snow", "road"):
                r["shortfalls"] = shortfalls(r)
            if r.get("amx"):
                a = by_amx[r["amx"]]
                a.update(site=r["id"], retest=r["gate"])
                r["agreement"] = a["agreement"]
                if "needs" in r:
                    a["needs"] = r["needs"]
            if r["gate"] in ("eligible", "sliver_review"):
                candidates.append(r)
    # Retain the requested upgrades, including the two explicit four-lot alternatives.
    # Additional overlapping sets stay in the ledger with the conflicting selected IDs.
    selected = []
    used = defaultdict(set)
    for r in sorted(candidates, key=lambda r: (r["gate"] == "sliver_review", not r.get("amx"), rank(r))):
        r["shares"] = sorted(set().union(*(used[k] for k in r["lots"])))
        if r["shares"] and not r.get("amx"):
            r["selection"] = "shared_lot"
        else:
            r["selection"] = "shortlisted"
            selected.append(r)
            for k in r["lots"]:
                used[k].add(r["id"])
    selected.sort(key=rank)
    d["sites"] = [r["id"] for r in selected]
    require(len(set(d["sites"])) == len(selected), "duplicate site")
    book = defaultdict(set)
    for group in b.read(inputs.CANDIDATE_BOOK)["groups"]:
        for parcel in (group.get("map") or {}).get("parcels", []):
            if parcel.get("hash"):
                book[parcel["hash"]].add(group["id"])
    for r in selected:
        r["book_overlap"] = {k: sorted(book[k]) for k in r["lots"] if book[k]}
        r["shares"] = sorted(set().union(*(used[k] for k in r["lots"])) - {r["id"]})
    return selected


def packet(d):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow("lot_count town site status needs 所在 地番 roles".split())
    index = {
        r["id"]: r
        for t in d["towns"].values()
        for r in t.get("rows", [])
        if r.get("selection") == "shortlisted"
    }
    for key in d["sites"]:
        r = index[key]
        if r.get("miss") or r.get("avoidance") or r.get("review"):
            continue
        require(r["audit"] and r["gate"] == "eligible", "lookup audit")
        for lot, p in zip(r["lots"], r["refs"]):
            w.writerow(
                [
                    len(r["lots"]),
                    r["town"],
                    key,
                    r["status"],
                    "+".join(r["needs"]),
                    p["所在"],
                    p["地番"],
                    "+".join(r["roles"][lot]),
                ]
            )
    return out.getvalue()


def ledger(d):
    encode = lambda obj: json.dumps(obj, sort_keys=True)
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    fields = "status gate selection area near relief coverage_ratio relief_1a median p25 graded_3m graded_5m steep road_m floor cat_max_deg tbar".split()
    w.writerow(
        [
            "lot_count",
            "town",
            "scope",
            "identity",
            *fields,
            "overlaps_m2_pct_width_m",
            "slivers_m2_pct_width_m",
            "miss",
            "needs",
            "ski_length_m",
            "station_snow_cm",
            "shortfalls",
        ]
    )
    for name, t in sorted(d["towns"].items()):
        for key, v in sorted(t.get("records", {}).items()):
            w.writerow(
                [1, name, "lot", key, v["status"], "+".join(v["blocks"]), "", v["area"], v.get("near")]
                + [""] * (len(fields) - 5)
                + [encode(v["overlaps"]), encode(v["slivers"]), "", "", v.get("ski_length", ""), "", ""]
            )
        for r in t.get("rows", []):
            w.writerow(
                [
                    len(r["lots"]),
                    name,
                    r.get("growth", "initial"),
                    "+".join(r["lots"]),
                    *(r.get(k) for k in fields),
                    encode(r.get("seams", [])),
                    encode(r.get("review", {})),
                    encode(r.get("miss")),
                    "+".join(r.get("needs", [])),
                    "",
                    encode(r.get("snow", {})),
                    encode(r.get("shortfalls", {})),
                ]
            )
    return out.getvalue()


def publish(d):
    selected = select(d)
    # Keep the full reproducible inventory separate from the phone's map payload.
    keys = {k for r in selected for k in r["lots"] + list(r["adjacent"])}
    cards = dict(
        sites=d["sites"],
        cards=selected,
        targets=d.get("targets", {}),
        shapes={k: d["shapes"][k] for k in sorted(keys)},
        adjacent={k: d["adjacent"][k] for k in sorted(keys) if k in d["adjacent"]},
        towns={
            name: dict(
                status=t["status"],
                census=t["census"],
                lots=len(t.get("records", {})),
                reviews=sum(v["status"] == "sliver_review" for v in t.get("records", {}).values()),
            )
            for name, t in d["towns"].items()
        },
    )
    # Alternative assemblies often have identical paths. Store those lines once.
    d["lines"] = {}
    for town in d["towns"].values():
        for row in town.get("rows", []):
            if "paths" in row and row.get("selection") != "shortlisted":
                row["line_keys"] = {}
                for role, path in row.pop("paths").items():
                    key = hashlib.sha256(fringe.encode(path).encode()).hexdigest()
                    d["lines"][key] = path
                    row["line_keys"][role] = key
    for path, content in [
        (inputs.FURANO_VERIFIED_PACKET, packet(d)),
        (inputs.FURANO_VERIFIED_LEDGER, ledger(d)),
        (inputs.FURANO_VERIFIED_CARDS, fringe.encode(cards)),
    ]:
        (ROOT / path).write_text(content)
    (ROOT / inputs.FURANO_VERIFIED).write_text(fringe.encode(inputs.stamped(inputs.FURANO_VERIFIED, d)))
    print("Cards", len(selected), "lot counts", Counter(len(r["lots"]) for r in selected), flush=True)


def report(pins, ok, audits, steep, towns, cache, refs, budget):
    return dict(
        archives=pins,
        preflight=ok,
        audits=audits,
        steep_replays=steep,
        towns=towns,
        listed=sorted(set(TOWNS) & listed()),
        exclusions=refs,
        rules=RULES,
        coarse=cache.pins,
        controls=sorted(budget.controls),
        manifest=budget.manifest,
        downloaded=sorted(budget.downloaded),
        destinations=destinations() if ok else {},
        shapes={},
        adjacent={},
    )


def run(limit):
    excluded, refs = exclusion_pins()
    pins = verify()
    budget = mid.Budget(TMP, limit)
    with native.guarded(), patch.object(view, "space", space), patch.object(mid, "space", space):
        ok = preflight(budget)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(stage, [pin for pin in pins.values() if pin["match"]]))
    with native.guarded(), patch.object(view, "space", space), patch.object(
        mid, "space", space
    ), patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        audits, steep = amx(pins)
        cache = view.Terrain(TMP)
        if not ok:
            return report(pins, ok, audits, steep, {}, cache, refs, budget)
        env = layers()
        towns = prepare(pins, env, cache)
        screen(towns, pins, budget)
        with patch.object(b.scan, "mosaic", cache.stitch):
            expand(towns, pins, env, cache, audits)
        screen(towns, pins, budget)
        d = report(pins, ok, audits, steep, towns, cache, refs, budget)
        finish(d, env, budget, excluded)
        extra = prepare(pins, env, cache, review=True)
        screen(extra, pins, budget)
        with patch.object(b.scan, "mosaic", cache.stitch):
            expand(extra, pins, env, cache, [])
        screen(extra, pins, budget)
        review = report(pins, ok, [], {}, extra, cache, {}, budget)
        finish(review, env, budget, excluded)
        space()
        d["network_bytes"] = budget.network_bytes
        return combine(d, review)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--towns", choices=[",".join(TOWNS)], required=True)
    cli.add_argument("--audit-amx", action="store_true", required=True)
    cli.add_argument("--max-new-tiles", type=int, choices=[6000], required=True)
    args = cli.parse_args()
    require(TMP == Path("/tmp/sr123"), "scratch")
    TMP.mkdir(mode=0o700)
    try:
        space()
        publish(
            json.loads(json.dumps(run(args.max_new_tiles), allow_nan=False, default=lambda v: v.item()))
        )
    finally:
        shutil.rmtree(TMP)
