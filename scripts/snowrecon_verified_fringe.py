"""Run 122: pinned whole-lot Hokkaido search and offline Sapporo reconciliation."""

from snowrecon_batch import core, lidar, terrain
from snowrecon_niseko_midlot import hb
import snowrecon_route_layers as rl
from concurrent.futures import ProcessPoolExecutor
import argparse, csv, hashlib, io, json, os, shutil
from collections import Counter, defaultdict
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
        "富良野市 共和町 泊村 神恵内村 古平町".split(),
        "01229 01401 01403 01404 01406".split(),
    )
)
CACHE = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj"))
TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr122"))
RULES = b.read("scripts/snowrecon_site_rules_v2.json")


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
        if code not in TOWNS.values() and code not in ("01101", "01107"):
            continue
        path = CACHE / name
        actual = view.digest(path) if path.is_file() else None
        pins[code] = dict(
            filename=name,
            sha256=rec["sha256"],
            match=actual == rec["sha256"],
            actual=actual,
        )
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


def cells(name):
    floor = b.read(inputs.FLOOR_CURRENCY)
    lift = b.read(inputs.VIEW_FIRST)["lifts"][
        "furano" if name == "富良野市" else "niseko"
    ]["point"]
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
            km=b.core.hav_km((p.y, p.x), lift[::-1]),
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
    with patch.object(ring, "TOWNS", [*TOWNS, "札幌市"]):
        bounds = ring.boundaries()
    idx, pistes, roads, pins = ring.layers(bounds)
    require(pins == b.read(inputs.VIEW_FIRST)["roads"], "road manifest")
    mask = sh.union_all([g.envelope.buffer(0.04) for g in bounds.values()])
    forest = bst.forest
    trees = {
        k: sh.STRtree(
            forest.load_kind(
                b.japan.CACHE / forest.ZIPS["Hokkaido"], k, mask, simplify=False
            )
        )
        for k in ("kokuyu", "hoan")
    }
    trees["farm"] = idx[1]
    return idx, pistes, trees, b.scan.combined_roads(idx[4], roads[1])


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
            centres = (
                centres[:, None, :] + h * np.array([[-1, -1], [-1, 1], [1, -1], [1, 1]])
            ).reshape(-1, 2)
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
    overlaps = {}
    for kind, parts in limits.items():
        clips = [g.intersection(p) for p in parts]
        local = b.core.to_metres(sh.union_all(clips), crs)
        a = local.area
        if a:
            overlaps[kind] = [a, 100 * a / area, width(local)]
    land = b.status(g, idx)
    ski = b.ski_overlap(g, pistes)
    blockers = set(overlaps) & set(trees)
    if land not in ("none", "notice"):
        blockers.update(
            k
            for k in overlaps
            if k in ("OSM", "W09")
            or b.land.LEVELS.get(k) in ("blocked", "permit", "unknown")
        )
    review = sorted(k for k in blockers if overlaps[k][2] <= 5)
    blocks = sorted(blockers - set(review))
    if ski:
        blocks.append("ski")
    if not b.filter_lots([g], *idx[:2])[0] and not blocks and not review:
        blocks.append("forest_hold")
    return dict(
        area=area,
        overlaps=overlaps,
        land=land,
        blocks=blocks,
        review=review,
        road=bool(len(roads.query(g, predicate="intersects"))),
    )


def town_data(name, pin, env):
    items = list(restore(pin))
    zone = cells(name)
    codes = sorted(
        zone, key=lambda k: (zone[k]["version"], zone[k]["km"], -zone[k]["margin"], k)
    )
    tree = sh.STRtree([b.cell(k) for k in codes])
    parts = {}
    records = {}
    for g, p, h in items:
        ids = tree.query(g, predicate="intersects")
        if not len(ids):
            continue
        key = c.digest(g)
        require(key not in parts, "duplicate whole lot")
        parts[key] = (g, p, h)
        records[key] = dict(cell=codes[min(ids)], **describe(g, env))
    return parts, records


