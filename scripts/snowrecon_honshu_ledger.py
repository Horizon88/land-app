"""Honshu reconnaissance. External caches only, no HB publication or ID allocation."""

from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import os
from pathlib import Path

import shapely as sh

import snowrecon_honshu_swarm_a as a
import snowrecon_honshu_swarm_b as b
import snowrecon_inputs as inputs
import snowrecon_lidar as lidar
from snowrecon_batch import climate, core

CACHE = Path(os.environ.get("SNOWRECON_LEDGER_CACHE", "/tmp/honshu-ledger"))
FIT = b.batch.read("data/snowrecon_snowline.json")["regions"]["Tohoku"]
STRICT, THROUGH = "strict", "base+ski-through"
LIMIT = 3000
RETURN_MIN = inputs.RETURN_MIN
HONSHU_P25_MIN = 140  # Honshu uses a stricter floor than the shared 135 m.
DISCRETION_MARGIN_M = a.read(inputs.HONSHU_GATES)["discretion_margin_m"]


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def save(name, data):
    path = CACHE / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encode(data))
    tmp.replace(path)


def load(name):
    return a.read(CACHE / name)


def identity(code, p):
    return code, p["所在"], p["地番"]


def fingerprint(code, parcels):
    return hashlib.sha256(encode(sorted(identity(code, p) for p in parcels)).encode()).hexdigest()


def region(code):
    return "chubu" if code[:2] in ("15", "20") else "tohoku"


def layers(code, mask):
    pref = code[:2]
    forest = b.CACHE / f"A13-15_{pref}_GML.zip"
    farm = b.CACHE / f"A12-15_{pref}_GML.zip"
    for path in (forest, farm):
        if hashlib.sha256(path.read_bytes()).hexdigest() != b.SOURCES["sha256"][path.name]:
            raise ValueError(path.name)
    trees = {
        k: sh.STRtree(b.load_kind(forest, k, mask, simplify=False, windowed=True)) for k in ("kokuyu", "hoan")
    }
    trees["farm"] = sh.STRtree([g for g, _ in b.batch.permits.features(farm, mask)])
    return trees


def parcel(p, g, through=False):
    return {
        "所在": p["所在"],
        "地番": p["地番"],
        "geometry": sh.geometry.mapping(g),
        "area_m2": round(core.to_metres(g, core.local_crs(g)).area, 2),
        "through": through,
    }


def geometry(p):
    return sh.geometry.shape(p["geometry"])


def union(lots):
    return sh.union_all([geometry(p) for p in lots])


def recover(code, town):
    """Recreate B's ordered overlay pool without its four-pair sampling cap."""
    if not town.get("strict", 0) + town.get("ski-through", 0):
        return []
    pairs = b.pool(code, b.roads(region(code)), Counter())
    mask = sh.box(*sh.total_bounds([g for _, pair in pairs for _, g in pair])).buffer(0.001)
    trees = layers(code, mask)
    out = []
    for _, pair in pairs:
        flags = [a.classify(g, trees) for _, g in pair]
        if any(f["kokuyu"] or f["farm"] for f in flags) or all(f["hoan"] for f in flags):
            continue
        lots = [parcel(p, g, f["hoan"]) for (p, g), f in zip(pair, flags)]
        out.append(sorted(lots, key=lambda p: p["through"]))
    for k, v in (("strict", False), ("ski-through", True)):
        if sum(pair[1]["through"] == v for pair in out) != town.get(k, 0):
            raise ValueError((code, k, len(out)))
    return out


def check_sources():
    # The extraction stages of A and B have already checked the MOJ archives.
    # Bind this cache to the exact public inputs and refuse to relabel stale metrics.
    deps = [
        d
        for d in inputs.dependencies(inputs.HONSHU_LEDGER)
        if d not in (inputs.KOKUYU_2025, inputs.HONSHU_PACKET, inputs.IWATE_P2, inputs.HONSHU_GATES, inputs.HONSHU_CORRIDORS_B)
    ]
    deps.extend(inputs.dependencies(inputs.IWATE_P2))
    expected = inputs.stamp(deps, product=inputs.HONSHU_LEDGER)
    if (CACHE / "sources.json").exists():
        if load("sources.json") != expected:
            raise ValueError("Honshu inputs changed. Start a new external cache.")
    else:
        save("sources.json", expected)


NEW_TOWNS = dict(
    zip(
        "03366 03303 03213 02343 02202 02201 02206 02321 02323 05207 05464 05327".split(),
        "西和賀町 岩手町 二戸市 西目屋村 弘前市 青森市 十和田市 鰺ヶ沢町 深浦町 湯沢市 東成瀬村 上小阿仁村".split(),
    )
)
PINS = "scripts/snowrecon_iwate_p2_sources.json"


def supplemental(source):
    return {k[7:11]: pin["sha256"] for k, pin in a.read(PINS).items() if k.startswith(source + "_")}


def extend_pool():
    """Replay r1's pair generation and apply land-use checks before measurement."""
    sources = a.read(PINS)
    for code in NEW_TOWNS:
        (name,) = [k for k in sources if k.startswith(code + "-")]
        pin = sources[name]
        path = b.CACHE / name
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != pin["sha256"]:
            save(code + ".pool", [])
            save(code + ".funnel", dict(source_unavailable=1))
            continue
        b.MANIFEST[code] = pin
        if not (b.CACHE / (code + ".jsonl")).exists():
            b.extract(code)
        if (CACHE / (code + ".funnel")).exists():
            continue
        counts = Counter()
        pairs = b.pool(code, b.roads("tohoku"), counts)
        counts["screened"] = len(pairs)
        selected = []
        if pairs:
            mask = sh.box(*sh.total_bounds([g for _, pair in pairs for _, g in pair])).buffer(0.001)
            trees = layers(code, mask)
            zones = land_layers(code[:2], mask)
            for _, pair in pairs:
                flags = [a.classify(g, trees) for _, g in pair]
                if any(f["kokuyu"] or f["farm"] for f in flags) or all(f["hoan"] for f in flags):
                    counts["forest_or_farm"] += 1
                    continue
                if zones is None or any(b.batch.status(g, zones) not in ("none", "notice") for _, g in pair):
                    counts["land"] += 1
                    continue
                lots = [parcel(p, g, f["hoan"]) for (p, g), f in zip(pair, flags)]
                selected.append(sorted(lots, key=lambda p: p["through"]))
        counts["assemblies"] = len(selected)
        save(code + ".pool", selected)
        save(code + ".funnel", counts)
        print(code, counts, flush=True)


def recover_pool():
    towns = inputs.cached_payload(inputs.HONSHU_PAIRS)["towns"]
    for code in sorted(towns):
        if code not in b.MANIFEST:
            raise ValueError("Missing MOJ source " + code)
        if not (b.CACHE / (code + ".jsonl")).exists():
            b.extract(code)
        name = code + ".pool"
        if not (CACHE / name).exists():
            rows = recover(code, towns[code])
            save(name, rows)
            print(code, len(rows), flush=True)


def lane(lots):
    return THROUGH if any(p["through"] for p in lots) else STRICT


def tiles(g, z):
    x, y, right, bottom = lidar.tile_bounds(g, z)
    return {f"{z}/{i}/{j}" for i in range(x, right + 1) for j in range(y, bottom + 1)}


def reserve(g, *, extension=False):
    path = CACHE / "tiles.json"
    known = set(load(path.name)) if path.exists() else set()
    requested = known | tiles(g, 17)
    if len(requested) > LIMIT and not extension:
        return False
    if requested != known:
        save(path.name, sorted(requested))
    return True


