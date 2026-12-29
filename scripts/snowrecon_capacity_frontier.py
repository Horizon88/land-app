"""Run 87. Whole-lot sensitivity analysis only. Never emit candidate plots."""

import argparse
from rasterio.features import rasterize
from functools import lru_cache
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import shapely as sh

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_components as components
import snowrecon_inputs as inputs
import snowrecon_batch_rank as rank
import snowrecon_decision_deck as deck
from snowrecon_handoff_audit import digest

CACHE = Path(os.getenv("SNOWRECON_FRONTIER_CACHE", Path.home() / ".cache/snowrecon/frontier"))
MAX_HA, MAX_LOTS, REACH = 1500, 400, 3000


def sites():
    plots = inputs.cached_payload(inputs.BATCH)["plots"]
    for pid in inputs.cached_payload(inputs.POLICY_REPORT)["verified_ids"]:
        r = plots[pid]
        yield pid, r["municipality"], [sh.geometry.shape(g) for g in r["parcel_geometries"]], r[
            "routes"
        ]["road"]["point"], r["planner"]
    for c in inputs.cached_payload(inputs.DECISIONS)["cards"]:
        pid = c["id"]
        road = c["map"]["cat"][0] if c["flag"] else plots[pid]["routes"]["road"]["point"]
        yield pid, c["municipality"], [
            sh.geometry.shape(l["geometry"]) for l in c["map"]["parcels"]
        ], road, c


def windows():
    # Same open / open-except-parcels meshes as Run 78 and the Run 80 delta.
    extras = defaultdict(list)
    for _, town, _, road, _ in sites():
        extras[town].append(b.scan.zone(sh.Point(road), REACH + 50))
    records = {}
    for w in bst.windows(bst.PROVEN, resumed=True):
        records[w[0]] = w
    cells = b.read(inputs.GRID)["cells"]
    screens = set.union(*(b.scan.TARGET_SCREENS[k] for k in b.NORTH_KINDS))
    for town, pin, _, boundary, n in components.windows(components.TOWNS, replay=True):
        ids = sorted(
            c
            for row in cells
            if row["town"] == town
            and row["screen"] in screens
            and (row["active"] == "pass" or row["v2"] == "pass")
            for c in row["codes"]
        )
        if ids or extras.get(town):
            area = sh.union_all([b.cell(i) for i in ids])
            records[town] = (
                town,
                ids,
                b.scan.zone(area, 1000) if ids else area,
                boundary,
                [Path(pin["url"]).name[:5]],
            )
    for town, w in sorted(records.items(), key=lambda p: p[0] not in extras):
        _, ids, area, boundary, codes = w
        yield town, ids, sh.union_all([area, *extras[town]]).intersection(boundary), boundary, codes


def read_lots(w):
    rows = b.load_window(w)
    if any(not h for g, p, h in rows):
        raise ValueError("whole XML lots required")
    return [g for g, p, h in rows]


def inventory():
    CACHE.mkdir(parents=True, exist_ok=True)
    ws = list(windows())
    print([(w[0], len(w[1]), w[-1]) for w in ws], flush=True)
    with ProcessPoolExecutor(4) as pool:
        tasks = {w[0]: pool.submit(read_lots, w) for w in ws if not (CACHE / (w[0] + ".json")).exists()}
        mask = sh.union_all([w[3].envelope.buffer(0.005) for w in ws])
        sh.prepare(mask)
        indices = b.layers(mask)
        public, pistes = bst.public_index(mask), b.ski_index()
        for town, ids, area, boundary, codes in ws:
            if town not in tasks:
                continue
            lots = tasks[town].result()
            print("raw", town, len(lots), flush=True)
            clear, ski = bst.roles(lots, *indices[:2], public)
            _, state = b.filter_lots(lots, public, sh.STRtree([]))
            keep = {}
            for tier, group in enumerate((clear, ski, state), 1):
                for i in group:
                    g = lots[i]
                    if not b.ski_overlap(g, pistes) and b.status(g, indices) in ("none", "notice"):
                        keep[i] = tier
            gs = [lots[i] for i in keep]
            edges = b.graph(gs, indices[-1])
            roads = indices[4]
            lines = roads.geometries[roads.query(area.buffer(0.025))]
            doc = dict(
                ids=ids,
                roles=list(keep.values()),
                edges=edges,
                lots=sh.to_wkb(gs, hex=True).tolist(),
                roads=sh.to_wkb(lines, hex=True).tolist(),
            )
            (CACHE / (town + ".json")).write_text(json.dumps(doc))
            print("indexed", town, len(gs), len(edges), flush=True)
    # Check the approved ledger against the complete lot & role index, without
    # exporting the XML references or retaining a second set of geometries.
    sources = b.read(inputs.CAPACITY_SOURCES)
    for town, approved in sources["roles"].items():
        gs, roles, *_ = town_data(town)
        actual = {digest(g): int(roles[i]) for i, g in enumerate(gs)}
        if any(actual.get(k) != role for k, role in approved.items()):
            raise ValueError("changed classification " + town)


