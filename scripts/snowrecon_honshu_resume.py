"""Continuation of the pinned northern Tohoku beams. Never replace the original checkpoints."""

import json
import time
from functools import lru_cache
from collections import Counter
import shapely as sh
import snowrecon_honshu_sweep as s

QUEUE = {"06322": 28920, "06203": 18014, "03366": 11732}
CACHE = s.ROOT / "resume"
LIMIT = 6000


def town(code):
    t = s.Town(code)
    data = s.read(s.ROOT / (code + ".growth"))
    for n in ("info", "heights"):
        setattr(t, n, {int(i): v for i, v in data[n].items()})
    return t, data["groups"]


def checkpoint(code):
    return CACHE / (code + ".jsonl")


def replay(code):
    path = checkpoint(code)
    if not path.exists():
        return []
    with path.open() as f:
        rows = [json.loads(line) for line in f]
    if any(r[0] != QUEUE[code] + i for i, r in enumerate(rows)):
        raise ValueError("out of order")
    return rows


def reserve(keys):
    names = {s.g.c.tile_name(k) for k in keys}
    log = CACHE / "tiles"
    new = names - reserve.used - reserve.used_original
    if len(reserve.used) + len(new) > LIMIT:
        return False
    if new:
        s.guard()
        with log.open("a") as f:
            for n in sorted(new):
                print(n, file=f)
        reserve.used.update(new)
    s.acquire(keys)
    return True


def resume(fetch=False):
    s.configure()
    s.guard()
    pins = s.read(s.SOURCES)
    s.verify(pins)
    s.FETCH = fetch
    CACHE.mkdir(exist_ok=True)
    log = CACHE / "tiles"
    reserve.used = set(log.read_text().splitlines()) if log.exists() else set()
    reserve.used_original = set(pins["sha256"])
    for code, start in QUEUE.items():
        old = replay(code)
        elapsed = old[-1][1] if old else 0
        begun = time.monotonic() - elapsed
        data = s.read(s.ROOT / (code + ".results"))["rows"]
        assert [i for i, r in enumerate(data) if r["first_stop"] == "deferred_budget"] == list(
            range(start, len(data))
        )
        if start + len(old) == len(data):
            continue
        t, groups = town(code)
        geom = lru_cache(None)(t.usable)
        coverage = lru_cache(None)(lambda i: s.span(geom(i), 17))
        stops = Counter()
        with checkpoint(code).open("a") as f:
            for n in range(start + len(old), len(groups)):
                if n % 100 == 0:
                    s.guard()
                    print(code, n, len(reserve.used), stops, flush=True)
                    f.flush()
                if time.monotonic() - begun >= 14400:
                    break
                ids = groups[n]
                width = t.extent(ids)
                if (
                    width is not None
                    and width < 145
                    and all(not b or b["pixels"] and not b["missing"] for _, b in map(t.height, ids))
                ):
                    r = dict(first_stop="relief_prescreen", span_m=width)
                else:
                    poly = sh.union_all([geom(i) for i in ids])
                    tiles = set(s.keys(poly, 17))
                    if not reserve(tiles):
                        print("tile stop", code, n, len(tiles), flush=True)
                        break
                    if any(coverage(i)["missing"] for i in ids) or not any(
                        coverage(i)["pixels"] for i in ids
                    ):
                        r = dict(first_stop="provisional_dem")
                    else:
                        r = s.measure(t, ids, poly)
                    if r["first_stop"] == "provisional_dem":
                        r["tile_ids"] = [f"{z}/{x}/{y}" for z, x, y in sorted(tiles)]
                stops[r["first_stop"]] += 1
                print(json.dumps([n, time.monotonic() - begun, r], separators=(",", ":")), file=f)
        print(code, stops, flush=True)


