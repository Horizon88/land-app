"""Idaho high ground. All acquisition and screening use the shared sweep."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache, partial
from hashlib import sha256
import json
import re
import shutil
import subprocess
import sys
import time
from types import FunctionType, SimpleNamespace
import zlib

from affine import Affine
import fiona
import numpy as np
import rasterio
import requests
import shapely as sh

import snowrecon_clearwater_mt as sweep
from snowrecon_clearwater_mt import belt, c, mt, swan, us
from snowrecon_inholdings import PARCELS
from snowrecon_inputs import stamped
from snowrecon_panhandle import IDAHO
from snowrecon_wave2 import source as wave_source


OUT = c.OUT.parent / "id-sweep"
WORK = mt.CACHE / "id-sweep"
GRID = [(round(42 + i * 0.32, 2), round(-117.3 + j * 0.4, 2)) for i in range(23) for j in range(17)]
PAD = mt.CACHE / "payette/PADUS4_0_State_ID_GDB.zip"
COUNTY = "tl_2025_us_county.zip"


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(mt.CACHE / COUNTY)) as src:
        return {
            f.properties["NAME"]: (f.properties["GEOID"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == "16"
        }


@lru_cache(None)
def state():
    return sh.union_all([g for _, g in counties().values()])


def fits():
    rows = configured(sweep.fit_grid, state=state, GRID=GRID)()
    mt.save(
        WORK / "fits.json",
        dict(rows=rows, unverified_cells=[r["cell"] for r in rows if r["inside"] and r["floor_m"] is None]),
    )
    print([r for r in rows if r["lat"] == 46.8 and r["inside"]], flush=True)
    print(sum(eligible(r) for r in rows), flush=True)


def eligible(r):
    return r["inside"] and r["floor_m"] is not None


def priority(r):
    return (
        (0 if r["lat"] >= 46.48 else 1 if r["lon"] <= -116 and r["lat"] >= 44.56 else 2, r["se_m"] or 0)
        if eligible(r)
        else (3, 0)
    )


def rows():
    return sorted(json.loads((WORK / "fits.json").read_bytes())["rows"], key=priority)


def stream(files, bounds, aligned=False):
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
        if np.ma.getmaskarray(a).any() or not np.isfinite(a).all():
            raise ValueError("Incomplete 3DEP")
        return a.data, t


sweep_merge = sweep.merge


def read_pad(*args, columns, **kwargs):
    return belt.read(f"/vsizip/{PAD}/PADUS4_0_StateID.gdb", layer="PADUS4_0Fee_State_ID", columns=columns)


def masks():
    mt.fetch((PAD, c.PAD_URL))
    for file in (COUNTY, swan.TRIBES):
        if not (mt.CACHE / file).exists():
            mt.fetch((mt.CACHE / file, swan.TIGER + ("COUNTY/" if file == COUNTY else "AIANNH/") + file))
    if not (WORK / "mt.zip").exists():
        (WORK / "mt.zip").symlink_to(PAD)
    before = (WORK / "fits.json").read_bytes() if (WORK / "fits.json").exists() else None
    fits()
    if before != (WORK / "fits.json").read_bytes():
        for p in (WORK / "masks").glob("*.bin"):
            p.unlink()
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(4) as pool:
        list(pool.map(mask_part, range(4)))


def cached(r):
    k = str(r["cell"])
    path = WORK / "masks" / (k + ".bin")
    if not all(p.exists() for p in (path, WORK / (k + ".json"), WORK / (k + ".npz"))):
        return False
    info = load(k)
    a = np.load(WORK / (k + ".npz"))["candidate"]
    return (
        us.file_digest(path) == info["sha256"]
        and list(a.shape) == info["shape"]
        and a.sum() == info["query_cells"]
    )


def mask_part(i):
    adapter = SimpleNamespace(
        CACHE=WORK, PAD_URL=c.PAD_URL, PAD_SHA=c.PAD_SHA, read=read_pad, Transformer=belt.Transformer
    )
    dem = SimpleNamespace(CACHE=mt.CACHE, fetch=lambda pair: None, save=mt.save, AWS=mt.AWS)
    configured(
        sweep.masks,
        state=state,
        fit_grid=lambda: [r for r in rows()[i::4] if eligible(r) and not cached(r)],
        OUT=WORK / str(i),
        WORK=WORK,
        MASKS=WORK / "masks",
        belt=adapter,
        mt=dem,
        merge=stream,
    )()


STATE = (PARCELS["ID"][0], "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS")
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


def query(url, fields, where, params):
    if "outFields" in params and params["outFields"] != fields:
        raise ValueError("Parcel field mismatch")
    params = dict(params, where=where)
    for i in range(4):
        try:
            r = requests.post(url + "/query", data=params, timeout=100)
            r.raise_for_status()
            result = r.json()
            if "error" in result:
                raise ValueError(result["error"]["code"])
            return result
        except (requests.RequestException, ValueError):
            if i == 3:
                raise
            time.sleep(2**i)


def inventory():
    def count(name):
        where = f"County='{name}'"
        n = query(*STATE, where, dict(f="json", returnCountOnly="true"))["count"]
        if n or name not in LOCAL:
            status = (
                "available"
                if n
                else "restricted" if name in ("Lemhi", "Adams", "Custer") else "no public layer located"
            )
            return name, dict(status=status, layer="state", returnCountOnly=n, outFields=STATE[1])
        try:
            n = query(*LOCAL[name], "1=1", dict(f="json", returnCountOnly="true"))["count"]
            return name, dict(
                status="available" if n else "empty",
                layer="county",
                returnCountOnly=n,
                outFields=LOCAL[name][1],
            )
        except (requests.RequestException, ValueError):
            return name, dict(
                status="unreachable", layer="county", returnCountOnly=None, outFields=LOCAL[name][1]
            )

    with ThreadPoolExecutor(5) as pool:
        src = dict(pool.map(count, counties()))
    print([(k, v["returnCountOnly"]) for k, v in src.items() if v["status"] == "available"])
    mt.save(WORK / "sources.json", src)


def configured(fn, **options):
    """Isolate the shared implementation's module settings per county and thread."""
    return FunctionType(
        fn.__code__, dict(fn.__globals__, **options), fn.__name__, fn.__defaults__, fn.__closure__
    )


