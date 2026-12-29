"""Western snow diagnostics. Reads existing screens, never writes a deck."""

import hashlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
import snowrecon_snodas as sn
import snowrecon_us_gates as us

ROOT = us.ROOT
WORK = Path.home() / ".cache/snowrecon/us/snodas-west"
OUT = ROOT / "data/snowrecon_us_snodas_truth_west.json"
# Grid references from #258, indexed in #219.
EAST = {
    "Wallowa high country": 206,
    "Wallowa Lake uplands": 225,
    "Steens": 50,
    "Grant/Baker foothills": 166,
    "Elkhorn crest": 185,
}


def guard():
    WORK.mkdir(parents=True, exist_ok=True)
    free = min(shutil.disk_usage(p).free for p in (WORK, ROOT))
    size = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if free < 5 * 2**30 or size >= 480_000_000:
        raise RuntimeError("Western scratch guard")
    return free, size


def read(name):
    return json.loads((ROOT / "docs" / name).read_bytes())


def targets():
    pnw, nv = [read(f"snowrecon_us/{k}-sweep/fits.json")["rows"] for k in ("pnw", "nv")]
    for name, i in EAST.items():
        yield name, pnw[i], "OR"
    for name, w in read("nevada/report.json")["windows"].items():
        if w["source"] == "nevada":
            closest = min(
                nv,
                key=lambda c: us.sl.distance(
                    (c["lat"], c["lon"]), (w["lat"], w["lon"])
                ),
            )
            yield name, closest, "NV"
    shadow = read("snowrecon_us/or-gaps/shadow.json")
    for row in shadow["sites"] + shadow["cards"]:
        if row["rungs"][1]["shadow_tier"] == "pass":
            yield row["parcel"], row, "shadow"
    for key, rows in (("pnw", pnw), ("nv", nv)):
        for row in rows:
            if row["floor_m"] is not None:
                yield f"{key}-{row['cell']}", row, "calibration"


def retry(fn, *args):
    for attempt in range(5):
        guard()
        try:
            return fn(*args)
        except (requests.RequestException, OSError):
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def terrain(item):
    name, row, _group = item
    guard()
    file = WORK / (hashlib.sha256(name.encode()).hexdigest() + ".json")
    if file.exists():
        return json.loads(file.read_bytes())
    r, c = sn.pixels(row["lat"], row["lon"])
    z = retry(sn.elevations, r, c)
    data = [float(x) if np.isfinite(x) else None for x in z]
    if not any(data):
        raise ValueError(name)
    file.write_text(json.dumps(data))
    return data


def prepare():
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(terrain, targets()))


def paired(row):
    """R2 adds every eligible 60 km COOP to R0. No crest split in this rung."""
    point = row["lat"], row["lon"]
    original = us.floor(*point)
    keys = [
        k
        for k, (_, p) in sorted(us.coop_inventory().items())
        if abs(p[0] - point[0]) <= us.CFG["radius_km"] / 110
        and us.sl.distance(point, p) <= us.CFG["radius_km"]
    ]
    added = [us.coop_metric(k) for k in keys if us.coop_metric(k)]
    fit = us.fitted(original["stations"] + added)
    return (
        {
            k: {f: v[f] for f in ("n", "r2", "floor_m", "se_m")}
            for k, v in [("R0", original), ("R2", fit)]
        },
        [a["id"] for a in added],
        [[a["id"], a["elev_m"], a["snow_days"]] for a in fit["stations"]],
    )


def stations():
    from unittest.mock import patch

    cached = us.sl.CACHE
    fetch = us.sl.fetch

    def local(name, url):
        if (cached / name).exists():
            return (cached / name).read_text()
        guard()
        with patch.object(us.sl, "CACHE", WORK):
            return fetch(name, url)

    with patch.object(us.sl, "fetch", local):
        for name, row, group in targets():
            path = WORK / (hashlib.sha256(name.encode()).hexdigest() + ".fits")
            if path.exists() and "station_sample" in json.loads(path.read_bytes()):
                continue
            fits, ids, sample = paired(row)
            if group != "shadow" and fits["R0"]["floor_m"] != row["floor_m"]:
                raise ValueError((name, fits, row))
            if (
                group == "shadow"
                and fits["R2"]["floor_m"] != row["rungs"][1]["fit"]["floor_m"]
            ):
                raise ValueError((name, fits, row))
            path.write_text(
                json.dumps({"fits": fits, "coop": ids, "station_sample": sample})
            )
            print(name, fits["R2"]["floor_m"], flush=True)


def ids(row):
    return [x.strip() for x in row["parcel"].split("+")]


