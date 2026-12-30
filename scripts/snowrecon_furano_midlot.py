"""Run 119. Grow full-coverage Furano AMX cores without changing policy."""

import argparse, csv, io, json, math, os, shutil, threading, urllib.request
from collections import Counter
from decimal import Decimal
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh
import snowrecon_fewlot_furano as m
import snowrecon_furano_followup as f
import snowrecon_route_layers as rl
from snowrecon_fewlot_furano import b, bst, c, inputs, fringe, require, view, native
from snowrecon_furano_followup import core, lidar, rule

CAP = 25
MB = 2**20
ROOT = inputs.ROOT
TEMP = Path("/tmp/sr119")
TOWNS = ("美瑛町", "上富良野町", "中富良野町", "南富良野町", "占冠村")
MODES = ("natural", "graded")


def space():
    require(shutil.disk_usage("/").free >= 4 * 2**30, "under 4 GiB free")


@contextmanager
def guard(ledger, previous=()):
    # Count response bodies, including repeated ranges. No host outside the two allowed sources.
    lock = threading.Lock()
    counters = Counter(
        bytes=sum(x["size"] for x in previous),
        amx=sum(x["size"] for x in previous if x["key"].startswith("bytes=")),
    )

    def allowed(url):
        space()
        require(url == m.URL or m.prev.GSI.fullmatch(url), "network denied")

    with native.guarded(), patch.object(view, "allowed", allowed), patch.object(view, "space", space):
        original = urllib.request.OpenerDirector.open

        def open_checked(self, req, *args, **kwargs):
            url = req if isinstance(req, str) else req.full_url
            allowed(url)
            amx = url == m.URL
            if amx:
                require(not isinstance(req, str) and req.get_header("Range"), "AMX range only")
            resp = original(self, req, *args, **kwargs)
            read = resp.read

            def measured(*a, **kw):
                raw = read(*a, **kw)
                with lock:
                    counters["bytes"] += len(raw)
                    if amx:
                        counters["amx"] += len(raw)
                    require(
                        counters["bytes"] <= 300 * MB and counters["amx"] <= 60 * MB, "transfer limit"
                    )
                    if raw:
                        ledger.append(
                            dict(
                                key=req.get_header("Range") if amx else url.split("/xyz/")[1],
                                size=len(raw),
                                sha256=m.sha(raw),
                            )
                        )
                return raw

            resp.read = measured
            return resp

        with patch.object(urllib.request.OpenerDirector, "open", open_checked):
            yield


def eligible(r):
    return (
        r.get("coverage_ratio") == 1
        and r["lot_count"] in (2, 3)
        and r["town"] in TOWNS
        and (
            (r.get("median") or 0) >= 110 or min(r.get("graded_3m") or 0, r.get("graded_5m") or 0) >= 120
        )
    )


def priority(r):
    return (r["version"], r["km"], -m.best(r), r["fingerprint"])


def union(keys, lots):
    return sh.union_all([lots[k] for k in keys])


def source_inventory(d, follow, external, report):
    archive = m.Archive()
    require(m.sha(archive.header) == d["header"], "AMX header")
    keys = [tuple(map(int, k.split("-")[1:])) for k, v in d["amx"].items() if v]

    def cached(xy):
        k = f"14-{xy[0]}-{xy[1]}"
        p = archive.root / k
        require(
            p.is_file() and (view.digest(p) if p.stat().st_size else None) == d["amx"][k], "AMX drift"
        )
        return p

    area = sh.union_all([b.cell(k) for k in d["cells"]])
    sh.prepare(area)
    with patch.object(archive, "tile", cached):
        lots, _ = m.assemble(archive, keys, area)
    mask = sh.box(*sh.total_bounds(list(lots.values()))).buffer(0.05)
    sh.prepare(mask)
    idx, pistes, rdcl, pins = m.layers(mask)
    require(pins == d["roads"], "roads")
    combined = list(idx)
    combined[4] = b.scan.combined_roads(idx[4], rdcl)
    # Preserve the exact exclusion inventory from Run 114 and exclude all later leads by interior overlap.
    existing = external + [r["base"] for r in follow["cards"]] + [b.read(inputs.CANDIDATE_BOOK)]
    towns, _ = m.inventory(d["cells"], lots, idx, pistes, m.excluded(existing))
    report.update(amx=d["amx"], header=d["header"], roads=pins)
    return lots, towns, idx, pistes, combined, rdcl


