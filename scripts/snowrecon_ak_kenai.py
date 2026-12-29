"""Kenai Peninsula Borough mask-first parcel screen, EPSG:3338."""

import os, sys, math, shutil, json, hashlib, time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import fiona, requests, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.features import rasterize, shapes, geometry_mask
from affine import Affine
from pyproj import Transformer
from scipy import ndimage
import numpy as np
import shapely as sh
from shapely.ops import transform
import snowrecon_us_gates as us
from threading import RLock
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import snowrecon_mtidwy_assemblies as asm
import snowrecon_idwy_assemblies3 as directed
import snowrecon_inholdings as west
from snowrecon_id_sweep import configured
from snowrecon_public_contact import public_contact
from rasterio.features import geometry_window
from types import SimpleNamespace
from snowrecon_terrain import diagnose, segment_return

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("KENAI_WORK", "/private/tmp/ak20kenai"))
OUT = ROOT / "data/snowrecon_ak_kenai"
SHARD = ROOT / "docs/snowrecon_us/alaska/kenai.json"
ROAD = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_02122_roads.zip"
DEM = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current/{k}/USGS_1_{k}.tif"
TO = Transformer.from_crs(4326, 3338, always_xy=True).transform
BACK = Transformer.from_crs(3338, 4326, always_xy=True).transform
MAX = 1536 * 1024**2


def save(p, data):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")


def load(p):
    return json.loads(p.read_bytes())


lock = RLock()


def guard(extra=0):
    with lock:
        return check_disk(extra)


def check_disk(extra=0):
    free = min(shutil.disk_usage(path).free for path in (ROOT, WORK))
    size = sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file())
    if free - extra < 5 * 2**30 or size + extra > MAX:
        raise RuntimeError("Disk guard")
    f = WORK / "disk.json"
    d = load(f) if f.exists() else dict(before=free, peak=0)
    if size > d["peak"] or not f.exists():
        save(f, dict(d, peak=size))
    return free


def download(url, path):
    guard()
    for i in range(3):
        try:
            with requests.get(url, stream=True, timeout=75) as response:
                response.raise_for_status()
                guard(int(response.headers.get("Content-Length", 0)))
                with path.open("wb") as fd:
                    for buf in response.iter_content(4 * 1024**2):
                        guard(len(buf))
                        fd.write(buf)
            guard()
            return us.file_digest(path)
        except requests.RequestException:
            path.unlink(missing_ok=True)
            if i == 2:
                raise
            time.sleep(2)


@lru_cache(None)
def roads():
    path = WORK / "roads.zip"
    if not path.exists():
        download(ROAD, path)
    with fiona.open("zip://" + str(path)) as ds:
        return sh.STRtree(
            [
                transform(TO, sh.geometry.shape(f.geometry))
                for f in ds
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400", "S1500", "S1640")
            ]
        )


def cells():
    tree = roads()
    x, y, X, Y = sh.total_bounds(tree.geometries)
    for i in range(math.floor((x - 1000) / 25000), math.ceil((X + 1000) / 25000)):
        for j in range(math.floor((y - 1000) / 25000), math.ceil((Y + 1000) / 25000)):
            box = sh.box(i * 25000, j * 25000, (i + 1) * 25000, (j + 1) * 25000)
            if len(tree.query(box, predicate="dwithin", distance=1000)):
                yield f"{i}_{j}", box


def grid(box):
    return Affine(25, 0, box.bounds[0] - 1000, 0, -25, box.bounds[3] + 1000)