def coarse_groups(parts, records, env, terrain):
    import snowrecon_fewlot_furano as fu
    from concurrent.futures import ThreadPoolExecutor

    keys = sorted(k for k, v in records.items() if not v["blocks"])
    if not keys:
        return {}, []
    geoms = {k: parts[k][0] for k in keys}
    graph = fu.graph(keys, geoms, env[0][-1])
    groups = fu.initial(graph)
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
        tiles = set().union(
            *(fu.coarse_keys(geoms[k]) for k in {k for group in todo for k in group})
        )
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


def prepare(pins, env, terrain):
    towns = {}
    with patch.object(b.scan, "mosaic", terrain.stitch):
        for name, code in TOWNS.items():
            space()
            if not pins[code]["match"]:
                towns[name] = dict(status="archive_unavailable")
                continue
            print(name, flush=True)
            parts, records = town_data(name, pins[code], env)
            graph, rows = coarse_groups(parts, records, env, terrain)
            print(name, len(parts), Counter(r["gate"] for r in rows), flush=True)
            towns[name] = dict(
                status="screened",
                cells=cells(name),
                records=records,
                rows=rows,
                edges={k: sorted(v) for k, v in graph.items()},
            )

    return towns


def sapporo_sources():
    amx = b.read(inputs.RING115)
    out = []
    for r in amx["finds"]:
        out.append(dict(r, id=r["lots"][0][:12], source=115))
    for r in b.read(inputs.SAPPORO_FEWLOT_OPS)["rows"]:
        v = r["variant"]
        if v:
            out.append(
                dict(
                    v["metrics"],
                    lots=v["lots"],
                    source=116,
                    id=c.digest(
                        sh.union_all(
                            [sh.geometry.shape(amx["shapes"][k]) for k in v["lots"]]
                        )
                    )[:12],
                )
            )
    r = next(
        r for r in b.read(inputs.DISCRETION_SWEEP)["rows"] if r["town"] == "札幌市"
    )
    out.append(
        dict(
            r["gates"],
            lots=r["lots"],
            id=r["outline"][:12],
            source=117,
            needs=r["needs"],
            point=r["point"],
            median=r["median"],
            p25=r["p25"],
            relief_1a=r["relief"],
            graded_3m=r["graded"][0],
            graded_5m=r["graded"][1],
            miss=r["vertical"],
            both=r["both"],
        )
    )
    return out, amx["shapes"]


def agreement(a, bgeom):
    crs = b.core.local_crs(a)
    common = b.core.to_metres(a.intersection(bgeom), crs).area
    return common / b.core.to_metres(a.union(bgeom), crs).area


def sapporo_matches(pins):
    rows, shapes = sapporo_sources()
    parts = [
        p
        for code in ("01101", "01107")
        if pins[code]["match"]
        for p in restore(pins[code])
    ]
    tree = sh.STRtree([p[0] for p in parts])
    matches = {}
    for k in sorted({k for r in rows for k in r["lots"]}):
        g = sh.geometry.shape(shapes[k])
        best = max(
            (
                (agreement(g, parts[i][0]), int(i))
                for i in tree.query(g, predicate="intersects")
            ),
            default=(0, None),
        )
        matches[k] = best
    return rows, parts, matches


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
    return min(
        options, key=lambda pair: float(pair[1]["shortfall_m"]), default=(None, None)
    )