def measure_lots(code, lots, *, extension=False):
    """Collapse the connected base for B's low point and lift/vehicle diagnostics."""
    key = fingerprint(code, lots)
    filename = key + ".measurement"
    if (CACHE / filename).exists():
        return load(filename)
    g = union(lots)
    if not reserve(g, extension=extension):
        return {"first": "tile_budget"}
    base = union([p for p in lots if not p["through"]])
    parts = [base]
    if lane(lots) == THROUGH:
        parts.append(union([p for p in lots if p["through"]]))
    mode = "strict" if len(parts) == 1 else "ski-through"
    result = b.measure(code, mode, 0, [({}, h.wkb_hex) for h in parts])
    result.pop("parcels")
    save(filename, result)
    return result


def measure(towns=False):
    recover_pool()
    hypotheses = []
    if towns:
        extend_pool()
    for code in sorted(b.TOWNS) + (list(NEW_TOWNS) if towns else []):
        for lots in load(code + ".pool"):
            key = fingerprint(code, lots)
            m = measure_lots(code, lots)
            print(code, key[:10], m["first"], m.get("relief_m"), m.get("return_15_25_m"), flush=True)
            hypotheses.append([code, lots, key])
    save("hypotheses.json", hypotheses)


def record(code, lots, origin, site=None):
    parcels = sorted(lots, key=lambda p: (p["through"], p["所在"], p["地番"]))
    return dict(
        key=fingerprint(code, parcels),
        code=code,
        parcels=parcels,
        origin=origin,
        lane=lane(parcels),
        site=site,
        registry={"status": "hold"},
    )


def closed_holds():
    """Keep unassembled survey requests separate from ranked parcel hypotheses."""
    return inputs.cached_payload(inputs.HONSHU_CLOSED)["rows"]


def ingest():
    sources = inputs.cached_payload(inputs.HONSHU_RESORTS)["sites"]
    known = set(b.MANIFEST) | {
        Path(r["url"]).name[:5] for r in a.read("scripts/snowrecon_honshu_swarm_a_sources.json")
    }
    if any(site["code"] not in known for site in sources):
        raise ValueError("Unknown A archive")
    pairs = inputs.cached_payload(inputs.HONSHU_PAIRS)["rows"]
    by_key = {}
    overlap = []
    for site in sources:
        for group in site["groups"]:
            lots = []
            for mode, indices in (("base", group["base"]), ("combined", group["through"])):
                if not indices:
                    continue
                for i in indices:
                    p = site["lots"][i]
                    if p["kokuyu"] or p["farm"] or p["hoan"] != (mode == "combined"):
                        raise ValueError(site["id"])
                    lots.append(parcel(p, geometry(p), p["hoan"]))
                row = record(site["code"], lots, "A", site["id"])
                row["metrics"] = group[mode + "_metrics"] or {}
                by_key.setdefault(row["key"], row)
    for pair in pairs:
        lots = [
            parcel(p, geometry(p), bool(i and pair["lane"] == "ski-through"))
            for i, p in enumerate(pair["parcels"])
        ]
        row = record(pair["code"], lots, "B")
        if row["key"] in by_key:
            overlap.append(row["key"])
        by_key[row["key"]] = row
    save("ingest.json", dict(rows=list(by_key.values()), overlap=sorted(overlap)))


def thresholds(depth):
    return (
        climate.verdict(depth, FIT["mesh_cm_star"], FIT["mesh_se_cm"]),
        climate.verdict(depth, FIT["floor_v2"]["threshold"], FIT["floor_v2"]["se"]),
    )


def robust(g):
    if not reserve(g):
        return None
    lidar.prefetch(g)
    stats = lidar.msr(g)
    if stats is None:
        return None
    ret = stats["return_msr"]
    steep = stats["steep_msr"]["max"]
    return dict(
        median_m=round(ret["median"], 2),
        p25_m=round(ret["p25"], 2),
        max_steep_m=steep,
        passed=bool(ret["median"] >= RETURN_MIN and ret["p25"] >= HONSHU_P25_MIN and steep < 100),
    )


def evaluate(row, m):
    lots = row["parcels"]
    g = union(lots)
    depth = m.get("depth_cm", m.get("snow_cm"))
    v1, v2 = thresholds(depth)
    point = m.get("low", m.get("base_pt"))
    base = union([p for p in lots if not p["through"]])
    low_ok = base.covers(sh.Point(point)) if point else None
    dem = m.get("dem")
    relief, ret = m.get("relief_m"), m.get("return_15_25_m")
    steep, road = m.get("steep_sustained"), m.get("road_m")
    msr = None
    margin = DISCRETION_MARGIN_M
    if (
        relief is not None
        and ret is not None
        and not steep
        and min(relief, ret) >= inputs.RETURN_MIN - margin
        and max(relief, ret) >= inputs.RETURN_MIN
    ):
        msr = robust(g)
    gates = {
        "G0": True,
        "G1": True,
        "G2": low_ok,
        "G3": bool(dem),
        "G4": None if relief is None else relief >= RETURN_MIN,
        "G5": None if steep is None else not steep,
        "G6": None if ret is None else ret >= RETURN_MIN,
        "G7": None if v2 is None else v2 == "pass",
        "G8": None if road is None else road <= 1000,
    }
    missing = sorted(tiles(g, 17) | tiles(g, 15)) if not dem else []
    stops = [
        (m.get("first") == "tile_budget", "tile_budget"),
        (not dem, "no_dem"),
        (not low_ok, "low_outside_base"),
        (not gates["G4"], "relief"),
        (not gates["G5"], "steep"),
        (not gates["G6"], "return"),
        (not gates["G7"], "snow"),
        (not gates["G8"], "road"),
        (dem != "DEM1A" or msr is None, "provisional"),
        (not msr or not msr["passed"], "robustness"),
    ]
    stop = next((reason for fail, reason in stops if fail), "registry")
    row.update(
        gates=gates,
        snow_v1=v1,
        snow_v2=v2,
        snow_cm=depth,
        dem=dem,
        provisional=dem != "DEM1A",
        low=point,
        road_m=road,
        relief_m=relief,
        return_m=ret,
        steep_m=m.get("steep_max_run_m"),
        robustness=msr,
        first_stop=stop,
        tile_ids=missing,
    )
    return row


def assemble():
    source = load("ingest.json")
    rows = {}
    for row in source["rows"]:
        if row["origin"] == "A":
            rows[row["key"]] = evaluate(row, row.pop("metrics"))
    old = {r["key"] for r in source["rows"] if r["origin"] == "B"}
    for code, lots, key in load("hypotheses.json"):
        row = record(code, lots, "B" if key in old else "ledger")
        if key in rows:
            source["overlap"].append(key)
        rows[key] = evaluate(row, load(key + ".measurement"))
    if len(old) != 53 or not old <= rows.keys():
        raise ValueError("incomplete B replay")
    save("measured.json", dict(rows=list(rows.values()), overlap=sorted(set(source["overlap"]))))


def near(row):
    relief = row["relief_m"] or 0
    return 140 <= relief < 150 or (relief >= RETURN_MIN and 120 <= (row["return_m"] or 0) < 150)


def lot_index(code):
    if code in b.TOWNS or code in NEW_TOWNS:
        with (b.CACHE / (code + ".jsonl")).open() as f:
            labels, raw = zip(*(json.loads(line) for line in f))
    else:
        raw, labels = zip(*load("resorts/" + code))
    return labels, sh.STRtree(sh.from_wkb(raw))


