"""Pacific Northwest R0 high-ground sweep. Run from the repository root."""

import json
import re
import time
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import fiona
import numpy as np
import rasterio
import requests
import shapely as sh
import snowrecon_central_cascades as central
import snowrecon_clearwater_mt as sweep
import snowrecon_east_or as east
import snowrecon_south_cascades as south
import snowrecon_wa_west as wa
import snowrecon_warners as warners
from affine import Affine
from pyogrio.raw import read
from pyproj import Transformer
from rasterio.merge import merge
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_erosion
from snowrecon_clearwater_mt import mt, us
from snowrecon_core import to_metres
from snowrecon_inputs import stamped

OUT = Path("docs/snowrecon_us/pnw-sweep")
WORK = mt.CACHE / "pnw-sweep"
GRID = [
    (round(42 + i * 0.32, 2), round(-123.6 + j * 0.40, 2))
    for i in range(22)
    for j in range(19)
]
STATES = {"41": "OR", "53": "WA"}


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["GEOID"]: (f.properties["NAME"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] in STATES
        }


@lru_cache(None)
def land():
    return sh.union_all([g for _, g in counties().values()])


def fits():
    with patch.multiple(sweep, GRID=GRID, state=land):
        rows = sweep.fit_grid()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    (OUT / "fits.json").write_text(
        json.dumps({"rows": rows}, allow_nan=False, indent=2) + "\n"
    )
    return rows


def active(rows):
    def priority(r):
        i = r["cell"]
        return (
            0
            if r["lon"] >= -119
            else 1
            if r["lat"] <= 43
            else 2
            if i in [406, 407]
            else 3
            if i in [289, 309]
            else 4,
            i,
        )

    return sorted(
        (r for r in rows if r["inside"] and r["floor_m"] is not None), key=priority
    )


def dem(tile):
    name = "USGS_13_" + tile + ".tif"
    path = mt.CACHE / "dem" / name
    return str(path) if path.exists() else "/vsicurl/" + mt.AWS + tile + "/" + name


@lru_cache(None)
def public(state):
    archive = wa.CACHE / (state + ".zip")
    mt.fetch((archive, wa.PAD + wa.ARCHIVES[state]))
    meta, _, geoms, fields = read(
        f"/vsizip/{archive}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0Fee_State_{state}",
        columns=["Own_Type", "Mang_Name"],
    )
    data = dict(zip(meta["fields"], fields))
    ids = data["Own_Type"] != "PVT"
    g = to_metres(sh.from_wkb(geoms[ids]), 4326, source=meta["crs"])
    parts, idx = sh.get_parts(g, return_index=True)
    return sh.STRtree(parts), data["Mang_Name"][ids][idx]


@lru_cache(None)
def tribal():
    file = mt.CACHE / sweep.swan.TRIBES
    mt.fetch((file, sweep.swan.TIGER + "AIANNH/" + file.name))
    with fiona.open("zip://" + str(file)) as src:
        return sh.STRtree(
            [sh.geometry.shape(f.geometry) for f in src.filter(bbox=land().bounds)]
        )