def load(name):
    return json.loads((WORK / (str(name) + ".json")).read_bytes())


def fetch_cell(r):
    key = str(r["cell"])
    info = load(key)
    a = np.load(WORK / (key + ".npz"))["candidate"]
    sources = load("sources")
    coverage = {}
    for name, (code, g) in counties().items():
        if not g.intersects(sh.box(*sweep.bounds(r))):
            continue
        part = a & sweep.raster([g], a.shape, Affine(*info["affine"]))
        if not part.any():
            continue
        entry = sources[name]
        coverage[name] = dict(pixels=int(part.sum()), status=entry["status"])
        if entry["status"] != "available":
            continue
        local = entry["layer"] == "county"
        url, fields = LOCAL[name] if local else STATE
        where = "1=1" if local else f"County='{name}'"
        digest = sha256(np.packbits(part).tobytes() + str((info, url, fields, where)).encode()).hexdigest()[
            :20
        ]
        job = WORK / f"{key}-{code}-{digest}.json"
        mt.save(job, info)
        np.savez_compressed(job.with_suffix(".npz"), candidate=part)
        configured(
            sweep.acquire,
            WORK=WORK,
            FIELDS=fields,
            query=partial(query, url, fields, where),
            batches=sweep.batches,
        )(job)
        coverage[name]["cache"] = "dnrc-" + job.stem
        job.with_suffix(".npz").unlink()
    mt.save(WORK / f"coverage-{key}.json", dict(info=info, coverage=coverage))


def fetch():
    counties()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch_cell, [r for r in rows() if eligible(r)]))


DECKS = (
    "panhandle/index",
    "wave2/plots",
    "../snowrecon_inholdings",
    "bear-river/plots",
    "wyoming/screen",
    "payette/index",
    "clearwater/index",
)
ID_PATTERN = r"(?=[A-Z0-9.-]*[0-9])[A-Z0-9][A-Z0-9.-]{5,24}"


