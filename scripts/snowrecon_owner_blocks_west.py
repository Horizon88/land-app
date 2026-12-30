"""Owner-block evidence west of Montana. Reuse the Montana graph and gate code."""

import json, re, math, hashlib, shutil, os, time, threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from functools import lru_cache
import requests, fiona, numpy as np, shapely as sh
from shapely.ops import transform
from pyproj import Transformer
import snowrecon_owner_blocks as ob
from snowrecon_owner_blocks import audit, us, mt
import snowrecon_swan as swan

ROOT = us.ROOT
DOC = ROOT / "docs/snowrecon_us"
OUT = DOC / "owner-blocks/west"
WORK = Path(os.environ.get("OBW_WORK", "/tmp/obw"))
ORDER = "ID WY WA OR NV UT AK".split()
CACHE = mt.CACHE
BASIS = "contiguity (no owner field)"
read = lambda p: json.loads(p.read_bytes())


def save(p, obj):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False) + "\n")


def guard():
    free = shutil.disk_usage(ROOT).free
    if free <= 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


URLS = {
    "ID": "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/7",
    "ID-Bonner": "https://cloudgis.bonnercountyid.gov/server/rest/services/Map_Services/Cadastral_Public/MapServer/0",
    "ID-Boundary": "https://server.boundarycountyid.org/arcgis/rest/services/BC_Pub_LandRecords/FeatureServer/32",
    "ID-Shoshone": "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Shoshone_County_Parcels/FeatureServer/0",
    "ID-Kootenai": "https://services1.arcgis.com/igNkUJZ7SGoMjDNi/arcgis/rest/services/ParcelsFull_KC/FeatureServer/7",
    "ID-Clearwater": "https://services2.arcgis.com/bkAz0G7Qq4dmkYCg/arcgis/rest/services/ParcelOwnership_view/FeatureServer/3",
    "WY": "https://services3.arcgis.com/r0iJ85SKZ4zAzz3P/arcgis/rest/services/Wyoming_Parcels_for_2026/FeatureServer/0",
    "WA": "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0",
    "OR-Deschutes": "https://services1.arcgis.com/znO8Hz1SuVVohYhZ/arcgis/rest/services/Taxlots/FeatureServer/0",
    "OR-Baker": "https://services3.arcgis.com/QNL6ESLaMOiSE2DQ/arcgis/rest/services/Baker_County_Oregon_Taxlot_Shapefile/FeatureServer/0",
    "NV": "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0",
    "AK-FNSB": "https://services.arcgis.com/f4rR7WnIfGBdVYFd/arcgis/rest/services/FNSB_Parcels_with_Taxroll_Information/FeatureServer/0",
    "AK-KPB": "https://services.arcgis.com/ba4DH9pIcqkXJVfl/arcgis/rest/services/Redacted_Parcels_view/FeatureServer/0",
    "AK-MatSu": "https://services.arcgis.com/fX5IGselyy1TirdY/arcgis/rest/services/Parcels_OptOut/FeatureServer/2",
    "AK-Anchorage": "https://services2.arcgis.com/Ce3DhLRthdwbHlfF/arcgis/rest/services/PropertyInformation_Hosted/FeatureServer/0",
    "AK-Valdez": "https://services5.arcgis.com/pDiwEHErgACQrcA3/arcgis/rest/services/PUB_PARCELS/FeatureServer/0",
    "UT-Cache": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Cache/FeatureServer/0",
    "UT-Morgan": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Morgan/FeatureServer/0",
    "UT-Weber": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Weber/FeatureServer/0",
    "UT-Wasatch": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Wasatch/FeatureServer/0",
    "UT-Summit": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Summit/FeatureServer/0",
    "UT-Rich": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Rich/FeatureServer/0",
    "UT-Iron": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Iron/FeatureServer/0",
    "UT-Emery": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Emery/FeatureServer/0",
    "UT-Beaver": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Beaver/FeatureServer/0",
    "UT-Sanpete": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Sanpete/FeatureServer/0",
    "UT-Davis": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Davis/FeatureServer/0",
    "UT-Utah": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Utah/FeatureServer/0",
    "UT-BoxElder": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_BoxElder/FeatureServer/0",
    "UT-Sevier": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Sevier/FeatureServer/0",
    "UT-Garfield": "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Garfield/FeatureServer/0",
}
URLS["ID-Blaine"] = (
    "https://services9.arcgis.com/5rkKDrGuFJxI7V5b/arcgis/rest/services/Blaine_County_Parcel_Data/FeatureServer/0"
)
URLS["ID-Adams"] = (
    "https://services1.arcgis.com/Qqv4dYPC8Vv8e3c3/ArcGIS/rest/services/D3_Parcels/FeatureServer/4"
)
KEYS = {
    "ID-Adams": "PARCEL_ID",
    "ID-Blaine": "Parcel_Num",
    "ID": "PARCEL_ID",
    "ID-Bonner": "pin",
    "ID-Boundary": "parcel_id",
    "ID-Shoshone": "PV_ID",
    "ID-Clearwater": "PARCEL_ID",
    "ID-Kootenai": "PIN",
    "WY": "parcelnb",
    "WA": "ORIG_PARCEL_ID",
    "NV": "APN",
    "OR-Baker": "MapTaxlot",
    "OR-Deschutes": "TAXLOT",
}


def metadata():
    def check(k):
        try:
            fields = [
                x["name"]
                for x in requests.get(URLS[k], params=dict(f="json"), timeout=25).json()["fields"]
            ]
        except (requests.RequestException, ValueError, KeyError):
            fields = []
        save(WORK / (k + ".fields"), fields)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(check, URLS))


