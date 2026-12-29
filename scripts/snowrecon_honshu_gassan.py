"""Independent Gassan rescue and deep-snow replay. Read the frozen ledger without mutating it."""

import argparse
import hashlib
import math
import os
import struct
from collections import Counter
from functools import lru_cache
from pathlib import Path
import numpy as np
import shapely as sh
from scipy import ndimage as ndi
import snowrecon_honshu_corridors as c

b = c.belt
core = c.core
read, save = c.read, c.save
ROOT = Path(os.getenv("GASSAN_CACHE", ".scan/gassan"))
D = ROOT / "inputs"
CODES = ("06322", "06365", "06203", "05210")
MIN_SNOW = 236.4
PINS = Path("scripts/snowrecon_honshu_gassan_sources.json")
OUT = Path("docs/snowrecon_honshu_gassan.json")
KEY = "d36661ac481e069ed3ee8f1741c9a420d633e316309fde0fb0aec24f0dd1f7c4"
SEEDS = {"5b07e37bf4": 23, "aad1d23a28": 22, "a716c558e5": 11}


def configure():
    c.DIR = b.CACHE = D
    c.WORK = ROOT
    b.CODES = CODES
    b.PREFS = ("05", "06")
    b.region = lambda code: "tohoku"
    b.depth_table = depths
    os.environ["SNOWRECON_DEM_CACHE"] = str(D.resolve())


def depths(cells, edition):
    c.climate.CACHE = D
    hashes = {m: c.digest(D / f"{edition}_{m}-jgd_GML.zip") for m in {k[:4] for k in cells}}

    return c.climate.load_mesh(set(cells), hashes, source=edition)


def discovery():
    from unittest.mock import patch

    for pref in b.PREFS:
        b.seeds(pref)
    if not (D / "06322.road").exists():
        b.roads("tohoku")
    with patch.object(c, "floor", lambda _: MIN_SNOW):
        c.download_screens(CODES)
        for code in CODES:
            c.discover(code)


@lru_cache(2)
def forest(pref):
    # #188's pinned EPSG:6678 index of public subcompartments, never serialized here.
    parts = []
    flags = []
    with (D / (pref + ".gis")).open("rb") as f:
        while header := f.read(5):
            n, flag = struct.unpack("<I?", header)
            parts.append(f.read(n))
            flags.append(flag)
    return sh.STRtree(sh.from_wkb(parts)), np.asarray(flags)


def national(pref, g, detail=False):
    tree, contracts = forest(pref)
    parcel = core.to_metres(g, 6678)
    distance = parcel.distance(tree.geometries[tree.nearest(parcel)])
    ids = tree.query(parcel, predicate="dwithin", distance=10)
    result = dict(
        clear10=distance >= 10 and not len(ids),
        boundary_m=float(distance),
        contract_10m=bool(contracts[ids].any()),
    )
    if detail:
        hit = parcel.intersection(sh.union_all(tree.geometries[ids]))
        lo = hi = 0.0
        if hit.area:
            hi = float(np.ptp(np.array(parcel.bounds).reshape(2, 2), axis=0).max())
            while hi - lo > 0.000001:
                m = (lo + hi) / 2
                if parcel.buffer(-m).intersects(hit):
                    lo = m
                else:
                    hi = m
        result.update(
            overlap_m2=hit.area, remaining_m2=parcel.difference(hit).area, depth_lower_m=lo, depth_upper_m=hi
        )
    return result


@lru_cache(1)
def ledger_seeds():
    data = read(ROOT / "ledger.json")
    keys = {r["key"] for r in data["rows"] + data["alternatives"]}
    return {
        r["key"][:10]: r
        for r in read(ROOT / "r1.json")["rows"] + data["rows"]
        if r["key"] in keys
        and r["code"] == "06322"
        and (r["key"][:10] in SEEDS or r["key"] == KEY)
        and r.get("parcels")
    }


def identity(p):
    return p["所在"], p["地番"]


@lru_cache(1)
def town(code):
    labels, tree = c.lots(code)
    return labels, tree, {identity(p): i for i, p in enumerate(labels)}


