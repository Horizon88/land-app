"""Whole-lot Honshu reconnaissance. Only numbered, public-coordinate MOJ lots."""

import hashlib
import json
import os
import sys
import subprocess
from collections import Counter
from functools import lru_cache
import numpy as np
from snowrecon_forest import load_kind
from snowrecon_batch import climate, core
import snowrecon_lidar as lidar
from pathlib import Path

import shapely as sh
import snowrecon_batch as batch
from snowrecon_inputs import HONSHU_PAIRS, stamped

CACHE = Path(os.environ.get("SNOWRECON_MOJ_CACHE", "/tmp/honshu-pairs"))
SOURCES = batch.read("scripts/snowrecon_honshu_swarm_b_sources.json")
MANIFEST = {
    Path(r["url"]).name[:5]: r for r in batch.read("scripts/snowrecon_moj2026.json") + SOURCES["extra"]
}


def extract(code):
    r = MANIFEST[code]
    raw = (CACHE / Path(r["url"]).name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != r["sha256"]:
        raise ValueError(code)
    lots = batch.whole_lots(batch.scan.parcels.archive_polygons(raw, labels=True))
    with (CACHE / (code + ".jsonl")).open("w") as out:
        for g, p in lots:
            print(json.dumps([p, g.wkb_hex]), file=out)


TOWNS = dict(
    zip(
        "02204 02210 03201 03214 03216 03301 03302 03483 05210 05213 05215 06212 06322 06362 06367 06401 15217 15461 15581 20561 20562 20563".split(),
        "黒石市 平川市 盛岡市 八幡平市 滝沢市 雫石町 葛巻町 岩泉町 由利本荘市 北秋田市 仙北市 尾花沢市 西川町 最上町 戸沢村 小国町 妙高市 湯沢町 関川村 山ノ内町 木島平村 野沢温泉村".split(),
    )
)
FIT = batch.read("data/snowrecon_snowline.json")["regions"]["Tohoku"]["floor_v2"]


@lru_cache(1)
def roads(region):
    return batch.scan.road_index(pbf=str(CACHE / (region + ".pbf")))


def snow(points):
    cells = [climate.mesh_code(p.y, p.x) for p in points]
    hashes = climate.mesh()["sha256"]
    depth = climate.load_mesh({c for c in cells if c[:4] in hashes}, hashes)
    return [depth.get(c) for c in cells]


def pool(code, index, counts):
    labels, lots = [], []
    with (CACHE / (code + ".jsonl")).open() as f:
        for line in f:
            p, wkb = json.loads(line)
            labels.append(p)
            lots.append(wkb)
    counts["numbered"] = len(lots)
    if not lots:
        return []
    gs = sh.from_wkb(lots)
    crs = core.local_crs(gs[0])
    metric = core.to_metres(gs, crs)
    area = sh.area(metric)
    ids = np.flatnonzero((area >= 20000) & (area <= 800000) & (sh.get_type_id(gs) == 3))
    counts["size"] = len(ids)
    depths = snow(sh.point_on_surface(gs[ids]))
    counts["unmeasured_mesh"] = depths.count(None)
    ids = ids[np.array([(d or 0) >= FIT["threshold"] for d in depths], dtype=bool)]
    counts["snow_sample"] = len(ids)
    if not len(ids):
        return []
    nearby = index.geometries.take(index.query(sh.box(*sh.total_bounds(gs[ids])).buffer(0.02)))
    if not len(nearby):
        return []
    local = sh.STRtree(core.to_metres(nearby, crs))
    d = sh.distance(metric[ids], local.geometries.take(local.nearest(metric[ids])))
    pairs = []
    for a, b in sh.STRtree(gs[ids]).query(gs[ids], predicate="touches").T:
        i, j = ids[a], ids[b]
        if i >= j or min(d[a], d[b]) > 500 or area[i] + area[j] < 150000:
            continue
        edge = metric[i].intersection(metric[j]).length
        if edge < batch.MIN_SHARED_M:
            continue
        union = gs[i].union(gs[j])
        if union.geom_type != "Polygon" or max(np.ptp(np.array(union.bounds).reshape(2, 2), axis=0)) > 0.022:
            continue
        pairs.append((min(d[a], d[b]), -area[i] - area[j], i, j, edge))
    counts["pairs"] = len(pairs)
    return [(float(edge), [(labels[k], gs[k]) for k in (i, j)]) for _, _, i, j, edge in sorted(pairs)[:80]]


def hits(g, tree):
    return any(g.intersection(tree.geometries[i]).area > 0 for i in tree.query(g))


def classify(code, pairs, counts):
    if not pairs:
        return []
    mask = sh.box(*sh.total_bounds([g for _, pair in pairs for _, g in pair])).buffer(0.001)
    pref = code[:2]
    forest = CACHE / f"A13-15_{pref}_GML.zip"
    national, protection = [
        sh.STRtree(load_kind(forest, k, mask, simplify=False, windowed=True)) for k in ("kokuyu", "hoan")
    ]
    farm = sh.STRtree([g for g, _ in batch.permits.features(CACHE / f"A12-15_{pref}_GML.zip", mask)])
    selected = []
    used = set()
    for edge, pair in pairs:
        if any(hits(g, national) for _, g in pair):
            counts["national"] += 1
            continue
        if any(hits(g, farm) for _, g in pair):
            counts["farm"] += 1
            continue
        flags = [hits(g, protection) for _, g in pair]
        if all(flags):
            counts["no_base"] += 1
            continue
        lane = "ski-through" if any(flags) else "strict"
        counts[lane] += 1
        if counts[lane + "_sample"] >= 4 or any(g in used for _, g in pair):
            continue
        if flags[0]:
            pair = pair[::-1]
        used.update(g for _, g in pair)
        counts[lane + "_sample"] += 1
        selected.append((lane, edge, pair))
    return selected


def select(code):
    index = roads("chubu" if code[:2] in ("15", "20") else "tohoku")
    counts = Counter()
    pairs = pool(code, index, counts)
    print(code, counts, flush=True)
    picked = classify(code, pairs, counts)
    print(code, counts, flush=True)
    (CACHE / (code + ".pairs")).write_text(json.dumps([counts, picked], default=lambda g: g.wkb_hex))


def measure(code, lane, edge, pair):
    from concurrent.futures import ThreadPoolExecutor
    from scipy.ndimage import map_coordinates
    import snowrecon_tbar as tbar

    lots = [sh.from_wkb(w) for _, w in pair]
    g = sh.union_all(lots)
    crs = core.local_crs(g)
    result = dict(
        code=code,
        lane=lane,
        shared_m=round(edge, 1),
        parcels=[dict(p, geometry=sh.geometry.mapping(lot)) for (p, _), lot in zip(pair, lots)],
        first="DEM gap",
        registry="hold",
    )
    l, t, r, b = lidar.tile_bounds(g, 15)
    with ThreadPoolExecutor(6) as executor:
        list(
            executor.map(
                lambda xy: lidar.load(*xy, 15, "dem5a_png") is not None,
                [(x, y) for x in range(l, r + 1) for y in range(t, b + 1)],
            )
        )
    raw, src, ratio, relief, digest = lidar.surface(g, "dem5a_png")
    result.update(coverage5=ratio, sha5=digest)
    step = 5
    if ratio < 1 or relief >= 145:
        lidar.prefetch(g)
        fine, transform, coverage, span, sha = lidar.surface(g)
        result.update(coverage1=coverage, sha1=sha, span1_m=span)
        if coverage == 1:
            raw, src, step = fine, transform, 3
    if step == 5 and ratio < 1:
        return result
    grid, dst, inside = lidar.resample(g, raw, src, step)
    terrain, _ = batch.terrain.diagnose(grid, inside, step, "DEM1A" if step == 3 else "DEM5A")
    if not terrain:
        return result
    result.update(terrain)
    y, x = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)
    point = core.from_metres(sh.Point(dst * (x + 0.5, y + 0.5)), crs)
    if not g.contains(point):
        return result
    if lane == "strict" and len(lots) > 1 and lots[1].contains(point):
        result["parcels"].reverse()
    base = lots[0].contains(point) or lane == "strict"
    index = roads("chubu" if code[:2] in ("15", "20") else "tohoku")
    distance, road = batch.access(point.coords[0], index)
    (depth,) = snow([point])
    floor = climate.verdict(depth, FIT["threshold"], FIT["se"])
    result.update(
        low=list(point.coords[0]),
        base_m=round(float(grid[y, x]), 1),
        low_on_base=base,
        road_m=round(distance, 1) if road else None,
        depth_cm=depth,
        floor=floor,
    )
    gates = [
        ("low outside base", base),
        ("relief", np.ptp(grid[inside]) >= 150),
        ("steep", not terrain["steep_sustained"]),
        ("return", terrain["return_15_25_m"] >= 150),
        ("snow", floor == "pass"),
        ("road", distance <= 1000),
    ]
    result["first"] = next((k for k, v in gates if not v), "registry hold")
    if base and terrain["relief_m"] >= 150:
        usable = g if lane == "strict" else lots[0]
        local = core.to_metres(usable, crs)

        def height(xy):
            pixels = (xy - [dst.c, dst.f]) / [step, -step] - 0.5
            return map_coordinates(grid, np.moveaxis(pixels[..., ::-1], -1, 0), order=1, cval=np.nan)

        result["tbar"] = tbar.search(local, height) is not None
        xx, yy = np.meshgrid(
            dst.c + (np.arange(grid.shape[1]) + 0.5) * step, dst.f - (np.arange(grid.shape[0]) + 0.5) * step
        )
        allowed = sh.contains_xy(local, xx, yy)
        end = np.unravel_index(np.where(allowed, grid, -np.inf).argmax(), grid.shape)
        for name, limit in [("cat", 25), ("tracked", 15)]:
            route = batch.routes.measure(
                np.where(allowed, grid, np.nan), (y, x), end, step, limit, lambda *_: None
            )
            result[name] = {k: v for k, v in route.items() if k != "path"} if route else None
    return result