def provisional(t, ids, geom):
    import numpy as np
    from scipy import ndimage

    poly = sh.union_all([geom(i) for i in ids])
    for zoom in (15, 14):
        keys = s.keys(poly, zoom)
        if any(not (s.ROOT / s.g.c.tile_name(k)).exists() for k in keys):
            continue
        s.acquire(keys)
        if s.span(poly, zoom)["missing"]:
            continue
        import math

        left, top, right, bottom = s.lidar.tile_bounds(poly, zoom)
        raw = np.block(
            [
                [s.surface((zoom, x, y))[2] for x in range(left, right + 1)]
                for y in range(top, bottom + 1)
            ]
        )
        size = 2 * math.pi * 6378137
        pixel = size / 2 ** (zoom + 8)
        src = s.lidar.from_origin(
            size * (left / 2**zoom - 0.5), size * (0.5 - top / 2**zoom), pixel, pixel
        )
        spans = []
        for x in range(4):
            for y in range(4):
                z, dst, mask = s.lidar.resample(poly, raw, src, 5, (x / 4, y / 4))
                angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, 5))))
                if not mask.any() or not np.isfinite(angle[mask]).all():
                    break
                if not x and not y:
                    relief = float(np.ptp(z[mask]))
                    if relief < 145:
                        return [zoom, relief, None, "relief"]
                labels, count = ndimage.label(mask & (angle >= 15) & (angle < 25))
                k = np.arange(1, count + 1)
                spans.append(
                    float((ndimage.maximum(z, labels, k) - ndimage.minimum(z, labels, k)).max())
                    if count
                    else 0.0
                )
            if len(spans) != 4 * (x + 1):
                break
        if len(spans) == 16:
            median = float(np.median(spans))
            if median < 145:
                return [zoom, relief, median, "return"]
            iy, ix = np.unravel_index(np.where(mask, z, np.inf).argmin(), z.shape)
            p = s.core.from_metres(sh.Point(dst * (ix + 0.5, iy + 0.5)), s.core.local_crs(poly))
            cm = s.snow(s.climate.mesh_code(p.y, p.x))["snow_g02_22_cm"]
            m = s.core.to_metres(p, 32654)
            tree = s.road_tree()
            return [zoom, relief, median, "no_dem", cm, m.distance(tree.geometries[tree.nearest(m)])]
    return [None, None, None, "incomplete"]


def upgrade():
    s.configure()
    s.guard()
    s.verify(s.read(s.SOURCES))
    for code in s.CODES:
        path = s.ROOT / (code + ".results")
        if not path.exists():
            continue
        indices = [i for i, r in enumerate(s.read(path)["rows"]) if r["first_stop"] == "provisional_dem"]
        if not indices:
            continue
        log = CACHE / (code + ".upgrade")
        done = {json.loads(line)[0] for line in log.open()} if log.exists() else set()
        if len(done) == len(indices):
            continue
        t, groups = town(code)
        geom = lru_cache(None)(t.usable)
        with log.open("a") as f:
            for j, i in enumerate(indices):
                if i in done:
                    continue
                if j % 100 == 0:
                    s.guard()
                    f.flush()
                    print(code, j, len(indices), flush=True)
                print(json.dumps([i, *provisional(t, groups[i], geom)]), file=f)


def buildings(footprint, fetch=False):
    import osmium
    import mapbox_vector_tile
    from shapely.ops import transform
    from pyproj import Transformer
    import math

    gsi = []
    for _, x, y in s.keys(footprint, 14):
        p = CACHE / f"building-{x}-{y}.pbf"
        if fetch and not p.exists():
            s.guard()
            response = s.requests.get(
                f"https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/14/{x}/{y}.pbf", timeout=30
            )
            if response.status_code != 200:
                print("GSI unavailable", response.status_code)
                gsi = None
                break
            p.write_bytes(response.content)
        if not p.exists():
            gsi = None
            break
        layers = mapbox_vector_tile.decode(p.read_bytes())
        if "BldA" not in layers:
            print("GSI missing building layer", list(layers))
            gsi = None
            break
        layer = layers["BldA"]
        width = 2 * math.pi * 6378137
        unit = width / 16384
        project = Transformer.from_crs(3857, 4326, always_xy=True)

        def point(i, j):
            return project.transform(
                (x + i / layer["extent"]) * unit - width / 2,
                width / 2 - (y + 1 - j / layer["extent"]) * unit,
            )

        for f in layer["features"]:
            geom = sh.make_valid(transform(point, sh.geometry.shape(f["geometry"])))
            if geom.intersects(footprint):
                gsi.append(geom)
    osm = []
    factory = osmium.geom.WKBFactory()
    stream = (
        osmium.FileProcessor(s.ROOT / "tohoku.pbf")
        .with_locations()
        .with_areas()
        .with_filter(osmium.filter.KeyFilter("building"))
    )
    for f in stream:
        if f.tags.get("building") == "no":
            continue
        if f.is_area():
            geom = sh.make_valid(sh.from_wkb(factory.create_multipolygon(f)))
        elif f.is_node():
            geom = sh.Point(f.location.lon, f.location.lat)
        else:
            continue
        if footprint.intersects(geom):
            osm.append(geom)
    return {"osm": osm, "gsi": gsi}


