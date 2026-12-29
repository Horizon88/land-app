"""R0 recovery audit. Source caches are read only. No raster scratch."""

import json, subprocess, shutil, hashlib, re, zlib
from pathlib import Path
from collections import Counter, defaultdict
from functools import lru_cache

from shapely.ops import transform
from rasterio.features import shapes
import snowrecon_wy_ranch as ranch
from contextlib import contextmanager
from snowrecon_inputs import stamped, payload
import fiona
import numpy as np
import rasterio
from affine import Affine
from rasterio.merge import merge
import shapely as sh
import snowrecon_clearwater_mt as sweep
from snowrecon_clearwater_mt import mt, us, c, belt, swan

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/snowrecon_us/mtidwy-recovery"
CACHE = mt.CACHE
PINS = {
    "211": "9a538a5f5de1a15f831225f15f52dc2d5801b604",
    "217": "1b6b5d21064ebb44e834b9721a415d17841d512e",
    "221": "ec7e42aaa0c7ab35cf161006d634df4cdeacb10b",
    "226": "afd42f078c5c58e4bcc3f098b10202e849c97c66",
}
SOURCES = {
    "mt": ("211", "clearwater", "clearwater/montana", "30"),
    "wy": ("217", "wy-sweep", "parcels/WY", "56"),
    "south": ("217", "wy-sweep/idaho", "parcels/ID", "16"),
    "id": ("221", "id-sweep", "id-sweep", "16"),
    "red": ("226", "mtid-gaps", "mtid-gaps/red", "30"),
}
SOUTH = {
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
}


def preflight():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError(f"free bytes {free}")
    return free


def read(path):
    return json.loads(path.read_bytes())


def source(key, file):
    pr, deck, _, _ = SOURCES[key]
    return json.loads(
        subprocess.check_output(
            ["git", "show", PINS[pr] + ":docs/snowrecon_us/" + deck + "/" + file + ".json"], cwd=ROOT
        )
    )


@lru_cache(None)
def counties(key):
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["NAME"]: (f.properties["GEOID"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == SOURCES[key][-1]
            and (key != "south" or f.properties["NAME"] in SOUTH)
        }


def cells(key):
    return [
        r
        for r in source(key, "mt-fits" if key == "mt" else "fits")["rows"]
        if r["inside"] and r["floor_m"] is not None
    ]


def tile(k):
    p = CACHE / "dem" / f"USGS_13_{k}.tif"
    return str(p) if p.exists() else "/vsicurl/" + mt.AWS + k + "/" + p.name


def check_cell(key, r, land):
    info = read(CACHE / SOURCES[key][2] / f"{r['cell']}.json")
    b = sweep.bounds(r)
    shape = tuple(info["shape"])
    clipped = sweep.raster([land.intersection(sh.box(*b))], shape, Affine(*info["affine"]))
    result = dict(cell=r["cell"], pixels=int(clipped.sum()), high=info["high"], mask_sha256=info["sha256"])
    # Both upstream streaming adapters abort before writing on ANY masked/nonfinite
    # pixel, even outside the state. Verify the corresponding packed mask digest.
    if key in ("id", "red"):
        p = CACHE / SOURCES[key][2] / "masks" / f"{r['cell']}.bin"
        if not p.exists() or us.file_digest(p) != info["sha256"]:
            raise ValueError("Missing or stale packed mask")
        if key == "id" and source("id", "report")["windows"][str(r["cell"])]["mask"] != info:
            raise ValueError("ID mask provenance")
        return dict(result, voids=0, coverage="strict upstream read")
    paths = [tile(k) for k in sweep.sources(r)]

    # rasterio.merge opens path inputs sequentially. All windows stay in RAM.
    def scan(inputs):
        data, grid = merge(inputs, bounds=b, masked=True)
        if not grid.almost_equals(Affine(*info["affine"])) or data.shape[1:] != shape:
            raise ValueError("grid shifted")
        z = data[0].filled(np.nan)
        high = (z >= r["floor_m"] + us.CFG["minimum_vertical_m"]) & clipped
        if key in ("south", "wy"):
            candidate = np.load(CACHE / SOURCES[key][2] / f"{r['cell']}.npz")["candidate"]
            if high.sum() != info["high"] or (candidate & ~high).any():
                raise ValueError((key, r["cell"], "changed elevations"))
            high = candidate
        return (
            int((~np.isfinite(z) & clipped).sum()),
            hashlib.sha256(zlib.compress(np.packbits(high).tobytes(), 9)).hexdigest(),
        )

    n, digest = scan(paths)
    if digest != info["sha256"]:
        raise ValueError((key, r["cell"], "mask changed", digest))
    if n:
        remaining, repeated = scan(paths[::-1])
        if repeated != digest:
            raise ValueError("new mask pixels require parcel acquisition")
        result.update(rerun_voids=remaining)
    return dict(result, voids=n, coverage="3DEP replay")


def coverage():
    OUT.mkdir(parents=True, exist_ok=True)
    audit = dict(free_before=preflight(), scratch_bytes=0, grids={})
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_TIMEOUT="60",
        GDAL_HTTP_MAX_RETRY="4",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    ):
        for key in ["mt", "red", "id", "south", "wy"]:
            land = sh.union_all([g for _, g in counties(key).values()])
            rows = audit["grids"][key] = []
            for r in sorted(cells(key), key=lambda x: (int(x["lat"]), int(x["lon"]), x["lat"])):
                print(key, r["cell"], flush=True)
                rows.append(check_cell(key, r, land))

    audit.update(free_after=shutil.disk_usage(ROOT).free)
    mt.save(OUT / "coverage.json", audit)