def graph_for(g, tree, parts, strips):
    # Use every positive shared edge for disclosure, including sub-threshold slivers.
    nearby = sorted(tree.query(g, predicate="dwithin", distance=0.0005))
    local = [g] + [parts[i][0] for i in nearby]
    crs = core.local_crs(g)
    metres = core.to_metres(local, crs)
    # Same strip coverage test as batch.graph, without testing unrelated pairs.
    a = metres[0]
    lines = sh.STRtree(
        core.to_metres(
            strips.geometries.take(strips.query(g.envelope.buffer(0.001))), crs
        )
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
            if not len(hits) or not sh.union_all(
                sh.buffer(lines.geometries.take(hits), 10)
            ).covers(gap):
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
    return dict(
        area_m2=mask.area, paths=tests, verdict="steep_warning" if clear else "fail"
    )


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
        m = lidar.verify(
            g, source=src, graded=b.graded_return, graded_within=base, evidence=evidence
        )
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
            and hb.review(
                hb.terrain(dict(r, return_mode=mode)), floor="pass", other_gates=True
            )["tier"]
            != "discretion"
        ):
            return dict(r, gate="return", miss=miss)
        grid, dst, inside, mask = (
            evidence[k] for k in ("grid", "dst", "inside", "grade_mask")
        )
        if not mask.any() or (
            not g.equals(base) and grid[mask].max() >= grid[inside].max()
        ):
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
            [
                r
                for r in t.get("rows", [])
                if r["gate"] == "native" and "coverage_ratio" not in r
            ],
            key=lambda r: order(t, r),
        )
        if not todo:
            continue
        wanted = {k for r in todo for k in r["lots"]}
        parts = {
            c.digest(g): g
            for g, _, _ in restore(pins[TOWNS[name]])
            if c.digest(g) in wanted
        }
        for r in todo:
            g = sh.union_all([parts[k] for k in r["lots"]])
            if b.seam_overlap([parts[k] for k in r["lots"]], core.local_crs(g)):
                r["gate"] = "seam_overlap"
                continue
            keys = view.keys(g)
            budget.acquire(keys)
            missing = sorted(set(keys) - budget.verified.keys())
            if missing:
                r.update(gate="missing", missing=missing)
                continue
            jobs.append(
                (g, g, {k: (str(budget.paths[k]), budget.verified[k]) for k in keys})
            )
            rows.append(r)
        print(name, len(jobs), len(budget.manifest), len(budget.downloaded), flush=True)
    with ProcessPoolExecutor(3) as pool:
        for i, (r, res) in enumerate(zip(rows, pool.map(measure, jobs))):
            r.update(res)
            if i % 10 == 0:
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


def sapporo(pins, env, shapes):
    rows, parts, matches = sapporo_matches(pins)
    requests = defaultdict(list)
    for k, (score, i) in matches.items():
        if score < 0.95:
            continue
        g, p, h = parts[i]
        requests[h].append(
            (
                k,
                dict(
                    parcel_count=1,
                    parcels=[p],
                    parcel_geometries=[sh.geometry.mapping(g)],
                ),
            )
        )
    verified = {}
    with patch.dict(os.environ, SNOWRECON_MOJ_CACHE=str(CACHE)):
        for h, items in requests.items():
            src = audit.archive((h, [row for _, row in items]))
            for k, row in items:
                valid, errors = audit.match(row, src)
                verified[k] = not errors and len(valid) == 1
    out = []
    for r in rows:
        keys = r["lots"]
        check = [matches[k][0] for k in keys]
        x = {
            k: r[k]
            for k in (
                "id",
                "source",
                "point",
                "median",
                "p25",
                "graded_3m",
                "graded_5m",
                "steep",
                "road_m",
                "cat",
                "floor",
                "tbar",
                "relief_1a",
                "needs",
                "miss",
            )
            if k in r
        }
        x.update(
            town="札幌市",
            amx=keys,
            agreement=check,
            audit=all(verified.get(k) for k in keys),
            lots=[],
            gate="audit",
        )
        out.append(x)
        if not x["audit"]:
            continue
        matched = [parts[matches[k][1]] for k in keys]
        x.update(
            lots=[c.digest(g) for g, _, _ in matched],
            refs=[p for _, p, _ in matched],
            archives=[h for _, _, h in matched],
            details=[describe(g, env) for g, _, _ in matched],
        )
        require(len(set(x["lots"])) == len(keys), "duplicate")
        x["needs"] = [n for n in x["needs"] if n != "moj2026_audit"]
        x["gate"] = (
            "land"
            if any(d["blocks"] for d in x["details"])
            else (
                "sliver_review"
                if any(d["review"] for d in x["details"])
                else "eligible"
            )
        )
        print(x["id"], x["gate"], [d["blocks"] for d in x["details"]], flush=True)
    details = neighbours(out, parts, env, shapes)
    return out, details