def lot_screen(poly, layers, resort_fraction):
    result = dict(
        resort_fraction=resort_fraction,
        assessed_value="unknown",
        resort_ownership="unknown",
        subdivision="unknown",
    )
    for name, geoms in layers.items():
        if geoms is None:
            result[name] = None
            continue
        hits = [
            b.intersection(poly)
            for b in geoms
            if b.intersects(poly) and (b.area == 0 or b.intersection(poly).area)
        ]
        result[name] = dict(count=len(hits), area_m2=s.core.to_metres(sh.union_all(hits), 32654).area)
    result["built_on"] = (
        any(result[n]["count"] for n in layers if result[n] != None)
        if any(v is not None for v in layers.values())
        else "unknown"
    )
    return result


def positive_groups(code):
    groups = s.read(s.ROOT / (code + ".growth"))["groups"]
    rows = s.read(s.ROOT / (code + ".results"))["rows"]
    if code in QUEUE:
        for i, _, r in replay(code):
            rows[i] = r
    return [(ids, r) for ids, r in zip(groups, rows) if r.get("tier")]


def survey(code="06322", fetch=False):
    t, _ = town(code)
    groups = positive_groups(code)
    indices = sorted({i for ids, _ in groups for i in ids})
    layers = buildings(sh.union_all(t.gs[indices]), fetch)
    return {
        str(i): dict(t.labels[i], **lot_screen(t.gs[i], layers, t.info[i]["resort"])) for i in indices
    }


def exposure(z, mask, ret, angle):
    """Follow D8 steepest descent within the site to a shortest path across the measured return."""
    import numpy as np
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    import snowrecon_tsukioka as ts

    a, b = ts.extrema(z, ret)
    ids = np.arange(z.size).reshape(z.shape)
    edges = []
    for axis in (0, 1):
        u, v = [np.take(ids, range(k, z.shape[axis] - 1 + k), axis=axis) for k in (0, 1)]
        ok = ret.flat[u] & ret.flat[v]
        edges.extend(zip(u[ok], v[ok]))
    # A single return pixel has no neighbours but is still a drainage seed.
    i, j = zip(*edges) if edges else ([], [])
    graph = csr_matrix((np.ones(len(i)), (i, j)), shape=(z.size, z.size))
    _, pred = dijkstra(graph, directed=False, indices=ids[a], return_predecessors=True)
    drains = np.zeros_like(mask)
    p = ids[b]
    while p != ids[a]:
        if p < 0:
            raise ValueError("return disconnected")
        drains.flat[p] = True
        p = pred[p]
    drains[a] = True
    y, x = np.nonzero(mask)
    best = np.zeros(len(y))
    dest = np.full(len(y), -1)
    padded = np.pad(z, 1, constant_values=np.nan)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == dy == 0:
                continue
            grade = (z[y, x] - padded[y + 1 + dy, x + 1 + dx]) / np.hypot(dx, dy)
            take = grade > best
            best[take] = grade[take]
            dest[take] = (y[take] + dy) * z.shape[1] + x[take] + dx
    for k in np.argsort(z[y, x]):
        if dest[k] >= 0 and dest[k] < z.size and drains.flat[dest[k]]:
            drains[y[k], x[k]] = True
    above = drains & (angle > 30)
    return int(above.sum()) * 9, s.g.c.terrain.steep_runs(z, above, 3)[0]