def land_layers(pref, mask):
    import snowrecon_tohoku as region_data

    land = b.batch.land
    zones = []
    for layer in ("A10", "A11", "A15", "W01", "W09"):
        name = {"W01": "W01-14.zip", "W09": "W09-05.zip"}.get(layer, f"{layer}-15_{pref}_GML.zip")
        if name in b.SOURCES["sha256"]:
            path = b.CACHE / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != b.SOURCES["sha256"][name]:
                raise ValueError(name)
        else:
            try:
                path = region_data.checked(name)
            except (FileNotFoundError, KeyError):
                return None
        for props, g in land.features(path, mask.bounds):
            if layer == "A15":
                kind = {"1": "wildlife", "2": "wildlife_special"}.get(props["A15_004"])
            elif layer.startswith("W"):
                kind = layer
            else:
                kind = land.LAYERS[props["LAYER_NO"]]
            if kind and g.intersects(mask):
                zones.append((kind, "", g if g.is_valid else g.buffer(0)))
    return None, None, zones, sh.STRtree([g for _, _, g in zones]), None, None


def additions(seed, labels, index, rejected_rows=None):
    """Breadth first, shared edges only. Test up to 200 distinct extensions."""
    code = seed["code"]
    base = seed["parcels"]
    start = union(base)
    crs = core.local_crs(start)
    mask = b.batch.scan.zone(start, 2200)
    trees = layers(code, mask)
    zones = land_layers(code[:2], mask)
    queue, seen = [base], {seed["key"]}
    flags = {}
    rejected = Counter()
    for lots in queue:
        if len(lots) >= 6:
            continue
        g = union(lots)
        for i in sorted(index.query(g, predicate="touches")):
            h = index.geometries[i]
            if h.geom_type != "Polygon" or not mask.covers(h) or not a.edges(g, h):
                continue
            if core.to_metres(h, crs).area < 1000 or core.to_metres(h.intersection(g), crs).length < 10:
                continue
            key = fingerprint(code, lots + [labels[i]])
            if key in seen:
                continue
            if len(seen) > 200:
                return queue[1:], rejected
            seen.add(key)
            if i not in flags:
                f = a.classify(h, trees)
                f["land"] = b.batch.status(h, zones) if zones is not None else "unavailable"
                flags[i] = f
            f = flags[i]
            extended = lots + [parcel(labels[i], h, f["hoan"])]
            if f["kokuyu"] or f["farm"]:
                stop = "national" if f["kokuyu"] else "farm"
                rejected[stop] += 1
                if rejected_rows is not None:
                    rejected_rows.append(dict(code=code, key=key, seed=seed["key"], source="growth", stop=stop, parcels=extended))
            elif f["land"] not in ("none", "notice"):
                rejected["land_" + f["land"]] += 1
            elif union([p for p in extended if not p["through"]]).geom_type != "Polygon":
                rejected["disconnected_base"] += 1
            else:
                queue.append(extended)
    return queue[1:], rejected


def plan_growth():
    groups = defaultdict(list)
    for row in load("measured.json")["rows"]:
        if near(row):
            groups[row["code"]].append(row)
    for code, seeds in sorted(groups.items()):
        if all((CACHE / (seed["key"] + ".growth")).exists() for seed in seeds):
            continue
        if all(len(seed["parcels"]) >= 6 for seed in seeds):
            for seed in seeds:
                save(seed["key"] + ".growth", dict(options=[], stops={}))
            continue
        labels, index = lot_index(code)
        for seed in seeds:
            name = seed["key"] + ".growth"
            if (CACHE / name).exists():
                continue
            options, stops = additions(seed, labels, index)
            print(code, seed["key"][:10], len(options), stops, flush=True)
            save(name, dict(options=options, stops=stops))


def growth_rank(row):
    return (
        row["first_stop"] == "registry",
        row["gates"]["G2"] is True,
        row["gates"]["G5"] is True,
        row["return_m"] or 0,
        row["relief_m"] or 0,
        -len(row["parcels"]),
        row["key"],
    )


def grow():
    plan_growth()
    measured = load("measured.json")
    trials = {}
    for seed in measured["rows"]:
        if not near(seed):
            continue
        group = load(seed["key"] + ".growth")
        stops = Counter(group["stops"])
        best = None
        for lots in group["options"]:
            code = seed["code"]
            key = fingerprint(code, lots)
            if key not in trials:
                trials[key] = evaluate(record(code, lots, "ledger"), measure_lots(code, lots))
            row = trials[key]
            stops[row["first_stop"]] += 1
            if best is None or growth_rank(row) > growth_rank(best):
                best = row
        seed["growth"] = dict(attempts=sum(stops.values()), stops=stops, best=best["key"] if best else None)
        print(seed["code"], seed["key"][:10], seed["growth"], flush=True)
    save("grown.json", dict(**measured, trials=list(trials.values())))


def p1_index():
    """30 m in the lot's UTM zone. Only 09 exclusion, never proof of title."""
    grouped = defaultdict(dict)
    for row in load("measured.json")["rows"]:
        code = row["code"]
        groups = [row["parcels"]]
        if near(row):
            groups += load(row["key"] + ".growth")["options"]
        for lots in groups:
            for p in lots:
                if not p["through"]:
                    grouped[code[:2]][fingerprint(code, [p])] = geometry(p)
    save("p1.json", outside_plan(grouped))


def outside_plan(grouped):
    result = {}
    for pref, geoms in sorted(grouped.items()):
        filename = f"A13-15_{pref}_GML.zip"
        path = b.CACHE / filename
        if not path.exists():
            path = CACHE / "resorts" / filename
        expected = (
            b.SOURCES["sha256"].get(filename)
            or b.batch.read("data/snowrecon_permits.json")["_sources"][filename]
        )
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(filename)
        mask = sh.union_all([g.envelope.buffer(0.001) for g in geoms.values()])
        cover = sh.STRtree(b.load_kind(path, "private_plan", mask, simplify=False, windowed=True))
        for key, g in geoms.items():
            crs = core.local_crs(g)
            near09 = cover.geometries.take(cover.query(g.envelope.buffer(0.001)))
            result[key] = bool(
                not len(near09) or sh.distance(core.to_metres(near09, crs), core.to_metres(g, crs)).min() > 30
            )
        print(pref, len(geoms), sum(result.values()), flush=True)
    return result


STATION = 3647437876


