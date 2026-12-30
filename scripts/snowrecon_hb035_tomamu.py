"""Run 126. HB-035 and connected whole lots, for review only."""

import argparse, csv, io, json, os, shutil, zipfile
from pathlib import Path
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import shapely as sh
import snowrecon_verified_fringe as v
from snowrecon_verified_fringe import (
    b,
    bst,
    c,
    core,
    inputs,
    lidar,
    mid,
    native,
    rl,
    view,
    require,
    ROOT,
)
import snowrecon_capacity_new_sites as cap
import snowrecon_candidate_book as book
import snowrecon_minyurin as forest
import snowrecon_furano_followup as fu
import snowrecon_resorts as resorts

ID = "HB-035"
SKI = 913328023
TMP = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr126"))
RULES = v.RULES
DSM = next(k for k in book.PIN if "N43_00_E142" in k)


def space():
    require(shutil.disk_usage("/").free >= 3 * 1024**3, "disk floor")
    require(sum(p.stat().st_size for p in TMP.rglob("*") if p.is_file()) < 1024**3, "scratch cap")


def allowed(url):
    if url != f"https://{book.HOST}/{DSM}/{DSM}.tif":
        native.allowed(url)


def parent():
    return next(r for r in b.read(inputs.CANDIDATE_BOOK)["groups"] if r["id"] == ID)


def identity(row):
    ref = row["map"]["parcels"][0]
    filename = row["audit"]["archive"]
    pin = next(p["sha256"] for p in b.read(view.MOJ) if Path(p["url"]).name == filename)
    path = v.CACHE / filename
    require(
        path.is_file() and view.digest(path) == pin == row["audit"]["sha256"], "archive re-check pending"
    )
    items = [
        (g, {k: p[k] for k in ("所在", "地番")}, pin) for g, p in b.whole_lots(v.fringe.stream(path))
    ]
    (lot,) = [x for x in items if x[1] == {k: ref[k] for k in ("所在", "地番")}]
    g = lot[0]
    area = core.to_metres(g, core.local_crs(g)).area
    require(
        c.digest(g) == ref["hash"] and round(area, 2) == ref["area_m2"] and mid.audit([lot]) == [lot[1]],
        "HB-035 audit",
    )
    return (
        lot,
        items,
        dict(
            archive=filename,
            sha256=pin,
            area_m2=area,
            hash=c.digest(g),
            audit="ok",
            count=len(items),
            town=row["town"],
            ref=lot[1],
        ),
    )


def osm(g, coarse):
    import osmium

    path = b.routes.CACHE / "osm/hokkaido.osm.pbf"
    pin = b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]
    require(view.digest(path) == pin["sha256"], "OSM drift")
    ways = []
    stations = {}
    area = peak = None
    for item in (
        osmium.FileProcessor(path)
        .with_locations()
        .with_filter(osmium.filter.KeyFilter("aerialway", "natural", "landuse"))
    ):
        if item.is_node():
            if item.tags.get("name") == "トマム山" and item.tags.get("ele"):
                peak = dict(
                    node=item.id, point=[item.location.lon, item.location.lat, float(item.tags["ele"])]
                )
            if item.tags.get("aerialway") == "station":
                stations[item.id] = [item.location.lon, item.location.lat]
        elif item.is_way():
            if item.id == SKI:
                require(item.tags.get("landuse") == "winter_sports" and item.is_closed(), "ski area")
                area = sh.Polygon([(n.lon, n.lat) for n in item.nodes])
            if (
                item.tags.get("aerialway")
                in ("chair_lift", "gondola", "magic_carpet", "drag_lift", "cable_car")
                and item.tags.get("abandoned") != "yes"
            ):
                ways.append(
                    dict(
                        way=item.id,
                        kind=item.tags["aerialway"],
                        name=item.tags.get("name:en") or item.tags.get("name") or item.tags.get("ref"),
                        nodes=[[n.ref, n.lon, n.lat] for n in item.nodes],
                    )
                )
    require(area and peak, "Tomamu missing")
    lifts = []
    for w in ways:
        line = sh.LineString([x[1:] for x in w["nodes"]])
        if not line.intersects(area):
            continue
        ends = [w["nodes"][0], w["nodes"][-1]]
        z = [core.elev_at(*p[1:], loader=coarse.tile) for p in ends]
        require(None not in z, "lift DEM")
        w.update(bottom=ends[int(np.argmin(z))], heights=z)
        lifts.append(w)
    require(lifts, "lifts missing")
    return area, dict(
        source=pin,
        way=SKI,
        geometry=sh.geometry.mapping(area),
        lifts=lifts,
        peak=peak,
        stations=[
            [k, *p]
            for k, p in stations.items()
            if area.covers(sh.Point(p)) or any(k in (w["nodes"][0][0], w["nodes"][-1][0]) for w in lifts)
        ],
    )


