"""Run 121. Offline archive joins and a separate Sweet Grass evaluation."""

from collections import Counter, defaultdict
from pathlib import Path
from functools import lru_cache
from itertools import combinations
from unittest.mock import patch
import argparse, csv, io, json, os, shutil, subprocess, hashlib
import numpy as np
import shapely as sh
import snowrecon_discretion_sweep as prior
import snowrecon_skithrough_preview as ski
import snowrecon_g02_22_resume as resume
import snowrecon_route_layers as rl
from snowrecon_discretion_sweep import b, bst, c, native, previous, inputs, require, view, fringe, hb
from snowrecon_batch import core, lidar, terrain

ROOT = inputs.ROOT
TMP = Path("/tmp/sr121")
RULES = b.read("scripts/snowrecon_site_rules.json")
MID = "b9a9db0917b5de2531ecca1ffe9d52c40f4dcd73"
FURANO = "2856e8a7d2d337290eadf2efa217b232a958c708"


def space():
    require(shutil.disk_usage("/").free > 4 * 2**30, "disk floor")
    require(sum(p.stat().st_size for p in TMP.iterdir()) <= 2 * 2**30, "scratch cap")


def preflight():
    pins = {}
    for k, h in b.read(inputs.FEWLOT_FURANO)["controls"].items():
        raw = native.fetch(k)
        require(raw and hashlib.sha256(raw).hexdigest() == h, "control drift")
        pins[k] = h
    return pins


def stage_one(name, path):
    with native.guarded(), patch.object(view, "space", space), patch.object(
        ski, "priority", lambda r: r["town"]
    ):
        ski.prepare(TMP, {name: path}, {name: dict(town=name)})


def stage(pool):
    paths = previous.archives(b.read(inputs.VIEW_FIRST))
    with native.guarded(), patch.object(view, "space", space), patch.object(
        view, "allowed", prior.allowed
    ):
        pins = preflight()
        print("Controls", pins, flush=True)
    jobs = [pool.submit(stage_one, name, path) for name, path in paths.items()]
    for job in jobs:
        job.result()
    return paths, pins


def otaru(lots, idx, pistes, public):
    """Reconstruct the two original steep stops and parent corridor by exact union pin."""
    name = "小樽市"
    # An earlier report is only a hint. Always rejoin and check the full union
    # against the original Run 93 hash before using a cached lot list.
    if (ROOT / inputs.SWEETGRASS_NISEKO).exists():
        saved = b.read(inputs.SWEETGRASS_NISEKO)
        wanted = {
            r["outline"]
            for r in b.read(inputs.RESUME)["groups"]["otaru"]["rows"]
            if r["gate"] == "steep"
            or (
                r["gate"] == "corridor"
                and prior.miss(r)
                and float(prior.miss(r)["shortfall_m"]) <= hb.MARGIN
            )
        }
        cached = {
            r.get("outline"): r["lots"]
            for r in saved["rows"]
            if r.get("outline") in wanted and r.get("lots")
        }
        table = {c.digest(g): g for g, _, _ in lots}
        if set(cached) == wanted and all(
            set(keys) <= table.keys() and c.digest(sh.union_all([table[k] for k in keys])) == pin
            for pin, keys in cached.items()
        ):
            return cached
    old = resume.old
    spec = old.result_town(b.read(inputs.CURRENT_SEARCH)["groups"], name)
    ((_, _, area, boundary, _),) = old.windows({name: spec})
    sh.prepare(area)
    sh.prepare(boundary)
    subset = [p for p in lots if area.intersects(p[0]) and boundary.covers(p[0])]
    _, _, studies, paths = old.pipeline.current_inventory(name, subset, idx, public, pistes)
    return {
        c.digest(sh.union_all([subset[i][0] for i in group])): [c.digest(subset[i][0]) for i in group]
        for group in [*[s[1] for s in studies], *paths]
    }