def screen():
    WORK.mkdir(parents=True, exist_ok=True)
    guard()
    batches = defaultdict(list)
    tree = roads()
    for k, box in cells():
        b = box.buffer(1000).envelope
        lines = tree.geometries.take(tree.query(b.buffer(1000)))
        r = rasterize(lines, out_shape=(1080, 1080), transform=grid(box), all_touched=True)
        near = ndimage.distance_transform_edt(1 - r) <= 40
        if not (WORK / (k + ".npz")).exists():
            np.savez_compressed(WORK / (k + ".npz"), near=near, z=np.full(r.shape, np.nan, "f4"))
        x, y, X, Y = transform(BACK, b).bounds
        for i in range(math.floor(x), math.ceil(X)):
            for j in range(math.floor(y), math.ceil(Y)):
                if len(
                    tree.query(
                        transform(TO, sh.box(i, j, i + 1, j + 1)), predicate="dwithin", distance=1500
                    )
                ):
                    batches[f"n{j+1}w{-i}"].append((k, box))
    log = WORK / "coarse.json"
    tiles = load(log) if log.exists() else {}
    for key, batch in sorted(batches.items()):
        if key in tiles:
            continue
        path = WORK / "one.tif"
        print(key, len(batch), flush=True)
        try:
            sha = download(DEM.format(k=key), path)
            with rasterio.open(path) as src:
                for k, box in batch:
                    f = WORK / (k + ".npz")
                    with np.load(f) as a:
                        z, near = a["z"], a["near"]
                    reproject(
                        rasterio.band(src, 1),
                        z,
                        dst_crs=3338,
                        dst_transform=grid(box),
                        init_dest_nodata=False,
                        resampling=Resampling.bilinear,
                    )
                    z[~near] = np.nan
                    np.savez_compressed(f, near=near, z=z)
            tiles[key] = sha
            save(log, tiles)
        finally:
            path.unlink(missing_ok=True)
    table = []
    for k, box in cells():
        with np.load(WORK / (k + ".npz")) as a:
            z, near = a["z"], a["near"]
        valid = near & np.isfinite(z)
        hi = ndimage.maximum_filter(np.where(valid, z, -np.inf), 81)
        lo = ndimage.minimum_filter(np.where(valid, z, np.inf), 81)
        relief = hi - lo
        area = np.s_[40:-40, 40:-40]
        good = (valid & (relief >= 150))[area]
        band = (valid & (relief >= us.screening_relief_m()))[area]
        np.savez_compressed(WORK / ("mask-" + k + ".npz"), mask=band)
        table.append(
            dict(
                cell=k,
                bounds=box.bounds,
                near=int(near[area].sum()),
                covered=int(valid[area].sum()),
                relief150=int(good.sum()),
                screened=int(band.sum()),
            )
        )
        print(k, table[-1]["screened"], flush=True)
    save(
        OUT / "cells.json",
        dict(
            crs=3338,
            spacing_m=25000,
            resolution_m=25,
            local_window_pixels=81,
            road_m=1000,
            road=ROAD,
            road_sha256=us.file_digest(WORK / "roads.zip"),
            dem=DEM,
            tiles=tiles,
            cells=table,
        ),
    )


KPB = "https://services.arcgis.com/ba4DH9pIcqkXJVfl/arcgis/rest/services/Redacted_Parcels_view/FeatureServer/0"
SMA = "https://gis.blm.gov/akarcgis/rest/services/lands/BLM_AK_Administered_Lands_SMA/FeatureServer/0"
FIELDS = "PARCEL_ID,OWN_TYPE_1,USE_TYPE_1,ACREAGE"
BLM_FIELDS = "ADMIN_AGENCY_CODE"
REFERENCE = {
    "Private": 58439,
    "State": 2806,
    "Native": 2152,
    "Borough": 1181,
    "Municipal": 987,
    "Federal": 736,
    "Native Allotment": 256,
}


def request(url, **params):
    if url not in (KPB, SMA):
        raise ValueError("Layer")
    if "outFields" in params and params["outFields"] != (FIELDS if url == KPB else BLM_FIELDS):
        raise ValueError("Fields")
    for i in range(4):
        guard()
        try:
            r = requests.post(
                url + "/query", data=dict({"where": "1=1", "f": "json"}, **params), timeout=75
            )
            r.raise_for_status()
            d = r.json()
            if "error" in d:
                raise ValueError((d["error"]["code"], d["error"]["message"]))
            return d
        except (requests.RequestException, ValueError):
            if i == 3:
                raise
            time.sleep(2**i)


def sources():
    if not (OUT / "cells.json").exists():
        raise RuntimeError("Publish screen first")
    meta = requests.get(KPB, params={"f": "json"}, timeout=40).json()
    if not set(FIELDS.split(",")) <= {f["name"] for f in meta["fields"]}:
        raise ValueError("Schema")

    def count(label):
        return request(KPB, where=f"OWN_TYPE_1='{label}'", returnCountOnly="true")["count"]

    with ThreadPoolExecutor(4) as pool:
        counts = dict(zip(REFERENCE, pool.map(count, REFERENCE)))
    total = request(KPB, returnCountOnly="true")["count"]
    print(total, counts, flush=True)
    if total != sum(counts.values()) or counts != REFERENCE:
        raise ValueError("Class totals drift")
    save(
        OUT / "sources.json",
        dict(layer=KPB, outFields=FIELDS, all_rows=total, classes=counts, sma=SMA, sma_fields=BLM_FIELDS),
    )


