"""Run 120. Grow measured cores using whole, unclaimed 2026 parcels only."""

import argparse, csv, hashlib, io, json, os, shutil
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations, zip_longest
from shapely.ops import polylabel
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh
import snowrecon_fewlot_niseko_ring as ring
import snowrecon_hb_discretion as hb
import snowrecon_tbar as tbar
from snowrecon_fewlot_niseko_ring import (
    b,
    bst,
    c,
    native,
    previous,
    inputs,
    require,
    view,
    fringe,
    ROOT,
)

PINS = {
    "fewlot": (
        "842185dcd84e4ffd0cde048795d2e6d54ef82c62",
        "fdbd2bc230e8af7005456b4e02ffb4cf049e1585a34368da1883ecdd454015bd",
    ),
    "discretion_sweep": (
        "81fc1cf39682408fb7c01ceafa47b0c52443fc0f",
        "5eda99a6c825d4c1c8812b09e7a2b385a73eba62237e9a45727c1420e0d35256",
    ),
}
AMX = ring.TOWNS[:5]
SPECIAL = "11a2741b6cfb"


def snapshot(name):
    _, sha = PINS[name]
    path = {"discretion_sweep": inputs.DISCRETION_SWEEP, "fewlot": inputs.FEWLOT}[name]
    raw = (ROOT / path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha, "snapshot drift")
    return json.loads(raw)


def screen(r):
    if r.get("coverage_ratio") != 1:
        return "incomplete"
    if (r.get("median") or 0) < 110 and min(
        r.get("graded_3m") or 0, r.get("graded_5m") or 0
    ) < 120:
        return "vertical"
    if r["gate"] not in ("return", "tbar"):
        return r["gate"]
    return "recheck"


def census(local, amx, prior):
    counts = {name: Counter() for name in [*prior["towns"], *AMX]}
    seeds = []
    for source, towns in [(local, prior["towns"]), (amx, AMX)]:
        for r in source["rows"]:
            if r["town"] not in towns or r["lot_count"] not in (2, 3):
                continue
            gate = screen(r)
            counts[r["town"]][gate] += 1
            if gate == "recheck":
                require(source is local, "new AMX seed needs pending_moj growth")
                seeds.append(r)

    def distance(r):
        return r["km"][
            "rusutsu" if r["town"] in ("伊達市", "豊浦町", "留寿都村") else "niseko"
        ]

    return counts, sorted(seeds, key=distance)


def space():
    require(shutil.disk_usage("/").free > 4 * 1024**3, "4 GiB disk floor")


def allowed(url):
    require(
        url.startswith(native.PREFIX)
        and url.endswith(".png")
        and native.KEY.fullmatch(url[len(native.PREFIX) : -4]),
        "network denied",
    )


class Budget(ring.Budget):
    def __init__(self, folder, limit):
        super().__init__(100000, folder)
        self.downloaded = set()
        self.cap = limit
        self.controls = set()
        self.network_bytes = 0

    def acquire(self, keys):
        ready = []
        for k in sorted(set(keys) - self.manifest.keys()):
            require(native.KEY.fullmatch(k), "key")
            path = view.native_path(k)
            if k not in self.controls and path.is_file() and path.stat().st_size:
                ready.append(k)
            elif (
                k not in self.controls
                and previous.cached(k).is_file()
                and previous.cached(k).stat().st_size
            ):
                path = previous.cached(k)
                self.manifest[k] = self.verified[k] = view.digest(path)
                self.paths[k] = path
            elif len(self.downloaded) < self.cap:
                self.downloaded.add(k)
                ready.append(k)
        for i in range(0, len(ready), 16):
            space()
            super().acquire(ready[i : i + 16])

    def cached_or_fetch(self, key):
        if key not in self.downloaded:
            return view.native_path(key).read_bytes()
        space()
        require(self.network_bytes + 4_000_000 <= 300_000_000, "download cap")
        raw = native.fetch(key)
        self.network_bytes += len(raw or b"")
        return raw


def archive(name, prior):
    meta = prior["towns"][name]
    path = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj")) / meta["archive"]
    pin = view.digest(path)
    require(pin == meta["sha256"], "archive pin")
    return {c.digest(g): (g, p, pin) for g, p in b.whole_lots(fringe.stream(path))}


