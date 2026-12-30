"""Run 124. Whole MOJ search by N03 ward, using the pinned Run 122 site evaluator."""

from itertools import combinations
import argparse, csv, hashlib, io, json, os
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import shapely as sh
from snowrecon_niseko_midlot import (
    ROOT,
    b,
    bst,
    c,
    inputs,
    view,
    native,
    previous,
    fringe,
    require,
)
import snowrecon_niseko_midlot as mid
import snowrecon_decision_deck as deck

TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr124"))
REV = "faefc9d22cca126b124a8a71f039c3f638f3694d"
PINS = {
    "scripts/snowrecon_verified_fringe.py": "65a29e60911ef8f49e9cec443ddf17f3e4fc738dbba522ed44b6de81d4575ae6",
    "scripts/snowrecon_site_rules_v2.json": "11c5b0d4ff8c5828a6a03c823f1c858dfb984ee9728550386d14d3919db3198d",
    "docs/snowrecon_verified_fringe.json": "b32c34d8de4256f989f6cd8bd83f46c8b71ba199a6abe2383a2a42c466f0262c",
}


def dependency():
    # Main contains the same three reviewed Run 122 blobs as the original PR.
    for name, pin in PINS.items():
        require(view.digest(ROOT / name) == pin, "Run 122 drift")
    os.environ.setdefault("SNOWRECON_SCRATCH", str(TMP))
    import snowrecon_verified_fringe as r

    TMP.mkdir(exist_ok=True)
    r.TMP = TMP
    return r, b.read(inputs.VERIFIED_FRINGE)


def regions():
    shapes = defaultdict(list)
    labels = {}
    for ft in b.scan.boundaries():
        p = ft["properties"]
        if p["N03_004"] not in ("札幌市", "島牧村"):
            continue
        code = p["N03_007"]
        labels[code] = p["N03_005"] or p["N03_004"]
        shapes[code].append(sh.make_valid(sh.geometry.shape(ft["geometry"])))
    currency = b.read(inputs.FLOOR_CURRENCY)["cells"]
    codes = [
        k
        for k, v in currency.items()
        if v[0] in ("札幌市", "島牧村") and v[5] == "pass"
    ]
    index = sh.STRtree([b.cell(k) for k in codes])
    priority = ["南区", "西区", "手稲区"]

    def order(k):
        name = labels[k]
        return (
            priority.index(name) if name in priority else 4 if name == "島牧村" else 3
        )

    return {
        k: dict(
            name=labels[k],
            town="島牧村" if labels[k] == "島牧村" else "札幌市",
            cells=sorted(
                codes[i]
                for i in index.query(sh.union_all(shapes[k]), predicate="intersects")
            ),
        )
        for k in sorted(labels, key=order)
    }


def distances(point, lifts):
    return {
        k: b.core.hav_km(point[::-1], v["point"][::-1])
        for k, v in lifts.items()
        if k != "furano"
    }


def targets():
    return {
        k: v["point"]
        for k, v in b.read(inputs.SAPPORO_FEWLOT_OPS)["targets"].items()
        if k != "furano"
    }


def stops(prior):
    result = []
    for row in b.read(inputs.RING115)["rows"]:
        if row["gate"] != "steep":
            continue
        require(
            row["town"] in prior["towns"], "new in-scope steep stop requires matching"
        )
        result.append(
            dict(
                town=row["town"],
                lots=row["lots"],
                steep_m=row["steep"],
                gate="outside_scope_run122",
            )
        )
    return result


def zones(r, city, lifts):
    z = r.cells(city)
    for k, v in z.items():
        require(v["version"] == "v1", "unexpected v2")
        p = b.cell(k).centroid
        v["km"] = min(distances([p.x, p.y], lifts).values())
    return z


def setup(r):
    table = regions()
    r.TOWNS = {k: k for k, v in table.items() if v["cells"]}
    pins = r.verify()
    return table, pins