def option(t, ids, r, geom):
    import numpy as np

    base = [i for i in ids if t.info[i]["role"] == "base"]
    lower = sh.union_all([geom(i) for i in base])
    poly = sh.union_all([geom(i) for i in ids])
    s.acquire(s.keys(poly, 17))
    source = s.mosaic(s.lidar.tile_bounds(poly, 17))
    z, dst, mask = s.lidar.resample(poly, *source[:2], 3)
    _, masks = s.g.c.terrain.diagnose(z, mask, 3, "DEM1A")
    angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    steep = mask & (angle > 35)
    area, run = exposure(z, mask, masks["return"], angle)
    local = s.core.to_metres(lower, s.core.local_crs(poly))
    low = s.lidar.rasterize([local], out_shape=z.shape, transform=dst).astype(bool) & mask
    if not lower.covers(sh.Point(r["low"])):
        raise ValueError("low")
    return dict(
        key=s.ledger.fingerprint(t.code, [t.labels[i] for i in ids]),
        lots=ids,
        base=base,
        base_m2=local.area,
        base_slope_deg=float(np.median(angle[low])),
        low_on_base=True,
        steep_pct=100 * int(steep.sum()) / int(mask.sum()),
        run35_m=s.g.c.terrain.steep_runs(z, steep, 3)[0],
        above30_m2=area,
        above30_run_m=run,
        cat_avoids=r["cat_terrain_only"] is not None,
        **{
            k: r[k]
            for k in (
                "tier",
                "warning",
                "return_avoids",
                "relief_m",
                "return_m",
                "median_m",
                "p25_m",
                "road_m",
            )
        },
    )


def consolidate():
    s.configure()
    t, _ = town("06322")
    geom = lru_cache(None)(t.usable)
    opts = [option(t, ids, r, geom) for ids, r in positive_groups(t.code)]
    opts.sort(
        key=lambda r: (
            len(r["lots"]) > 3,
            len(r["base"]) > 3,
            r["base_slope_deg"],
            r["road_m"],
            -r["base_m2"],
            -r["relief_m"],
            -r["return_m"],
            -r["median_m"],
            -r["p25_m"],
            r["key"],
        )
    )
    lots = s.read(CACHE / "survey.json")
    selected = s.read(s.EDGE)["card"]["key"]
    assert any(r["key"] == selected for r in opts)
    assert set(lots) == {str(i) for r in opts for i in r["lots"]}
    return dict(
        id="HON-EDGE-01",
        selected=selected,
        options=opts,
        lots=lots,
        registry="hold",
        pref_forest="verify via registry",
    )


def crossref(towns):
    """Intersect actual lots, not just cell boxes, with each geodesic 2 km window."""
    closed = s.read(s.inputs.HONSHU_CLOSED)
    prior = {r["site"]: r for r in closed["rows"]}
    results = {}
    windows = {}
    for seed, w in zip(closed["seeds"], closed["windows"]):
        k = seed["id"]
        assert k == w["id"]
        row = prior.get(k, {})
        windows[k] = s.c.window(seed["point"])
        results[k] = dict(
            prior_stop=w["first_stop"] or row["first_stop"],
            prior_category=row.get("diagnosis", {}).get("category"),
            cells={},
            tested={},
            deferred={},
        )
    tree = sh.STRtree(list(windows.values()))
    ids = list(windows)
    for code, t in towns.items():
        for cell in t["cells"]:
            for j in tree.query(s.climate.mesh_cell(cell), predicate="intersects"):
                results[ids[j]]["cells"].setdefault(code, []).append(cell)
        if not t["assemblies"]:
            continue
        lots = {i: [] for _, group, _, _ in t["assemblies"] for i in group}
        with (s.ROOT / (code + ".lots")).open() as f:
            for i, line in enumerate(f):
                if i in lots:
                    lots[i] = tree.query(sh.from_wkb(json.loads(line)[1]), predicate="intersects")
        for n, (_, group, stop, _) in enumerate(t["assemblies"]):
            for j in {j for i in group for j in lots[i]}:
                field = "deferred" if stop == "deferred_budget" else "tested"
                results[ids[j]][field].setdefault(code, []).append(n)
    stages = "registry steep return return_bound snow_unverified_g02_22 snow_fail_g02_22 road relief low_outside_base provisional_dem no_dem disconnected_relief relief_prescreen".split()
    for k, r in results.items():
        tests = [
            (stages.index(towns[c]["assemblies"][i][2]), c, i)
            for c, ns in r["tested"].items()
            for i in ns
        ]
        if tests:
            stage, c, i = min(tests)
            r.update(verdict="tested", best=[c, i, stages[stage]])
        else:
            r["verdict"] = (
                "deferred_budget"
                if r["deferred"]
                else {
                    "a": "strip_near_lot",
                    "b": "arbitrary_sheet",
                    "c": "public_sheet_gap",
                    "d": "no_low_lot",
                }.get(r["prior_category"], r["prior_stop"])
            )
        for v in r["cells"].values():
            v.sort()
    return results