def measure_town(code):
    counts, pairs = json.loads((CACHE / (code + ".pairs")).read_text())
    results = [measure(code, *p) for p in pairs]
    print(code, [r["first"] for r in results], flush=True)
    (CACHE / (code + ".results")).write_text(json.dumps([counts, results], allow_nan=False))


def hachimantai_seed(row):
    return (
        row["code"] == "03214"
        and row["lane"] == "strict"
        and sorted((p["所在"], p["地番"]) for p in row["parcels"]) == [("古屋敷", "99-7"), ("古屋敷", "99-8")]
    )


def extensions():
    """Test every >=2 ha direct addition to the Hachimantai 99-7/99-8 pair."""
    code = "03214"
    _, rows = json.loads((CACHE / "03214.results").read_text())
    (seed,) = [r for r in rows if hachimantai_seed(r)]
    g = sh.union_all([sh.geometry.shape(p["geometry"]) for p in seed["parcels"]])
    crs = core.local_crs(g)
    labels, wkbs = zip(*(json.loads(line) for line in (CACHE / "03214.jsonl").read_text().splitlines()))
    gs = sh.from_wkb(wkbs)
    candidates = []
    for i in np.flatnonzero(sh.touches(gs, g)):
        h = gs[i]
        edge = core.to_metres(h.intersection(g), crs).length
        if (
            h.geom_type == "Polygon"
            and core.to_metres(h, crs).area >= 20000
            and edge >= batch.MIN_SHARED_M
            and g.union(h).geom_type == "Polygon"
        ):
            candidates.append((edge, [({}, g), (labels[i], h)]))
    results = []
    for edge, pair in candidates:
        counts = Counter()
        kept = classify(code, [(edge, pair)], counts)
        if kept:
            lane, _, _ = kept[0]
            row = measure(code, lane, edge, [(p, h.wkb_hex) for p, h in pair])
            (addition,) = [p for p in row["parcels"] if "地番" in p]
            row["parcels"] = [*seed["parcels"], addition]
        else:
            row = dict(**pair[1][0], first=next(iter(counts)))
        results.append(row)
    (CACHE / "extensions.json").write_text(json.dumps(results, allow_nan=False))