def inventory(r, pins, table, lifts, env, cache):
    towns = {}
    zones_by_city = {city: zones(r, city, lifts) for city in ("札幌市", "島牧村")}
    for k in table:
        if k not in pins:
            continue
        r.space()
        pin = pins[k]
        if not pin["match"]:
            continue
        zone = zones_by_city[table[k]["town"]]
        with (
            patch.object(r, "cells", lambda code: zone),
            patch.object(b.scan, "mosaic", cache.stitch),
        ):
            parts, records = r.town_data(k, pin, env)
            graph, rows = r.coarse_groups(parts, records, env, cache)
            towns[k] = dict(records=records, edges=graph, rows=rows, cells=zone)
            print(k, Counter(v["gate"] for v in rows), flush=True)
    return towns


def grow(r, code, t, parts, budget, cache, rays, targets):
    """Try one contributor per role at each step, keeping the evidence for all alternatives."""
    import numpy as np

    geoms = {k: v[0] for k, v in parts.items()}
    records = t["records"]
    seen = {tuple(x["lots"]) for x in t["rows"] if x["gate"] != "area"}
    seeds = [
        x
        for x in t["rows"]
        if x.get("mode")
        or (
            x["gate"] == "return"
            and max(
                x.get("median", 0),
                min(x.get("graded_3m") or 0, x.get("graded_5m") or 0),
            )
            >= 140
        )
    ]
    ranked = sorted(
        [x for x in t["rows"] if x.get("relief") is not None],
        key=lambda x: (-x["relief"], r.order(t, x)),
    )
    if code == t.get("south"):
        for x in ranked[:20]:
            g = sh.union_all([geoms[k] for k in x["lots"]])
            budget.acquire(view.keys(g))
            x["view"] = sight(g, budget, rays, targets)
        seeds += sorted(
            ranked[:20],
            key=lambda x: (-len(x["view"]["clear"]), r.order(t, x)[2], -x["relief"]),
        )[:10]
    seeds += ranked[:5]
    for x in seeds:
        x["seed"] = True

    @lru_cache(None)
    def profile(k):
        grid, inside, m, *_ = b.terrain.elevation_grid(
            geoms[k], stitch=cache.stitch, allow_voids=True
        )
        vals = grid[inside & np.isfinite(grid)]
        if not len(vals):
            return None
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, m))))
        return (
            float(vals.max()),
            float(vals.min()),
            int(np.count_nonzero(inside & (slope >= 15) & (slope <= 25))),
        )

    groups = {tuple(x["lots"]) for x in seeds}
    extra = []
    for n in range(1, 5):
        for group in sorted(g for g in groups if len(g) == n):
            candidates = sorted(
                set().union(*(t["edges"][k] for k in group)) - set(group)
            )
            good = [k for k in candidates if profile(k)]
            vals = [profile(k) for k in group if profile(k)]
            choices = {}
            if good and vals:
                top = max(good, key=lambda k: profile(k)[0])
                low = min(good, key=lambda k: profile(k)[1])
                gentle = max(good, key=lambda k: profile(k)[2])
                if profile(top)[0] > max(v[0] for v in vals):
                    choices["upper"] = top
                if profile(low)[1] < min(v[1] for v in vals):
                    choices["base"] = low
                if profile(gentle)[2]:
                    choices["return"] = gentle
            if candidates:
                access = min(candidates, key=lambda k: records[k]["near"])
                if records[access]["near"] < min(records[k]["near"] for k in group):
                    choices["road"] = access
            for k in sorted(set(choices.values())):
                group2 = tuple(sorted((*group, k)))
                groups.add(group2)
                if len(group2) <= 3 or group2 in seen:
                    continue
                seen.add(group2)
                g = sh.union_all([geoms[key] for key in group2])
                area = b.core.to_metres(g, b.core.local_crs(g)).area
                near = min(records[key]["near"] for key in group2)
                with patch.object(b.scan, "mosaic", cache.stitch):
                    relief, _ = c.coarse(g)
                gate = (
                    "area"
                    if area < 30000
                    else "coarse_road"
                    if near > 1500
                    else "void"
                    if relief is None
                    else "coarse_relief"
                    if relief < 150
                    else "native"
                )
                extra.append(
                    dict(
                        lots=list(group2),
                        growth=dict(
                            added=k,
                            roles=[role for role, v in choices.items() if v == k],
                        ),
                        area=area,
                        near=near,
                        relief=relief,
                        gate=gate,
                    )
                )
    t["rows"].extend(extra)
    print(code, len(seeds), "seeds", Counter(x["gate"] for x in extra), flush=True)