def audit(base):
    import snowrecon_handoff_audit as check

    refs = [{k: p.get(k) for k in ("所在", "地番")} for _, p, _ in base]
    row = dict(
        parcel_count=len(base),
        parcels=refs,
        parcel_geometries=[sh.geometry.mapping(g) for g, _, _ in base],
    )
    with patch.dict(
        os.environ, SNOWRECON_MOJ_CACHE=os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj")
    ):
        matches, errors = check.match(row, check.archive((base[0][2], [row])))
    return refs if not errors and len(matches) == len(base) else []


def outcome(row):
    for mode in ("natural", "graded"):
        metrics = hb.terrain(dict(row, return_mode=mode))
        if any(x is None for x, _ in metrics.values()):
            continue
        result = hb.review(metrics, floor=row["floor"], other_gates=True)
        if result is None:
            return "pass", mode, None
        if result["tier"] == "discretion":
            yield_miss = mode, result["misses"][0]
            break
    else:
        return "return", None, None
    if (
        mode == "natural"
        and min(row.get(k) or 0 for k in ("relief_1a", "graded_3m", "graded_5m"))
        >= inputs.RETURN_MIN
    ):
        return "pass", "graded", None
    return "discretion", *yield_miss


def measure(row, base, idx, pistes, budget, prior, seed=False, diagnostic=False):
    name = row["town"]
    parts = [p[0] for p in base]
    g = sh.union_all(parts)
    crs = b.core.local_crs(g)
    local = b.core.to_metres(g, crs)
    row.update(ha=local.area / 10000, outline=c.digest(g), lot_count=len(base))
    if b.seam_overlap(parts, crs):
        return "geometry"
    budget.missing.clear()
    m, ev = c.measure(g, budget, graded=True)
    if not m:
        row.update(missing=sorted(budget.missing))
        return "pending"
    row.update(
        {
            k: m[k]
            for k in (
                "coverage_ratio",
                "dem1a_sha256",
                "relief_1a",
                "graded_3m",
                "graded_5m",
            )
        }
    )
    if m["coverage_ratio"] != 1 or not m["return_msr"]:
        return "coverage"
    row.update(
        median=m["return_msr"]["median"],
        p25=m["return_msr"]["p25"],
        steep=m["steep_msr"]["median"],
    )
    grid, dst, inside = (ev[k] for k in ("grid", "dst", "inside"))

    def point(index):
        y, x = np.unravel_index(index, grid.shape)
        return list(b.core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5))))

    low = point(np.where(inside, grid, np.inf).argmin())
    top = point(np.where(inside, grid, -np.inf).argmax())
    distance, road = b.access(low, idx[4])
    alt = b.access(low, b.scan.gsi_road_index(None), details=True)
    if alt and alt["distance_m"] < distance:
        distance, road = alt["distance_m"], alt["point"]

    def floor(source):
        return b.floor(
            name,
            low,
            region=prior["towns"][name]["region"],
            version="v1",
            source=source,
        )

    row.update(
        point=low,
        top=top,
        road_m=distance,
        floor=floor("G02-22"),
        both=floor("G02-12") == "pass",
        land=b.status(g, idx),
        ski_clear=not b.ski_overlap(g, pistes),
        forest_clear=len(b.filter_lots(parts, *idx[:2])[0]) == len(parts),
        station=bool(inside.any() and np.isfinite(grid[inside]).all()),
    )
    for ok, reason in [
        (row["station"], "station"),
        (diagnostic or row["land"] in ("none", "notice"), "land"),
        (row["ski_clear"], "ski"),
        (diagnostic or row["forest_clear"], "forest"),
        (distance <= 1000, "road"),
        (row["floor"] == "pass", "snow"),
    ]:
        if not ok:
            return reason
    lift = bst.lift_line(local, grid, dst, crs, road)
    row["tbar"] = bool(lift)
    if seed:
        line = bst.lift_line(local, grid, dst, crs, road, diagnose=True)
        row["bearing"] = line.get("line")
    track = ev.get("return_track") or ev.get("graded_5m_track")
    if track:
        row["track"] = track["geometry"]
    if not budget.reserve(c.tiles(bst.cat_window(road, top, crs)), 0):
        row.update(missing=sorted(budget.missing))
        return "pending"
    cat = bst.cat_route(road, top, crs)
    if not cat or not cat["feasible"]:
        return "cat"
    row.update(cat_km=cat["cat_route_km"], cat_grade=cat["max_grade"])
    if row["steep"] >= inputs.STEEP_LIMIT:
        row["warning"] = "steep terrain review"
        # No clearance without a mapped descent and cat route avoiding the slope.
        return "route_review"
    if diagnostic:
        return "terrain_only"
    if seed:
        return "seed"
    tier, mode, miss = outcome(row)
    if not mode:
        return tier
    refs = audit(base)
    if not refs:
        return "audit"
    needs = fringe.resume.needs(
        mode == "natural", bool(lift), None, name in b.VERIFY_TOWNS
    )
    if row["both"]:
        needs.remove("mesh_src=G02-22")
    if miss:
        needs.append("discretion")
    row.update(
        id=row["outline"][:12],
        mode=mode,
        miss=miss,
        needs=needs,
        audit=True,
        refs=refs,
        members=[sh.geometry.mapping(p) for p in parts],
        cat_path=cat["path"],
        km={
            k: b.core.hav_km(low[::-1], v["point"][::-1])
            for k, v in prior["lifts"].items()
        },
    )
    return tier


