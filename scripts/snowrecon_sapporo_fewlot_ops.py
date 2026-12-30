"""Run 116. Geometry-only Sapporo operations study, no identity or promotion."""

import argparse
import re
import heapq
import json
import math
import os
import shutil
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh

import snowrecon_candidate_book as book
import snowrecon_candidate_ops as ops
import snowrecon_fewlot_niseko_ring as ring115
import snowrecon_lift_growth as growth
import snowrecon_view_clear_dem1a as native
from snowrecon_candidate_ops import (
    capacity,
    feature,
    inputs,
    require,
    view,
    bst,
    core,
    lidar,
)
from snowrecon_view_first import b, c, fringe, resorts

ROOT = inputs.ROOT
SOURCE = "26d8dcba94d749b412757703dd2e65c0e99de858"
# Run 115 evidence is unchanged. The file pin includes the refreshed candidate-book stamp.
PINS = {
    "scripts/snowrecon_fewlot_niseko_ring.py": "5d2e44030056e480743ff042f89707c50fac3fdc6b31899a33b986a59f7ed0f5",
    "docs/snowrecon_fewlot_niseko_ring.json": "d0181d0c820c784189e32fbbcfef7f04da993742ae9c167743e5a34cf0ec454f",
}
TOWN = "札幌市"
LIMIT = 1024**3
AMX = inputs.PARCEL_SOURCES["amx2024"]["url"]
DSM = {f"https://{book.HOST}/{name}/{name}.tif" for name in book.PIN}
GSI = native.allowed
OUT = ROOT / "docs/snowrecon_sapporo_fewlot_ops.json"


def allowed(url):
    if (
        url != AMX
        and url not in DSM
        and not re.fullmatch(
            r"https://cyberjapandata\.gsi\.go\.jp/xyz/experimental_rdcl/16/[0-9]+/[0-9]+\.geojson",
            url,
        )
    ):
        GSI(url)


def source():
    for path, pin in PINS.items():
        require(capacity.sha((ROOT / path).read_bytes()) == pin, "Run 115 source drift")
    return ring115, json.loads((ROOT / inputs.RING115).read_bytes())


def preflight(ring, d, folder, limit):
    budget = ring.Budget(limit, folder)
    budget.controls = d["controls"]
    budget.acquire(budget.controls)
    require(
        len(budget.verified) == 3
        and all(budget.verified[k] == d["manifest"][k] for k in budget.controls),
        "DEM1A preflight",
    )
    archive = ring.Archive(folder)
    require(archive.ranges["0:127"] == d["ranges"]["0:127"], "AMX drift")
    return budget, archive


def options(g, base, neighbors, idx, line):
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    bearing = np.asarray(core.to_metres(sh.LineString(line), crs).coords)
    geoms = base + list(neighbors.values())
    graph = defaultdict(set)
    for i, j in b.graph(geoms, idx[-1]):
        graph[i].add(j)
        graph[j].add(i)
    seed = set(range(len(base)))
    touch = set.union(*(graph[i] for i in seed)) - seed
    candidates = {(i,) for i in touch}
    candidates.update(
        tuple(sorted((i, j))) for i in touch for j in (touch | graph[i]) - seed - {i}
    )
    keys = list(neighbors)
    pool = []
    for group in sorted(candidates):
        extras = [geoms[i] for i in group]
        if b.seam_overlap(base + extras, crs):
            continue
        union = sh.union_all(base + extras)
        ha = core.to_metres(union, crs).area / 10000
        if ha > 1.5 * local.area / 10000:
            continue
        delta = core.to_metres(sh.union_all(extras), crs)
        along = growth.extension(delta, local, bearing.copy())
        hashes = sorted(keys[i - len(base)] for i in group)
        pool.append(
            (
                (along <= 0, len(group), -along, hashes),
                dict(added=hashes, extension_m=along, ha=ha),
            )
        )
    return [row for _, row in sorted(pool)][:30]