def census(lot, items, area):
    crs = core.local_crs(lot[0])
    base = core.to_metres(lot[0], crs)
    link = sh.shortest_line(base, core.to_metres(area, crs))
    ring = []
    for h, p, digest in items:
        if p == lot[1]:
            continue
        local = core.to_metres(h, crs)
        dist = local.distance(base)
        if dist <= 500 or local.intersects(link):
            ring.append((dist, h, p, digest))
    return [(lot[0], lot[1], lot[2], 0.0)] + [
        (h, p, d, dist)
        for dist, h, p, d in sorted(ring, key=lambda r: (r[0], r[2]["所在"], r[2]["地番"]))
    ], core.from_metres(link, crs)


def registers(parts):
    """Run 83's keyed local subcompartment overlay. Never fetch or export raw register fields."""
    src = forest.WORK / "08.zip"
    pin = inputs.MINYURIN_SOURCES["08"][1]
    if not src.is_file() or view.digest(src) != pin:
        return dict(available=False, reason="森林簿 not available until G空間 returns (4 Jan)"), []
    import pyogrio.raw

    with zipfile.ZipFile(src) as z:
        for ext in ("shp", "shx", "prj", "dbf"):
            (name,) = [n for n in z.namelist() if n.endswith("_s." + ext)]
            (TMP / ("08." + ext)).write_bytes(z.read(name))
        meta, _, wkb, (keys,) = pyogrio.raw.read(TMP / "08.shp", columns=["KEYCODE"], encoding="CP932")
        require(meta["crs"] == "EPSG:2454", "subcompartment projection")
        tree = sh.STRtree(sh.from_wkb(wkb))
        (name,) = [
            n for n in z.namelist() if n.encode("cp437").decode("cp932").endswith("森林簿データ.xlsx")
        ]
        data = forest.cells(zipfile.ZipFile(io.BytesIO(z.read(name))), 1, "AIJKLMN")
        header = next(data)
        require(
            header["A"] == "KEYCODE" and all(header[k].startswith("森林種類") for k in "IJKLMN"),
            "code schema",
        )
        codes = defaultdict(set)
        for row in data:
            if "A" in row:
                codes[row["A"]].update(int(row[k]) for k in "IJKLMN" if row.get(k) and int(row[k]))
    results = []
    for h, *_ in parts:
        m = core.to_metres(h, 2454, 6668)
        hits = defaultdict(list)
        for i in tree.query(m):
            clip = m.intersection(sh.make_valid(tree.geometries[i]))
            if clip.area:
                hits["mapped"].append(clip)
                for k in codes[keys[i]]:
                    hits[str(k)].append(clip)
                    if 11 <= k <= 27:
                        hits["protection"].append(clip)
        results.append({k: sh.union_all(vv).area for k, vv in hits.items()})
    return dict(available=True, year=2014, sha256=pin, protection_codes=[11, 27]), results


