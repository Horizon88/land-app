"""OR/WA diagnostic replay. No shadow results enter a public ranking."""

import json
import math
import shutil
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio
import shapely as sh
import snowrecon_clearwater_mt as sweep
import snowrecon_east_or as east
import snowrecon_east_or_evidence as ledger
import snowrecon_us_gates as us
from rasterio.warp import Resampling, reproject
from shapely.ops import transform

ROOT = us.ROOT / "docs/snowrecon_us"
OUT = ROOT / "or-gaps"
WORK = sweep.mt.CACHE / "or-gaps"
CREST = json.loads(
    Path(__file__).with_name("snowrecon_or_gaps_crest.json").read_bytes()
)
GIB = 2**30
RUNGS = ("R1", "R2")


def guard():
    WORK.mkdir(parents=True, exist_ok=True)
    free = min(shutil.disk_usage(d).free for d in (ROOT, WORK))
    scratch = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if free < 5 * GIB or scratch >= 2 * GIB:
        raise RuntimeError("Disk guard")
    return free, scratch


def area(county, state, lat, lon):
    if state == "OR":
        if county == "Wallowa" or (county == "Baker" and lon >= -117.8):
            return "wallowas"
        if county in ("Baker", "Union") and lon >= -118.5:
            return "elkhorns"
        if county in ("Umatilla", "Grant", "Union", "Morrow"):
            return "blue"
        if county == "Harney":
            return "steens"
    return "cascades"


def ladder(lat, lon, state, crest):
    with patch.dict(us.CFG["diagnostics"]["crests"], cascades=CREST):
        return {
            r: ledger.diagnostic(v)
            for r, v in us.station_ladder(lat, lon, state, crest).items()
        }


def grid(p, rows):
    result = []
    for i, r in enumerate(rows):
        lat, lon = p.GRID[i]
        if (lat, lon) != (r["lat"], r["lon"]):
            raise ValueError("grid")
        if i % 20 == 0:
            guard()
        if not r["inside"] or r["floor_m"] is not None:
            continue
        code, county = next(
            (code, n)
            for code, (n, b) in p.counties().items()
            if b.covers(sh.Point(lon, lat))
        )
        state = p.STATES[code[:2]]
        crest = area(county, state, lat, lon)
        fits = ladder(lat, lon, state, crest)
        if fits["R0"] != ledger.diagnostic(r):
            raise ValueError(("R0 mismatch", i))
        result.append(
            {
                "cell": i,
                "lat": lat,
                "lon": lon,
                "state": state,
                "county": county,
                "crest": crest,
                "diagnostic": True,
                "fits": fits,
            }
        )
        if any(fits[k]["floor_m"] is not None for k in RUNGS):
            print(
                i, state, county, crest, [fits[k]["floor_m"] for k in RUNGS], flush=True
            )
    return result


def env():
    return rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MAX_RETRY="4",
        GDAL_HTTP_TIMEOUT="120",
        GDAL_CACHEMAX=128000000,
    )


def original_surface(p, county):
    """Recreate the #164 20 m grid in memory, including its degree seam."""
    bounds = sh.box(*east.WINDOWS[county]).buffer(0.06)
    if county == "Wallowa":
        bounds = bounds.intersection(sh.box(-119, 45, -117, 46))
    x, y, e, n = transform(east.br.forward, bounds).bounds
    grid = rasterio.transform.from_origin(x, n, 20, 20)
    z = np.full(
        (math.ceil((n - y) / 20), math.ceil((e - x) / 20)), np.nan, dtype="float32"
    )
    for north in range(math.ceil(bounds.bounds[1]), math.ceil(bounds.bounds[3]) + 1):
        for w in range(math.ceil(-bounds.bounds[2]), math.ceil(-bounds.bounds[0]) + 1):
            guard()
            with rasterio.open(p.dem(f"n{north}w{w}")) as ds:
                reproject(
                    rasterio.band(ds, 1),
                    z,
                    dst_transform=grid,
                    dst_crs=east.br.UTM,
                    dst_nodata=np.nan,
                    init_dest_nodata=False,
                    resampling=Resampling.bilinear,
                )
    return z, grid