def station_graph():
    """Directed distance on public OSM road ways. Exclude off-road access from route km."""
    from array import array
    import osmium
    import numpy as np
    from pyproj import Geod
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    path = b.CACHE / "tohoku.pbf"
    if hashlib.sha256(path.read_bytes()).hexdigest() != b.SOURCES["sha256"][path.name]:
        raise ValueError("road source")
    (station,) = [
        (node.lon, node.lat)
        for node in osmium.FileProcessor(path, osmium.osm.NODE).with_filter(osmium.filter.IdFilter([STATION]))
    ]
    roads = b.batch.scan.routes
    kinds = roads.ROADS | {kind + "_link" for kind in roads.ROADS}
    ways = (
        osmium.FileProcessor(path)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in kinds]))
    )
    ids = {}
    x, y = array("d"), array("d")
    src, dst = array("I"), array("I")
    for w in ways:
        tags = w.tags
        if any(
            tags.get(k) in {"no", "private", "customers", "restricted", "permit"}
            for k in ("access", "motor_vehicle", "motorcar", "vehicle")
        ):
            continue
        oneway = tags.get("oneway") or (
            "yes" if tags.get("junction") == "roundabout" or tags.get("highway") == "motorway" else "no"
        )
        prev = None
        for n in w.nodes:
            j = ids.setdefault(n.ref, len(ids))
            if j == len(x):
                x.append(n.lon)
                y.append(n.lat)
            if prev is not None and prev != j:
                if oneway != "-1":
                    src.append(prev)
                    dst.append(j)
                if oneway not in {"yes", "true", "1"}:
                    src.append(j)
                    dst.append(prev)
            prev = j
    del ids
    x, y = np.asarray(x), np.asarray(y)
    edges = np.unique(np.asarray(src, dtype="int64") * len(x) + np.asarray(dst))
    i, j = divmod(edges, len(x))
    geod = Geod(ellps="GRS80")
    metres = geod.inv(x[i], y[i], x[j], y[j])[2]
    graph = csr_matrix((metres, (i, j)), shape=(len(x), len(x)))
    start = np.argmin(((x - station[0]) * 0.77) ** 2 + (y - station[1]) ** 2)
    distance = dijkstra(graph, indices=start)
    np.savez(CACHE / "station.npz", x=x, y=y, distance=distance, station=station, start=start)


def drive(point):
    import numpy as np
    from pyproj import Geod

    if not (CACHE / "station.npz").exists():
        station_graph()
    with np.load(CACHE / "station.npz") as data:
        x, y, d = data["x"], data["y"], data["distance"]
        i = np.argmin(((x - point[0]) * 0.77) ** 2 + (y - point[1]) ** 2)
        geod = Geod(ellps="GRS80")
        snap = geod.inv(*point, x[i], y[i])[2]
        start = int(data["start"])
        origin = geod.inv(*data["station"], x[start], y[start])[2]
        ok = np.isfinite(d[i]) and snap <= 1000 and origin <= 1000
        return dict(
            km=round(float(d[i]) / 1000, 2) if ok else None,
            inside_80km=bool(d[i] <= 80000) if ok else None,
            station_snap_m=round(origin, 1),
            base_snap_m=round(snap, 1),
        )


INQUIRY = "岩手県森林整備課 県有林または分収の有無（はい／いいえ）"
CONTRACT = "乙区 地上権/分収"
FIT22 = b.batch.read("data/snowrecon_snowline.json")["regions_g02_22"]["Tohoku"]


def climate_record(row, depth):
    row.update(
        snow_g02_12_v1=row["snow_v1"],
        snow_g02_12_v2=row["snow_v2"],
        snow_g02_22_cm=depth,
        snow_g02_22_v1=climate.verdict(depth, FIT22["mesh_cm_star"], FIT22["mesh_se_cm"]),
        snow_g02_22_v2=climate.verdict(depth, FIT22["floor_v2"]["threshold"], FIT22["floor_v2"]["se"]),
    )
    verdict = row["snow_g02_22_v2"]
    row["gates"]["G7"] = {"pass": True, "fail": False}.get(verdict)
    if row["first_stop"] == "registry" and verdict != "pass":
        row["first_stop"] = "snow_fail_g02_22" if verdict == "fail" else "snow_unverified_g02_22"


def enrich(candidates, towns):
    import snowrecon_iwate_p2 as iw

    hashes = {**a.read(inputs.G02_22)["sha256"], **supplemental("G02-22")}
    cells = {k: climate.mesh_code(*r["low"][::-1]) for k, r in candidates.items() if r["low"]}
    depths = climate.load_mesh({c for c in cells.values() if c[:4] in hashes}, hashes, source="G02-22")
    lots = defaultdict(dict)
    for row in candidates.values():
        if row["code"] in towns:
            for p in row["parcels"]:
                lots[row["code"]][identity(row["code"], p)] = geometry(p)
    evidence = {}
    for code, group in lots.items():
        evidence.update(iw.lot_evidence(code, group, CACHE, towns[code]))
    routes = {}
    for k, row in candidates.items():
        climate_record(row, depths.get(cells.get(k)))
        row.update(p2="n/a", p2_coverage=[], public_or_contract_30m=False, p1_fallback=False, morioka=None)
        if row["code"] in towns:
            result = [evidence[identity(row["code"], p)] for p in row["parcels"]]
            base = [e for p, e in zip(row["parcels"], result) if not p["through"]]
            row["p2_coverage"] = [e[1] for e in result]
            row["p1_fallback"] = all(e[2] for e in base)
            row["public_or_contract_30m"] = any(e[0] == "block" for e in result)
            if towns[row["code"]]["status"] == "hold":
                # Keep the adverse evidence for the inquiry even on an incomplete map.
                row["p2"] = "hold"
            elif row["public_or_contract_30m"]:
                row["p2"] = "block"

            else:
                row["p2"] = "clear" if all(e[0] == "clear" for e in base) else "hold"
            if row["public_or_contract_30m"] and row["first_stop"] == "registry":
                row["first_stop"] = "p2_block"
        if (
            row["robustness"]
            and row["robustness"]["passed"]
            and all(row["gates"]["G" + str(i)] for i in range(7))
        ):
            point = tuple(row["low"])
            if point not in routes:
                routes[point] = drive(point)
            row["morioka"] = routes[point]


def inquiries(rows, towns):
    """One eligible assembly per incomplete town, separate from paid ranks."""
    result = []
    for code, town in sorted(towns.items()):
        if town["status"] != "hold":
            continue
        eligible = [r for r in rows if r["code"] == code and r["p2"] == "hold" and eligible_for_lookup(r)]
        if eligible:
            result.append(max(eligible, key=growth_rank)["key"])
    return result


def funnel(candidates):
    result = {}
    for code in NEW_TOWNS:
        if not (CACHE / (code + ".funnel")).exists():
            raise ValueError("measure --towns first")
        counts = load(code + ".funnel")
        for field in (
            "numbered",
            "size",
            "snow_sample",
            "unmeasured_mesh",
            "pairs",
            "screened",
            "forest_or_farm",
            "land",
            "assemblies",
        ):
            counts.setdefault(field, 0)
        group = [r for r in candidates.values() if r["code"] == code and r["stage"] != "resort"]
        counts.update(
            first_stops=Counter(r["first_stop"] for r in group),
            unmeasured=sum(not r["first_stop"] for r in group),
            pair_cap_omitted=counts["pairs"] - counts["screened"],
            growth=sum(r["stage"] == "growth" for r in group),
            subsets=sum(r["stage"] == "subset" for r in group),
            terrain_pass=sum(r["morioka"] is not None for r in group),
        )
        if (
            sum(counts["first_stops"].values())
            != counts.get("assemblies", 0) + counts["growth"] + counts["subsets"]
        ):
            raise ValueError("incomplete town " + code)
        result[code] = counts
    return result


def priority(row):
    return (
        row.get("tier", row.get("discretion_review", {}).get("tier")) == "discretion",
        row.get("p2") != "clear",
        row["snow_v1"] != "pass",
        row["road_m"] if row["road_m"] is not None else float("inf"),
        -(row["robustness"] or {}).get("median_m", 0),
        row["key"],
    )