def distance_info(g, crs, osm_data):
    def near(seq):
        distance, way = min((g.distance(core.to_metres(h, crs)), num) for num, h in seq)
        return dict(m=distance, id=way)

    lifts = osm_data["lifts"]
    lines = [(w["way"], sh.LineString([p[1:] for p in w["nodes"]])) for w in lifts]
    stations = [(p[0], sh.Point(p[1:])) for p in osm_data["stations"]]
    ends = [(p[0], sh.Point(p[1:])) for w in lifts for p in [w["nodes"][0], w["nodes"][-1]]]
    return dict(
        lift=near(lines),
        terminal=near(ends),
        station=near(stations) if stations else None,
        bottom=near([(w["bottom"][0], sh.Point(w["bottom"][1:])) for w in lifts]),
    )


def describe(parts, env, ski, osm_data, register):
    crs = core.local_crs(parts[0][0])
    local = core.to_metres(ski, crs)
    base = core.to_metres(parts[0][0], crs)
    rows = []
    for i, (h, p, sha, d) in enumerate(parts):
        m = core.to_metres(h, crs)
        info = v.describe(h, env)
        clip = core.to_metres(h.intersection(ski), crs)
        area = clip.area
        flags = info["overlaps"]
        if area:
            kind = "inside mapped ski area (OSM)"
        elif "kokuyu" in flags:
            kind = "national interface"
        elif set(info["blocks"]) - {"hoan"}:
            kind = "blocked"
        elif "hoan" in info["blocks"]:
            kind = "ski-through only"
        elif info["review"]:
            kind = "sliver_review"
        else:
            kind = "clearable"
        if i == 0:
            require(kind == "clearable", "base changed")
        rows.append(
            dict(
                key=i,
                ref=p,
                hash=c.digest(h),
                geometry=sh.geometry.mapping(h),
                ring=0 if not i else 1 if d <= 30 else 2,
                gap_m=d,
                shared_m=b.shared_edge(base, m) if i and d == 0 else 0,
                ski_m=m.distance(local),
                ski_m2=area,
                ski_pct=100 * area / info["area"],
                ski_width_m=v.width(clip) if area else 0,
                touches=h.touches(ski),
                kind=kind,
                forest2014_m2=register[i] if register else None,
                **distance_info(m, crs, osm_data),
                **info,
            )
        )
    return rows


def groups(rows, parts, env):
    keys = [
        i for i, r in enumerate(rows) if r["kind"] in ("clearable", "sliver_review", "ski-through only")
    ]
    adj = defaultdict(set)
    for i, j in b.graph([parts[k][0] for k in keys], env[0][-1]):
        adj[keys[i]].add(keys[j])
        adj[keys[j]].add(keys[i])
    for i, r in enumerate(rows):
        r["links"] = sorted(adj[i])
    return enumerate_sets(rows)


def enumerate_sets(rows):
    layer = {(0,)}
    out = []
    for n in range(RULES["site_lots_max"]):
        out += sorted(layer)
        layer = {
            tuple(sorted(row + (k,)))
            for row in layer
            for i in row
            for k in rows[i]["links"]
            if k not in row
        }
    return out


def native_lots(parts, rows, budget):
    """Prioritize the anchor, ski-interface ring 1 and the remaining first ring."""
    for r in sorted(rows, key=lambda r: (r["ring"], r["ski_m"], r["key"])):
        h = parts[r["key"]][0]
        keys = view.keys(h)
        budget.acquire(keys)
        missing = sorted(set(keys) - budget.verified.keys())
        if missing:
            r.update(dem="dem1a_pending", missing=missing)
            continue
        raw, _, ratio, relief, digest, inside, _ = lidar.surface(h, masks=True)
        r.update(
            dem="full" if ratio == 1 else "incomplete",
            coverage=ratio,
            relief_m=relief,
            dem_sha256=digest,
        )
        if ratio == 1:
            heights = raw[inside]
            lo = float(heights.min())
            hi = float(heights.max())
            r.update(low_m=lo, high_m=hi)
            r["added_relief_m"] = max(hi - rows[0]["high_m"], 0) + max(rows[0]["low_m"] - lo, 0)