def finish_seed(r, g, roads, budget, cat):
    if r["gate"] != "return":
        return
    if r["steep"] >= inputs.STEEP_LIMIT:
        r["gate"] = "steep"
        return
    if not g.covers(sh.Point(r["low"])):
        r["gate"] = "station"
        return
    crs = core.local_crs(g)
    src = lidar.surface(g)
    require(src[2] == 1 and src[4] == r["dem1a_sha256"], "seed DEM")
    grid, dst, inside = lidar.resample(g, *src[:2], 3)
    y, x = np.unravel_index(np.where(inside, grid, -np.inf).argmax(), grid.shape)
    top = core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5)))
    dist, road = b.access(r["low"], roads)
    require(abs(dist - r["road_m"]) < 0.01 and dist <= 1000 and r["floor"] == "pass", "station drift")
    if not budget.reserve(c.tiles(bst.cat_window(road, top, crs)), 0):
        r.update(gate="coverage", missing=sorted(budget.missing))
        budget.missing.clear()
        return
    route = cat(tuple(road), tuple(top), crs)
    if not route or not route["feasible"]:
        r["gate"] = "cat"
        return
    diag = bst.lift_line(core.to_metres(g, crs), grid, dst, crs, road, diagnose=True)
    ev = {}
    if m.best(r) > r["median"]:
        graded = lidar.graded_multi(g, source=src, graded_within=g, evidence=ev)
        require(graded["graded_1a"] == m.best(r), "graded drift")
        start = ev["return_track"]["geometry"]["coordinates"][0][:2]
    else:
        lidar.diagnose(grid, inside, 3, evidence=ev)
        start = core.transformer(crs, 4326)(*rl.descent(grid, ev["return_mask"], dst)[0, :2])
    r.update(
        gate="eligible",
        cat_max_deg=route["max_grade"],
        cat_km=route["cat_route_km"],
        uphill=list(start),
        lift=diag,
    )