def sight(g, budget, rays, targets):
    def load(x, y, z):
        if f"{z}/{x}/{y}" in budget.verified:
            return budget.load(x, y, z)

    return previous.viewpoints(g, load, rays, targets)


def closest(x):
    # Distance to satisfying both terrain cutoffs, then road reach. Missing grids get no credit.
    relief = x.get("relief_1a") or x.get("relief") or 0
    natural = max(150 - (x.get("median") or 0), 135 - (x.get("p25") or 0))
    graded = 150 - min(x.get("graded_3m") or 0, x.get("graded_5m") or 0)
    return (
        x["gate"] != "eligible",
        x["gate"] == "coverage",
        max(0, 150 - relief, min(natural, graded)),
        max(0, x.get("road_m", x["near"]) - 1000),
        max(0, 30000 - x["area"]),
        len(x["lots"]),
        x["lots"],
    )


def smaller(keys, x, minimal):
    for n in range(1, len(keys)):
        for group in combinations(keys, n):
            p = minimal.get(group)
            if (
                p
                and set(p["needs"]) <= set(x["needs"])
                and (not p.get("avoidance") or x.get("avoidance"))
            ):
                return p


def judge(r, code, t, table, parts, env, budget, d, prior, rays):
    name = table[code]["town"]
    incumbents = {
        tuple(sorted(q["lots"])): q["id"] for q in prior["sapporo"] if q["audit"]
    }
    pending = {}
    route = bst.cat_route

    @lru_cache(None)
    def route_for(road, top, crs):
        return route(road, top, crs)

    def cached_route(road, top, crs):
        return route_for(tuple(road), tuple(top), crs)

    minimal = {}
    for x in sorted(
        (v for v in t["rows"] if v["gate"] != "area"),
        key=lambda v: (len(v["lots"]), v["lots"]),
    ):
        keys = x["lots"]
        x["review"] = [k for k in keys if t["records"][k]["review"]]
        if x["gate"] != "native":
            continue
        g = sh.union_all([parts[k][0] for k in keys])
        x.update(town=name, id=c.digest(g)[:12])
        with (
            patch.object(bst, "cat_route", cached_route),
            patch.object(b.lidar, "load", budget.load),
            patch.object(b.lidar, "prefetch", lambda g: None),
        ):
            x["gate"] = r.decide(x, g, env, budget)
        if x["gate"] == "missing":
            x["gate"] = "dem1a_pending"
        if x["gate"] == "eligible":
            old = incumbents.get(tuple(sorted(keys)))
            if old:
                x.update(gate="existing", existing=old)
            elif x["review"]:
                x.update(gate="sliver_review")
            else:
                # Prefer a strict subset requiring no additional switches or steep warning.
                parent = smaller(keys, x, minimal)
                if parent:
                    x.update(gate="smaller_option", smaller=parent["id"])
                    x.pop("paths")
                else:
                    pending.update({k: parts[k] for k in keys})
            if x["gate"] in ("eligible", "existing"):
                minimal[tuple(keys)] = x
    if pending:
        require(mid.audit(list(pending.values())), "#128 whole lot audit")
    picks = [
        x
        for x in t["rows"]
        if x["gate"] not in ("existing", "eligible", "smaller_option")
    ]
    import heapq

    t["closest"] = heapq.nsmallest(5, picks, key=closest)
    promising = []
    for x in t["rows"]:
        if x["gate"] == "area" and x not in t["closest"]:
            continue
        x["status"] = (
            x["gate"] if x["gate"] in ("existing", "smaller_option") else r.status(x)
        )
        if (
            x.get("seed")
            or x.get("mode")
            or (x.get("relief") or 0) >= 140
            or x in t["closest"]
        ):
            promising.append(x)
            keys = x["lots"]
            g = sh.union_all([parts[k][0] for k in keys])
            x.update(
                id=c.digest(g)[:12], town=name, ward=table[code]["name"], code=code
            )
            if "point" not in x:
                x["point"] = list(g.representative_point().coords[0])
            x.update(km=distances(x["point"], d["lifts"]))
            if (x["gate"] == "eligible" or x in t["closest"]) and "view" not in x:
                budget.acquire(view.keys(g))
                x["view"] = sight(g, budget, rays, d["targets"])
            if x["gate"] == "eligible":
                x.update(
                    audit=True,
                    refs=[parts[k][1] for k in keys],
                    geometry=sh.geometry.mapping(g),
                    roles={},
                )
                for k in keys:
                    geom = parts[k][0]
                    roles = ["base"]
                    for point, role in [(x["top"], "upper"), (x["point"], "station")]:
                        if geom.covers(sh.Point(point)):
                            roles.append(role)
                    if any(
                        key != "cat" and geom.intersects(sh.geometry.shape(path))
                        for key, path in x["paths"].items()
                    ):
                        roles.append("return")
                    if t["records"][k]["road"]:
                        roles.append("road")
                    x["roles"][k] = roles
                d["sites"].append(x)
    # Disclose all adjoining outlines, including restricted and sub-threshold edges.
    d["adjacent"].update(
        r.neighbours(promising, list(parts.values()), env, d["shapes"])
    )
    print(code, Counter(x["gate"] for x in t["rows"]), flush=True)


