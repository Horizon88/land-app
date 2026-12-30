"""Report-only #288 replay of #208. No new parcel or station requests."""

import json
import re
import shutil
from collections import Counter
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio
import shapely as sh
import snowrecon_mt_assemblies3 as routes
import snowrecon_nv_awdb as nv
import snowrecon_wy_ranch as ranch
from snowrecon_mtid_gaps import adapt
from snowrecon_wy_ranch import mt, us

ROOT = us.ROOT
US = ranch.OUT.parent
WORK = Path("/tmp/wy209C")
NAMES = ("absaroka-wapiti", "absaroka-sunlight")
RAISED = {
    "wy-sweep": (171, 172, 188, 189, 205),
    "id-sweep": (3, 4),
    "truckee": ("Elko 116.0",),
}
LEDGER = ROOT / "data/snowrecon_us_awdb_impact.json"
MANUAL = ROOT / "data/snowrecon_us_awdb_manual.json"
OUTPUT = ranch.OUT / "rescreen.json"
AUDIT = ranch.OUT / "impact_audit.json"
REPORT = ranch.OUT / "rescreen/report.json"


def load(path):
    return json.loads(path.read_bytes())


def disk(extra=0):
    free = shutil.disk_usage(ROOT).free
    size = sum(p.stat().st_size for p in WORK.glob("*") if p.is_file())
    if free - extra <= 4 * 2**30 or size + extra >= 1.5 * 2**30:
        raise RuntimeError("disk guard")
    return {"free": free, "scratch": size}


def offline(name, url):
    # sl.snotel_sites uses the existing local catalogue for the historical join.
    # A missing station file must never trigger a network fallback.
    return (us.sl.CACHE / name).read_text()


def floors():
    manual = load(MANUAL)
    if (
        manual["status"] != "accepted"
        or not manual["accepted"]
        or not nv.accepted(manual["controls"])
    ):
        raise ValueError("manual station delivery not accepted")
    result = {}
    with patch.object(us.sl, "fetch", offline):
        for hit in load(LEDGER)["other_r0_grids"]:
            deck, cell = hit["deck"], hit["cell"]
            if cell not in (NAMES if deck == "wy-ranch" else RAISED.get(deck, ())):
                continue
            point = hit["lat"], hit["lon"]
            original = us.floor(*point)
            added = nv.nearby(*point, manual["stations"])
            revised = us.fitted(
                sorted(
                    original["stations"] + [s["metric"] for s in added],
                    key=lambda s: s["id"],
                )
            )
            if (
                nv.compact(original) != hit["before"]
                or nv.compact(revised) != hit["after"]
            ):
                raise ValueError(("fit drift", deck, cell))
            result[deck, cell] = hit
    if len(result) != 10:
        raise ValueError("missing #288 window")
    return result


def audit(fits):
    cells = []
    for deck, numbers in RAISED.items():
        source = US / deck / ("plots.json" if deck == "truckee" else "index.json")
        report = load(US / deck / "report.json")
        rows = load(source)["rows"]
        for cell in numbers:
            hit = fits[deck, cell]
            if deck == "wy-sweep":
                zone = f"WY-{cell}"
                counts = next(r for r in report["cells"] if r["cell"] == cell)
            elif deck == "id-sweep":
                zone = f"cell-{cell}"
                counts = report["windows"][str(cell)]
            else:
                zone = cell
                counts = report["zones"][zone]["counts"]["Elko"]
            matches = [r for r in rows if r["zone"] == zone]
            # The pinned reports have no routed rows. Never infer capacity from a
            # single old area measurement if a later release adds a routed row.
            if matches or counts["routed"]:
                raise ValueError(("terrain replay required", deck, zone))
            cells.append(
                {
                    "deck": deck,
                    "cell": cell,
                    "zone": zone,
                    "source": str(source.relative_to(ROOT)),
                    "source_sha256": us.file_digest(source),
                    "records": counts["records"],
                    "routed": counts["routed"],
                    "old_floor_m": hit["before"]["floor_m"],
                    "new_floor_m": hit["after"]["floor_m"],
                    "rows": [],
                    "would_change": False,
                }
            )
    return {"report_only": True, "cells": cells, "rows": [], "changes": 0}