def measure(job):
    g, base, pins = job

    def load(x, y, z):
        return v.read(*pins[f"{z}/{x}/{y}"])

    with native.guarded(), patch.object(lidar, "load", load), patch.object(
        core, "transformer", lru_cache(128)(core.transformer)
    ):
        src = lidar.surface(g)
        ev = {}
        m = lidar.verify(g, source=src, graded=b.graded_return, graded_within=base, evidence=ev)
        r = {k: m[k] for k in ("relief_1a", "coverage_ratio", "dem1a_sha256", "graded_3m", "graded_5m")}
        if not m["return_msr"]:
            return dict(r, stops=["incomplete_dem"])
        z, dst, inside, mask = (ev[k] for k in ("grid", "dst", "inside", "grade_mask"))
        crs = core.local_crs(g)

        def point(i):
            y, x = np.unravel_index(i, z.shape)
            return list(core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))

        low = point(np.where(mask, z, np.inf).argmin())
        top = point(np.where(inside, z, -np.inf).argmax())
        r.update(
            median=m["return_msr"]["median"],
            p25=m["return_msr"]["p25"],
            steep_m=m["steep_msr"]["median"],
            steep_max_m=m["steep_msr"]["max"],
            low=low,
            top=top,
            uphill=g.equals(base) or z[mask].max() < z[inside].max(),
            stops=[],
            paths={},
        )
        mode, miss = v.vertical(r)
        r["mode"] = mode
        r["discretion"] = (
            v.hb.review(
                v.hb.terrain(dict(r, return_mode=mode or "natural")), floor="pass", other_gates=True
            )
            if miss or not mode
            else None
        )
        if not mode or miss and r["discretion"]["tier"] != "discretion":
            r["stops"].append("return")
        if not r["uphill"]:
            r["stops"].append("not_uphill")
        if not base.covers(sh.Point(low)):
            r["stops"].append("station")
        xyz = rl.descent(z, ev["return_mask"], dst)
        xy = core.from_metres(sh.LineString(xyz[:, :2]), crs)
        r.update(path_length_m=sh.LineString(xyz[:, :2]).length, path_drop_m=xyz[0, 2] - xyz[-1, 2])
        r["paths"]["natural"] = sh.geometry.mapping(xy)
        if mode == "graded":
            for key in ("return_track", "graded_5m_track"):
                if not ev.get(key):
                    r["stops"].append("track")
                    continue
                path = sh.geometry.shape(ev[key]["geometry"])
                if not base.covers(path):
                    r["stops"].append("track")
                r["paths"][key] = sh.geometry.mapping(path)
                r[key + "_length_m"] = core.to_metres(sh.force_2d(path), crs).length
        if r["steep_max_m"] >= v.terrain.SUSTAINED_M:
            r["steep_mask"] = sh.geometry.mapping(core.from_metres(v.steep_geometry(g, src), crs))
        return r


def snow(point):
    from snowrecon_opportunity import depths

    code = b.climate.mesh_code(*point[::-1])
    out = dict(code=code)
    for src in ("G02-12", "G02-22"):
        fit = b.read("data/snowrecon_snowline.json")[b.climate.region_key(src)]["Kamikawa"]
        cm = depths({code}, True, source=src).get(code)
        out[src] = {"cm": cm}
        for version, (_, floor, se) in b.climate.floor_fields(fit).items():
            out[src][version] = dict(
                threshold=floor, se=se, required_cm=floor + se, verdict=b.climate.verdict(cm, floor, se)
            )
    return out


snow = lru_cache(None)(snow)