def east_shapes(rows):
    """Only fetch taxlot ID and geometry for already-published assembly members."""
    from shapely.geometry import shape
    from snowrecon_east_or import SOURCES

    result = {}
    for county in sorted({r["county"] for r in rows}):
        source, _, fields = SOURCES[county]
        field = fields.split(",")[0]
        wanted = sorted({p for r in rows if r["county"] == county for p in ids(r)})
        for i in range(0, len(wanted), 30):
            batch = wanted[i : i + 30]
            dest = WORK / f"{county}-{i}.geo"
            if not dest.exists():
                guard()
                terms = [
                    p.split("-")[0] if county == "Wallowa" else "'" + p + "'"
                    for p in batch
                ]
                params = {
                    "where": field + " IN (" + ",".join(terms) + ")",
                    "outFields": fields,
                    "outSR": 4326,
                    "geometryPrecision": 7,
                    "f": "geojson",
                }
                resp = requests.get(source + "/query", params=params, timeout=80)
                resp.raise_for_status()
                features = resp.json()["features"]
                polygons = {}
                for f in features:
                    a = f["properties"]
                    if set(a) != set(fields.split(",")):
                        raise ValueError("Unexpected fields")
                    key = (
                        str(a[field])
                        if county != "Wallowa"
                        else f"{a['OBJECTID']}-{a['Taxlot']}"
                    )
                    if key not in batch or key in polygons:
                        raise ValueError("Unexpected or duplicate lot")
                    polygons[key] = f["geometry"]
                if sorted(polygons) != batch:
                    raise ValueError((county, len(batch), len(polygons)))
                dest.write_text(json.dumps(polygons))
            for pid, geo in json.loads(dest.read_bytes()).items():
                result[county, pid] = shape(geo)
    return result


def washington(row, folder, cell):
    from shapely.geometry import shape
    from shapely.ops import unary_union

    source = WORK.parent / folder / f"{cell}-WA.lots"
    rows = json.loads(source.read_bytes())
    for key in ids(row):
        shapes = [
            shape(f["geometry"])
            for f in rows
            if str(f["properties"]["ORIG_PARCEL_ID"]).strip() == key
        ]
        if not shapes:
            raise ValueError((cell, key))
        yield unary_union(shapes)


def parcels():
    """Resolve each assembly member independently. Count a repeated lot once per area."""
    from shapely.geometry import shape
    from shapely.ops import unary_union

    east = read("snowrecon_us/east-or/index.json")["rows"]
    shapes = east_shapes(east)
    grid = read("snowrecon_us/pnw-sweep/fits.json")["rows"]
    groups = {}

    def add(name, row, polys):
        if len(polys) != len(ids(row)):
            raise ValueError(name)
        if "geometry" in row:
            union = unary_union(polys)
            outline = shape(row["geometry"])
            if union.symmetric_difference(outline).area > 0.01 * outline.area:
                raise ValueError(("geometry mismatch", name, row["parcel"]))
        else:
            from pyproj import Geod

            area = abs(
                Geod(ellps="WGS84").geometry_area_perimeter(unary_union(polys))[0]
            )
            if abs(area - row["m2"]) > row["m2"] * 0.01:
                raise ValueError(("shadow area mismatch", name))
        for pid, g in zip(ids(row), polys):
            groups.setdefault(name, {})[pid] = g

    for r in east:
        name = {
            "Harney": "Steens",
            "Grant": "Grant/Baker foothills",
            "Baker": "Grant/Baker foothills",
        }.get(r["county"])
        if not name:
            name = min(
                list(EAST)[:2],
                key=lambda a: us.sl.distance(
                    (r["lat"], r["lon"]), (grid[EAST[a]]["lat"], grid[EAST[a]]["lon"])
                ),
            )
        add(name, r, [shapes[r["county"], pid] for pid in ids(r)])
    for r in read("nevada/index.json")["rows"]:
        add(r["area"].split(" · ")[0], r, list(map(shape, r["parcel_shapes"])))
    for name, r, kind in targets():
        if kind == "shadow":
            add(
                name,
                r,
                [shapes["Baker", name]]
                if r["state"] == "OR"
                else list(washington(r, "or-gaps", r["cell"])),
            )
    for deck in ("pnw-sweep", "pnw-assemblies", "orwa-assemblies-2"):
        for r in read(f"snowrecon_us/{deck}/index.json")["rows"]:
            cell = int(r["zone"].split("-")[1])
            if "parcels" in r:
                polys = list(map(shape, r["parcels"]))
            elif len(ids(r)) == 1:
                polys = [shape(r["geometry"])]
            else:
                polys = list(washington(r, "pnw-sweep", cell))
            add(f"pnw-{cell}", r, polys)
    groups["Elkhorn crest"] = groups.get("pnw-185", {})
    return groups