def prior():
    result = set()
    for name in (
        "wy-ranch/index",
        "wyoming/screen",
        "wy-sweep/index",
        "mtidwy-assemblies/index",
    ):
        for r in load(US / (name + ".json"))["rows"]:
            result.update(r["parcel"].replace(" ", "").split("+"))
    return result


def band(z, old, new):
    # float32 comparisons at an endpoint could change inclusion.
    data = z.astype("float64")
    threshold = us.CFG["minimum_vertical_m"]
    return (new + threshold <= data) & (data < old + threshold)


def mask(ds, name, hit, pad, tribes):
    shape = (ds.height, ds.width)

    def raster(polys):
        return (
            ranch.geometry_mask(polys, shape, ds.transform, invert=True)
            if len(polys)
            else np.zeros(shape, bool)
        )

    window = ranch.to_metres(sh.box(*mt.bounds(*ranch.WINDOWS[name])), mt.CRS)
    z = ds.read(1, masked=True).filled(np.nan)
    inside = raster([window])
    if not np.isfinite(z[inside]).all():
        raise ValueError("DEM void")
    raw = inside & band(z, hit["before"]["floor_m"], hit["after"]["floor_m"])
    public = raw & raster(pad.geometries)
    tribal = raw & ~public & raster(tribes.geometries)
    remain = raw & ~(public | tribal)

    def area(a):
        return int(a.sum()) * abs(ds.transform.a * ds.transform.e)

    return remain, {
        "band_m2": area(raw),
        "public_m2": area(public),
        "tribal_m2": area(tribal),
        "remaining_m2": area(remain),
    }


def touches_mask(ds, p, mask):
    win = ranch.geometry_window(ds, [p])
    return bool(
        (
            mask[win.toslices()]
            & ranch.geometry_mask(
                [p],
                (int(win.height), int(win.width)),
                ds.window_transform(win),
                invert=True,
            )
        ).any()
    )


def growth(lots, seeds, high, measure, road):
    seen = set()
    for k in sorted(seeds):
        seed = (k,)
        for group in [seed, *routes.asm.grow(seed, lots, lots.__contains__, high)]:
            if group not in seen:
                seen.add(group)
                yield group
            for extended, _ in routes.growth(
                group, lots, lots.__contains__, measure, road
            ):
                if extended not in seen:
                    seen.add(extended)
                    yield extended


def revisit(row, fit):
    # The stored high/low are unrounded #208 sample extrema. When every
    # sample is below the new floor the supported area is exactly zero.
    if row["high"] >= fit["floor_m"]:
        raise ValueError("recompute slope mask")
    updated = dict(
        row,
        vert_above_snowline_m=0.0,
        ski_ac_above_floor=0.0,
        active_capacity_days=us.capacity(0.0, 0.0, us.CFG["active"])[
            "days_without_refill"
        ],
    )
    outcome = ranch.verdict(updated)
    return {
        "id": row["snowrecon_id"],
        "parcel": row["parcel"],
        "published_floor_m": row["floor_m"],
        "new_floor_m": fit["floor_m"],
        "high_m": row["high"],
        "old_tier": row["tier"],
        "would_tier": outcome["tier"],
        "would_change": outcome["tier"] != row["tier"],
        "binding_gate": outcome["binding_gate"],
        "gates": outcome["gates"],
    }


def check_fields(county):
    if county["fields"] != "parcelnb" or any(
        set(f) != {"properties", "geometry"} or set(f["properties"]) != {"parcelnb"}
        for f in county["rows"]
    ):
        raise ValueError("field allowlist")