def judge(r, g, base, roads, budget, cat_route):
    if not r.get("low"):
        return
    point = r["low"]
    crs = core.local_crs(g)
    distance, road = b.access(point, roads)
    r.update(road_m=distance, road=road, snow=snow(tuple(point)))
    if distance > 1000:
        r["stops"].append("road")
    r["needs"] = []
    options = [
        extra
        for src, version, extra in [
            ("G02-12", "v1", []),
            ("G02-22", "v1", ["mesh_src=G02-22"]),
            ("G02-12", "v2", ["Kamikawa v2"]),
            ("G02-22", "v2", ["mesh_src=G02-22", "Kamikawa v2"]),
        ]
        if r["snow"][src][version]["verdict"] == "pass"
    ]
    if not options:
        r["stops"].append("snow")
    else:
        r["needs"].extend(options[0])
    if r["mode"] == "graded":
        r["needs"].append("return_graded")
    if r["ski_only"]:
        r["needs"].append("allow_skithrough")
    if any(s["width_m"] <= 5 for s in r["seams"]):
        r["review"]["seam"] = ["boundary"]
    if r["review"]:
        r["needs"].append("sliver_review")
    budget.missing.clear()
    if budget.reserve(c.tiles(bst.cat_window(road, r["top"], crs)), 0):
        cat = cat_route(tuple(road), tuple(r["top"]), crs)
        if not cat or not cat["feasible"] or cat["max_grade"] > 25:
            r["stops"].append("cat")
        else:
            r["paths"]["cat"] = sh.geometry.mapping(sh.LineString(cat["path"]))
            r.update(cat_km=cat["cat_route_km"], cat_max_deg=cat["max_grade"])
    else:
        r["stops"].append("dem1a_pending")
        r["missing"] = sorted(budget.missing)
    if r.get("steep_mask"):
        steep = core.to_metres(sh.geometry.shape(r["steep_mask"]), crs)
        paths = {
            k: core.to_metres(sh.force_2d(sh.geometry.shape(path)), crs)
            for k, path in r["paths"].items()
            if k == "cat" or (k == "natural") == (r["mode"] == "natural")
        }
        r["steep_test"] = v.avoid(steep, paths)
        if r["steep_m"] >= inputs.STEEP_LIMIT and r["steep_test"]["verdict"] == "fail":
            r["stops"].append("steep")
    else:
        r["steep_test"] = dict(verdict="no sustained cells", area_m2=0)
    z, dst, _ = lidar.resample(g, *lidar.surface(g)[:2], 3)
    lift = bst.lift_line(core.to_metres(base, crs), z, dst, crs, road)
    if lift and base.covers(lift[1]):
        r["lift"] = dict(lift[0], line=sh.geometry.mapping(lift[1]))
    else:
        r["needs"].append("tbar_flag")
    if r["discretion"] and not r["stops"]:
        r["needs"].append("discretion")
    r["status"] = (
        r["stops"][0]
        if r["stops"]
        else (
            "sliver_review"
            if r["review"]
            else (
                "steep_warning"
                if r["steep_m"] >= inputs.STEEP_LIMIT
                else "discretion" if r["discretion"] else "conditional" if r["needs"] else "pass"
            )
        )
    )