SOURCES = "scripts/snowrecon_honshu_sweep_resume_sources.json"


def excerpt(site):
    top = site["options"][:3]
    return dict(
        count=len(site["options"]),
        options=top,
        lots={str(i): site["lots"][str(i)] for opt in top for i in opt["lots"]},
    )


def pin():
    s.guard()
    s.configure()
    s.verify(s.read(s.SOURCES))
    site = consolidate()
    s.write(CACHE / "site.json", site)
    tiles = (CACHE / "tiles").read_text().splitlines()
    if len(set(tiles)) > LIMIT:
        raise ValueError("tile count")
    paths = [
        *CACHE.glob("*.jsonl"),
        *CACHE.glob("*.upgrade"),
        *CACHE.glob("*.pbf"),
        CACHE / "site.json",
        CACHE / "survey.json",
        CACHE / "tiles",
        CACHE / "recheck.json",
    ]
    for code in s.CODES:
        if (s.ROOT / (code + ".growth")).exists():
            paths.append(s.ROOT / (code + ".lots"))
    paths.extend(s.ROOT / n for n in tiles)
    prior = set(s.read(s.SOURCES)["sha256"])
    paths.extend(p for p in s.ROOT.glob("dem*.png") if p.name not in prior and "-17-" not in p.name)
    s.write(
        s.inputs.ROOT / SOURCES,
        dict(
            ckan=dict(utc="2026-12-30T15:52:45Z", status=503, requests=1),
            sha256={str(p.relative_to(s.ROOT)): s.sha(p) for p in paths},
            card=excerpt(site),
        ),
    )


def verify():
    manifest = s.read(SOURCES)
    for name, expected in manifest["sha256"].items():
        if s.sha(s.ROOT / name) != expected:
            raise ValueError("resume pin: " + name)
    return manifest


def enrich(data):
    manifest = verify()
    site = s.read(CACHE / "site.json")
    if excerpt(site) != manifest["card"]:
        raise ValueError("card")
    data["site"] = site
    data["crossref"] = crossref(data["towns"])
    used = set((CACHE / "tiles").read_text().splitlines())
    resume = data["resume"] = dict(ckan=manifest["ckan"], tiles=len(used), towns={})
    for code, start in QUEUE.items():
        rows = replay(code)
        t = data["towns"][code]
        end = start + len(rows)
        total = len(t["assemblies"])
        resume["towns"][code] = dict(
            before=total - start,
            after=total - end,
            start=start,
            next_index=end if end < total else None,
            seconds=rows[-1][1] if rows else 0,
            stops=Counter(r["first_stop"] for _, _, r in rows),
        )
        if end < total:
            stop = t["budget_stop"]
            stop["used"] = len(used)
            stop["reason"] = "time" if rows and rows[-1][1] >= 14390 else "tiles"
            if stop["reason"] == "tiles":
                tm, groups = town(code)
                poly = sh.union_all([tm.usable(i) for i in groups[end]])
                names = {s.g.c.tile_name(k) for k in s.keys(poly, 17)}
                stop["additional"] = len(names - used - set(s.read(s.SOURCES)["sha256"]))
                if len(used) + stop["additional"] <= LIMIT:
                    raise ValueError("premature tile stop")
                resume["towns"][code]["dem5a"] = s.span(poly, 15)
    snow = {}
    dem = {}
    for code in s.CODES:
        path = s.ROOT / (code + ".results")
        if not path.exists():
            continue
        rows = s.read(path)["rows"]
        log = CACHE / (code + ".upgrade")
        expected = [i for i, r in enumerate(rows) if r["first_stop"] == "provisional_dem"]
        if expected:
            dem[code] = [json.loads(line) for line in log.open()]
            if [x[0] for x in dem[code]] != expected:
                raise ValueError("upgrade incomplete " + code)
        for i, r in enumerate(rows):
            if r["first_stop"] == "snow_unverified_g02_22":
                cell = s.climate.mesh_code(*r["low"][::-1])
                snow.setdefault(code, []).append([i, cell])
    cells = {k for rows in snow.values() for i, k in rows}
    values = s.depths(cells, "G02-22")
    fit = s.FITS[0]["floor_v2"]
    for rows in snow.values():
        for row in rows:
            cm = values[row[1]]
            row.extend([cm, s.climate.verdict(cm, fit["threshold"], fit["se"])])
    queue = sorted(
        (
            [c, i, cm, road]
            for c, rows in dem.items()
            for i, z, h, m, reason, *extra in rows
            if reason == "no_dem"
            for cm, road in [extra]
        ),
        key=lambda r: (-(r[2] or 0), r[3], r[0], r[1]),
    )
    rechecks = s.read(CACHE / "recheck.json")
    if [r[:2] for r in queue] != [r[:2] for r in rechecks]:
        raise ValueError("recheck order")
    data["upgrade"] = dict(dem=dem, snow=snow, queue=queue, rechecks=rechecks)
    return data