def minimal(row):
    """Minimize paid inquiries by replaying connected subsets, base lots first."""
    from itertools import combinations

    lots = row["parcels"]
    if len(lots) > 6:
        raise ValueError("large passing assembly requires subset review")
    for n in range(1, len(lots)):
        options = []
        for parts in combinations(lots, n):
            base = [p for p in parts if not p["through"]]
            if not base or union(base).geom_type != "Polygon" or union(parts).geom_type != "Polygon":
                continue
            single = record(row["code"], parts, "ledger")
            candidate = evaluate(single, measure_lots(row["code"], parts))
            if candidate["first_stop"] == "registry":
                options.append(candidate)
        if options:
            return min(options, key=priority)
    return row


HEADER = ("key", "rank", "municipality_code", "所在", "地番", "area_m2", "lane", "checks")
CHECKS = "甲区 owner class; 乙区 地上権/分収"


def csv_text(rows, inquiries=()):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEADER)
    seen = set()
    for rank, row in enumerate(sorted(rows, key=priority), 1):
        for p in row["parcels"]:
            label = identity(row["code"], p)
            if p["through"] or label in seen:
                continue
            seen.add(label)
            writer.writerow(
                (
                    row["key"],
                    rank,
                    *label,
                    p["area_m2"],
                    row["lane"],
                    CONTRACT if row["p2"] == "clear" else CHECKS,
                )
            )
    for row in inquiries:
        for p in row["parcels"]:
            label = identity(row["code"], p)
            if not p["through"] and label not in seen:
                seen.add(label)
                writer.writerow(("", "", *label, "", "", INQUIRY))
    return stream.getvalue()


def select_rows(rows):
    """Disjoint per lane. Preserve excluded measurements separately by fingerprint."""

    def order(r):
        return (
            not eligible_for_lookup(r),
            r["first_stop"] not in ("registry", "snow_fail_g02_22"),
            r["stage"] == "growth",
            r["origin"] == "ledger",
            not b.hachimantai_seed(r),
            r["provisional"],
            -(r["return_m"] or 0),
            r["key"],
        )

    chosen, alternatives = [], []
    used = defaultdict(set)
    for r in sorted(rows, key=order):
        labels = {identity(r["code"], p) for p in r["parcels"]}
        if used[r["lane"]] & labels:
            alternatives.append({k: v for k, v in r.items() if k != "parcels"})
        else:
            used[r["lane"]].update(labels)
            chosen.append(r)
    return chosen, alternatives


def packet():
    data = load("grown.json")
    p1 = load("p1.json")
    candidates = {}
    for r in data["rows"]:
        r["stage"] = "resort" if r["origin"] == "A" else "pool"
        candidates[r["key"]] = r
    for r in data["trials"]:
        r["stage"] = "growth"
        candidates.setdefault(r["key"], r)
    checks = {}
    for r in list(candidates.values()):
        if r["first_stop"] != "registry":
            continue
        best = minimal(r)
        best.setdefault("stage", "subset")
        checks[best["key"]] = best
        candidates.setdefault(best["key"], best)
    for r in candidates.values():
        r["a13_09_outside_30m"] = all(
            p1[fingerprint(r["code"], [p])] for p in r["parcels"] if not p["through"]
        )
    import snowrecon_iwate_p2 as iw

    towns = iw.prepare(CACHE)
    save("towns.json", dict(towns=towns, acceptance="pending acceptance"))
    enrich(candidates, towns)
    review_deck({"rows": list(candidates.values()), "alternatives": []})
    checks = {key: candidates[key] for key in checks if eligible_for_lookup(candidates[key])}
    rows, alternatives = select_rows(candidates.values())
    checks.update({r["key"]: r for r in rows if r.get("discretion_review", {}).get("tier") == "discretion"})
    keys = [r["key"] for r in sorted(checks.values(), key=priority)]
    if not set(keys) <= {r["key"] for r in rows}:
        raise ValueError("overlapping packet requires review")
    save(
        "packet.json",
        dict(
            rows=rows,
            alternatives=alternatives,
            overlap=data["overlap"],
            packet=keys,
            inquiries=inquiries(rows, towns),
            extension=funnel(candidates),
            station_node=STATION,
            p2_acceptance="pending acceptance",
            dem1a_tiles=len(load("tiles.json")),
        ),
    )


def discretion_review(row, margin):
    """A gate may be within discretion while the full assembly still fails."""
    from decimal import Decimal

    misses = {}
    for gate, field in (("G4", "relief_m"), ("G6", "return_m")):
        value = row[field]
        if value is not None and value < inputs.RETURN_MIN:
            delta = Decimal(inputs.RETURN_MIN) - Decimal(str(value))
            misses[gate] = dict(
                measured_m=value, shortfall_m=str(delta), tier="discretion" if delta <= margin else "fail"
            )
    if not misses:
        return None
    other = [k for k, v in row["gates"].items() if k not in misses and k != "G7" and v is not True]
    snow = row["snow_g02_22_v2"]
    if snow not in ("fail", "pass"):
        snow = "unverified"
    eligible = (
        all(m["tier"] == "discretion" for m in misses.values())
        and not other
        and snow != "fail"
        and not row["provisional"]
        and row["p2"] != "block"
        and not row["public_or_contract_30m"]
        and row["registry"]["status"] != "confirmed_block"
        and row["robustness"] is not None
        and row["robustness"]["passed"]
    )
    return dict(
        tier=("discretion" if snow == "pass" else "unverified") if eligible else "fail",
        cutoff_m=inputs.RETURN_MIN,
        misses=misses,
        snow=snow,
        other_gates=other,
    )


def eligible_for_lookup(row):
    if "tier" in row:
        return (
            row["tier"] in ("pass", "discretion")
            and row["snow_g02_22_v2"] == "pass"
            and row["registry"]["status"] != "confirmed_block"
        )
    return row["snow_g02_22_v2"] == "pass" and (
        row["first_stop"] == "registry" or row.get("discretion_review", {}).get("tier") == "discretion"
    )


def review_deck(data):
    margin = DISCRETION_MARGIN_M
    for row in data["rows"] + data["alternatives"]:
        climate_record(row, row["snow_g02_22_cm"])
        review = discretion_review(row, margin)
        if review and any(m["tier"] == "discretion" for m in review["misses"].values()):
            row["discretion_review"] = review


NORTH = "02321 05464 05207 05210 05213 03366 03301 03483".split()
UNCAPPED = ("03366", "05464")


def remaining_pairs(code):
    """Reproduce B's road/area ordering, validating the old prefix before screening its tail."""
    import numpy as np

    labels, index = lot_index(code)
    gs = index.geometries
    crs = core.local_crs(gs[0])
    metric = core.to_metres(gs, crs)
    area = sh.area(metric)
    ids = np.flatnonzero((area >= 20000) & (area <= 800000) & (sh.get_type_id(gs) == 3))
    depths = b.snow(sh.point_on_surface(gs[ids]))
    ids = ids[np.array([(v or 0) >= b.FIT["threshold"] for v in depths])]
    roads = b.roads("tohoku")
    local = sh.STRtree(
        core.to_metres(
            roads.geometries.take(roads.query(sh.box(*sh.total_bounds(gs[ids])).buffer(0.02))), crs
        )
    )
    dist = sh.distance(metric[ids], local.geometries.take(local.nearest(metric[ids])))
    pairs = []
    for x, y in sh.STRtree(gs[ids]).query(gs[ids], predicate="touches").T:
        i, j = ids[x], ids[y]
        if i >= j or min(dist[x], dist[y]) > 500 or area[i] + area[j] < 150000:
            continue
        if metric[i].intersection(metric[j]).length < b.batch.MIN_SHARED_M:
            continue
        g = gs[i].union(gs[j])
        if g.geom_type == "Polygon" and max(np.ptp(np.array(g.bounds).reshape(2, 2), axis=0)) <= 0.022:
            pairs.append((min(dist[x], dist[y]), -area[i] - area[j], i, j))
    counts = load(code + ".funnel")
    if len(pairs) != counts["pairs"]:
        raise ValueError("changed pair population")
    ordered = sorted(pairs)
    prefix = [[labels[i], labels[j]] for _, _, i, j in ordered[: counts["screened"]]]
    if {fingerprint(code, p) for p in load(code + ".pool")} - {fingerprint(code, p) for p in prefix}:
        raise ValueError("changed prefix")
    return [[(labels[k], gs[k]) for k in (i, j)] for _, _, i, j in ordered[counts["screened"] :]]