def blocks(groups, parts, rows, env, budget):
    def priority(group):
        return (
            len(group),
            -max(rows[i].get("added_relief_m", 0) for i in group),
            min(rows[i]["ski_m"] for i in group),
            group,
        )

    jobs = []
    results = []
    out = []
    for index, group in enumerate(sorted(groups, key=priority)):
        upper = [i for i in group if rows[i]["kind"] == "ski-through only"]
        clear = [i for i in group if i not in upper]
        geoms = [parts[i][0] for i in group]
        g = sh.union_all(geoms)
        base = sh.union_all([parts[i][0] for i in clear])
        crs = core.local_crs(g)
        review = {i: rows[i]["review"] for i in group if rows[i]["review"]}
        row = dict(
            id=ID if not index else f"{ID}-b{index}",
            lots=group,
            ski_only=upper,
            review=review,
            lane="ski-through" if upper else "base",
            area_m2=core.to_metres(g, crs).area,
            base_m2=core.to_metres(base, crs).area,
        )
        out.append((row, g, base))
        keys = view.keys(g)
        budget.acquire(keys)
        missing = sorted(set(keys) - budget.verified.keys())
        if missing:
            row.update(missing=missing, status="dem1a_pending", stops=["dem1a_pending"])
            continue
        jobs.append((g, base, {k: (str(budget.paths[k]), budget.verified[k]) for k in keys}))
        results.append((row, geoms))
    with ProcessPoolExecutor(4) as pool:
        for n, ((r, geoms), result) in enumerate(zip(results, pool.map(measure, jobs))):
            r.update(result)
            r["seams"] = seams(r, geoms)
            if any(t["width_m"] > 5 and t["area_m2"] >= 0.005 for t in r["seams"]):
                r["stops"].append("seam")
            if n % 10 == 0:
                print("Terrain", n, len(results), flush=True)
    cat_route = lru_cache(128)(bst.cat_route)
    for row, g, base in out:
        judge(row, g, base, env[3], budget, cat_route)
        if "status" not in row:
            row["status"] = row["stops"][0]
    return out


def seams(row, geoms):
    crs = core.local_crs(geoms[0])
    result = []
    for i, g in enumerate(geoms):
        for j, h in enumerate(geoms[:i]):
            cut = core.to_metres(g.intersection(h), crs)
            if cut.area:
                result.append(
                    dict(
                        pair=[row["lots"][j], row["lots"][i]],
                        area_m2=cut.area,
                        pct=100 * cut.area / row["area_m2"],
                        width_m=v.width(cut),
                    )
                )
    return result


def capacity(row, out):
    model = Path(os.environ["MODEL"])
    require(
        all(view.digest(model / k) == h for k, h in b.read(inputs.CAPACITY_SOURCES)["model"].items()),
        "model drift",
    )
    pins = {}
    with patch.object(sh, "transform", fu.model_transform(sh.transform)), cap.rank.model_directory(
        model
    ):
        import terrain, score, storms

        storms.C = TMP
        require(
            cap.rank.benchmark(terrain, model)["passed"]
            and all(score.cfg[k] == val for k, val in cap.rank.ASSUMPTIONS.items()),
            "capacity controls",
        )
        weather, digest = cap.weather(row["station_id"], model, TMP, storms)
        require(digest == row["capacity"][0]["series_sha256"], "storm drift")
        tile = cap.cached_tile(model, pins)
        for r, g, base in out:
            r["days"] = cap.capacity(g, terrain, score, weather, tile)
            require(r["days"] is not None, "capacity unavailable")
        return dict(
            station=weather["station"],
            series_sha256=digest,
            storm_days=weather["mean_days"],
            assumptions=cap.rank.ASSUMPTIONS,
            dem=pins,
        )