CHECKS = [
    dict(url="https://apps.fs.usda.gov/arcx/rest/services/EDW?f=json", result="connection timeout"),
    dict(url="https://www.fs.usda.gov/r01/bitterroot/maps-guides", result="HTTP 403"),
    dict(
        url="https://www.fs.usda.gov/r01/bitterroot/recreation/opportunities/winter-sports",
        result="HTTP 403",
    ),
    dict(
        url="https://www.arcgis.com/sharing/rest/search?f=json&q=%22Bitterroot%22%20AND%20%28OSV%20OR%20snowmobile%20OR%20%22over%20snow%22%29",
        result="No matches. No corridor designation verified.",
    ),
]


def evidence(cache):
    """Repeat #199's 3 km USFS-only terrain measurement on each fitted floor."""
    preflight()
    import snowrecon_bitterroot_evidence as ev

    br = ev.br
    br.CACHE = Path(cache)
    if not all((br.CACHE / f).exists() for f in ["selway", "PADUS4_0_State_MT_GDB.zip"]):
        raise FileNotFoundError(cache)
    j = read(ev.ROOT / "evidence/index.json")
    positions = {"BR-" + "-".join(r["ids"]): r for r in read(ev.ROOT / "index.json")["rows"]}
    ward = {"BR-" + "-".join(r["ids"]) for r in source("red", "shadow")["ward"]}
    tiles = [tile(k) for k in ("n46w115", "n47w115", "n46w114")]
    arr, affine = merge(tiles, bounds=(-114.5, 45.65, -113.95, 46.7))
    dem, grid = br.reproject(
        arr[0],
        src_transform=affine,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=br.UTM,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=br.Resampling.bilinear,
    )
    del arr
    dem = dem.squeeze()
    wild = [br.projected(f) for f in br.wilderness()]
    land = ev.eligible(ev.fee_land(), wild, [], dem.shape, grid)
    rows = []
    for k, card in j["cards"].items():
        b = card.get("base_usfs")
        if (
            not b
            or (b["cat_m"] is None and b["tracked_m"] is None)
            or b["public_vert_above_floor_m"] < us.CFG["minimum_vertical_m"]
            or min(b["public_return_m"], b["public_return_from_above_floor_m"]) < us.CFG["minimum_return_m"]
        ):
            continue
        g = br.projected({"geometry": read(ev.ROOT / (k + ".json"))["plot"]})
        area = g.buffer(3000, quad_segs=64)
        sl = ev.from_bounds(*area.buffer(30).bounds, grid).toslices()
        local = grid * grid.translation(sl[1].start, sl[0].start)
        z = dem[sl]
        mask = land[sl] & ev.pixels([area], z.shape, local)
        parcel = ev.pixels([g], z.shape, local)
        check = ev.measure(z, mask, parcel, card["east_100"]["floor_m"])
        if any(b[name] != v for name, v in check.items()):
            raise ValueError(k)
        fits = {}
        for rung, f in card["floor_evidence"].items():
            h = f["floor_m"]
            stats = ev.measure(z, mask, parcel, h) if h is not None else {}
            fits[rung] = dict(
                floor_m=h,
                **{
                    name: stats.get(name)
                    for name in (
                        "public_vert_above_floor_m",
                        "cat_m",
                        "tracked_m",
                        "public_return_from_above_floor_m",
                    )
                },
            )
        rows.append(
            dict(
                id=k,
                ward_bear_creek=k in ward,
                lat=positions[k]["lat"],
                lon=positions[k]["lon"],
                wilderness_m=b["wilderness_m"],
                osv_status="unknown",
                east_100=check,
                floors=fits,
            )
        )
    rows.sort(key=lambda x: (not x["ward_bear_creek"], x["id"]))
    if len(rows) != j["counts"]["corridor_with_return_from_above"]:
        raise ValueError("corridor count")
    mt.save(ev.ROOT / "evidence/base_usfs.json", dict(diagnostic=True, rows=rows, checks=CHECKS))