def audit(row):
    """Bound ownership uncertainty and repeat strong terrain results on 16 grids."""
    lots = [sh.geometry.shape(p["geometry"]) for p in row["parcels"]]
    g = sh.union_all(lots)
    crs = core.local_crs(g)
    forest = CACHE / ("A13-15_" + row["code"][:2] + "_GML.zip")
    for k in ("private_plan", "hoan", "kokuyu"):
        cover = sh.union_all(load_kind(forest, k, g.envelope.buffer(0.001), simplify=False, windowed=True))
        for p, h in zip(row["parcels"], lots):
            area = core.to_metres(h, crs).area
            p["ha"] = round(area / 10000, 3)
            p[k + "_pct"] = round(100 * core.to_metres(h.intersection(cover), crs).area / area, 5)
    if row["code"][:2] == "02":
        zones = []
        for k in ("A10", "A11", "A15"):
            for props, h in batch.land.features(CACHE / f"{k}-15_02_GML.zip", g.bounds):
                kind = (
                    {"1": "wildlife", "2": "wildlife_special"}.get(props["A15_004"])
                    if k == "A15"
                    else batch.land.LAYERS[props["LAYER_NO"]]
                )
                if kind:
                    zones.append((kind, "", h if h.is_valid else h.buffer(0)))
        row["park_conservation_wildlife_pct"] = batch.land.measure(
            g, zones, area=lambda part: core.to_metres(part, crs).area
        )["zones"]
    if row.get("coverage1") == 1:
        source = lidar.surface(g)
        for key, geom in [("pair", g), ("base", lots[0])]:
            if key == "base" and row["lane"] == "strict":
                continue
            stats = lidar.msr(geom, source=source)
            if stats:
                row[key + "_msr"] = {
                    k: {v: round(s[v], 2) for v in ("median", "p25", "max")} for k, s in stats.items()
                }
    return row