def tail_screen(code):
    name = code + ".tail"
    if (CACHE / name).exists():
        return load(name)
    pairs = remaining_pairs(code)
    mask = sh.box(*sh.total_bounds([g for pair in pairs for _, g in pair])).buffer(0.001)
    trees = layers(code, mask)
    zones = land_layers(code[:2], mask)
    rows = []
    for pair in pairs:
        flags = [a.classify(g, trees) for _, g in pair]
        lots = [parcel(p, g, f["hoan"]) for (p, g), f in zip(pair, flags)]
        lots.sort(key=lambda p: p["through"])
        first = None
        if any(f["kokuyu"] for f in flags):
            first = "national"
        elif any(f["farm"] for f in flags):
            first = "farm"
        elif all(f["hoan"] for f in flags):
            first = "no_base"
        elif zones is None or any(b.batch.status(g, zones) not in ("none", "notice") for _, g in pair):
            first = "land"
        rows.append(dict(key=fingerprint(code, lots), first_stop=first, parcels=lots))
    save(name, rows)
    print(code, Counter(r["first_stop"] for r in rows), flush=True)
    return rows


def uncap():
    for code in UNCAPPED:
        rows = tail_screen(code)
        for r in rows:
            if r["first_stop"] is None:
                m = measure_lots(code, r["parcels"], extension=True)
                print(code, r["key"][:10], m["first"], m.get("relief_m"), m.get("return_15_25_m"), flush=True)


def tail_rows():
    candidates = {}
    grouped = defaultdict(dict)
    audit = []
    for code in UNCAPPED:
        for pair in load(code + ".tail"):
            audit.append(dict(code=code, key=pair["key"], first_stop=pair["first_stop"]))
            if pair["first_stop"]:
                continue
            r = record(code, pair["parcels"], "ledger")
            r["stage"] = "uncapped"
            candidates[r["key"]] = evaluate(r, load(r["key"] + ".measurement"))
            for p in r["parcels"]:
                if not p["through"]:
                    grouped[code[:2]][fingerprint(code, [p])] = geometry(p)
    p1 = outside_plan(grouped)
    for r in candidates.values():
        r["a13_09_outside_30m"] = all(
            p1[fingerprint(r["code"], [p])] for p in r["parcels"] if not p["through"]
        )
    enrich(candidates, load("towns.json")["towns"])
    for item in audit:
        if not item["first_stop"]:
            item["first_stop"] = candidates[item["key"]]["first_stop"]
    if len({r["key"] for r in audit}) != 408 or any(not r["first_stop"] for r in audit):
        raise ValueError("incomplete pair audit")
    save("tail.json", dict(rows=list(candidates.values()), audit=audit))


def snow_status(verdict):
    return verdict if verdict in ("pass", "fail") else "unverified"


def vertical_tier(relief, median, p25, *, connected=..., other=True, snow="unverified", provisional=False):
    """Count the largest deficit once. Grid-only diagnostics omit connected entirely.

    Explicitly missing measurements fail closed. Compare deficits, not raw heights,
    because the lower quartile has a different threshold.
    """
    snow = snow_status(snow)
    from decimal import Decimal
    from math import isfinite

    result = dict(tier="fail", shortfall_m=None, label=None, snow_status=snow)
    if not other or provisional or snow == "fail":
        return result
    measurements = [
        ("relief", relief, RETURN_MIN),
        ("return", median, RETURN_MIN),
        ("p25", p25, HONSHU_P25_MIN),
    ]
    if connected is not ...:
        measurements.append(("connected return", connected, RETURN_MIN))
    misses = []
    for name, value, limit in measurements:
        if value is None or not isfinite(value):
            return result
        gap = Decimal(limit) - Decimal(str(value))
        if gap > 0:
            misses.append((name, value, limit, gap))
    if not misses:
        result["tier"] = snow
    else:
        name, value, limit, gap = max(misses, key=lambda m: m[3])
        if gap <= DISCRETION_MARGIN_M:
            result["shortfall_m"] = str(gap)
            result["tier"] = "discretion" if snow == "pass" else "unverified"
            note = "included by discretion" if snow == "pass" else "snow unverified"
            # Preserve sub-centimetre misses when display rounding would hide the miss.
            measured = f"{value:.2f}" if gap > Decimal("0.005") else str(value)
            result["label"] = f"{name} {measured} m - {gap} m under {limit} m, {note}"
    return result


def exact_metrics(lots):
    import numpy as np

    evidence = {}
    stats = lidar.msr(union(lots), evidence=evidence)
    if stats is None:
        return None
    return dict(
        relief_m=float(np.ptp(evidence["grid"][evidence["inside"]])),
        median_m=stats["return_msr"]["median"],
        p25_m=stats["return_msr"]["p25"],
        max_steep_m=stats["steep_msr"]["max"],
        connected_m=evidence["return_single_3m"],
    )


def retier(row, lots):
    # Legacy relief is displayed in whole metres. Only use that as a conservative
    # early exit, then use the actual grid and all sixteen returns for admission.
    snow = snow_status(row["snow_g02_22_v2"])
    other = (
        all(row["gates"][g] is True for g in ("G0", "G1", "G2", "G3", "G5", "G8"))
        and not row["public_or_contract_30m"]
        and row["p2"] != "block"
    )
    seed = b.hachimantai_seed(dict(row, parcels=lots))
    exact = {}
    if seed or (
        other
        and not row["provisional"]
        and snow != "fail"
        and (row["relief_m"] or 0) >= RETURN_MIN - DISCRETION_MARGIN_M - 1
    ):
        name = row["key"] + ".raw"
        if not (CACHE / name).exists():
            save(name, exact_metrics(lots))
        exact = load(name) or {}
        # Legacy caches rounded the connected span. Refresh before a borderline
        # measurement could cross either the discretion or the pass boundary.
        if exact and "connected_m" not in exact and row["return_m"] in (
            RETURN_MIN - DISCRETION_MARGIN_M, RETURN_MIN
        ):
            exact = exact_metrics(lots) or {}
            save(name, exact)
        if "connected_m" in exact:
            row["return_m"] = exact.pop("connected_m")
            row["gates"]["G6"] = row["return_m"] >= RETURN_MIN
        row["vertical"] = exact
    row.update(
        vertical_tier(
            exact.get("relief_m"),
            exact.get("median_m"),
            exact.get("p25_m"),
            connected=row["return_m"],
            other=other and row["gates"]["G6"] is not None and exact.get("max_steep_m", 100) < 100,
            snow=snow,
            provisional=row["provisional"],
        )
    )
    if row["tier"] == "unverified":
        row["first_stop"] = "snow_unverified_g02_22"
    elif row["tier"] in ("pass", "discretion"):
        row["first_stop"] = "registry" if row["tier"] == "pass" else "discretion"
        if not row["morioka"]:
            row["morioka"] = drive(row["low"])
    elif row["site"] == "HON-003":
        row["label"] = (
            f"Two misses. Relief {row['relief_m']} m and connected return {row['return_m']} m, both below 150 m."
        )
    elif seed:
        row["label"] = (
            f"Return median {exact['median_m']:.2f} m below {RETURN_MIN} m and p25 {exact['p25_m']:.2f} m below {HONSHU_P25_MIN} m."
        )
    elif row["first_stop"] == "snow_fail_g02_22":
        row["label"] = f"G02-22 {row['snow_g02_22_cm']} cm fails both Tohoku floors."