def capabilities():
    sources = {}
    for k, url in URLS.items():
        fields = read(WORK / (k + ".fields"))
        names = [x for x in fields if re.fullmatch("owner(?:_?name)?_?[123]?|owner_full", x, re.I)]
        allow = bool(names) and k not in ("AK-KPB", "AK-MatSu") and not k.startswith("UT-")
        sources[k] = dict(
            url=url,
            fields=fields,
            comparison_fields=names,
            allow_in_memory=allow,
            block_basis=(
                "same_owner"
                if allow
                else (
                    BASIS
                    if not names
                    else "contiguity (class only)" if k.startswith("UT-") else "contiguity (redacted)"
                )
            ),
            policy=(
                "class only"
                if k.startswith("UT-")
                else (
                    "redaction or opt-out"
                    if names and not allow
                    else "class or geometry only" if not names else "comparison only, discard values"
                )
            ),
            checked=bool(fields),
        )
    save(OUT / "sources.json", sources)
    return sources


def source(state, county):
    name = state + "-" + county.replace(" ", "")
    return name if name in URLS else state


def seeds():
    top = read(ROOT / "data/snowrecon_us_loss_audit.json")["top_15"]
    data = []
    for path in audit.deck_files():
        deck = read(path)
        if not isinstance(deck, dict):
            continue
        for v in deck.get("rows", []):
            area = v.get("area", "")
            state = area[-2:]
            if state not in ORDER or not v.get("parcel"):
                continue
            county = area[:-4].split(" · ")[-1].split(", ")[-1].replace(" Co.", "")
            ids = [i.strip() for i in v["parcel"].split("+")]
            if v.get("tier", v.get("calibration", {}).get("tier")) not in (
                "pass",
                "discretion",
                "near",
            ) and not any(t["state"] == state and set(t["seeds"]) & set(ids) for t in top):
                continue
            data.append(
                dict(
                    state=state,
                    county=county,
                    ids=ids,
                    deck=str(path.relative_to(ROOT)),
                    id=v["snowrecon_id"],
                    floor=v.get("floor_m"),
                    tier=v.get("tier", v.get("calibration", {}).get("tier")),
                    lon=v.get("lon"),
                    lat=v.get("lat"),
                )
            )
    for state in ["ID", "WA", "OR", "NV"]:
        path = DOC / ("r2-shadow/" + state.lower() + ".json")
        for v in read(path)["rows"]:
            data.append(
                dict(
                    state=state,
                    county=v["area"][:-4],
                    ids=v["parcels"],
                    deck=str(path.relative_to(ROOT)),
                    id=v["snowrecon_id"],
                    tier="shadow_only",
                    floor=v["profile_data"]["snow"]["fits"]["R0"]["floor_m"],
                    lat=v["lat"],
                    lon=v["lon"],
                )
            )
    for x in top:
        hit = next((r for r in data if r["state"] == x["state"] and set(r["ids"]) & set(x["seeds"])), {})
        if x["state"] == "WA":
            cell = next(
                (
                    v
                    for v in read(DOC / "orwa-assemblies-2/seeds.json")["cells"]
                    if str(v["cell"]) == str(x["window"])
                ),
                None,
            )
            if cell:
                hit = dict(hit, floor=cell["floor_m"])
        data.append(
            dict(
                state=x["state"],
                county=x["county"],
                ids=x["seeds"],
                deck="top_15",
                id=x["window"],
                tier="window",
                floor=hit.get("floor"),
                lat=hit.get("lat"),
                lon=hit.get("lon"),
            )
        )
    return data


def plan():
    guard()
    rows = seeds()
    save(WORK / "seeds", rows)
    for state in ORDER:
        items = [r for r in rows if r["state"] == state]
        print(
            state,
            len(items),
            Counter(x["county"] for x in items),
            len(set(i for r in items for i in r["ids"])),
        )
    return rows


def request(url, **args):
    for attempt in range(3):
        try:
            v = requests.get(url + "/query", params=args, timeout=35).json()
            if "error" in v:
                raise ValueError("service error")
            return v
        except (ValueError, requests.RequestException):
            if attempt == 2:
                raise RuntimeError("unavailable") from None
            time.sleep(1 + attempt)


def raw(url, fields, where="1=1", box=None):
    args = dict(where=where)
    if box:
        args.update(
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, box)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
    ids = request(url, f="json", returnIdsOnly="true", **args)["objectIds"] or []
    for start in range(0, len(ids), 150):
        chunk = ids[start : start + 150]
        data = request(
            url,
            objectIds=",".join(map(str, chunk)),
            outFields=",".join(fields),
            outSR=4326,
            f="geojson",
            geometryPrecision=9,
        )
        if len(data["features"]) != len(chunk):
            raise RuntimeError("incomplete page")
        for f in data["features"]:
            if not set(f["properties"]) <= set(fields):
                raise RuntimeError("unexpected fields")
            if f.get("geometry"):
                yield f["properties"], sh.make_valid(sh.geometry.shape(f["geometry"]))


def lot_rows(k, where="1=1", box=None):
    cfg = read(OUT / "sources.json")[k]
    pid = KEYS.get(k, "PARCEL_ID")
    names = cfg["comparison_fields"] if cfg["allow_in_memory"] else []
    attrs = (
        ["OWN_TYPE"]
        if k.startswith("UT-")
        else (
            ["PUBLIC_STD", "County"]
            if k == "ID"
            else ["COUNTY_NM"] if k == "WA" else ["County"] if k == "NV" else []
        )
    )
    for a, p in raw(cfg["url"], [pid, *names, *attrs], where, box):
        if not a[pid]:
            continue
        values = tuple(ob.normalize(a.get(x)) for x in names)
        token = values if any(values) else None
        yield str(a[pid]).strip(), p, token, {x: a[x] for x in attrs}