def options(seed, edges, lots):
    base = tuple(seed["lots"])
    g = union(base, lots)
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    point = core.to_metres(sh.Point(seed["uphill"]), crs)
    line = seed["lift"].get("line") if seed["lift"]["reason"] else None
    axis = core.to_metres(sh.LineString(line), crs) if line else None

    @lru_cache(None)
    def score(k):
        geom = core.to_metres(lots[k], crs)
        along = f.prior.growth.extension(geom, local, np.array(axis.coords)[:, :2].copy()) if axis else 0
        return point.distance(geom), along, geom.area

    # Index exact pair areas once per core, even when many options share a sliver.
    @lru_cache(None)
    def seam(a, b_key):
        pair = [lots[a], lots[b_key]]
        if b.seam_overlap(pair, crs):
            area = core.to_metres(pair[0].intersection(pair[1]), crs).area
            audit["overlaps"].append(dict(pair=[a, b_key], area_m2=area))
            return len(audit["overlaps"]) - 1

    audit = seed["growth"] = dict(
        generated=0,
        intermediate=0,
        added_area=0,
        seam=0,
        total_area=0,
        capped=0,
        selected=0,
        core_m2=local.area,
        overlaps=[],
        seam_lots=[],
        seam_rejections=[],
    )
    lot_index = {}
    groups = [base]
    pool = []
    for _ in range(3):
        groups = m.grow(groups, edges)
        valid = []
        for group in groups:
            audit["generated"] += 1
            extra = sorted(set(group) - set(base))
            if sum(score(k)[2] for k in extra) > 2.01 * local.area:
                audit["added_area"] += 1
                continue
            valid.append(group)
            if len(group) < 4:
                audit["intermediate"] += 1
                continue
            dist = min(score(k)[0] for k in extra)
            along = max(score(k)[1] for k in extra)
            pool.append(((dist > 30, along <= 0, dist, -along, len(group), group), group))
        groups = valid
    out = []
    for _, group in sorted(pool):
        members = [lots[k] for k in group]
        overlaps = [
            index
            for i, a in enumerate(group)
            for other in group[:i]
            if (index := seam(a, other)) is not None
        ]
        if overlaps:
            audit["seam"] += 1
            extra = [lot_index.setdefault(k, len(lot_index)) for k in group if k not in base]
            audit["seam_rejections"].append([extra, overlaps])
            continue
        geom = sh.union_all(members)
        area = core.to_metres(geom, crs).area
        if area > 3 * local.area:
            audit["total_area"] += 1
            continue
        # Count only otherwise admissible growth sets against the cap.
        if len(out) == CAP:
            audit["capped"] += 1
            continue
        out.append(
            dict(
                lots=list(group),
                ha=area / 10000,
                lot_count=len(group),
                fingerprint=c.digest(geom),
                town=seed["town"],
                version=seed["version"],
            )
        )
    audit["seam_lots"] = list(lot_index)
    audit["selected"] = len(out)
    return out


def prepare(d, follow, external, report, budget, pool, tasks):
    lots, towns, idx, pistes, combined, rdcl = source_inventory(d, follow, external, report)
    seeds = sorted((dict(r) for r in d["rows"] if eligible(r)), key=priority)
    cat = lru_cache(128)(bst.cat_route)
    graphs = {}
    variants = {}
    for n, r in enumerate(seeds):
        space()
        town = r["town"]
        if not set(r["lots"]) <= towns[town].keys():
            r["gate"] = "excluded"
        if r["gate"] == "return":
            g = union(r["lots"], lots)
            require(c.digest(g) == r["fingerprint"], "seed identity")
            finish_seed(r, g, combined[4], budget, cat)
        if r["gate"] == "eligible":
            if town not in graphs:
                graphs[town] = m.graph(towns[town], lots, idx[-1])
            r["variants"] = []
            with patch.object(core, "transformer", lru_cache(128)(core.transformer)):
                selected = options(r, graphs[town], lots)
            for opt in selected:
                key = opt["fingerprint"]
                r["variants"].append(key)
                if key not in variants:
                    row = variants[key] = dict(opt, parent=r["fingerprint"])
                    job = schedule(row, lots, idx, pistes, budget)
                    tasks.append(pool.submit(measure, job) if job else None)
        if n % 10 == 0:
            print("Seed", n, len(variants), len(budget.manifest), flush=True)
    print("Seeds", Counter(r["gate"] for r in seeds), "Variants", len(variants), flush=True)
    report.update(seeds=seeds, variants=list(variants.values()))
    return lots, idx, pistes, combined, rdcl


def classify(r):
    """A complete natural or two-grid graded pass takes priority over discretion."""
    choices = []
    for mode in MODES:
        metrics = rule.terrain(dict(r, return_mode=mode))
        if any(v is None for v, _ in metrics.values()):
            continue
        result = rule.review(metrics, floor="pass", other_gates=True)
        if result is None:
            return mode, None
        if result["tier"] == "discretion":
            choices.append((mode, result["misses"][0]))
    return choices[0] if choices else (None, None)


@lru_cache(256)
def read_tile(filename, digest):
    path = Path(filename)
    require(view.digest(path) == digest, "DEM1A drift")
    return core.read_tile(path, japan=True)