def screen(g, access, budget):
    if not budget.reserve(c.tiles(g)):
        return dict(
            reason="missing", keys=sorted(set(view.keys(g)) - budget.verified.keys())
        )
    src = lidar.surface(g)
    if src[2] != 1:
        return dict(reason="coverage", coverage=src[2])
    grid, dst, _ = lidar.resample(g, *src[:2], 3)
    crs = core.local_crs(g)
    return bst.lift_line(core.to_metres(g, crs), grid, dst, crs, access, diagnose=True)


def evaluate(base, idx, pistes, budget):
    geom = sh.union_all(base)
    require(budget.reserve(c.tiles(geom)), "base coverage")
    stats, review, trim = Counter(), {}, dict(region="Shiribeshi", lane="component")
    policy = dict(
        inputs.policy(preview=True, source="G02-22"), regions={"Shiribeshi": "v1"}
    )
    result = bst.evaluate(
        TOWN,
        [(g, {}, None) for g in base],
        [],
        idx,
        pistes,
        stats,
        trim=trim,
        review=review,
        policy=policy,
        component=dict(graded=True),
        road_tiles={},
        reserve=lambda window: budget.reserve(c.tiles(window), 0),
    )
    if not result:
        return None, c.reason(stats)
    m = result["metrics"]
    needs = fringe.resume.needs(c.natural(m), bool(result["lift"]), None, False) + [
        "moj2026_audit"
    ]
    trim.update(
        needs=needs,
        road_m=result["distance"],
        lane="pending_moj",
        graded=m["graded_1a"],
        point=result["low"],
        ha=core.to_metres(geom, core.local_crs(geom)).area / 10000,
        cat_km=result["cat"]["cat_route_km"],
    )
    return (result, trim, review["road_point"]), "ok"


def grow(seed, base, neighbors, idx, pistes, budget):
    g = sh.union_all(base)
    original, gate = evaluate(base, idx, pistes, budget)
    require(original, gate)
    result, metrics, access = original
    for k in (
        "needs",
        "median",
        "p25",
        "relief_1a",
        "graded",
        "steep",
        "point",
        "dem1a_sha256",
        "cat_km",
        "road_m",
    ):
        require(metrics[k] == seed[k], f"Run 115 drift {k}")
    attempt = screen(g, access, budget)
    require(attempt["reason"] and not result["lift"], "lift drift")
    trials = options(g, base, neighbors, idx, attempt["line"])
    winners = []
    for trial in trials:
        expanded = base + [neighbors[k] for k in trial["added"]]
        diagnosis = screen(sh.union_all(expanded), access, budget)
        trial["reason"] = diagnosis["reason"]
        if diagnosis["reason"]:
            continue
        new, gate = evaluate(expanded, idx, pistes, budget)
        trial["gate"] = gate
        if not new:
            continue
        needs = trial["needs"] = new[1]["needs"]
        if improves(seed, needs):
            winners.append((trial, new, expanded))
    winners.sort(
        key=lambda w: (
            len(w[0]["added"]),
            len(w[0]["needs"]),
            w[0]["ha"],
            w[0]["added"],
        )
    )
    print(
        seed["lots"][0][:12],
        attempt["reason"],
        len(trials),
        Counter(t["reason"] for t in trials),
        len(winners),
        flush=True,
    )
    return original, attempt, trials, winners[:1]


def improves(seed, needs):
    return (
        "tbar_flag" not in needs
        and set(needs) < set(seed["needs"])
        and "moj2026_audit" in needs
    )


def inventory(ring, d, archive):
    import pmtiles.reader as pm

    bounds = ring.boundaries()[TOWN]
    seeds = {
        k: sh.geometry.shape(d["shapes"][k]) for r in d["finds"] for k in r["lots"]
    }
    with (
        patch.object(
            pm, "deserialize_directory", lru_cache(128)(pm.deserialize_directory)
        ),
        patch.object(ring, "CAP", 200_000_000),
    ):
        raw, _, _ = ring.parcels(archive, d["towns"][TOWN]["cells"], bounds)
    require(
        all(k in raw and raw[k].equals(g) for k, g in seeds.items()), "AMX seed drift"
    )
    require(
        all(d["amx"].get(k) == h for k, h in archive.pins.items()), "AMX tile drift"
    )
    mask = sh.union_all(list(seeds.values())).envelope.buffer(0.01)
    local = {k: g for k, g in raw.items() if mask.intersects(g)}
    idx, pistes, roads, pins = ring.layers({TOWN: bounds})
    require(pins == d["roads"], "RDCL drift")
    lots, _ = ring.inventory(local, idx, pistes, ring.excluded())
    require(seeds.keys() <= lots.keys(), "seed veto")
    return (
        seeds,
        {k: g for k, g in lots.items() if k not in seeds},
        idx,
        pistes,
        roads[1],
    )