STATE_ID = "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"
LOCAL = {
    "Latah": "PARCEL_ID",
    "Boundary": "parcel_id",
    "Kootenai": "PIN",
    "Idaho": "Parcel_ID",
    "Fremont": "PIDN",
    "Shoshone": "PV_ID",
    "Clearwater": "PARCEL_ID,ACRES,ClassCd,PropClsDes",
    "Bonner": "pin",
    "Blaine": "Parcel_Num",
    "Benewah": "Parcel,pin,GIS_Acres,ClassCd",
}
FIELDS = {
    "mt": sweep.FIELDS,
    "red": sweep.FIELDS,
    "south": STATE_ID,
    "wy": "parcelnb,jurisdicti,landgrossa,taxyear",
    "gaps": "PARCEL_ID,Acres",
}
OTHER = {
    "Exempt Property",
    "Partial Exempt Property",
    "Non-Valued Property",
    "Non-Valued with Specials",
    None,
}
PATTERN = r"(?=[A-Z0-9.-]*[0-9])[A-Z0-9][A-Z0-9.-]{5,24}"


def allowed(key, name):
    return LOCAL.get(name, STATE_ID) if key == "id" else FIELDS[key]


def pages(key):
    if key == "gaps":
        d = CACHE / "mtid-gaps/gaps"
        for name, v in read(d.parent / "sources.json").items():
            if name in ("Adams", "Elmore"):
                for k in v["cells"]:
                    yield name + k, name, d / f"dnrc-{name}{k}.json"
        return
    d = CACHE / SOURCES[key][2]
    for r in sorted(cells(key), key=lambda x: str(x["cell"])):
        k = str(r["cell"])
        if key == "id":
            for name, v in read(d / f"coverage-{k}.json")["coverage"].items():
                if v["status"] == "available":
                    yield k, name, d / (v["cache"] + ".json")
        else:
            yield k, None, d / (("parcels-" if key in ("wy", "south") else "dnrc-") + k + ".json")


def batch(path, key, name):
    data = read(path)
    # The original acquisition aborts on any returnCountOnly / ID / feature
    # mismatch. Require single queries so dedup cannot hide a short page.
    if key == "gaps" and len(data["features"]) < sum(data["counts"]):
        requery(path, name, data)
    elif len(data["counts"]) > 1 or len(data["features"]) != sum(data["counts"]):
        raise ValueError(f"Reacquire incomplete batch {path.name}")
    for f in data["features"]:
        if set(f) != {"properties", "geometry"} or set(f["properties"]) != set(
            allowed(key, name).split(",")
        ):
            raise ValueError("unexpected source fields")
    return data


@lru_cache(2)
def context(state):
    archive, digest = {
        "MT": (belt.CACHE / "mt.zip", belt.PAD_SHA),
        "ID": (c.CACHE / "id.zip", c.PAD_SHA),
        "WY": (ranch.CACHE / "PADUS4_0_State_WY_GDB.zip", ranch.PAD_HASH),
    }[state]
    if us.file_digest(archive) != digest:
        raise ValueError("PAD digest")
    meta, _, geoms, fields = belt.read(
        f"/vsizip/{archive}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0Fee_State_{state}",
        columns=["Own_Type", "Mang_Name"],
    )
    public, usfs = c.fee_trees(meta, geoms, fields)
    box = sh.box(*sh.total_bounds([g for _, g in counties(state.lower()).values()]))
    return public, usfs, sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, box)])


def exclusion(p, a, state):
    public, _, tribes = context(state)
    if a.get("PropType") == "Tribal Property" or len(tribes.query(p, predicate="intersects")):
        return "tribal"
    if any(not p.touches(public.geometries[i]) for i in public.query(p, predicate="intersects")):
        return "public"
    if state == "MT" and a.get("PropType") in OTHER:
        return "class"
    if a.get("PUBLIC_STD"):
        return "public class"
    if "ClassCd" in a and (not a["ClassCd"] or str(a["ClassCd"]).startswith("6")):
        return "class"


def county_of(key, g):
    return next((n for n, (_, poly) in counties(key).items() if poly.covers(g.centroid)), None)


def mask_tree(key, k):
    d = CACHE / SOURCES[key][2]
    a = np.load(d / (k + ".npz"))["candidate"]
    t = Affine(*read(d / (k + ".json"))["affine"])
    return sh.STRtree(
        [sh.make_valid(sh.geometry.shape(g)) for g, _ in shapes(a.astype("uint8"), mask=a, transform=t)]
    )


