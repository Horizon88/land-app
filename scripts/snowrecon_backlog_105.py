"""Run 108. Resolve Run 105's fixed queue against GSI and audited local lots."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
from unittest.mock import patch
import numpy as np
from PIL import Image
import shapely as sh
import snowrecon_cache_complete as old
import snowrecon_view_first as view
import snowrecon_tile_plan as plan
from snowrecon_cache_complete import b, c, fringe, inputs, require, resorts

CAP = 4000
LIMIT = 3 * 1024**3 // 2
GSI = re.compile(
    r"https://cyberjapandata\.gsi\.go\.jp/xyz/(?:dem1a_png/17|(?:dem5a_png|dem_png)/15)/[0-9]+/[0-9]+\.png"
)
COARSE = re.compile(
    r"https://cyberjapandata\.gsi\.go\.jp/xyz/(?:dem5a_png|dem_png)/15/[0-9]+/[0-9]+\.png"
)
CACHE = Path(os.getenv("SNOWRECON_DEM_CACHE", "/tmp/bst125/dem")) / "backlog105"


@contextmanager
def guarded():
    # No road requests. Pin the already reviewed, locally present RDCL subset.
    with patch.object(view, "GSI", GSI), old.guarded(view):
        yield


def pending():
    return {
        r["fingerprint"]: r for r in inputs.cached_payload(inputs.CACHE_COMPLETE)["rows"] if r["missing"]
    }


def ordered(rows, cap):
    def priority(k):
        r = rows[k]
        return -r["margin_cm"], min(r["km"].values()), -r["relief"], k

    return plan.order([sorted(rows, key=priority)], {k: set(r["missing"]) for k, r in rows.items()}, cap)


def controls(order, rows):
    return list(dict.fromkeys(key for item in order[:3] for key in rows[item["code"]]["missing"]))[:3]


def archives(prior):
    root = Path(os.getenv("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj"))
    paths = {}
    for town, t in prior["towns"].items():
        path = root / t["archive"]
        require(view.digest(path) == t["sha256"], "local MOJ drift " + town)
        paths[town] = path
    return paths


def cached(key):
    return CACHE / (key.replace("/", "-") + ".png")


def tile(key, control=False):
    require(re.fullmatch(r"17/\d+/\d+", key), "native key")
    path = cached(key)
    if not control and path.is_file():
        return dict(status=200, sha256=view.digest(path), bytes=path.stat().st_size)
    view.space()
    url = "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/" + key + ".png"
    # The existing GSI fetcher retries non-404 failures with backoff.
    raw = fringe.download(url)
    if not raw:
        return dict(status=404, sha256=None, bytes=0)
    with Image.open(io.BytesIO(raw)) as image:
        require(image.size == (256, 256) and image.format == "PNG", "GSI response " + key)
        image.load()
    h = hashlib.sha256(raw).hexdigest()
    if path.exists():
        require(view.digest(path) == h, "control drift " + key)
    else:
        tmp = path.with_suffix(".part")
        tmp.write_bytes(raw)
        tmp.replace(path)
    return dict(status=200, sha256=h, bytes=len(raw))


def fetch(rows, order, cap):
    CACHE.mkdir(exist_ok=True)
    keys = controls(order, rows)
    require(len(keys) == 3 and len(keys) <= cap, "three controls required")
    manifest = {}
    with ThreadPoolExecutor(4) as pool:
        tasks = [pool.submit(tile, k, True) for k in keys]
        errors = []
        for k, future in zip(keys, tasks):
            try:
                manifest[k] = future.result()
                print("Control", k, manifest[k], flush=True)
            except Exception as exc:
                print("Control", k, str(exc), flush=True)
                errors.append(k)
        if errors:
            raise RuntimeError("GSI unavailable")
        stopped = set()
        for item in order[:30] if cap == 1500 else order:
            row = rows[item["code"]]
            name = row["town"]
            if name in stopped or row.get("lot_delta"):
                continue
            extra = sorted(set(row["missing"]) - manifest.keys())
            if len(manifest) + len(extra) > cap:
                break
            manifest.update(zip(extra, pool.map(tile, extra)))
            absent = [k for k in row["missing"] if manifest[k]["status"] == 404]
            if absent:
                stopped.add(name)
            print("Window", item["index"], name, len(manifest), "404", len(absent), flush=True)
    return keys, manifest


def acquire(cap):
    view.space()
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    paths = archives(prior)
    rows = pending()
    order = ordered(rows, cap)
    keys, manifest = fetch(rows, order, cap)
    return prior, paths, rows, order, keys, manifest


def restore(paths, rows):
    """Resolve the stamped lists directly. No replacement for an unmatched MOJ lot."""
    wanted = {}
    for r in rows.values():
        if not r.get("lot_delta"):
            wanted.setdefault(r["town"], set()).update(r["lots"])
    parts = {}
    for name, keys in wanted.items():
        view.space()
        path = paths[name]
        pin = view.digest(path)
        table = {}
        # Resolve multipart parcels across the entire archive before hashing.
        for g, ref in b.whole_lots(fringe.stream(path)):
            key = c.digest(g)
            if key in keys:
                require(key not in table, "ambiguous lot " + key)
                table[key] = (g, ref, pin)
        require(table.keys() == keys, ("unresolved lots", name, len(keys - table.keys())))
        parts[name] = table
        print("Rebuilt", name, len(table), flush=True)
    return parts


def layers(prior):
    regions = list(view.archives(view.TOWNS, view.cells(view.TOWNS)))
    require(all(t["verified"] for _, t, *_ in regions), "archive census")
    mask = sh.union_all([boundary.envelope.buffer(0.03) for _, _, _, boundary in regions])
    sh.prepare(mask)
    roads = b.scan.road_index
    with patch.object(b.scan, "road_index", lambda: roads(mask=mask)):
        idx = b.layers(mask)
    extra, pins = view.road_index(idx[4])
    require(pins == prior["roads"], "road pin drift")
    return idx, b.ski_index(), extra[1]


def resolve(row, parts):
    base = [parts[row["town"]][k] for k in row["lots"]]
    g = sh.union_all([x[0] for x in base])
    require(
        c.digest(g) == row.get("union_digest", row["fingerprint"]) and view.keys(g) == row["keys"],
        "component mismatch " + row["fingerprint"],
    )
    return base, g


def viewpoints(g, loader, terrain, targets):
    """Run 105 10 m lattice and #131 rays, batched along equal 30 m chainages."""
    from functools import lru_cache

    points, total = old.observers(g, loader)
    if not points:
        return dict(old.views_from([], targets, None), lattice=total, void=total)

    @lru_cache(1024)
    def tile(z, x, y):
        return loader(x, y, z) if z == 17 else terrain.tile(z, x, y)

    def sample(x, y):
        z = b.core.elev_at(x, y, zoom=17, loader=tile)
        return z if z is not None else b.core.elev_at(x, y, zoom=15, loader=tile)

    def ground(x, y):
        # Same Web Mercator pixel centres and source fallback as core.elev_at.
        result = np.full(len(x), np.nan)
        for zoom in (17, 15, 14):
            ids = np.flatnonzero(~np.isfinite(result))
            if not len(ids):
                break
            n = 2**zoom
            s = np.sin(np.radians(y[ids]))
            px = ((x[ids] + 180) / 360 * n * 256).astype(np.int64)
            py = ((0.5 - np.log((1 + s) / (1 - s)) / (4 * np.pi)) * n * 256).astype(np.int64)
            keys = (px // 256) * n + py // 256
            order = keys.argsort()
            splits = np.flatnonzero(np.diff(keys[order])) + 1
            for a in np.split(order, splits):
                layer = tile(zoom, *divmod(int(keys[a[0]]), n))
                if layer is not None:
                    result[ids[a]] = layer[py[a] % 256, px[a] % 256]
        return result

    try:
        return dict(
            batch_views(points, targets, ground, sample), lattice=total, void=total - len(points)
        )
    finally:
        tile.cache_clear()


def batch_views(points, targets, ground, sample):
    names = list(targets)
    x, y, z = np.array(points).T
    result = np.zeros((len(x), len(names)), bool)
    unknown = np.zeros(len(x), bool)
    for j, name in enumerate(names):
        lon, lat, h = targets[name]
        az, _, length = resorts.GEOD.inv(x, y, np.full_like(x, lon), np.full_like(y, lat))
        active = np.arange(len(x))
        start = z + 1.7
        failed = np.zeros(len(x), bool)
        start_d = 30
        while len(active):
            # Short batches near the observer, then longer runs for surviving rays.
            count = min(128, max(1, start_d // 30), max(1, 100000 // len(active)))
            offsets = np.arange(count) * 30 + start_d
            ids = np.repeat(active, count)
            ds = np.tile(offsets, len(active))
            keep = ds < length[ids]
            ids, ds = ids[keep], ds[keep]
            if not len(ids):
                break
            xx, yy, _ = resorts.GEOD.fwd(x[ids], y[ids], az[ids], ds.astype(float))
            heights = ground(xx, yy)
            upper = start[ids] + (h - start[ids]) * ds / length[ids] - heights
            margin = upper - (1 - 0.13) * ds * (length[ids] - ds) / (2 * 6371000)
            failed[ids[margin < inputs.MIN_VIEW_CLEARANCE_M]] = True
            stop = np.flatnonzero((upper < inputs.MIN_VIEW_CLEARANCE_M) | ~np.isfinite(heights))
            if len(stop):
                first = stop[np.r_[True, np.diff(ids[stop]) != 0]]
                failed[ids[first]] = True
                unknown[ids[first[~np.isfinite(heights[first])]]] = True
                active = active[~np.isin(active, ids[first])]
            start_d += count * 30
            active = active[length[active] > start_d]
        result[:, j] = ~failed & (length > 30)
    hits = result.any(axis=1)
    winner = int(np.lexsort((z, result[:, names.index("yotei")], result.sum(axis=1)))[-1])
    # Preserve the original first point on an exact tie.
    winner = next(
        i
        for i in range(winner + 1)
        if z[i] == z[winner]
        and result[i].sum() == result[winner].sum()
        and result[i, names.index("yotei")] == result[winner, names.index("yotei")]
    )
    best = old.views_from([points[winner]], targets, sample)
    require(best["clear"] == sorted(k for k, ok in zip(names, result[winner]) if ok), "ray replay")
    best.update(
        samples=len(x),
        visible=int(hits.sum()),
        share=float(hits.mean()),
        unknown=int((unknown & ~hits).sum()),
        counts={k: int(n) for k, n in zip(names, result.sum(axis=0)) if n},
    )
    return best


@contextmanager
def historical_overlay():
    """For an invalid projected AMX mosaic, overlay before projection.

    Only the old_pct re-survey diagnostic uses that mosaic. Keep both
    placement comparisons and the MOJ geometries completely unchanged.
    Cross-check the flag with an independent projected polygon repair.
    """
    audit = fringe.resume.preview.audit
    original = audit.compare.reconstruction
    change = audit.compare.change
    transform = audit.transform
    legacy = projected = union = project = None

    def reconstruct(g, load):
        nonlocal legacy, union
        union = g
        legacy = original(g, load)
        return legacy

    def track(fn, geometry):
        nonlocal projected, project
        result = transform(fn, geometry)
        if geometry is legacy:
            projected, project = result, fn
        return result

    def overlay(plot, before, after):
        if before is not projected or before.is_valid:
            return change(plot, before, after)
        require(after is plot and union.is_valid and legacy.is_valid, "legacy comparison only")
        delta = legacy.symmetric_difference(union)
        pct = 100 * transform(project, delta).area / plot.area
        check = change(plot, sh.make_valid(before), after)
        print("Historical AMX difference (%)", pct, "cross-check", check, flush=True)
        require((pct > 1) == (check > 1), "ambiguous historical comparison")
        return pct

    with patch.object(audit.compare, "reconstruction", reconstruct), patch.object(
        audit, "transform", track
    ), patch.object(audit.compare, "change", overlay):
        yield


def evaluate(prior, paths, rows, order, manifest, terrain):
    native = {k: t["sha256"] for k, t in manifest.items() if t["status"] == 200}
    verified = {**prior["native"], **native}
    for k, h in prior["native"].items():
        require(view.digest(view.native_path(k)) == h, "original cache drift " + k)
    idx, pistes, rdcl = layers(prior)
    with patch.object(fringe, "claimed", view.claimed):
        runner = fringe.Search(prior["towns"], {})
    runner.budget = view.LocalBudget(verified)
    targets = {k: t["point"] for k, t in prior["targets"].items()}
    strict = view.offline_loader(verified)

    def partial(x, y, z):
        return strict(x, y, z) if f"{z}/{x}/{y}" in verified else None

    original = view.native_path

    def path(k):
        return cached(k) if k in native else original(k)

    parts = {}
    report = []

    def look(row, g):
        row["view"] = viewpoints(g, partial, terrain, targets)
        print("Views", row.get("order"), row["view"]["samples"], row["view"]["visible"], flush=True)

    with patch.object(view, "native_path", path), patch.object(b.lidar, "load", strict), patch.object(
        b.scan, "gsi_road_index", lambda *a, **kw: rdcl
    ), ThreadPoolExecutor(1) as pool:
        jobs = []
        for item in order:
            view.space()
            key = item["code"]
            src = rows[key]
            name = src["town"]
            missing = [k for k in src["missing"] if k not in manifest]
            absent = [k for k in src["missing"] if k in manifest and manifest[k]["status"] == 404]
            row = dict(
                fingerprint=key,
                order=item["index"],
                town=name,
                group=src["group"],
                missing=missing,
                no_data=absent,
                gate="no_dem1a_coverage" if absent else "dem1a_pending",
                lot_hold=bool(src.get("lot_delta")),
            )
            report.append(row)
            if missing or absent:
                continue
            require(not row["lot_hold"], "different lot set")
            if name not in parts:
                parts.update(restore(paths, {k: s for k, s in rows.items() if s["town"] == name}))
            base, g = resolve(src, parts)
            print("Testing", row["order"], name, len(base), flush=True)
            before = len(runner.sites)
            with historical_overlay():
                view.measure(row, base, idx, pistes, runner)
            row["outline"] = sh.geometry.mapping(g.simplify(0.000015))
            jobs.append(pool.submit(look, row, g))
            for site in runner.sites[before:]:
                site["id"] = "R108-" + site["fingerprint"][:12]
                site["map_link"] = "index.html?plot=" + site["id"] + "#snowrecon-backlog-105"
                site["parent"] = key
                jobs.append(pool.submit(look, site, sh.geometry.shape(site["map"]["base"])))
            for job in jobs:
                if job.done():
                    job.result()
        for job in jobs:
            job.result()
    return report, sorted(runner.sites, key=old.rank_key), runner.budget.used


def build(folder, cap):
    with guarded(), patch.object(view, "LIMIT", LIMIT):
        prior, paths, rows, order, keys, manifest = acquire(cap)
        terrain = view.Terrain(folder)
        with patch.object(view, "GSI", COARSE), patch.object(b.scan, "mosaic", terrain.stitch):
            result, sites, slots = evaluate(prior, paths, rows, order, manifest, terrain)
        terrain.account()
        return dict(
            cap=cap,
            preflight=keys,
            manifest=manifest,
            order=order,
            rows=result,
            sites=sites,
            slots=slots,
            coarse=terrain.pins,
            peak_bytes=terrain.peak,
            cache_bytes=sum(t["bytes"] for t in manifest.values()),
        )


def routes(data, folder):
    """Spend residual capacity on whole cat windows, in component order.

    Preserve the first pass view survey for all other rows. Charge a second
    measurement only where the route reservation can now be met.
    """
    manifest = data["manifest"]
    data["route_requests"] = {}
    selected = []
    stopped = {r["town"] for r in data["rows"] if r["no_data"]}
    with guarded(), patch.object(view, "LIMIT", LIMIT), ThreadPoolExecutor(4) as pool:
        for r in data["rows"]:
            if not r.get("extra_missing") or r["gate"] != "dem1a_pending":
                continue
            data["route_requests"][r["fingerprint"]] = r["extra_missing"]
            extra = sorted(set(r["extra_missing"]) - manifest.keys())
            if r["town"] in stopped or len(manifest) + len(extra) > data["cap"]:
                continue
            manifest.update(zip(extra, pool.map(tile, extra)))
            if any(manifest[k]["status"] == 404 for k in r["extra_missing"]):
                stopped.add(r["town"])
            else:
                selected.append(data["order"][r["order"] - 1])
        for r in data["rows"]:
            for field in ("missing", "extra_missing"):
                if r.get(field):
                    r[field] = [k for k in r[field] if k not in manifest or manifest[k]["status"] != 200]
        if not selected:
            return
        prior = inputs.cached_payload(inputs.VIEW_FIRST)
        terrain = view.Terrain(folder)
        with patch.object(view, "GSI", COARSE), patch.object(b.scan, "mosaic", terrain.stitch):
            result, sites, slots = evaluate(
                prior, archives(prior), pending(), selected, manifest, terrain
            )
        for row in result:
            data["rows"][row["order"] - 1] = row
        data["slots"] += slots
        data["sites"] = sorted(data["sites"] + sites, key=old.rank_key)
        for k, h in terrain.pins.items():
            require(data["coarse"].setdefault(k, h) == h, "coarse drift " + k)
        data["peak_bytes"] = max(data["peak_bytes"], terrain.peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-new-tiles", required=True, type=int, choices=(4000, 1500))
    cap = parser.parse_args().max_new_tiles
    folder = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr108"))
    require(folder == Path("/tmp/sr108"), "dedicated scratch")
    view.space()
    folder.mkdir(mode=0o700)
    try:
        data = build(folder, cap)
        routes(data, folder)
    finally:
        shutil.rmtree(folder)
    publish(data)


def publish(data):
    data["cache_bytes"] = sum(t["bytes"] for t in data["manifest"].values())
    (inputs.ROOT / inputs.BACKLOG_105_PACKET).write_text(old.packet(data["sites"]))
    (inputs.ROOT / inputs.BACKLOG_105).write_text(
        fringe.encode(inputs.stamped(inputs.BACKLOG_105, data))
    )
    print(
        "Run 108",
        Counter(r["gate"] for r in data["rows"]),
        len(data["sites"]),
        "finds",
        len(data["manifest"]),
        "native keys",
        data["cache_bytes"],
        "cache bytes",
        data["peak_bytes"],
        "peak scratch bytes",
    )


if __name__ == "__main__":
    main()
