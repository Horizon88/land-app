"""Audit OR and WA R0 coverage and recover parcels without changing prior decks."""

import json
import shutil
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio
import shapely as sh
import snowrecon_pnw_sweep as p
from affine import Affine
from rasterio.merge import merge
from scipy.ndimage import binary_erosion
from snowrecon_pnw_sweep import sweep, us

GIB = 2**30
D = (60, 61, 79, 80, 98, 99)
PRIORITY = (250, 251, 269, 270, 308, 328, 347, 184, 185, 203, 204, 223)
CONCLUSION = "The Wallowas and Steens lack a qualifying R0 snow fit. The Warners have no R0 high pixels. The Blues and Grant/Baker foothills produced no new R0 passes. No private taxlot touches the R0 high mask on the Elkhorn crest line. R2 would add one Baker County site, 10S43E02300."
WORK: Path
PRODUCT = "docs/snowrecon_us/pnw-recovery/index.json"
PIN = "bb31e2a49447b99a823003342f8b3a508b998364"
CACHE = p.WORK.parent / "or-gaps"
OUT = p.OUT.parent / "pnw-recovery"
CLOSE = p.OUT.parent / "east-or/closeout.json"
DOUGLAS = (
    "https://services6.arcgis.com/nxEeSkbuddqUS9zv/arcgis/rest/services/DouglasCountyORData/FeatureServer/7",
    "TAXID,MTLACREAGE,PROPCLASS",
)
SOURCES = {**p.SOURCES, "Douglas": DOUGLAS}


def read(path):
    return json.loads(path.read_bytes())


def guard():
    free = min(shutil.disk_usage(x).free for x in (WORK, OUT.parent))
    size = sum(x.stat().st_size for x in WORK.rglob("*") if x.is_file())
    if free < 5 * GIB or size >= 2 * GIB:
        raise RuntimeError(("Disk guard", free, size))
    return free, size


def active():
    rows = p.active(read(p.OUT / "fits.json")["rows"])
    return sorted(
        rows,
        key=lambda r: (
            PRIORITY.index(r["cell"]) if r["cell"] in PRIORITY else 1000 + r["cell"]
        ),
    )


def unpack(base, key):
    meta = read(base / f"{key}.json")
    data = np.frombuffer(
        zlib.decompress((base / f"{key}.bits").read_bytes()), dtype="uint8"
    )
    return np.unpackbits(data).reshape(meta["shape"]), Affine(*meta["affine"])


def sources(k):
    return sorted({s for s, n in read(p.WORK / f"{k}.counties").values()})


def parity(job, serial=False):
    key, source = job
    guard()
    base = CACHE if source == "Douglas" else p.WORK
    dest = WORK / f"{key}-{source}.batch"
    if dest.exists():
        return read(dest)
    a, grid = unpack(base, key)
    ids = set()
    batches = []
    for geom in sweep.batches(a, grid):
        args = {
            "where": "1=1",
            "geometry": geom,
            "geometryType": "esriGeometryPolygon",
            "inSR": 4326,
        }
        for attempt in range(3):
            n = p.request(source, **args, returnCountOnly="true")["count"]
            found = (
                p.request(source, **args, returnIdsOnly="true").get("objectIds") or []
            )
            if len(set(found)) == n:
                break
        else:
            raise ValueError(("parity", key, source))
        batches.append(
            {"expected": n, "received": len(set(found)), "requeries": attempt}
        )
        ids.update(found)
    name = f"{key}-{source}.lots"
    old = read(base / name)
    retry = len(ids) != len(old)
    if retry and not serial:
        return None
    if retry:
        p.save(WORK / f"{key}.json", read(base / f"{key}.json"))
        shutil.copyfile(base / f"{key}.bits", WORK / f"{key}.bits")
        with patch.object(p, "WORK", WORK):
            p.acquire((key, source))
    rows = read(WORK / name) if retry else old
    if len(rows) != len(ids):
        raise ValueError(("short page", key, source))
    if source == "WA" and {r["properties"]["OBJECTID"] for r in rows} != ids:
        raise ValueError(("object IDs", key))
    result = {
        "cell": key,
        "source": source,
        "batches": batches,
        "distinct": len(ids),
        "received": len(rows),
        "original": len(old),
        "requeried": retry,
    }
    p.save(dest, result)
    print(key, source, len(ids), len(batches), flush=True)
    return result


