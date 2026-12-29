"""Red Lodge R0 and a separate, diagnostic-only R2 evidence packet."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache, partial
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from types import FunctionType, SimpleNamespace

from affine import Affine
import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window, shapes
import requests
import shapely as sh
from shapely.ops import transform

import snowrecon_bitterroot as br
from snowrecon_bitterroot_evidence import diagnostic
import snowrecon_clearwater_mt as sweep
from snowrecon_clearwater_mt import mt, c, swan, belt, us
from snowrecon_inputs import stamped
from snowrecon_panhandle import IDAHO
from snowrecon_wave2 import source as wave_source
import snowrecon_wy_ranch as ranch


ROOT = Path(__file__).resolve().parents[1]
OUT = c.OUT.parent / "mtid-gaps"
WORK = mt.CACHE / "mtid-gaps"
WY = "3e8bbe5eb8678170155ea532d5c38fc6fb8b1414"
ID = "02e7ba1d19a0a65467ec31fd3fb9b02d798be3b1"
GRID = [(45.04, -109.2), (45.36, -109.2), (45.04, -108.8)]
WARD = "13136604101030000 13146721101410000 13146709101190000 13146733101270000 13146709101240000".split()


def disk():
    WORK.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(WORK).free
    used = 0
    for p in WORK.rglob("*"):
        try:
            if p.is_file() and not p.is_symlink():
                used += p.stat().st_size
        except FileNotFoundError:
            continue  # Another worker already released the grid.
    if free < 5 * 2**30 or used >= 2 * 2**30:
        raise RuntimeError("Disk guard")
    return free


def source(name):
    f = "docs/snowrecon_us/" + name + ".json"
    if (ROOT / f).exists():
        return json.loads((ROOT / f).read_bytes())
    rev = ID if name.startswith("id-sweep") else WY
    return json.loads(subprocess.check_output(["git", "show", rev + ":" + f], cwd=ROOT))


def read(name):
    return json.loads((WORK / (name + ".json")).read_bytes())


def adapt(fn, **kw):
    """Bind paths and adapters per call without mutating #211 module globals."""
    return FunctionType(
        fn.__code__, dict(fn.__globals__, **kw), fn.__name__, fn.__defaults__, fn.__closure__
    )


def crest(lat, lon):
    return min(
        us.CFG["diagnostics"]["crests"],
        key=lambda k: min(
            us.sl.distance((lat, lon), p) for p in us.CFG["diagnostics"]["crests"][k]["line"]
        ),
    )


def ladder(lat, lon, state):
    key = crest(lat, lon)
    return dict(
        crest=key, evidence={k: diagnostic(f) for k, f in us.station_ladder(lat, lon, state, key).items()}
    )


def grids():
    free = disk()
    print("free", free, flush=True)
    rows = adapt(sweep.fit_grid, GRID=GRID)()
    mt.save(
        WORK / "fits.json", dict(rows=rows, reference=diagnostic(us.floor(45.18, -109.3)), free_bytes=free)
    )
    print(rows, flush=True)
    cells = []
    for deck, state, path in [
        ("mt", "MT", "clearwater/mt-fits"),
        ("wy", "WY", "wy-sweep/fits"),
        ("south", "ID", "wy-sweep/idaho/fits"),
        ("id", "ID", "id-sweep/fits"),
    ]:
        for r in source(path)["rows"]:
            if (r["inside"] or deck != "id") and r["floor_m"] is None:
                cells.append(
                    dict(
                        inside=r["inside"],
                        cell=r["cell"],
                        lat=r["lat"],
                        lon=r["lon"],
                        state=state,
                        grid=deck,
                        rung="R2",
                        diagnostic=True,
                    )
                )
    print(Counter(r["grid"] for r in cells), flush=True)

    def calc(r):
        disk()
        return dict(r, **ladder(r["lat"], r["lon"], r["state"]))

    needed = [
        key
        for key, (_, p) in us.coop_inventory().items()
        if any(
            abs(p[0] - r["lat"]) < 0.55 and us.sl.distance((r["lat"], r["lon"]), p) <= us.CFG["radius_km"]
            for r in cells
        )
    ]
    print("coop", len(needed), sum(not (us.sl.CACHE / key).exists() for key in needed), flush=True)

    def prefetch(key):
        disk()
        us.coop_metric(key)

    with ThreadPoolExecutor(10) as pool:
        list(pool.map(prefetch, needed))
    with ThreadPoolExecutor(4) as pool:
        result = list(pool.map(calc, cells))
    mt.save(WORK / "ladder.json", result)
    print(Counter(r["grid"] for r in result if r["evidence"]["R2"]["floor_m"] is not None), flush=True)


def decision(ids, lat, lon, fit, terrain, measured):
    m = us.above_floor(terrain, fit)
    models = us.capacity(m["ski_ac_above_floor"], m["vert_above_floor_m"])
    result = us.evaluate(dict(measured, models=models, **m))
    return dict(
        diagnostic=True,
        rung="R2",
        ids=ids,
        lat=lat,
        lon=lon,
        shadow_tier=result["tier"],
        binding_gate=result["binding_gate"],
        vert_above_floor_m=m["vert_above_floor_m"],
        gates=result["gates"],
        shortfall=result.get("shortfall"),
    )