def fetch():
    CACHE.mkdir(exist_ok=True, parents=True)
    files = {Path(r["url"]).name: (r["url"], r["sha256"]) for c, r in MANIFEST.items() if c in TOWNS}
    for name, digest in SOURCES["sha256"].items():
        if name.endswith(".pbf"):
            url = f"https://download.geofabrik.de/asia/japan/{name[:-4]}-261226.osm.pbf"
        else:
            url = f"https://nlftp.mlit.go.jp/ksj/gml/data/{name[:3]}/{name[:6]}/{name}"
        files[name] = url, digest
    for name, (url, digest) in files.items():
        path = CACHE / name
        if not path.exists():
            subprocess.run(["curl", "-fsSL", "--retry", "2", url, "-o", str(path)], check=True)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)


def publish():
    towns, rows = {}, []
    for c, name in TOWNS.items():
        counts, results = json.loads((CACHE / (c + ".results")).read_text())
        towns[c] = dict(name=name, **counts)
        for row in results:
            if row["first"] == "registry hold" or hachimantai_seed(row):
                audit(row)
                if row["lane"] == "ski-through":
                    base = row["parcels"][0]
                    single = measure(c, "strict", 0, [(base, sh.geometry.shape(base["geometry"]).wkb_hex)])
                    row["base_only"] = {
                        k: v for k, v in single.items() if k not in ("shared_m", "parcels", "lane", "code")
                    }
            rows.append(row)
    rows.sort(
        key=lambda r: (r["first"] != "registry hold", not r.get("low_on_base"), -r.get("return_15_25_m", 0))
    )
    output = dict(towns=towns, rows=rows, extensions=json.loads((CACHE / "extensions.json").read_text()))
    output = stamped(HONSHU_PAIRS, output)
    dest = batch.ROOT / HONSHU_PAIRS
    dest.write_text(json.dumps(output, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    os.environ.setdefault("SNOWRECON_DEM_CACHE", str(CACHE / "dem"))
    if sys.argv[1:] == ["publish"]:
        publish()
    elif not sys.argv[1:]:
        fetch()
        for code in TOWNS:
            extract(code)
            select(code)
            measure_town(code)
        extensions()
        publish()
    else:
        raise SystemExit("Use no arguments for full scan or publish to rebuild from local results.")