def excluded(discretion):
    refs, hashes = view.claimed()
    for path in (
        inputs.BACKLOG_105,
        inputs.BACKLOG_106,
        inputs.SKITHROUGH_PREVIEW,
        inputs.RANKOSHI_RESUME,
        inputs.VIEW_CLEAR,
        inputs.LIFT_GROWTH,
        inputs.CANDIDATE_BOOK,
    ):

        def visit(d):
            if isinstance(d, list):
                for item in d:
                    visit(item)
            if isinstance(d, dict):
                if d.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in d:
                    hashes.add(c.digest(sh.geometry.shape(d)))
                    return
                for k, v in d.items():
                    if k in ("lots", "ski_lots", "rebuilt") and isinstance(v, list):
                        hashes.update(x for x in v if isinstance(x, str))
                    if k == "fingerprint" and isinstance(v, str):
                        hashes.add(v)
                    visit(v)

        visit(b.read(path))
    backlog = {r["fingerprint"] for r in b.read(inputs.BACKLOG_105)["rows"]}
    for r in b.read(inputs.CACHE_COMPLETE)["rows"]:
        if r["fingerprint"] in backlog:
            hashes.update(r["lots"])
    for r in discretion["rows"]:
        hashes.update(r["lots"])
    return refs, hashes


def overlap_metrics(lot, clip):
    """Widest local cross-section by maximum inscribed diameter, in the lot UTM."""
    crs = b.core.local_crs(lot)
    local = b.core.to_metres(clip, crs)
    # polylabel bounds the radius error by 0.5 mm. Use each disconnected part,
    # never a hull or bounding box that bridges unoccupied space.
    width = max(
        2 * polylabel(p, tolerance=0.0005).distance(p.boundary)
        for p in sh.get_parts(local)
        if p.area > 0
    )
    return dict(
        area_m2=local.area,
        pct=100 * local.area / b.core.to_metres(lot, crs).area,
        width_m=width,
        review=width <= hb.MARGIN,
    )


def overlaps(g, idx):
    """Intersect in source coordinates, dissolving repeated features per blocker."""
    layers = defaultdict(list)
    for source, tree in zip(("forest", "farmland"), idx[:2]):
        for i in tree.query(g):
            layers[source].append(tree.geometries[i])
    for i in idx[3].query(g):
        kind, _, geom = idx[2][i]
        if kind in ("OSM", "W09") or b.land.LEVELS.get(kind) in (
            "unknown",
            "blocked",
            "permit",
        ):
            layers[kind].append(geom)
    result = []
    for source, geoms in sorted(layers.items()):
        parts = [
            p for geom in geoms for p in sh.get_parts(g.intersection(geom)) if p.area
        ]
        if parts:
            clip = sh.union_all(parts)
            result.append(
                dict(
                    source=source,
                    geometry=sh.geometry.mapping(clip),
                    **overlap_metrics(g, clip),
                )
            )
    return result


def diagnostic_groups(seed):
    # Counterfactuals never feed the ranked sites, cost table or lookup packet.
    pool = sorted(seed["overlaps"])
    for n in (1, 2):
        for group in combinations(pool, n):
            yield list(group)