def all_batches():
    jobs = [(r["cell"], s) for r in active() for s in sources(r["cell"])]
    with patch.object(p, "SOURCES", SOURCES), ThreadPoolExecutor(4) as pool:
        results = list(pool.map(parity, jobs))
    with patch.object(p, "SOURCES", SOURCES):
        return [v or parity(job, serial=True) for job, v in zip(jobs, results)]


AREAS = ("Wallowa", "Harney", "Lake", "Grant", "Baker", "Union", "Umatilla")
RUNGS = ("R0", "R1", "R2")


@lru_cache(None)
def states():
    return {
        s: sh.union_all(
            [g for code, (_, g) in p.counties().items() if code.startswith(code2)]
        )
        for code2, s in p.STATES.items()
    }


def location(r):
    point = sh.Point(r["lon"], r["lat"])
    return next(
        (
            name
            for code, (name, b) in p.counties().items()
            if code.startswith("41") and b.covers(point)
        ),
        None,
    )


def env():
    return rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MAX_RETRY="4",
        GDAL_HTTP_TIMEOUT="120",
        GDAL_CACHEMAX=96000000,
    )


def diagnostic_fits(r, county):
    crest = {
        "Wallowa": "wallowas",
        "Baker": "wallowas" if r["lon"] >= -117.8 else "elkhorns",
        "Union": "elkhorns" if r["lon"] >= -118.5 else "blue",
        "Grant": "blue",
        "Umatilla": "blue",
        "Harney": "steens",
        "Lake": "cascades",
    }[county]
    with patch.dict(
        us.CFG["diagnostics"]["crests"],
        cascades=read(WORK / "snowrecon_or_gaps_crest.json"),
    ):
        fits = us.station_ladder(r["lat"], r["lon"], "OR", crest)
    return {
        k: {m: f[m] for m in ("n", "r2", "floor_m", "se_m")} for k, f in fits.items()
    }


def surface(r):
    # rasterio.merge reads each source path in turn, closing it before opening the next.
    tiles = sweep.sources(r)
    a, t = merge(
        [p.dem(k) for k in tiles],
        bounds=sweep.bounds(r),
        nodata=np.nan,
        dtype="float32",
    )
    return a[0], t