def find(job):
    k, county, ids = job
    file = WORK / (k + "_" + county + ".roots")
    if file.exists():
        return
    pid = KEYS.get(k, "PARCEL_ID")
    roots = defaultdict(list)
    try:
        for i in range(0, len(ids), 24):
            where = (
                pid + " IN (" + ",".join("'" + x.replace("'", "''") + "'" for x in ids[i : i + 24]) + ")"
            )
            for key, p, token, a in lot_rows(k, where):
                if not matches(k, a, county):
                    continue
                roots[key].append(sh.geometry.mapping(p))
        save(file, {i: g[0] for i, g in roots.items() if len(g) == 1})
        print(k, county, len(ids), len(roots), flush=True)
    except Exception as e:
        print(k, county, type(e).__name__, flush=True)


def jobs():
    d = defaultdict(set)
    for r in read(WORK / "seeds"):
        d[source(r["state"], r["county"]), r["county"]].update(r["ids"])
    return [(k, c, sorted(v)) for (k, c), v in d.items()]


def locate():
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(find, jobs()))


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as f:
        return {
            v.properties["GEOID"]: (v.properties["NAME"], sh.geometry.shape(v.geometry))
            for v in f
            if v.properties["STATEFP"] in ("16", "56", "53", "41", "32", "49")
        }


def matches(k, a, county):
    if k == "WA":
        code = "53" + str(a["COUNTY_NM"]).zfill(3)
        return counties().get(code, [None])[0] == county
    if k in ("NV", "ID"):
        return str(a["County"]).replace(" ", "").lower() == county.replace(" ", "").lower()
    return True


def clusters():
    for k, c, ids in jobs():
        path = WORK / (k + "_" + c + ".roots")
        if not path.exists():
            raise RuntimeError("unresolved seed query")
        if set(ids) - set(read(path)):
            raise RuntimeError("unlocated seed")
        plots = {i: sh.geometry.shape(g) for i, g in read(path).items()}
        for patch in sh.get_parts(sh.union_all([p.buffer(0.003) for p in plots.values()])):
            seeds = sorted(i for i, p in plots.items() if p.intersects(patch))
            if seeds:
                yield k, c, seeds, patch.bounds


def keyname(job):
    k, c, roots, _ = job
    return k + "-" + c + "-" + roots[0]


def acquire(job):
    guard()
    k, c, roots, box = job
    dest = WORK / (keyname(job) + ".lots")
    if dest.exists():
        return
    try:
        shapes = {}
        tokens = {}
        disallowed = {}
        raw_names = set()
        for i, p, token, a in lot_rows(k, box=box):
            if not matches(k, a, c):
                continue
            if p.area <= 0:
                continue
            if i in shapes:
                disallowed[i] = "duplicate identifier"
            if k.startswith("UT-") and str(a.get("OWN_TYPE")).casefold() != "private":
                disallowed[i] = "not classified private"
            if a.get("PUBLIC_STD"):
                disallowed[i] = "public class"
            if token:
                raw_names.update(n for n in token if n)
                if re.search(
                    r"\b(united states|usda|forest service|bureau of land management|state of|tribes?|tribal|national forest|department of|city of|county of|public lands)\b",
                    " ".join(n or "" for n in token),
                ):
                    disallowed[i] = "public or tribal class"
            shapes[i] = p
            tokens[i] = token
        graph = ob.edges(shapes)
        seeds = set(roots) & set(graph)
        ring = seeds.copy()
        for _ in range(4):
            ring.update(set().union(*(graph[i] for i in ring)))
        groups = {}
        for i in sorted(ring):
            groups[i] = dict(
                geometry=sh.geometry.mapping(shapes[i]),
                reason=disallowed.get(i),
                adjacency={j: bool(tokens[i] and tokens[i] == tokens[j]) for j in graph[i] if j in ring},
            )
        if not seeds:
            raise ValueError("missing roots")
        check_private(groups, raw_names)
        save(dest, groups)
        print(keyname(job), len(roots), len(shapes), len(groups), flush=True)
    except Exception as e:
        print("ERROR", keyname(job), type(e).__name__, flush=True)


def check_private(obj, values):
    text = json.dumps(obj).casefold()
    if any(len(s) >= 4 and s in text for s in values):
        raise ValueError("privacy")


def rings():
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(acquire, clusters()))


def prepare_land(job):
    key = keyname(job)
    dest = WORK / (key + ".land")
    if dest.exists():
        return
    guard()
    try:
        lots = read(WORK / (key + ".lots"))
        shapes = {i: sh.geometry.shape(v["geometry"]) for i, v in lots.items() if not v["reason"]}
        if not shapes:
            save(dest, {})
            return
        box = tuple(sh.total_bounds(list(shapes.values())))
        masks = []
        for url, attrs, where in [
            (ob.co.west.PAD, ["Own_Type"], "Own_Type <> 'PVT' OR Own_Type IS NULL"),
            (swan.DESIGNATIONS, ["Des_Tp"], "Des_Tp IN ('WA','SW')"),
        ]:
            masks.append(sh.STRtree([q for a, q in raw(url, attrs, where, box)]))
        with fiona.open("zip://" + str(CACHE / swan.TRIBES)) as ds:
            tribes = sh.STRtree(
                [sh.make_valid(sh.geometry.shape(f.geometry)) for f in ds.filter(bbox=box)]
            )
        output = {}
        for i, p in shapes.items():
            if len(tribes.query(p, predicate="intersects")):
                output[i] = {"reason": "tribal intersection"}
                continue
            if len(masks[1].query(p, predicate="intersects")):
                output[i] = {"reason": "wilderness intersection"}
                continue
            parts = masks[0].geometries[masks[0].query(p, predicate="intersects")]
            if not len(parts):
                continue
            cut = p.intersection(sh.union_all(parts))
            if cut.area <= 0:
                continue
            fwd = projector(p.centroid.x)[0]
            q = sh.make_valid(transform(fwd, p))
            measured = ob.overlap(q, sh.make_valid(transform(fwd, cut)))
            measured["bounds_utm"] = measured.pop("bounds_utm12")
            output[i] = dict(
                reason="boundary review" if measured["status"] != "strip" else None, strip=measured
            )
            if not output[i]["reason"]:
                output[i]["usable"] = sh.geometry.mapping(p.difference(cut))
        save(dest, output)
        print(key, len(output), flush=True)
    except Exception as e:
        print("ERROR", key, type(e).__name__, flush=True)