def validate(data):
    check = s.reconcile
    site = data["site"]
    check(set(site) == {"id", "selected", "options", "lots", "registry", "pref_forest"})
    check(site["registry"] == "hold" and site["pref_forest"] == "verify via registry")
    check(site["id"] == "HON-EDGE-01" and excerpt(site) == s.read(s.EDGE)["card"]["site"])
    check(
        {o["key"] for o in site["options"]}
        == {r["key"] for r in data["rows"] if r["selected"] == site["selected"]}
    )
    check(len(site["options"]) >= 272 and len(data["crossref"]) == 158)
    for lot in site["lots"].values():
        check(
            set(lot)
            == {
                "所在",
                "地番",
                "resort_fraction",
                "assessed_value",
                "resort_ownership",
                "subdivision",
                "osm",
                "gsi",
                "built_on",
            }
        )
        check(lot["assessed_value"] == lot["resort_ownership"] == lot["subdivision"] == "unknown")
        check(not lot["resort_fraction"] and not lot["built_on"])
    check(len({x["key"] for x in site["options"]}) == len(site["options"]))
    check(site["selected"] == s.read(s.EDGE)["card"]["key"])
    check({r["site"] for r in data["rows"] if r["site"]} == {site["id"]})
    for o in site["options"]:
        check(
            set(o)
            == {
                "key",
                "base",
                "lots",
                "base_m2",
                "base_slope_deg",
                "low_on_base",
                "steep_pct",
                "run35_m",
                "above30_m2",
                "above30_run_m",
                "cat_avoids",
                "tier",
                "warning",
                "return_avoids",
                "relief_m",
                "return_m",
                "median_m",
                "p25_m",
                "road_m",
            }
        )
        check(
            o["low_on_base"]
            and 0 <= o["steep_pct"] <= 100
            and o["run35_m"] >= 0
            and o["above30_m2"] >= 0
            and o["above30_run_m"] >= 0
        )
    check(set(data["crossref"]) == {w["id"] for w in s.read(s.inputs.HONSHU_CLOSED)["windows"]})
    for w in data["crossref"].values():
        check(bool(w["verdict"]) and (w["verdict"] == "tested") == bool(w["tested"]))
    res = data["resume"]
    check(res["tiles"] <= LIMIT and set(res["towns"]) == set(QUEUE))
    check(sum(r["before"] for r in res["towns"].values()) == 76190)
    for code, r in res["towns"].items():
        t = data["towns"][code]
        check(r["after"] == t["funnel"]["stops"].get("deferred_budget", 0))
        check(r["before"] == r["after"] + sum(r["stops"].values()))
        check(
            r["start"] == QUEUE[code]
            and (r["next_index"] or len(t["assemblies"])) == QUEUE[code] + sum(r["stops"].values())
        )
    up = data["upgrade"]
    check(sum(map(len, up["dem"].values())) == 24582 and sum(map(len, up["snow"].values())) == 6886)
    check([item[:2] for item in up["queue"]] == [item[:2] for item in up["rechecks"]])
    for code, i, missing, tiles in up["rechecks"]:
        a = data["towns"][code]["assemblies"][i]
        check(missing > 0 and missing == sum(tiles.values()))
        check(set(tiles) <= set(data["towns"][code]["tile_sets"][a[3][10]]))
    check(
        {(code, i) for code, i, *_ in up["queue"]}
        == {(code, row[0]) for code, rows in up["dem"].items() for row in rows if row[4] == "no_dem"}
    )
    for code, rows in up["snow"].items():
        for i, k, cm, status in rows:
            check(status in ("marginal", "pass", "fail") and isinstance(cm, (float, int)))
            check(data["towns"][code]["assemblies"][i][3][1] == k)
    for code, rows in up["dem"].items():
        for i, z, h, m, reason, *extra in rows:
            a = data["towns"][code]["assemblies"][i]
            check(a[2] == "provisional_dem" and reason in ("incomplete", "return", "relief", "no_dem"))
            if reason == "no_dem":
                check(h >= 145 and m >= 145 and bool(data["towns"][code]["tile_sets"][a[3][10]]))