def save(path, data):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def masks(rows):
    # A changed fit, field list or threshold invalidates the downstream parcel cache.
    signature = WORK / "grid-inputs.json"
    inputs = {
        "fits": rows,
        "minimum": us.CFG["minimum_vertical_m"],
        "services": {s: list(v) for s, v in SOURCES.items()},
    }
    if signature.exists() and json.loads(signature.read_bytes()) != inputs:
        raise ValueError("Grid inputs changed. Use a fresh pnw-sweep cache.")
    save(signature, inputs)
    directory = OUT / "masks"
    directory.mkdir(exist_ok=True)
    for r in active(rows):
        key = str(r["cell"])
        dest = directory / (key + ".bin")
        work = WORK / (key + ".json")
        if (
            work.exists()
            and dest.exists()
            and (WORK / (key + ".bits")).exists()
            and json.loads(work.read_bytes())["sha256"] == us.file_digest(dest)
        ):
            continue
        b = sweep.bounds(r)
        cell = sh.box(*b)
        arr, grid = merge([dem(t) for t in sweep.sources(r)], bounds=b)
        z = arr[0]
        inside = sweep.raster([land().intersection(cell)], z.shape, grid)
        if not np.isfinite(z[inside]).all() or np.any(z[inside] < -500):
            raise ValueError(("incomplete DEM", key))
        mask = inside & (z >= r["floor_m"] + us.CFG["minimum_vertical_m"])
        blocked = np.zeros(z.shape, bool)
        if mask.any():
            for tree in (public("WA")[0], public("OR")[0], tribal()):
                ids = tree.query(cell)
                if len(ids):
                    blocked |= sweep.raster(tree.geometries[ids], z.shape, grid)
        candidate = mask & ~binary_erosion(blocked, iterations=2)
        dest.write_bytes(zlib.compress(np.packbits(mask).tobytes(), 9))
        (WORK / (key + ".bits")).write_bytes(
            zlib.compress(np.packbits(candidate).tobytes(), 9)
        )
        info = {
            "cell": r["cell"],
            "shape": list(z.shape),
            "affine": list(grid)[:6],
            "high": int(mask.sum()),
            "query_cells": int(candidate.sum()),
            "sha256": us.file_digest(dest),
        }
        save(work, info)
        print(key, info["high"], info["query_cells"], flush=True)


SOURCES = {k: (url, fields) for k, (url, _, fields) in east.SOURCES.items()}
SOURCES.update({k: warners.SOURCES[k][::2] for k in ("Deschutes", "Klamath", "Lake")})
SOURCES.update({k: south.SOURCES[k][::2] for k in ("Hood River", "Wasco")})
SOURCES.update(central.SOURCES)
SOURCES.update(
    {
        "Clackamas": (wa.OR_URL, "OBJECTID,TLNO"),
        "WA": (south.WA[0], wa.FIELDS),
        "Umatilla": (
            "https://services3.arcgis.com/tNPgIZWOB0Efvm0g/arcgis/rest/services/Tax_Lots/FeatureServer/0",
            "map_tax",
        ),
        "Jackson": (
            "https://maps.medfordmaps.org/arcgis/rest/services/Public/Cadastral_Service/MapServer/8",
            "MAPTAXLOT",
        ),
        "Josephine": (
            "https://gis.co.josephine.or.us/arcgis/rest/services/Assessor/Assessor_Taxlots/FeatureServer/0",
            "TAXLOT",
        ),
        "Multnomah": (
            "https://services2.arcgis.com/McQ0OlIABe29rJJy/arcgis/rest/services/Taxlots_(Public)/FeatureServer/3",
            "ORTAXLOT",
        ),
    }
)