def coverage(r, shadow):
    key = r["cell"]
    county = location(r)
    path = WORK / f"{key}.coverage"
    if path.exists():
        return read(path)
    guard()
    result = {"cell": key}
    fits = {}
    if county in AREAS:
        fits = diagnostic_fits(r, county)
        if key in shadow and fits != shadow[key]["fits"]:
            raise ValueError(("ladder changed", key))
        if fits["R0"]["floor_m"] != r["floor_m"]:
            raise ValueError("R0 mismatch")
        result.update(county=county, fits=fits)
    if r["floor_m"] is None and not any(
        f["floor_m"] is not None for f in fits.values()
    ):
        p.save(path, result)
        return result
    b = sweep.bounds(r)
    cell = sh.box(*b)
    z, grid = surface(r)
    land = p.land().intersection(cell)
    inside = sweep.raster([land], z.shape, grid)
    void = inside & (~np.isfinite(z) | (z < -500))
    result.update(
        state_pixels=int(inside.sum()),
        void_pixels=int(void.sum()),
        seam=len(sweep.sources(r)) > 1,
        border=any(g.boundary.intersects(cell) for g in states().values()),
    )
    if void.any():
        raise ValueError(("Recheck voids", key, int(void.sum())))
    if r["floor_m"] is not None:
        high = inside & (z >= r["floor_m"] + us.CFG["minimum_vertical_m"])
        expected = zlib.decompress((p.OUT / f"masks/{key}.bin").read_bytes())
        if np.packbits(high).tobytes() != expected:
            raise ValueError(("Changed R0 high mask", key))
        result.update(high=int(high.sum()), covered=int(np.isfinite(z[inside]).sum()))
    if county in AREAS or key in D:
        blocked = np.zeros(z.shape, bool)
        for tree in (p.public("WA")[0], p.public("OR")[0], p.tribal()):
            ids = tree.query(cell)
            if len(ids):
                blocked |= sweep.raster(tree.geometries[ids], z.shape, grid)
        allowed = inside & ~binary_erosion(blocked, iterations=2)
        if key in D:
            douglas = sweep.raster([p.counties()["41019"][1]], z.shape, grid)
            result["douglas_pixels"] = int(douglas.sum())
            result["douglas_high"] = int((high & douglas).sum())
            if not np.array_equal(high & allowed & douglas, unpack(CACHE, key)[0]):
                raise ValueError(("Douglas mismatch", key))
        if county in AREAS:
            union = np.zeros(z.shape, bool)
            for rung, fit in fits.items():
                if fit["floor_m"] is None:
                    continue
                mask = allowed & (z >= fit["floor_m"] + us.CFG["minimum_vertical_m"])
                (WORK / f"{key}.{rung}").write_bytes(
                    zlib.compress(np.packbits(mask).tobytes(), 9)
                )
                union |= mask
            base = p.WORK if r["floor_m"] is not None else CACHE
            previous = unpack(base, key)[0]
            if key in shadow and not np.array_equal(union, previous):
                raise ValueError(("Diagnostic mismatch", key))
            result["extra_pixels"] = int((union & ~previous.astype(bool)).sum())
            p.save(
                WORK / f"{key}.json", {"shape": list(z.shape), "affine": list(grid)[:6]}
            )
            (WORK / f"{key}.bits").write_bytes(
                zlib.compress(np.packbits(union).tobytes(), 9)
            )
    p.save(path, result)
    print(
        "cell",
        key,
        result.get("void_pixels"),
        result.get("extra_pixels"),
        guard(),
        flush=True,
    )
    return result


def scan_coverage():
    shadow = {r["cell"]: r for r in read(WORK / "shadow.json")["cells"]}
    rows = active() + [
        r
        for r in read(p.OUT / "fits.json")["rows"]
        if r["cell"] in shadow and location(r) in AREAS
    ]
    with env():
        return [coverage(r, shadow) for r in rows]


def historic():
    """Preserve original first-cell attribution independently of processing priority."""
    rows = p.active(read(p.OUT / "fits.json")["rows"])
    records, _stats, shapes = p.read_data(rows)
    with patch.multiple(p, WORK=CACHE, SOURCES=SOURCES):
        d, _, _ = p.read_data([{"cell": k} for k in D])
    records.update(d)
    return {
        uid: parts
        for uid, parts in records.items()
        if len(parts) > 1 or next(iter(parts.values()))[1].geom_type != "Polygon"
    }, shapes


def source_for(code):
    return "WA" if code.startswith("53") else p.counties()[code][0]


def lookup(job):
    code, ids = job
    source = source_for(code)
    fields = SOURCES[source][1]
    dest = WORK / f"{code}.matches"
    if dest.exists():
        return
    field = {"WA": "ORIG_PARCEL_ID", "Clackamas": "TLNO"}.get(
        source, fields.split(",")[0]
    )
    # Recover exact source formatting rather than comparing whitespace-normalized IDs in SQL.
    raw = set()
    base = CACHE if source == "Douglas" else p.WORK
    for path in base.glob(f"*-{source}.lots"):
        if source == "Douglas" and int(path.stem.split("-")[0]) not in D:
            continue
        for f in read(path):
            props = f["properties"]
            uid = p.identify(source, props)
            if uid and uid[0] == code and uid[1] in ids:
                raw.add(str(props[field]))
    where = (
        field
        + " IN ("
        + ",".join("'" + i.replace("'", "''") + "'" for i in sorted(raw))
        + ")"
    )
    if source == "WA":
        where = f"COUNTY_NM='{int(code[2:])}' AND " + where
    n = p.request(source, where=where, returnCountOnly="true")["count"]
    features = p.request(
        source,
        where=where,
        outFields=fields,
        outSR=4326,
        returnGeometry="true",
        geometryPrecision=8,
        f="geojson",
    )["features"]
    if len(features) != n:
        raise ValueError(("Short key lookup", code))
    result = defaultdict(list)
    for f in features:
        if not set(f["properties"]) <= set(fields.split(",")) | {"OBJECTID", "FID"}:
            raise ValueError("unexpected fields")
        props = {k: f["properties"][k] for k in fields.split(",")}
        uid = p.identify(source, props)
        if uid and uid[0] == code and uid[1] in ids:
            result[uid[1]].append(f["geometry"])
    guard()
    p.save(dest, result)
    print(code, n, len(ids), len(result), sorted(ids - result.keys()), flush=True)