def growth(towns, pins, cache, budget):
    backup_rays = mid.RayCache()
    for name, t in towns.items():
        if not t.get("rows"):
            continue
        seeds = [r for r in t["rows"] if r["gate"] == "native"]
        if name in ("富良野市", "共和町"):
            # Shortlist by vertical, then prefer a clear view and shorter lift distance.
            ordered = sorted(
                [r for r in t["rows"] if r.get("relief")],
                key=lambda r: (-r["relief"], order(t, r)),
            )
            # A review lot must not displace a clear seed from the backup search.
            clear = [
                r
                for r in ordered
                if not any(t["records"][k]["review"] for k in r["lots"])
            ][:20]
            shortlist = ordered[:20] + [r for r in clear if r not in ordered[:20]]
            if shortlist:
                parts = {c.digest(g): g for g, _, _ in restore(pins[TOWNS[name]])}
                for r in shortlist:
                    g = sh.union_all([parts[k] for k in r["lots"]])
                    budget.acquire(view.keys(g))

                    def load(x, y, z):
                        if f"{z}/{x}/{y}" in budget.verified:
                            return budget.load(x, y, z)

                    r["view"] = previous.viewpoints(
                        g, load, backup_rays, targets_for_rays()
                    )
                t["ray_pins"] = backup_rays.pins

                def rank(r):
                    return -len(r["view"]["clear"]), order(t, r)[2], -r["relief"]

                seeds += sorted(ordered[:20], key=rank)[:10]
                seeds += sorted(clear, key=rank)[:10]
        if not seeds:
            continue
        parts = {c.digest(g): g for g, _, _ in restore(pins[TOWNS[name]])}
        groups = {tuple(r["lots"]) for r in seeds}
        for r in seeds:
            r["seed"] = True
        for n in range(1, RULES["site_lots_max"]):
            groups.update(
                {
                    tuple(sorted((*s, i)))
                    for s in groups
                    if len(s) == n
                    for k in s
                    for i in t["edges"][k]
                    if i not in s
                }
            )
        with patch.object(b.scan, "mosaic", cache.stitch):
            for group in sorted(groups):
                if len(group) <= 3:
                    continue
                g = sh.union_all([parts[k] for k in group])
                area = core.to_metres(g, core.local_crs(g)).area
                dist = min(t["records"][k]["near"] for k in group)
                relief, _ = c.coarse(g)
                gate = (
                    "area"
                    if area < 30000
                    else (
                        "coarse_road"
                        if dist > 1500
                        else (
                            "void"
                            if relief is None
                            else "coarse_relief" if relief < 150 else "native"
                        )
                    )
                )
                t["rows"].append(
                    dict(
                        lots=list(group),
                        area=area,
                        near=dist,
                        relief=relief,
                        gate=gate,
                        growth=True,
                    )
                )


def exclusions():
    import subprocess

    pins = {}
    ids = set(b.read(inputs.NISEKO_MIDLOT)["shapes"])
    for name, rev, pin in [
        (
            "furano_midlot",
            "e2be06902223fa1c8629972021e57d7250d38e13",
            "92694a4b70b10df0e33baddd7b9fda8e9f137868b758b6d7f399d0b22dcb4ec3",
        ),
        (
            "sweetgrass_niseko",
            "fa7f504fd304385fee0c677620ccdae2dc194e1c",
            "f710010c2f29ec5d885ad6b84b41188592a22c7418a87e8360c6658433e71715",
        ),
    ]:
        raw = subprocess.check_output(
            [
                "git",
                "--no-lazy-fetch",
                "show",
                rev + ":docs/snowrecon_" + name + ".json",
            ]
        )
        require(hashlib.sha256(raw).hexdigest() == pin, "exclusion drift")
        ids.update(json.loads(raw)["parcels"])
        pins[name] = [rev, pin]
    return ids, pins