def projector(lon):
    code = 32631 + math.floor(lon / 6)
    return (
        Transformer.from_crs(4326, code, always_xy=True).transform,
        Transformer.from_crs(code, 4326, always_xy=True).transform,
        code,
    )


def land():
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(prepare_land, clusters()))


import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
from affine import Affine


def dataset(job):
    k, c, roots, b = job
    name = keyname(job)
    parcels = read(WORK / (name + ".lots"))
    landdata = read(WORK / (name + ".land"))
    good = {
        i: sh.geometry.shape(landdata.get(i, {}).get("usable", v["geometry"]))
        for i, v in parcels.items()
        if not v["reason"] and not landdata.get(i, {}).get("reason")
    }
    same = read(OUT / "sources.json")[k]["allow_in_memory"]
    graph = {
        i: {j for j, val in parcels[i]["adjacency"].items() if j in good and (val or not same)}
        for i in good
    }
    blocks = set()
    for i in set(roots) & set(good):
        blocks.add(tuple(sorted(ob.component(i, graph, dict.fromkeys(graph, True)))))
    keep = set().union(*blocks)
    return parcels, landdata, {i: good[i] for i in keep}, {i: graph[i] for i in keep}, sorted(blocks)


def dem(job):
    guard()
    key = keyname(job)
    dst = WORK / (key + ".npz")
    if dst.exists() or not (WORK / (key + ".land")).exists():
        return
    try:
        _, _, lots, _, _ = dataset(job)
        if not lots:
            return
        region = sh.box(*sh.total_bounds(list(lots.values())))
        fwd, inv, epsg = projector(region.centroid.x)
        a, b, c, d = transform(fwd, region).buffer(100).bounds
        t = Affine(10, 0, math.floor(a / 10) * 10, 0, -10, math.ceil(d / 10) * 10)
        shape = (math.ceil((d - b) / 10) + 2, math.ceil((c - a) / 10) + 2)
        if math.prod(shape) > 18000000:
            raise ValueError("oversize raster")
        z = np.full(shape, np.nan, dtype=np.float32)
        tiles = []
        with rio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_TIMEOUT="25",
            GDAL_HTTP_MULTIRANGE="YES",
            GDAL_HTTP_MULTIPLEX="NO",
            GDAL_HTTP_MAX_RETRY="2",
        ):
            for tile in mt.tiles(region.bounds):
                if not sh.box(
                    -int(tile[4:]), int(tile[1:3]) - 1, 1 - int(tile[4:]), int(tile[1:3])
                ).intersects(region.buffer(0.001)):
                    continue
                file = CACHE / "dem" / ("USGS_13_" + tile + ".tif")
                url = mt.AWS + tile + "/" + file.name
                with rio.open(file if file.exists() else "/vsicurl/" + url) as ds:
                    w = (
                        ds.window(*region.buffer(0.001).bounds)
                        .round_offsets()
                        .round_lengths()
                        .intersection(rio.windows.Window(0, 0, ds.width, ds.height))
                    )
                    v = ds.read(1, window=w, masked=True).filled(np.nan)
                    reproject(
                        v,
                        z,
                        src_crs=ds.crs,
                        src_transform=ds.window_transform(w),
                        dst_crs=epsg,
                        dst_transform=t,
                        resampling=Resampling.bilinear,
                        src_nodata=np.nan,
                        dst_nodata=np.nan,
                        init_dest_nodata=False,
                    )
                    tiles.append(tile)
        np.savez(dst, z=z, t=tuple(t), epsg=epsg, tiles=tiles)
        print(key, shape, flush=True)
    except Exception as e:
        print("DEM_ERROR", key, type(e).__name__, flush=True)


def dems():
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(dem, clusters()))


def roadpath(code):
    name = "tl_2025_" + code + "_roads.zip"
    p = CACHE / name
    if p.exists():
        return p
    p = WORK / name
    if not p.exists():
        guard()
        resp = requests.get("https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name, timeout=60)
        resp.raise_for_status()
        p.write_bytes(resp.content)
    return p


def roads(job):
    key = keyname(job)
    dest = WORK / (key + ".roads")
    if dest.exists():
        return
    try:
        lots = dataset(job)[2]
        if not lots:
            save(dest, {})
            return
        area = sh.box(*sh.total_bounds(list(lots.values()))).buffer(0.07)
        fwd = projector(area.centroid.x)[0]
        vv = []
        for code, (name, q) in counties().items():
            if not area.intersects(q):
                continue
            with fiona.open("zip://" + str(roadpath(code)), include_fields=["MTFCC"]) as ds:
                vv.extend(
                    transform(fwd, sh.geometry.shape(f.geometry))
                    for f in ds.filter(bbox=area.bounds)
                    if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                )
        tree = sh.STRtree(vv)
        whole = read(WORK / (key + ".lots"))
        save(
            dest,
            {i: ob.road(transform(fwd, sh.geometry.shape(whole[i]["geometry"])), tree) for i in lots},
        )
    except Exception as e:
        print("ROAD_ERROR", key, type(e).__name__, flush=True)


def roadwork():
    counties()
    for code in sorted(
        {
            cd
            for job in clusters()
            for cd, (_, p) in counties().items()
            if p.intersects(sh.box(*job[-1]).buffer(0.09))
        }
    ):
        try:
            roadpath(code)
        except requests.RequestException:
            print(code, "missing")
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(roads, clusters()))