def layers():
    mask = sh.union_all(
        [
            sh.geometry.shape(ft["geometry"]).envelope.buffer(0.03)
            for ft in b.scan.boundaries()
            if ft["properties"]["N03_004"] in view.TOWNS
        ]
    )
    sh.prepare(mask)
    road = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: road(mask=mask)):
        idx = b.layers(mask)
    trees, pins = view.road_index(idx[4])
    require(pins == b.read(inputs.VIEW_FIRST)["roads"], "road pins")
    return idx, b.ski_index(), bst.public_index(mask), b.scan.combined_roads(idx[4], trees[1])


SOURCES = (
    "view_first",
    "cache_complete",
    "backlog_105",
    "view_clear_dem1a",
    "skithrough_preview",
    "candidate_book",
    "candidate_book_v2",
    "g02_22_resume",
    "niseko_g02_22",
    "fringe_g02_22",
    "backlog_106",
    "lot_min",
    "lift_growth",
    "discretion_sweep",
)
PINS = {
    "fewlot": (prior.REFS["fewlot"], prior.PINS["fewlot"]),
    "niseko_midlot": (MID, "d866d5faf4c17635be98550c518e4695fd5fdfc115255c6d38c705c30753fee3"),
}


def sources():
    docs = {k: b.read(f"docs/snowrecon_{k}.json") for k in SOURCES}
    for k, (commit, pin) in PINS.items():
        raw = subprocess.check_output(
            ["git", "--no-lazy-fetch", "show", commit + ":docs/snowrecon_" + k + ".json"], cwd=ROOT
        )
        require(hashlib.sha256(raw).hexdigest() == pin, "source drift")
        docs[k] = json.loads(raw)
    return docs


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


def status(r):
    mode, miss = vertical(r)
    if miss:
        r["miss"] = miss
    road = r.get("road_m")
    if road is not None and road > 1000:
        r["road_over_m"] = str(prior.Decimal(str(road)) - 1000)
    if (
        r["live"] in ("conditional", "discretion", "find", "passed", "improved", "no_reduction")
        and mode
        and (not miss or float(miss["shortfall_m"]) <= hb.MARGIN)
    ):
        return "discretion" if miss else "conditional"
    if (miss and float(miss["shortfall_m"]) <= 10) or (road and 1000 < road <= 1100):
        return "near_miss"
    return "fail"