def order(x):
    return len(x["lots"]), min(x["km"].values()), -x["snow_margin"], x["id"]


def archive_table(d, towns):
    for code, t in towns.items():
        meta = d["wards"][code]
        rows = t["rows"]
        records = t["records"]
        meta.update(
            status="screened",
            lot_count=len(records),
            census={
                str(n): dict(Counter(x["gate"] for x in rows if len(x["lots"]) == n))
                for n in range(1, 6)
            },
        )
        for x in rows:
            if x.get("point"):
                cell = b.climate.mesh_code(*x["point"][::-1])
                if cell in t["cells"]:
                    x["snow_margin"] = t["cells"][cell]["margin"]
                elif x["gate"] == "eligible":
                    cm = b.read(inputs.FLOOR_CURRENCY)["cells"][cell][3]
                    fit = b.read("data/snowrecon_snowline.json")[
                        b.climate.region_key("G02-22")
                    ]["Shiribeshi"]
                    x["snow_margin"] = cm - fit["mesh_cm_star"] - fit["mesh_se_cm"]
        meta["closest"] = [x["id"] for x in t["closest"]]
        # Area failures are losslessly enumerated in the CSV with indexed whole-lot keys.
        meta["records"] = records
        meta["sets"] = [x for x in rows if x["gate"] != "area" or x.get("id")]
    d["sites"].sort(key=order)
    for x in d["sites"]:
        x["shares"] = [
            z["id"]
            for z in d["sites"]
            if x is not z and set(z["lots"]) & set(x["lots"])
        ]
    d["sites"] = [x["id"] for x in d["sites"]]


def write_ledger(path, towns):
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["N03", "lot_indices_zero_based", "gate", "area_m2", "review"])
        for code, t in towns.items():
            records = t["records"]
            index = {k: str(i) for i, k in enumerate(sorted(records))}
            for x in t["rows"]:
                writer.writerow(
                    [
                        code,
                        "+".join(index[k] for k in x["lots"]),
                        x["gate"],
                        x["area"],
                        int(any(records[k]["review"] for k in x["lots"])),
                    ]
                )


def compact_edges(d):
    """Keep one directed edge per lot pair. Inline only the lookup maps."""
    edges = d["edges"] = {}
    for ward in d["wards"].values():
        for x in ward.get("sets", []):
            if "adjacent" not in x:
                continue
            for key in x["lots"]:
                edges.setdefault(key, {})
            for neighbor, links in x["adjacent"].items():
                for key, edge in links.items():
                    require(
                        edges[key].setdefault(neighbor, edge) == edge,
                        "inconsistent edge",
                    )
            if x["gate"] != "eligible":
                del x["adjacent"]


def adjoining(d, x):
    result = {}
    for key in x["lots"]:
        for neighbor, edge in d["edges"][key].items():
            if neighbor not in x["lots"]:
                result.setdefault(neighbor, {})[key] = edge
    return result


def packet(d):
    f = io.StringIO()
    out = csv.writer(f, lineterminator="\n")
    out.writerow(
        "lot_count town ward outline parcel_hash 所在 地番 area_m2 archive_sha256 needs".split()
    )
    sites = {
        x["id"]: x
        for v in d["wards"].values()
        for x in v.get("sets", [])
        if x["gate"] == "eligible"
    }
    for key in d["sites"]:
        x = sites[key]
        for k, p in zip(x["lots"], x["refs"]):
            out.writerow(
                [
                    len(x["lots"]),
                    x["town"],
                    x["ward"],
                    key,
                    k,
                    p["所在"],
                    p["地番"],
                    d["wards"][x["code"]]["records"][k]["area"],
                    d["archives"][x["code"]]["sha256"],
                    "+".join(x["needs"]),
                ]
            )
    return f.getvalue()


