"""Display-only Hokkaido book. No live policy, lot, or route is written back."""

import csv
import hashlib
import io
import json
import math
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import shapely as sh

import snowrecon_inputs as inputs
import snowrecon_handoff_audit as audit
import snowrecon_hokkaido_wholelot as whole
import snowrecon_resorts as views
import snowrecon_route_layers as layers
import snowrecon_capacity_frontier as cap
from snowrecon_capacity_frontier import b, bst, rank
from snowrecon_trim import archive, sources

ROOT = inputs.ROOT
CACHE = Path(os.getenv("SNOWRECON_BOOK_CACHE", Path.home() / ".cache/snowrecon/book95"))
REPORT = ROOT / "docs/snowrecon_candidate_book.json"
PACKET = ROOT / "data/snowrecon_candidate_book.csv"
MESH = "mesh_src=G02-22"
GSI = views.GEOD
PIN = {
    "Copernicus_DSM_COG_10_N42_00_E140_00_DEM": "3e2a8f22336be67e3d5572306843889069e83fb1d2b72422c86369cd42323d0f",
    "Copernicus_DSM_COG_10_N42_00_E141_00_DEM": "28dce955ea8d0e5df831f10865d18a9b76352d61be9869e14839ece5137e228a",
    "Copernicus_DSM_COG_10_N42_00_E142_00_DEM": "35edc274601617e0c3852a8d8ec84d1bf01d035e68a7406d0230d62902d8eb9c",
    "Copernicus_DSM_COG_10_N43_00_E140_00_DEM": "7cbc88512fcacb6da7417a520e48ea7e86121b367478a67ddb6beb952cf11892",
    "Copernicus_DSM_COG_10_N43_00_E141_00_DEM": "f4a0bf8ccc60611af92e4be50c492cce5f86db80d1d0994d9ba33ea0a211b746",
    "Copernicus_DSM_COG_10_N43_00_E142_00_DEM": "8f1b427eceb64db1190665c41c47b31cbb21cb17ec28ebb6c6f51a5f78cefeb9",
}
DEPS = (
    inputs.RESUME,
    inputs.WHOLELOT,
    inputs.DECISIONS,
    inputs.FLOOR_CURRENCY,
    inputs.CURRENT_SEARCH,
    inputs.CURRENT_CARDS,
    inputs.FRONTIER,
    inputs.ROUTE_LAYERS,
    inputs.CAPACITY_SOURCES,
    inputs.LANDUSE,
    inputs.RDCL,
    layers.MOJ,
    "scripts/snowrecon_candidate_book.py",
    "scripts/snowrecon_route_layers.py",
    "scripts/snowrecon_capacity_frontier.py",
    "scripts/snowrecon_handoff_audit.py",
    "scripts/snowrecon_resorts.py",
    "scripts/snowrecon_tbar.py",
    "scripts/snowrecon_lidar.py",
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((ROOT / name).read_bytes())


def outline(site):
    return sh.geometry.shape(site["map"]["base"])


def group_lots(sites):
    """Connected components of shared, complete parcel geometry hashes."""
    groups = []
    for site in sites:
        lots = {p["hash"] for p in site["map"]["parcels"]}
        related = [(keys, members) for keys, members in groups if keys & lots]
        groups = [(keys, members) for keys, members in groups if not keys & lots]
        members = []
        for keys, rows in related:
            lots.update(keys)
            members.extend(rows)
        groups.append((lots, members + [site]))
    return [rows for _, rows in groups]


def load_sites():
    currency = {s["id"]: s for s in read(inputs.FLOOR_CURRENCY)["sites"]}
    batch = read(inputs.BATCH)["plots"]
    sites = []
    for source, rows in [
        (inputs.RESUME, read(inputs.RESUME)["sites"]),
        (inputs.DECISIONS, read(inputs.DECISIONS)["cards"]),
        (inputs.CURRENT_CARDS, read(inputs.CURRENT_CARDS)["cards"]),
    ]:
        for r in rows:
            pid = r["id"]
            if source == inputs.DECISIONS and pid not in layers.IDS:
                continue
            if source == inputs.CURRENT_CARDS and pid != "HB-035":
                continue
            values = (
                "id",
                "km",
                "relief",
                "median",
                "p25",
                "graded",
                "steep",
                "road_m",
                "cat_km",
                "reason",
                "flag",
                "permit",
                "miss",
                "land_use",
                "cell",
                "station_id",
                "view_clear_m",
                "view_targets",
                "share_le25",
                "cat_max_deg",
                "share",
                "length",
                "gain",
                "turns",
                "max_deg",
            )
            s = {k: r[k] for k in values if k in r}
            low = r.get("low")
            if source == inputs.DECISIONS:
                if r["flag"]:
                    g = outline(r)
                    grid, dst, inside = layers.lidar.resample(
                        g, *layers.lidar.surface(g)[:2], 3
                    )
                    low = whole.point(dict(grid=grid, dst=dst, inside=inside), g, False)
                else:
                    low = batch[pid]["run"][-1][:2]
            snow = r.get("snow", currency.get(pid, r))
            needs = [MESH] + [
                dict(graded="return_graded", Kamikawa_v2="Kamikawa").get(k, k)
                for k in r["needs"]
                if k != MESH
            ]
            s.update(
                source=source,
                town=r.get("town", r.get("municipality")),
                low=low,
                snow={k: snow[k] for k in ("G02-12", "G02-22")},
                needs=needs,
                lane=r["lane"],
                natural=r.get("natural", False),
                cat_ratio=r.get("cat_ratio", r.get("cat_km_per_100m")),
                map=r["map"],
            )
            sites.append(s)
    disc = read(inputs.WHOLELOT)
    for r in disc["records"]:
        if r["tier"] != "discretion":
            continue
        parcels = [
            dict(p, geometry=disc["map_lots"][p["fingerprint"]]) for p in r["lots"]
        ]
        sites.append(
            dict(
                id=r["fingerprint"],
                source=inputs.WHOLELOT,
                town=r["town"],
                origin=r.get("source", r.get("change")),
                low=r["point"],
                needs=[MESH, "discretion"],
                lane="base",
                snow=r["snow"],
                km=r["km"],
                **r["values"],
                steep=r["steep"],
                miss=r["misses"][0],
                road_m=r["road_m"],
                gates=r["gates"],
                natural=True,
                flag=False,
                reason="fits",
                land_use=r["land_use"],
                view_targets=r["view"]["targets"],
                view_clear_m=r["view"]["margins"],
                map=dict(base=r["geometry"], parcels=parcels),
            )
        )
    for s in sites:
        for p in s["map"]["parcels"]:
            p["hash"] = audit.digest(sh.geometry.shape(p["geometry"]))
            require(p.get("fingerprint", p["hash"]) == p["hash"], "lot fingerprint")
    return sites


def control():
    rows = read(inputs.CURRENT_SEARCH)["groups"]["niseko-rusutsu"]["towns"]["赤井川村"][
        "trials"
    ]
    (item,) = [r for r in rows if r["stage"] == "akaigawa_3"]
    require(item["gate"] == "ski_through_policy", "control changed")
    return item


def audit_sites(sites):
    by_town = defaultdict(list)
    for s in sites:
        by_town[s["town"]].append(s)
    mask = sh.union_all([outline(s).envelope.buffer(0.001) for s in sites])
    sh.prepare(mask)
    forest = b.scan.forest_index(mask)
    places = b.japan.screen_towns({s["id"]: (outline(s), False) for s in sites})
    for name, rows in by_town.items():
        window = sh.union_all([outline(s).envelope for s in rows])
        target = {p["hash"] for s in rows for p in s["map"]["parcels"]}
        inventory = {}
        for pin, _ in sources(window):
            for g, p, h in archive((pin, window)):
                key = audit.digest(g)
                if key in target:
                    inventory[key] = g, p, h
        require(target == set(inventory), name + " missing MOJ geometry")
        for s in rows:
            pid = s["id"]
            location = places[pid][0]
            require(
                location
                and location[1] == name
                and (location in b.japan.LISTED) == (s["lane"] == "verify-doyu"),
                pid + " registry",
            )
            parts = s["map"]["parcels"]
            items = [inventory[p["hash"]] for p in parts]
            (pin,) = {h for _, _, h in items}
            lots = [g for g, _, _ in items]
            require(not b.filter_lots(lots, forest, sh.STRtree([]))[1], pid + " A13")
            geom = outline(s)
            refs = [{"所在": p["所在"], "地番": p["地番"]} for p in parts]
            row = dict(
                municipality=name,
                parcels=refs,
                parcel_count=len(parts),
                area_ha=b.core.to_metres(geom, b.core.local_crs(geom)).area / 10000,
                parcel_geometries=[p["geometry"] for p in parts],
                chiban_source="MOJ 2026 XML " + pin,
            )
            result = audit.audit(
                pid,
                row,
                dict(geometry=s["map"]["base"]),
                {audit.key(p): g for g, p, _ in items},
                {},
                preview=True,
            )
            require(
                result["status"] in inputs.PASSING
                and not result["fixes"]
                and result["hashes"] == [p["hash"] for p in parts],
                pid + " " + str(result),
            )
            s["audit"] = result
        print("audited", name, len(rows), flush=True)


def winter(tags):
    return "winter_service=yes" if tags.get("winter_service") == "yes" else "unverified"


def roads(sites):
    """Distance along mapped centerlines to a secondary or larger road, not a driving route."""
    import osmium
    import heapq

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    require(
        sha(path) == read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"],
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
    mask = sh.union_all([sh.Point(s["low"]).buffer(0.25) for s in sites])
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
    pins = {}
    for s in sites:
        point = s["low"]
        rec = b.access(point, tree, details=True)
        require(abs(rec["distance_m"] - s["road_m"]) < 0.01, s["id"] + " access drift")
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
        b.scan.gsi_road_index(pt.buffer(0.002), manifest=tile_pins)
        pins.update(tile_pins)
        segments, attributes = [], {}
        for key, digest in tile_pins.items():
            if digest == "404":
                continue
            for f in json.loads(b.scan.road_tile(key))["features"]:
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
            winter=winter(tag),
            rdcl=rd,
        )
        print(
            "road",
            s["id"][:16],
            s["road_m"],
            rec["distance_m"],
            tag["highway"],
            flush=True,
        )
    return pins


def local_inventory(s):
    """Rebuild the clearable subset if the Run 87 window omitted a base."""
    area = b.scan.zone(sh.Point(s["access"]["point"]), cap.REACH + 100)
    mask = area.envelope.buffer(0.005)
    sh.prepare(mask)
    indices, pistes = b.layers(mask), b.ski_index()
    lots = [
        g
        for pin, boundary in sources(area)
        for g, _, _ in archive((pin, area))
        if boundary.covers(g)
    ]
    # Keep the same municipality and registry basis.
    locations = b.japan.screen_towns({str(i): (g, False) for i, g in enumerate(lots)})
    clear, _ = b.filter_lots(lots, *indices[:2])
    gs = np.asarray(
        [
            lots[i]
            for i in clear
            if locations[str(i)][0]
            and locations[str(i)][0][1] == s["town"]
            and not b.ski_overlap(lots[i], pistes)
            and b.status(lots[i], indices) in ("none", "notice")
        ]
    )
    links = defaultdict(set)
    for i, j in b.graph(list(gs), indices[-1]):
        links[i].add(j)
        links[j].add(i)
    return (
        gs,
        np.ones(len(gs), int),
        links,
        {},
        hashlib.sha256(b"".join(sh.to_wkb(gs))).hexdigest(),
    )


def expand(s):
    road = s["access"]["point"]
    site = (
        s["id"],
        s["town"],
        [sh.geometry.shape(p["geometry"]) for p in s["map"]["parcels"]],
        road,
        None,
    )
    try:
        inventory = cap.town_data(s["town"])
        data = cap.candidates(site, inventory_data=inventory)
    except (FileNotFoundError, KeyError):
        inventory = local_inventory(s)
        data = cap.candidates(site, inventory_data=inventory)
    gs, roles, links, area, pin, base, potential = data
    clear = cap.connected(base, {i for i in potential if roles[i] == 1}, links)
    grid, labels, distances, dem = cap.surface_for(gs, clear, road)
    ids, _, overflow = cap.grow_tier(
        base, base, clear, links, area, grid, labels, distances
    )
    geom = cap.footprint(gs, ids)
    if ids != base:
        stats = b.lidar.msr(geom)
        if (
            not stats
            or stats["steep_msr"]["median"] >= 100
            or (s["natural"] and not b.lidar.natural_pass(stats["return_msr"]))
        ):
            geom, ids = cap.footprint(gs, base), base
    return geom, dict(
        inventory=pin,
        dem=dem,
        overflow=overflow,
        lots=sorted(audit.digest(gs[i]) for i in ids),
    )


def area_ha(g):
    return round(b.core.to_metres(g, b.core.local_crs(g)).area / 10000, 4)


def tier_values(t):
    return {
        k: t[k]
        for k in (
            "tier",
            "station",
            "series_sha256",
            "ha",
            "capacity_days",
            "storm_days",
            "lasts_to_refill",
            "view_targets",
            "view_clear_m",
            "observer",
        )
        if k in t
    }


def capacities(sites, model):
    approved = read(inputs.FRONTIER)["sites"]
    (hb,) = [r for r in read(inputs.CURRENT_CARDS)["cards"] if r["id"] == "HB-035"]
    approved[hb["id"]] = hb["capacity"]
    geoms, records, refs = {}, {}, {}
    for s in sites:
        pid = s["id"]
        if pid in approved:
            s["capacity"] = [tier_values(t) for t in approved[pid]["tiers"][:3]]
            continue
        tiers = s["capacity"] = []
        for i in (0, 1):
            if i and s["lane"] == "verify-doyu":
                tiers.append(
                    dict(tier=i, missing="Registry review required before expanding")
                )
                continue
            if i:
                geom, extra = expand(s)
            else:
                geom, extra = outline(s), {}
            key = pid + "/" + str(i)
            geoms[key] = geom
            records[key] = dict(tier=i, ha=area_ha(geom))
            refs[key] = (s["town"], None)
            tiers.append(dict(key=key, **extra))
            print("capacity", key, records[key]["ha"], flush=True)
    for file, pin in read(inputs.CAPACITY_SOURCES)["model"].items():
        require(sha(model / file) == pin, "V2 input " + file)
    # Kyogoku is in the Shiribeshi observation area.
    from unittest.mock import patch

    with patch.dict(rank.AREAS, {"16": rank.AREAS["16"] + " 京極町"}):
        cap.score_all(model, geoms, records, refs)
    for site in sites:
        for tier in site["capacity"]:
            if "key" in tier:
                tier.update(tier_values(records[tier.pop("key")]))


def mosaic():
    from urllib.request import urlretrieve

    CACHE.mkdir(exist_ok=True, parents=True)
    grid = np.empty((7200, 10800), np.float32)
    for name, pin in PIN.items():
        path = CACHE / (name + ".tif")
        if not path.exists():
            urlretrieve(
                f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif", path
            )
        require(sha(path) == pin, name)
        with rasterio.open(path) as src:
            lon, lat = src.xy(0, 0)
            row, col = round(44 - lat) * 3600, round(lon - 140) * 3600
            require(
                src.crs.to_epsg() == 4326
                and src.shape == (3600, 3600)
                and abs(lat - round(lat)) + abs(lon - round(lon)) < 1e-8,
                "DSM alignment",
            )
            grid[row : row + 3600, col : col + 3600] = src.read(1, masked=True).filled(
                np.nan
            )
    return grid


def ray(observer, target, sample):
    """Same endpoints, refraction, observer height and 30 m steps as resorts.clearance."""
    az, _, dist = GSI.inv(*observer[:2], *target[:2])
    d = np.arange(30, math.ceil(dist), 30, dtype=float)
    x, y, _ = GSI.fwd(*(np.full_like(d, v) for v in (*observer[:2], az)), d)
    start = observer[2] + 1.7
    margin = (
        start
        + (target[2] - start) * d / dist
        - sample(x, y)
        - (1 - 0.13) * d * (dist - d) / (2 * 6371000)
    )
    require(len(d) and np.isfinite(margin).all(), "missing DSM samples")
    hits = np.flatnonzero(margin < inputs.MIN_VIEW_CLEARANCE_M)
    result = dict(clear=not len(hits), margin=round(float(margin.min()), 4))
    if len(hits):
        i = hits[0]
        result.update(block=[x[i], y[i]], at_m=int(d[i]))
    return result


def bare_clear(observer, target):
    # Stop as soon as a single intervening cell rules out clearance.
    az, _, dist = GSI.inv(*observer[:2], *target[:2])
    start = observer[2] + 1.7
    samples = range(30, math.ceil(dist), 30)
    # Reject blocked rays cheaply on the same sample lattice. This avoids
    # downloading long stretches of intervening DEM for distant resorts.
    probes = [*samples[:4], *samples[-2:]]
    probes.extend(samples[len(samples) * i // 8] for i in (4, 2, 6, 1, 3, 5, 7))
    for d in (*probes, *samples):
        x, y, _ = GSI.fwd(*observer[:2], az, d)
        z = views.batch_elevation(x, y, set())
        if z is None:
            return None
        if (
            start
            + (target[2] - start) * d / dist
            - z
            - (1 - 0.13) * d * (dist - d) / (2 * 6371000)
            < inputs.MIN_VIEW_CLEARANCE_M
        ):
            return False
    return True


def sight(sites):
    grid = mosaic()

    def sample(x, y):
        return grid[
            44 * 3600 - np.rint(y * 3600).astype(int),
            np.rint(x * 3600).astype(int) - 140 * 3600,
        ]

    results = views.batch_views({s["id"]: outline(s) for s in sites}, endpoints=True)
    areas, _ = views.anchors({"kiroro": ("way", 1081650641)})
    targets = {
        k: views.yotei_peak(g, set(), views.batch_highest)
        if k == "yotei"
        else views.batch_highest(g, set())
        for k, g in areas.items()
    }

    def measure(s):
        ref = results[s["id"]]
        for k, v in s["view_clear_m"].items():
            require(round(v, 4) == ref["view_clear_m"][k], s["id"] + " GSI drift")
        g = outline(s)
        x0, y0, x1, y1 = g.bounds
        x, y = np.meshgrid(
            np.arange(math.ceil(x0 * 3600), x1 * 3600) / 3600,
            np.arange(math.ceil(y0 * 3600), y1 * 3600) / 3600,
        )
        mask = sh.contains_xy(g, x, y)
        # A common grid of GLO-30 cell centres plus the original GSI summit.
        # Never stand the observer on top of the canopy.
        points = [
            (a, b, views.batch_elevation(a, b, set())) for a, b in zip(x[mask], y[mask])
        ]
        points = [ref["observer"]] + sorted(points, key=lambda p: -p[2])
        best = {}
        for i, pt in enumerate(points):
            dsm = {k: ray(pt, t, sample) for k, t in targets.items()}
            bare = {k: bare_clear(pt, t) for k, t in targets.items()}
            if i == 0:
                s["view"] = dict(gsi=ref, bare=bare, dsm=dsm, best=best)
            for key, flags in (
                ("bare", bare),
                ("dsm", {k: v["clear"] for k, v in dsm.items()}),
            ):
                clear = sorted(k for k, v in flags.items() if v)
                if key not in best or len(clear) > len(best[key]["clear"]):
                    best[key] = dict(observer=pt, clear=clear, sampled=len(points))
        print(s["id"], best, flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(measure, sites))
    return targets


def route(s):
    pid = s["id"]
    if pid in layers.IDS:
        path = "snowrecon_route_layers/" + pid + ".geojson"
        return dict(
            read(inputs.ROUTE_LAYERS)["sites"][pid],
            file=path,
            sha256=sha(ROOT / "docs" / path),
        )
    g = outline(s)
    crs = b.core.local_crs(g)
    src = layers.lidar.surface(g)
    grid, dst, inside = layers.lidar.resample(g, *src[:2], 3)
    road = s["access"]["point"]
    if s["source"] == inputs.WHOLELOT:
        from snowrecon_tbar_decision import efficiency

        top = whole.point(dict(grid=grid, dst=dst, inside=inside), g, True)
        cat = bst.cat_route(road, top, crs)
        s.update(efficiency(cat, s["median"]))
        s["cat_ratio"] = s.pop("cat_km_per_100m")
        s["map"]["cat"] = cat["path"]
    features = []
    if s["natural"]:
        ev = {}
        metrics, span = layers.lidar.diagnose(grid, inside, 3, evidence=ev)
        path = layers.descent(grid, ev["return_mask"], dst)
        paths = dict(m0_m=span, natural=layers.strips(path, "natural", crs, features))
    else:
        paths, grid, dst = layers.routes(s, g, src, crs, features)
    # All new sites used the BST DEM1A fit, including the passing lifts.
    poly = b.core.to_metres(g, crs)
    result = bst.lift_line(poly, grid, dst, crs, road, diagnose=True)
    require((result["reason"] is not None) == s["flag"], pid + " lift drift")
    coords = np.array(result["line"])
    if "tbar" in s["map"]:
        require(
            np.allclose(coords, np.array(s["map"]["tbar"])[:, :2], atol=1e-9, rtol=0),
            pid + " endpoints",
        )
    else:
        s["map"]["tbar"] = result["line"]
    # Reuse Run 91's pair selection, pitch and gap layers with DEM1A sampling.
    card = dict(s, flag=True, map=dict(s["map"], cat=[road]))
    _, height, access, inv, _ = layers.lift_grid(card, g, crs, grid, dst)
    _, info = layers.lift.search(poly, height, access, diagnose="pairs")
    pairs = info.pop("pairs")
    xy = np.array(info.pop("xy"))
    require(dict(info, line=inv(xy).tolist()) == result, pid + " diagnostic mismatch")
    best = {}
    for key, a, end, reason in pairs:
        if key not in best or (reason is None and best[key][2] is not None):
            best[key] = (a, end, reason)
    for a, end, reason in best.values():
        tip = a + (end - a) * min(1, 45 / np.linalg.norm(end - a))
        features.append(
            layers.feature(
                "liftFit",
                sh.LineString(inv(np.array([a, tip]))),
                kind="bottom",
                reason=reason,
            )
        )
    for name in ("liftFit", "liftGap"):
        features.append(
            layers.feature(
                name, sh.LineString(coords), kind="best", reason=result["reason"]
            )
        )
    z = info.pop("profile")
    slopes = np.degrees(np.arctan(np.diff(z) / (info["length"] / (len(z) - 1))))
    for i in np.flatnonzero((slopes < 0) | (slopes > layers.lift.TBAR_MAX_PITCH)):
        segment = np.linspace(*xy, len(z))[i : i + 2]
        features.append(
            layers.feature(
                "liftGap",
                sh.LineString(inv(segment)),
                kind="pitch",
                degrees=round(float(slopes[i]), 2),
            )
        )
    if info["reason"] == "clearance":
        info["gap"] = layers.clearance(
            s, sh.LineString(xy), poly, crs, features, s["audit"]["sha256"]
        )
    return dict(dem1a=src[4], routes=paths, lift=info, features=features)


def clear_targets(site):
    return sorted(k for k, r in site["view"]["dsm"].items() if r["clear"])


def ranking(s):
    robust = all(s["snow"][k]["verdict"] == "pass" for k in ("G02-12", "G02-22"))
    return (
        len(s["needs"]),
        not robust,
        -len(clear_targets(s)),
        min(s["km"].values()),
        s["cat_ratio"],
        s["road_m"],
        s["steep"],
        s["id"],
    )


def lookup(s):
    return s["lane"] != "verify-doyu" and set(s["needs"]) <= {MESH}


def packet(book):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        "group rank needs town 所在 地番 area_m2 map_link G02-12_cm G02-22_cm DSM_clear highway winter lookup_now lot_sha256 configurations".split()
    )
    for s in book["groups"]:
        parts = {}
        members = defaultdict(list)
        for config in [s] + s["alternatives"]:
            for p in config["map"]["parcels"]:
                parts.setdefault(p["hash"], p)
                members[p["hash"]].append(config["id"])
        for h, p in parts.items():
            writer.writerow(
                [
                    s["id"],
                    s["rank"],
                    "+".join(s["needs"]),
                    s["town"],
                    p["所在"],
                    p["地番"],
                    round(p["area_m2"], 2),
                    "https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_candidate_book.html#"
                    + s["id"],
                    s["snow"]["G02-12"]["cm"],
                    s["snow"]["G02-22"]["cm"],
                    "|".join(clear_targets(s)) or "none",
                    s["access"]["osm"]["highway"],
                    s["access"]["winter"],
                    "yes" if lookup(s) else "no",
                    h,
                    "|".join(members[h]),
                ]
            )
    return out.getvalue()


def build():
    raw = load_sites()
    audit_sites(raw)
    sites = []
    for s, *others in group_lots(raw):
        s["alternatives"] = others
        sites.append(s)
    require(len(sites) == 14 and len(raw) == 30, "candidate scope changed")
    tiles = roads(sites)
    for s in sites:
        try:
            s["layers"] = route(s)
        except ValueError as exc:
            if "lift drift" in str(exc) or "endpoints" in str(exc):
                raise
            s["layers"] = dict(pending="route layers pending", reason=str(exc))
        s["lookup_now"] = lookup(s)
    capacities(sites, Path(os.environ["MODEL"]))
    for s in sites:
        for t in s["capacity"]:
            if t.get("capacity_days") is None and "missing" not in t:
                t["missing"] = (
                    "No capacity reported in the Run 87 tier"
                    if s["id"] in layers.IDS
                    else "V2 terrain returned no ski length"
                )
    targets = sight(sites)
    sites.sort(key=ranking)
    for i, s in enumerate(sites, 1):
        s["rank"] = i
    # Standalone stamps. Include the full batch digest without changing shared projections.
    stamps = inputs.stamp(DEPS)
    stamps[inputs.BATCH] = sha(ROOT / inputs.BATCH)
    return dict(
        source_stamps=stamps,
        rdcl=tiles,
        copernicus=PIN,
        targets=targets,
        groups=sites,
        decision_only=control(),
    )


if __name__ == "__main__":
    book = build()
    REPORT.write_text(layers.encode(book))
    PACKET.write_text(packet(book))
    print(
        len(book["groups"]), "groups,", len(PACKET.read_text().splitlines()) - 1, "lots"
    )