def prior():
    result = defaultdict(list)
    for deck in DECKS:
        path = OUT.parent / (deck + ".json")
        if deck == "payette/index" and not path.exists():
            path = WORK / "payette.json"
            if not path.exists():
                path.write_bytes(
                    subprocess.check_output(
                        [
                            "git",
                            "show",
                            "1ae4763a294351d9da05fb82e48916932638adfe:docs/snowrecon_us/payette/index.json",
                        ]
                    )
                )
            if us.file_digest(path) != "321dc16e5624922631d1294f6023e315572f4c4272f578b7fef8d77df7760cad":
                raise ValueError("Check Payette exclusions")
        ids = {
            pid.strip()
            for r in json.loads(path.read_bytes())["rows"]
            if r["area"].endswith(", ID")
            for pid in r["parcel"].split("+")
        }
        # #211 accepts an explicit ID list as well as Montana numeric strings.
        mt.save(WORK / "prior.json", dict(rows=[dict(ids=sorted(ids))]))
        for pid in configured(sweep.existing, OUT=WORK / "stage", DECKS=["prior"])():
            result[pid].append(deck)
    return result


def records(r):
    key = r["cell"]
    manifest = load(f"coverage-{key}")
    if manifest["info"] != load(key):
        raise ValueError("Stale acquisition")
    for name, src in manifest["coverage"].items():
        if src["status"] != "available":
            continue
        fields = load("sources")[name]["outFields"].split(",")
        for f in load(src["cache"])["features"]:
            a = f["properties"]
            if set(a) != set(fields) or set(f) != {"properties", "geometry"}:
                raise ValueError(name)
            pid = str(a.get(fields[0]) or a.get("pin") or "").strip()
            if not re.fullmatch(ID_PATTERN, pid) or not f["geometry"]:
                yield None
                continue
            g = sh.geometry.shape(f["geometry"])
            code, county = counties()[name]
            if not (
                g.is_valid
                and g.geom_type == "Polygon"
                and not g.is_empty
                and county.covers(g.centroid)
                and a.get("FIPS", code) == code
                and a.get("County", name) == name
            ):
                yield None
                continue
            kind = "private"
            if a.get("PUBLIC_STD"):
                kind = "public"
            elif "ClassCd" in a and (not a["ClassCd"] or str(a["ClassCd"]).startswith("6")):
                kind = None
            yield dict(properties=dict(PARCELID=pid, PropType=kind), geometry=f["geometry"])


def terrain(area):
    dem = SimpleNamespace(**dict(vars(mt), fetch=lambda pair: None))
    return configured(sweep.terrain.__wrapped__, mt=dem, merge=partial(stream, aligned=True))(area)


def screen_cell(r, features, fee, prior_ids):
    k = r["cell"]
    dest = WORK / f"stage-{k}"
    mt.save(dest / "mt-fits.json", dict(rows=[r]))
    mt.save(dest / f"dnrc-{k}.json", dict(features=features))

    def tiger(file, _):
        # #211 expects the Montana selector internally. Only TIGER 16 polygons
        # reach this adapter. Preserve the actual county GEOIDs for roads.
        if file == COUNTY:
            return [
                (dict(GEOID=code, NAME=name, STATEFP="30"), swan.project(g))
                for name, (code, g) in counties().items()
            ]
        return belt.tiger(file, state().envelope)

    def route(ds, lots, names, shapes, roads, public, usfs, _name, stats, _state):
        cards = c.route(ds, lots, names, shapes, roads, public, usfs, f"cell-{k}", stats, "ID")
        for card in cards:
            card["snowrecon_id"] = "IDS-" + card["parcel"].replace("+", "-")
        return cards

    configured(
        sweep.screen,
        OUT=dest,
        WORK=dest,
        existing=lambda: prior_ids,
        fee=lambda: fee,
        FIELDS="PARCELID,PropType",
        belt=SimpleNamespace(tiger=tiger),
        re=SimpleNamespace(fullmatch=lambda _, pid: re.fullmatch(ID_PATTERN, pid)),
        terrain=contextmanager(terrain),
        c=SimpleNamespace(route=route, counts=c.counts, roads=c.roads),
    )()
    return load(f"stage-{k}/screen")