def decision(row, fit, surface, rung):
    metrics = (
        us.above_floor(surface, fit)
        if fit["floor_m"] is not None
        else {"vert_above_floor_m": None, "ski_ac_above_floor": None}
    )
    vertical = metrics["vert_above_floor_m"]
    ac = metrics["ski_ac_above_floor"]
    models = us.capacity(ac, vertical)
    gate_input = {
        "vert_above_floor_m": vertical,
        "ski_ac_above_floor": ac,
        "models": models,
        "road_m": row["road_m"],
        "steep_sustained": row["steep_sustained"],
        "transport": row["cat"]["feasible"],
        "return_15_25_m": row["return_15_25_m"],
        "drop": row["drop"],
    }
    verdict = us.evaluate(gate_input)
    return {
        "diagnostic": True,
        "rung": rung,
        "fit": ledger.diagnostic(fit),
        "shadow_tier": verdict["tier"],
        "binding_gate": verdict["binding_gate"],
        "vert_above_floor_m": vertical,
        "ski_ac_above_floor": ac,
        "capacity_days": models[us.CFG["active"]]["days_without_refill"],
        "shortfall": verdict.get("shortfall"),
    }


def sample(z, grid, poly):
    local = transform(lambda x, y: (~grid) * (x, y), poly)
    x, y, X, Y = local.bounds
    x, y = math.floor(x) - 2, math.floor(y) - 2
    a = z[y : math.ceil(Y) + 2, x : math.ceil(X) + 2]
    inside = east.west.geometry_mask(
        [poly], a.shape, grid * rasterio.Affine.translation(x, y), invert=True
    )
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(a, grid.a))))
    return a, inside, slope, grid.a**2


def existing_cards(p):
    rows = json.loads((ledger.OUT / "index.json").read_bytes())["rows"]
    fits = json.loads(ledger.LEDGER.read_bytes())["cards"]
    results = []
    for county in sorted({v["county"] for v in rows}):
        z = grid = None
        for v in rows:
            if v["county"] != county:
                continue
            key = v["snowrecon_id"]
            surface = None
            if any(fits[key][k]["floor_m"] is not None for k in RUNGS):
                if z is None:
                    z, grid = original_surface(p, county)
                poly = east.west.to_metres(
                    sh.geometry.shape(v["geometry"]), east.br.UTM
                )
                surface = sample(z, grid, poly)
                a, inside, *_ = surface
                if float(np.ptp(a[inside])) != v["drop"]:
                    raise ValueError(
                        ("DEM mismatch", key, float(np.ptp(a[inside])), v["drop"])
                    )
            results.append(
                {
                    "diagnostic": True,
                    "snowrecon_id": key,
                    "county": county,
                    "state": "OR",
                    "crest": ledger.crest(v),
                    "parcel": v["parcel"],
                    "lat": v["lat"],
                    "lon": v["lon"],
                    "m2": v["m2"],
                    "drop": v["drop"],
                    "return_15_25_m": v["return_15_25_m"],
                    "rungs": [decision(v, fits[key][k], surface, k) for k in RUNGS],
                }
            )
        print(county, len(results), flush=True)
    return results


def mask_cell(p, r, *, douglas=False):
    import zlib

    from rasterio.merge import merge
    from scipy.ndimage import binary_erosion

    guard()
    key = r["cell"]
    path = WORK / f"{key}.json"
    levels = (
        {}
        if douglas
        else {
            k: r["fits"][k]["floor_m"]
            for k in RUNGS
            if r["fits"][k]["floor_m"] is not None
        }
    )
    if douglas:
        levels = {"R0": r["floor_m"]}
    if path.exists():
        if json.loads(path.read_bytes())["levels"] != levels:
            raise ValueError("Use a fresh cache")
        return
    b = sweep.bounds(r)
    cell = sh.box(*b)
    with env():
        arr, grid = merge([p.dem(t) for t in sweep.sources(r)], bounds=b)
    z = arr[0]
    inside = sweep.raster([p.land().intersection(cell)], z.shape, grid)
    if not np.isfinite(z[inside]).all() or np.any(z[inside] < -500):
        raise ValueError(("Incomplete DEM", key))
    blocked = np.zeros(z.shape, bool)
    if z[inside].max() >= min(levels.values()) + us.CFG["minimum_vertical_m"]:
        for tree in (p.public("WA")[0], p.public("OR")[0], p.tribal()):
            ids = tree.query(cell)
            if len(ids):
                blocked |= sweep.raster(tree.geometries[ids], z.shape, grid)
    available = inside & ~binary_erosion(blocked, iterations=2)
    if douglas:
        available &= sweep.raster([p.counties()["41019"][1]], z.shape, grid)
    union = np.zeros(z.shape, bool)
    counts = {}
    for k, level in levels.items():
        a = available & (z >= level + us.CFG["minimum_vertical_m"])
        union |= a
        counts[k] = int(a.sum())
    (WORK / f"{key}.bits").write_bytes(zlib.compress(np.packbits(union).tobytes(), 9))
    p.save(
        path,
        {
            "shape": list(z.shape),
            "affine": list(grid)[:6],
            "levels": levels,
            "pixels": counts,
        },
    )
    print("mask", key, counts, flush=True)