def identifier(state, county, ids):
    return (
        "OBW-"
        + state
        + "-"
        + hashlib.sha256((county + ":" + "+".join(ids)).encode()).hexdigest()[:16].upper()
    )


def layout(job, ids, lots, floor, road):
    p = sh.union_all([lots[i] for i in ids])
    return dict(
        geometry=sh.geometry.mapping(p),
        lon=p.centroid.x,
        lat=p.centroid.y,
        rule="R0",
        snowrecon_id=identifier(job[0][:2], job[1], ids),
        floor_m=floor,
        road_m=road,
    )


def check(r, z, t, code):
    epsg, p, inv = audit.route.project(r)
    if epsg != code or p.geom_type not in ("Polygon", "MultiPolygon"):
        return None
    w = rio.windows.from_bounds(*p.buffer(3 * t.a).bounds, t).round_offsets().round_lengths()
    z = z[w.toslices()].astype(float)
    t = rio.windows.transform(w, t)
    mask = geometry_mask([p], z.shape, t, invert=True)
    if not mask.any() or not np.isfinite(z[mask]).all():
        return None
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    if not np.isfinite(slope[mask]).all():
        return None
    run, sustained = audit.route.terrain.steep_runs(z, mask & (slope > 35), t.a)

    def clear(line):
        if not line:
            return False
        fwd = projector(r["lon"])[0]
        path = transform(fwd, sh.LineString(line["polyline"]))
        return bool(
            p.buffer(0.000001).covers(path)
            and not (geometry_mask([path], z.shape, t, invert=True, all_touched=True) & sustained).any()
        )

    v = audit.analyse(r, (z, t))
    cat, ret = v["cat"], v["return_line"]
    if set(v["failed"]) == {"steep"} and ret and not clear(cat):
        fwd = projector(r["lon"])[0]
        start = np.ravel_multi_index(rio.transform.rowcol(t, *fwd(*ret["polyline"][-1])), z.shape)
        end = int(np.where(mask, z, -np.inf).argmax())
        route = audit.route
        nodes = route.ascent(route.links(z, mask & ~sustained, p, t), z, start, end, 25)
        alt = route.describe(nodes, z, t, p, inv)
        if clear(alt):
            cat = alt
    test = us.evaluate(
        dict(
            drop=float(np.ptp(z[mask])),
            road_m=r["road_m"],
            steep_sustained=run >= audit.route.terrain.SUSTAINED_M,
            transport=bool(cat),
            return_15_25_m=v["return_m"],
            vert_above_floor_m=v["vertical_m"],
            ski_ac_above_floor=v["reachable_ac"],
            models=us.capacity(v["reachable_ac"], v["reachable_vertical_m"]),
        )
    )
    tier, shortfall = ob.classify(v, clear(cat), clear(ret))
    if test["tier"] == "near" and tier == "fail":
        tier = "near"
    return dict(
        tier=tier,
        shortfall=shortfall,
        vertical_m=v["vertical_m"],
        return_m=v["return_m"],
        steep_max_run_m=run,
        days=v["days"],
        gates=test["gates"],
        cat_clear=clear(cat),
        return_clear=clear(ret),
        cat_line=cat["polyline"] if cat else [],
        descent=ret["polyline"] if ret else [],
    )


def params(job):
    k, c, roots, _ = job
    key = keyname(job)
    parcels, land, lots, graph, blocks = dataset(job)
    roads = read(WORK / (key + ".roads"))
    with np.load(WORK / (key + ".npz")) as f:
        z = f["z"].astype(float)
        t = Affine(*f["t"])
        code = int(f["epsg"])
    fwd = Transformer.from_crs(4326, code, always_xy=True).transform
    info = {}
    for i, g in lots.items():
        p = transform(fwd, g)
        m = geometry_mask([p], z.shape, t, invert=True)
        a = z[m]
        if a.size and np.isfinite(a).all():
            info[i] = (float(a.min()), float(a.max()), float(roads[i]))
        else:
            info[i] = None
    seeds = [r for r in read(WORK / "seeds") if r["state"] == k[:2] and r["county"] == c]
    floors = {
        i: next(
            (
                r["floor"]
                for r in sorted(seeds, key=lambda v: (v["tier"] != "window", len(v["ids"]), v["id"]))
                if i in r["ids"] and r["floor"] is not None
            ),
            None,
        )
        for i in roots
    }
    return lots, graph, blocks, z, t, code, info, floors