def measure(job):
    g, paths = job

    def read(x, y, z):
        return read_tile(*paths[(x, y)])

    def offline(*a, **kw):
        raise ValueError("workers must be offline")

    # Prepare the same inset polygon before the shared graded test probes it.
    contains = sh.contains_xy

    def prepared(geom, *args, **kw):
        sh.prepare(geom)
        return contains(geom, *args, **kw)

    with native.guarded(), patch.object(view, "allowed", offline), patch.object(
        lidar, "load", read
    ), patch.object(sh, "contains_xy", prepared):
        ev = {}
        v = lidar.verify(g, graded=b.graded_return, graded_within=g, evidence=ev)
        row = {
            k: v[k] for k in ("coverage_ratio", "relief_1a", "dem1a_sha256", "graded_3m", "graded_5m")
        }
        if not v["return_msr"]:
            return dict(row, gate="coverage")
        row.update(
            median=v["return_msr"]["median"], p25=v["return_msr"]["p25"], steep=v["steep_msr"]["median"]
        )
        grid, dst, inside, mask = (ev[k] for k in ("grid", "dst", "inside", "grade_mask"))

        def ll(i):
            y, x = np.unravel_index(i, grid.shape)
            return list(core.transformer(core.local_crs(g), 4326)(*(dst * (x + 0.5, y + 0.5))))

        low = ll(np.where(mask, grid, np.inf).argmin())
        if not mask.any() or not g.covers(sh.Point(low)):
            return dict(row, gate="station")
        top = ll(np.where(inside, grid, -np.inf).argmax())
        return dict(row, low=low, top=top)


def schedule(r, lots, idx, pistes, budget):
    g = union(r["lots"], lots)
    if b.status(g, idx) not in ("none", "notice") or b.ski_overlap(g, pistes):
        r["gate"] = "land"
        return
    budget.missing.clear()
    keys = c.tiles(g)
    if not budget.reserve(keys):
        m.unavailable(r, budget)
        return
    return g, {
        k: (str(budget.paths[name]), budget.verified[name])
        for k in keys
        for name in [f"17/{k[0]}/{k[1]}"]
    }


def construction(r, g, road, budget, cat):
    mode, miss = classify(r)
    if not mode:
        return "relief" if r["relief_1a"] < inputs.RETURN_MIN else "return"
    if r["steep"] >= inputs.STEEP_LIMIT:
        return "steep"
    crs = core.local_crs(g)
    budget.missing.clear()
    if not budget.reserve(c.tiles(bst.cat_window(road, r["top"], crs)), 0):
        m.unavailable(r, budget)
        return r["gate"]
    route = cat(tuple(road), tuple(r["top"]), crs)
    if not route or not route["feasible"] or route["max_grade"] > 25:
        return "cat"
    src = lidar.surface(g)
    require(src[4] == r["dem1a_sha256"], "replay")
    grid, dst, inside = lidar.resample(g, *src[:2], 3)
    lift = bst.lift_line(core.to_metres(g, crs), grid, dst, crs, road)
    if lift and not g.covers(lift[1]):
        return "lift"
    ev = {}
    if mode == "graded":
        checks = lidar.graded_multi(g, source=src, graded_within=g, evidence=ev)
        require(all(checks[k] == r[k] for k in ("graded_3m", "graded_5m")), "graded replay")
        if not all(
            k in ev and g.covers(sh.geometry.shape(ev[k]["geometry"]))
            for k in ("return_track", "graded_5m_track")
        ):
            return "track"
        path = ev["return_track"]["geometry"]["coordinates"]
        vertical = min(r["graded_3m"], r["graded_5m"])
    else:
        lidar.diagnose(grid, inside, 3, evidence=ev)
        path = core.from_metres(sh.LineString(rl.descent(grid, ev["return_mask"], dst)[:, :2]), crs)
        path = list(path.coords)
        vertical = r["median"]
    needs = fringe.resume.needs(mode == "natural", bool(lift), None, r["registry"])
    if r["version"] == "v2":
        needs.append("Kamikawa v2")
    if miss:
        needs.append("discretion")
    needs.append("moj2026_audit")
    r.update(
        cat=True,
        tbar=bool(lift),
        needs=needs,
        mode=mode,
        miss=miss,
        tier="discretion" if miss else "conditional",
        lane="pending_moj",
        paths=dict(cat=route["path"], lift=list(lift[1].coords) if lift else None, descent=path),
        **fringe.resume.efficiency(route, vertical),
    )
    return "pending_moj"