def routes(row, base, proven, features, seed_count):
    result, metrics, road = proven
    geom = sh.union_all(base)
    crs = core.local_crs(geom)
    ev = result["evidence"]
    cat = result["cat"]
    card = dict(
        **{k: metrics[k] for k in ("median", "p25", "cat_km")},
        low=result["low"],
        natural=c.natural(result["metrics"]),
        graded=[metrics["graded_3m"], metrics["graded_5m"]],
        share_le25=1,
        cat_max_deg=cat["max_grade"],
        map=dict(cat=cat["path"], track=ev.get("return_track", {}).get("geometry")),
    )
    for i, g in enumerate(base):
        features.append(
            feature("base" if i < seed_count else "added", g, hash=c.digest(g))
        )
    pitch, _, _ = ops.pitch(card, geom, lidar.surface(geom), crs, features, True)
    pitch["switchbacks"] = ev.get("return_switchbacks")
    table, lap = ops.cat_trace(
        card, bst.cat_window(road, result["top"], crs), crs, features, True, None
    )
    table["km_per_100m"] = 100 * table["km"] / lap["vertical"]
    table["verdict"] = "route review needed" if table["review"] else "feasible"
    row.update(metrics=metrics, pitch=pitch, cat=table, lap=lap)
    features.append(feature("station", sh.Point(result["low"])))
    features.append(feature("road", sh.LineString([result["low"], road])))


def field(ring, d, archive, budget):
    seeds, neighbors, idx, pistes, rdcl = inventory(ring, d, archive)
    out = []
    with (
        patch.object(lidar, "load", budget.load),
        patch.object(b.scan, "gsi_road_index", lambda *a, **k: rdcl),
    ):
        for seed in d["finds"]:
            view.space()
            base = [seeds[k] for k in seed["lots"]]
            g = sh.union_all(base)
            nearby = {k: v for k, v in neighbors.items() if g.distance(v) < 0.01}
            orig, attempt, trials, win = grow(seed, base, nearby, idx, pistes, budget)
            features = []
            row = dict(
                hash=seed["lots"][0][:12],
                lots=seed["lots"],
                lot_count=len(base),
                lane="pending_moj",
                lift=attempt,
                trials=trials,
                observer=seed["view"]["point"],
                variant=None,
            )
            routes(row, base, orig, features, len(base))
            features.append(
                feature(
                    "liftFit", sh.LineString(attempt["line"]), reason=attempt["reason"]
                )
            )
            if win:
                trial, new, expanded = win[0]
                variant = row["variant"] = dict(
                    lots=seed["lots"] + trial["added"],
                    lot_count=len(expanded),
                    lane="pending_moj",
                )
                extra = []
                variant["lift"] = screen(sh.union_all(expanded), new[2], budget)
                routes(variant, expanded, new, extra, len(base))
                extra.append(
                    feature("liftFit", sh.force_2d(new[0]["lift"][1]), reason="fits")
                )
                for f in extra:
                    f["properties"]["variant"] = True
                features.extend(extra)
            # T1 is the largest screened, adjacent clear parcel set in this limited
            # search. It is an operating sensitivity, never a construction verdict.
            choice = (
                win[0][0]
                if win
                else max(trials, key=lambda r: r["ha"], default={"added": []})
            )
            plus = [nearby[k] for k in choice["added"]]
            for part in plus:
                features.append(feature("capacity", part, hash=c.digest(part)))
            row["t1_added"] = choice["added"]
            out.append((row, features, g, sh.union_all(base + plus)))
        if len(out) >= 2:
            for row, _, g, _ in sorted(out, key=lambda a: -a[0]["metrics"]["median"])[
                :2
            ]:
                diagnostics = []
                stations = lidar.stations(g, diagnostics=diagnostics)
                row["stations"] = dict(
                    natural_gate=inputs.natural_pass(row["metrics"]),
                    eligible=len(stations),
                    max_votes=max((s["votes"] for s in diagnostics), default=None),
                )
    return out