def signature():
    files = [
        "batch",
        "terrain",
        "lidar",
        "core",
        "route_layers",
        "tbar",
        "hb_discretion",
    ]
    return hashlib.sha256(
        fringe.encode(
            [
                PINS,
                *[view.digest(ROOT / f"scripts/snowrecon_{s}.py") for s in files],
                inputs.RETURN_MIN,
                inputs.RETURN_P25_MIN,
                inputs.STEEP_LIMIT,
                mid.hb.MARGIN,
            ]
        ).encode()
    ).hexdigest()


def memo_key(keys, tiles, sig):
    return hashlib.sha256(fringe.encode([sig, keys, tiles]).encode()).hexdigest()


def save_memo(path, res):
    payload = dict(res)
    if "paths" in res:
        payload["paths"] = {k: sh.to_wkb(v, hex=True) for k, v in res["paths"].items()}
    if "mask" in res:
        payload["mask"] = sh.to_wkb(res["mask"], hex=True)
    path.write_text(fringe.encode(payload))


def screen(r, code, t, parts, budget, pool, sig):
    # Local native measurement cache keyed by the complete lot and DEM hashes plus evaluator revision.
    cache = TMP / "measurements"
    cache.mkdir(exist_ok=True)
    jobs = []
    pending = []
    for x in sorted(
        (x for x in t["rows"] if x["gate"] == "native" and "coverage_ratio" not in x),
        key=lambda x: r.order(t, x),
    ):
        geoms = [parts[k][0] for k in x["lots"]]
        g = sh.union_all(geoms)
        if b.seam_overlap(geoms, b.core.local_crs(g)):
            x["gate"] = "seam_overlap"
            continue
        keys = view.keys(g)
        budget.acquire(keys)
        missing = sorted(set(keys) - budget.verified.keys())
        if missing:
            x.update(gate="dem1a_pending", missing=missing)
            continue
        path = cache / memo_key(x["lots"], {k: budget.verified[k] for k in keys}, sig)
        if path.exists():
            res = json.loads(path.read_bytes())
            if "paths" in res:
                res["paths"] = {k: sh.from_wkb(v) for k, v in res["paths"].items()}
            if "mask" in res:
                res["mask"] = sh.from_wkb(res["mask"])
            x.update(res)
        else:
            pending.append((x, path))
            jobs.append(
                (g, g, {k: (str(budget.paths[k]), budget.verified[k]) for k in keys})
            )
    print(code, len(jobs), "uncached native sets", flush=True)
    for i, ((x, path), result) in enumerate(zip(pending, pool.map(r.measure, jobs))):
        save_memo(path, result)
        x.update(result)
        if i % 25 == 0:
            r.space()
            print(code, i, result.get("gate", "terrain ready"), flush=True)


def bankei_features():
    """Read geometry only from the same pinned PBF as the ski exclusion."""
    import osmium

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    pin = b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    require(view.digest(path) == pin, "Hokkaido OSM drift")
    name = "さっぽろばんけいスキー場"
    areas, lines = {}, {}
    ways = (
        osmium.FileProcessor(str(path)).with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("landuse", "piste:type", "aerialway"))
    )
    for w in ways:
        if w.tags.get("landuse") == "winter_sports" and w.tags.get("name") == name:
            require(w.is_closed(), "Bankei boundary")
            areas[w.id] = sh.Polygon([(n.lon, n.lat) for n in w.nodes])
        if (w.tags.get("piste:type") or w.tags.get("aerialway")) and len(w.nodes) >= 2:
            if w.tags.get("area") == "yes" and w.is_closed():
                continue
            lines[str(w.id)] = sh.LineString([(n.lon, n.lat) for n in w.nodes])
    require(len(areas) == 1, "Bankei area identity")
    way, area = next(iter(areas.items()))
    local = {k: sh.geometry.mapping(g) for k, g in lines.items() if g.intersects(area)}
    require(local, "Bankei piste/lift ways")
    return dict(name=name, sha256=pin, way=way, area=sh.geometry.mapping(area), lines=local)