def original():
    labels, tree, idx = town("06322")
    seed = ledger_seeds()[KEY[:10]]
    gs = [tree.geometries[idx[identity(p)]] for p in seed["parcels"]]
    for p, g in zip(seed["parcels"], gs):
        if not g.equals(sh.geometry.shape(p["geometry"])):
            raise ValueError("ledger geometry drift")
    return seed, gs


def extensions():
    labels, tree, idx = town("06322")
    seeds = ledger_seeds()
    attempts = []
    for prefix, count in SEEDS.items():
        seed = seeds[prefix]
        ids = [idx[identity(p)] for p in seed["parcels"]]
        g = sh.union_all(tree.geometries[ids])
        mask = c.batch.scan.zone(g, 2200)
        crs = core.local_crs(g)
        matches = []
        for i in sorted(tree.query(g, predicate="touches")):
            h = tree.geometries[i]
            if h.geom_type != "Polygon" or not mask.covers(h) or not b.swarm.edges(g, h):
                continue
            if core.to_metres(h, crs).area < 1000 or core.to_metres(h.intersection(g), crs).length < 10:
                continue
            matches.append((prefix, ids + [int(i)]))
        if len(matches) != count:
            raise ValueError((prefix, len(matches), count))
        attempts.extend(matches)
    return attempts


@lru_cache(None)
def lot(code, i):
    labels, tree, _ = town(code)
    g = tree.geometries[i]
    pref = code[:2]
    metric = core.to_metres([g], b.projected(pref))
    nat, farm, protected, plan = [
        bool(b.has_overlap(c.index(pref, k), metric)[0]) for k in ("08", "06", "10", "09")
    ]
    land = c.batch.status(g, b.land_layers(pref))
    return dict(
        **labels[i],
        area_m2=metric[0].area,
        protected=protected,
        national=nat,
        farm=farm,
        private_plan=plan,
        land=land,
        forest=national(pref, g),
    )


def measure(code, ids):
    labels, tree, _ = town(code)
    row, stop = c.check_lots(code, labels, tree, ids)
    if stop:
        return dict(first_stop=stop, tier="fail")
    c.evaluate([row])
    return {
        k: v
        for k, v in row.items()
        if k not in ("parcels", "tile_sha256", "tile_ids", "site", "origin", "stage")
    }


def assess(code, ids):
    lots = [lot(code, i) for i in ids]
    stop = None
    if any(p["national"] for p in lots):
        stop = "national"
    elif any(p["farm"] for p in lots):
        stop = "farm"
    elif lots[0]["protected"]:
        stop = "protected_base"
    elif any(p["land"] not in ("none", "notice") for p in lots):
        stop = "land"
    elif any(not p["forest"]["clear10"] for p in lots):
        stop = "national_10m"
    else:
        order = sorted(ids, key=lambda i: lot(code, i)["protected"])
        if (
            sh.union_all(
                [town(code)[1].geometries[i] for i in order if not lot(code, i)["protected"]]
            ).geom_type
            != "Polygon"
        ):
            stop = "disconnected_base"
    verdict = dict(first_stop=stop, tier="fail") if stop else measure(code, order)
    return dict(lots=lots, result=verdict)


def recheck():
    attempts = []
    for prefix, ids in extensions():
        r = assess("06322", ids)
        attempts.append(dict(seed=ledger_seeds()[prefix]["key"], **r))
        print(len(attempts), r["lots"][-1]["land"], r["result"]["first_stop"], flush=True)
    return attempts


WIDTH = 12
MAX_LOTS = 10


def beam(starts, adj, eligible, score, limit):
    paths = [(i,) for i in starts]
    for _ in range(limit):
        if not paths:
            break
        next_paths = {}
        for path in sorted(paths, key=lambda p: (-sum(score[i] for i in p), p))[:WIDTH]:
            yield path
            for i in sorted(adj[path[-1]]):
                if i not in path and eligible[i]:
                    next_paths.setdefault((frozenset(path + (i,)), i), path + (i,))
        paths = next_paths.values()