def verify_keys(records):
    groups = defaultdict(set)
    for code, pid in records:
        groups[code].add(pid)
    with patch.object(p, "SOURCES", SOURCES), ThreadPoolExecutor(3) as pool:
        list(pool.map(lookup, sorted(groups.items())))


def consolidate(parts, features):
    """Only match county-qualified source IDs whose current shape includes all historic pieces."""
    unique = {}
    for feature in features:
        if not feature:
            return None
        g = sh.geometry.shape(feature)
        if (
            g.is_empty
            or not g.is_valid
            or g.geom_type not in ("Polygon", "MultiPolygon")
        ):
            return None
        unique[sh.normalize(g).wkb] = g
    if not unique or not all(sh.normalize(g).wkb in unique for _, g in parts.values()):
        return None
    geom = sh.union_all(list(unique.values()))
    if (
        not geom.is_valid
        or sum(g.area for g in unique.values()) > geom.area * 1.0000001
    ):
        return None
    return geom, len(features) - len(unique)


def exclusion(code, g):
    _county, border = p.counties()[code]
    if not border.covers(g.centroid) or not p.land().covers(g):
        return "outside"
    if len(p.tribal().query(g, predicate="intersects")):
        return "tribal"
    tree = p.public(p.STATES[code[:2]])[0]
    if any(
        not g.touches(tree.geometries[i]) for i in tree.query(g, predicate="intersects")
    ):
        return "public"
    return None


def resolve(records):
    prior, orid = p.existing()
    for row in read(p.OUT / "index.json")["rows"]:
        for pid in row["parcel"].split("+"):
            prior[row["county"], p.canonical(pid)].add(row["snowrecon_id"])
    catalog = {f.stem: read(f) for f in WORK.glob("*.matches")}
    audit = []
    resolved = {}
    for (code, pid), parts in sorted(records.items()):
        county = p.counties()[code][0]
        key = next(iter(parts.values()))[0]
        features = catalog[code].get(pid, [])
        row = {
            "code": code,
            "parcel": pid,
            "cell": key,
            "source_rows": len(features),
            "original_shapes": len(parts),
        }
        audit.append(row)
        match = consolidate(parts, features)
        if not match:
            row.update(status="unresolved")
            continue
        g, duplicates = match
        resolved[code, pid] = g
        status = exclusion(code, g)
        if prior[county, p.canonical(pid)] or (
            code.startswith("41")
            and any(
                g.intersects(h) and g.intersection(h).area > 0.01 * min(g.area, h.area)
                for h in orid.values()
            )
        ):
            status = "prior"
        row.update(
            status=status or "private",
            duplicates=duplicates,
            components=len(sh.get_parts(g)),
        )
    return audit, resolved