def gate(r, lots, roads, budget, cat):
    if "gate" in r:
        return
    g = union(r["lots"], lots)
    dist, road = b.access(r["low"], roads)
    r["road_m"] = dist if math.isfinite(dist) else None
    if dist > 1000:
        r["gate"] = "road"
        return
    name = r["town"]

    def floor(version, source="G02-22"):
        return b.floor(name, r["low"], region="Kamikawa", version=version, source=source)

    r["version"] = "v1" if floor("v1") == "pass" else "v2"
    r["floor"] = floor(r["version"])
    if r["floor"] != "pass":
        r["gate"] = "floor"
        return
    r["registry"] = ("上川", name) in b.japan.LISTED
    r["gate"] = construction(r, g, road, budget, cat)
    if r["gate"] == "pending_moj":
        r["snow_robust"] = floor(r["version"], "G02-12") == "pass"
        r["distances"] = {
            k: core.hav_km(r["low"][::-1], v["point"][::-1])
            for k, v in b.read(inputs.DECISION_PROOF)["lifts"].items()
        }


def evaluate(report, lots, idx, pistes, combined, budget, tasks):
    cat = lru_cache(128)(bst.cat_route)
    rows = report["variants"]
    # Workers read only the files the parent verified. Dispatch stays in seed order.
    print("Queued", len(rows), len(budget.manifest), flush=True)
    for i, (r, task) in enumerate(zip(rows, tasks)):
        if task:
            r.update(task.result())
            gate(r, lots, combined[4], budget, cat)
        if i % 25 == 0 or r["gate"] == "pending_moj":
            print("Measured", i + 1, Counter(v["gate"] for v in rows[: i + 1]), flush=True)


def queue_for_moj(cards, lots):
    names = {r["town"] for r in cards}
    codes = {
        p["properties"]["N03_004"]: p["properties"]["N03_007"]
        for p in b.scan.boundaries()
        if p["properties"]["N03_004"] in names
    }
    archives = b.read("scripts/snowrecon_moj2026.json")
    queue = []
    for r in cards:
        code = codes[r["town"]]
        (archive,) = [a for a in archives if Path(a["url"]).name.startswith(code + "-")]
        queue.append(
            dict(
                town=r["town"],
                archive=Path(archive["url"]).name,
                sha256=archive["sha256"],
                fingerprint=r["fingerprint"],
                lots=r["lots"],
                lane="pending_moj",
            )
        )
    return queue