def screen():
    (WORK / "complete.json").unlink(missing_ok=True)
    old = prior()
    cells = [r for r in rows() if eligible(r)]
    raw = {r["cell"]: list(records(r)) for r in cells}
    variants = defaultdict(set)
    for group in raw.values():
        for f in group:
            if f:
                variants[f["properties"]["PARCELID"]].add(json.dumps(f, sort_keys=True))
    if us.file_digest(PAD) != c.PAD_SHA:
        raise ValueError("PAD digest")
    meta, _, geoms, fields = read_pad(columns=["Own_Type", "Mang_Name"])
    fee = c.fee_trees(meta, geoms, fields)
    seen = set()
    results = {}
    for r in cells:
        k = r["cell"]
        stats = Counter(ambiguous=0, duplicates=0)
        features = []
        also = {}
        for f in raw[k]:
            if f is None:
                stats["ambiguous"] += 1
                continue
            pid = f["properties"]["PARCELID"]
            if pid in seen:
                stats["duplicates"] += 1
                continue
            seen.add(pid)
            if len(variants[pid]) > 1:
                stats["ambiguous"] += 1
                continue
            if pid in old:
                also[pid] = old[pid]
            elif f["properties"]["PropType"] == "public":
                stats["public"] += 1
                stats["screened"] += 1
                continue
            features.append(f)
        result = (
            screen_cell(r, features, fee, set(old))
            if features
            else dict(rows=[], stats=c.counts(), tiles=[])
        )
        stats["class_unknown"] = result["stats"].get("ambiguous", 0)
        stats.update(result["stats"])
        stats.pop("above_floor", None)
        stats["records"] = len(raw[k])
        stats["new_ids"] = stats["screened"]
        stats["prior"] = len(also)
        for card in result["rows"]:
            if card["tier"] not in ("pass", "fail"):
                stats["bind_" + card["binding_gate"]] += 1
        result.update(stats=stats, also_in=also)
        results[k] = result
        mt.save(WORK / f"result-{k}.json", result)
    mt.save(WORK / "complete.json", {k: us.file_digest(WORK / f"result-{k}.json") for k in results})


PRODUCT = "docs/snowrecon_us/id-sweep/index.json"


def reason(stats, manifest):
    if not manifest["info"]["high"]:
        return "no high ground"
    if not manifest["info"]["query_cells"]:
        return "excluded ground"
    if not any(x["status"] == "available" for x in manifest["coverage"].values()):
        return "coverage gap"
    if not stats["records"]:
        return "no intersections"
    if not stats["screened"]:
        return "prior or ambiguous"
    if not stats["private"]:
        return "no private candidates"
    if not stats["routed"]:
        return "pre-route rejects"
    if stats["pass"]:
        return "qualified"
    return max((k[5:] for k in stats if k.startswith("bind_")), key=lambda k: stats["bind_" + k])


def publish():
    cells = [r for r in rows() if eligible(r)]
    complete = load("complete")
    if set(complete) != {str(r["cell"]) for r in cells}:
        raise ValueError("Incomplete screen")
    windows = {}
    cards = []
    totals = Counter()
    also = {}
    for r in cells:
        key = str(r["cell"])
        manifest = load("coverage-" + key)
        info = load(key)
        if (
            info != manifest["info"]
            or info["sha256"] != us.file_digest(WORK / "masks" / (key + ".bin"))
            or complete[key] != us.file_digest(WORK / f"result-{key}.json")
        ):
            raise ValueError(key)
        run = load("result-" + key)
        also.update(run["also_in"])
        stats = run["stats"]
        totals.update(stats)
        coverage = {name: v["pixels"] for name, v in manifest["coverage"].items()}
        windows[key] = dict(
            stats,
            passes=stats["pass"],
            distinct_pass_sites=len(swan.pass_sites(run["rows"])),
            reason=reason(stats, manifest),
            coverage=coverage,
            mask=info,
        )
        cards.extend(run["rows"])
    cards.sort(key=lambda r: (swan.TIERS.index(r["tier"]), -r["score"], r["parcel"]))
    sites = swan.pass_sites(cards)
    summary = dict(screened=totals["screened"], passes=totals["pass"], distinct_pass_sites=len(sites))
    report = dict(
        windows=windows,
        totals=totals,
        also_in=also,
        sites=sites,
        tiers={t: totals[t] for t in swan.TIERS},
        **summary,
    )
    print(totals, summary, flush=True)
    check_geometry(cards)
    (OUT / "masks").mkdir(parents=True, exist_ok=True)
    for key in windows:
        shutil.copyfile(WORK / "masks" / (key + ".bin"), OUT / "masks" / (key + ".bin"))
    for name in ("fits.json", "sources.json"):
        shutil.copyfile(WORK / name, OUT / name)
    mt.save(OUT / "report.json", report)
    mt.save(OUT / "index.json", stamped(PRODUCT, dict(rows=cards, **summary)))
    validate(OUT)