def variants(seed, lots, idx, pistes, banned):
    core = seed["lots"]
    shape = sh.union_all([lots[k][0] for k in core])
    crs = b.core.local_crs(shape)
    zone = shape.envelope.buffer(0.025)
    sh.prepare(zone)
    refs, hashes = banned
    # Report every direct graph neighbour before exclusions, including gaps
    # bridged by mapped strips. Only additions may be new to the backlog.
    near = shape.buffer(0.0006)
    around = core + sorted(
        k for k, (g, _, _) in lots.items() if k not in core and near.intersects(g)
    )
    direct = sorted(
        {
            around[j]
            for i, j in b.graph([lots[k][0] for k in around], idx[-1])
            if i < len(core) <= j
        }
    )
    seed["neighbors"] = {}
    seed["overlaps"] = {}
    for k in direct:
        g, p, _ = lots[k]
        if k in hashes or bst.parcel_keys(seed["town"], [p]) & refs:
            reason = "claimed"
        elif not b.filter_lots([g], *idx[:2])[0]:
            reason = "forest_or_farm"
        elif b.status(g, idx) not in ("none", "notice"):
            reason = "land"
        elif b.ski_overlap(g, pistes):
            reason = "ski"
        elif b.core.to_metres(sh.union_all([shape, g]), crs).area > seed["ha"] * 30000:
            reason = "area"
        else:
            reason = "eligible"
        if reason in ("forest_or_farm", "land"):
            hits = overlaps(g, idx)
            require(hits, "missing overlap")
            seed["overlaps"][k] = hits
            if any(h["review"] for h in hits):
                reason = "overlap_review"
        seed["neighbors"][k] = reason
    nearby = [
        k
        for k, (g, p, _) in lots.items()
        if k not in hashes
        and k not in core
        and zone.intersects(g)
        and not bst.parcel_keys(seed["town"], [p]) & refs
    ]
    ok, _ = b.filter_lots([lots[k][0] for k in nearby], *idx[:2])
    keys = core + sorted(
        nearby[i]
        for i in ok
        if b.status(lots[nearby[i]][0], idx) in ("none", "notice")
        and not b.ski_overlap(lots[nearby[i]][0], pistes)
    )
    edges = defaultdict(set)
    for i, j in b.graph([lots[k][0] for k in keys], idx[-1]):
        edges[keys[i]].add(keys[j])
        edges[keys[j]].add(keys[i])
    coords = seed.get("track", {}).get("coordinates")
    summit = sh.Point(coords[0][:2] if coords else seed["top"])
    bearing = sh.LineString(seed["bearing"]) if seed["bearing"] else summit
    end, axis = [b.core.to_metres(g, crs) for g in (summit, bearing)]

    @lru_cache(None)
    def priority(k):
        g = b.core.to_metres(lots[k][0], crs)
        return (g.distance(end), g.distance(axis), k)

    groups = [()]
    cap = 2 if len(core) == 6 else 3
    for depth in range(cap):
        next_groups = {
            tuple(sorted((*group, k)))
            for group in groups
            for i in (*core, *group)
            for k in edges[i]
            if k not in core and k not in group
        }
        groups = []
        for group in sorted(next_groups, key=lambda x: sorted(map(priority, x))):
            g = sh.union_all([shape] + [lots[k][0] for k in group])
            if b.core.to_metres(g, crs).area <= 3 * seed["ha"] * 10000:
                groups.append(group)
        if not depth:
            require(
                {k for k, v in seed["neighbors"].items() if v == "eligible"}
                == {g[0] for g in groups},
                "adjacency",
            )
        yield groups


class RayCache:
    """Keep the native lattice. Use only cached lower-resolution ray samples."""

    def __init__(self):
        self.pins = {}

    @lru_cache(256)
    def tile(self, z, x, y):
        require(z in (14, 15), "zoom")
        key = f"{z}-{x}-{y}.png"
        for root in (view.ORIGINAL, b.routes.CACHE):
            path = root / key
            if path.is_file() and path.stat().st_size:
                self.pins[key] = view.digest(path)
                return b.core.read_tile(path, japan=True)
        self.pins[key] = "missing"
        return None