def growth(seed, gs):
    labels, tree, idx = town("06322")
    low = sh.Point(seed["low"])
    old = [idx[identity(p)] for p in seed["parcels"]]
    local = core.local_crs(low)
    centre = core.to_metres(low, local)
    ids = old + sorted(set(tree.query(c.batch.scan.zone(low, 301), predicate="intersects").tolist()) - set(old))
    shapes = tree.geometries[ids]
    metric = core.to_metres(shapes, local)
    adj = b.links(shapes, metric)
    ok = np.zeros(len(ids), bool)
    attempts = {}
    for i, j in enumerate(ids[2:], 2):
        dist = centre.distance(metric[i])
        if dist > 300:
            continue
        p = lot("06322", j)
        reason = next(
            (
                reason
                for bad, reason in [
                    (shapes[i].geom_type != "Polygon" or metric[i].area < 1000, "geometry_or_area"),
                    (p["national"], "national"),
                    (p["protected"], "protected_base"),
                    (p["farm"], "farm"),
                    (not p["forest"]["clear10"], "national_10m"),
                    (p["land"] not in ("none", "notice"), "land"),
                    (not b.borders("06")[1]["06322"].covers(shapes[i]), "municipality"),
                ]
                if bad
            ),
            None,
        )
        ok[i] = not reason
        attempts[i] = dict(lot=p, distance_m=dist, first_stop=reason or "no_connected_cover")
    paths = {}
    for path in beam([i for i in adj[0] | adj[1] if ok[i]], adj, ok, sh.area(metric), MAX_LOTS - 2):
        paths.setdefault(path[-1], path)
    for i, path in paths.items():
        trial = attempts[i]
        trial["chain"] = [labels[ids[j]] for j in path]
        r = measure("06322", [old[0]] + [ids[j] for j in path] + [old[1]])
        trial["measurement"] = r
        trial["first_stop"] = r["first_stop"]
        if r.get("low"):
            pt = sh.Point(r["low"])
            trial["low_distance_m"] = centre.distance(core.to_metres(pt, local))
            if not shapes[i].covers(pt):
                trial["first_stop"] = "low_outside_added_lot"
            elif trial["low_distance_m"] > 300:
                trial["first_stop"] = "low_beyond_300m"
            elif 0 not in adj[path[0]]:
                trial["first_stop"] = "disconnected_base"
            else:
                trial["first_stop"] = "national_10m_through"
    return list(attempts.values())