def prepare_north():
    data = load("packet.json")
    review_deck(data)
    grown = load("grown.json")
    lots = {r["key"]: r["parcels"] for r in grown["trials"] + grown["rows"] + data["rows"]}
    tail = load("tail.json")
    # Recover excluded geometries only in the private cache so every overlap can
    # point to the selected fingerprints, including the original growth trials.
    for row in data["rows"] + data["alternatives"]:
        row["parcels"] = lots[row["key"]]
        retier(row, row["parcels"])
    for row in tail["rows"]:
        climate_record(row, row["snow_g02_22_cm"])
        retier(row, row["parcels"])
    final = {r["key"]: r["first_stop"] for r in tail["rows"]}
    for item in tail["audit"]:
        if item["key"] in final:
            item["first_stop"] = final[item["key"]]
    for code in UNCAPPED:
        counts = data["extension"][code]
        extra = [r for r in tail["audit"] if r["code"] == code]
        if len(extra) != counts["pair_cap_omitted"]:
            raise ValueError("changed tail")
        counts["screened"] += len(extra)
        counts["pair_cap_omitted"] = 0
        counts["forest_or_farm"] += sum(r["first_stop"] in ("national", "farm", "no_base") for r in extra)
        counts["land"] += sum(r["first_stop"] == "land" for r in extra)
        stops = Counter(r["first_stop"] for r in tail["rows"] if r["code"] == code)
        counts["assemblies"] += sum(stops.values())
        counts["first_stops"] = Counter(counts["first_stops"]) + stops
    data.update(
        uncapped=tail["audit"],
        tail_tiles_reserved=len(load("tiles.json")) - data["dem1a_tiles"],
        discretion_margin_m=DISCRETION_MARGIN_M,
        acceptance="pending acceptance",
    )
    save("north.json", dict(data=data, extra=tail["rows"]))


B_PINS = "scripts/snowrecon_honshu_corridors_b_sources.json"
B_PACKET = inputs.HONSHU_CORRIDORS_B.replace(".json", "_packet.csv")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_files(pins, root):
    for name, sha in pins.items():
        if digest(root / name) != sha:
            raise ValueError(f"changed input {name}")


def corridors():
    """Use A's public stages, preserving the requested order instead of CLI code sorting."""
    import snowrecon_honshu_corridors as engine

    belt = engine.belt
    pins = a.read(B_PINS)
    for module in (belt, engine):
        if digest(module.__file__) != pins["engine"][Path(module.__file__).name]:
            raise ValueError("engine changed")
    check_files(pins["archives"], belt.CACHE)
    check_files(pins["mosaic"], belt.CACHE)
    check_files(pins["lots"], belt.CACHE)
    belt.OUT = CACHE / "snowbelt.json"
    belt.CODES = NORTH
    belt.PREFS = ("02", "03", "05")
    belt.region = lambda code: "tohoku"

    def depths(cells, edition):
        belt.climate.CACHE = belt.CACHE
        hashes = {k[7:11]: v for k, v in pins["archives"].items() if k.startswith(edition + "_")}
        return belt.climate.load_mesh(set(cells), hashes, source=edition)

    belt.depth_table = depths
    engine.WORK.mkdir(parents=True, exist_ok=True)
    if not all((belt.CACHE / (c + ".road")).exists() for c in NORTH):
        belt.roads("tohoku")
    for pref in belt.PREFS:
        belt.seeds(pref)
    for c in NORTH:
        engine.download_screens([c])
        engine.discover(c)
        engine.cover(c)
        engine.context_flags(c)
    if any(engine.tile_name(k) not in pins["mosaic"] for k in engine.screens(NORTH)):
        raise ValueError("unpinned mosaic")
    save("b.json", engine.assemble(NORTH))


def check_corridor_tier(row):
    """The upstream G6 combines grid statistics. Keep connected return visible within the same vertical decision."""
    snow = snow_status(row["snow_g02_22_v2"])
    row["snow_status"] = snow
    if row["tier"] == "fail":
        return
    connected = row.get("return_m")
    row["gates"]["G6"] = connected is not None and connected >= RETURN_MIN
    stats = row.get("robustness") or {}
    other = all(row["gates"].get(g) is True for g in ("G0", "G1", "G2", "G3", "G5", "G8"))
    other = other and row.get("p2") != "block" and not row.get("public_or_contract_30m")
    row.update(
        vertical_tier(
            row["relief_m"],
            stats.get("median_m"),
            stats.get("p25_m"),
            connected=connected,
            snow=snow,
            other=other,
            provisional=row["provisional"],
        )
    )
    if row["tier"] == "fail":
        row["first_stop"] = (
            "return" if not row["gates"]["G6"] else "snow_fail_g02_22" if snow == "fail" else "robustness"
        )
    else:
        row["first_stop"] = {
            "pass": "registry",
            "discretion": "discretion",
            "unverified": "snow_unverified_g02_22",
        }[row["tier"]]


def northern_product():
    result = load("b.json")
    result["order"] = NORTH
    rows = {r["key"]: r for r in result["rows"]}
    if rows:
        enrich(rows, load("towns.json")["towns"])
    for r in rows.values():
        r["origin"] = "B-corridors"
        r["snow_regional_g02_22"] = None
        if r["public_or_contract_30m"]:
            r.update(first_stop="p2_block", tier="fail", label=None, shortfall_m=None)
        check_corridor_tier(r)
        if r["tier"] in ("pass", "discretion") and not r["morioka"]:
            r["morioka"] = drive(r["low"])
    for c in result["corridors"]:
        c["snow"]["snow_regional_g02_22"] = None
        r = rows.get(c.get("key"))
        c["p2"] = r["p2"] if r else ("hold" if c["code"].startswith("03") else "n/a")
        if r and c["first_stop"] in ("registry", "discretion"):
            c["first_stop"] = r["first_stop"]
    for code, town in result["towns"].items():
        town["first_stops"] = Counter(c["first_stop"] for c in result["corridors"] if c["code"] == code)
        if any(r["code"] == code and r["tier"] == "unverified" for r in rows.values()):
            town["tiers"]["unverified"] = 0
        for tier in town["tiers"]:
            town["tiers"][tier] = sum(r["code"] == code and r["tier"] == tier for r in rows.values())
    return result