def screen(job):
    key = keyname(job)
    dest = WORK / (key + ".scan")
    if dest.exists() or not (WORK / (key + ".npz")).exists():
        return
    guard()
    lots, graph, blocks, z, t, code, info, floors = params(job)
    roots = set(job[2])
    rows = []
    cards = []
    counts = Counter()
    for block in blocks:
        eligible = roots.intersection(block)
        best = False
        for ids in ob.groups(graph, eligible):
            if len(ids) > 3 and best:
                break
            counts[len(ids)] += 1
            floor = next((floors[i] for i in ids if floors.get(i) != None), None)
            d = dict(lots=ids, floor_m=floor)
            rows.append(d)
            if floor is None or not all(info[i] for i in ids):
                d.update(tier="unverified", reason="missing R0 fit" if floor is None else "no DEM cell")
                continue
            lo = min(info[i][0] for i in ids)
            upper = max(ids, key=lambda i: info[i][1])
            access = min(ids, key=lambda i: info[i][2])
            high = info[upper][1]
            road = info[access][2]
            vertical = max(0.0, high - max(lo, floor))
            d.update(upper_lot=upper, road_lot=access, road_m=road, vertical_m=vertical)
            if (
                road > us.CFG["road_limit_m"]
                or vertical < us.CFG["minimum_vertical_m"] - us.CFG["discretion_margin_m"]
            ):
                d.update(tier="fail", reason="road" if road > us.CFG["road_limit_m"] else "vertical")
                continue
            r = layout(job, ids, lots, floor, road)
            try:
                v = check(r, z, t, code)
            except (ValueError, IndexError, sh.errors.GEOSException):
                v = None
            if not v:
                d.update(tier="unverified", reason="grid or route geometry")
                continue
            if v["descent"]:
                line = sh.LineString(v["descent"])
                d["return_lot"] = max(ids, key=lambda i: line.intersection(lots[i]).length)
            d.update(
                tier=v["tier"],
                return_m=v["return_m"],
                steep_max_run_m=v["steep_max_run_m"],
                reason=",".join(k for k, g in v["gates"].items() if not g["pass"]) or "clear",
            )
            if v["tier"] in ("pass", "discretion", "steep terrain review", "near"):
                cards.append(dict(**r, **v, lots=ids))
                if len(ids) <= 3 and v["tier"] != "near":
                    best = True
        print(key, len(block), dict(counts), len(cards), flush=True)
    save(dest, dict(rows=rows, cards=cards))


def worker(j):
    try:
        screen(j)
    except Exception as e:
        print("SCAN_ERROR", keyname(j), type(e).__name__, flush=True)


def scan():
    from multiprocessing import get_context

    todo = sorted(clusters(), key=lambda j: ORDER.index(j[0][:2]))
    with get_context("spawn").Pool(4) as pool:
        pool.map(worker, todo, chunksize=1)


def known_lots():
    return {
        (x["state"], i)
        for x in read(WORK / "seeds")
        if x["tier"] in ("pass", "discretion", "shadow_only")
        for i in x["ids"]
    }


def options():
    known = known_lots()
    for f in sorted(WORK.glob("*.scan")):
        state = f.name[:2]
        for r in read(f)["cards"]:
            r["known_site_variant"] = any((state, i) in known for i in r["lots"])
            yield r


def lidar_order(r):
    return (
        r["known_site_variant"],
        ORDER.index(r["snowrecon_id"][4:6]),
        len(r["lots"]),
        -r["return_m"],
        r["snowrecon_id"],
    )


def lidar_one(r):
    from http.server import ThreadingHTTPServer

    uid = r["snowrecon_id"]
    path = audit.WORK / (uid + ".result")
    guard()
    if path.exists():
        return
    meter = audit.WORK / "bytes"
    with audit.LOCK:
        count = int(meter.read_text())
    if count >= audit.LIMIT - 2**20:
        return
    try:
        audit.metadata(r)
        with ThreadingHTTPServer(("127.0.0.1", 0), audit.Meter) as server, rio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_MULTIRANGE="YES",
            GDAL_HTTP_MULTIPLEX="NO",
            GDAL_HTTP_MAX_RETRY="0",
        ):
            server.urls, server.sizes, server.failure = {}, {}, None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                log, grid = audit.window(r, server)
            finally:
                server.shutdown()
        if grid:
            with COMPUTE:
                measured = check(r, *grid, log["epsg"])
            status = {
                "pass": "confirmed",
                "steep terrain review": "confirmed_with_steep_review",
                "discretion": "weakened",
            }.get(measured["tier"], "fails_on_lidar")
        else:
            measured = None
            status = "no_lidar" if log["reason"] == "no TNM products" else "pending_lidar"
        save(path, dict(status=status, source=log, metrics=measured))
        print(uid, status, flush=True)
    except Exception as e:
        print("pending", uid, type(e).__name__, flush=True)


COMPUTE = threading.Semaphore(2)


def lidar(rows):
    from unittest.mock import patch

    audit.LIMIT = 2**31
    audit.WORK = WORK / "lidar"
    audit.WORK.mkdir(exist_ok=True)
    meter = audit.WORK / "bytes"
    if not meter.exists():
        meter.write_text("0")
    fetch = audit.fetch_range
    locks = [threading.Lock() for _ in range(256)]

    def cached(method, url, headers, count, expected):
        # Identical reads of one published COG across multiple layouts cost one transfer.
        key = hashlib.sha256((method + url + str(expected)).encode()).hexdigest()
        cache = audit.WORK / key
        with locks[int(key[:2], 16)]:
            if cache.exists():
                meta, payload = cache.read_bytes().split(b"\n", 1)
                return json.loads(meta), payload
            response, data = fetch(method, url, headers, count, expected)
            cache.write_bytes(json.dumps(dict(response)).encode() + b"\n" + data)
            return response, data

    with patch.object(audit, "guard", guard), patch.object(
        audit, "fetch_range", cached
    ), ThreadPoolExecutor(6) as pool:
        list(pool.map(lidar_one, rows))


def final(r):
    uid = r["snowrecon_id"]
    path = WORK / "lidar" / (uid + ".result")
    data = (
        read(path)
        if path.exists()
        else dict(status="not_requested" if r["tier"] == "near" else "pending_lidar")
    )
    v = dict(r, tier_10m=r["tier"], lidar_class=data["status"])
    if data.get("metrics"):
        v.update(data["metrics"])
    elif data["status"] == "pending_lidar":
        v["tier"] = "pending_lidar"
    if uid.startswith("OBW-AK-"):
        v["tier"] = "unverified"
    v["passed"] = v["tier"] == "pass"
    return v, data.get("source")