def sight(row, osm_data, budget, coarse):
    import rasterio

    path = book.CACHE / (DSM + ".tif")
    if not path.is_file():
        path = TMP / path.name
        book.download(DSM, path, book.LIMIT)
    require(view.digest(path) == book.PIN[DSM], "DSM drift")
    with rasterio.open(path) as src:
        grid = src.read(1)

    def sample(x, y):
        return grid[
            44 * 3600 - np.rint(y * 3600).astype(int), np.rint(x * 3600).astype(int) - 142 * 3600
        ]

    def ground(x, y):
        def native_tile(z, i, j):
            return budget.load(i, j, z) if f"{z}/{i}/{j}" in budget.verified else None

        h = core.elev_at(x, y, zoom=17, loader=native_tile)
        return h if h is not None else core.elev_at(x, y, zoom=15, loader=coarse.tile)

    def ray(p):
        # Ignore voids only for an upper bound on clearance. A measured
        # obstruction proves blockage, but missing samples cannot prove a view.
        gaps = []

        def measured(x, y):
            z = ground(x, y)
            if z is None:
                gaps.append([x, y])
                return -np.inf
            return z

        limit = resorts.clearance(observer, p, measured)
        return dict(
            surface=book.ray(observer, p, sample),
            ground_m=None if gaps else limit,
            sampled_min_m=limit,
            void_count=len(gaps),
            ground=(
                "blocked"
                if limit is not None and limit < inputs.MIN_VIEW_CLEARANCE_M
                else "unknown" if gaps or limit is None else "clear"
            ),
        )

    observer = row["view"]["gsi"]["observer"]
    targets = {
        k: p
        for k, p in b.read(inputs.FURANO_FOLLOWUP)["targets"].items()
        if k in ("furano", "tokachidake")
    }
    targets["tomamu"] = osm_data["peak"]["point"]
    return dict(
        observer=observer,
        targets=targets,
        dsm={DSM: book.PIN[DSM]},
        rays={k: ray(p) for k, p in targets.items()},
    )


def interfaces(env, ski, parts):
    frame = sh.box(*sh.total_bounds([ski, *[p[0] for p in parts]]))
    crs = core.local_crs(ski)
    result = {}
    for name in ("kokuyu", "hoan"):
        tree = env[2][name]
        hits = tree.geometries.take(tree.query(frame, predicate="intersects"))
        mask = sh.union_all(hits).intersection(frame)
        clip = core.to_metres(mask.intersection(ski), crs)
        result[name] = dict(
            geometry=sh.geometry.mapping(mask),
            ski_m2=clip.area,
            ski_pct=100 * clip.area / core.to_metres(ski, crs).area,
            width_m=v.width(clip),
        )
    return result


def finish(rows, out, views):
    data = b.read("docs/snowrecon_access.json")
    destinations = {
        k: data["points"][data["plots"][ID][2 * i]]
        for k, i in dict(
            airstrip=0, public=1, airline=3, major=5, town=6, city50k=9, city100k=10
        ).items()
    }
    members = Counter(i for r, g, _ in out for i in r["lots"])
    for i, p in enumerate(rows):
        p["configurations"] = members[i]
        if not members[i]:
            p["excluded"] = (
                p["kind"]
                if p["kind"] not in ("clearable", "ski-through only", "sliver_review")
                else "No eligible connected path in five lots"
            )
    for r, g, base in out:
        r["getting_there_km"] = {
            k: resorts.GEOD.inv(*g.centroid.coords[0], *p[-2:])[2] / 1000
            for k, p in destinations.items()
        }
        r["views"] = views["rays"]
        r["roles"] = {}
        for i in r["lots"]:
            h = sh.geometry.shape(rows[i]["geometry"])
            roles = ["ski-through" if i in r["ski_only"] else "base"]
            for key in ("top", "low"):
                if key in r and h.covers(sh.Point(r[key])):
                    roles.append(key)
            if "paths" in r and h.intersects(sh.geometry.shape(r["paths"]["natural"])):
                roles.append("return")
            r["roles"][i] = roles
    metrics = ["relief_1a", "median", "path_length_m", "days"]
    return destinations, {
        key: max((r for r, _, _ in out if r.get(key) is not None), key=lambda r: r[key])["id"]
        for key in metrics
    }