def bitterroot():
    disk()
    evidence = json.loads((ROOT / "docs/bitterroot/evidence/index.json").read_bytes())["cards"]

    def tile(name, url):
        path = mt.CACHE / "dem" / url.split("/")[-1]
        if not path.exists():
            raise ValueError("Missing Bitterroot source")
        return path

    raster = adapt(br.dem, fetch=tile)()
    results = []
    for row in source("../bitterroot/index")["rows"]:
        key = "BR-" + "-".join(row["ids"])
        f = evidence[key]["floor_evidence"]
        p = br.projected(dict(geometry=source("../bitterroot/" + key)["plot"]))
        _, z, mask, _, slope = br.terrain(p, raster)
        m = dict(
            road_m=row["road"],
            steep_sustained=row["sustained"] > 0,
            return_15_25_m=row["return_m"],
            transport=row["cat"] or row["tbar"],
        )
        if row["drop"] < us.CFG["minimum_vertical_m"]:
            m["drop"] = row["drop"]
        result = decision(
            row["ids"], row["lat"], row["lon"], f["R2"], (z, mask, slope, abs(raster[1].a * raster[1].e)), m
        )
        results.append(dict(result, evidence=f))
    mt.save(WORK / "br.json", results)
    print(Counter(x["shadow_tier"] for x in results))


def stream(files, bounds, aligned=False, land=None, voids=None):
    disk()
    inputs = [
        str(p) if p.exists() else "/vsicurl/" + mt.AWS + p.stem.split("_")[-1] + "/" + p.name for p in files
    ]
    print("reading", bounds, flush=True)
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_TIMEOUT="60",
        GDAL_HTTP_MAX_RETRY="4",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    ):
        for attempt in range(4):
            try:
                a, t = sweep_merge(inputs, bounds=bounds, masked=True, target_aligned_pixels=aligned)
                break
            except rasterio.errors.RasterioIOError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        missing = np.ma.getmaskarray(a)[0] | ~np.isfinite(a.data[0])
        if missing.any():
            if land is None:
                raise ValueError(f"Incomplete 3DEP inside target {bounds}")
            gaps = missing & sweep.raster([land.intersection(sh.box(*bounds))], missing.shape, t)
            if gaps.any():
                # 3DEP terminates at the international boundary. Never fill gaps.
                if bounds[3] < 49 or (t * (0, np.nonzero(gaps)[0].max() + 1))[1] < 48.99:
                    raise ValueError(f"Incomplete 3DEP inside target {bounds}")
                voids[bounds] = int(gaps.sum())
            a.data[0, missing] = np.nan
        return a.data, t


sweep_merge = sweep.merge