def representatives(rows):
    # Lot overlap is transitive. Keep new layouts separate from re-cuts.
    rank = ["pass", "steep terrain review", "discretion", "near", "pending_lidar"]
    selected = []
    for known in (False, True):
        groups = []
        for r in rows:
            if r["known_site_variant"] != known or r["tier"] not in rank:
                continue
            ids = {(r["area"], i) for i in r["lots"]}
            members = [r]
            for lots, items in groups[:]:
                if not ids.isdisjoint(lots):
                    groups.remove((lots, items))
                    ids.update(lots)
                    members.extend(items)
            groups.append((ids, members))
        for _, items in groups:
            winner = min(
                items,
                key=lambda v: (
                    rank.index(v["tier"]),
                    v["lidar_class"] == "no_lidar",
                    len(v["lots"]),
                    -v["return_m"],
                    v["snowrecon_id"],
                ),
            )
            for v in items:
                v["representative"] = winner["snowrecon_id"]
            selected.append(winner)
    return sorted(
        selected,
        key=lambda v: (
            v["known_site_variant"],
            rank.index(v["tier"]),
            len(v["lots"]),
            v["snowrecon_id"],
        ),
    )


def attach_pass_checks(sites):
    """Only attach evidence for the exact confirmed parcel set."""
    for site in sites:
        if site["tier"] != "pass":
            continue
        key = site["snowrecon_id"]
        path = ROOT / "data/snowrecon_us_due_diligence" / (key + ".json")
        if not path.exists():
            raise ValueError("New pass requires a due-diligence record")
        d = read(path)
        if d["id"] != key or sorted(d["parcels"]) != sorted(site["lots"]) or d["lidar"] != site["lidar_class"]:
            raise ValueError("Due-diligence record does not match the pass")
        site.update(
            dossier=str(path.relative_to(ROOT)),
            checked_on=d["date"] if "date" in d else d["owner_type"]["checked_on"],
            owner_type=d["owner_type"]["value"],
            owners_count=d["owner_type"]["owners_count"],
            ownership_class=d["owner_type"].get("source_class", "unknown"),
            land_exchange_or_deed_limits=d["land_exchange_or_deed_limits"].get("value", "unknown"),
            easement_map=dict(
                status=d["easement_pct"]["status"],
                easement_pct=d["easement_pct"]["value"],
                scope=d["easement_pct"]["scope"],
                recorded_rights="unknown",
            ),
            winter_access=d["winter_access"]["value"],
            nearest_published_plowed_m=d["winter_access"]["nearest_published_plowed_m"],
            sale_status=d["sale_status"]["value"],
            availability="unknown",
        )
    return sites