def masked(k, box):
    a = np.load(WORK / ("mask-" + k + ".npz"))["mask"]
    # Merge 4 x 4 pixels to simplify the service filter. Clip locally to the true mask.
    ag = a.reshape(250, 4, 250, 4).any(axis=(1, 3)).astype("uint8")
    t = Affine(100, 0, box.bounds[0], 0, -100, box.bounds[3])
    return [sh.geometry.shape(g).buffer(0) for g, v in shapes(ag, mask=ag.astype(bool), transform=t) if v]


def esri(polys):
    rings = []
    for p in polys:
        for geom in sh.get_parts(p):
            if geom.geom_type != "Polygon":
                continue
            geom = sh.geometry.polygon.orient(geom, sign=-1)
            rings.extend([list(r.coords) for r in [geom.exterior, *geom.interiors]])
    return json.dumps(dict(rings=rings, spatialReference={"wkid": 3338}), separators=(",", ":"))


def ids_for(kbox):
    k, box = kbox
    p = WORK / ("ids-" + k + ".json")
    if p.exists():
        return load(p)
    polys = masked(k, box)
    if not polys:
        return []
    ids = set()
    for i in range(0, len(polys), 60):
        query = dict(
            geometryType="esriGeometryPolygon",
            inSR=3338,
            geometry=esri(polys[i : i + 60]),
            spatialRel="esriSpatialRelIntersects",
        )
        d = request(KPB, **query, returnIdsOnly="true")
        if d.get("exceededTransferLimit"):
            raise ValueError("Partial IDs")
        ids.update(d.get("objectIds") or [])
    save(p, sorted(ids))
    print(k, len(ids), flush=True)
    return sorted(ids)


def page(url, keys, p):
    fields = FIELDS if url == KPB else BLM_FIELDS
    if p.exists():
        features = load(p)
    else:
        d = request(
            url,
            objectIds=",".join(map(str, keys)),
            outFields=fields,
            returnGeometry="true",
            outSR=4326,
            f="geojson",
            geometryPrecision=8,
        )
        features = [dict(properties=x["properties"], geometry=x["geometry"]) for x in d["features"]]
        if len(features) != len(keys) or d.get("exceededTransferLimit"):
            raise ValueError("Count mismatch")
    if not all(set(f["properties"]) == set(fields.split(",")) for f in features):
        raise ValueError("Unexpected fields")
    if not p.exists():
        save(p, features)
    return features


def acquire():
    sources()
    with ThreadPoolExecutor(3) as pool:
        keys = sorted(set().union(*pool.map(ids_for, cells())))
        print("records", len(keys), flush=True)

        def batch(i):
            return len(page(KPB, keys[i : i + 200], WORK / f"parcels-{i}.json"))

        if sum(pool.map(batch, range(0, len(keys), 200))) != len(keys):
            raise ValueError("Pages")


def features(pattern):
    for p in sorted(WORK.glob(pattern)):
        for f in load(p):
            g = sh.geometry.shape(f["geometry"])
            yield f["properties"], sh.transform(g, lambda xy: np.column_stack(TO(*xy.T))).buffer(0)


def subset():
    polygons = []
    for k, b in cells():
        a = np.load(WORK / ("mask-" + k + ".npz"))["mask"]
        t = Affine(25, 0, b.bounds[0], 0, -25, b.bounds[3])
        polygons.extend(
            sh.geometry.shape(g).buffer(0) for g, v in shapes(a.astype("uint8"), mask=a, transform=t) if v
        )
    tree = sh.STRtree(polygons)
    counts = Counter()
    rows = []
    for prop, g in features("parcels-*.json"):
        if len(tree.query(g, predicate="intersects")):
            counts[prop["OWN_TYPE_1"]] += 1
            if prop["OWN_TYPE_1"] in ("Native", "Private"):
                rows.append([prop["PARCEL_ID"], prop["OWN_TYPE_1"], g.wkb_hex])
    print(counts, len(rows), Counter(x for x, c, g in rows).most_common(5))
    save(WORK / "subset.json", rows)
    save(OUT / "sources.json", dict(load(OUT / "sources.json"), masked=counts))