def check_geometry(cards):
    seen = set()
    for card in cards:
        g = sh.geometry.shape(card["geometry"])
        p = swan.project(g)
        lines = sh.geometry.shape(card["neighbors"])
        lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
        if (
            g.geom_type != "Polygon"
            or not g.is_valid
            or g.is_empty
            or not lines.is_valid
            or lines.geom_type != "MultiLineString"
            or abs(lon - card["lon"]) > 1e-8
            or abs(lat - card["lat"]) > 1e-8
            or abs(p.area - card["m2"]) > 0.01
            or card["parcel"] in seen
        ):
            raise ValueError("Bad Idaho geometry")
        seen.add(card["parcel"])


def validate(folder):
    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    fits = read("fits")
    src = read("sources")
    report = read("report")
    data = read("index")
    if [(r["lat"], r["lon"]) for r in fits["rows"]] != GRID or len(src) != 44:
        raise ValueError("Grid or county coverage")
    keys = {str(r["cell"]) for r in fits["rows"] if eligible(r)}
    if set(report["windows"]) != keys or {f.name for f in (folder / "masks").iterdir()} != {
        k + ".bin" for k in keys
    }:
        raise ValueError("Missing masks")
    for key, w in report["windows"].items():
        path = folder / "masks" / (key + ".bin")
        mask = w["mask"]
        bits = np.unpackbits(np.frombuffer(zlib.decompress(path.read_bytes()), dtype="uint8"))
        if (
            mask["sha256"] != us.file_digest(path)
            or bits.size != np.prod(mask["shape"])
            or bits.sum() != mask["high"]
            or w["routed"] != sum(w[t] for t in swan.TIERS)
            or w["singles"] + w["assemblies"]
            != w["routed"] + w["road_reject"] + w["relief_reject"] + w["invalid"]
            or w["records"]
            != w["duplicates"] + w["prior"] + w["screened"] + w["ambiguous"] - w["class_unknown"]
            or w["screened"] != w["private"] + w["public"] + w["tribal"] + w.get("class_unknown", 0)
        ):
            raise ValueError("Inconsistent cell " + key)
    cards = data["rows"]
    if report["passes"] != data["passes"] or data["passes"] != report["tiers"]["pass"]:
        raise ValueError("Pass counts")
    if report["screened"] != data["screened"] or report["screened"] != report["totals"]["screened"]:
        raise ValueError("Screen totals")
    for card in cards:
        copy = dict(card, calibration=card["calibration"].copy())
        us.apply(copy)
        if (
            copy["calibration"] != card["calibration"]
            or copy["gates"] != card["gates"]
            or copy["vert_above_snowline_m"] != card["vert_above_snowline_m"]
            or card["tier"] != copy["calibration"]["tier"]
            or card["passed"] != (card["tier"] == "pass")
            or card["binding_gate"] != copy["calibration"]["binding_gate"]
            or set(card["parcel"].split("+")) & report["also_in"].keys()
        ):
            raise ValueError("Unexpected gate or duplicate")
    for t in swan.TIERS:
        n = sum(w[t] for w in report["windows"].values())
        if report["tiers"][t] != n or (t != "fail" and sum(r["tier"] == t for r in cards) != n):
            raise ValueError("Tier totals")
    if report["sites"] != swan.pass_sites(cards) or len(report["sites"]) != data["distinct_pass_sites"]:
        raise ValueError("Site totals")
    check_geometry(cards)


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    for step in sys.argv[1:] or ["masks", "inventory", "fetch", "screen", "publish"]:
        dict(
            masks=masks,
            inventory=inventory,
            fetch=fetch,
            screen=screen,
            publish=publish,
            check=lambda: validate(OUT),
        )[step]()