def finalize(report, lots, budget, terrain):
    variants = {r["fingerprint"]: r for r in report["variants"]}
    for seed in report["seeds"]:
        if seed["gate"] != "eligible":
            continue
        measured = [variants[k] for k in seed["variants"] if "median" in variants[k]]
        seed["best"] = (
            min(measured, key=lambda r: (-m.best(r), r["lot_count"], r["fingerprint"]))["fingerprint"]
            if measured
            else None
        )
    targets = {k: v["point"] for k, v in b.read(inputs.VIEW_FIRST)["targets"].items()}
    winners = [r for r in variants.values() if r["gate"] == "pending_moj"]

    def loader(x, y, z):
        return budget.load(x, y, z) if f"{z}/{x}/{y}" in budget.verified else None

    for r in winners:
        space()
        r["view"] = m.prev.viewpoints(union(r["lots"], lots), loader, terrain, targets)
    cards = []
    used = set()
    for r in sorted(winners, key=m.ranking):
        if used.intersection(r["lots"]):
            r["gate"] = "shared_lot"
            continue
        cards.append(r)
        used.update(r["lots"])
    queue = queue_for_moj(cards, lots) if cards else []
    terrain.account()
    report.update(
        sites=[r["fingerprint"] for r in cards],
        queue=queue,
        targets=targets,
        parcels={
            i: sh.geometry.mapping(lots[i])
            for i in sorted({i for r in variants.values() for i in r["lots"]})
        },
        post_shutdown="After 4 January, require at least 95% area agreement per lot against the pinned MOJ 2026 XML and the #128 audit before any lookup.",
        native=budget.manifest,
        coarse=terrain.pins,
        peak_bytes=terrain.peak,
        download_bytes=sum(x["size"] for x in report["downloads"]),
    )
    require(
        terrain.peak <= 400 * MB
        and len(budget.manifest) <= 3497
        and report["download_bytes"] <= 300 * MB,
        "limits",
    )
    print("Sites", len(cards), "peak", terrain.peak, "download", report["download_bytes"], flush=True)


def packet(report):
    report = report.get("backup", report)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["lot_count", "town", "footprint", "tier", "lane", "needs", "link"])
    rows = {r["fingerprint"]: r for r in report["variants"]}
    for k in report["sites"]:
        r = rows[k]
        writer.writerow(
            [
                r["lot_count"],
                r["town"],
                k,
                r["tier"],
                r["lane"],
                "+".join(r["needs"]),
                "index.html?plot=AMX-" + k[:16] + "#snowrecon-furano-midlot",
            ]
        )
    return out.getvalue()


BACKUP = ("東川町", "新得町")


def extend(primary):
    """Use remaining budget only after a complete negative primary sweep."""
    if primary["sites"]:
        return
    space()
    prior = m.prior_products() + [b.read(inputs.CANDIDATE_BOOK), b.read(inputs.FURANO_FOLLOWUP)["cards"]]
    d = dict(downloads=[], seeds=[])
    from multiprocessing import get_context

    TEMP.mkdir(mode=0o700)
    try:
        terrain = view.Terrain(TEMP)
        budget = f.native_cache(b.read(inputs.FEWLOT_FURANO), TEMP)
        budget.limit = 3494 - len(primary["native"])
        with ProcessPoolExecutor(max_workers=6, mp_context=get_context("spawn")) as pool, guard(
            d["downloads"], primary["downloads"]
        ), patch.object(native, "CACHE", TEMP), patch.object(m, "TOWNS", BACKUP), patch.object(
            b.scan, "mosaic", terrain.stitch
        ), patch.object(
            m.resorts, "tile", terrain.tile
        ), patch.object(
            lidar, "load", budget.load
        ), patch.object(
            lidar, "prefetch", lambda g: None
        ), patch.object(
            core, "transformer", lru_cache(128)(core.transformer)
        ):
            require(m.preflight() == primary["controls"], "backup controls")
            cells = dict(sorted(m.scope().items(), key=lambda item: (item[1]["km"], item[0])))
            info, batch, lots, towns, graphs, idx, pistes, rdcl, _ = m.prepare(cells, terrain, prior)
            require(info["header"] == primary["header"], "AMX archive")
            combined = list(idx)
            combined[4] = b.scan.combined_roads(idx[4], rdcl)
            d.update(
                cells=cells,
                inventory=info,
                variants=sorted(batch, key=lambda r: (r["km"], r["lot_count"], r["lots"])),
            )
            tasks = []
            for r in d["variants"]:
                members = [lots[k] for k in r["lots"]]
                if b.seam_overlap(members, core.local_crs(members[0])):
                    r["gate"] = "seam"
                job = None if "gate" in r else schedule(r, lots, idx, pistes, budget)
                tasks.append(pool.submit(measure, job) if job else None)
            evaluate(d, lots, idx, pistes, combined, budget, tasks)
            finalize(d, lots, budget, terrain)
            for town, stats in info["census"].items():
                for s in stats:
                    subset = [r for r in batch if r["town"] == town and r["lot_count"] == s["lot_count"]]
                    s.update(
                        measured=sum("coverage_ratio" in r for r in subset),
                        passed=sum(r["gate"] == "pending_moj" for r in subset),
                        pending=sum(r["gate"] == "pending" for r in subset),
                    )
    finally:
        shutil.rmtree(TEMP)
    primary["backup"] = d