@lru_cache(None)
def counties(state):
    code = {"ID": "16", "MT": "30", "WY": "56"}[state]
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["NAME"]: (f.properties["GEOID"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == code
        }


def red():
    dest = WORK / "red"
    dem = SimpleNamespace(**dict(vars(mt), fetch=lambda x: None))
    land = sh.union_all([counties("MT")[k][1] for k in ["Carbon", "Stillwater"]])
    adapt(
        sweep.masks,
        fit_grid=lambda: read("fits")["rows"],
        state=lambda: land,
        WORK=dest,
        OUT=dest,
        MASKS=dest / "masks",
        mt=dem,
        merge=stream,
    )()
    for r in read("fits")["rows"]:
        if r["floor_m"] is not None:
            disk()
            adapt(sweep.acquire, WORK=dest)(dest / f"{r['cell']}.json")


@contextmanager
def terrain(area):
    disk()
    dem = SimpleNamespace(**dict(vars(mt), fetch=lambda pair: None))
    yield from adapt(sweep.terrain.__wrapped__, mt=dem, merge=partial(stream, aligned=True))(area)


def red_screen():
    disk()
    dest = WORK / "red"
    old = adapt(sweep.existing, DECKS=[*sweep.DECKS, "clearwater/index"])()

    def tiger(file, area):
        if file == "tl_2025_us_county.zip":
            return [
                (dict(GEOID=code, NAME=name, STATEFP=code[:2]), swan.project(g))
                for name, (code, g) in counties("MT").items()
                if name in ("Carbon", "Stillwater")
            ]
        return belt.tiger(file, sh.box(-110, 44, -108, 46))

    adapt(
        sweep.screen,
        WORK=dest,
        OUT=dest,
        existing=lambda: old,
        terrain=terrain,
        belt=SimpleNamespace(tiger=tiger),
    )()
    raw = read("red/screen")
    for r in raw["rows"]:
        r.update(zone="red-lodge", snowrecon_id="GAP-MT-" + r["parcel"].replace("+", "-"))
    mt.save(WORK / "live.json", raw)


D3 = "https://services1.arcgis.com/Qqv4dYPC8Vv8e3c3/ArcGIS/rest/services/D3_Parcels/FeatureServer/"
GAPS = {k: (D3 + str(i), "PARCEL_ID,Acres") for k, i in [("Adams", 4), ("Elmore", 3)]}
STATE = (belt.west.PARCELS["ID"][0], "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS")


def request(adapter, params, where="1=1"):
    disk()
    url, fields = adapter
    if params.get("outFields", fields) != fields:
        raise ValueError("Unexpected fields")
    for attempt in range(4):
        try:
            r = requests.post(url + "/query", data=dict(params, where=where), timeout=120)
            r.raise_for_status()
            j = r.json()
            if "error" in j:
                raise ValueError(j["error"]["code"])
            return j
        except (requests.RequestException, ValueError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def acquire(dest, key, mask, info, adapter, where="1=1"):
    dest.mkdir(exist_ok=True, parents=True)
    path = dest / (key + ".json")
    meta = dict(info, fields=adapter[1], where=where, layer=adapter[0])
    if not path.exists() or json.loads(path.read_bytes()) != meta:
        (dest / f"dnrc-{key}.json").unlink(missing_ok=True)
    if (dest / f"dnrc-{key}.json").exists():
        return
    mt.save(path, meta)
    np.savez_compressed(path.with_suffix(".npz"), candidate=mask)
    try:
        adapt(sweep.acquire, WORK=dest, FIELDS=adapter[1], query=partial(request, adapter, where=where))(
            path
        )
    finally:
        path.with_suffix(".npz").unlink(missing_ok=True)


def gap_masks(report):
    """Reuse verified #221 masks, or reconstruct only the needed windows."""
    keys = {k for k, w in report["windows"].items() if GAPS.keys() & w["coverage"].keys()}
    cache = mt.CACHE / "id-sweep"
    if all((cache / f"{k}.npz").is_file() for k in keys):
        return cache
    dest = WORK / "gap-masks"
    dest.mkdir(exist_ok=True)
    archive, digest = ARCHIVES["ID"]
    if not (dest / "mt.zip").exists():
        (dest / "mt.zip").symlink_to(archive)
    land = sh.union_all([p for _, p in counties("ID").values()])
    rows = [r for r in source("id-sweep/fits")["rows"] if str(r["cell"]) in keys]
    adapt(
        sweep.masks,
        fit_grid=lambda: rows,
        state=lambda: land,
        WORK=dest,
        OUT=dest,
        MASKS=dest / "masks",
        mt=SimpleNamespace(**dict(vars(mt), fetch=lambda pair: None)),
        merge=stream,
        belt=SimpleNamespace(
            CACHE=dest,
            PAD_URL=c.PAD_URL,
            PAD_SHA=digest,
            read=partial(pad, "ID"),
            Transformer=belt.Transformer,
        ),
    )()
    return dest


def id_gaps():
    report = source("id-sweep/report")
    cache = gap_masks(report)
    sources = {}
    for name in ["Lewis", "Gem", "Elmore", "Adams", "Custer"]:
        layer = GAPS.get(name, STATE)
        n = request(
            layer, dict(f="json", returnCountOnly="true"), "1=1" if name in GAPS else f"County='{name}'"
        )["count"]
        if n and name not in GAPS:
            raise ValueError("Review new statewide coverage")
        sources[name] = dict(
            status="available" if n else "restricted" if name == "Custer" else "no open layer located",
            returnCountOnly=n,
            outFields=layer[1],
            layer=layer[0],
            cells=[],
        )
        for key, w in report["windows"].items():
            if name not in w["coverage"]:
                continue
            sources[name]["cells"].append(key)
            if not n:
                continue
            info = w["mask"]
            if (
                json.loads((cache / (key + ".json")).read_bytes()) != info
                or us.file_digest(cache / "masks" / (key + ".bin")) != info["sha256"]
            ):
                raise ValueError("ID mask")
            a = np.load(cache / (key + ".npz"))["candidate"]
            a &= sweep.raster([counties("ID")[name][1]], a.shape, Affine(*info["affine"]))
            if a.sum() != w["coverage"][name]:
                raise ValueError("County clip")
            acquire(WORK / "gaps", name + key, a, info, layer)
    mt.save(WORK / "sources.json", sources)


ARCHIVES = {
    "MT": (belt.CACHE / "mt.zip", belt.PAD_SHA),
    "ID": (c.CACHE / "id.zip", c.PAD_SHA),
    "WY": (ranch.CACHE / "PADUS4_0_State_WY_GDB.zip", ranch.PAD_HASH),
}
SOUTH = (
    "Bear Lake",
    "Camas",
    "Oneida",
    "Teton",
    "Nez Perce",
    "Gooding",
    "Lincoln",
    "Jerome",
    "Minidoka",
    "Ada",
)


def pad(state, *args, columns, **kw):
    return belt.read(
        f"/vsizip/{ARCHIVES[state][0]}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0Fee_State_{state}",
        columns=columns,
    )


def key(r):
    return r["grid"] + str(r["cell"])


def selected():
    return [r for r in read("ladder") if r["inside"] and r["evidence"]["R2"]["floor_m"] is not None]


def shadow_masks(grid):
    disk()
    group = [r for r in selected() if r["grid"] == grid]
    if not group:
        return
    state = group[0]["state"]
    dest = WORK / grid
    dest.mkdir(parents=True, exist_ok=True)
    path, digest = ARCHIVES[state]
    if not (dest / "mt.zip").exists():
        (dest / "mt.zip").symlink_to(path)
    land = sh.union_all([p for name, (_, p) in counties(state).items() if grid != "south" or name in SOUTH])
    adapter = SimpleNamespace(
        CACHE=dest, PAD_URL=None, PAD_SHA=digest, read=partial(pad, state), Transformer=belt.Transformer
    )
    dem = SimpleNamespace(**dict(vars(mt), fetch=lambda x: None))
    todo = []
    for r in group:
        k = str(r["cell"])
        if (
            (dest / f"{k}.json").exists()
            and (dest / f"{k}.npz").exists()
            and (dest / "masks" / f"{k}.bin").exists()
        ):
            info = read(grid + "/" + k)
            if info.get("floor_m") == r["evidence"]["R2"]["floor_m"] and info["sha256"] == us.file_digest(
                dest / "masks" / f"{k}.bin"
            ):
                continue
        todo.append(dict(r, floor_m=r["evidence"]["R2"]["floor_m"]))
    if not todo:
        return
    voids = {}

    def save(path, data):
        if "cell" in data:
            data["border_voids"] = voids.get(
                sweep.bounds(next(r for r in todo if r["cell"] == data["cell"])), 0
            )
            data.update(floor_m=next(r["floor_m"] for r in todo if r["cell"] == data["cell"]))
        mt.save(path, data)

    dem.save = save
    with ThreadPoolExecutor(3) as pool:
        pending = {}

        def start(i):
            r = todo[i]
            files = [mt.CACHE / "dem" / f"USGS_13_{t}.tif" for t in sweep.sources(r)]
            b = sweep.bounds(r)
            pending[b] = pool.submit(stream, files, b, land=land, voids=voids)

        for i in range(min(len(todo), 3)):
            start(i)

        def fetch(files, bounds):
            result = pending.pop(bounds).result()
            i = next(i for i, r in enumerate(todo) if sweep.bounds(r) == bounds) + 3
            if i < len(todo):
                start(i)
            return result

        adapt(
            sweep.masks,
            fit_grid=lambda: todo,
            state=lambda: land,
            WORK=dest,
            OUT=dest,
            MASKS=dest / "masks",
            mt=dem,
            belt=adapter,
            merge=fetch,
        )()


LOCAL = {
    **{k: v[:2] for k, v in IDAHO.items()},
    **c.SERVICES,
    "Blaine": wave_source("Wood River")[:2],
    "Fremont": wave_source("Island Park")[:2],
    "Benewah": (
        "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Benewah_County_Parcels/FeatureServer/0",
        "Parcel,pin,GIS_Acres,ClassCd",
    ),
    "Idaho": (
        "https://services7.arcgis.com/gqcDdwE7LMrYrEMJ/arcgis/rest/services/Parcels/FeatureServer/0",
        "Parcel_ID",
    ),
}
LOCAL.update(GAPS)
DIRECT = {"MT": (swan.DNRC, sweep.FIELDS), "WY": (ranch.wy.WY, "parcelnb,jurisdicti,landgrossa,FID")}


def jobs(r, a, info):
    if r["state"] != "ID":
        yield r["state"], a, DIRECT[r["state"]], "1=1"
        return
    for name, (code, g) in counties("ID").items():
        if not g.intersects(sh.box(*sweep.bounds(r))):
            continue
        part = a & sweep.raster([g], a.shape, Affine(*info["affine"]))
        if not part.any():
            continue
        if name in LOCAL:
            yield name, part, LOCAL[name], "1=1"
        elif source("id-sweep/sources")[name]["status"] == "available":
            yield name, part, STATE, f"County='{name}'"
        else:
            yield name, part, None, None


def query_cell(r):
    disk()
    base = r["grid"] + "/" + str(r["cell"])
    info = read(base)
    a = np.load(WORK / (base + ".npz"))["candidate"]
    if info["floor_m"] != r["evidence"]["R2"]["floor_m"] or int(a.sum()) != info["query_cells"]:
        raise ValueError("Mask mismatch")
    coverage = {}
    for name, part, adapter, where in jobs(r, a, info):
        coverage[name] = dict(pixels=int(part.sum()), available=bool(adapter))
        if not adapter:
            continue
        acquire(WORK / "pages", key(r) + name, part, info, adapter, where)
    mt.save(WORK / "coverage" / (key(r) + ".json"), coverage)


def fetch_ready():
    todo = [r for r in selected() if (WORK / r["grid"] / f"{r['cell']}.json").exists()]
    print("masks ready", len(todo))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(query_cell, todo))


@lru_cache(None)
def context(state):
    path, digest = ARCHIVES[state]
    if us.file_digest(path) != digest:
        raise ValueError("PAD digest")
    meta, _, geoms, fields = pad(state, columns=["Own_Type", "Mang_Name"])
    public, usfs = c.fee_trees(meta, geoms, fields)
    area = sh.box(*sh.total_bounds([g for _, g in counties(state).values()]))
    tribes = sh.STRtree([p for _, p in belt.tiger(swan.TRIBES, area)])
    return public, usfs, tribes


def prior():
    ids = set()
    for deck in [
        "id-sweep/index",
        "wyoming/screen",
        "payette/index",
        "panhandle/index",
        "wave2/plots",
        "../snowrecon_inholdings",
        "bear-river/plots",
        "clearwater/index",
    ]:
        for r in source(deck)["rows"]:
            if r["area"].endswith(", ID"):
                ids.update(k.strip() for k in r["parcel"].split("+"))
    return ids


def inventory(state, features, seen, old, stats, region=None):
    public, usfs, tribes = context(state)
    parcels = defaultdict(list)
    for name, fields, f in features:
        stats["records"] += 1
        a = f["properties"]
        if set(a) != set(fields.split(",")) or set(f) != {"geometry", "properties"}:
            raise ValueError("Fields")
        pid = str(a.get(fields.split(",")[0]) or a.get("pin") or "").strip()
        pattern = {
            "ID": r"(?=[A-Z0-9.-]*[0-9])[A-Z0-9][A-Z0-9.-]{5,24}",
            "MT": "[0-9]{17}",
            "WY": "[0-9]{14}",
        }[state]
        if not re.fullmatch(pattern, pid) or not f["geometry"]:
            stats["ambiguous"] += 1
            continue
        parcels[pid].append((name, f))
    lots, names, nearby = {}, {}, []
    for pid, parts in parcels.items():
        if pid in seen:
            stats["duplicates"] += len(parts)
            continue
        if len(parts) != 1:
            stats["ambiguous"] += len(parts)
            continue
        name, f = parts[0]
        a = f["properties"]
        g = sh.geometry.shape(f["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type != "Polygon":
            stats["ambiguous"] += 1
            continue
        if region is not None and not len(region.query(g, predicate="intersects")):
            stats["off_mask"] += 1
            continue
        county = next((n for n, (_, p) in counties(state).items() if p.covers(g.centroid)), None)
        if (
            not county
            or (state == "ID" and name != county)
            or (state == "WY" and (a.get("jurisdicti") or "").upper() != county.upper())
        ):
            stats["ambiguous"] += 1
            continue
        seen.add(pid)
        p = swan.project(g)
        nearby.append((pid, p))
        if pid in old:
            stats["prior"] += 1
            continue
        stats["new_ids"] += 1
        stats["screened"] += 1
        kind = a.get("PropType")
        if kind == "Tribal Property" or len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
        elif a.get("PUBLIC_STD") or any(
            not p.touches(public.geometries[i]) for i in public.query(p, predicate="intersects")
        ):
            stats["public"] += 1
        elif (
            state == "MT"
            and kind
            in (
                "Exempt Property",
                "Partial Exempt Property",
                "Non-Valued Property",
                "Non-Valued with Specials",
                None,
            )
        ) or ("ClassCd" in a and (not a["ClassCd"] or str(a["ClassCd"]).startswith("6"))):
            stats["ambiguous"] += 1
        else:
            stats["private"] += 1
            stats["in_mask"] += 1
            lots[pid] = p
            names[pid] = county
    return lots, names, nearby


def roads(state, box):
    codes = [code for code, p in counties(state).values() if p.intersects(box.buffer(0.025))]
    return c.roads(box, codes)


def id_screen():
    seen = set()
    old = prior()
    results = {}
    public, usfs, _ = context("ID")
    for name, entry in read("sources").items():
        if not name in GAPS:
            continue
        for cell in entry["cells"]:
            disk()
            k = name + cell
            stats = c.counts()
            stats.update(prior=0, new_ids=0, ambiguous=0, duplicates=0)
            a = read("gaps/dnrc-" + k)
            features = [(name, entry["outFields"], f) for f in a["features"]]
            lots, names, nearby = inventory("ID", features, seen, old, stats)
            cards = []
            if lots:
                box = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
                with terrain(box) as (ds, _):
                    cards = c.route(ds, lots, names, nearby, roads("ID", box), public, usfs, k, stats, "ID")
                for row in cards:
                    row["snowrecon_id"] = "GAP-ID-" + row["parcel"].replace("+", "-")
            print(k, stats, flush=True)
            results[k] = dict(rows=cards, stats=stats)
    mt.save(WORK / "id-live.json", results)


def shadow_features(r):
    coverage = read("coverage/" + key(r))
    for name, v in coverage.items():
        if not v["available"]:
            continue
        layer = DIRECT.get(name, LOCAL.get(name, STATE))
        page = read("pages/dnrc-" + key(r) + name)
        if not max(page["counts"], default=0) <= len(page["features"]) <= sum(page["counts"]):
            raise ValueError("Incomplete batch")
        for f in page["features"]:
            yield name, layer[1], f


def shadow_route(ds, p, ids, state, road):
    lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
    evidence = ladder(lat, lon, state)
    fit = evidence["evidence"]["R2"]
    pixels = []

    def capture(t, *args):
        pixels.append(t)
        return {}

    t = adapt(belt.west.terrain, us=SimpleNamespace(measure=capture))(ds, p, lat, lon)
    m = dict(
        road_m=road,
        steep_sustained=t["steep_sustained"],
        return_15_25_m=t["return_15_25_m"],
        transport=t["cat"]["feasible"],
    )
    z, mask, _, _ = pixels[0]
    drop = float(z[mask].max()) - float(z[mask].min())
    if drop < us.CFG["minimum_vertical_m"]:
        m["drop"] = drop
    result = decision(ids, lat, lon, fit, pixels[0], m)
    return dict(result, **evidence, drop=drop, m2=p.area)


def shadow_cell(r, seen):
    disk()
    stats = c.counts()
    for k in swan.TIERS:
        stats.pop(k, None)
    stats.pop("above_floor")
    state = r["state"]
    result = dict(diagnostic=True, rung="R2", stats=stats, sites=[], coverage=read("coverage/" + key(r)))
    features = list(shadow_features(r))
    if not features:
        return result
    prefix = r["grid"] + "/" + str(r["cell"])
    a = np.load(WORK / (prefix + ".npz"))["candidate"]
    affine = Affine(*read(prefix)["affine"])
    region = sh.STRtree(
        [
            sh.make_valid(sh.geometry.shape(p))
            for p, _ in shapes(a.astype("uint8"), mask=a, transform=affine)
        ]
    )
    lots, names, _ = inventory(state, features, seen, set(), stats, region)
    if not lots:
        return result
    box = transform(mt.inverse, sh.box(*sh.total_bounds(list(lots.values())))).envelope
    lines = roads(state, box)
    todo = []
    for ids in mt.assemblies(lots):
        if len(ids) > 3:
            continue
        stats["singles" if len(ids) == 1 else "assemblies"] += 1
        p = sh.union_all([lots[k] for k in ids])
        if p.geom_type != "Polygon" or not p.is_valid:
            stats["invalid"] += 1
            continue
        road = p.distance(lines.geometries[lines.nearest(p)])
        if road > us.CFG["road_limit_m"]:
            stats["road_reject"] += 1
            continue
        todo.append((p, ids, road))
    if not todo:
        return result
    box = transform(mt.inverse, sh.box(*sh.total_bounds([p for p, _, _ in todo]))).envelope
    with terrain(box) as (ds, _):
        for p, ids, road in todo:
            w = geometry_window(ds, [p])
            z = ds.read(1, window=w)
            samples = z[geometry_mask([p], z.shape, ds.window_transform(w), invert=True)]
            if not samples.size or not np.isfinite(samples).all():
                stats["invalid"] += 1
                continue
            if float(samples.max()) - float(samples.min()) < us.screening_relief_m():
                stats["relief_reject"] += 1
                continue
            site = shadow_route(ds, p, ids, state, road)
            stats["routed"] += 1
            result["sites"].append(dict(site, county=", ".join(sorted({names[k] for k in ids}))))
    return result


def shadow_screen(state):

    seen = set()
    for r in selected():
        if r["state"] != state:
            continue
        k = key(r)
        if not (WORK / "coverage" / (k + ".json")).exists():
            break
        path = WORK / "shadow" / (k + ".json")
        sig = sha256(
            json.dumps(
                [r, sorted(seen), list(shadow_features(r)), read("coverage/" + k)], sort_keys=True
            ).encode()
        ).hexdigest()
        if path.exists():
            prior = json.loads(path.read_bytes())
            if prior["sig"] == sig:
                seen.update(prior["seen"])
                continue
        before = seen.copy()
        result = shadow_cell(r, seen)
        print(k, result["stats"], flush=True)
        mt.save(path, dict(sig=sig, seen=sorted(seen - before), result=result))


PRODUCT = "docs/snowrecon_us/mtid-gaps/index.json"


def publish_live():
    disk()
    windows = {}
    totals = Counter()
    rows = []
    for name, data in {"red-lodge": read("live"), **read("id-live")}.items():
        stats = data["stats"]
        stats.pop("above_floor", None)
        stats.setdefault("ambiguous", 0)
        for r in data["rows"]:
            if r["tier"] not in ("pass", "fail"):
                k = "bind_" + r["binding_gate"]
                stats[k] = stats.get(k, 0) + 1
        totals.update(stats)
        windows[name] = dict(
            stats, passes=stats["pass"], distinct_pass_sites=len(swan.pass_sites(data["rows"]))
        )
        rows.extend(data["rows"])
    rows.sort(key=lambda r: (us.tier_order(r), -r["score"], r["parcel"]))
    sites = swan.pass_sites(rows)
    summary = dict(screened=totals["screened"], passes=totals["pass"], distinct_pass_sites=len(sites))
    mt.save(
        OUT / "report.json",
        dict(
            windows=windows, totals=totals, sites=sites, tiers={t: totals[t] for t in swan.TIERS}, **summary
        ),
    )
    mt.save(
        OUT / "sources.json", dict(MT=dict(layer=swan.DNRC, outFields=sweep.FIELDS), ID=read("sources"))
    )
    mt.save(OUT / "fits.json", read("fits"))
    mt.save(OUT / "index.json", stamped(PRODUCT, dict(rows=rows, **summary)))
    print(summary, totals)


def summary(rows):
    passed = [r for r in rows if r["shadow_tier"] == "pass"]
    groups = swan.pass_sites([dict(passed=True, parcel="+".join(r["ids"])) for r in passed])
    return dict(
        diagnostic=True,
        rung="R2",
        cards=len(rows),
        shadow_tiers=Counter(r["shadow_tier"] for r in rows),
        shadow_passes=len(passed),
        distinct_shadow_sites=len(groups),
        shadow_sites=groups,
        passes_without_r0=sum(r["evidence"]["R0"]["floor_m"] is None for r in passed),
    )


def summarize(cells, br_rows):
    results = {}
    for state in ("MT", "ID", "WY"):
        group = [r for r in cells if r["state"] == state]
        qualifies = [r for r in group if r["evidence"]["R2"]["floor_m"] is not None]
        sites = [site for r in group for site in r.get("sites", [])]
        results[state] = dict(
            summary(sites),
            unverified_cells=len(group),
            r2_qualified=len(qualifies),
            masked=sum(r["inside"] for r in qualifies),
            border_voids=sum(r.get("border_voids", 0) for r in group),
        )
    ward = [r for r in br_rows if set(r["ids"]) & set(WARD)]
    return dict(diagnostic=True, rung="R2", states=results, bitterroot=summary(br_rows), ward=summary(ward))


def publish_shadow():
    disk()
    cells = read("ladder")
    for r in cells:
        if not r["inside"] or r["evidence"]["R2"]["floor_m"] is None:
            continue
        k = key(r)
        info = read(r["grid"] + "/" + str(r["cell"]))
        data = read("shadow/" + k)["result"]
        if data["coverage"] != read("coverage/" + k) or data["stats"]["routed"] != len(data["sites"]):
            raise ValueError(k)
        r.update(
            data,
            high=info["high"],
            query_cells=info["query_cells"],
            border_voids=info.get("border_voids", 0),
        )
    br_rows = read("br")
    ward = [r for r in br_rows if set(r["ids"]) & set(WARD)]
    summary_data = summarize(cells, br_rows)
    print(
        {k: {m: v for m, v in j.items() if m != "shadow_sites"} for k, j in summary_data["states"].items()}
    )
    mt.save(
        OUT / "shadow.json",
        dict(diagnostic=True, rung="R2", summary=summary_data, bitterroot=br_rows, ward=ward, cells=cells),
    )


def check_geometry(rows):
    seen = set()
    for r in rows:
        polygon = sh.geometry.shape(r["geometry"])
        line = sh.geometry.shape(r["neighbors"])
        g = swan.project(polygon)
        lon, lat = mt.inverse(g.centroid.x, g.centroid.y)
        if (
            polygon.geom_type != "Polygon"
            or not polygon.is_valid
            or polygon.is_empty
            or line.geom_type != "MultiLineString"
            or not line.is_valid
            or abs(lon - r["lon"]) > 1e-8
            or abs(lat - r["lat"]) > 1e-8
            or abs(g.area - r["m2"]) > 0.01
            or r["parcel"] in seen
        ):
            raise ValueError("Invalid gaps outline")
        seen.add(r["parcel"])


def check(folder=OUT):
    from snowrecon_inputs import payload

    def load(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    live = payload(PRODUCT, load("index"))
    report = load("report")
    data = load("shadow")
    check_geometry(live["rows"])
    if report["sites"] != swan.pass_sites(live["rows"]) or report["passes"] != sum(
        r["passed"] for r in live["rows"]
    ):
        raise ValueError("Live pass sites")
    for row in live["rows"]:
        check = dict(row, calibration=row["calibration"].copy())
        us.apply(check)
        if (
            check != row
            or row["calibration"]["tier"] != row["tier"]
            or row["binding_gate"] != row["calibration"]["binding_gate"]
            or row["zone"] not in report["windows"]
            or "shadow_tier" in row
        ):
            raise ValueError("Live R0 result")
    if (
        not data["diagnostic"]
        or data["rung"] != "R2"
        or len(data["bitterroot"]) != 117
        or data["summary"] != summarize(data["cells"], data["bitterroot"])
    ):
        raise ValueError("Diagnostic scope")
    if data["ward"] != [r for r in data["bitterroot"] if set(r["ids"]) & set(WARD)]:
        raise ValueError("Ward subset")
    rows = data["bitterroot"].copy()
    for cell in data["cells"]:
        if (
            not cell["diagnostic"]
            or cell["rung"] != "R2"
            or ("sites" in cell) != (cell["inside"] and cell["evidence"]["R2"]["floor_m"] is not None)
        ):
            raise ValueError("Shadow coverage")
        rows.extend(cell.get("sites", []))
    for row in rows:
        if not row["diagnostic"] or row["rung"] != "R2" or "tier" in row or "passed" in row:
            raise ValueError("Shadow leak")
        gates = row["gates"]
        m = dict(
            vert_above_floor_m=row["vert_above_floor_m"],
            ski_ac_above_floor=gates["floor"]["ski_ac"],
            road_m=gates["road"]["value"],
            steep_sustained=gates["steep"]["value"],
            return_15_25_m=gates["intermediate"]["value"],
            transport=gates["transport"]["value"],
        )
        m["models"] = us.capacity(m["ski_ac_above_floor"], m["vert_above_floor_m"])
        if "vertical" in gates:
            m["drop"] = gates["vertical"]["value"]
        d = us.evaluate(m)
        if (
            d["tier"] != row["shadow_tier"]
            or d["binding_gate"] != row["binding_gate"]
            or d.get("shortfall") != row["shortfall"]
            or d["gates"] != gates
        ):
            raise ValueError("Shadow gates")


def privacy(folder):
    from snowrecon_inputs import payload

    check(folder)
    files = {"fits.json", "index.json", "report.json", "sources.json", "shadow.json", "README.md"}
    if {p.name for p in folder.iterdir()} != files:
        raise ValueError("Unexpected gap product")
    county_names = set(
        "Adams Bannock Benewah Bingham Boise Bonner Bonneville Boundary Camas Caribou Cassia Clearwater Custer Elmore Franklin Gem Idaho Kootenai Latah Lemhi Lewis Madison Oneida Shoshone Teton Valley Washington Beaverhead Broadwater Flathead Gallatin Lincoln Meagher Park Ravalli Sanders Sublette".split()
    ) | {"Bear Lake", "Lewis and Clark"}
    labels = (
        county_names
        | set(us.CFG["diagnostics"]["crests"])
        | set(
            "MT ID WY R0 R1 R2 mt wy id south red-lodge pass fail discretion near unverified available restricted D_star west-us Polygon MultiLineString unknown capacity floor steep intermediate transport vertical road".split()
        )
        | {"no open layer located"}
    )
    for adapter in [*GAPS.values(), STATE, DIRECT["MT"]]:
        labels.update(adapter)
    keys = county_names | set(
        """ID MT WY R0 R1 R2 ac_per_day ambiguous area assemblies available basis binding_gate bitterroot border_voids calibration capacity cards cat cell cells commercial_cat coordinates county coverage crest days_without_refill deck diagnostic discretion distinct_pass_sites distinct_shadow_sites drop duplicates evidence fail feasible floor floor_m floor_stations floor_verdict free_bytes gate gates geometry grid gross_models high ids in_mask inside intermediate invalid km lat layer lift lon low m2 margin masked models n near neighbors new_ids off_mask outFields parcel pass passed passes passes_without_r0 pilot_capacity_days pilot_storm_days pixels prior private private_tracked public public_adjacent query_cells r2 r2_qualified records red-lodge reference relief_reject returnCountOnly return_15_25_m road road_m road_reject round_trip_m_per_km routed rows rung score screened se_m shadow_passes shadow_sites shadow_tier shadow_tiers shortfall singles sites ski_ac ski_ac_above_floor ski_share snowrecon_id state states station stats status steep steep_max_run_m steep_sustained summary tbar threshold tier tiers totals tracked transport tribal type unverified unverified_cells usfs_adjacent value vert_above_floor_m vert_above_snowline_m vertical view_rays ward windows winter_status zone""".split()
    )
    keys.update(
        "bind_" + k for k in ("floor", "intermediate", "steep", "transport", "vertical", "capacity", "road")
    )

    def visit(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k not in keys and not re.fullmatch("(Adams|Elmore)[0-9]{1,3}", k):
                    raise ValueError("Unexpected gaps key")
                visit(v)
        elif isinstance(x, list):
            for v in x:
                visit(v)
        elif isinstance(x, str):
            if x in labels or set(x.split(", ")) <= labels:
                return
            if not re.fullmatch(
                r"(?:Adams|Elmore)[0-9]{1,3}|[0-9]{1,3}|(?:GAP-(?:MT|ID)-)?(?=[A-Z0-9.-]*[0-9])[A-Z0-9.-]{5,24}(?:[+-][A-Z0-9.-]{5,24}){0,2}",
                x,
            ):
                raise ValueError("Unexpected gaps text")
        elif x is not None and not np.isfinite(x):
            raise ValueError("Invalid number")

    for f in files:
        text = (folder / f).read_text()
        if re.search(
            "owner|mail|situs|site_|displaynam|attentionl|propertycardlink|geocode|locationad|legal|address",
            text,
            re.I,
        ):
            raise ValueError(f)
        if f.endswith(".json"):
            data = json.loads(text)
            visit(payload(PRODUCT, data) if f == "index.json" else data)


def build():
    grids()
    bitterroot()
    red()
    red_screen()
    id_gaps()
    id_screen()
    for grid in ("mt", "wy", "south", "id"):
        shadow_masks(grid)
    fetch_ready()
    for state in ("MT", "ID", "WY"):
        shadow_screen(state)
    publish_shadow()
    publish_live()
    privacy(OUT)
    release_grids()


def release_grids():
    # Keep the checksummed bit masks, not the expanded per-cell work arrays.
    for folder in ("red", "gap-masks", "mt", "wy", "id", "south"):
        for p in (WORK / folder).glob("*.npz"):
            p.unlink()


if __name__ == "__main__":
    {"build": build, "check": lambda: privacy(OUT)}[sys.argv[1]]()