def run(limit):
    TMP.mkdir(exist_ok=True)
    space()
    excluded, refs = exclusions()
    pins = verify()
    budget = mid.Budget(TMP, limit)
    with native.guarded(), patch.object(view, "space", space):
        ok = preflight(budget)
    with ProcessPoolExecutor(3) as pool:
        list(
            pool.map(
                stage,
                [
                    p
                    for code, p in pins.items()
                    if p["match"] and (ok or code.startswith("011"))
                ],
            )
        )
    with native.guarded(), patch.object(view, "space", space), patch.object(
        core, "transformer", lru_cache(64)(core.transformer)
    ):
        env = layers()
        cache = view.Terrain(TMP)
        towns = prepare(pins, env, cache) if ok else {}
        for t in towns.values():
            require(not excluded.intersection(t.get("records", {})), "duplicate")
        screen(towns, pins, budget)
        growth(towns, pins, cache, budget)
        screen(towns, pins, budget)
        shapes = {}
        rows, details = sapporo(pins, env, shapes)
        report = dict(
            archives=pins,
            archive_path="SNOWRECON_MOJ_CACHE or /tmp/r90/moj (local only, SHA-256 identity)",
            exclusions=refs,
            preflight=ok,
            towns=towns,
            sapporo=rows,
            adjacent=details,
            shapes=shapes,
            coarse=cache.pins,
            manifest=budget.manifest,
            rules=RULES,
        )
        finish(report, env, budget)
        space()
        return report


def decide(r, g, env, budget):
    from snowrecon_restation import nearest

    routes = r.pop("paths")
    mask = r.pop("mask", None)
    crs = core.local_crs(g)
    road_m, road = b.access(r["low"], env[3])
    if road_m > 1000 and r["mode"] == "natural":
        station = nearest(lidar.stations(g), env[3])
        if station:
            (road_m, road), chosen = station
            r["low"] = chosen["point"]
    r["point"] = r["low"]
    r["paths"] = {k: sh.geometry.mapping(v) for k, v in routes.items()}
    if not road:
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
            region="Kamikawa" if name == "富良野市" else "Shiribeshi",
            version=version,
            source=source,
        )

    if floor("G02-22") != "pass" and name == "富良野市":
        version = "v2"
    r["floor"] = floor("G02-22")
    if r["floor"] != "pass":
        return "snow"
    budget.missing.clear()
    if not budget.reserve(c.tiles(bst.cat_window(road, r["top"], crs)), 0):
        r["missing"] = sorted(budget.missing)
        return "missing"
    cat = bst.cat_route(road, r["top"], crs)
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
        r["avoidance"] = avoid(
            mask, {k: core.to_metres(v, crs) for k, v in routes.items()}
        )
        r["steep_mask"] = sh.geometry.mapping(core.from_metres(mask, crs))
        if r["avoidance"]["verdict"] == "fail":
            return "steep"
    grid, dst, _ = lidar.resample(g, *lidar.surface(g)[:2], 3)
    lift = bst.lift_line(core.to_metres(g, crs), grid, dst, crs, road)
    r["tbar"] = bool(lift and g.covers(lift[1]))
    needs = fringe.resume.needs(
        r["mode"] == "natural", r["tbar"], None, name in b.VERIFY_TOWNS
    )
    if floor("G02-12") == "pass":
        needs.remove("mesh_src=G02-22")
    if version == "v2":
        needs.append("Kamikawa v2")
    if r["miss"]:
        needs.append("discretion")
    r["needs"] = needs
    return "eligible"


def targets_for_rays():
    targets = {
        k: v["point"]
        for k, v in b.read(inputs.VIEW_FIRST)["targets"].items()
        if k != "kiroro"
    }
    targets["tokachidake"] = b.read(inputs.FURANO_FOLLOWUP)["targets"]["tokachidake"]
    return targets