def routes(audit, resolved, shapes):
    rows = []
    by_cell = defaultdict(Counter)
    with env():
        for item in audit:
            if item["status"] != "private":
                continue
            code, pid, key = item["code"], item["parcel"], item["cell"]
            g = resolved[code, pid]
            for i, part in enumerate(sorted(sh.get_parts(g), key=lambda h: -h.area), 1):
                guard()
                counts = sweep.c.counts()
                selected = p.route(key, code, {pid: part}, shapes[key], counts)
                by_cell[key].update(counts)
                for r in selected:
                    r["snowrecon_id"] = f"REC-{code}-{pid}-{i}"
                    r.update(component=i, components=item["components"])
                    rows.append(r)
                    print(
                        r["parcel"],
                        i,
                        r["tier"],
                        r["binding_gate"],
                        r["drop"],
                        r["vert_above_snowline_m"],
                        r["return_15_25_m"],
                        flush=True,
                    )
    return rows, by_cell


def parcel_counts(entry, r, resolved):
    """Count unique eligible parcels with positive area inside a rung's high pixels."""
    from rasterio.features import shapes

    key = r["cell"]
    result = {k: None for k in RUNGS}
    if "extra_pixels" not in entry:
        return result, 0
    guard()
    base = p.WORK if r["floor_m"] is not None else CACHE
    if entry["extra_pixels"]:
        base = WORK
        with patch.object(p, "WORK", WORK):
            counties = p.sources_for(r)
            p.save(WORK / f"{key}.counties", counties)
            for s in sorted({s for s, n in counties.values()}):
                p.acquire((key, s))
    with patch.object(p, "WORK", base):
        records, _, _ = p.read_data([r])
    eligible = {}
    for uid, parts in records.items():
        g = resolved.get(uid)
        if g is None:
            g = sh.union_all([x for _, x in parts.values()])
            if not g.is_valid:
                raise ValueError(uid)
        if not exclusion(uid[0], g):
            eligible[uid] = g
    info = read(WORK / f"{key}.json")
    transform = Affine(*info["affine"])
    crest = sh.LineString(
        [(x, y) for y, x in us.CFG["diagnostics"]["crests"]["elkhorns"]["line"]]
    )
    crest_hits = 0
    for k, f in entry["fits"].items():
        if f["floor_m"] is None:
            continue
        raw = zlib.decompress((WORK / f"{key}.{k}").read_bytes())
        mask = np.unpackbits(np.frombuffer(raw, "uint8")).reshape(info["shape"])
        result[k] = 0
        if not eligible or not mask.any():
            continue
        pixels = sh.STRtree(
            [
                sh.make_valid(sh.geometry.shape(feat))
                for feat, _ in shapes(mask, mask=mask.astype(bool), transform=transform)
            ]
        )
        for g in eligible.values():
            matches = pixels.query(g, predicate="intersects")
            high = [
                pixels.geometries[j]
                for j in matches
                if not g.touches(pixels.geometries[j])
            ]
            if high:
                result[k] += 1
                if k == "R0" and any(crest.intersects(g.intersection(h)) for h in high):
                    crest_hits += 1
    return result, crest_hits


def cell_of(v):
    return round((v["lat"] - 42) / 0.32) * 19 + round((v["lon"] + 123.6) / 0.4)