def extrema(job):
    """Sample individual lots from aligned 30 m windows, including each centre inside."""
    from rasterio.features import geometry_mask
    from rasterio.io import MemoryFile
    from rasterio.transform import from_bounds
    from shapely.ops import unary_union

    guard()
    epsg, features = job
    key = hashlib.sha256(
        str(epsg).encode() + b"".join(p.wkb for p in features.values())
    ).hexdigest()
    path = WORK / f"relief-{key}.json"
    if path.exists():
        return json.loads(path.read_bytes())
    left, bottom, right, top = unary_union(list(features.values())).bounds
    size = max(int(np.ceil((right - left) / 30)), int(np.ceil((top - bottom) / 30))) + 2
    if size > 1800:
        raise ValueError("oversize window")
    bounds = (left - 30, bottom - 30, left - 30 + size * 30, bottom - 30 + size * 30)
    params = {
        "bbox": ",".join(map(str, bounds)),
        "bboxSR": epsg,
        "imageSR": epsg,
        "size": f"{size},{size}",
        "format": "tiff",
        "pixelType": "F32",
        "f": "image",
        "interpolation": "RSP_BilinearInterpolation",
    }
    response = requests.get(sn.DEM, params=params, timeout=90)
    response.raise_for_status()
    with MemoryFile(response.content) as mem, mem.open() as ds:
        if ds.crs.to_epsg() != epsg or not ds.transform.almost_equals(
            from_bounds(*bounds, size, size)
        ):
            raise ValueError("parcel alignment")
        z = ds.read(1, masked=True).filled(np.nan)
        result = {}
        for uid, g in features.items():
            v = z[geometry_mask([g], z.shape, ds.transform, invert=True)]
            if (
                not len(v)
                or not np.isfinite(v).all()
                or v.min() < -100
                or v.max() > 6000
            ):
                raise ValueError("parcel elevation gap")
            result[uid] = [float(v.min()), float(v.max())]
    path.write_text(json.dumps(result))
    return result