def run(folder, limit):
    require(
        (
            tbar.TBAR_MIN_LEN,
            tbar.TBAR_MAX_LEN,
            tbar.TBAR_MIN_GAIN,
            tbar.TBAR_MIN_AVG,
            tbar.TBAR_MAX_AVG,
            tbar.TBAR_MAX_PITCH,
            tbar.TBAR_MAX_CROSS,
        )
        == (300, 1200, 80, 8, 27, 30, 8),
        "lift thresholds",
    )
    space()
    prior = b.read(inputs.VIEW_FIRST)
    amx = b.read(inputs.RING115)
    sweep = snapshot("discretion_sweep")
    counts, seeds = census(snapshot("fewlot"), amx, prior)
    seeds.insert(0, next(r for r in sweep["rows"] if r["id"][:12] == SPECIAL))
    banned = excluded(sweep)
    budget = Budget(folder, limit)
    budget.controls = set(amx["controls"])
    terrain = RayCache()
    targets = {k: v["point"] for k, v in prior["targets"].items()}
    report = dict(
        shapes={},
        targets=targets,
        coarse=terrain.pins,
        pins=PINS,
        census=counts,
        seeds=[],
        variants=[],
        diagnostics=[],
        untested=[],
        manifest=budget.manifest,
    )
    with (
        patch.object(b.core, "transformer", lru_cache(32)(b.core.transformer)),
        patch.object(view, "space", space),
        patch.object(native, "allowed", allowed),
        native.guarded(),
    ):
        budget.acquire(budget.controls)
        require(
            len(budget.controls) == 3
            and all(
                budget.verified.get(k) == amx["manifest"][k] for k in budget.controls
            ),
            "preflight",
        )
        with patch.object(ring, "TOWNS", [r["town"] for r in seeds]):
            idx, pistes, roads, pins = ring.layers(ring.boundaries())
        require(pins == prior["roads"], "road pins")
        with (
            patch.object(b.lidar, "load", budget.load),
            patch.object(b.scan, "gsi_road_index", lambda *a, **k: roads[1]),
        ):
            seen = set()
            for source in seeds:
                space()
                name = source["town"]
                print("Restoring", name, flush=True)
                lots = archive(name, prior)
                seed = dict(town=name, lots=source["lots"], id=source["outline"][:12])
                report["seeds"].append(seed)
                seed["gate"] = measure(
                    seed,
                    [lots[k] for k in seed["lots"]],
                    idx,
                    pistes,
                    budget,
                    prior,
                    True,
                )
                print(name, seed["gate"], seed.get("graded_5m"), flush=True)
                require(seed["outline"] == source["outline"], "identity")
                if seed["gate"] != "seed":
                    continue
                require(
                    seed["graded_5m"]
                    == (
                        source["graded"][1]
                        if seed["id"] == SPECIAL
                        else source["graded_5m"]
                    ),
                    "return drift",
                )
                groups = list(variants(seed, lots, idx, pistes, banned))
                print("choices", list(map(len, groups)), flush=True)
                for k in seed["neighbors"]:
                    report["shapes"][k] = sh.geometry.mapping(lots[k][0])
                if seed["id"] == SPECIAL:
                    for added in diagnostic_groups(seed):
                        keys = seed["lots"] + added
                        review = any(
                            seed["neighbors"][k] == "overlap_review" for k in added
                        )
                        row = dict(
                            town=name,
                            seed=seed["id"],
                            lots=keys,
                            hold="overlap_review" if review else "restricted_overlap",
                        )
                        row["gate"] = measure(
                            row,
                            [lots[k] for k in keys],
                            idx,
                            pistes,
                            budget,
                            prior,
                            diagnostic=True,
                        )
                        print(
                            "Diagnostic",
                            len(keys),
                            row["gate"],
                            row.get("graded_5m"),
                            flush=True,
                        )
                        report["diagnostics"].append(row)

                attempted = 0
                for trio in zip_longest(*groups):
                    for group in trio:
                        if not group:
                            continue
                        keys = seed["lots"] + list(group)
                        if tuple(sorted(keys)) in seen:
                            continue
                        seen.add(tuple(sorted(keys)))
                        if attempted >= 25:
                            report["untested"].append(
                                dict(
                                    seed=seed["id"], lots=keys, reason="25-variant cap"
                                )
                            )
                            for k in group:
                                report["shapes"][k] = sh.geometry.mapping(lots[k][0])
                            continue
                        attempted += 1
                        r = dict(town=name, lots=keys, seed=seed["id"])
                        r["gate"] = measure(
                            r, [lots[k] for k in keys], idx, pistes, budget, prior
                        )
                        print(
                            name,
                            attempted,
                            len(keys),
                            r["gate"],
                            r.get("graded_5m"),
                            r.get("tbar"),
                            flush=True,
                        )
                        report["variants"].append(r)
                for row in [seed] + [
                    q for q in report["variants"] if q["seed"] == seed["id"]
                ]:
                    for k in row["lots"]:
                        report["shapes"][k] = sh.geometry.mapping(lots[k][0])
                    if row.get("coverage_ratio") == 1:
                        g = sh.union_all([lots[k][0] for k in row["lots"]])

                        def load(x, y, z):
                            if f"{z}/{x}/{y}" in budget.verified:
                                return budget.load(x, y, z)

                        row["view"] = previous.viewpoints(g, load, terrain, targets)
                print("Rays complete", name, flush=True)
    report.update(
        downloaded=sorted(budget.downloaded),
        network_bytes=budget.network_bytes,
        peak_bytes=budget.peak,
        controls=sorted(budget.controls),
    )
    report["cost"] = cost(report)
    report["sites"] = sorted(
        (r for r in report["variants"] if r["gate"] in ("pass", "discretion")), key=rank
    )
    report["queue"] = [r["missing"] for r in report["variants"] if r.get("missing")]
    return report