def closeout(entries, resolved):
    shadow = read(WORK / "shadow.json")
    cells = read(p.OUT / "fits.json")["rows"]
    by_cell = defaultdict(list)
    for v in shadow["cards"]:
        by_cell[cell_of(v)].append(v)
    for v in shadow["sites"]:
        if v["state"] == "OR":
            by_cell[v["cell"]].append(v)
    table = []
    for entry in sorted(entries, key=lambda r: r["cell"]):
        if "county" not in entry:
            continue
        key = entry["cell"]
        r = cells[key]
        counts, crest_hits = parcel_counts(entry, r, resolved)
        tiers = {
            k: Counter(
                t["shadow_tier"]
                for v in by_cell[key]
                for t in v["rungs"]
                if t["rung"] == k
            )
            for k in ("R1", "R2")
        }
        table.append(
            {
                "diagnostic": True,
                "cell": key,
                "lat": r["lat"],
                "lon": r["lon"],
                "county": entry["county"],
                "fits": entry["fits"],
                "private_above": counts,
                "crest_r0": crest_hits,
                "shadow_tiers": tiers,
            }
        )
    if sum(sum(v["shadow_tiers"]["R2"].values()) for v in table) != len(
        shadow["cards"]
    ) + sum(v["state"] == "OR" for v in shadow["sites"]):
        raise ValueError("Incomplete OR shadow crosswalk")
    added = []
    for v in shadow["cards"] + shadow["sites"]:
        if v["state"] != "OR":
            continue
        r2 = next(t for t in v["rungs"] if t["rung"] == "R2")
        if r2["shadow_tier"] == "pass":
            added.append(
                {
                    "diagnostic": True,
                    "rung": "R2",
                    "parcel": v["parcel"],
                    "county": v["county"],
                    "lat": v["lat"],
                    "lon": v["lon"],
                    "m2": v["m2"],
                    "return_15_25_m": v["return_15_25_m"],
                    "centroid_fit": r2["fit"],
                    "vert_above_floor_m": r2["vert_above_floor_m"],
                    "capacity_days": r2["capacity_days"],
                }
            )
    areas = {
        "Wallowas": ("Wallowa",),
        "Steens": ("Harney",),
        "Warners": ("Lake",),
        "Grant and Baker foothills": ("Grant", "Baker"),
        "North Blues": ("Union", "Umatilla", "Grant"),
        "Elkhorn crest": ("Union", "Baker"),
    }
    scopes = {}
    for label, counties in areas.items():
        scope = [v for v in table if v["county"] in counties]
        if label == "Elkhorn crest":
            scope = [v for v in table if v["cell"] in (184, 185, 203, 204, 223)]
        if label == "Steens":
            scope = [v for v in scope if v["lat"] <= 43.11]
        if label == "Wallowas":
            scope = [
                v
                for v in table
                if v["county"] == "Wallowa"
                or (v["county"] == "Baker" and v["lon"] >= -117.8)
            ]
        scopes[label] = {
            "cells": [v["cell"] for v in scope],
            "r0_fits": sum(v["private_above"]["R0"] is not None for v in scope),
            "r0_touch": any(v["private_above"]["R0"] for v in scope),
        }
    line = sh.LineString(
        [(x, y) for y, x in us.CFG["diagnostics"]["crests"]["elkhorns"]["line"]]
    )
    crest_cells = [
        v["cell"] for v in table if line.intersects(sh.box(*sweep.bounds(v)))
    ]
    crest_count = sum(v["crest_r0"] for v in table)
    if crest_count or [v["parcel"] for v in added] != ["10S43E02300"]:
        raise ValueError("Review changed close-out findings")
    return {
        "diagnostic": True,
        "shadow_commit": PIN,
        "areas": scopes,
        "cells": table,
        "crest_cells": crest_cells,
        "crest_r0": crest_count,
        "r2_additions": added,
        "conclusion": CONCLUSION,
    }


def stage():
    import subprocess

    for path, digest in {
        "docs/snowrecon_us/or-gaps/shadow.json": "57f8e46da0968b8218ac52ad1d7bbf38216ccd8fc6a23160eefb7e5fa463c800",
        "docs/snowrecon_us/or-gaps/report.json": "5f282d1169e63420390859990cb65dad62bdf1a3c134211187334d5f4ec768fb",
        "scripts/snowrecon_or_gaps_crest.json": "daa613c60951d828ec868a6b8a14751f35becff6ae77054aea0049cf5cf49d4f",
    }.items():
        target = WORK / Path(path).name
        target.write_bytes(subprocess.check_output(["git", "show", PIN + ":" + path]))
        if us.file_digest(target) != digest:
            raise ValueError(path)