def summary(report):
    audits = [s["growth"] for s in report["seeds"] if s["gate"] == "eligible"]
    counts = {
        k: sum(a[k] for a in audits)
        for k in ("generated", "intermediate", "added_area", "seam", "total_area", "capped", "selected")
    }
    misses = []
    for row in report["variants"]:
        if row["gate"] != "return":
            continue
        metrics = rule.terrain(dict(row, return_mode="graded"))
        result = rule.review(metrics, floor=None, other_gates=None)
        if (
            result
            and len(result["misses"]) == 2
            and all(
                m["metric"].startswith("Graded return") and Decimal(m["shortfall_m"]) <= rule.MARGIN
                for m in result["misses"]
            )
        ):
            misses.append(dict(fingerprint=row["fingerprint"], grids=result["misses"]))
    misses.sort(key=lambda r: (max(Decimal(g["shortfall_m"]) for g in r["grids"]), r["fingerprint"]))
    return dict(
        cap=CAP,
        at_cap=sum(a["selected"] == CAP for a in audits),
        truncated=sum(a["capped"] > 0 for a in audits),
        counts=counts,
        graded_misses=misses,
    )


def publish(report):
    report["summary"] = summary(report)
    report = json.loads(json.dumps(report, allow_nan=False, default=lambda v: v.item()))
    (ROOT / inputs.FURANO_MIDLOT_PACKET).write_text(packet(report))
    (ROOT / inputs.FURANO_MIDLOT).write_text(fringe.encode(inputs.stamped(inputs.FURANO_MIDLOT, report)))


def main():
    parser = argparse.ArgumentParser()
    for name, value in (("min-lots", 4), ("max-lots", 6), ("max-new-tiles", 3500)):
        parser.add_argument("--" + name, type=int, choices=[value], required=True)
    parser.parse_args()
    space()
    require(Path(os.environ["SNOWRECON_SCRATCH"]) == TEMP, "scratch")
    d = inputs.cached_payload(inputs.FEWLOT_FURANO)
    follow = b.read(inputs.FURANO_FOLLOWUP)
    external = m.prior_products()
    report = dict(
        downloads=[],
        tbar=f.limits(),
        towns=TOWNS,
        identity=d["identity"],
        lane="pending_moj",
        reused={**d["cached"], **d["native"]},
    )
    TEMP.mkdir(mode=0o700)
    try:
        budget = f.native_cache(d, TEMP)
        budget.limit = 3497
        terrain = view.Terrain(TEMP)
        from multiprocessing import get_context

        with ProcessPoolExecutor(max_workers=6, mp_context=get_context("spawn")) as pool, guard(
            report["downloads"]
        ), patch.object(native, "CACHE", TEMP), patch.object(lidar, "load", budget.load), patch.object(
            lidar, "prefetch", lambda g: None
        ):
            report["controls"] = m.preflight()
            require(report["controls"] == d["controls"], "controls")
            tasks = []
            lots, idx, pistes, combined, rdcl = prepare(d, follow, external, report, budget, pool, tasks)
            evaluate(report, lots, idx, pistes, combined, budget, tasks)
            finalize(report, lots, budget, terrain)
    finally:
        shutil.rmtree(TEMP)
    extend(report)
    publish(report)


if __name__ == "__main__":
    main()