def window(name, hit, prior_ids):
    disk(64 * 2**20)
    cache = ranch.CACHE / (name + "-Park-lots.json")
    if not cache.exists():
        raise FileNotFoundError("Original #208 Park County inventory required")
    # The complete cached envelope includes *all* band batches. Reuse it
    # even for features excluded by the old centroid or public-land test.
    county = load(cache)
    check_fields(county)
    expected = load(ranch.OUT / "report.json")["zones"][name]
    if county["count"] != expected["records"]:
        raise ValueError("incomplete cached window")
    land, pad, tribes, roads = ranch.context(name)
    fit = hit["after"]
    old = hit["before"]["floor_m"]
    floor = fit["floor_m"]
    measured = Counter()
    filtered = Counter()
    heights = {}
    rows = []
    routed = []
    historical = Counter()
    binding = Counter()
    path = adapt(ranch.grid, CACHE=WORK)(name)
    log = disk()
    with rasterio.open(path) as ds:
        remaining, areas = mask(ds, name, hit, pad, tribes)
        lots, shapes = ranch.eligible(name, "Park", ds, pad, tribes, filtered)
        for key in ("records", "screened", "private", "public"):
            if filtered[key] != expected[key]:
                raise ValueError((name, key, filtered[key], expected[key]))
        original_ids = {f["properties"]["parcelnb"] for f in county["rows"]}

        def road(p):
            return p.distance(roads.geometries[roads.nearest(p)])

        def high(k):
            return heights.get(k, float("-inf"))

        @lru_cache(None)
        def line(group):
            return routes.best_line(ds, sh.union_all([lots[k] for k in group]))

        def screen(group, prior):
            p = sh.union_all([lots[k] for k in group])
            if (
                not p.is_valid
                or p.geom_type != "Polygon"
                or not routes.asm.connected(group, routes.asm.connections(group, lots))
            ):
                binding["geometry"] += 1
                return
            r = ranch.vertical(ds, p)
            if not r:
                binding["no_sample"] += 1
                return
            if len(group) == 1:
                heights[group[0]] = r["high"]
            v = r["vert_above_snowline_m"]
            measured["options"] += 1
            measured["positive_vertical"] += int(v > 0)
            measured["highest_m"] = max(measured["highest_m"], r["high"])
            measured["max_vertical_above_floor_m"] = max(
                measured["max_vertical_above_floor_m"], v
            )
            if r["drop"] < us.screening_relief_m():
                binding["vertical"] += 1
            elif v < us.screening_relief_m():
                binding["floor"] += 1
            elif road(p) > us.CFG["road_limit_m"]:
                binding["road"] += 1
            else:
                r["road_m"] = road(p)
                result = ranch.route(
                    name, "Park", ds, p, group, lots, shapes, land, pad, r
                )
                routed.append(
                    {
                        "ids": group,
                        "previously_screened": prior,
                        "tier": result["tier"],
                        "binding_gate": result["binding_gate"],
                    }
                )
                if result["binding_gate"]:
                    binding[result["binding_gate"]] += 1
                if not prior and result["tier"] != "fail":
                    result["snowrecon_id"] = "WRD-" + "-".join(group)
                    rows.append(result)

        with (
            patch.object(us, "floor", lambda *_: fit),
            patch.object(us.sl, "fetch", offline),
        ):
            original = set()
            for group in mt.assemblies(lots):
                if len(group) > 3:
                    continue
                original.add(tuple(sorted(group)))
                historical["singles" if len(group) == 1 else "assemblies"] += 1
                screen(group, True)
            if historical["assemblies"] != expected["assemblies"]:
                raise ValueError("assembly drift")
            # Use the exact raster support of the band, not a bounding rectangle.
            candidates = {k for k, p in lots.items() if touches_mask(ds, p, remaining)}
            seeds = candidates - prior_ids
            allowed = {
                k: p for k, p in lots.items() if k not in prior_ids and k in heights
            }
            for group in growth(allowed, seeds.intersection(allowed), high, line, road):
                if group not in original:
                    historical["new_options"] += 1
                    screen(group, False)
        hits = {
            k: p
            for k, p in shapes
            if ds.bounds.left < p.bounds[2]
            and sh.box(*ds.bounds).intersects(p)
            and touches_mask(ds, p, remaining)
        }
        band_hits = set(hits)
        exclusions = Counter()
        for k, p in hits.items():
            if k in candidates:
                continue
            if len(tribes.query(p, predicate="intersects")):
                exclusions["tribal"] += 1
            elif any(
                not p.touches(pad.geometries[i])
                for i in pad.query(p, predicate="intersects")
            ):
                exclusions["public_overlap"] += 1
            elif not re.fullmatch("[0-9]{14}", k or "") or p.geom_type != "Polygon":
                exclusions["identifier_or_geometry"] += 1
            elif not sh.box(*mt.bounds(*ranch.WINDOWS[name])).contains(
                ranch.from_metres(p, mt.CRS).centroid
            ):
                exclusions["outside_window"] += 1
            else:
                raise ValueError("unexplained band exclusion")
        covered = (
            ranch.geometry_mask(
                list(hits.values()), remaining.shape, ds.transform, invert=True
            )
            if hits
            else np.zeros_like(remaining)
        )
        areas["unmatched_m2"] = int((remaining & ~covered).sum()) * abs(
            ds.transform.a * ds.transform.e
        )
        if not candidates.issubset(band_hits):
            raise ValueError("mask mismatch")
    path.unlink()
    published = [
        revisit(r, fit)
        for r in load(ranch.OUT / "index.json")["rows"]
        if r["zone"] == name
    ]
    return dict(
        name=name,
        bounds=mt.bounds(*ranch.WINDOWS[name]),
        old_floor_m=old,
        new_floor_m=floor,
        se_m=fit["se_m"],
        band_min_m=floor + 150,
        band_max_exclusive_m=old + 150,
        **areas,
        cached_records=filtered["records"],
        cached_sha256=us.file_digest(cache),
        new_parcel_queries=0,
        band_mask_parcels=len(band_hits),
        eligible_band_parcels=sorted(candidates),
        prior_overlap=sorted(candidates & prior_ids),
        new_parcels=sorted(band_hits - original_ids),
        band_exclusions=exclusions,
        existing_options=historical,
        measured=measured,
        binding_gates=binding,
        routed=len(routed),
        routes=routed,
        tiers={tier: sum(r["tier"] == tier for r in routed) for tier in ranch.TIERS},
        re_evaluated=published,
        disk=log,
    ), rows