@lru_cache(1)
def town_data(town):
    path = CACHE / (town + ".json")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != b.read(inputs.CAPACITY_SOURCES)["towns"][town]:
        raise ValueError("Unreviewed lot inventory: " + town)
    data = json.loads(raw)
    gs = sh.from_wkb(data["lots"])
    links = defaultdict(set)
    for i, j in data["edges"]:
        links[i].add(j)
        links[j].add(i)
    return gs, np.asarray(data["roles"]), links, data, hashlib.sha256(raw).hexdigest()


def connected(seeds, allowed, links):
    result = set(seeds)
    pending = list(result)
    while pending:
        i = pending.pop()
        for j in links[i]:
            if j in allowed and j not in result:
                pending.append(j)
                result.add(j)
    return result


def bounded(seed, allowed, links, area, distance):
    """Closest-first connected growth. Never split a lot at either cap."""
    import heapq

    accepted = set(seed)
    total = sum(area[i] for i in seed)
    queue = []
    seen = set(seed)

    def push(i):
        for j in links[i]:
            if j in allowed and j not in seen and distance[j] <= REACH:
                seen.add(j)
                heapq.heappush(queue, (distance[j], j))

    for i in seed:
        push(i)
    overflow = 0
    while queue:
        _, j = heapq.heappop(queue)
        if len(accepted) >= MAX_LOTS or total + area[j] > MAX_HA:
            overflow += 1
            continue
        accepted.add(j)
        total += area[j]
        push(j)
    return accepted, overflow


def candidates(site, *, inventory_data=None):
    pid, town, parts, road, planner = site
    gs, roles, links, data, pin = inventory_data or town_data(town)
    digests = {digest(g): i for i, g in enumerate(gs)}
    base = {digests[digest(g)] for g in parts}
    if len(base) != len(parts) or any(roles[i] != 1 for i in base):
        raise ValueError("base role " + pid)
    point = sh.Point(road)
    crs = b.core.local_crs(point)
    local = b.core.to_metres(gs, crs)
    origin = b.core.to_metres(point, crs)
    area = sh.area(local) / 10000
    # A complete lot has to fit in the road reach disk. Never credit a distant tail.
    within = set(np.flatnonzero(sh.covered_by(local, origin.buffer(REACH, quad_segs=256))))
    potential = connected(base, within, links)
    return gs, roles, links, area, pin, base, potential


def cat_distances(grid, start, step=3):
    from scipy.sparse.csgraph import dijkstra

    graph, ids = b.routes.grade_graph(grid, step, 25)
    return dijkstra(graph, directed=False, indices=ids[start], limit=REACH).reshape(grid.shape)