def publish():
    import gzip

    sources = read(OUT / "sources.json")
    seeds = read(WORK / "seeds")
    known = known_lots()
    dd = []
    pending = []
    for state in ORDER:
        folder = OUT / state.lower()
        folder.mkdir(exist_ok=True)
        src = [r for r in seeds if r["state"] == state]
        audit_rows = []
        blocks = Counter()
        clusters_log = []
        options_log = []
        strips = 0
        for job in clusters():
            k, c, roots, box = job
            if k[:2] != state:
                continue
            key = keyname(job)
            base = sources[k]["block_basis"]
            parcels, land, lots, graph, groups = dataset(job)
            blocks[base] += len(groups)
            trace = {}
            for i, a in sorted(parcels.items()):
                b = land.get(i, {})
                reason = (
                    a["reason"]
                    or b.get("reason")
                    or ("outside eligible seed component" if i not in lots else None)
                )
                trace[i] = dict(reason=reason, strip=b.get("strip"), neighbours=sorted(a["adjacency"]))
                if base == "same_owner":
                    trace[i]["same_owner"] = {n: a["adjacency"][n] for n in sorted(a["adjacency"])}
                if b.get("strip", {}).get("status") == "strip":
                    strips += 1
            clusters_log.append(
                dict(key=key, source=k, county=c, roots=roots, query_bbox=box, blocks=groups, lots=trace)
            )
            if not lots:
                continue
            scan = read(WORK / (key + ".scan"))
            index = {}
            for d in sorted(scan["rows"], key=lambda x: (len(x["lots"]), x["lots"])):
                d.update(cluster=key, block_basis=base)
                for role in ("upper_lot", "return_lot", "road_lot"):
                    d.setdefault(role, None)
                index[tuple(d["lots"])] = d
                audit_rows.append(d)
            for r in scan["cards"]:
                ids = r["lots"]
                d = index[tuple(ids)]
                r["known_site_variant"] = any((state, i) in known for i in ids)
                v, log = final(r)
                shapes = [parcels[i]["geometry"] for i in ids]
                p = sh.union_all([sh.geometry.shape(g) for g in shapes])
                line = sh.LineString(v["descent"]) if v["descent"] else None
                v.update(
                    area=c + ", " + state,
                    parcel=" + ".join(ids),
                    geometry=sh.geometry.mapping(p),
                    parcel_shapes=shapes,
                    lat=p.centroid.y,
                    lon=p.centroid.x,
                    m2=transform(projector(p.centroid.x)[0], p).area,
                    upper_lot=(
                        min(ids, key=lambda i: lots[i].distance(sh.Point(v["cat_line"][-1])))
                        if v["cat_line"]
                        else d["upper_lot"]
                    ),
                    road_lot=d["road_lot"],
                    return_lot=(
                        max(ids, key=lambda i: line.intersection(lots[i]).length) if line else None
                    ),
                    block_basis=base,
                    same_owner=True if base == "same_owner" and len(ids) > 1 else None,
                    strips=[
                        dict(parcel=i, **land[i]["strip"]) for i in ids if land.get(i, {}).get("strip")
                    ],
                )
                d["result"] = {
                    a: b
                    for a, b in v.items()
                    if a not in ("geometry", "parcel_shapes", "descent", "cat_line", "strips")
                }
                d["lidar_source"] = log
                if v["tier"] == "pending_lidar":
                    pending.append(v["snowrecon_id"])
                options_log.append(v)
        selected = representatives(options_log)
        reps = {v["snowrecon_id"]: v.get("representative") for v in options_log}
        for d in audit_rows:
            if "result" in d:
                d["result"]["representative"] = reps[d["result"]["snowrecon_id"]]
        # Avoid duplicating an acquired lot between a new lead and a known variant on the swipe deck.
        cards = []
        seen = set()
        for v in selected:
            if v["tier"] in ("pending_lidar", "near") or seen.intersection(v["lots"]):
                continue
            v["discretion_variants"] = sorted(
                [
                    dict(parcel=r["parcel"], vertical_m=r["vertical_m"], **r["shortfall"])
                    for r in options_log
                    if r["tier"] == "discretion"
                    and r is not v
                    and r.get("representative") == v["snowrecon_id"]
                ],
                key=lambda r: r["parcel"],
            )
            cards.append(v)
            seen.update(v["lots"])
            if not v["known_site_variant"] and v["lidar_class"].startswith("confirmed"):
                dd.append(
                    {
                        k: v[k]
                        for k in (
                            "snowrecon_id",
                            "area",
                            "lots",
                            "lat",
                            "lon",
                            "tier",
                            "lidar_class",
                            "block_basis",
                        )
                    }
                )
        save(folder / "layouts.json", dict(rows=cards))
        ledger = dict(
            seeds=src,
            clusters=clusters_log,
            layouts=audit_rows,
            top_15=[
                x
                for x in read(ROOT / "data/snowrecon_us_loss_audit.json")["top_15"]
                if x["state"] == state
            ],
        )
        (folder / "ledger.json.gz").write_bytes(
            gzip.compress(
                json.dumps(ledger, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
                mtime=0,
            )
        )
        report = dict(
            state=state,
            seeds_by_source=Counter(v["deck"] for v in src),
            blocks_by_basis=blocks,
            layouts_by_lot_count=Counter(len(d["lots"]) for d in audit_rows),
            tiers_10m=Counter(d["tier"] for d in audit_rows),
            binding_10m=Counter(d["reason"] for d in audit_rows),
            rule4_local_accepted_strips=strips,
            lidar_classes=Counter(v["lidar_class"] for v in options_log),
            final_layouts=Counter(v["tier"] for v in options_log),
            new_sites=Counter(v["tier"] for v in selected if not v["known_site_variant"]),
            known_site_variants=Counter(v["tier"] for v in selected if v["known_site_variant"]),
            binding_lidar=Counter(
                k
                for v in options_log
                if v["lidar_class"] in ("confirmed_with_steep_review", "fails_on_lidar", "weakened")
                for k, g in v["gates"].items()
                if not g["pass"]
            ),
            pending_reasons=Counter(
                (d["lidar_source"] or {}).get("reason", "meter or read unavailable")
                for d in audit_rows
                if d.get("result", {}).get("tier") == "pending_lidar"
            ),
            new_pass_sites=sum(v["tier"] == "pass" and not v["known_site_variant"] for v in cards),
            cards=len(cards),
        )
        if state == "AK":
            report["AK-0"] = "not_validated"
        save(folder / "report.json", report)
        print(state, report["new_sites"], report["known_site_variants"], len(cards))
    save(OUT / "handoff_dd.json", dict(lane="DD-WEST", sites=attach_pass_checks(dd)))
    save(
        OUT / "plan.json",
        dict(
            lidar_bytes=int((WORK / "lidar/bytes").read_text()),
            limit_bytes=2**31,
            disk_guard_bytes=5 * 2**30,
            free_at_publish_bytes=guard(),
            pending_lidar=sorted(pending),
        ),
    )


def privacy_scan(values):
    """Compare normalized scalar values, including text inside compressed ledgers."""
    import gzip

    values = {v for v in values if v}

    def walk(a):
        if isinstance(a, dict):
            for k, v in a.items():
                walk(k)
                walk(v)
        elif isinstance(a, list):
            for item in a:
                walk(item)
        elif isinstance(a, str):
            norm = ob.normalize(a)
            if norm and norm in values:
                raise ValueError("private value in published output")

    for path in OUT.rglob("*"):
        if not path.is_file():
            continue
        data = path.read_bytes()
        if path.suffix == ".gz":
            data = gzip.decompress(data)
        if path.suffix in (".json", ".gz"):
            walk(json.loads(data))
        text = data.decode().casefold()
        for value in values:
            # Compare whole tokens. A four-letter sequence also occurs inside
            # an unrelated 14-character cadastral ID.
            if value in text and re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text):
                raise ValueError("private token in output")


def live_privacy():
    # Replay the same root and neighbour queries, keeping no value or identifier hash.
    def compare(job):
        k, c, roots, box = job
        if not read(OUT / "sources.json")[k]["allow_in_memory"]:
            return set()
        names = set()
        where = (
            "1=1"
            if box
            else KEYS.get(k, "PARCEL_ID")
            + " IN ("
            + ",".join("'" + x.replace("'", "''") + "'" for x in roots)
            + ")"
        )
        for _, _, token, _ in lot_rows(k, where, box):
            if token:
                names.update(token)
        return names

    queries = list(clusters()) + [
        (k, c, ids[i : i + 24], None) for k, c, ids in jobs() for i in range(0, len(ids), 24)
    ]
    with ThreadPoolExecutor(6) as pool:
        privacy_scan(set().union(*pool.map(compare, queries)))


def build():
    WORK.mkdir(exist_ok=True, parents=True)
    guard()
    metadata()
    capabilities()
    plan()
    locate()
    rings()
    land()
    dems()
    roadwork()
    scan()
    candidates = sorted((r for r in options() if r["tier"] != "near"), key=lidar_order)
    candidates.sort(key=lambda r: r["lots"] != ["RP57N03W030001A"])
    lidar(candidates)
    publish()
    live_privacy()


if __name__ == "__main__":
    build()