# Run 95 centreline method, restricted to public road classification tags.
def roads(sites, ring):
    """Distance along mapped centerlines to a secondary or larger road, not a driving route."""
    import osmium

    GSI = book.GSI

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    require(
        view.digest(path)
        == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"],
        "OSM source",
    )
    ways = (
        osmium.FileProcessor(path)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in b.routes.ROADS]))
    )
    lines, meta, nodes = [], [], []
    graph = defaultdict(list)
    major = set()
    mask = sh.union_all([sh.Point(s["metrics"]["point"]).buffer(0.25) for s in sites])
    sh.prepare(mask)
    for way in ways:
        if not b.routes.eligible(way.tags) or len(way.nodes) < 2:
            continue
        line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
        if not mask.intersects(line):
            continue
        ids = [n.ref for n in way.nodes]
        nodes.append(ids)
        tags = {
            k: way.tags.get(k)
            for k in ("highway", "access", "winter_service", "seasonal")
        }
        meta.append(dict(way=way.id, **tags))
        lines.append(line)
        if tags["highway"] in ("motorway", "trunk", "primary", "secondary"):
            major.update(ids)
        for i, j, u, v in zip(ids, ids[1:], line.coords, list(line.coords)[1:]):
            length = GSI.inv(*u, *v)[2]
            graph[i].append((j, length))
            graph[j].append((i, length))
    tree = sh.STRtree(lines)
    costs = dict.fromkeys(major, 0.0)
    queue = [(0.0, k) for k in major]
    heapq.heapify(queue)
    while queue:
        cost, i = heapq.heappop(queue)
        if cost != costs[i]:
            continue
        for j, w in graph[i]:
            if cost + w < costs.get(j, math.inf):
                costs[j] = cost + w
                heapq.heappush(queue, (cost + w, j))
    pins, tiles = {}, {}
    for s in sites:
        point = s["metrics"]["point"]
        rec = b.access(point, tree, details=True)

        pt = sh.Point(rec["point"])
        i = tree.nearest(pt)
        tag = meta[i]
        offset = lines[i].project(pt)
        dists = [0.0]
        for u, v in zip(lines[i].coords, list(lines[i].coords)[1:]):
            dists.append(dists[-1] + math.dist(u, v))
        k = min(len(dists) - 2, max(0, int(np.searchsorted(dists, offset)) - 1))
        network = min(
            costs.get(nodes[i][j], math.inf)
            + GSI.inv(*pt.coords[0], *lines[i].coords[j])[2]
            for j in (k, k + 1)
        )
        if (
            nodes[i][k] in major
            and nodes[i][k + 1] in major
            and tag["highway"] in ("motorway", "trunk", "primary", "secondary")
        ):
            network = 0
        # Include mixed road categories for display only, never as proof of public access.
        tile_pins = {}
        for key in ring.tiles(pt.buffer(0.002), 16):
            raw = fringe.road_tile(key)
            tile_pins[key] = capacity.sha(raw) if raw else "404"
            tiles[key] = raw
        pins.update(tile_pins)
        segments, attributes = [], {}
        for key, digest in tile_pins.items():
            if digest == "404":
                continue
            for f in json.loads(tiles[key])["features"]:
                if f["geometry"]["type"] == "LineString":
                    attributes[len(segments)] = dict(
                        tile=key,
                        **{
                            k: f["properties"].get(k)
                            for k in ("rdCtg", "rnkWidth", "state")
                        },
                    )
                    segments.append(sh.geometry.shape(f["geometry"]))
        gsi = sh.STRtree(segments)
        gsi.rdcl = attributes
        rd = b.access(rec["point"], gsi, details=True)
        s["access"] = dict(
            osm=tag,
            point=rec["point"],
            straight_m=rec["distance_m"],
            network_m=round(network, 2) if math.isfinite(network) else None,
            winter=book.winter(tag),
            rdcl=rd,
        )
    return pins