def uphill(grid, inside, base):
    """Reverse a continuous descent with no corner jumps or diversion across a void."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import breadth_first_order

    ok = inside & np.isfinite(grid)
    nodes = np.flatnonzero(ok)
    index = np.zeros(grid.size, dtype=np.int32)
    index[nodes] = np.arange(1, len(nodes) + 1)
    src = [np.zeros(np.sum(ok & base), dtype=np.int32)]
    dst = [index[np.flatnonzero(ok & base)]]
    for delta in [1, grid.shape[1]]:
        u = nodes[nodes + delta < grid.size]
        if delta == 1:
            u = u[(u + 1) % grid.shape[1] != 0]
        u = u[index[u + delta] > 0]
        v = u + delta
        lower = grid.flat[u] <= grid.flat[v]
        src.append(index[np.where(lower, u, v)])
        dst.append(index[np.where(lower, v, u)])
        eq = grid.flat[u] == grid.flat[v]
        src.append(index[v[eq]])
        dst.append(index[u[eq]])
    ix = np.concatenate(src), np.concatenate(dst)
    graph = csr_matrix((np.ones(len(ix[0]), dtype=np.uint8), ix), shape=(len(nodes) + 1,) * 2)
    order = breadth_first_order(graph, 0, return_predecessors=False)
    result = np.zeros(grid.shape, bool)
    result.flat[nodes[order[1:] - 1]] = True
    return result


def footprint(gs, group):
    return sh.union_all(gs[sorted(group)])


def surface_for(gs, ids, road):
    geometry = footprint(gs, ids)
    window = b.scan.zone(geometry.union(sh.Point(road)).envelope, 500)
    print("Routing tiles", len(components.tiles(window)), flush=True)
    b.lidar.prefetch(window)
    raw, src, _, _, sha = b.lidar.surface(window)
    grid, dst, _ = b.lidar.resample(window, raw, src, 3)
    crs = b.core.local_crs(window)
    xy = b.core.transformer(4326, crs)(*road)
    start = tuple(reversed(tuple(map(int, (~dst) * xy))))
    distances = cat_distances(grid, start)
    local = b.core.to_metres(gs[sorted(ids)], crs)
    labels = (
        rasterize(
            [(g, int(i) + 1) for g, i in zip(local, sorted(ids))],
            out_shape=grid.shape,
            transform=dst,
            dtype="int32",
        )
        - 1
    )
    return grid, labels, distances, sha


def grow_tier(base, prior, eligible, links, area, grid, labels, distances):
    from scipy import ndimage

    summit = np.full(len(area), np.inf)
    seed = np.isin(labels, list(base))
    allowed = connected(prior, eligible, links)
    limit = 0
    while allowed != prior:
        inside = np.isin(labels, list(allowed))
        void = ndimage.binary_dilation(~np.isfinite(grid), structure=np.ones((3, 3), bool))
        bad = set(np.unique(labels[inside & void])) - prior
        if bad:
            allowed = connected(prior, allowed - bad, links)
            continue
        diagnosis, masks = b.terrain.diagnose(grid, inside, 3, "DEM1A")
        if not diagnosis:
            return prior, {}, limit
        if diagnosis["steep_sustained"]:
            bad = set(np.unique(labels[masks["steep"]])) - prior
            if not bad:
                return prior, {}, limit
            allowed = connected(prior, allowed - bad, links)
            continue
        reachable = uphill(grid, inside, seed) & (distances <= REACH)
        summit.fill(np.inf)
        # Highest cat-accessible point that actually descends into today's plot.
        keys = sorted(allowed - prior)
        best = ndimage.maximum_position(np.where(reachable, grid, -np.inf), labels, keys)
        for i, cell in zip(keys, best):
            if reachable[cell] and labels[cell] == i:
                summit[i] = distances[cell]
        result, overflow = bounded(prior, allowed, links, area, summit)
        limit = max(limit, overflow)
        if result == allowed:
            return result, {i: round(float(summit[i]), 3) for i in result - prior}, limit
        allowed = result
    return prior, {}, limit


def measure_site(site, *, inventory_data=None, natural=False):
    pid, town, parts, road, planner = site
    gs, roles, links, area, pin, base, potential = candidates(site, inventory_data=inventory_data)
    print(pid, "component", len(potential), flush=True)
    grid, labels, distances, sha = surface_for(gs, potential, road)
    prior = base
    access = {}
    rows = []
    for tier in range(4):
        eligible = {i for i in potential if roles[i] <= tier}
        ids, added, overflow = grow_tier(base, prior, eligible, links, area, grid, labels, distances)
        if ids != prior:
            # The recorded return remains inside the fixed base, including both
            # graded tracks on conditional sites. Verify the union independently.
            g = footprint(gs, ids)
            stats = b.lidar.msr(g)
            if (
                not stats
                or stats["steep_msr"]["median"] >= 100
                or (
                    (natural or pid in b.read(inputs.POLICY_REPORT)["verified_ids"])
                    and not b.lidar.natural_pass(stats["return_msr"])
                )
            ):
                print(pid, tier, "union held", len(ids), flush=True)
                ids, added = prior, {}
        access.update(added)
        prior = ids
        rows.append(
            dict(
                ids=sorted(map(int, ids)),
                overflow=overflow,
                access={str(i): access[i] for i in sorted(access)},
            )
        )
        print(pid, tier, len(ids), sum(area[i] for i in ids), flush=True)
    result = dict(road=road, town=town, tiers=rows, dem=sha, inventory=pin)
    if inventory_data is not None:
        return result
    (CACHE / (pid + ".json")).write_text(json.dumps(result))


def site_overlaps(row, sites):
    """Compare final retained lots, not the larger component before reach and caps."""
    lots = {lot[0] for lot in row["lots"]}
    overlaps = {}
    for pid, site in sorted(sites.items()):
        base, _, private, _ = site["tiers"]
        shared = lots.intersection(lot[0] for lot in private["lots"])
        if shared:
            on_plot = shared.intersection(lot[0] for lot in base["lots"])
            overlaps[pid] = {"base": len(on_plot), "expansion": len(shared - on_plot)}
    return overlaps


def area_candidates(town):
    """Upper bounds let us stop after all contenders for the requested rank are tested."""
    gs, roles, links, data, pin = town_data(town)
    cells = [b.cell(k) for k in data["ids"]]
    opened = sh.STRtree(cells)
    active = set(np.flatnonzero(roles <= 2))
    area = sh.area(b.core.to_metres(gs, b.core.local_crs(gs[0]))) / 10000 if len(gs) else []
    out = []
    while active:
        group = connected({active.pop()}, active, links)
        active -= group
        ordered = sorted(group, key=lambda i: (-area[i], i))
        seed = next(
            (
                i
                for i in ordered
                if area[i] <= MAX_HA and len(opened.query(gs[i], predicate="intersects"))
            ),
            None,
        )
        if seed is None:
            continue
        ceiling = min(MAX_HA, sum(area[i] for i in ordered[:MAX_LOTS]))
        out.append((float(ceiling), town, int(seed), sorted(map(int, group))))
    return out


def inspect_area(task):
    _, town, seed, group = task
    gs, roles, links, data, pin = town_data(town)
    # A discovery area has no approved base. Use the road nearest the low
    # point of its largest whole lot intersecting a screened mesh.
    g = gs[seed]
    crs = b.core.local_crs(g)
    samples = b.terrain.elevation_grid(g, stitch=b.scan.mosaic)
    if samples is None:
        return
    _, low = b.terrain.minimum(g, samples)
    roads = sh.STRtree(sh.from_wkb(data["roads"]))
    distance, road = b.access(low, roads)
    if distance > REACH:
        return
    local = b.core.to_metres(gs[group], crs)
    origin = b.core.to_metres(sh.Point(road), crs)
    areas = dict(zip(group, sh.area(local) / 10000))
    bad = ~sh.is_valid(local)
    local[bad] = sh.buffer(sh.make_valid(local[bad]), 0)  # metric graph copy only
    allowed = {
        i
        for i, in_range in zip(group, sh.covered_by(local, origin.buffer(REACH, quad_segs=256)))
        if in_range
    }
    if seed not in allowed:
        return
    distances = dict(zip(group, sh.distance(local, origin)))
    group, overflow = bounded({seed}, allowed, links, areas, distances)
    g = footprint(gs, group)
    coarse, _ = components.coarse(g)
    if coarse is None or coarse < 150:
        return
    grid, labels, dist, sha = surface_for(gs, group, road)
    valid = (labels >= 0) & np.isfinite(grid) & (dist <= REACH)
    ids = set(np.unique(labels[valid]))
    if seed not in ids:
        return
    ids = connected({seed}, ids, links)
    usable = np.isin(labels, list(ids)) & valid
    relief = float(np.ptp(grid[usable]))
    if relief < 150:
        return
    g = footprint(gs, ids)
    codes = sorted(code for code in data["ids"] if g.intersects(b.cell(code)))
    if not codes:
        return
    points = np.full(len(gs), np.inf)
    np.minimum.at(points, labels[usable], dist[usable])
    top = np.argmax(np.where(usable, grid, -np.inf))
    points[labels.flat[top]] = dist.flat[top]
    return dict(
        town=town,
        codes=codes,
        ids=sorted(map(int, ids)),
        ha=round(b.core.to_metres(g, crs).area / 10000, 4),
        relief=round(relief, 2),
        cat_m=round(float(dist.flat[top]), 3),
        road=road,
        overflow=overflow,
        access={str(i): round(float(points[i]), 3) for i in sorted(ids)},
        inventory=pin,
        dem=sha,
    )


def scout(towns, top):
    possible = []
    for town in towns:
        rows = area_candidates(town)
        print("Components", town, len(rows), flush=True)
        possible.extend(rows)
    winners = []
    tried = 0
    for entry in sorted(possible, key=lambda r: (-r[0], r[1], r[2])):
        if len(winners) >= top and entry[0] < winners[-1]["ha"] - 0.001:
            break
        token = hashlib.sha256(json.dumps(entry).encode()).hexdigest()
        path = CACHE / ("search-" + token + ".json")
        if not path.exists():
            result = inspect_area(entry)
            path.write_text(json.dumps(result))
        result = json.loads(path.read_bytes())
        tried += 1
        if result:
            winners.append(result)
            winners.sort(key=lambda r: (-r["ha"], r["town"], r["codes"]))
            del winners[top:]
            print("Area", tried, entry[1], result["ha"], len(winners), flush=True)
    return dict(components=len(possible), tried=tried, areas=winners)


def estimates(ha, days, interval):
    if days is None or not interval:
        return dict(required_ha=None, rider_laps=None, lasts_to_refill=None)
    daily = rank.ASSUMPTIONS["riders"] * rank.ASSUMPTIONS["laps_per_day"]
    return dict(
        required_ha=round(ha * interval / days, 2) if days else None,
        rider_laps=round(daily * days / interval, 3),
        lasts_to_refill=days >= interval,
    )


def evidence(town, record, entry, tier, *, inventory_data=None):
    gs, roles, _, _, pin = inventory_data or town_data(town)
    if pin != record["inventory"]:
        raise ValueError("lot inventory changed")
    ids = entry["ids"]
    g = footprint(gs, ids)
    crs = b.core.local_crs(g)
    ha = round(b.core.to_metres(g, crs).area / 10000, 4)
    protected = [i for i in ids if roles[i] == 2]
    ski = round(b.core.to_metres(footprint(gs, protected), crs).area / 10000, 4) if protected else 0
    center = list(g.centroid.coords[0])
    km = deck.proximity(center, b.read(inputs.DECISION_PROOF)["lifts"], dict(deck.lift_areas()))
    outline = sh.geometry.mapping(sh.simplify(g, 0.000035, preserve_topology=True))
    lots = [[digest(gs[i]), int(roles[i]), entry["access"].get(str(i))] for i in ids]
    return g, dict(
        tier=tier,
        informational=tier == 3,
        lots=lots,
        ha=ha,
        ski_ha=ski,
        overflow=entry["overflow"],
        center=center,
        km=km,
        outline=outline,
    )


def score_all(model, geoms, records, refs):
    from tempfile import TemporaryDirectory

    unique = {digest(g): g for g in geoms.values()}
    views = rank.batch_views(unique, endpoints=True)
    with rank.model_directory(model), TemporaryDirectory() as folder:
        import terrain, score, storms

        if not rank.benchmark(terrain, model)["passed"] or any(
            score.cfg[k] != v for k, v in rank.ASSUMPTIONS.items()
        ):
            raise ValueError("changed V2")
        storms.C = Path(folder)
        stations = json.loads((model / "cache/jma").read_bytes())
        groups = b.read(inputs.CAPACITY_SOURCES)["station_groups"]
        series = {}
        for key, g in geoms.items():
            town, ref = refs[key]
            if ref:
                station = ref["station_id"]
            else:
                # Same 30 km JMA rule. Use the district observation area for towns
                # with no previously published HB plot.
                group = next((prefix for prefix, names in groups.items() if town in names), None)
                if group:
                    nearby = {
                        k: st
                        for k, st in stations.items()
                        if k.startswith(group) and st["elems"][5] == "1"
                    }
                    distances = [
                        (
                            rank.GEOD.inv(
                                g.centroid.x,
                                g.centroid.y,
                                *[st[a][0] + st[a][1] / 60 for a in ("lon", "lat")],
                            )[2]
                            / 1000,
                            k,
                        )
                        for k, st in nearby.items()
                    ]
                    station = min(((d, k) for d, k in distances if d <= 30), default=(None, None))[1]
                else:
                    _, station = rank.nearest(town, g.centroid, stations)
            if station and station not in series:
                sha = rank.series(station, stations[station], model, storms.C)
                series[station] = (storms.measure(station), sha)
            weather, sha = series.get(station, ({}, None))
            days = rank.capacity(True, terrain, g, score, weather)
            interval = weather.get("mean_days")
            r = records[key]
            if ref and (
                ref["storm_days"] != interval
                or (r["tier"] == 0 and ref["capacity_days"] != days)
                or ref.get("series_sha256", sha) != sha
            ):
                raise ValueError("changed V2 replay " + key)
            view = views[digest(g)]
            r.update(
                station=station,
                series_sha256=sha,
                capacity_days=days,
                storm_days=interval,
                **estimates(r["ha"], days, interval),
                **inputs.select(
                    view, {"observer", "view_targets", "view_clear_m", "targets", "dem", "resort"}
                ),
            )
            print(key, r["ha"], days, interval, r["view_targets"], flush=True)


def build_sites(model):
    report = {}
    geoms, refs, records = {}, {}, {}
    for site in sites():
        pid, town, parts, road, ref = site
        path = CACHE / (pid + ".json")
        if not path.exists():
            measure_site(site)
        rec = json.loads(path.read_bytes())
        if rec["road"] != road:
            raise ValueError(pid + " road")
        entry = report[pid] = dict(
            town=town, inventory=rec["inventory"], dem=rec["dem"], road=road, tiers=[]
        )
        for i, tier in enumerate(rec["tiers"]):
            g, row = evidence(town, rec, tier, i)
            if i == 0 and not g.equals(sh.union_all(parts)):
                raise ValueError("MOJ lot drift " + pid)
            if i == 3:
                extra = set(tier["ids"]) - set(rec["tiers"][2]["ids"])
                if extra:
                    gs = town_data(town)[0]
                    row["extension"] = sh.geometry.mapping(sh.simplify(footprint(gs, extra), 0.000035))
            entry["tiers"].append(row)
            key = pid + f"/T{i}"
            geoms[key], refs[key], records[key] = g, (town, ref), row
    # Crossing a municipal line could bring a different forest basis into play.
    # Fail closed if even a mapped 30 m gap could reach another town.
    boundaries = b.scan.boundaries()
    for town in {v["town"] for v in report.values()}:
        boundary = sh.union_all(
            [
                sh.make_valid(sh.geometry.shape(ft["geometry"]))
                for ft in boundaries
                if ft["properties"]["N03_004"] == town
            ]
        )
        for pid, item in report.items():
            if item["town"] != town:
                continue
            g = geoms[pid + "/T3"]
            crs = b.core.local_crs(g)
            margin = b.core.to_metres(g, crs).distance(b.core.to_metres(boundary.boundary, crs))
            if margin <= 30:
                raise ValueError(pid + " requires neighbouring municipal inventory")
            item["boundary_m"] = round(margin, 2)
    score_all(model, geoms, records, refs)
    return dict(assumptions=rank.ASSUMPTIONS, sites=report)


def build_areas(model, top):
    towns = [w[0] for w in windows()]
    report = scout(towns, top)
    existing = inputs.cached_payload(inputs.FRONTIER)["sites"]
    geoms, refs, records = {}, {}, {}
    for i, area in enumerate(report["areas"]):
        town = area["town"]
        g, row = evidence(town, area, area, 2)
        for k in ("ids", "access"):
            del area[k]
        area.update(row, overlaps=site_overlaps(row, existing))
        key = str(i + 1)
        geoms[key], refs[key], records[key] = g, (town, None), area
    score_all(model, geoms, records, refs)
    return dict(assumptions=rank.ASSUMPTIONS, **report)


def decision(sites):
    from snowrecon_policy_report import capacity_decision

    return capacity_decision(sites, rank.ASSUMPTIONS)


def validate_record(row, tier, previous, base, ledger):
    if row["tier"] != tier or row["informational"] != (tier == 3):
        raise ValueError("tier label")
    lots = {h: (role, m) for h, role, m in row["lots"]}
    if not (
        len(lots) == len(row["lots"]) <= MAX_LOTS and 0 < row["ha"] <= MAX_HA and previous <= lots.keys()
    ):
        raise ValueError("nested caps")
    for h, (role, m) in lots.items():
        if role not in range(1, max(1, tier) + 1) or ledger.get(h) != role:
            raise ValueError("whole-lot role")
        if (h in base and m is not None) or (h not in base and (m is None or not 0 <= m <= REACH)):
            raise ValueError("cat reach")
    if not 0 <= row["ski_ha"] <= row["ha"] or row["overflow"] < 0:
        raise ValueError("cost proxy")
    if (
        not row["observer"]
        or sh.geometry.shape(row["outline"]).distance(sh.Point(row["observer"][:2])) > 0.00005
    ):
        raise ValueError("summit outside display outline")
    flags = inputs.view_flags(row["resort"], 0, row["view_clear_m"])
    if row["view_targets"] != flags["view_targets"]:
        raise ValueError("view margin")
    for k, v in estimates(row["ha"], row["capacity_days"], row["storm_days"]).items():
        if row[k] != v:
            raise ValueError("capacity estimate")
    return set(lots)


def validate(report, product):
    source = b.read(inputs.CAPACITY_SOURCES)
    areas = dict(deck.lift_areas())
    nodes = b.read(inputs.DECISION_PROOF)["lifts"]
    if report["assumptions"] != rank.ASSUMPTIONS:
        raise ValueError("assumptions")

    def check(envelope, rows, base):
        town = envelope["town"]
        if source["towns"][town] != envelope["inventory"]:
            raise ValueError("inventory")
        previous = base
        for tier, row in rows:
            previous = validate_record(row, tier, previous, base, source["roles"][town])
            if row["km"] != deck.proximity(row["center"], nodes, areas):
                raise ValueError("proximity")

    if product == inputs.FRONTIER:
        actual = report["sites"]
        source_sites = list(sites())
        if set(actual) != {r[0] for r in source_sites} or report["decision"] != decision(actual):
            raise ValueError("site set")
        for pid, town, gs, road, ref in source_sites:
            site = actual[pid]
            rows = site["tiers"]
            base = {digest(g) for g in gs}
            if (
                site["boundary_m"] <= 30
                or len(rows) != 4
                or site["town"] != town
                or site["road"] != road
                or {p[0] for p in rows[0]["lots"]} != base
            ):
                raise ValueError("base")
            if rows[0]["capacity_days"] != ref["capacity_days"] or any(
                r["station"] != ref["station_id"]
                or r["storm_days"] != ref["storm_days"]
                or r["series_sha256"] != rows[0]["series_sha256"]
                for r in rows
            ):
                raise ValueError("V2 baseline")
            check(site, enumerate(rows), base)
    else:
        existing = inputs.cached_payload(inputs.FRONTIER)["sites"]
        ranked = report["areas"]
        if len(ranked) != 20 or ranked != sorted(
            ranked, key=lambda r: (-r["ha"], r["town"], r["codes"])
        ):
            raise ValueError("area ranking")
        for row in ranked:
            if row.get("overlaps") != site_overlaps(row, existing):
                raise ValueError("search area HB overlap")
            if row["relief"] < 150 or row["cat_m"] > REACH or not row["codes"]:
                raise ValueError("search gate")
            check(row, [(2, row)], set())


def publish(product, report):
    if product == inputs.FRONTIER:
        report["decision"] = decision(report["sites"])
    validate(report, product)
    (inputs.ROOT / product).write_text(
        json.dumps(
            inputs.stamped(product, report), ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        + "\n"
    )
    print(product, len(report.get("sites", report.get("areas", []))), flush=True)


def check():
    for product in (inputs.FRONTIER, inputs.CAPACITY_AREAS):
        validate(inputs.cached_payload(product), product)
    print("Checked whole-lot classes, nesting, reach, top views, V2 baseline and search order")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sites", choices=["verified,graded,tbar-flag"])
    mode.add_argument("--areas", choices=["belt"])
    mode.add_argument("--index", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--top", type=int, choices=[20], default=20)
    parser.add_argument("--model", type=Path, default=os.environ.get("MODEL"))
    args = parser.parse_args()
    if args.index:
        inventory()
    elif args.check:
        check()
    else:
        if not args.model:
            parser.error("set MODEL to the Run 71 V2 directory")
        for name, sha in b.read(inputs.CAPACITY_SOURCES)["model"].items():
            if hashlib.sha256((args.model / name).read_bytes()).hexdigest() != sha:
                raise ValueError("model drift " + name)
        if args.sites:
            publish(inputs.FRONTIER, build_sites(args.model.resolve()))
        else:
            publish(inputs.CAPACITY_AREAS, build_areas(args.model.resolve(), args.top))