def inspect(key):
    entries = defaultdict(dict)
    bad = []
    batches = []
    state = {"gaps": "ID", "south": "ID", "red": "MT"}.get(key, key.upper())
    for k, name, path in pages(key):
        data = batch(path, key, name)
        batches.append(
            dict(
                cell=k,
                county=name,
                counts=data["counts"],
                received=len(data["features"]),
                requeried=data.get("retrieved"),
            )
        )
        region = mask_tree(key, k) if key in ("wy", "south") and data["features"] else None
        for i, f in enumerate(data["features"]):
            a = f["properties"]
            pid = str(a[allowed(key, name).split(",")[0]] or a.get("pin") or "").strip()
            g = sh.geometry.shape(f["geometry"]) if f["geometry"] else None
            pattern = {
                "mt": "[0-9]{17}",
                "red": "[0-9]{17}",
                "wy": "[0-9]{14}",
                "south": "[A-Z0-9.-]{5,24}",
            }.get(key, PATTERN)
            if not re.fullmatch(pattern, pid) or not g:
                if key in ("id", "gaps"):
                    bad.append(dict(cell=k, county=name, feature=i, reason="invalid key or missing shape"))
                continue
            if region is not None and not len(region.query(g, predicate="intersects")):
                continue
            mismatch = False
            if name:
                code, poly = counties("id")[name]
                mismatch = (
                    not poly.covers(g.centroid)
                    or a.get("FIPS", code) != code
                    or a.get("County", name) != name
                )
            if key in ("id", "gaps") and (mismatch or g.geom_type != "Polygon" or not g.is_valid):
                bad.append(
                    dict(cell=k, county=name, parcel=pid, reason="county mismatch" if mismatch else "parts")
                )
            entries[pid].setdefault(json.dumps(f, sort_keys=True), (k, name, g, a, mismatch))
    original = source("red" if key == "gaps" else key, "report")
    old = sweep.existing() if key in ("mt", "red") else set(original.get("also_in", {}))
    for pid, parts in entries.items():
        k, name, g, a, mismatch = next(iter(parts.values()))
        if key == "id":
            good = {
                sh.to_wkb(h)
                for _, _, h, _, m in parts.values()
                if h.is_valid and h.geom_type == "Polygon" and not m
            }
            if len(good) > 1:
                bad.append(dict(parcel=pid, cell=k, reason="variants"))
            continue
        if pid in old:
            continue
        if len(parts) > 1 or g.geom_type != "Polygon" or not g.is_valid:
            if key != "gaps" or len(parts) == 1:
                continue
            for cell, county, *_ in parts.values():
                bad.append(dict(cell=cell, parcel=pid, county=county, reason="parts"))
            continue
        if key in ("south", "wy", "mt", "red"):
            p = swan.project(g)
            county = county_of(key, transform(mt.inverse, p.centroid))
            if not county:
                continue
            reason = exclusion(p, a, state)
            if reason in ("tribal", "public"):
                continue
            mismatch = (key == "wy" and (a["jurisdicti"] or "").upper() != county.upper()) or (
                key == "south" and county != a["County"]
            )
            if reason or mismatch:
                bad.append(dict(cell=k, parcel=pid, county=county, reason=reason or "county mismatch"))

    print(key, len(entries), len(bad), Counter(x["reason"] for x in bad), flush=True)
    return entries, bad, batches


def requery(path, name, data):
    """Reconstruct the exact Adams county query, retaining multiplicity before dedup."""
    import requests

    info = read(path.with_name(path.name[5:]))
    layer = "https://services1.arcgis.com/Qqv4dYPC8Vv8e3c3/ArcGIS/rest/services/D3_Parcels/FeatureServer/4"
    if name != "Adams" or info["layer"] != layer or info["fields"] != FIELDS["gaps"]:
        raise ValueError("Unexpected retry source")
    k = str(info["cell"])
    grid = Affine(*info["affine"])
    a = np.load(CACHE / "id-sweep" / (k + ".npz"))["candidate"]
    a &= sweep.raster([counties("id")[name][1]], a.shape, grid)

    def query(**kw):
        res = requests.post(layer + "/query", data=dict(where="1=1", outSR=4326, **kw), timeout=120)
        res.raise_for_status()
        return res.json()

    counts = []
    rows = []
    for geom in sweep.batches(a, grid):
        params = dict(inSR=4326, geometryType="esriGeometryPolygon", geometry=geom, f="json")
        n = query(**params, returnCountOnly="true")["count"]
        ids = sorted(query(**params, returnIdsOnly="true")["objectIds"])
        page = query(
            objectIds=",".join(map(str, ids)), outFields=FIELDS["gaps"], geometryPrecision=8, f="geojson"
        )["features"]
        if n != len(page) or n != len(set(ids)):
            raise ValueError("short retry")
        counts.append(n)
        rows.extend(dict(properties=f["properties"], geometry=f["geometry"]) for f in page)

    def distinct(features):
        return {json.dumps(f, sort_keys=True) for f in features}

    if counts != data["counts"] or distinct(rows) != distinct(data["features"]):
        raise ValueError("changed batch")
    data["retrieved"] = len(rows)