def acquire(p, rows):
    from concurrent.futures import ThreadPoolExecutor, as_completed

    cells = [r for r in rows if any(r["fits"][k]["floor_m"] is not None for k in RUNGS)]
    cells.sort(key=lambda r: r["crest"] == "cascades")
    p.land()
    p.public("WA")
    p.public("OR")
    p.tribal()

    def fetch(r):
        key = r["cell"]
        guard()
        found = p.sources_for(r)
        p.save(WORK / f"{key}.counties", found)
        for source in sorted({s for s, _ in found.values()} & p.SOURCES.keys()):
            guard()
            p.acquire((key, source))

    with (
        patch.object(p, "WORK", WORK),
        ThreadPoolExecutor(3) as dem,
        ThreadPoolExecutor(5) as lots,
    ):
        jobs = {dem.submit(mask_cell, p, r): r for r in cells}
        queries = []
        for job in as_completed(jobs):
            job.result()
            queries.append(lots.submit(fetch, jobs[job]))
        for job in queries:
            job.result()
    return cells


def classify(p, cells, prior_rows):
    prior, orid = p.existing()
    for v in prior_rows:
        for pid in v["parcel"].split("+"):
            prior[v["county"], p.canonical(pid)].add(v["snowrecon_id"])
    with (
        patch.object(p, "WORK", WORK),
        patch.object(p, "existing", return_value=(prior, orid)),
    ):
        groups, stats, _, _ = p.classify(cells)
    return groups, stats


def measure(p, key, code, gs, stats):
    from pyproj import Transformer

    mt = sweep.mt
    state = p.STATES[code[:2]]
    county = p.counties()[code][0]
    region = sh.box(*sh.total_bounds(list(gs.values())))
    crs = 32610 if region.centroid.x < -120 else 32611
    lots = {pid: p.to_metres(g, crs) for pid, g in gs.items()}
    codes = [
        c for c, (_, g) in p.counties().items() if region.buffer(0.025).intersects(g)
    ]
    results = []
    with patch.multiple(
        mt,
        CRS=crs,
        project=Transformer.from_crs(4326, crs, always_xy=True).transform,
        inverse=Transformer.from_crs(crs, 4326, always_xy=True).transform,
    ):
        try:
            roads = sweep.c.roads(region, codes)
        except ValueError as error:
            if str(error) != "No TIGER roads":
                raise
            # The road query extends at least 0.06 degrees around the entire group.
            roads = None
        with p.terrain(region) as ds:
            for group in mt.assemblies(lots):
                if len(group) > 3:
                    continue
                stats["singles" if len(group) == 1 else "assemblies"] += 1
                poly = sh.union_all([lots[pid] for pid in group])
                if not poly.is_valid or poly.geom_type != "Polygon":
                    stats["invalid"] += 1
                    continue
                road = (
                    poly.distance(roads.geometries[roads.nearest(poly)])
                    if roads is not None
                    else math.inf
                )
                if road > us.CFG["road_limit_m"]:
                    stats["road_reject"] += 1
                    continue
                w = east.west.geometry_window(ds, [poly], pad_x=2, pad_y=2)
                dst = ds.window_transform(w)
                a = ds.read(1, window=w)
                inside = east.west.geometry_mask([poly], a.shape, dst, invert=True)
                if not inside.any():
                    stats["invalid"] += 1
                    continue
                if not np.isfinite(a[inside]).all():
                    raise ValueError(("incomplete terrain", key))
                drop = float(a[inside].max()) - float(a[inside].min())
                if drop < us.screening_relief_m():
                    stats["relief_reject"] += 1
                    continue
                lon, lat = mt.inverse(*poly.centroid.coords[0])
                crest = area(county, state, lat, lon)
                fits = ladder(lat, lon, state, crest)
                terrain = east.west.terrain(ds, poly, lat, lon)
                slope = np.degrees(np.arctan(np.hypot(*np.gradient(a, dst.a))))
                surface = a, inside, slope, dst.a**2
                row = dict(terrain, road_m=road, drop=drop)
                stats["routed"] += 1
                results.append(
                    {
                        "diagnostic": True,
                        "cell": key,
                        "state": state,
                        "county": county,
                        "crest": crest,
                        "parcel": "+".join(group),
                        "lat": lat,
                        "lon": lon,
                        "m2": poly.area,
                        "drop": drop,
                        "return_15_25_m": row["return_15_25_m"],
                        "road_m": road,
                        "steep_sustained": row["steep_sustained"],
                        "transport": row["cat"]["feasible"],
                        "R0": decision(row, fits["R0"], surface, "R0"),
                        "rungs": [decision(row, fits[k], surface, k) for k in RUNGS],
                    }
                )
    return results