def audit_source(pr, entries, batches, ledger):
    douglas = pr == 225
    cells = []
    for v in entries:
        if "high" not in v or (douglas and v["cell"] not in D):
            continue
        size = v["douglas_pixels" if douglas else "state_pixels"]
        cells.append(
            {
                "cell": v["cell"],
                "pixels": size,
                "covered": size if douglas else v["covered"],
                "high": v["douglas_high" if douglas else "high"],
                "void_pixels": v["void_pixels"],
                "border": v["border"],
                "seam": v["seam"],
            }
        )
    ids = [v for v in ledger if (v["code"] == "41019") == douglas]
    counts = Counter(v["status"] for v in ids)
    pages = [v for v in batches if (v["source"] == "Douglas") == douglas]
    source = read((WORK if douglas else p.OUT) / "report.json")["totals"]
    if source["ambiguous"] != len(ids) or source["received"] != sum(
        v["original"] for v in pages
    ):
        raise ValueError("source mismatch")
    retries = sum(v["requeried"] for v in pages) + sum(
        b["requeries"] for v in pages for b in v["batches"]
    )
    return {
        "ambiguous": len(ids),
        "resolved": len(ids) - counts["unresolved"],
        "unresolved": counts["unresolved"],
        "duplicates": sum(v.get("duplicates", 0) for v in ids),
        "statuses": counts,
        "ids": ids,
        "cells": cells,
        "void_cells": sum(bool(v["void_pixels"]) for v in cells),
        "rerun": len(cells),
        "short_batches": retries,
        "requeried": retries,
        "parity": pages,
    }


def report(rows, stats, ledger):
    windows = {}
    totals = Counter()
    for key, counts in stats.items():
        zone = "cell-" + str(key)
        members = [r for r in rows if r["zone"] == zone]
        n = sum(v["cell"] == int(key) and v["status"] == "private" for v in ledger)
        counts = Counter(
            {
                k.replace("bind_", "binding_"): v
                for k, v in counts.items()
                if k != "above_floor"
            }
        )
        counts.update(records=n, screened=n, private=n)
        if counts["routed"] != len(members) or counts["singles"] != sum(
            counts[k] for k in ("invalid", "road_reject", "relief_reject", "routed")
        ):
            raise ValueError(zone)
        totals.update(counts)
        windows[zone] = dict(
            counts,
            passes=counts["pass"],
            distinct_pass_sites=len(sweep.swan.pass_sites(members)),
        )
    if totals["singles"] != sum(
        v["components"] for v in ledger if v["status"] == "private"
    ):
        raise ValueError("incomplete components")
    sites = sweep.swan.pass_sites(rows)
    return {
        "windows": windows,
        "totals": totals,
        "tiers": {t: totals[t] for t in sweep.swan.TIERS},
        "sites": sites,
        "also_in": {},
        "union_note": "County and source ID union, connected pieces screened individually.",
        "screened": totals["screened"],
        "passes": totals["pass"],
        "distinct_pass_sites": len(sites),
    }


def publish(preflight, entries, batches, ledger, rows, stats, close):
    from snowrecon_inputs import stamped

    if any(v["requeried"] for v in batches):
        raise ValueError("Changed source pages require a new upstream snapshot")
    audit = {
        "snapshot": PIN,
        "preflight_bytes": preflight,
        "scratch_bytes": guard()[1],
        "sources": {
            str(pr): audit_source(pr, entries, batches, ledger) for pr in (219, 225)
        },
    }
    summary = report(rows, stats, ledger)
    print(summary, flush=True)
    OUT.mkdir(exist_ok=True)
    p.save(OUT / "audit.json", audit)
    p.save(OUT / "report.json", summary)
    p.save(CLOSE, close)
    p.save(
        OUT / "index.json",
        stamped(
            PRODUCT,
            dict(
                rows=rows,
                **{
                    k: summary[k] for k in ("screened", "passes", "distinct_pass_sites")
                },
            ),
        ),
    )


def main():
    global WORK
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="pnw-recovery-") as temp:
        WORK = Path(temp)
        preflight = guard()[0]
        print("Disk preflight bytes", preflight, flush=True)
        stage()
        batches = all_batches()
        records, shapes = historic()
        verify_keys(records)
        ledger, resolved = resolve(records)
        entries = scan_coverage()
        rows, stats = routes(ledger, resolved, shapes)
        close = closeout(entries, resolved)
        publish(preflight, entries, batches, ledger, rows, stats, close)


if __name__ == "__main__":
    main()