def bankei_distances(geometry, features):
    """Shortest horizontal gaps from the entire assembly in its local metric CRS."""
    g = sh.geometry.shape(geometry)
    crs = b.core.local_crs(g)
    lot = b.core.to_metres(g, crs)
    area = b.core.to_metres(sh.geometry.shape(features["area"]), crs)
    keys = sorted(features["lines"])
    lines = b.core.to_metres([sh.geometry.shape(features["lines"][k]) for k in keys], crs)
    distance, way = min((lot.distance(line), k) for k, line in zip(keys, lines))
    return dict(area_m=lot.distance(area), line_m=distance, line_way=way)


def add_bankei(d):
    features = d["bankei"] = bankei_features()
    for ward in d["wards"].values():
        for x in ward.get("sets", []):
            if x["gate"] == "eligible":
                x["bankei"] = bankei_distances(x["geometry"], features)


def build(limit):
    r, prior = dependency()
    r.space()
    sig = signature()
    with native.guarded(), patch.object(view, "space", r.space):
        table, pins = setup(r)
        budget = mid.Budget(TMP, limit)
        ok = r.preflight(budget)
        with patch.dict(deck.RESORTS, kiroro="Kiroro Resort"):
            lifts = deck.lifts_from_pbf(b.routes.CACHE / "osm/hokkaido.osm.pbf")
    d = dict(
        wards=table,
        archives=pins,
        preflight=ok,
        lifts=lifts,
        targets=targets(),
        rules=r.RULES,
        source=REV,
        pins=PINS,
        stops=stops(prior),
        sites=[],
        shapes={},
        adjacent={},
        manifest=budget.manifest,
    )
    for code, meta in table.items():
        meta["status"] = (
            "no_pass_cells"
            if not meta["cells"]
            else "archive_unavailable"
            if not pins[code]["match"]
            else "dem1a_pending"
        )
    towns = {}
    if ok:
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(r.stage, [p for p in pins.values() if p["match"]]))
        with (
            native.guarded(),
            patch.object(view, "space", r.space),
            patch.object(b.core, "transformer", lru_cache(64)(b.core.transformer)),
            patch.object(r, "TOWNS", {k: k for k in pins}),
        ):
            with patch.object(r, "TOWNS", {v["town"]: k for k, v in table.items()}):
                env = r.layers()
            cache = view.Terrain(TMP)
            rays = mid.RayCache()
            towns = inventory(r, pins, table, lifts, env, cache)
            with ProcessPoolExecutor(3) as pool:
                for code, t in towns.items():
                    parts = {c.digest(v[0]): v for v in r.restore(pins[code])}
                    if table[code]["name"] == "南区":
                        t["south"] = code
                    screen(r, code, t, parts, budget, pool, sig)
                    grow(r, code, t, parts, budget, cache, rays, d["targets"])
                    screen(r, code, t, parts, budget, pool, sig)
                    judge(r, code, t, table, parts, env, budget, d, prior, rays)
                    r.space()
            d.update(coarse=cache.pins, rays=rays.pins)
    archive_table(d, towns)
    compact_edges(d)
    add_bankei(d)
    write_ledger(ROOT / inputs.SAPPORO_VERIFIED_LEDGER, towns)
    d.update(downloaded=sorted(budget.downloaded), controls=sorted(budget.controls))
    (ROOT / inputs.SAPPORO_VERIFIED_PACKET).write_text(packet(d))
    (ROOT / inputs.SAPPORO_VERIFIED).write_text(
        fringe.encode(inputs.stamped(inputs.SAPPORO_VERIFIED, d))
    )
    print(
        len(d["sites"]),
        "sites",
        len(d["manifest"]),
        "tiles",
        len(d["downloaded"]),
        "new requests",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wards", choices=["all-with-g02-22-pass"], required=True)
    parser.add_argument("--towns", choices=["島牧村"], required=True)
    parser.add_argument("--rejudge-steep", type=int, choices=[283], required=True)
    parser.add_argument("--max-new-tiles", type=int, default=6000)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 6000, "tile cap")
    build(args.max_new_tiles)