def prior():
    ids = set()
    for key in ("mt", "id", "wy", "red"):
        for row in source(key, "index")["rows"]:
            ids.update(row["parcel"].split("+"))
    for p in [
        *OUT.parent.glob("*/index.json"),
        *OUT.parent.glob("*/plots.json"),
        ROOT / "docs/snowrecon_inholdings.json",
        OUT.parent / "wyoming/screen.json",
    ]:
        if p.parent == OUT or not p.exists():
            continue
        d = read(p)
        for row in d.get("rows", []) if isinstance(d, dict) else []:
            if isinstance(row, dict) and row.get("parcel"):
                ids.update(str(row["parcel"]).split("+"))
    return {i.strip() for i in ids}


def union_parts(parts):
    gs = []
    for g in parts:
        fixed = sh.make_valid(g)
        gs.extend(x for x in sh.get_parts(fixed) if x.geom_type in ("Polygon", "MultiPolygon"))
    if not gs:
        raise ValueError("no polygon")
    merged = sh.union_all(gs)
    if not merged.is_valid or merged.is_empty:
        raise ValueError("invalid union")
    return merged


def resolve(key, entries, bad, old):
    groups = defaultdict(list)
    for item in bad:
        item["resolved"] = False
        if "parcel" in item:
            groups[item["parcel"]].append(item)
    lots = {}
    for pid, items in groups.items():
        if key not in ("id", "gaps"):
            continue
        parts = list(entries[pid].values())
        names = {n for k, n, g, a, m in parts}
        if len(names) != 1 or any(m for k, n, g, a, m in parts):
            continue
        name = names.pop()
        g = union_parts([g for k, n, g, a, m in parts])
        p = swan.project(g)
        if county_of("id", g) != name:
            continue
        reason = (
            "prior"
            if pid in old
            else next((x for _, _, _, a, _ in parts if (x := exclusion(p, a, "ID"))), None)
        )
        for i, item in enumerate(items):
            item.update(
                resolved=True, action="duplicate" if i >= len(parts) else "union", result=reason or "screen"
            )
        if reason is None:
            lots[pid] = (name, p)
            old.add(pid)
    return lots


def clearwater():
    # The five original Idaho screens are buffered UTM windows, not grid cells.
    batches = []
    windows = []
    for name, center in c.WINDOWS.items():
        area = sh.box(*mt.bounds(*center))
        x, y, *_ = area.bounds
        path = CACHE / f"swmt-{name}-{x}-{y}.tif"
        with rasterio.open(path) as ds:
            inside = sweep.raster([swan.project(area)], ds.shape, ds.transform)
            missing = int((inside & ~np.isfinite(ds.read(1, masked=True).filled(np.nan))).sum())
        if missing:
            raise ValueError("rerun original Clearwater window")
        windows.append(dict(cell=name, pixels=int(inside.sum()), voids=missing))
        for county in (
            ["Latah"]
            if name == "bovill"
            else ["Clearwater", "Latah"] if name == "elk-river" else ["Clearwater"]
        ):
            a = read(c.CACHE / f"{name}-{county}.json")
            fields = allowed("id", county).split(",")
            if (
                any(set(f["properties"]) != set(fields) for f in a["features"])
                or len(a["features"]) != a["count"]
            ):
                raise ValueError("Clearwater parity")
            batches.append(
                dict(
                    cell=name,
                    county=county,
                    counts=[a["count"]],
                    received=len(a["features"]),
                    requeried=None,
                )
            )
    return dict(records=[], batches=batches, windows=windows, ambiguous=0, resolved=0, unresolved=0)


def audit_sources():
    free = preflight()
    old = prior()
    audits = {"clearwater": clearwater()}
    lots = {}
    for key in ("mt", "wy", "south", "red", "id", "gaps"):
        entries, bad, batches = inspect(key)
        resolved = resolve(key, entries, bad, old)
        lots.update(
            {
                pid: dict(county=name, geometry=p.__geo_interface__, key=key)
                for pid, (name, p) in resolved.items()
            }
        )
        print(key, len(resolved), Counter(x.get("result") for x in bad), flush=True)
        expected = source("red" if key == "gaps" else key, "report")
        n = (
            expected["windows"]["red-lodge"]["ambiguous"]
            if key == "red"
            else expected["totals"]["ambiguous"]
        )
        if len(bad) != n:
            raise ValueError((key, len(bad), n))
        audits[key] = dict(
            ambiguous=n,
            resolved=sum(x["resolved"] for x in bad),
            unresolved=sum(not x["resolved"] for x in bad),
            records=bad,
            batches=batches,
        )
        del entries
        context.cache_clear()
    mt.save(ROOT / ".west/recovery-work.json", dict(audits=audits, lots=lots, free_before=free))


PRODUCT = "docs/snowrecon_us/mtidwy-recovery/index.json"