def deep(record, code):
    _, tree, _ = town(code)
    low = sh.Point(record["low"])
    bases = tree.query(low, predicate="within")
    pixels = np.asarray(record["pixels"])
    x, y = pixels.T
    points = sh.points(*c.xy((x + 0.5) / 256, (y + 0.5) / 256))
    record = {k: v for k, v in record.items() if k != "pixels"}
    covers = record["covers"] = []
    if not len(bases):
        return dict(record, first_stop="no_low_lot")
    cells, lots = tree.query(points, predicate="covered_by")
    ids, hits = np.unique(lots, return_counts=True)
    gs = tree.geometries[ids]
    metric = core.to_metres(gs, core.local_crs(low))
    ok = (sh.area(metric) >= 1000) & (sh.get_type_id(gs) == 3)
    starts = np.flatnonzero(ok & np.isin(ids, bases)).tolist()
    if not starts:
        return dict(record, first_stop="base_size")
    z = np.array([c.screen_tile(int(a // 256), int(d // 256))[d % 256, a % 256] for a, d in pixels])
    start = int(z.argmin())
    if not points[start].equals(low):
        raise ValueError("corridor low")
    if not np.any(z[cells] - z[start] >= c.MIN_SPAN):
        return dict(record, first_stop="no_high_lot")
    x, y = x - x.min(), y - y.min()
    seen = set()
    for path in beam(starts, b.links(gs, metric), ok, hits, MAX_LOTS):
        if any(s.issubset(path) for s in seen):
            continue
        chosen = ids[list(path)]
        a = cells[np.isin(lots, chosen)]
        mask = np.zeros((y.max() + 1, x.max() + 1), bool)
        mask[y[a], x[a]] = True
        groups, _ = ndi.label(mask)
        group = groups[y[start], x[start]]
        if group and z[groups[y, x] == group].max() - z[start] >= c.MIN_SPAN:
            seen.add(frozenset(path))
            covers.append(assess(code, chosen.tolist()))
            if len(covers) == WIDTH:
                break
    return dict(record, first_stop=None if covers else "no_connected_cover")


def deep_search():
    results = {}
    for code in CODES:
        records = [deep(r, code) for r in read(ROOT / (code + ".paths"))]
        results[code] = dict(cells=len(read(ROOT / (code + ".screen"))[0]), corridors=records)
        print(code, Counter(r["first_stop"] for r in records), flush=True)
    return results


def runout(gs, low):
    """Test a four-neighbour DEM1A route. Every edge must stay inside and off national forest."""
    from collections import deque

    g = sh.union_all(gs)
    crs = core.local_crs(g)
    local, base = core.to_metres([g, gs[0]], crs)
    tree, _ = forest("06")
    forest_parts = tree.geometries[tree.query(core.to_metres(g, 6678), predicate="intersects")]
    exclusion = core.to_metres(core.from_metres(sh.union_all(forest_parts), 6678), crs)
    grid, dst, inside = c.lidar.resample(g, *b.surface(g, 17)[:2], 3)
    slopes = np.degrees(np.arctan(np.hypot(*np.gradient(grid, 3))))
    start = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)

    def point(p):
        return dst * (p[1] + 0.5, p[0] + 0.5)

    if not np.allclose(point(start), core.to_metres(sh.Point(low), crs).coords[0], rtol=0, atol=0.001):
        raise ValueError("low drift")
    allowed = inside & (slopes <= 25)
    yy, xx = np.indices(grid.shape)
    on_base = sh.contains_xy(base, *(dst * (xx + 0.5, yy + 0.5)))
    result = dict(
        requires_policy="ski_through_runout",
        tier="diagnostic",
        low_m=float(grid[start]),
        low_slope_deg=float(slopes[start]),
        base_min_m=float(grid[inside & on_base].min()),
        first_stop="no_25deg_line",
        line=None,
    )
    if not allowed[start]:
        return result
    sh.prepare(local)
    sh.prepare(exclusion)
    sh.prepare(base)
    queue = deque([start])
    prev = {start: None}
    while queue:
        u = queue.popleft()
        if base.contains(sh.Point(point(u))):
            path = []
            while u is not None:
                path.append(u)
                u = prev[u]
            path.reverse()
            line = sh.LineString(list(map(point, path)))
            if not local.covers(line) or exclusion.intersects(line):
                raise ValueError("route geometry")
            result.update(
                first_stop="policy",
                line=dict(
                    length_m=line.length,
                    ascent_m=float(np.maximum(0, np.diff([grid[p] for p in path])).sum()),
                    max_slope_deg=float(max(slopes[p] for p in path)),
                    national_free=True,
                    end=list(core.from_metres(sh.Point(point(path[-1])), crs).coords[0]),
                ),
            )
            break
        y, x = u
        for v in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if (
                not (0 <= v[0] < grid.shape[0] and 0 <= v[1] < grid.shape[1])
                or v in prev
                or not allowed[v]
                or abs(grid[u] - grid[v]) > 3 * math.tan(math.radians(25))
            ):
                continue
            edge = sh.LineString([point(u), point(v)])
            if local.covers(edge) and not exclusion.intersects(edge):
                prev[v] = u
                queue.append(v)
    result["reachable_cells"] = len(prev)
    return result


def rescue():
    code = "06322"
    s, gs = original()
    _, _, idx = town(code)
    ids = [idx[identity(p)] for p in s["parcels"]]
    facts = []
    for i, g in zip(ids, gs):
        p = lot(code, i)
        key = b.fingerprint(code, [p])
        facts.append(
            dict(
                p,
                forest=national("06", g, True),
                ledger_forest=s["kokuyu2025"][key],
                a45_m2=s["a13_08_sliver"][key]["a45_m2"],
                contains_low=g.covers(sh.Point(s["low"])),
            )
        )
    pair = measure(code, ids)
    base = measure(code, ids[:1])
    route = runout(gs, s["low"])
    return dict(lots=facts, pair=pair, base_only=base, runout=route)


def replacements(trials):
    _, tree, idx = town("06322")
    s = ledger_seeds()[KEY[:10]]
    through = idx[identity(s["parcels"][1])]
    results = []
    for t in trials:
        if t["first_stop"] != "disconnected_base":
            continue
        ids = [idx[identity(p)] for p in t["chain"]]
        r = measure("06322", ids + [through])
        results.append(
            dict(
                base=t["chain"],
                through=identity(s["parcels"][1])[1],
                measurement=r,
                first_stop="national_10m_through",
                tier="fail",
            )
        )
    return results


def low_heights(trials):
    # Verify the DEM1A minimum on the new base against the original low, independent of area growth.
    _, tree, idx = town("06322")
    _, gs = original()
    result = {}
    for t in trials:
        m = t["measurement"]
        base = sh.union_all([tree.geometries[idx[identity(p)]] for p in t["base"]])
        g = sh.union_all([base, gs[1]])
        grid, dst, inside = c.lidar.resample(g, *b.surface(g, 17)[:2], 3)
        y, x = np.unravel_index(np.where(inside, grid, np.inf).argmin(), grid.shape)
        pt = core.from_metres(sh.Point(dst * (x + 0.5, y + 0.5)), core.local_crs(g))
        require(base.covers(pt) and pt.equals(sh.Point(m["low"])), "replacement low")
        result[m["key"]] = float(grid[y, x])
    return result


def setback(trials, margin=10):
    """Diagnostic only. The eroded use area is neither a cadastral parcel nor a change in eligibility."""
    code = "06322"
    labels, tree, idx = town(code)
    _, gs = original()
    protected = core.to_metres(gs[1], 6678)
    national_tree, _ = forest("06")
    nearby = national_tree.query(protected, predicate="dwithin", distance=11)
    exclusion = sh.union_all(national_tree.geometries[nearby])
    # Circumscribe the round joins so no chord dips inside 10 m.
    trimmed = protected.difference(exclusion.buffer(margin + 0.01, quad_segs=64) if margin else exclusion)
    if trimmed.distance(exclusion) < margin - 1e-7:
        raise ValueError("setback")
    clipped = core.from_metres(trimmed, 6678)
    result = []
    for t in trials:
        ids = [idx[identity(p)] for p in t["base"]] + [idx[identity(ledger_seeds()[KEY[:10]]["parcels"][1])]]
        row, stop = c.check_lots(code, labels, tree, ids)
        if stop:
            raise ValueError(stop)
        row["parcels"][-1]["geometry"] = sh.geometry.mapping(clipped)
        use = b.union(row["parcels"])
        if use.geom_type != "Polygon":
            raise ValueError("disconnected use area")
        c.evaluate([row])
        result.append(
            dict(
                key=row["key"],
                tier="diagnostic",
                **{
                    k: row[k]
                    for k in (
                        "low",
                        "relief_m",
                        "return_m",
                        "road_m",
                        "steep_m",
                        "dem",
                        "robustness",
                        "snow_g02_22_cm",
                    )
                },
                low_on_base=bool(row["gates"]["G2"]),
            )
        )
    return dict(remaining_m2=trimmed.area, distance_m=trimmed.distance(exclusion), tests=result)


STAGES = ("heights", "rescue", "growth", "replacements", "subtract", "setback", "attempts", "deep")


def scan():
    discovery()
    save(ROOT / "attempts", recheck())
    save(ROOT / "rescue", rescue())
    trials = growth(*original())
    save(ROOT / "growth", trials)
    swaps = replacements(trials)
    save(ROOT / "replacements", swaps)
    save(ROOT / "heights", low_heights(swaps))
    save(ROOT / "subtract", setback(swaps, 0))
    save(ROOT / "setback", setback(swaps))
    save(ROOT / "deep", deep_search())


def tile_inventory(stages):
    """Recover the DEM inventory from each measured assembly, including failed terrain."""
    keys = c.screens(CODES)

    def add(parts, r):
        if "key" not in r:
            return
        code = r["code"]
        if b.fingerprint(code, parts) != r["key"]:
            raise ValueError("lot identity")
        _, tree, idx = town(code)
        g = sh.union_all([tree.geometries[idx[identity(p)]] for p in parts])
        keys.update((z, x, y) for z in (15, 17) for x, y in b.tiles(g, z))

    s = stages["rescue"]
    add(s["lots"], s["pair"])
    add(s["lots"][:1], s["base_only"])
    for t in stages["growth"]:
        if "chain" in t:
            add(s["lots"] + t["chain"], t["measurement"])
    for t in stages["replacements"]:
        add(t["base"] + s["lots"][1:], t["measurement"])
    for t in stages["attempts"]:
        add(t["lots"], t["result"])
    for v in stages["deep"].values():
        for corridor in v["corridors"]:
            for t in corridor["covers"]:
                add(t["lots"], t["result"])
    return {c.tile_name(k) for k in keys}


def inventory():
    names = tile_inventory({k: read(ROOT / k) for k in STAGES})
    names.update(["tohoku.pbf", "tohoku.ski", "tohoku.roads", "W01-14.zip", "W09-05.zip"])
    for code in CODES:
        names.update((code + ".lots", code + ".road"))
        names.add(next(D.glob(code + "-*-2026.zip")).name)
    for p in ("05", "06"):
        names.update([p + ".gis", p + ".zip", p + ".seeds", f"N03-20260101_{p}_GML.zip"])
        names.update(f"A{i}-15_{p}_GML.zip" for i in (10, 11, 12, 13, 15))
    meshes = {m[:4] for code in CODES for m in c.cell_codes(b.borders(code[:2])[1][code])}
    names.update(f"G02-{year}_{m}-jgd_GML.zip" for year in (12, 22) for m in meshes)
    local = ["ledger.json", "r1.json", *STAGES] + [
        code + suffix for code in CODES for suffix in (".paths", ".screen")
    ]
    local.extend(p.name for p in ROOT.glob("0[56]-*.wkb"))
    return {
        str(p.relative_to(ROOT)): c.digest(p)
        for p in [*(D / n for n in sorted(names)), *(ROOT / k for k in sorted(local))]
    }


def funnel(deep):
    records = [r for v in deep.values() for r in v["corridors"]]
    covers = [t for r in records for t in r["covers"]]
    stopped = [r["first_stop"] for r in records if not r["covers"]]
    measured = [t["result"] for t in covers]
    return dict(
        cells=sum(v["cells"] for v in deep.values()),
        corridors=len(records),
        covers=len(covers),
        first_stops=dict(Counter(stopped + [m["first_stop"] for m in measured])),
        tiers={k: sum(m["tier"] == k for m in measured) for k in ("pass", "discretion", "fail", "unverified")},
        measured=sum(bool(m.get("dem")) for m in measured),
    )


def build():
    data = {k: read(ROOT / k) for k in STAGES}
    attempts = data["attempts"]
    data.update(
        status="pending acceptance",
        registry="hold",
        parked="policy",
        discretion_margin_m=c.DISCRETION_MARGIN_M,
        forest_credit=read(ROOT / "ledger.json")["forest_credit"],
        floor_cm=MIN_SNOW,
        beam_width=WIDTH,
        max_lots=MAX_LOTS,
        funnel=funnel(data["deep"]),
        growth_stops=dict(Counter(t["first_stop"] for t in data["growth"])),
        replay_stops=dict(Counter(t["result"]["first_stop"] for t in attempts)),
        unique_replays=len({t["result"]["key"] for t in attempts}),
    )
    return data


def require(ok, field):
    if not ok:
        raise ValueError(field)


def check(data):
    """The payload is closed to this reviewed, zero-candidate run, including strings and nested keys."""
    require(
        set(data)
        == set(STAGES)
        | set(
            "status registry parked discretion_margin_m forest_credit floor_cm beam_width max_lots funnel growth_stops replay_stops unique_replays".split()
        ),
        "fields",
    )
    require(
        data["status"] == "pending acceptance"
        and data["registry"] == "hold"
        and data["discretion_margin_m"] == c.DISCRETION_MARGIN_M,
        "policy",
    )
    s = data["rescue"]
    pair = s["pair"]
    stats = pair["robustness"]
    require(
        pair["key"] == KEY
        and pair["dem"] == "DEM1A"
        and pair["gates"]["G2"] is False
        and (
            round(pair["relief_m"]),
            round(pair["return_m"]),
            round(stats["median_m"], 2),
            round(stats["p25_m"], 2),
            pair["snow_g02_22_cm"],
            round(pair["road_m"], 1),
        )
        == (252, 166, 151.21, 145.49, 251, 86.8),
        "ledger replay",
    )
    require(
        s["runout"]["tier"] == "diagnostic" and s["runout"]["requires_policy"] == "ski_through_runout", "runout"
    )
    require(
        len(data["attempts"]) == sum(SEEDS.values())
        and Counter(t["seed"][:10] for t in data["attempts"]) == SEEDS,
        "seed coverage",
    )
    require(set(data["deep"]) == set(CODES) and data["funnel"] == funnel(data["deep"]), "funnel")
    for t in data["attempts"]:
        m = t["result"]
        require(
            m["dem"]
            and m["key"] == b.fingerprint("06322", t["lots"])
            and t["lots"][-1]["land"] in ("none", "notice"),
            "attempt",
        )
    for t in data["growth"]:
        require(t["first_stop"] and t["first_stop"] != "unmeasured", "growth stop")
    for t in data["replacements"]:
        require(data["heights"][t["measurement"]["key"]] < s["runout"]["low_m"], "downslope")
        require(t["tier"] == "fail" and t["measurement"]["gates"]["G2"] is True, "through boundary")

    def walk(v):
        if isinstance(v, list):
            for e in v:
                walk(e)
        elif isinstance(v, dict):
            if "tier" in v:
                require(v["tier"] in ("fail", "unverified", "diagnostic"), "tier")
            if "gates" in v:
                require(
                    set(v) == c.ROW_FIELDS - {"parcels", "tile_sha256", "tile_ids", "site", "origin", "stage"},
                    "measurement fields",
                )
                replay = dict(v, gates=dict(v["gates"]))
                c.adjudicate(replay)
                require(replay == v, "adjudication")
            if "所在" in v:
                require(
                    set(v)
                    in ({"所在", "地番"}, LOT_KEYS, LOT_KEYS | {"contains_low", "ledger_forest", "a45_m2"}),
                    "parcel fields",
                )
            for e in v.values():
                walk(e)

    walk(data)
    require(
        hashlib.sha256(c.encode(data).encode()).hexdigest() == reviewed_sources()["payload_sha256"],
        "unreviewed payload",
    )
    require(c.packet_path(OUT).read_bytes() == c.packet([]).encode(), "registry packet")


LOT_KEYS = set("所在 地番 area_m2 protected national farm private_plan land forest".split())


def reviewed_sources():
    require(
        c.digest(PINS) == "f794a25e929f7caeb256d33390ac85f423b2d8e6a555907c00519bb4186fb09b", "source manifest"
    )
    return read(PINS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", action="store_true", help="Recompute private stages before publishing")
    args = parser.parse_args()
    configure()
    c.ALLOW_DOWNLOAD = False
    pins = reviewed_sources()["sha256"]
    if args.scan:
        for name, expected in pins.items():
            if name.startswith("inputs/") or name in ("ledger.json", "r1.json"):
                require(c.digest(ROOT / name) == expected, name)
        scan()
        require(inventory() == pins, "recomputed inputs")
    for name, expected in pins.items():
        require(c.digest(ROOT / name) == expected, name)
    data = build()
    c.packet_path(OUT).write_text(c.packet([]))
    check(data)
    save(OUT, c.batch.inputs.stamped(str(OUT), data))
    print(len(pins), "source and stage hashes", data["funnel"], data["replay_stops"])


if __name__ == "__main__":
    main()