def sample_parcels():
    from collections import defaultdict

    from pyproj import Transformer
    from shapely.ops import transform

    groups = parcels()
    projects = {
        k: Transformer.from_crs(4326, k, always_xy=True).transform
        for k in (32610, 32611)
    }
    windows = defaultdict(dict)
    aliases = defaultdict(list)
    for name, parts in groups.items():
        for geom in parts.values():
            epsg = 32610 if geom.centroid.x < -120 else 32611
            g = transform(projects[epsg], geom)
            block = epsg, int(g.centroid.x // 12000), int(g.centroid.y // 12000)
            uid = hashlib.sha256(g.wkb).hexdigest()
            windows[block][uid] = g
            aliases[uid].append(name)
    values = defaultdict(list)
    jobs = [(epsg, v) for (epsg, _, _), v in windows.items()]
    with ThreadPoolExecutor(3) as pool:
        for part in pool.map(lambda job: retry(extrema, job), jobs):
            for uid, pair in part.items():
                for name in aliases[uid]:
                    values[name].append(pair)
    if {k: len(v) for k, v in values.items()} != {k: len(v) for k, v in groups.items()}:
        raise ValueError("incomplete private sample")
    (WORK / "lots.json").write_text(
        json.dumps({k: sorted(v) for k, v in values.items()})
    )


def counts(pairs, floor):
    if floor is None:
        return None
    return sum(
        high - max(low, floor) >= us.CFG["minimum_vertical_m"] for low, high in pairs
    )


def calibration(rows, bracketed=False):
    usable = [
        r
        for r in rows
        if r["snodas_floor_m"] is not None and (not bracketed or not r["extrapolated"])
    ]
    differences = [r["snodas_floor_m"] - r["fits"]["R0"]["floor_m"] for r in usable]
    return {
        "cells": len(rows),
        "n": len(usable),
        "bias_m": float(np.mean(differences)) if usable else None,
        "rmse_m": float(np.sqrt(np.mean(np.square(differences)))) if usable else None,
    }


def verdict(row):
    n = row["private_parcels"]
    model = row["snodas_floor_m"]
    if model is None:
        return "No positive, estimable SNODAS crossing. No private vertical count inferred."
    caveat = (
        "extrapolated outside local elevations"
        if row["extrapolated"]
        else "within local elevations"
    )
    conclusion = (
        f"{row['above_150_m']['SNODAS']} of {n} published lots retain 150 m."
        if n
        else "No published lots in this window."
    )
    return f"SNODAS crossing {caveat}. {conclusion}"


def jurisdiction(row, group):
    if group == "shadow":
        return row["state"]
    if group != "calibration":
        return group
    if not row["inside"]:
        return "outside"
    if "intersects" in row:
        return "NV"
    import snowrecon_pnw_sweep as pnw
    from shapely.geometry import Point

    return next(
        pnw.STATES[code[:2]]
        for code, (_, shape) in pnw.counties().items()
        if shape.covers(Point(row["lon"], row["lat"]))
    )


def comparison(target, snow, pairs):
    name, row, group = target
    state = jurisdiction(row, group)
    digest = hashlib.sha256(name.encode()).hexdigest()
    station = json.loads((WORK / (digest + ".fits")).read_bytes())
    r, c = sn.pixels(row["lat"], row["lon"])
    heights = np.asarray(terrain(target), dtype=np.float32)
    days = snow[r, c]
    keep = np.isfinite(heights) & np.isfinite(days)
    model = sn.fit(heights, days)
    vertical = {k: counts(pairs, v["floor_m"]) for k, v in station["fits"].items()}
    vertical["SNODAS"] = counts(pairs, model["snodas_floor_m"])
    result = dict(
        diagnostic=True,
        id=name,
        group=group,
        state=state,
        cell=row.get("cell"),
        lat=row["lat"],
        lon=row["lon"],
        **station,
        **model,
        pixels=len(r),
        private_parcels=len(pairs),
        above_150_m=vertical,
        samples=[
            [int(i), float(z), round(float(y) * len(sn.YEARS))]
            for i, z, y in zip((r * sn.WIDTH + c)[keep], heights[keep], days[keep])
        ],
        elevation_ranges_m=pairs,
    )
    if group in ("OR", "NV"):
        result["verdict"] = verdict(result)
    return result


def shadow_summary():
    """Use #225's parcel-connected site definition and show its source counts."""
    data = read("snowrecon_us/or-gaps/shadow.json")
    result = {}
    for state in ("OR", "WA"):
        r2 = next(x for x in data["summary"][state]["rungs"] if x["rung"] == "R2")
        result[state] = {
            "configurations": r2["shadow_passes"],
            "distinct_sites": r2["distinct_shadow_sites"],
        }
    return result


def build():
    guard()
    snow = sn.counts()
    lots = json.loads((WORK / "lots.json").read_bytes())
    rows = [comparison(item, snow, lots.get(item[0], [])) for item in targets()]
    cells = [r for r in rows if r["group"] == "calibration" and r["state"] != "outside"]
    stats = {}
    for region in ("all", "OR", "WA", "NV"):
        selected = [r for r in cells if region == "all" or r["state"] == region]
        stats[region] = {
            "all_fits": calibration(selected),
            "within_sample": calibration(selected, True),
        }
    return {
        "diagnostic": True,
        "station_sample": "Triplet or GHCN ID, elevation in metres, annual mean days at >=50 cm. R0 uses SNOTEL, R2 additionally uses the listed COOP stations.",
        "interpretation": "Sensitivity only. No new gating floor. SNODAS assimilates observations and is not independent ground truth. December–March depth-days are shorter in scope than the annual station metric.",
        "source": sn.URL,
        "years": sn.YEARS,
        "months": [12, 1, 2, 3],
        "depth_mm": sn.MM,
        "target_days": 113.24,
        "pixel_sample": "Within 5 km. Columns are local row times grid width plus column, 3DEP mean metres, and total days at depth over ten complete winters.",
        "coverage": "Eastern Oregon uses the #258 cell references. Wallowa County rows go to the nearer of the two centres. Harney represents Steens, Grant and Baker represent the foothills, and cell 185 represents the Elkhorn crest. Nevada uses each #218 window and its nearest sweep centre. The 5 km radius samples snow, not parcel extent. Shadow rows use #225 centroids.",
        "private_sample": "Each member measured separately using 30 m 3DEP centres. Count if high minus max(low, floor) >= 150 m. Sorted elevation ranges are anonymous and repeated lots count once within each area. Null means no floor. Zero lots means no published sample.",
        "calibration_basis": "SNODAS minus R0 at qualified inside cells only. Boundary centres outside the study area are retained separately. Within-sample fits exclude crossings beyond the range of local elevations.",
        "calibration": stats,
        "shadow_summary": shadow_summary(),
        "rows": rows,
    }


def publish(data):
    output = us.stamped(str(OUT.relative_to(ROOT)), data)
    OUT.write_text(json.dumps(output, allow_nan=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    print("Free and scratch bytes", guard(), flush=True)
    if not all((sn.CACHE / f"{year}.npz").is_file() for year in sn.YEARS):
        raise SystemExit("Run snowrecon_snodas.py to completion first.")
    prepare()
    stations()
    sample_parcels()
    publish(build())
    print("Free and scratch bytes", guard())