def request(source, **p):
    url = SOURCES[source][0]
    for attempt in range(4):
        try:
            if p:
                resp = requests.post(
                    url + "/query", data={"f": "json", **p}, timeout=120
                )
            else:
                resp = requests.get(url, params={"f": "json"}, timeout=60)
            resp.raise_for_status()
            answer = resp.json()
            if "error" in answer:
                raise ValueError((source, answer["error"]["code"]))
            return answer
        except (requests.RequestException, ValueError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def probe(source):
    path = WORK / (source + ".source")
    if path.exists():
        return json.loads(path.read_bytes())
    d = request(source)
    fields = SOURCES[source][1]
    if not set(fields.split(",")) <= {f["name"] for f in d["fields"]}:
        raise ValueError(source)
    oid = next(f["name"] for f in d["fields"] if f["type"] == "esriFieldTypeOID")
    # Check a bounded sample for the statewide layer.
    area = wa.params("mineral") if source == "WA" else {"where": "1=1"}
    count = request(source, **area, returnCountOnly="true")["count"]
    result = {"fields": fields, "oid": oid, "probe_count": count}
    save(path, result)
    return result


def unpack(key):
    info = json.loads((WORK / f"{key}.json").read_bytes())
    data = zlib.decompress((WORK / f"{key}.bits").read_bytes())
    return np.unpackbits(np.frombuffer(data, dtype="uint8")).reshape(
        info["shape"]
    ), Affine(*info["affine"])


def acquire(job):
    key, source = job
    path = WORK / f"{key}-{source}.lots"
    if path.exists():
        return
    a, grid = unpack(key)
    source_info = probe(source)
    fields = source_info["fields"]
    oid = source_info["oid"]
    ids = set()
    for geom in sweep.batches(a, grid):
        args = {
            "where": "1=1",
            "geometry": geom,
            "geometryType": "esriGeometryPolygon",
            "inSR": 4326,
        }
        n = request(source, **args, returnCountOnly="true")["count"]
        if not n:
            continue
        found = request(source, **args, returnIdsOnly="true")["objectIds"]
        if len(set(found)) != n:
            raise ValueError((key, source, n))
        ids.update(found)
    features = []

    def page(keys):
        res = request(
            source,
            objectIds=",".join(map(str, keys)),
            outSR=4326,
            returnGeometry="true",
            outFields=fields,
            geometryPrecision=8,
            f="geojson",
        )
        if res.get("exceededTransferLimit") or len(res["features"]) != len(keys):
            if len(keys) < 2:
                raise ValueError((key, source))
            mid = len(keys) // 2
            page(keys[:mid])
            page(keys[mid:])
            return
        if oid in fields.split(",") and {
            f["properties"][oid] for f in res["features"]
        } != set(keys):
            raise ValueError("unexpected object IDs")
        for f in res["features"]:
            props = f["properties"]
            if (
                not set(fields.split(","))
                <= set(props)
                <= set(fields.split(",")) | {oid}
            ):
                raise ValueError((key, source, "schema"))
            features.append(
                {
                    "properties": {k: props[k] for k in fields.split(",")},
                    "geometry": f["geometry"],
                }
            )

    for i in range(0, len(ids), 250):
        page(sorted(ids)[i : i + 250])
    if len(features) != len(ids):
        raise ValueError(key)
    save(path, features)
    print(key, source, len(ids), flush=True)


def sources_for(r):
    key = r["cell"]
    a, grid = unpack(key)
    if not a.any():
        return {}
    zone = sh.box(*sweep.bounds(r))
    found = {}
    for code, (name, g) in counties().items():
        if not g.intersects(zone):
            continue
        source = "WA" if code.startswith("53") else name
        mask = sweep.raster([g], a.shape, grid)
        count = int(np.count_nonzero(mask & a))
        if count:
            found[code] = (source, count)
    return found


def fetch(rows):
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(probe, SOURCES))
        jobs = []
        for r in active(rows):
            key = r["cell"]
            found = sources_for(r)
            save(WORK / f"{key}.counties", found)
            for source in sorted({s for s, _ in found.values()} & SOURCES.keys()):
                jobs.append(pool.submit(acquire, (key, source)))
        for job in jobs:
            job.result()


DECKS = (
    "east-or",
    "warners-east-cascades",
    "south-cascades",
    "central-cascades",
    "wa-west",
)


def canonical(pid):
    return re.sub(r"\s+", "", pid).upper()


def existing():
    prior = defaultdict(set)
    for slug in DECKS:
        for v in json.loads((OUT.parent / slug / "index.json").read_bytes())["rows"]:
            for pid in v["parcel"].split(" + "):
                prior[v["county"], canonical(pid)].add(v["snowrecon_id"])
    # V2 uses stable ORID identifiers, matched by the #164 area rule.
    orid = {
        f["properties"]["id"]: sh.geometry.shape(f["geometry"])
        for f in json.loads(Path("docs/snowrecon_plots.geojson").read_bytes())[
            "features"
        ]
        if f["properties"]["deck"] == "orid"
    }
    if len(orid) != 40:
        raise ValueError("Review ORID coverage")
    return prior, orid