def ledger(docs):
    towns = docs["view_first"]["towns"]
    rows = []

    def add(name, path, parent, m, keys=None):
        town = m.get("town") or parent.get("town")
        if town not in towns:
            return
        r = dict(
            source=name,
            path=path,
            town=town,
            id=parent.get("id") or parent.get("fingerprint") or m.get("outline") or path,
            live=m.get("gate", "conditional"),
            needs=m.get("needs") or [],
        )
        for k in (
            "outline",
            "floor",
            "steep",
            "median",
            "p25",
            "road_m",
            "dem1a_sha256",
            "coverage_ratio",
            "graded_3m",
            "graded_5m",
            "relief_1a",
            "cat",
            "tbar",
        ):
            if k in m and not isinstance(m[k], (dict, list)):
                r[k] = m[k]
        if "graded" in m:
            r["graded_3m"], r["graded_5m"] = m["graded"]
        if "relief" in m:
            r["relief_1a"] = m["relief"]
        if keys:
            r["lots"] = sorted(keys)
        r["status"] = status(r)
        rows.append(r)

    for name in (*SOURCES[:5], "fewlot", "niseko_midlot", "discretion_sweep"):
        doc = docs[name]
        for part in ("seeds", "variants") if name == "niseko_midlot" else ("rows",):
            for i, row in enumerate(doc[part]):
                path = f"{part}/{i}"
                if name == "discretion_sweep":
                    add(name, path, row, dict(row, **row["gates"], gate=row["tier"]), row["lots"])
                    continue
                for p, m in prior.records(row, path):
                    if m.get("coverage_ratio") != 1:
                        continue
                    keys = row.get("lots")
                    if name == "backlog_105" and m["gate"] == "find":
                        keys = doc["sites"][0]["audit"]["hashes"]
                    add(name, p, row, m, keys)
    # Include the historical search ledgers as well as their published cards.
    growth = {
        v["fingerprint"]: s["lots"] + [x["fingerprint"] for x in v["added"]]
        for s in docs["lift_growth"]["seeds"]
        for v in s["variants"]
    }
    for name in ("g02_22_resume", "niseko_g02_22", "fringe_g02_22", "backlog_106"):
        d = docs[name]
        for p, m in prior.records(d, ""):
            if m.get("coverage_ratio") != 1:
                continue
            parent = m
            if "/trims/" in p:
                parent = d
                for k in p.split("/trims")[0].strip("/").split("/"):
                    parent = parent[int(k)] if isinstance(parent, list) else parent[k]
            add(name, p, parent, m, growth.get(m.get("outline")))
    for name in (
        "candidate_book",
        "candidate_book_v2",
        "g02_22_resume",
        "niseko_g02_22",
        "fringe_g02_22",
        "backlog_105",
        "backlog_106",
        "lot_min",
    ):
        doc = docs[name]
        cards = (
            [r["site"] for r in doc["rows"] if "site" in r]
            if name == "lot_min"
            else doc.get("sites", doc.get("groups"))
        )
        for i, card in enumerate(cards):
            for j, item in enumerate([card, *card.get("alternatives", [])]):
                keys = [c.digest(sh.geometry.shape(p["geometry"])) for p in item["map"]["parcels"]]
                add(name, f"card/{i}/{j}", item, item, keys)
        if "decision_only" in doc:
            add(name, "decision_only", dict(town="赤井川村"), doc["decision_only"])
    known = {r["dem1a_sha256"]: r["lots"] for r in rows if "lots" in r and r.get("dem1a_sha256")}
    published = {r["id"].split("-")[-1]: r["lots"] for r in rows if r["path"].startswith("card/")}
    for r in rows:
        keys = known.get(r.get("dem1a_sha256")) or published.get(str(r.get("outline"))[:12])
        if keys:
            r.setdefault("lots", keys)
        r["promising"] = (
            r["status"] in ("conditional", "discretion")
            or float(r.get("miss", {}).get("shortfall_m", 99)) <= hb.MARGIN
        )
    return rows


def overlap(g, tree, crs):
    parts = [g.intersection(tree.geometries[i]) for i in tree.query(g, predicate="intersects")]
    return core.to_metres(sh.union_all(parts), crs).area if parts else 0.0


