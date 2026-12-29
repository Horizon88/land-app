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
    deps = [d for d in inputs.dependencies(inputs.HONSHU_LEDGER) if d != inputs.HONSHU_PACKET]
    expected = inputs.stamp(deps, product=inputs.HONSHU_LEDGER)
    if (CACHE / "sources.json").exists():
        if load("sources.json") != expected:
            raise ValueError("Honshu inputs changed. Start a new external cache.")
    else:
        save("sources.json", expected)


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


def reserve(g):
    path = CACHE / "tiles.json"
    known = set(load(path.name)) if path.exists() else set()
    requested = known | tiles(g, 17)
    if len(requested) > LIMIT:
        return False
    if requested != known:
        save(path.name, sorted(requested))
    return True


def measure_lots(code, lots):
    """Collapse the connected base for B's low point and lift/vehicle diagnostics."""
    key = fingerprint(code, lots)
    filename = key + ".measurement"
    if (CACHE / filename).exists():
        return load(filename)
    g = union(lots)
    if not reserve(g):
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


def measure():
    recover_pool()
    hypotheses = []
    for code in sorted(b.TOWNS):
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
        passed=bool(ret["median"] >= 150 and ret["p25"] >= 140 and steep < 100),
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
    if relief is not None and relief >= 150 and not steep and ret is not None and ret >= 150:
        msr = robust(g)
    gates = {
        "G0": True,
        "G1": True,
        "G2": low_ok,
        "G3": bool(dem),
        "G4": None if relief is None else relief >= 150,
        "G5": None if steep is None else not steep,
        "G6": None if ret is None else ret >= 150,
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
    return 140 <= relief < 150 or (relief >= 150 and 120 <= (row["return_m"] or 0) < 150)


def lot_index(code):
    if code in b.TOWNS:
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


def additions(seed, labels, index):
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
                rejected["national" if f["kokuyu"] else "farm"] += 1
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
    save("p1.json", result)


def priority(row):
    return (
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


def csv_text(rows):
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
            writer.writerow((row["key"], rank, *label, p["area_m2"], row["lane"], CHECKS))
    return stream.getvalue()


def select_rows(rows):
    """Disjoint per lane. Preserve excluded measurements separately by fingerprint."""

    def order(r):
        return (
            r["first_stop"] != "registry",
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
    rows, alternatives = select_rows(candidates.values())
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
            dem1a_tiles=len(load("tiles.json")),
        ),
    )


def publish():
    """Cache-only output. CSV is a stamped companion, never a registry response."""
    data = load("packet.json")
    # Preserve r1's G02-12 diagnostics. The G02-22 replay in #169 gives 151 cm
    # for this shared base. Hold both configurations until normals are settled.
    held = {
        row["key"]
        for row in data["rows"]
        if row["code"] == "02210"
        and any((p["所在"], p["地番"]) == ("小国和古婦沢", "1-6") for p in row["parcels"])
    }
    data["packet"] = [key for key in data["packet"] if key not in held]
    ordered = [r for r in data["rows"] if r["key"] in data["packet"]]
    (inputs.ROOT / inputs.HONSHU_PACKET).write_text(csv_text(ordered))
    product = inputs.stamped(inputs.HONSHU_LEDGER, data)
    (inputs.ROOT / inputs.HONSHU_LEDGER).write_text(encode(product) + "\n")


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("ingest", "measure", "grow", "packet", "publish"))
    step = parser.parse_args().step
    CACHE.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("SNOWRECON_DEM_CACHE", str(CACHE / "dem"))
    check_sources()
    if step == "measure":
        measure()
        assemble()
    elif step == "grow":
        grow()
        p1_index()
    else:
        {"ingest": ingest, "packet": packet, "publish": publish}[step]()


if __name__ == "__main__":
    main()