def rank(r):
    return (
        r["lot_count"],
        len(r["needs"]),
        *(
            x not in r["view"]["clear"]
            for x in ("yotei", "niseko", "rusutsu", "furano")
        ),
        not r["both"],
        min(r["km"].values()),
        100 * r["cat_km"] / r["relief_1a"],
        r["road_m"],
    )


def vertical(r):
    return max(r["median"], min(r.get("graded_3m") or 0, r.get("graded_5m") or 0))


def cost(report):
    table = []
    for seed in report["seeds"]:
        for n in range(3, 9 if seed["id"] == SPECIAL else 7):
            group = [
                r
                for r in [seed, *report["variants"]]
                if r["lot_count"] == n
                and r.get("seed", r.get("id")) == seed["id"]
                and "median" in r
            ]
            best = max(group, key=vertical, default=None)
            table.append(
                dict(
                    seed=seed["id"],
                    lot_count=n,
                    measured=len(group),
                    best=best["outline"] if best else None,
                    vertical=vertical(best) if best else None,
                )
            )
    return table


def packet(data):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["lot_count", "outline", "town", "所在", "地番", "needs"])
    for r in data["sites"]:
        if r["gate"] == "pass" and r["audit"]:
            for ref in r["refs"]:
                writer.writerow(
                    [
                        r["lot_count"],
                        r["outline"],
                        r["town"],
                        ref["所在"],
                        ref["地番"],
                        "+".join(r["needs"]),
                    ]
                )
    return out.getvalue()


PENDING = "lot_count,outline,town,parcel_hash,archive,status\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-lots", type=int, choices=[4], default=4)
    parser.add_argument("--max-lots", type=int, choices=[6], default=6)
    parser.add_argument("--max-new-tiles", type=int, default=3500)
    args = parser.parse_args()
    require(3 <= args.max_new_tiles <= 3500, "tile cap")
    space()
    import tempfile

    scratch = os.getenv("SNOWRECON_SCRATCH")
    if scratch:
        Path(scratch).mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="midlot-") as folder:
        data = run(Path(folder), args.max_new_tiles)
    (ROOT / inputs.NISEKO_MIDLOT_PACKET).write_text(packet(data))
    (ROOT / inputs.NISEKO_MIDLOT_PENDING).write_text(PENDING)
    (ROOT / inputs.NISEKO_MIDLOT).write_text(
        fringe.encode(inputs.stamped(inputs.NISEKO_MIDLOT, data))
    )
    print(
        len(data["seeds"]),
        "seeds",
        len(data["variants"]),
        "variants",
        len(data["sites"]),
        "sites",
    )


if __name__ == "__main__":
    main()