def screen(p, cells, prior_rows):
    groups, stats = classify(p, cells, prior_rows)
    print("candidate lots", sum(len(v) for v in groups.values()), flush=True)
    sites = []
    with env():
        for (key, code), gs in sorted(groups.items()):
            guard()
            path = WORK / f"{key}-{code}.routed"
            record = json.loads(path.read_bytes()) if path.exists() else None
            if not record or record["ids"] != sorted(gs):
                counts = Counter()
                measured = measure(p, key, code, gs, counts)
                record = {"rows": measured, "counts": counts, "ids": sorted(gs)}
                p.save(path, record)
            stats[key].update(record["counts"])
            sites.extend(record["rows"])
            print("routed", key, code, len(gs), len(record["rows"]), flush=True)
    return sites, stats


PRODUCT = "docs/snowrecon_us/or-gaps/index.json"
SHADOW = "docs/snowrecon_us/or-gaps/shadow.json"
DOUGLAS = (60, 61, 79, 80, 98, 99)
PIN = "94c27e9802d42d868a7e3764118bc8c48f5c0feb"
ADAPTER_SHA = "6a0b6248026e1341a8c1d04ba71c7dc836efb235489241bbfef281b044e892d4"
GRID_SHA = "edeade478c308351ab88f90c9e212c1954981c06d7da48a56c3ab752b2531208"
PNW_SHA = "b4e9dbd14a647a7c3ca1b20120083535390198c484936049046cc6dd6341c26c"


def inputs(root):
    """Verify the read-only #219 adapter and source data before importing."""
    from importlib.util import module_from_spec, spec_from_file_location

    adapter = root / "scripts/snowrecon_pnw_sweep.py"
    fits = root / "docs/snowrecon_us/pnw-sweep/fits.json"
    pnw = fits.with_name("index.json")
    for path, digest in [(adapter, ADAPTER_SHA), (fits, GRID_SHA), (pnw, PNW_SHA)]:
        if us.file_digest(path) != digest:
            raise ValueError("Check #219 input version")
    spec = spec_from_file_location("pnw_source", adapter)
    p = module_from_spec(spec)
    spec.loader.exec_module(p)
    p.SOURCES["Douglas"] = (DOUGLAS_URL, DOUGLAS_FIELDS)
    if {key: value[1] for key, value in p.SOURCES.items()} != FIELDS:
        raise ValueError("Unexpected field list")
    return (
        p,
        json.loads(fits.read_bytes())["rows"],
        json.loads(pnw.read_bytes())["rows"],
    )