def targets():
    import osmium

    summit = inputs.cached_payload(inputs.VIEW_FIRST)["targets"]
    result = {k: dict(point=v["point"]) for k, v in summit.items()}
    selected = {"札幌国際スキー場": "kokusai", "サッポロテイネ": "teine"}
    for way in (
        osmium.FileProcessor(b.routes.CACHE / "osm/hokkaido.osm.pbf")
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(("landuse", "winter_sports")))
    ):
        key = selected.get(way.tags.get("name"))
        if not key or not way.is_closed():
            continue
        g = sh.Polygon([(n.lon, n.lat) for n in way.nodes])
        point = resorts.highest(g, set())
        require(point and key not in result, "summit")
        result[key] = dict(way=way.id, point=point)
    require(set(selected.values()) <= result.keys(), "local ski areas")
    return result


def views(out, terrain, budget, folder):
    with patch.object(resorts, "tile", terrain.tile):
        peaks = targets()
    grid = book.mosaic(folder)

    def dsm(x, y):
        return grid[
            44 * 3600 - np.rint(y * 3600).astype(int),
            np.rint(x * 3600).astype(int) - 140 * 3600,
        ]

    def native_tile(x, y, z):
        return budget.load(x, y, z) if f"{z}/{x}/{y}" in budget.verified else None

    for row, features, g, _ in out:
        view.space()
        for item in [row] + ([row["variant"]] if row["variant"] else []):
            extra = item is not row
            if extra:
                expanded = sh.union_all(
                    [g]
                    + [
                        sh.geometry.shape(f["geometry"])
                        for f in features
                        if f["properties"]["layer"] == "added"
                    ]
                )
                item["observer"] = native.previous.viewpoints(
                    expanded,
                    native_tile,
                    terrain,
                    {k: v["point"] for k, v in peaks.items()},
                )["point"]
            else:
                item["observer"] = native.previous.viewpoints(
                    g, native_tile, terrain, {k: v["point"] for k, v in peaks.items()}
                )["point"]
            observer = item["observer"]
            rays = item["view"] = {}
            for k, t in peaks.items():
                target = t["point"]

                def sample(x, y):
                    z = core.elev_at(
                        x, y, zoom=17, loader=lambda z, i, j: native_tile(i, j, z)
                    )
                    return (
                        z
                        if z is not None
                        else core.elev_at(x, y, zoom=15, loader=terrain.tile)
                    )

                m = resorts.clearance(observer, target, sample)
                rays[k] = dict(bare_m=m, dsm=book.ray(observer, target, dsm))
                features.append(
                    feature(
                        "ray",
                        sh.LineString([observer[:2], target[:2]]),
                        target=k,
                        variant=extra,
                    )
                )
    return peaks


def capacities(out, terrain_cache, folder):
    model = Path(os.getenv("SNOWRECON_MODEL") or os.environ["MODEL"]).resolve()
    pins = b.read(inputs.CAPACITY_SOURCES)["model"]
    for name, pin in pins.items():
        require(capacity.sha((model / name).read_bytes()) == pin, "V2 drift " + name)
    rank = capacity.rank
    with rank.model_directory(model), patch.dict(rank.AREAS, {"14": TOWN}):
        import terrain, score, storms

        require(
            rank.benchmark(terrain, model)["passed"]
            and all(score.cfg[k] == v for k, v in rank.ASSUMPTIONS.items()),
            "V2",
        )
        stations = json.loads((model / "cache/jma").read_bytes())
        storms.C = folder
        weather = {}
        for row, features, g, t1 in out:
            distance, key = rank.nearest(TOWN, g.centroid, stations)
            require(key, "station")
            nearest = key
            remaining = stations.copy()
            while key:
                if key not in weather:
                    weather[key] = capacity.weather(key, model, folder, storms)
                if weather[key][0]["mean_days"]:
                    break
                remaining.pop(key)
                distance, key = rank.nearest(TOWN, g.centroid, remaining)
            require(key, "no local observed series")
            w, h = weather[key]
            interval = w["mean_days"]
            require(interval, "no storm interval")
            cases = [("T0", g), ("T1", t1)]
            if row["variant"]:
                cases.append(
                    (
                        "variant",
                        sh.union_all(
                            [g]
                            + [
                                sh.geometry.shape(f["geometry"])
                                for f in features
                                if f["properties"]["layer"] == "added"
                            ]
                        ),
                    )
                )
            row["capacity"] = dict(
                station=key,
                nearest=nearest,
                km=distance,
                storm_days=interval,
                series=h,
                winters=w["winters"],
            )

            def read(x, y):
                z = terrain_cache.tile(15, x, y)
                require(z is not None, "capacity void")
                return z

            for name, shape in cases:
                with patch.object(terrain, "tile", lambda x, y: read(x, y)[2::4, 2::4]):
                    days = capacity.capacity(shape, terrain, score, w, read)
                    measured = terrain.measure("JP", {}, shape)
                row["capacity"][name] = dict(
                    ha=core.to_metres(shape, core.local_crs(shape)).area / 10000,
                    days=days,
                    lasts=days >= interval if days is not None else None,
                    coverage=measured.get("coverage"),
                    reason=None
                    if days is not None
                    else "V2 terrain coverage"
                    if measured.get("coverage", 0) < 0.9
                    else "No V2 ski route",
                )
            print(
                "Capacity",
                row["hash"],
                interval,
                row["capacity"]["T0"],
                row["capacity"]["T1"],
                flush=True,
            )
    return rank.ASSUMPTIONS