def describe(item, name, env, registry):
    g, p, h = item
    idx, pistes, public, roads = env
    crs = core.local_crs(g)
    national = overlap(g, public, crs)
    restricted = overlap(g, idx[0], crs)
    farm = overlap(g, idx[1], crs)
    land = b.status(g, idx)
    resort = b.ski_overlap(g, pistes)
    flags = []
    if national:
        flags.append("国有林")
    if restricted > national:
        flags.append("保安林")
    if farm or land not in ("none", "notice"):
        flags.append("land")
    if resort:
        flags.append("ski area")
    if registry:
        flags.append("verify-doyu")
    hits = roads.query(g, predicate="intersects")
    return dict(
        town=name,
        **p,
        geometry=sh.geometry.mapping(g),
        archive_sha256=h,
        area_m2=core.to_metres(g, crs).area,
        restricted_m2=restricted,
        national_m2=national,
        farm_m2=farm,
        land=land,
        classes=flags or ["clearable"],
        road=sorted({"GSI" if i in getattr(roads, "rdcl", {}) else "OSM" for i in hits}),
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


def adjacency(rows, paths, env, docs, replay=None):
    parcels = {}
    groups = {}
    for name in sorted({r["town"] for r in rows if r["promising"] or r["live"] == "steep"}):
        space()
        members = list(ski.read_lots(TMP, paths[name]))
        index = sh.STRtree([x[0] for x in members])
        bykey = {c.digest(g): i for i, (g, p, h) in enumerate(members)}
        registry = docs["view_first"]["towns"][name]["registry"]
        if name == "小樽市":
            recovered = replay() if replay else otaru(members, *env[:3])

        @lru_cache(None)
        def edges(k):
            return graph_for(members[bykey[k]][0], index, members, env[0][-1])

        def store(i):
            k = c.digest(members[i][0])
            if k not in parcels:
                parcels[k] = describe(members[i], name, env, registry)
            return k

        for r in rows:
            if r["town"] != name or not (r["promising"] or r["live"] == "steep"):
                continue
            if not r.get("lots"):
                require(name == "小樽市" and r["outline"] in recovered, "unresolved " + r["path"])
                r["lots"] = sorted(recovered[r["outline"]])
            keys = tuple(r["lots"])
            token = hashlib.sha256("".join(keys).encode()).hexdigest()
            r["group"] = token
            if token in groups:
                continue
            links = defaultdict(dict)
            for k in keys:
                require(k in bykey, "archive mismatch " + r["id"] + " " + k)
                store(bykey[k])
                for j, link in edges(k).items():
                    other = store(j)
                    if other not in keys:
                        links[other][k] = link
            groups[token] = dict(town=name, lots=keys, adjoining=dict(links), registry=registry)
        print(name, len(groups), len(parcels), flush=True)
    return parcels, groups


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


class Tiles:
    def __init__(self, cap):
        self.cap = cap - 3
        self.fetched = set()
        self.manifest = {}
        self.paths = {}

    def reserve(self, g):
        from concurrent.futures import ThreadPoolExecutor

        keys = view.keys(g)
        todo = []
        for k in keys:
            if k in self.manifest:
                continue
            p = next(
                (
                    p
                    for p in (
                        view.native_path(k),
                        previous.cached(k),
                        TMP / (k.replace("/", "-") + ".png"),
                    )
                    if p.is_file() and p.stat().st_size
                ),
                None,
            )
            if p:
                self.manifest[k] = view.digest(p)
                self.paths[k] = p
            elif len(todo) + len(self.fetched) < self.cap:
                todo.append(k)
        if todo:
            with ThreadPoolExecutor(4) as pool:
                for k, raw in zip(todo, pool.map(native.fetch, todo)):
                    space()
                    self.fetched.add(k)
                    if raw:
                        p = TMP / (k.replace("/", "-") + ".png")
                        p.write_bytes(raw)
                        self.paths[k] = p
                        self.manifest[k] = view.digest(p)
                    else:
                        self.manifest[k] = "404"
        return [k for k in keys if k not in self.paths]

    @lru_cache(192)
    def load(self, x, y, z):
        k = f"{z}/{x}/{y}"
        if k not in self.paths:
            return None
        return read(str(self.paths[k]), self.manifest[k])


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
        r = {k: m[k] for k in ("coverage_ratio", "relief_1a", "graded_3m", "graded_5m", "dem1a_sha256")}
        if not m["return_msr"]:
            return dict(r, gate="coverage")
        r.update(
            median=m["return_msr"]["median"], p25=m["return_msr"]["p25"], steep=m["steep_msr"]["median"]
        )
        mode, miss = vertical(r)
        if not mode or (miss and float(miss["shortfall_m"]) > hb.MARGIN):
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


def choices(rows, groups, parcels, docs):
    blocked = [set(r["lots"]) for r in docs["niseko_midlot"]["seeds"]]
    seen = {tuple(r["lots"]) for r in rows if r.get("lots")}
    selected = {}
    for r in rows:
        if r["live"] == "steep":
            selected[tuple(r["lots"])] = dict(
                town=r["town"], lots=r["lots"], parents=[r["group"]], replay=r["outline"]
            )
    for token, group in groups.items():
        seed = group["lots"]
        if len(seed) >= RULES["site_lots_max"] or any(keys.intersection(seed) for keys in blocked):
            continue
        if not any(r.get("group") == token and r["promising"] for r in rows):
            continue
        for count in (1, 2):
            if len(seed) + count > RULES["site_lots_max"]:
                continue
            for plus in combinations(sorted(group["adjoining"]), count):
                keys = tuple(sorted((*seed, *plus)))
                if keys in seen or any(x.intersection(keys) for x in blocked):
                    continue
                selected.setdefault(keys, dict(town=group["town"], lots=keys, parents=[]))[
                    "parents"
                ].append(token)
    return sorted(selected.values(), key=lambda r: ("replay" not in r, len(r["lots"]), r["lots"]))


def plan(r, parcels, geoms, strips):
    keys = r["lots"]
    lower = []
    upper = []
    for k in keys:
        p = parcels[k]
        if set(p["classes"]) & {"国有林", "land", "ski area"}:
            return "blocked"
        (upper if p["restricted_m2"] else lower).append(k)
    if not lower:
        return "base"
    r["base"] = lower
    r["ski"] = upper
    a = [geoms[k] for k in lower]
    z = [geoms[k] for k in upper]
    crs = core.local_crs(a[0])
    if len(a) > 1 and len(list(b.scan.components(list(range(len(a))), b.graph(a, strips)))) != 1:
        return "adjacency"
    if z:
        edges = b.graph(a + z, strips, minimum=30)
        if any(not any(i < len(a) and j == k for i, j in edges) for k in range(len(a), len(a + z))):
            return "ski_edge"
    if b.seam_overlap(a + z, crs):
        r["seam_m2"] = largest_overlap(a + z, crs)
        return "seam"
    base = sh.union_all(a)
    ha = core.to_metres(base, crs).area / 10000
    r["base_ha"] = ha
    if ha < 3 or sum(parcels[k]["area_m2"] for k in upper) > 3 * ha * 10000:
        return "area"
    g = sh.union_all(a + z)
    r["outline"] = c.digest(g)
    if r.get("replay"):
        require(r["outline"] == r["replay"], "steep outline")
    return g, base


def evaluate(r, g, base, tile, roads, registry, cat):
    paths = r.pop("paths")
    mask = r.pop("mask", None)
    crs = core.local_crs(g)
    low, top = r["low"], r["top"]
    distance, road = b.access(low, roads)
    if not road:
        return "road_missing"
    r["road_m"] = distance
    if distance > 1000:
        return "road"

    def floor(source):
        return b.floor(r["town"], low, region="Shiribeshi", version="v1", source=source)

    r["floor"] = floor("G02-22")
    if r["floor"] != "pass":
        return "floor"
    missing = tile.reserve(bst.cat_window(road, top, crs))
    if missing:
        r["missing"] = missing
        return "dem1a_pending"
    route = cat(tuple(road), tuple(top), crs)
    if not route or not route["feasible"] or route["max_grade"] > 25:
        return "cat"
    paths["cat"] = sh.LineString(route["path"])
    src = lidar.surface(g)
    grid, dst, _ = lidar.resample(g, *src[:2], 3)
    lift = bst.lift_line(core.to_metres(base, crs), grid, dst, crs, road)
    if lift and not base.covers(lift[1]):
        return "lift"
    r["tbar"] = bool(lift)
    r["cat"] = True
    r["both"] = floor("G02-12") == "pass"
    natural = r["mode"] == "natural"
    r.update(
        fringe.resume.efficiency(route, r["median"] if natural else min(r["graded_3m"], r["graded_5m"]))
    )
    r["needs"] = resume.needs(natural, bool(lift), None, registry)
    if r["both"]:
        r["needs"].remove("mesh_src=G02-22")
    if r["ski"]:
        r["needs"].append("allow_skithrough")
    if r["miss"]:
        r["needs"].append("discretion")
    r["paths"] = {k: sh.geometry.mapping(v) for k, v in paths.items()}
    if mask is not None:
        require(not mask.is_empty, "empty steep mask")
        r["avoidance"] = avoid(mask, {k: core.to_metres(v, crs) for k, v in paths.items()})
        r["steep_mask"] = sh.geometry.mapping(core.from_metres(mask, crs))
        if r["avoidance"]["verdict"] == "fail":
            return "steep"
    return "eligible"


def run_jobs(rows, groups, parcels, docs, env, tile, pool):
    idx, pistes, public, roads = env
    geoms = {k: sh.geometry.shape(v["geometry"]) for k, v in parcels.items()}
    trials = choices(rows, groups, parcels, docs)
    jobs = []
    print("Plan", len(trials), flush=True)
    for i, r in enumerate(trials):
        space()
        result = plan(r, parcels, geoms, idx[-1])
        if isinstance(result, str):
            r["gate"] = result
            continue
        g, base = result
        if b.ski_overlap(g, pistes) or b.status(g, idx) not in ("none", "notice"):
            r["gate"] = "land"
            continue
        missing = tile.reserve(g)
        if missing:
            r.update(gate="dem1a_pending", missing=missing)
            continue
        data = {k: (str(tile.paths[k]), tile.manifest[k]) for k in view.keys(g)}
        jobs.append((r, g, base, pool.submit(measure, (g, base, data))))
        if len(jobs) % 50 == 1:
            print("Queued", i, len(jobs), len(tile.fetched), flush=True)
    print("Native", len(jobs), flush=True)
    cat = lru_cache(100)(bst.cat_route)
    for i, (r, g, base, job) in enumerate(jobs):
        r.update(job.result())
        if "gate" not in r:
            r["gate"] = evaluate(
                r, g, base, tile, roads, docs["view_first"]["towns"][r["town"]]["registry"], cat
            )
        if i % 25 == 0 or "replay" in r:
            print("Measured", i, r["gate"], Counter(v.get("gate") for v in trials), flush=True)
    return trials


def heights(parcels, groups, tile):
    for k, p in parcels.items():
        g = sh.geometry.shape(p["geometry"])
        missing = tile.reserve(g)
        if missing:
            p.update(missing=missing)
            continue
        raw, _, ratio, _, _, inside, _ = lidar.surface(g, masks=True)
        values = raw[inside]
        p["coverage_ratio"] = ratio
        if ratio == 1 and len(values):
            p.update(min_m=float(values.min()), max_m=float(values.max()))
    for group in groups.values():
        base = [parcels[k] for k in group["lots"]]
        relief = {}
        for key in group["adjoining"]:
            other = parcels[key]
            contribution = None
            if all("min_m" in x for x in [*base, other]):
                lo = min(x["min_m"] for x in base)
                hi = max(x["max_m"] for x in base)
                contribution = max(0, other["max_m"] - hi) + max(0, lo - other["min_m"])
            relief[key] = contribution
        group["additional_relief_m"] = relief


def rank(r):
    return (
        len(r["lots"]),
        len(r["needs"]),
        "avoidance" in r,
        *(k not in r["view"]["clear"] for k in ("yotei", "niseko", "rusutsu")),
        not r["both"],
        min(r["km"].values()),
        r["cat_km_per_100m"],
        r["road_m"],
        r["outline"],
    )


def finalize(rows, groups, parcels, trials, docs, tile, coarse):
    import snowrecon_handoff_audit as audit

    targets = {k: v["point"] for k, v in docs["view_first"]["targets"].items()}
    lifts = docs["view_first"]["lifts"]

    @lru_cache(None)
    def observers(k):
        return previous.viewpoints(sh.geometry.shape(parcels[k]["geometry"]), tile.load, coarse, targets)

    winners = []
    for i, r in enumerate(trials):
        r["live"] = (
            "steep" if "avoidance" in r else "conditional" if r["gate"] == "eligible" else r["gate"]
        )
        r["status"] = status(r)
        if r["gate"] != "eligible":
            continue
        parts = [parcels[k] for k in r["lots"]]
        source = {audit.key(p): sh.geometry.shape(p["geometry"]) for p in parts}
        shapes, errors = audit.match(
            dict(
                parcel_count=len(parts),
                parcels=[dict(所在=p["所在"], 地番=p["地番"]) for p in parts],
                parcel_geometries=[p["geometry"] for p in parts],
            ),
            source,
        )
        require(not errors and len(shapes) == len(parts), "audit")
        r["audit"] = "ok"
        g = sh.union_all(shapes)
        r["km"] = {k: core.hav_km(r["low"][::-1], v["point"][::-1]) for k, v in lifts.items()}
        # The 10 m UTM lattice is globally anchored. Reuse a lot across variants.
        views = [observers(k) for k in r["lots"]]
        best = max(
            (v for v in views if v["samples"]),
            key=lambda v: (len(v["clear"]), "yotei" in v["clear"], v["point"][2]),
        )
        r["view"] = {k: best[k] for k in ("point", "clear", "margins")}
        r["status"] = (
            "discretion"
            if r["miss"]
            else "steep_warning" if "avoidance" in r else "conditional" if r["needs"] else "pass"
        )
        r["roles"] = {}
        for k, p in zip(r["lots"], shapes):
            roles = []
            if k in r["base"]:
                roles.append("base")
            if k in r["ski"]:
                roles.append("ski-through")
            if p.covers(sh.Point(r["top"])):
                roles.append("upper")
            if p.covers(sh.Point(r["low"])):
                roles.append("access")
            if any(p.intersects(sh.geometry.shape(v)) for n, v in r["paths"].items() if n != "cat"):
                roles.append("return")
            r["roles"][k] = roles
        require(all("return" not in r["roles"][k] for k in r["ski"]), "protected return")
        winners.append(r)
        print("Qualified", i, r["town"], len(r["lots"]), r["status"], flush=True)
    replay = {r["replay"]: r for r in trials if "replay" in r}
    for row in rows:
        if row["live"] == "steep":
            result = replay[row["outline"]]
            require(
                result.get("dem1a_sha256") == row["dem1a_sha256"] and row["steep"] == result["steep"],
                "replay drift",
            )
            row.update(status=result["status"], sweet=result["gate"], needs=result.get("needs", []))
    return [r["outline"] for r in sorted(winners, key=rank)]


def extend_groups(extra, pp, gg, parcels, groups, trials, tile):
    index = {r["id"]: r["group"] for r in extra}
    for r in trials:
        if r["gate"] == "eligible":
            r["group"] = index[r["outline"]]
    parcels.update(pp)
    groups.update(gg)
    heights(parcels, groups, tile)


def selections(trials, groups, ranked):
    # Base-only additions and overlapping alternatives stay in the report.
    by_id = {r["outline"]: r for r in trials if r["gate"] == "eligible"}
    used = set()
    reasons = {}
    for key in ranked:
        r = by_id[key]
        useful = {k for k, v in r["roles"].items() if set(v) & {"upper", "access", "return"}}
        if not any(set(r["lots"]) - set(groups[t]["lots"]) <= useful for t in r["parents"]):
            reasons[key] = "base_only_addition"
        elif used.intersection(r["lots"]):
            reasons[key] = "shared_lot"
        else:
            reasons[key] = "shortlisted"
            used.update(r["lots"])
    return reasons


def largest_overlap(parts, crs):
    return max(
        core.to_metres(a.intersection(b), crs).area for i, a in enumerate(parts) for b in parts[:i]
    )


def packet(d, all_rows=False):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    if all_rows:
        fields = "source path id town live sweet status selection seam_m2 relief_1a median p25 graded_3m graded_5m steep road_m floor coverage_ratio".split()
        writer.writerow(fields + ["metric", "measured_m", "shortfall_m", "road_over_m", "needs", "lots"])
        for i, row in enumerate(d["rows"] + d["trials"]):
            r = (
                row
                if "source" in row
                else dict(
                    row,
                    source="run121",
                    sweet=row["gate"],
                    path=str(i - len(d["rows"])),
                    id=row.get("outline") or "+".join(row["lots"]),
                )
            )
            miss = r.get("miss") or {}
            writer.writerow(
                [r.get(k) for k in fields]
                + [miss.get(k) for k in ("metric", "measured_m", "shortfall_m")]
                + [r.get("road_over_m"), "+".join(r.get("needs", [])), "+".join(r.get("lots", []))]
            )
    else:
        writer.writerow("lot_count town site status needs 所在 地番 roles".split())
        for key in d["sites"]:
            r = next(r for r in d["trials"] if r.get("outline") == key)
            if r.get("miss") or r.get("avoidance"):
                continue
            for k in r["lots"]:
                p = d["parcels"][k]
                writer.writerow(
                    [
                        len(r["lots"]),
                        r["town"],
                        key,
                        r["status"],
                        "+".join(r["needs"]),
                        p["所在"],
                        p["地番"],
                        "+".join(r["roles"][k]),
                    ]
                )
    return out.getvalue()


def publish(rows, parcels, groups, trials, ranked, tile, coarse, pins):
    for row in rows:
        row.setdefault("sweet", row["live"])
    reasons = selections(trials, groups, ranked)
    for trial in trials:
        if trial["gate"] == "eligible":
            trial["selection"] = reasons[trial["outline"]]
    data = dict(
        rows=rows,
        parcels=parcels,
        groups=groups,
        trials=trials,
        ranked=ranked,
        sites=[k for k in ranked if reasons[k] == "shortlisted"],
        rules=RULES,
        pins=PINS,
        discretion="88efbb6ce31b072419df468edd888d1bf31fdc3a",
        excluded_furano=FURANO,
        controls=pins,
        native=tile.manifest,
        downloaded=sorted(tile.fetched),
        coarse=coarse.pins,
        census={t: dict(Counter(r["source"] for r in rows if r["town"] == t)) for t in view.TOWNS},
    )
    data = json.loads(json.dumps(data, allow_nan=False, default=lambda v: v.item()))
    for suffix in ("", "_all"):
        (ROOT / f"data/snowrecon_sweetgrass_niseko{suffix}.csv").write_text(packet(data, bool(suffix)))
    (ROOT / inputs.SWEETGRASS_NISEKO).write_text(
        fringe.encode(inputs.stamped(inputs.SWEETGRASS_NISEKO, data))
    )
    print(
        len(rows),
        "sources",
        len(trials),
        "trials",
        len(ranked),
        "alternatives",
        len(data["sites"]),
        "non-overlapping",
    )


def main():
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    parser = argparse.ArgumentParser()
    parser.add_argument("--max-new-tiles", type=int, required=True, choices=[6000])
    args = parser.parse_args()
    require(Path(os.environ["SNOWRECON_SCRATCH"]) == TMP, "scratch")
    docs = sources()
    rows = ledger(docs)
    TMP.mkdir(mode=0o700)
    try:
        with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as staging:
            paths, pins = stage(staging)
        tile = Tiles(args.max_new_tiles)
        coarse = view.Terrain(TMP)
        with ProcessPoolExecutor(
            6, mp_context=get_context("spawn")
        ) as pool, native.guarded(), patch.object(view, "space", space), patch.object(
            b.scan, "mosaic", coarse.stitch
        ), patch.object(
            core, "transformer", lru_cache(128)(core.transformer)
        ), patch.object(
            lidar, "load", tile.load
        ), patch.object(
            lidar, "prefetch", lambda g: None
        ):
            env = layers()
            parcels, groups = adjacency(rows, paths, env, docs)
            trials = run_jobs(rows, groups, parcels, docs, env, tile, pool)
            extra = [
                dict(town=r["town"], live="variant", lots=r["lots"], promising=True, id=r["outline"])
                for r in trials
                if r["gate"] == "eligible"
            ]
            pp, gg = adjacency(extra, paths, env, docs, lambda: {})
            extend_groups(extra, pp, gg, parcels, groups, trials, tile)
            ranked = finalize(rows, groups, parcels, trials, docs, tile, coarse)
            space()
        publish(rows, parcels, groups, trials, ranked, tile, coarse, pins)
    finally:
        shutil.rmtree(TMP)


if __name__ == "__main__":
    main()