def build():
    before = disk()
    WORK.mkdir(exist_ok=True)
    fits = floors()
    raised = audit(fits)
    prior_ids = prior()
    windows = []
    rows = []
    for name in NAMES:
        with patch.object(
            mt, "query", side_effect=RuntimeError("unexpected parcel request")
        ):
            result, fresh = window(name, fits["wy-ranch", name], prior_ids)
        windows.append(result)
        rows.extend(fresh)
        print(name, result["band_exclusions"], result["unmatched_m2"], flush=True)
    passes = [r for r in rows if r["passed"]]
    from snowrecon_swan import pass_sites

    sites = pass_sites(
        [{"passed": True, "parcel": r["parcel"].replace(" ", "")} for r in passes]
    )
    report = {
        "report_only": True,
        "windows": windows,
        "passes": len(passes),
        "distinct_pass_sites": len(sites),
        "new_sites": sum(prior_ids.isdisjoint(site) for site in sites),
        "tiers": {tier: sum(r["tier"] == tier for r in rows) for tier in ranch.TIERS},
        "binding_gates": sum((r["binding_gates"] for r in windows), Counter()),
        "routed": sum(r["routed"] for r in windows),
        "disk": {"before": before, "after": disk()},
        "method": "10 m pixel centres inside #208 windows. Lower bound inclusive, upper bound exclusive. Remaining land is not evidence of private status. Cached Park County queries cover both envelopes. Reject any public interior overlap or tribal intersection before routing.",
        "fields": ["parcelnb"],
        "prior_decks": ["wy-ranch", "wyoming", "wy-sweep", "mtidwy-assemblies"],
        "source_sha256": {
            str(p.relative_to(ROOT)): us.file_digest(p)
            for p in (
                MANUAL,
                LEDGER,
                ranch.OUT / "index.json",
                ranch.OUT / "report.json",
            )
        },
    }
    publish(
        report,
        raised,
        {
            "rows": rows,
            "windows": [
                {
                    k: r[k]
                    for k in (
                        "name",
                        "old_floor_m",
                        "new_floor_m",
                        "band_m2",
                        "remaining_m2",
                        "band_mask_parcels",
                        "eligible_band_parcels",
                    )
                }
                for r in windows
            ],
            "passes": len(passes),
            "tier_changes": sum(
                x["would_change"] for r in windows for x in r["re_evaluated"]
            ),
        },
    )


def publish(report, raised, shard):
    mt.save(REPORT, report)
    mt.save(AUDIT, raised)
    mt.save(OUTPUT, shard)


if __name__ == "__main__":
    build()