def finish(d, env, budget):
    listed = {
        m["name"]
        for district in b.read(inputs.DOYU_TABLE)["districts"].values()
        for m in district["municipalities"]
    }
    d["listed"] = {n: n in listed for n in [*TOWNS, "札幌市"]}
    targets = targets_for_rays()
    rays = mid.RayCache()
    d.update(targets=targets, rays=rays.pins)

    def load(x, y, z):
        if f"{z}/{x}/{y}" in budget.verified:
            return budget.load(x, y, z)

    for name, t in d["towns"].items():
        rows = t.get("rows", [])
        picks = [
            r
            for r in rows
            if r.get("seed") or r["gate"] == "native" or (r.get("relief") or 0) >= 140
        ]
        if not picks:
            continue
        parts = list(restore(d["archives"][TOWNS[name]]))
        index = {c.digest(p[0]): p for p in parts}
        d["adjacent"].update(neighbours(picks, parts, env, d["shapes"]))
        audited = {}
        for r in sorted(picks, key=lambda r: order(t, r)):
            base = [index[k] for k in r["lots"]]
            g = sh.union_all([p[0] for p in base])
            r.update(id=c.digest(g)[:12], town=name)
            if r["gate"] == "native":
                with patch.object(lidar, "load", budget.load), patch.object(
                    lidar, "prefetch", lambda g: None
                ):
                    r["gate"] = decide(r, g, env, budget)
                if r["gate"] == "eligible" and any(
                    t["records"][k]["review"] for k in r["lots"]
                ):
                    r["gate"] = "sliver_review"
                if r["gate"] == "eligible":
                    for k, p in zip(r["lots"], base):
                        audited[k] = p
            if (r.get("seed") or r["gate"] == "eligible") and "view" not in r:
                budget.acquire(view.keys(g))
                r["view"] = previous.viewpoints(g, load, rays, targets)
        if audited:
            refs = mid.audit(list(audited.values()))
            require(refs, "#128 mismatch")
            for r in picks:
                if r["gate"] == "eligible":
                    r.update(
                        audit=True,
                        refs=[index[k][1] for k in r["lots"]],
                        details=[t["records"][k] for k in r["lots"]],
                        archives=[index[k][2] for k in r["lots"]],
                    )
        print(name, Counter(r["gate"] for r in picks), flush=True)
    d.update(
        downloaded=sorted(budget.downloaded),
        controls=sorted(budget.controls),
        network_bytes=budget.network_bytes,
    )


def status(r):
    if r.get("review") or r["gate"] == "sliver_review":
        return "sliver_review"
    if r["gate"] == "eligible":
        return (
            "discretion"
            if r.get("miss")
            else (
                "steep_warning"
                if r.get("avoidance")
                else "conditional" if r["needs"] else "pass"
            )
        )
    if (
        any(
            0 < limit - r[key] <= 10
            for key, limit in [
                ("relief", 150),
                ("relief_1a", 150),
                ("median", 150),
                ("p25", 135),
                ("graded_3m", 150),
                ("graded_5m", 150),
            ]
            if r.get(key) is not None
        )
        or 1000 < r.get("road_m", 0) <= 1100
        or 1500 < r.get("near", 0) <= 1600
    ):
        return "near_miss"
    return "fail"


def eligible(d):
    return sorted(
        [
            r
            for r in d["sapporo"]
            + [r for t in d["towns"].values() for r in t.get("rows", [])]
            if r["gate"] == "eligible"
        ],
        key=lambda r: (len(r["lots"]), r["town"], r["id"]),
    )


def packet(d):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(
        "lot_count site town lane lot 所在 地番 area_m2 archive_sha256 needs".split()
    )
    for r in eligible(d):
        for k, p, detail, h in zip(r["lots"], r["refs"], r["details"], r["archives"]):
            writer.writerow(
                [
                    len(r["lots"]),
                    r["id"],
                    r["town"],
                    "verify-doyu" if d["listed"][r["town"]] else "base",
                    k,
                    p["所在"],
                    p["地番"],
                    detail["area"],
                    h,
                    "+".join(r["needs"]),
                ]
            )
    return f.getvalue()


def ledger(d):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    fields = "area near relief coverage_ratio relief_1a median p25 graded_3m graded_5m steep road_m".split()
    writer.writerow(
        [
            "scope",
            "town",
            "lot_count",
            "lots",
            "status",
            "gate",
            *fields,
            "overlaps_m2_pct_max_width_m",
            "needs",
            "agreement",
        ]
    )

    def lot(scope, name, k, v):
        writer.writerow(
            [
                scope,
                name,
                1,
                k,
                "sliver_review" if v["review"] else "fail" if v["blocks"] else "clear",
                "+".join(v["blocks"] + ["review:" + k for k in v["review"]]),
                *(v.get(key) for key in fields),
                fringe.encode(v["overlaps"]).strip(),
                "",
                "",
            ]
        )

    for name, t in sorted(d["towns"].items()):
        for k, v in sorted(t.get("records", {}).items()):
            lot("lot", name, k, v)
    seen = set()
    for name, rows in [
        (name, t.get("rows", [])) for name, t in sorted(d["towns"].items())
    ] + [("札幌市", d["sapporo"])]:
        for r in rows:
            keys = r["lots"] or r["amx"]
            writer.writerow(
                [
                    "audit" if "amx" in r else "assembly",
                    name,
                    len(keys),
                    "+".join(k[:16] for k in keys),
                    status(r),
                    r["gate"],
                    *(r.get(key) for key in fields),
                    "",
                    "+".join(r.get("needs", [])),
                    r.get("agreement", ""),
                ]
            )
            for k in sorted(r.get("adjacent", {})):
                if k not in seen:
                    lot("adjoining", name, k, d["adjacent"][k])
                seen.add(k)
    return f.getvalue()