@contextmanager
def terrain(area):
    paths = [tile(k) for k in mt.tiles(area.bounds)]
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_TIMEOUT="60",
        GDAL_HTTP_MAX_RETRY="4",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    ):
        a, t = merge(paths, bounds=area.buffer(0.022).bounds, masked=True, target_aligned_pixels=True)
    if np.ma.getmaskarray(a).any():
        raise ValueError("Incomplete candidate DEM")
    z, dst = mt.reproject(
        a.data[0],
        src_transform=t,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=mt.CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=mt.Resampling.bilinear,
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


def rank_piece(row):
    return swan.TIERS.index(row["tier"]), -row["score"], row["parcel"]


def screen():
    preflight()
    work = read(ROOT / ".west/recovery-work.json")
    rows = []
    neighbors = []
    for key in ("id", "gaps"):
        for k, name, path in pages(key):
            for f in read(path)["features"]:
                if not f["geometry"]:
                    continue
                a = f["properties"]
                pid = str(a[allowed(key, name).split(",")[0]] or a.get("pin") or "").strip()
                g = sh.geometry.shape(f["geometry"])
                if g.is_valid:
                    neighbors.append((pid, swan.project(g)))
    public, usfs, _ = context("ID")
    records = {}
    for pid, v in sorted(work["lots"].items()):
        geom = sh.geometry.shape(v["geometry"])
        stats = Counter()
        cards = []
        # A disconnected title is not a ski route. Evaluate each connected
        # component, then retain one representative with its measured area.
        parts = sh.get_parts(geom)
        for p in parts:
            if p.geom_type != "Polygon" or p.is_empty:
                raise ValueError("Nonpolygonal part")
            area = transform(mt.inverse, p).envelope
            codes = [code for code, h in counties("id").values() if h.intersects(area.buffer(0.025))]
            tree = c.roads(area, codes)
            road = p.distance(tree.geometries[tree.nearest(p)])
            with terrain(area) as ds:
                w = c.geometry_window(ds, [p])
                z = ds.read(1, window=w)
                samples = z[c.geometry_mask([p], z.shape, ds.window_transform(w), invert=True)]
                if not samples.size:
                    stats["subpixel"] += 1
                    continue
                if not np.isfinite(samples).all():
                    raise ValueError("DEM void")
                drop = float(samples.max()) - float(samples.min())
                if drop < us.screening_relief_m():
                    stats["relief_reject"] += 1
                row = belt.measure(ds, p, [pid], v["key"], v["county"], road, public, usfs, drop)
                row.update(
                    area=v["county"] + ", ID",
                    winter_status="unknown",
                    snowrecon_id="REC-ID-" + pid,
                    geometry=transform(mt.inverse, p).__geo_interface__,
                    neighbors=swan.neighbors(neighbors, [pid], p),
                )
                stats["routed"] += 1
                cards.append(row)
        if cards:
            rows.append(min(cards, key=rank_piece))
        records[pid] = dict(parts=len(parts), zone=v["key"], **stats)
        print(pid, stats, flush=True)
    mt.save(ROOT / ".west/recovery-screen.json", dict(records=records, rows=rows))


def publish():
    work = read(ROOT / ".west/recovery-work.json")
    scratch = sum(
        (ROOT / ".west" / f).stat().st_size for f in ("recovery-work.json", "recovery-screen.json")
    )
    if scratch > 2 * 2**30:
        raise ValueError("scratch exceeded")
    runs = read(ROOT / ".west/recovery-screen.json")
    cov = read(OUT / "coverage.json")
    if set(work["lots"]) != set(runs["records"]):
        raise ValueError("incomplete component audit")
    for key, grid in cov["grids"].items():
        if {v["cell"] for v in grid} != {v["cell"] for v in cells(key)}:
            raise ValueError("missing cells")
    audits = work["audits"]
    by_pr = {}
    for pr, pin in PINS.items():
        keys = [
            k
            for k in audits
            if ("226" if k == "gaps" else "211" if k == "clearwater" else SOURCES[k][0]) == pr
        ]
        totals = Counter()
        for key in keys:
            a = audits[key]
            for f in ("ambiguous", "resolved", "unresolved"):
                totals[f] += a[f]
            totals["short_batches"] += sum(b["received"] < sum(b["counts"]) for b in a["batches"])
            totals["requeried"] += sum(b["requeried"] is not None for b in a["batches"])
            grid_rows = cov["grids"].get(key, [])
            totals["void_cells"] += sum(bool(r["voids"]) for r in grid_rows)
            totals["rerun"] += sum("rerun_voids" in r for r in grid_rows)
        by_pr[pr] = dict(pin=pin, totals=totals, grids={key: audits[key] for key in keys})
    mt.save(
        OUT / "audit.json",
        dict(
            sources=by_pr,
            scratch_bytes=scratch,
            free_before=work["free_before"],
            free_after=shutil.disk_usage(ROOT).free,
            components=runs["records"],
        ),
    )
    rows = sorted(runs["rows"], key=rank_piece)
    sites = swan.pass_sites(rows)
    summary = dict(
        screened=len(runs["records"]), passes=sum(r["passed"] for r in rows), distinct_pass_sites=len(sites)
    )
    windows = {}
    for key in ("id", "gaps"):
        subset = [r for r in rows if r["zone"] == key]
        windows[key] = dict(
            screened=sum(x["zone"] == key for x in runs["records"].values()),
            passes=sum(r["passed"] for r in subset),
            distinct_pass_sites=len(swan.pass_sites(subset)),
            binding=Counter(r["binding_gate"] for r in subset if not r["passed"]),
        )
    mt.save(
        OUT / "report.json",
        dict(
            windows=windows,
            totals=dict(**summary, routed=len(rows)),
            sites=sites,
            tiers={k: sum(r["tier"] == k for r in rows) for k in swan.TIERS},
            **summary,
        ),
    )
    mt.save(OUT / "index.json", stamped(PRODUCT, dict(rows=rows, **summary)))


def check_geometry(rows):
    seen = set()
    for row in rows:
        g = sh.geometry.shape(row["geometry"])
        lines = sh.geometry.shape(row["neighbors"])
        p = swan.project(g)
        lon, lat = mt.inverse(p.centroid.x, p.centroid.y)
        if (
            g.geom_type != "Polygon"
            or not g.is_valid
            or g.is_empty
            or not lines.is_valid
            or lines.geom_type != "MultiLineString"
            or abs(lon - row["lon"]) > 1e-8
            or abs(lat - row["lat"]) > 1e-8
            or abs(p.area - row["m2"]) > 0.01
            or row["parcel"] in seen
        ):
            raise ValueError("recovery geometry")
        seen.add(row["parcel"])


def check_evidence(folder):
    data = read(folder / "base_usfs.json")
    ref = read(folder / "index.json")
    if not data["diagnostic"] or len(data["rows"]) != ref["counts"]["corridor_with_return_from_above"]:
        raise ValueError("diagnostic scope")
    if data["checks"] != CHECKS:
        raise ValueError("unexpected evidence links")
    if len({r["id"] for r in data["rows"]}) != len(data["rows"]):
        raise ValueError("duplicate corridor")
    for r in data["rows"]:
        card = ref["cards"][r["id"]]
        b = card["base_usfs"]
        if (
            r["osv_status"] != "unknown"
            or r["wilderness_m"] != b["wilderness_m"]
            or any(b[k] != v for k, v in r["east_100"].items())
        ):
            raise ValueError("changed corridor")
        if set(r["floors"]) != {"R0", "R1", "R2"}:
            raise ValueError("rungs")
        for rung, x in r["floors"].items():
            if x["floor_m"] != card["floor_evidence"][rung]["floor_m"] or (
                x["floor_m"] is None and any(v is not None for v in x.values())
            ):
                raise ValueError("unsupported floor")


COUNTY_LABELS = set(
    "Ada Adams Bannock Benewah Bingham Blaine Boise Bonner Bonneville Boundary Butte Camas Canyon Caribou Cassia Clark Clearwater Custer Elmore Franklin Fremont Gem Gooding Idaho Jefferson Jerome Kootenai Latah Lemhi Lewis Lincoln Madison Minidoka Oneida Owyhee Payette Power Shoshone Teton Valley Washington".split()
) | {"Bear Lake", "Nez Perce", "Twin Falls"}
COUNTY_LABELS.update({name + ", ID" for name in COUNTY_LABELS})
COUNTY_LABELS.update(
    {"Beaverhead", "Big Horn", "Deer Lodge", "Flathead", "Gallatin", "Granite", "Park", "Silver Bow"}
)


def validate(folder=OUT, metrics=None):
    if {p.name for p in folder.iterdir()} != {
        "audit.json",
        "coverage.json",
        "report.json",
        "index.json",
        "README.md",
    }:
        raise ValueError("unreviewed recovery output")
    live = payload(PRODUCT, read(folder / "index.json"))
    audit = read(folder / "audit.json")
    cov = read(folder / "coverage.json")
    report = read(folder / "report.json")
    rows = live["rows"]
    check_geometry(rows)
    evidence_folder = folder.parents[1] / "bitterroot/evidence"
    check_evidence(evidence_folder)
    if audit["scratch_bytes"] > 2 * 2**30 or min(audit["free_before"], cov["free_before"]) < 5 * 2**30:
        raise ValueError("disk guard")
    if set(audit["sources"]) != set(PINS) or set(cov["grids"]) != set(SOURCES):
        raise ValueError("missing sweep")
    for pr, src in audit["sources"].items():
        if src["pin"] != PINS[pr]:
            raise ValueError("changed pin")
        t = src["totals"]
        if (
            t["ambiguous"] != t["resolved"] + t["unresolved"]
            or t["short_batches"] != t["requeried"]
            or t["void_cells"] != t["rerun"]
        ):
            raise ValueError("incomplete audit")
        for key, a in src["grids"].items():
            if (
                len(a["records"]) != a["ambiguous"]
                or sum(x["resolved"] for x in a["records"]) != a["resolved"]
            ):
                raise ValueError("missing record")
            for batch_record in a["batches"]:
                n = (
                    batch_record["requeried"]
                    if batch_record["requeried"] is not None
                    else batch_record["received"]
                )
                if n != sum(batch_record["counts"]):
                    raise ValueError("batch parity")
    if set(audit["components"]) != {row["parcel"] for row in rows}:
        raise ValueError("missing recovery decision")
    for grid in cov["grids"].values():
        if any(x["high"] > x["pixels"] or x["voids"] and "rerun_voids" not in x for x in grid):
            raise ValueError("coverage")
    if (
        report["sites"] != swan.pass_sites(rows)
        or live["passes"] != sum(r["passed"] for r in rows)
        or live["distinct_pass_sites"] != len(report["sites"])
    ):
        raise ValueError("site counts")
    for row in rows:
        if metrics:
            metrics(row)
        check = dict(row, calibration=row["calibration"].copy())
        us.apply(check)
        if (
            check != row
            or row["tier"] != row["calibration"]["tier"]
            or row["binding_gate"] != row["calibration"]["binding_gate"]
            or row["parcel"] not in audit["components"]
        ):
            raise ValueError("recovery gates")
    # Exhaustive token allow-list. Only the reviewed evidence URLs are free text.
    keys = set(
        """sources free_before free_after components totals grids pin short_batches requeried void_cells rerun resolved unresolved records batches counts received feature reason action result parts subpixel relief_reject routed id gaps mt wy south red cell county coverage voids rerun_voids pixels high mask_sha256 scratch_bytes diagnostic rows checks ward_bear_creek wilderness_m osv_status east_100 floors R0 R1 R2 cat_m tracked_m public_vert_above_floor_m public_ski_ac_above_floor public_steep_max_run_m public_return_m public_return_from_above_floor_m binding windows sites tiers screened passes distinct_pass_sites ambiguous pass fail discretion near unverified deck zone area parcel snowrecon_id lat lon m2 road_m public_adjacent usfs_adjacent station pilot_storm_days view_rays low drop intermediate return_15_25_m steep_sustained steep_max_run_m lift calibration cat tracked gates passed floor_verdict floor_m se_m floor_stations vert_above_snowline_m pilot_capacity_days score tier binding_gate winter_status geometry neighbors type coordinates r2 n basis vert_above_floor_m ski_ac_above_floor ski_share models gross_models shortfall gate commercial_cat private_tracked tbar ac_per_day days_without_refill floor road steep transport capacity vertical value threshold margin ski_ac feasible km round_trip_m_per_km""".split()
    )
    labels = set(
        "mt wy south red id gaps class duplicate union screen public tribal prior west-us pass fail unverified near discretion floor road steep intermediate transport capacity vertical unknown Polygon MultiLineString D_star marginal parts variants".split()
    ) | {
        "county mismatch",
        "invalid key or missing shape",
        "strict upstream read",
        "3DEP replay",
        "public class",
    }
    labels.update(COUNTY_LABELS)
    labels.update(c.WINDOWS)
    keys.add("clearwater")

    def visit(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if (
                    k not in keys
                    and k not in PINS
                    and not (x is audit["components"] and re.fullmatch(PATTERN, k))
                ):
                    raise ValueError("unexpected recovery key " + k)
                visit(v)
        elif isinstance(x, list):
            for v in x:
                visit(v)
        elif (
            isinstance(x, str)
            and x not in labels
            and not re.fullmatch(
                r"(?:[a-f0-9]{40}|[a-f0-9]{64}|(?:Adams|Elmore)?[0-9]{1,3}|BR-[0-9]{17}(?:-[0-9]{17})?|(?:REC-ID-)?"
                + PATTERN
                + ")",
                x,
            )
        ):
            raise ValueError("unexpected recovery text")

    for src in audit["sources"].values():
        for group in src["grids"].values():
            for item in group["records"]:
                if "parcel" in item and not re.fullmatch(PATTERN, item["parcel"]):
                    raise ValueError("unexpected parcel key")
    ev = read(evidence_folder / "base_usfs.json")
    del ev["checks"]
    visit([audit, cov, report, live, ev])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step", choices=["coverage", "audit", "evidence", "screen", "publish", "check", "build"]
    )
    parser.add_argument("--bitterroot-cache", type=Path)
    args = parser.parse_args()
    steps = dict(
        coverage=coverage,
        audit=audit_sources,
        evidence=lambda: evidence(args.bitterroot_cache),
        screen=screen,
        publish=publish,
        check=validate,
    )
    if args.step == "build":
        if args.bitterroot_cache is None:
            parser.error("--bitterroot-cache is required")
        try:
            for action in steps.values():
                action()
        finally:
            for f in ("recovery-work.json", "recovery-screen.json"):
                (ROOT / ".west" / f).unlink(missing_ok=True)
    else:
        steps[args.step]()