def build(folder, limit):
    ring, d = source()
    view.space()
    require(folder == Path("/tmp/sr116"), "dedicated scratch")
    folder.mkdir(mode=0o700)
    try:
        with (
            patch.object(native, "allowed", allowed),
            native.guarded(),
            patch.object(view, "LIMIT", LIMIT),
            patch.object(core, "transformer", lru_cache(32)(core.transformer)),
        ):
            budget, archive = preflight(ring, d, folder, limit)
            terrain = view.Terrain(folder)
            print("Preflight passed", flush=True)
            out = field(ring, d, archive, budget)
            terrain.account()
            assumptions = capacities(out, terrain, folder)
            rows = [r for r, *_ in out]
            rdcl = roads(rows + [r["variant"] for r in rows if r["variant"]], ring)
            print("Roads", len(rdcl), flush=True)
            peaks = views(out, terrain, budget, folder)
            terrain.account()
            require(
                archive.size <= 200_000_000 and len(budget.manifest) <= limit, "budget"
            )
            require(
                all(d["manifest"].get(k, h) == h for k, h in budget.manifest.items()),
                "native drift",
            )
            layers = OUT.with_suffix("")
            layers.mkdir(exist_ok=True)
            for r, features, *_ in out:
                view.space()
                (layers / (r["hash"] + ".geojson")).write_text(
                    fringe.encode(dict(type="FeatureCollection", features=features))
                )
            report = dict(
                rows=rows,
                pins=PINS,
                source=SOURCE,
                predecessors=d["pins"],
                lot_policy=d["lot_policy"],
                controls=budget.controls,
                header=206,
                hosts=["data.source.coop", "cyberjapandata.gsi.go.jp", book.HOST],
                manifest=budget.manifest,
                amx=archive.pins,
                ranges=archive.ranges,
                coarse=terrain.pins,
                rdcl=rdcl,
                dsm=book.PIN,
                targets=peaks,
                attribution=inputs.cached_payload(inputs.CANDIDATE_BOOK)["attribution"],
                assumptions=assumptions,
                peak_bytes=terrain.peak + budget.peak,
                amx_bytes=archive.size,
                zoning="not checked",
                town=TOWN,
            )
            require(report["peak_bytes"] <= LIMIT, "scratch cap")
            OUT.write_text(
                fringe.encode(inputs.stamped(inputs.SAPPORO_FEWLOT_OPS, report))
            )
            print(
                "Run 116",
                len(rows),
                "leads",
                sum(bool(r["variant"]) for r in rows),
                "improved",
                len(budget.manifest),
                "native keys",
                report["peak_bytes"],
                "scratch bytes",
            )
    finally:
        shutil.rmtree(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-total-lots", type=int, choices=[5], default=5)
    parser.add_argument("--max-new-tiles", type=int, default=1500)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 1500, "tile cap")
    build(Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr116")), args.max_new_tiles)