def backfill(fetch=False):
    """Complete the lower-resolution halo when a town cache stops at a tile edge."""
    s.configure()
    s.FETCH = fetch
    for log in sorted(CACHE.glob("*.upgrade")):
        rows = [json.loads(line) for line in log.open()]
        if not any(r[4] == "incomplete" for r in rows):
            continue
        t, groups = town(log.stem)
        geom = lru_cache(None)(t.usable)
        for n, row in enumerate(rows):
            if row[4] != "incomplete":
                continue
            i = row[0]
            poly = sh.union_all([geom(j) for j in groups[i]])
            for z in (15, 14):
                s.acquire(s.keys(poly, z))
            rows[n] = [i, *provisional(t, groups[i], geom)]
        s.guard()
        tmp = log.with_suffix(".part")
        tmp.write_text("".join(json.dumps(row) + "\n" for row in rows))
        tmp.replace(log)


def missing_tiles(poly):
    import numpy as np

    result = Counter()
    sh.prepare(poly)
    for key in s.keys(poly, 17):
        x, y, z = s.surface(key)
        iy, ix = np.where(~np.isfinite(z))
        n = int(sh.contains_xy(poly, x[ix], y[iy]).sum())
        if n:
            result["/".join(map(str, key))] = n
    return result


def recheck():
    """Recheck the full-resolution source in ranked order. A pinned 404 is missing, never zero elevation."""
    s.configure()
    work = []
    for log in CACHE.glob("*.upgrade"):
        for line in log.open():
            i, z, h, m, stop, *extra = json.loads(line)
            if stop == "no_dem":
                cm, road = extra
                work.append((-(cm or 0), road, log.stem, i))
    results = []
    t = None
    for _, _, code, i in sorted(work):
        if t is None or t.code != code:
            t, groups = town(code)
            geom = lru_cache(None)(t.usable)
            coverage = lru_cache(None)(lambda j: s.span(geom(j), 17))
            missing = lru_cache(None)(lambda j: missing_tiles(geom(j)))
        ids = groups[i]
        poly = sh.union_all([geom(j) for j in ids])
        keys = s.keys(poly, 17)
        s.acquire(keys)
        gaps = sum(coverage(j)["missing"] for j in ids)
        if not gaps and any(coverage(j)["pixels"] for j in ids):
            result = s.measure(t, ids, poly)
            if result["first_stop"] != "provisional_dem":
                raise ValueError(("new DEM1A coverage: re-run gates", code, i))
        by_tile = sum((missing(j) for j in ids), Counter())
        if sum(by_tile.values()) != gaps:
            raise ValueError("missing pixel counts")
        results.append([code, i, gaps, by_tile])
    s.guard()
    s.write(CACHE / "recheck.json", results)