def imported(row, stage, fields):
    """Keep upstream measurement fields. Product-specific diagnostics stay in the source."""
    r = {k: v for k, v in row.items() if k in fields}
    r.update(
        stage=stage,
        p2=row.get("p2") or "n/a",
        p2_coverage=row.get("p2_coverage", []),
        p1_fallback=row.get("p1_fallback", False),
        public_or_contract_30m=row.get("public_or_contract_30m", False),
        morioka=row.get("morioka"),
    )
    r["gates"] = dict(r["gates"])
    climate_record(r, r["snow_g02_22_cm"])
    if stage == "snowbelt":
        if (
            r["first_stop"] not in ("land", "low_outside_base", "no_dem", "relief")
            or (r["relief_m"] or 0) >= RETURN_MIN - DISCRETION_MARGIN_M
            and r["first_stop"] == "relief"
        ):
            raise ValueError("snowbelt needs full grid review")
        r.update(vertical_tier(None, None, None, other=False, snow=r["snow_g02_22_v2"]))
    else:
        check_corridor_tier(r)
    if r["tier"] in ("pass", "discretion") and not r["morioka"]:
        r["morioka"] = drive(r["low"])
    return r


def combine(north, sources):
    data = north["data"]
    fields = set.intersection(*(set(r) for r in data["rows"]))
    extra = north["extra"]
    data["ingest"] = {}
    for stage, source in sources.items():
        data["ingest"][stage] = dict(rows=len(source["rows"]), corridors=len(source.get("corridors", [])))
        extra.extend(imported(r, stage, fields) for r in source["rows"])
    used = {}
    seen = set()
    overlaps = []

    def admit(r):
        key = r["key"]
        labels = [(r["lane"], identity(r["code"], p)) for p in r["parcels"]]
        if fingerprint(r["code"], r["parcels"]) != key:
            raise ValueError("changed lot identity")
        conflicts = sorted({used[k] for k in labels if k in used})
        if key in seen:
            overlaps.append(dict(key=key, stage=r["stage"], with_keys=[key]))
            return
        seen.add(key)
        if conflicts:
            overlaps.append(dict(key=key, stage=r["stage"], with_keys=conflicts))
            data["alternatives"].append({k: v for k, v in r.items() if k != "parcels"})
        else:
            used.update(dict.fromkeys(labels, key))
            data["rows"].append(r)

    original = data["rows"] + data["alternatives"]
    data["rows"], data["alternatives"] = [], []
    for r in sorted(
        original + extra,
        key=lambda r: (
            {"pass": 0, "discretion": 1, "unverified": 2, "fail": 3}[r["tier"]],
            r["stage"] in ("uncapped", *sources),
        ),
    ):
        admit(r)
    data["overlap"] = overlaps
    data["inquiries"] = inquiries(data["rows"], inputs.cached_payload(inputs.IWATE_P2)["towns"])
    data["packet"] = [
        r["key"] for r in sorted((r for r in data["rows"] if eligible_for_lookup(r)), key=priority)
    ]
    return data


def mojgaps_summary(product):
    """Consume A's pinned results without importing requests or approximate outlines."""
    if product["registry"] != "hold" or product["status"] != "pending acceptance":
        raise ValueError("unexpected gap status")
    return dict(
        counts=product["counts"],
        corridors=len(product["corridors"]),
        resorts=len(product["resorts"]),
        rows=[{k: r[k] for k in ("code", "key", "geometry_basis", "first_stop", "tier")} for r in product["rows"]],
    )



def attach_evidence(data, evidence):
    """Keep diagnostic outcomes out of the live ranks until policy is accepted."""
    for row in data["rows"] + data["alternatives"]:
        keys = evidence["ledger"][row["key"]]
        for field in ("kokuyu2025", "a13_08_sliver"):
            # Miyagi's two historical rows are outside v5's eight prefectures.
            row[field] = None if row["code"] == "04324" else {
                key: evidence["lots"][key][field] for key in keys
            }
    data["diagnostics"] = {
        lane: [r["key"] for r in evidence["diagnostics"]
               if r["tested_lane"] == lane and r["first_stop"] == "pending_acceptance"]
        for lane in ("national_resolved", "farm_skiover")
    }
    data["mojgaps"] = evidence["mojgaps"]
    data["forest_credit"] = evidence["credit"]


def validate_evidence(data, evidence=None):
    """Verify the exact reviewed evidence, then return the unchanged r2 projection."""
    if evidence is None:
        evidence = inputs.cached_payload(inputs.KOKUYU_2025)
    digest = hashlib.sha256((encode(evidence) + "\n").encode()).hexdigest()
    if digest != "9ee678a9f701332c5497998fbd8ec41d92bfd5e93e9de9f46bce2c7888a5ea23":
        raise ValueError("unreviewed forest evidence")
    base = {k: v for k, v in data.items() if k not in ("diagnostics", "mojgaps", "forest_credit")}
    for group in ("rows", "alternatives"):
        base[group] = [{k: v for k, v in r.items() if k not in ("kokuyu2025", "a13_08_sliver")} for r in data[group]]
    expected = dict(base, rows=[r.copy() for r in base["rows"]], alternatives=[r.copy() for r in base["alternatives"]])
    attach_evidence(expected, evidence)
    if encode(expected) != encode(data):
        raise ValueError("unexpected forest columns")
    return base


def publish():
    """Cache-only replay. Keep the P2 product and original measurements intact."""
    pins = a.read(B_PINS)
    if set(pins["cache"]) != {"north.json", "corridors.json", "a.json", "snowbelt.json"}:
        raise ValueError("missing publication pin")
    check_files(pins["cache"], CACHE)
    north = load("north.json")
    corridor = load("corridors.json")
    data = combine(
        north, dict(snowbelt=load("snowbelt.json"), corridors_a=load("a.json"), corridors_b=corridor)
    )
    attach_evidence(data, inputs.cached_payload(inputs.KOKUYU_2025))
    publish_products(data, corridor)


def publish_products(data, corridor):
    lookup = {r["key"]: r for r in data["rows"]}
    packet = [lookup[k] for k in data["packet"]]
    (inputs.ROOT / inputs.HONSHU_PACKET).write_text(csv_text(packet, [lookup[k] for k in data["inquiries"]]))
    (inputs.ROOT / B_PACKET).write_text(csv_text([r for r in packet if r["stage"] == "corridors_b"]))
    for path, body in ((inputs.HONSHU_CORRIDORS_B, corridor), (inputs.HONSHU_LEDGER, data)):
        (inputs.ROOT / path).write_text(encode(inputs.stamped(path, body)) + "\n")


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step", choices=("ingest", "measure", "grow", "packet", "uncap", "corridors", "r2", "publish", "sweep")
    )
    parser.add_argument("--towns", action="store_true", help="include the northern extension during measure")
    args = parser.parse_args()
    step = args.step
    CACHE.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("SNOWRECON_DEM_CACHE", str(CACHE / "dem"))
    if step == "sweep":
        return save("sweep.json", inputs.cached_payload("docs/snowrecon_honshu_sweep.json")["rows"] + inputs.cached_payload("docs/snowrecon_honshu_belt_sweep.json")["rows"])
    check_sources()
    # The B helpers consult this process-local cached dictionary. Extend only during
    # this CLI run. The shared manifest and fitted policy remain untouched.
    if step in ("measure", "grow", "packet", "uncap"):
        climate.mesh()["sha256"].update(supplemental("G02-12"))
    if step == "uncap":
        check_files(a.read(B_PINS)["terrain"], Path(os.environ["SNOWRECON_DEM_CACHE"]))
        uncap()
        tail_rows()
        prepare_north()
    elif step == "corridors":
        corridors()
    elif step == "r2":
        save("corridors.json", northern_product())
    elif step == "measure":
        if not args.towns:
            parser.error("northern ledger requires measure --towns")
        measure(args.towns)
        assemble()
    elif step == "grow":
        grow()
        p1_index()
    else:
        {"ingest": ingest, "packet": packet, "publish": publish}[step]()


if __name__ == "__main__":
    main()