def county_code(value):
    text = str(value).strip()
    if text.isdigit():
        return "53" + text.zfill(3)
    return next(
        (
            k
            for k, (n, _) in counties().items()
            if k.startswith("53") and canonical(n) == canonical(text)
        ),
        None,
    )


def identify(source, p):
    if set(p) != set(SOURCES[source][1].split(",")):
        raise ValueError("Unexpected parcel fields")
    if source == "WA":
        code = county_code(p["COUNTY_NM"])
        pid = p["ORIG_PARCEL_ID"]
    else:
        code = next(
            k for k, (n, _) in counties().items() if n == source and k.startswith("41")
        )
        pid = p[SOURCES[source][1].split(",")[0]]
        if source == "Clackamas":
            pid = p["TLNO"]
        if source == "Union" and not (p["ORTaxlot"] or "").startswith("31"):
            return None
        if source == "Wallowa":
            pid = str(p["OBJECTID"]) + "-" + str(p["Taxlot"])
    pid = " ".join(str(pid or "").split())
    if code not in counties() or not re.fullmatch(
        r"(?=.*\d{3})[A-Za-z0-9 ._-]{3,45}", pid
    ):
        return None
    return code, pid


def read_data(rows):
    records = defaultdict(dict)
    stats = {}
    shapes = defaultdict(list)
    for r in rows:
        key = r["cell"]
        counts = stats[key] = sweep.c.counts()
        sources = json.loads((WORK / f"{key}.counties").read_bytes())
        for source in sorted({s for s, _ in sources.values()} & SOURCES.keys()):
            for f in json.loads((WORK / f"{key}-{source}.lots").read_bytes()):
                counts["received"] += 1
                uid = identify(source, f["properties"])
                if uid is None or not f["geometry"]:
                    counts["invalid_id"] += 1
                    continue
                g = sh.geometry.shape(f["geometry"])
                if (
                    g.is_empty
                    or not g.is_valid
                    or g.geom_type not in ("Polygon", "MultiPolygon")
                ):
                    counts["bad_geometry"] += 1
                    continue
                shapes[key].append((uid[1], g))
                if g.wkb in records[uid]:
                    counts["duplicate"] += 1
                else:
                    records[uid][g.wkb] = (key, g)
    return records, stats, shapes


def classify(rows):
    records, stats, shapes = read_data(rows)
    groups = defaultdict(dict)
    prior, orid = existing()
    also = {}
    for (code, pid), parts in sorted(records.items()):
        key, g = next(iter(parts.values()))
        c = stats[key]
        c["records"] += 1
        c["extra_parts"] += len(parts) - 1
        county, border = counties()[code]
        if len(parts) > 1 or g.geom_type != "Polygon":
            c["ambiguous"] += 1
            continue
        if not border.covers(g.centroid) or not land().covers(g):
            c["outside"] += 1
            continue
        matches = prior[county, canonical(pid)].copy()
        if code.startswith("41"):
            matches.update(
                i
                for i, h in orid.items()
                if g.intersects(h)
                and g.intersection(h).area > 0.01 * min(g.area, h.area)
            )
        if matches:
            also[code + ":" + pid] = sorted(matches)
            c["prior"] += 1
            continue
        c["screened"] += 1
        if len(tribal().query(g, predicate="intersects")):
            c["tribal"] += 1
            continue
        tree, _ = public(STATES[code[:2]])
        if any(
            not g.touches(tree.geometries[i])
            for i in tree.query(g, predicate="intersects")
        ):
            c["public"] += 1
            continue
        groups[key, code][pid] = g
        c["private"] += 1
        c["in_mask"] += 1
    return groups, stats, shapes, also