def enrich(d):
    ops = b.read(inputs.SAPPORO_FEWLOT_OPS)["rows"]
    sweep = next(
        r for r in b.read(inputs.DISCRETION_SWEEP)["rows"] if r["town"] == "札幌市"
    )
    for r in d["sapporo"]:
        r["status"] = status(r)
        if r["source"] == 117:
            r.update(
                paths=dict(cat=sh.geometry.mapping(sh.LineString(sweep["cat_path"]))),
                view=dict(clear=sweep["visible"]),
                identity=sweep["outline"],
            )
        else:
            variant = r["source"] == 116
            op = next(
                o for o in ops if (o["variant"] if variant else o["hash"] == r["id"])
            )
            r["ops"] = op["hash"]
            evidence = op["variant"] if variant else op
            r["view"] = dict(
                clear=[
                    k
                    for k, v in evidence["view"].items()
                    if v["bare_m"] is not None
                    and v["bare_m"] >= inputs.MIN_VIEW_CLEARANCE_M
                ]
            )
    for t in d["towns"].values():
        t.pop("edges", None)
        t["census"] = {
            str(n): dict(
                Counter(r["gate"] for r in t.get("rows", []) if len(r["lots"]) == n)
            )
            for n in range(1, 6)
        }
        for r in t.get("rows", []):
            r["review"] = [k for k in r["lots"] if t["records"][k]["review"]]
            r["status"] = status(r)
            if r["gate"] != "eligible":
                r.pop("paths", None)
    sites = eligible(d)
    d["sites"] = [r["id"] for r in sites]
    for r in sites:
        r["status"] = status(r)
        r["shares"] = [
            q["id"]
            for q in sites
            if q is not r and set(q["lots"]).intersection(r["lots"])
        ]
        r["geometry"] = sh.geometry.mapping(
            sh.union_all([sh.geometry.shape(d["shapes"][k]) for k in r["lots"]])
        )
        r["area"] = sum(v["area"] for v in r["details"])
        r["roles"] = {}
        for k, v in zip(r["lots"], r["details"]):
            g = sh.geometry.shape(d["shapes"][k])
            roles = ["base"]
            if g.covers(sh.Point(r["point"])):
                roles.append("station")
            if r.get("top") and g.covers(sh.Point(r["top"])):
                roles.append("upper")
            if v["road"]:
                roles.append("road")
            if any(
                key != "cat" and g.intersects(sh.geometry.shape(path))
                for key, path in r.get("paths", {}).items()
            ):
                roles.append("return")
            r["roles"][k] = roles


def publish(d):
    enrich(d)
    (ROOT / inputs.VERIFIED_FRINGE_PACKET).write_text(packet(d))
    (ROOT / inputs.VERIFIED_FRINGE_LEDGER).write_text(ledger(d))
    (ROOT / inputs.VERIFIED_FRINGE).write_text(
        fringe.encode(inputs.stamped(inputs.VERIFIED_FRINGE, d))
    )
    print(
        len(d["sites"]),
        "audited configurations",
        len(d["downloaded"]),
        "new DEM requests",
        len(d["manifest"]),
        "tile records",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--towns", choices=[",".join(TOWNS)], required=True)
    parser.add_argument("--sapporo-audit", action="store_true", required=True)
    parser.add_argument("--max-new-tiles", type=int, default=6000)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 6000, "tile cap")
    d = run(args.max_new_tiles)
    publish(d)


if __name__ == "__main__":
    main()