def sma():
    def get(kbox):
        k, box = kbox
        polys = masked(k, box)
        if not polys:
            return []
        bounds = sh.box(*sh.total_bounds(polys)).buffer(1200).bounds
        return (
            request(
                SMA,
                inSR=3338,
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                returnIdsOnly="true",
            ).get("objectIds")
            or []
        )

    with ThreadPoolExecutor(3) as pool:
        keys = sorted(set().union(*pool.map(get, cells())))
        print("sma", len(keys))

        def batch(i):
            return len(page(SMA, keys[i : i + 100], WORK / f"sma-{i}.json"))

        print(sum(pool.map(batch, range(0, len(keys), 100))))


IMAGE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"


@lru_cache(None)
def catalog():
    path = WORK / "catalog"
    if not path.exists():
        r = requests.get(
            IMAGE + "/query",
            params=dict(
                where="Category=1 AND title LIKE 'USGS Alaska 5 Meter%'",
                geometry="-154,59,-148,61.6",
                inSR=4326,
                geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects",
                outFields="Name,DEM_Type,Category,title,URL",
                outSR=3338,
                returnGeometry="true",
                f="json",
            ),
            timeout=90,
        )
        r.raise_for_status()
        save(path, r.json())
    d = load(path)
    if d.get("exceededTransferLimit") or d["spatialReference"]["latestWkid"] != 3338:
        raise ValueError("catalog")
    products = {}
    for item in d["features"]:
        a = item["attributes"]
        title = (a["Name"] + a["title"]).upper()
        if a["DEM_Type"] == 1 and "DSM" not in title and "IFSAR" in title:
            products[a["OBJECTID"]] = (sh.Polygon(item["geometry"]["rings"][0]).buffer(0), a["URL"])
    return products


def dtm(i, j):
    b = sh.box(i * 10000, j * 10000, (i + 1) * 10000, (j + 1) * 10000)
    ids = sorted(k for k, (poly, url) in catalog().items() if b.intersects(poly))
    if not ids:
        return dict(missing=True)
    params = dict(
        f="image",
        bbox=",".join(map(str, b.bounds)),
        bboxSR=3338,
        imageSR=3338,
        size="1000,1000",
        pixelType="F32",
        format="tiff",
        interpolation="RSP_BilinearInterpolation",
        mosaicRule=json.dumps(dict(mosaicMethod="esriMosaicLockRaster", lockRasterIds=ids)),
    )
    for attempt in range(4):
        guard(10000000)
        try:
            r = requests.get(IMAGE + "/exportImage", params=params, timeout=100)
            r.raise_for_status()
            with rasterio.io.MemoryFile(r.content) as mem, mem.open() as ds:
                if (
                    ds.crs.to_epsg() != 3338
                    or ds.shape != (1000, 1000)
                    or not ds.transform.almost_equals(Affine(10, 0, b.bounds[0], 0, -10, b.bounds[3]))
                ):
                    raise ValueError("alignment")
                z = ds.read(1, masked=True).filled(np.nan)
                z[(z < -50) | (z > 6500)] = np.nan
                np.savez_compressed(WORK / f"z{i}_{j}.npz", z=z)
            return dict(ids=ids, sha256=hashlib.sha256(r.content).hexdigest())
        except (requests.RequestException, rasterio.errors.RasterioIOError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


# ImageServer omits this IfSAR product where its mosaic prefers a different source.
GAP_TILE = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/OPR/Projects/"
    "AK_IFSAR-Kenai_2015/AK_Kenai-Ifsar-L3-c309_2014/TIFF/"
    "USGS_AK5M_AK_IFSAR-Kenai_2015_DTM_N5945W15100P.tif"
)