@contextmanager
def terrain(area):
    """Use the shared 10 m surface, reading absent source tiles via HTTP ranges."""
    if all(not dem(k).startswith("/vsicurl") for k in mt.tiles(area.bounds)):
        with sweep.terrain(area) as (ds, _):
            yield ds
        return
    a, t = merge(
        [dem(k) for k in mt.tiles(area.bounds)], bounds=area.buffer(0.022).bounds
    )
    z, dst = reproject(
        a[0],
        src_transform=t,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=mt.CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    with rasterio.MemoryFile() as mem:
        with mem.open(
            driver="GTiff",
            height=z.shape[-2],
            width=z.shape[-1],
            count=1,
            dtype="float32",
            crs=mt.CRS,
            transform=dst,
            nodata=np.nan,
        ) as ds:
            ds.write(z.squeeze(), 1)
        with mem.open() as ds:
            yield ds


def route(key, code, gs, shapes, stats):
    region = sh.box(*sh.total_bounds(list(gs.values())))
    crs = 32610 if region.centroid.x < -120 else 32611
    state = STATES[code[:2]]
    county = counties()[code][0]
    names = dict.fromkeys(gs, county)
    lots = {pid: to_metres(g, crs) for pid, g in gs.items()}
    near = region.buffer(0.01)
    context = [(pid, to_metres(g, crs)) for pid, g in shapes if near.intersects(g)]
    codes = [
        c for c, (_, g) in counties().items() if region.buffer(0.025).intersects(g)
    ]
    tree, managers = public(state)
    ids = tree.query(near)
    fees = sh.make_valid(
        to_metres(sh.clip_by_rect(tree.geometries[ids], *near.bounds), crs)
    )
    usfs = sh.STRtree(fees[managers[ids] == "USFS"])
    with patch.multiple(
        mt,
        CRS=crs,
        project=Transformer.from_crs(4326, crs, always_xy=True).transform,
        inverse=Transformer.from_crs(crs, 4326, always_xy=True).transform,
    ):
        roads = sweep.c.roads(region, codes)
        with terrain(region) as ds:
            rows = sweep.c.route(
                ds,
                lots,
                names,
                context,
                roads,
                sh.STRtree(fees),
                usfs,
                "cell-" + str(key),
                stats,
                state,
            )
        for r in rows:
            r["snowrecon_id"] = (
                "PNW-" + code + "-" + r["parcel"].replace("+", "-").replace(" ", "")
            )
            r["county"] = county
            if r["tier"] not in ("fail", "pass"):
                stats["bind_" + r["binding_gate"]] += 1
        return rows


def screen(rows):
    groups, stats, shapes, also = classify(rows)
    print("Private", sum(stats.values(), Counter()), len(groups), flush=True)
    result = []
    for r in rows:
        key = r["cell"]
        for (cell, code), gs in sorted(groups.items()):
            if cell != key:
                continue
            print("Routing", key, code, len(gs), flush=True)
            selected = route(key, code, gs, shapes[key], stats[key])
            print("Tiers", key, code, Counter(v["tier"] for v in selected), flush=True)
            result.extend(selected)
    save(WORK / "results.json", {"stats": stats, "rows": result, "also_in": also})


PRODUCT = "docs/snowrecon_us/pnw-sweep/index.json"
UNION_NOTE = "#164 Union had 1,100 singles and 1,514 pairs with no missing DEM. Of 678 reaching 150 m relief, 664 fell short at the local snow-supported vertical prefilter. The other 14 failed the intermediate return. The source was available."
GAP = "Douglas"


def sources_report(rows):
    covered = defaultdict(list)
    for r in rows:
        key = r["cell"]
        for code in json.loads((WORK / f"{key}.counties").read_bytes()):
            covered[code].append(key)
    result = {}
    for code, (county, _) in sorted(counties().items()):
        source = "WA" if code.startswith("53") else county
        if source not in SOURCES and county != GAP:
            continue
        item = {"county": county, "state": STATES[code[:2]], "cells": covered[code]}
        if source == GAP:
            item.update(
                status="access challenge",
                url="https://gis.co.douglas.or.us/arcgis/rest/services",
            )
        else:
            item.update(
                status="queried" if covered[code] else "no candidate pixels",
                url=SOURCES[source][0],
                **probe(source),
            )
        result[code] = item
    return result


def reason(v):
    if not v["high"]:
        return "no high ground"
    if not v["query_cells"]:
        return "fully masked"
    if v["passes"]:
        return "pass"
    if v["discretion"]:
        return "discretion"
    if v["near"]:
        return "near"
    if v["unverified"]:
        return "unverified"
    if v["routed"]:
        return "failed gates"
    if v["private"]:
        return "road or relief screen"
    if not v["received"] and v["source_gap_pixels"]:
        return "source gap"
    if not v["received"]:
        return "no parcel hits"
    return "no eligible new lots"


def publish():
    fits_data = json.loads((OUT / "fits.json").read_bytes())["rows"]
    cells = active(fits_data)
    data = json.loads((WORK / "results.json").read_bytes())
    if set(data["stats"]) != {str(r["cell"]) for r in cells}:
        raise ValueError("Incomplete run")
    rows = data["rows"]
    # One best-scored rejection per routed cell, explicitly labelled as failed.
    kept = [r for r in rows if r["tier"] != "fail"]
    windows = {}
    totals = Counter()
    metadata = []
    for r in cells:
        k = str(r["cell"])
        name = "cell-" + k
        info = json.loads((WORK / (k + ".json")).read_bytes())
        if us.file_digest(OUT / "masks" / (k + ".bin")) != info["sha256"]:
            raise ValueError(k)
        metadata.append(info)
        coverage = json.loads((WORK / (k + ".counties")).read_bytes())
        stats = Counter(data["stats"][k])
        stats.pop("above_floor", None)
        stats.update(
            high=info["high"],
            query_cells=info["query_cells"],
            source_gap_pixels=sum(
                n for source, n in coverage.values() if source not in SOURCES
            ),
        )
        if sum(stats[t] for t in sweep.swan.TIERS) != stats["routed"]:
            raise ValueError("Incomplete gate results for " + name)
        for label in list(stats):
            if label.startswith("bind_"):
                stats[label.replace("bind_", "binding_")] = stats.pop(label)
        members = [v for v in rows if v["zone"] == name]
        rejects = [v for v in members if v["tier"] == "fail"]
        if rejects:
            kept.append(max(rejects, key=lambda v: v["score"]))
        totals.update(stats)
        details = dict(
            stats,
            passes=stats["pass"],
            distinct_pass_sites=len(sweep.swan.pass_sites(members)),
        )
        windows[name] = dict(details, reason=reason(Counter(details)))
    kept.sort(
        key=lambda v: (
            sweep.swan.TIERS.index(v["tier"]),
            -v["score"],
            v["snowrecon_id"],
        )
    )
    sites = sweep.swan.pass_sites(kept)
    summary = {
        "screened": totals["screened"],
        "passes": totals["pass"],
        "distinct_pass_sites": len(sites),
    }
    if any(
        sum(v["tier"] == t for v in kept) != totals[t]
        for t in sweep.swan.TIERS
        if t != "fail"
    ):
        raise ValueError("Incomplete deck")
    save(OUT / "sources.json", sources_report(cells))
    save(OUT / "mask.json", {"rows": metadata})
    save(
        OUT / "report.json",
        dict(
            windows=windows,
            totals=totals,
            tiers={t: totals[t] for t in sweep.swan.TIERS},
            sites=sites,
            also_in=data["also_in"],
            union_note=UNION_NOTE,
            **summary,
        ),
    )
    save(OUT / "index.json", stamped(PRODUCT, dict(rows=kept, **summary)))
    print(totals, len(kept), len(sites))


if __name__ == "__main__":
    mt.fetch(
        (
            mt.CACHE / "tl_2025_us_county.zip",
            sweep.swan.TIGER + "COUNTY/tl_2025_us_county.zip",
        )
    )
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MAX_RETRY="4",
        GDAL_HTTP_TIMEOUT="120",
        GDAL_CACHEMAX=128000000,
    ):
        rows = fits()
        masks(rows)
        cells = active(rows)
        fetch(cells)
        screen(cells)
        publish()