def run(budget):
    row = parent()
    lot, items, audit = identity(row)
    require(
        not any(
            row["town"] in d["municipalities"] for d in b.read(inputs.DOYU_TABLE)["districts"].values()
        ),
        "municipality listed",
    )
    coarse = view.Terrain(TMP)
    ski, osm_data = osm(lot[0], coarse)
    parts, link = census(lot, items, ski)
    register, codes = registers(parts)
    print("Census", len(parts), flush=True)
    with patch.object(v, "TOWNS", {row["town"]: "01463"}):
        env = v.layers()
    rows = describe(parts, env, ski, osm_data, codes)
    sets = groups(rows, parts, env)
    native_lots(parts, rows, budget)
    print("Native", Counter(p["dem"] for p in rows), len(sets), flush=True)
    out = blocks(sets, parts, rows, env, budget)
    print("Gates", Counter(r["status"] for r, _, _ in out), flush=True)
    stats = capacity(row, out)
    views = sight(row, osm_data, budget, coarse)
    destinations, best = finish(rows, out, views)
    masks = interfaces(env, ski, parts)
    roads = env[0][4]
    access = sh.Point(row["access"]["point"])
    highway = roads.geometries[roads.nearest(access)]
    require(
        row["access"]["straight_m"] == out[0][0]["road_m"] and highway.distance(access) < 1e-7,
        "road point drift",
    )
    osm_data["road"] = sh.geometry.mapping(highway)
    notes = [
        f"OSM nearest aerialway {rows[0]['lift']['m']} m. Any tie-in requires a legal link and operator agreement.",
        "OSM winter sports overlap may indicate operating land. Confirm adjoining title and lease status via the registry.",
        "G02 snow normals disagree. Winter access unverified. V2 T0 capacity falls short of the storm interval.",
    ]
    if masks["kokuyu"]["ski_m2"]:
        notes.append(
            "A13 08 under the mapped ski area. Confirm any national forest lease with 森林管理署 or the registry."
        )
    return dict(
        identity=audit,
        notes=notes,
        municipality_absent=True,
        access=row["access"],
        rules=RULES,
        register=register,
        osm=osm_data,
        link=sh.geometry.mapping(link),
        lots=rows,
        blocks=[r for r, g, base in out],
        best=best,
        interfaces=masks,
        destinations=destinations,
        capacity=stats,
        view=views,
        dem1a=budget.manifest,
        new_keys=sorted(budget.downloaded),
        coarse=coarse.pins,
    )


def packet(d):
    s = io.StringIO()
    writer = csv.writer(s, lineterminator="\n")
    writer.writerow(
        [
            "lot_count",
            "id",
            "所在/地番",
            "lane",
            "needs",
            "status",
            "stops",
            "relief_m",
            "median_m",
            "p25_m",
            "days",
        ]
    )
    for r in d["blocks"]:
        refs = [d["lots"][i]["ref"] for i in r["lots"]]
        writer.writerow(
            [
                len(refs),
                r["id"],
                " | ".join(p["所在"] + " " + p["地番"] for p in refs),
                r["lane"],
                " + ".join(r.get("needs", [])),
                r["status"],
                " + ".join(r["stops"]),
                r.get("relief_1a"),
                r.get("median"),
                r.get("p25"),
                r["days"],
            ]
        )
    return s.getvalue()


def publish(data):
    d = json.loads(json.dumps(data, allow_nan=False, default=lambda x: x.item()))
    (ROOT / inputs.HB035_BLOCKS).write_text(packet(d))
    (ROOT / inputs.HB035_TOMAMU).write_text(v.fringe.encode(inputs.stamped(inputs.HB035_TOMAMU, d)))
    print("Best", d["best"], "new DEM1A", len(d["new_keys"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-new-tiles", type=int, default=2500)
    limit = parser.parse_args().max_new_tiles
    require(0 <= limit <= 2500 and TMP == Path("/tmp/sr126"), "budget or scratch")
    space()
    TMP.mkdir()
    try:
        budget = mid.Budget(TMP, limit)
        with native.guarded(), patch.object(view, "allowed", allowed), patch.object(
            core, "transformer", lru_cache(128)(core.transformer)
        ), patch.object(view, "space", space), patch.object(mid, "space", space), patch.object(
            lidar, "load", budget.load
        ), patch.object(
            lidar, "prefetch", lambda g: None
        ):
            data = run(budget)
            space()
            publish(data)
    finally:
        shutil.rmtree(TMP)


if __name__ == "__main__":
    main()