DOUGLAS_URL = "https://services6.arcgis.com/nxEeSkbuddqUS9zv/arcgis/rest/services/DouglasCountyORData/FeatureServer/7"
DOUGLAS_FIELDS = "TAXID,MTLACREAGE,PROPCLASS"

FIELDS = {
    "Union": "MapTaxlot,ORTaxlot",
    "Grant": "MapTaxlot",
    "Wallowa": "OBJECTID,Taxlot",
    "Baker": "MapTaxlot",
    "Harney": "MapTaxlot",
    "Deschutes": "TAXLOT",
    "Klamath": "MAPTAXLOT_",
    "Lake": "MapTaxlot",
    "Hood River": "MAPTAXLOT",
    "Wasco": "MapTaxlot",
    "Jefferson": "MapTaxlot",
    "Lane": "maptaxlot",
    "Linn": "PIN",
    "Marion": "TAXLOT",
    "Clackamas": "OBJECTID,TLNO",
    "WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD",
    "Umatilla": "map_tax",
    "Jackson": "MAPTAXLOT",
    "Josephine": "TAXLOT",
    "Multnomah": "ORTAXLOT",
    "Douglas": DOUGLAS_FIELDS,
}


def douglas_fetch(p, rows):
    with patch.object(p, "WORK", WORK):
        print(p.probe("Douglas"), flush=True)
        for i in DOUGLAS:
            r = rows[i]
            mask_cell(p, r, douglas=True)
            n = json.loads((WORK / f"{i}.json").read_bytes())["pixels"]["R0"]
            p.save(WORK / f"{i}.counties", {"41019": ["Douglas", n]})
            p.acquire((i, "Douglas"))


def r0_report(p, rows, prior):
    subset = [rows[k] for k in DOUGLAS]
    groups, stats = classify(p, subset, prior)
    if groups:
        raise ValueError("New private lots require full R0 routing")
    # Check every unique taxlot against the fee layer, even multipart rejects.
    with patch.object(p, "WORK", WORK):
        records, _, _ = p.read_data(subset)
    tree, _ = p.public("OR")
    for parts in records.values():
        for key, g in parts.values():
            if not any(
                not g.touches(tree.geometries[j])
                for j in tree.query(g, predicate="intersects")
            ):
                raise ValueError("Review changed PAD-US overlap")
            stats[key]["fee_overlaps"] += 1
            if len(p.tribal().query(g, predicate="intersects")):
                stats[key]["reservation_overlaps"] += 1
    windows = {}
    totals = Counter()
    for r in subset:
        i = r["cell"]
        fit = us.floor(r["lat"], r["lon"])
        if ledger.diagnostic(fit) != ledger.diagnostic(r) or fit["floor_m"] is None:
            raise ValueError("Recheck Douglas R0")
        counts = stats[i]
        counts.pop("above_floor", None)
        counts["query_cells"] = json.loads((WORK / f"{i}.json").read_bytes())["pixels"][
            "R0"
        ]
        counts["prior"] += 0
        counts["new_ids"] = counts["records"] - counts["prior"]
        totals.update(counts)
        reason = "non-private overlap" if counts["records"] else "duplicate hits only"
        windows[f"cell-{i}"] = dict(
            counts,
            cell=i,
            lat=r["lat"],
            lon=r["lon"],
            fit=ledger.diagnostic(fit),
            reason=reason,
            passes=0,
            distinct_pass_sites=0,
        )
    return {
        "windows": windows,
        "totals": totals,
        "binding_gates": {},
        "also_in": {},
        "sites": [],
        "tiers": {k: 0 for k in sweep.swan.TIERS},
        "passes": 0,
        "distinct_pass_sites": 0,
        "screened": totals["screened"],
    }


def aggregate(rows, rung):
    tiers = Counter()
    incremental = []
    gates = Counter()
    passed = []
    for r in rows:
        v = next(v for v in r["rungs"] if v["rung"] == rung)
        tiers[v["shadow_tier"]] += 1
        if v["binding_gate"]:
            gates[v["binding_gate"]] += 1
        if v["shadow_tier"] == "pass":
            ids = [
                r["state"] + ":" + r["county"] + ":" + pid.strip()
                for pid in r["parcel"].split("+")
            ]
            passed.append({"passed": True, "parcel": "+".join(ids)})
            if r.get("R0", {}).get("shadow_tier") != "pass":
                incremental.append(passed[-1])
    return {
        "diagnostic": True,
        "rung": rung,
        "shadow_passes": len(passed),
        "additional_pass_rows": len(incremental),
        "distinct_shadow_sites": len(sweep.swan.pass_sites(passed)),
        "tiers": tiers,
        "binding_gates": gates,
    }