def fill_gap(rows):
    missing = {key for key, r in rows.items() if r.get("missing")}
    if not missing:
        return
    if not missing <= {"17_109", "17_110"}:
        raise ValueError("Unexpected gap")
    path = WORK / "gap.tif"
    try:
        sha = download(GAP_TILE, path)
        with rasterio.open(path) as src:
            for key in sorted(missing):
                i, j = map(int, key.split("_"))
                z = np.full((1000, 1000), np.nan, "f4")
                reproject(
                    rasterio.band(src, 1),
                    z,
                    dst_crs=3338,
                    dst_transform=Affine(10, 0, i * 10000, 0, -10, (j + 1) * 10000),
                    dst_nodata=np.nan,
                    resampling=Resampling.bilinear,
                )
                if not np.isfinite(z).any():
                    raise ValueError("Empty gap tile")
                np.savez_compressed(WORK / f"z{i}_{j}.npz", z=z)
                rows[key] = dict(source=GAP_TILE, sha256=sha)
    finally:
        path.unlink(missing_ok=True)


def fine():
    gs = sh.from_wkb([w for k, c, w in load(WORK / "subset.json")])
    blocks = set()
    for x, y, X, Y in sh.bounds(gs):
        blocks.update(
            (i, j)
            for i in range(int((x - 100) // 10000), math.ceil((X + 100) / 10000))
            for j in range(int((y - 100) // 10000), math.ceil((Y + 100) / 10000))
        )
    path = WORK / "fine.json"
    rows = load(path) if path.exists() else {}
    print("blocks", len(blocks), len(catalog()))
    for i, j in sorted(blocks):
        key = f"{i}_{j}"
        if key in rows:
            continue
        rows[key] = dtm(i, j)
        print(key, len(rows), guard(), flush=True)
        save(path, rows)
    fill_gap(rows)
    save(path, rows)
    save(
        OUT / "dtm.json",
        dict(
            server=IMAGE,
            crs=3338,
            step=10,
            block_m=10000,
            tiles={
                k: catalog()[k][1] for k in sorted({i for r in rows.values() for i in r.get("ids", [])})
            },
            blocks=rows,
        ),
    )


def classify(label, codes):
    if label == "Native Allotment" or "NTVALL" in codes:
        return "restricted"
    if label not in ("Private", "Native"):
        return "excluded"
    if "UND" in codes:
        return "unknown"
    if codes - {"PVT", "NTVPIC"}:
        return "public_conflict"
    return "native_corporation" if label == "Native" or "NTVPIC" in codes else "private"


def land():
    classes, areas = zip(*[(prop[BLM_FIELDS], g) for prop, g in features("sma-*.json")])
    tree = sh.STRtree(areas)
    rows = load(WORK / "subset.json")
    unique = Counter(k for k, c, w in rows)
    counts = Counter()
    keep = {}
    for k, c, w in rows:
        g = sh.from_wkb(w)
        if not k or unique[k] != 1 or g.geom_type != "Polygon":
            counts["ambiguous_or_multipart"] += 1
            continue
        codes = {
            classes[i]
            for i in tree.query(g, predicate="intersects")
            if sh.relate_pattern(g, areas[i], "T********")
        }
        label = classify(c, codes)
        counts[label] += 1
        if label in ("private", "native_corporation"):
            keep[k] = [label, w]
    print(counts)
    save(WORK / "land.json", keep)
    save(OUT / "sources.json", dict(load(OUT / "sources.json"), screened=counts, sma_rows=len(classes)))


def graph(polys):
    keys = list(polys)
    tree = sh.STRtree(list(polys.values()))
    net = {k: [] for k in keys}
    for i, j in tree.query(tree.geometries, predicate="touches").T:
        if i < j and asm.shared(tree.geometries[i], tree.geometries[j]) >= asm.EDGE:
            net[keys[i]].append(keys[j])
            net[keys[j]].append(keys[i])
    return net


def neighborhood(k, net):
    seen = {k}
    for _ in range(directed.CAP - 1):
        larger = seen.union(*(net[x] for x in seen))
        if seen == larger:
            break
        seen = larger
    return sorted(seen)


def raster():
    path = WORK / "terrain.tif"
    guard(350000000)
    blocks = load(WORK / "fine.json")
    ids = [tuple(map(int, key.split("_"))) for key in blocks]
    left, bottom = np.min(ids, axis=0)
    right, top = np.max(ids, axis=0) + 1
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        dtype="float32",
        nodata=np.nan,
        count=1,
        crs=3338,
        transform=Affine(10, 0, left * 10000, 0, -10, top * 10000),
        width=(right - left) * 1000,
        height=(top - bottom) * 1000,
        tiled=True,
        sparse_ok=True,
        compress="DEFLATE",
    ) as ds:
        for i, j in ids:
            p = WORK / f"z{i}_{j}.npz"
            if p.exists():
                with np.load(p) as data:
                    ds.write(
                        data["z"],
                        1,
                        window=rasterio.windows.Window((i - left) * 1000, (top - j - 1) * 1000, 1000, 1000),
                    )
    guard()
    return path


def spans(ds, polys):
    values = {}
    missing = Counter()
    for k, p in polys.items():
        w = geometry_window(ds, [p], pad_x=4, pad_y=4)
        z = ds.read(1, window=w)
        m = geometry_mask([p], z.shape, ds.window_transform(w), invert=True)
        if not m.any():
            missing["no_center"] += 1
        elif not np.isfinite(z[ndimage.binary_dilation(m, iterations=4)]).all():
            missing["dtm_gap"] += 1
        else:
            values[k] = (float(z[m].min()), float(z[m].max()))
    return values, missing


def groups(ds, polys, classes, stats):
    limits, missing = spans(ds, polys)
    stats.update(missing)
    valid = {k: polys[k] for k in limits}
    net = graph(valid)
    seen = set()

    def relief(group):
        return max(limits[k][1] for k in group) - min(limits[k][0] for k in group)

    def record(group, method):
        if group in seen:
            return
        seen.add(group)
        stats[method] += 1
        if not any(classes[k] == "private" for k in group):
            stats["native_only"] += 1
            return
        if relief(group) < us.screening_relief_m():
            stats["short_relief"] += 1
            return
        yield group, method

    seeds = []
    pairs = set()
    for k in sorted(valid):
        yield from record((k,), "single")
        if not net[k]:
            continue
        near = neighborhood(k, net)
        if relief(near) < us.screening_relief_m():
            stats["short_neighborhood"] += 1
            continue
        seeds.append(dict(id=k, parcels=[k]))
        pairs.update(tuple(sorted((k, i))) for i in net[k])
        local = {i: valid[i] for i in near}
        for g in asm.grow((k,), local, lambda _: True, lambda i: limits[i][1]):
            yield from record(g, "high_point")
    seeds.extend(dict(id="+".join(g), parcels=g) for g in sorted(pairs))
    print("high point", stats, "seeds", len(seeds), flush=True)
    extend = configured(directed.extensions, mt=SimpleNamespace(inverse=BACK))
    for _, g, _, _ in extend(ds, valid, dict(edges=net, skipped=[]), seeds, roads()):
        yield from record(g, "return_directed")


def inventory():
    land = load(WORK / "land.json")
    return {k: sh.from_wkb(w) for k, (c, w) in land.items()}, {k: c for k, (c, w) in land.items()}


def plan():
    polys, classes = inventory()
    stats = Counter()
    with rasterio.open(raster()) as ds:
        jobs = list(groups(ds, polys, classes, stats))
    print(stats, len(jobs))
    save(WORK / "jobs.json", dict(stats=stats, jobs=jobs))


def snow(path):
    data = load(path)
    method = data["method"]
    if (method["rule"], method["D_star"], method["radius_km"]) != ("R0", us.D_STAR, us.CFG["radius_km"]):
        raise ValueError("R0")
    region = data["regions"]["Southcentral"]
    if "Kenai Peninsula" not in region["counties"]:
        raise ValueError("Region")
    return dict(
        region="Southcentral",
        verdict=region["verdict"],
        reasons=region["reasons"],
        sha256=us.file_digest(path),
        stations=[
            {k: s[k] for k in ("id", "lat", "lon", "elev_m", "snow_days")}
            for s in data["stations"]
            if s["role"] == "SNTL" and s["eligible"]
        ],
    )


def decide(metrics, verdict):
    result = us.evaluate(metrics)
    if verdict != "validated" and result["tier"] != "fail":
        result.update(tier="unverified", binding_gate="ak_validation")
    return result


def evaluate(ds, p, snapshot):
    lon, lat = BACK(p.centroid.x, p.centroid.y)
    sample = [
        s
        for s in snapshot["stations"]
        if us.sl.distance((lat, lon), (s["lat"], s["lon"])) <= us.CFG["radius_km"]
    ]
    fit = us.fitted(sample)
    fit["stations"] = [s["id"] for s in sample]
    w = geometry_window(ds, [p], pad_x=4, pad_y=4)
    z = ds.read(1, window=w)
    grid = ds.window_transform(w)
    mask = geometry_mask([p], z.shape, grid, invert=True)
    low = np.unravel_index(np.where(mask, z, np.inf).argmin(), z.shape)
    high = np.unravel_index(np.where(mask, z, -np.inf).argmax(), z.shape)
    drop = float(z[high]) - float(z[low])
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    m = us.above_floor((z, mask, slope, 100), fit)
    model = us.capacity(m["ski_ac_above_floor"], m["vert_above_floor_m"])
    terrain, _ = diagnose(z, mask, 10, "IfSAR")
    cat = west.route(z, mask, low, high, 10, 25)
    road = p.distance(roads().geometries[roads().nearest(p)])
    ret = segment_return(z, mask, 10, local=p, dst=grid)
    metrics = dict(
        **m,
        drop=drop,
        models=model,
        road_m=road,
        steep_sustained=terrain["steep_sustained"],
        return_15_25_m=ret,
        transport=cat["feasible"],
    )
    result = decide(metrics, snapshot["verdict"])
    return dict(
        lat=lat,
        lon=lon,
        m2=p.area,
        low=float(z[low]),
        high=float(z[high]),
        drop=drop,
        cat=cat,
        road_m=road,
        return_15_25_m=ret,
        steep_sustained=terrain["steep_sustained"],
        steep_max_run_m=terrain["steep_max_run_m"],
        floor_m=fit["floor_m"],
        se_m=fit["se_m"],
        floor_stations=fit["n"],
        vert_above_snowline_m=m["vert_above_floor_m"],
        ski_ac_above_floor=m["ski_ac_above_floor"],
        capacity_days=model[us.CFG["active"]]["days_without_refill"],
        gates={k: g["pass"] for k, g in result["gates"].items()},
        calibration=dict(**fit, **m, models=model, **result),
        passed=result["tier"] == "pass",
        tier=result["tier"],
        binding_gate=result["binding_gate"],
    )


def candidate(ds, group, mode, polys, classes, forest, snapshot):
    if not any(classes[k] == "private" for k in group) or not asm.connected(
        group, asm.connections(group, polys)
    ):
        raise ValueError("Invalid group")
    p = sh.union_all([polys[k] for k in group])
    if p.geom_type != "Polygon":
        raise ValueError("Disconnected")
    contact = public_contact(p, forest)
    row = evaluate(ds, p, snapshot)
    row.update(
        area="Kenai Peninsula Borough, AK",
        parcel=" + ".join(group),
        mode=mode,
        snowrecon_id="AK-KPB-" + asm.digest(group)[:16].upper(),
        deck="west-us",
        winter_status="unknown",
        ownership=(
            "native_corporation" if any(classes[k] == "native_corporation" for k in group) else "private"
        ),
        ak_region=snapshot["region"],
        ak_validation=snapshot["verdict"],
        usfs_shared_m=contact,
        usfs_adjacent=contact > 0,
    )
    return row


def card(row, polys, tree):
    parts = [polys[k] for k in asm.members(row)]
    p = sh.union_all(parts)
    clip = p.envelope.buffer(450)
    lines = []
    for i in sorted(tree.query(clip, predicate="intersects")):
        g = tree.geometries[i]
        if any(g.equals(q) for q in parts):
            continue
        for l in sh.get_parts(g.boundary.intersection(clip)):
            if l.geom_type == "LineString":
                lines.append(list(transform(BACK, l).coords))
    return dict(
        row,
        geometry=sh.geometry.mapping(transform(BACK, p)),
        parcels=[sh.geometry.mapping(transform(BACK, q)) for q in parts],
        neighbors=dict(type="MultiLineString", coordinates=lines),
    )


def chugach():
    path = WORK / "forest.json"
    if not path.exists():
        ids = request(
            SMA,
            where="ADMIN_AGENCY_CODE='USFS' AND ADMIN_UNIT_NAME LIKE '%Chugach%'",
            inSR=4326,
            geometry="-154,59,-148,61.6",
            geometryType="esriGeometryEnvelope",
            returnIdsOnly="true",
        )
        if ids.get("exceededTransferLimit") or not ids["objectIds"]:
            raise ValueError("Chugach units")
        save(path, sorted(ids["objectIds"]))
    keys = load(path)
    for i in range(0, len(keys), 100):
        page(SMA, keys[i : i + 100], WORK / f"forest-{i}.json")
    return sh.STRtree([g for c, g in features("forest-*.json") if c[BLM_FIELDS] == "USFS"])


@lru_cache(None)
def resources():
    return (*inventory(), chugach())


def batch(args):
    key, i, part, snapshot = args
    f = WORK / f"results-{key}-{i}.json"
    if not f.exists():
        polys, classes, forest = resources()
        with rasterio.open(WORK / "terrain.tif") as ds:
            rows = [candidate(ds, g, m, polys, classes, forest, snapshot) for g, m in part]
        save(f, rows)
    return f


def run(snapshot):
    jobs = load(WORK / "jobs.json")["jobs"]
    key = asm.digest([snapshot, us.CFG, jobs, load(OUT / "dtm.json"), us.file_digest(Path(__file__))])[:16]
    with ProcessPoolExecutor(3) as pool:
        tasks = ((key, i, jobs[i : i + 25], snapshot) for i in range(0, len(jobs), 25))
        for n, path in enumerate(pool.map(batch, tasks)):
            guard()
            if n % 4 == 0:
                print(n * 25, len(jobs), flush=True)
            yield from load(path)


def publish(snapshot):
    save(OUT / "r0.json", snapshot)
    rows = list(run(snapshot))
    valid = [r for r in rows if r["tier"] in ("pass", "discretion", "unverified")]
    valid.sort(key=lambda r: (us.tier_order(r), -r["return_15_25_m"], r["parcel"]))
    stats = load(WORK / "jobs.json")["stats"]
    sites = asm.sites(rows)
    counts = dict(
        passes=sum(r["passed"] for r in rows), distinct_pass_sites=len(sites), published=len(valid)
    )
    report = dict(
        **counts,
        sites=sites,
        screen=stats,
        routed=len(rows),
        routed_by_mode=Counter(r["mode"] for r in rows),
        max_nonsteep_return_m=max((r["return_15_25_m"] for r in rows if r["gates"]["steep"]), default=None),
        tiers={
            t: sum(r["tier"] == t for r in rows)
            for t in ("pass", "discretion", "unverified", "near", "fail")
        },
        binding=Counter(r["binding_gate"] for r in rows if not r["passed"]),
        failed_gates=Counter(k for r in rows for k, v in r["gates"].items() if v is False),
        ak_validation=snapshot["verdict"],
        ak_region=snapshot["region"],
        ak_reasons=snapshot["reasons"],
        chugach_contacts=sum(r["usfs_adjacent"] for r in rows),
        max_return_m=max((r["return_15_25_m"] for r in rows), default=None),
        thresholds_sha256=us.file_digest(ROOT / "scripts/snowrecon_us_gates.json"),
    )
    print(report, flush=True)
    save(
        OUT / "evidence.json",
        [
            {
                k: r[k]
                for k in (
                    "parcel",
                    "mode",
                    "ownership",
                    "drop",
                    "return_15_25_m",
                    "road_m",
                    "usfs_shared_m",
                    "floor_m",
                    "vert_above_snowline_m",
                    "capacity_days",
                    "ski_ac_above_floor",
                    "steep_sustained",
                    "floor_stations",
                    "tier",
                    "binding_gate",
                    "gates",
                )
            }
            for r in rows
        ],
    )
    polys, _ = inventory()
    tree = sh.STRtree([g for _, g in features("parcels-*.json")])
    cards = [card(r, polys, tree) for r in valid]
    save(
        SHARD,
        dict(
            **counts,
            rows=cards,
            notice=f"Kenai Peninsula · {len(cards)} cards from {len(rows)} route tests · Southcentral R0 "
            + snapshot["verdict"].replace("_", " "),
        ),
    )
    after = guard()
    report["disk_bytes"] = dict(load(WORK / "disk.json"), after=after)
    save(OUT / "report.json", report)


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    guard()
    stage = sys.argv[1]
    if stage == "mask":
        screen()
    elif stage == "acquire":
        acquire()
        subset()
        sma()
        land()
        fine()
        chugach()
    elif stage == "plan":
        plan()
    elif stage == "publish":
        publish(snow(Path(sys.argv[2])) if len(sys.argv) > 2 else load(OUT / "r0.json"))
    else:
        raise ValueError(stage)