def summary(cells, cards, sites):
    def group(name, r):
        if name == "all":
            return True
        if name in ("OR", "WA"):
            return r["state"] == name
        if name == "steens":
            return r["crest"] == "steens" and r["lat"] <= 43.11
        if name == "warners":
            return r["state"] == "OR" and r["county"] == "Lake"
        if name == "central-wa":
            return r["state"] == "WA" and r["county"] in ("Chelan", "Kittitas")
        return r["crest"] == name

    result = {}
    for name in [
        "all",
        "OR",
        "WA",
        "wallowas",
        "elkhorns",
        "steens",
        "blue",
        "warners",
        "central-wa",
    ]:
        region = [r for r in cells if group(name, r)]
        old = [r for r in cards if group(name, r)]
        new = [r for r in sites if group(name, r)]
        result[name] = {
            "cells": len(region),
            "cards": len(old),
            "sites": len(new),
            "rungs": [
                dict(
                    aggregate(old + new, k),
                    qualifying_cells=sum(
                        r["fits"][k]["floor_m"] is not None for r in region
                    ),
                    existing=aggregate(old, k),
                    sweep=aggregate(new, k),
                )
                for k in RUNGS
            ],
        }
    return result


def publish(p, rows, cells, cards, sites, stats, report):
    from snowrecon_inputs import stamped

    guard()
    if (
        len(cards) != 135
        or len(cells) != 294
        or sum(c["routed"] for c in stats.values()) != len(sites)
    ):
        raise ValueError("Incomplete sweep")
    table = []
    for r in cells:
        key = r["cell"]
        v = dict(r)
        if any(f["floor_m"] is not None for f in r["fits"].values()):
            masks = json.loads((WORK / f"{key}.json").read_bytes())
            coverage = json.loads((WORK / f"{key}.counties").read_bytes())
            v["query_pixels"] = masks["pixels"]
            v["gaps"] = {
                code: n for code, (s, n) in coverage.items() if s not in p.SOURCES
            }
            counts = stats[key].copy()
            counts.pop("above_floor", None)
            v["counts"] = {k: n for k, n in counts.items() if n}
        table.append(v)
    data = {
        "diagnostic": True,
        "cells": table,
        "cards": cards,
        "sites": sites,
        "summary": summary(table, cards, sites),
    }
    OUT.mkdir(exist_ok=True)
    p.save(
        OUT / "sources.json",
        {
            "Douglas": {
                "state": "OR",
                "cells": list(DOUGLAS),
                "url": DOUGLAS_URL,
                "status": "queried",
                "fields": DOUGLAS_FIELDS.split(","),
                "probe_count": json.loads((WORK / "Douglas.source").read_bytes())[
                    "probe_count"
                ],
            }
        },
    )
    p.save(OUT / "report.json", report)
    p.save(
        OUT / "index.json",
        stamped(
            PRODUCT,
            {
                "rows": [],
                "passes": 0,
                "distinct_pass_sites": 0,
                "screened": report["screened"],
            },
        ),
    )
    p.save(OUT / "shadow.json", stamped(SHADOW, data))


def main(root):
    print("Disk preflight in bytes", guard(), flush=True)
    p, rows, prior = inputs(root)
    p.mt.fetch(
        (
            p.mt.CACHE / "tl_2025_us_county.zip",
            sweep.swan.TIGER + "COUNTY/tl_2025_us_county.zip",
        )
    )
    douglas_fetch(p, rows)
    report = r0_report(p, rows, prior)
    cells = grid(p, rows)
    with env():
        cards = existing_cards(p)
    active = acquire(p, cells)
    sites, stats = screen(p, active, prior)
    publish(p, rows, cells, cards, sites, stats, report)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--pnw-root", type=Path, default=us.ROOT)
    main(parser.parse_args().pnw_root)
