"""Alaska parcel blocks. Comparison values live only during discovery."""

import fcntl
import io
import itertools
import json
import math
import shutil
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import fiona
import numpy as np
import rasterio as rio
import requests
import shapely as sh
import snowrecon_ak5_land as land
import snowrecon_ak_kenai as kenai
import snowrecon_ak_lidar as lidar
import snowrecon_ak_terrain_first as first
import snowrecon_owner_blocks as ob
import snowrecon_r2_route_detail as route
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds
from shapely.ops import transform
from snowrecon_ak_matsu_land import LIVE, MSB, SMA, ak, geometry

ROOT = ak.ROOT
DOC = ak.OUT
OUT = ROOT / "data/snowrecon_ak_blocks"
W = Path("/tmp/akC18")
LIMIT = 2**31
URL = "https://services5.arcgis.com/pDiwEHErgACQrcA3/arcgis/rest/services/Parcels2/FeatureServer/0"
CONFIG = {
    "anchorage": (land.MOA, "Parcel_ID", None, "Owner_Name", "02020"),
    "valdez": (URL, "PIDN", "Owner_Type", "OWNER1", "02063"),
    "matsu": (MSB, "P_ID", "GENOWN", None, "02170"),
    "kenai": (kenai.KPB, "PARCEL_ID", "OWN_TYPE_1", None, "02122"),
    "fairbanks": (land.FNSB, "PAN", "Tax_Status", "Owner1", "02090"),
}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")


def read(p):
    return json.loads(p.read_bytes())


def meter():
    return int((W / "meter").read_text() or 0) if (W / "meter").exists() else 0


def charge(n):
    with (W / "meter.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        total = meter() + n
        if total > LIMIT:
            raise RuntimeError("meter")
        (W / "meter").write_text(str(total))


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


def request(url, params=None, headers=None):
    guard()
    for i in range(5):
        try:
            with requests.get(
                url,
                params=dict(params, retry=i)
                if i and url.endswith("/exportImage")
                else params,
                headers=headers,
                timeout=35,
                stream=True,
            ) as r:
                if headers and r.status_code != 206:
                    raise ValueError("range unsupported")
                r.raise_for_status()
                data = bytearray()
                for part in r.iter_content(65536):
                    charge(len(part))
                    data.extend(part)
                r._content = bytes(data)
                return r
        except requests.RequestException:
            time.sleep(1 + i)
    raise ValueError("service unavailable " + url)


def sources():
    result = {}
    for b, (url, pid, kind, name, _) in CONFIG.items():
        d = request(url, {"f": "json"}).json()
        fields = {x["name"]: x["type"] for x in d["fields"]}
        cols = [x for x in (pid, kind, name) if x]
        result[b] = {
            "url": url,
            "fields": {k: fields[k] for k in cols},
            "basis": "same_owner" if name else "contiguity",
            "edit_ms": d.get("editingInfo", {}).get("lastEditDate"),
        }
        if b == "matsu":
            try:
                meta = requests.get(LIVE, params={"f": "json"}, timeout=15).json()
                result[b].update(
                    primary=LIVE,
                    primary_comparison_fields=[
                        f["name"]
                        for f in meta["fields"]
                        if "owner" in f["name"].lower()
                    ],
                    reason="OptOut mirror used for parcel consistency with #268.",
                )
            except (ValueError, KeyError, requests.RequestException):
                result[b].update(
                    primary=LIVE,
                    reason="Cadastral_Parcels timeout. Public OptOut mirror, comparison disabled.",
                )
    result["sma"] = SMA
    save(OUT / "sources.json", result)


def query(url, fields, where="1=1", box=None):
    params = {
        "f": "json",
        "outSR": 3338,
        "where": where,
        "outFields": ",".join(fields),
        "returnGeometry": "true",
    }
    if box:
        params.update(
            inSR=3338,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, box)),
            spatialRel="esriSpatialRelIntersects",
        )
    offset = 0
    while True:
        d = request(url + "/query", dict(params, resultOffset=offset)).json()
        if "features" not in d:
            raise ValueError(("query", url, d.get("error", {}).get("code")))
        for f in d["features"]:
            a = f["attributes"]
            if f.get("geometry"):
                yield a, geometry(f["geometry"])
        if not d.get("exceededTransferLimit"):
            return
        if not d["features"]:
            raise ValueError("pagination")
        offset += len(d["features"])


def seeds(b):
    if b == "anchorage":
        rows = read(DOC / "anchorage.json")["rows"]
        leads = read(DOC / b / "report.json")["site_leaders"]
        return {
            r["snowrecon_id"]: r["parcel"].split(" + ")
            for r in rows
            if r["snowrecon_id"] in leads
            or r["terrain_ready"]
            and len(r["parcels"]) == 1
        }
    if b == "matsu":
        rows = read(DOC / "matsu.json")["rejected"]
    elif b == "fairbanks":
        rows = read(DOC / b / "report.json")["measurements"]
    else:
        rows = read(ROOT / "data/snowrecon_ak_kenai/evidence.json")
    return {
        str(i): r["parcel"].split(" + ")
        for i, r in enumerate(rows)
        if b == "matsu" or r["return_15_25_m"] >= 100
    }


def roads(b):
    ak.WORK = W / b
    ak.WORK.mkdir(exist_ok=True)
    ak.ROADS = ak.TIGER + "ROADS/tl_2025_" + CONFIG[b][-1] + "_roads.zip"
    ak.roads.cache_clear()
    return ak.roads()


def setup():
    W.mkdir(exist_ok=True)
    ak.request = request
    ak.WORK = W


def dtm(box, step):
    ak.WORK = W
    ak.STEP = step
    ak.tiles = first.dtms
    if not (W / "tiles").exists():
        params = {
            "where": "Category=1 AND (title LIKE 'USGS Alaska 5 Meter%' OR upper(title) LIKE '%IFSAR%DTM%')",
            "geometry": "-153.9,58.5,-145,66",
            "inSR": 4326,
            "geometryType": "esriGeometryEnvelope",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "Name,DEM_Type,Category,title,URL",
            "outSR": 3338,
            "returnGeometry": "true",
            "f": "json",
        }
        save(W / "tiles", request(ak.DEM + "/query", params).json())
    key = W / (ak.sha(box.wkb) + str(step) + ".npz")
    if not key.exists():
        z, ids, _ = ak.heights(box)
        np.savez_compressed(key, z=z, ids=ids)
    with np.load(key) as src:
        return src["z"], src["ids"].tolist()


def valdez():
    path = W / "places.zip"
    if not path.exists():
        path.write_bytes(request(ak.TIGER + "PLACE/tl_2025_02_place.zip").content)
    with fiona.open("zip://" + str(path)) as src:
        city = next(
            transform(ak.forward, sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["NAME"] == "Valdez"
        )
    tree = roads("valdez")
    near = city.intersection(
        sh.union_all(tree.geometries[tree.query(city.buffer(1000))]).buffer(1000)
    )
    x, y, X, Y = near.bounds
    cells = []
    for i in range(int(x // 5000), int(X // 5000) + 1):
        for j in range(int(y // 5000), int(Y // 5000) + 1):
            p = sh.box(i * 5000, j * 5000, i * 5000 + 5000, j * 5000 + 5000)
            if not p.intersects(near):
                continue
            print("cell", i, j, flush=True)
            z, ids = dtm(p, 10)
            m = geometry_mask(
                [near],
                z.shape,
                from_origin(i * 5000, j * 5000 + 5000, 10, 10),
                invert=True,
            )
            for a, c in itertools.product(range(5), repeat=2):
                sl = np.s_[c * 100 : c * 100 + 100, a * 100 : a * 100 + 100]
                h = z[sl][m[sl] & np.isfinite(z[sl])]
                if h.size:
                    cells.append(
                        [5 * i + a, 5 * j + 4 - c, float(h.min()), float(h.max()), ids]
                    )
    save(
        OUT / "valdez/cells.json",
        {"crs": 3338, "step_m": 10, "road_m": 1000, "cells": cells},
    )
    print(
        "Valdez cells",
        len(cells),
        sum(h - l >= 150 for x, y, l, h, _ in cells),
        flush=True,
    )


def valdez_seeds():
    cells = read(OUT / "valdez/cells.json")["cells"]
    boxes = [
        sh.box(x * 1000, y * 1000, (x + 1) * 1000, (y + 1) * 1000)
        for x, y, l, h, _ in cells
        if h - l >= 150
    ]
    if not boxes:
        return {}
    target = sh.union_all(boxes)
    return {
        str(a["PIDN"]): [str(a["PIDN"])]
        for a, p in query(
            URL, ["PIDN", "Owner_Type"], "Owner_Type='PRIVATE'", target.bounds
        )
        if p.intersects(target) and a["PIDN"]
    }


def ownership(b, label, p, areas):
    label = (label or "").strip().upper()
    if label in ("NATIVE ALLOTMENT", "ALLOTMENT"):
        return "allotment", None, None
    if b != "anchorage":
        if label in ("", "NO DATA", "UND", "UNKNOWN", "NA"):
            return "unknown", None, None
        if label not in ("TAXABLE", "PRIVATE", "NATIVE", "NATIVE CORP"):
            return "public", None, None
    kinds = defaultdict(list)
    for code, poly in areas:
        if p.intersects(poly) and (part := p.intersection(poly)).area > 0:
            kinds[code].append(part)
    if "NTVALL" in kinds:
        return "allotment", None, None
    if set(kinds) & {"UND", "", None}:
        return "unknown", None, None
    native = "NTVPIC" in kinds or label in ("NATIVE CORP", "NATIVE")
    if b in ("anchorage", "fairbanks") and not set(kinds) & {"PVT", "NTVPIC"}:
        return "no_private_evidence", None, None
    cut = sh.union_all(
        [g for k, v in kinds.items() if k not in ("PVT", "NTVPIC") for g in v]
    )
    if b in ("anchorage", "fairbanks"):
        covered = sh.union_all([g for v in kinds.values() for g in v])
        if p.difference(covered).area > 0.01:
            return "coverage_gap", None, None
    overlap = ob.overlap(p, cut)
    if overlap:
        overlap["bounds_3338"] = overlap.pop("bounds_utm12")
        if overlap["status"] != "strip" or native or overlap["fraction"] >= 1 - 1e-9:
            return "boundary_review", None, overlap
        p = p.difference(cut)
    return (
        (
            "native_corporation"
            if native
            else "private_proxy"
            if b == "fairbanks"
            else "private"
        ),
        p,
        overlap,
    )


def discover(b):
    url, pid, kind, name, _ = CONFIG[b]
    src = valdez_seeds() if b == "valdez" else seeds(b)
    roots = set(itertools.chain.from_iterable(src.values()))
    lots = {}
    names = {}
    labels = {}
    audit = {}
    clipped = {}
    cols = [v for v in [pid, kind, name] if v]

    def add(features):
        for a, p in features:
            k = str(a[pid] or "").strip()
            if not k or not p.area or b == "valdez" and not k.isdigit():
                continue
            lots[k] = p if p.is_valid else p.buffer(0)
            names[k] = ob.normalize(a.get(name))
            labels[k] = a.get(kind)

    if b == "valdez" and not roots:
        save(
            W / b / "lots.json",
            {"seeds": {}, "missing": [], "lots": {}, "blocks": [], "geometry": {}},
        )
        save(W / "valdez/invalid.json", 0)
        return
    if b == "valdez":
        add(query(url, cols))
        save(W / "valdez/invalid.json", sum(not k.isdigit() for k in roots))
        roots = {k for k in roots if k.isdigit()}
        src = {k: v for k, v in src.items() if k.isdigit()}
    for i in range(0, len(roots) if b != "valdez" else 0, 50):
        ids = sorted(roots)[i : i + 50]
        assert all(k.replace("-", "").isalnum() for k in ids)
        add(
            query(
                url,
                cols,
                pid
                + " IN ("
                + ",".join(
                    k if b in ("fairbanks", "matsu") else "'" + k + "'" for k in ids
                )
                + ")",
            )
        )
    missing = roots - lots.keys()
    print(b, "roots", len(roots), "missing", len(missing), flush=True)
    frontier = roots - missing
    done = set()
    depth = 0
    while frontier:
        extent = sh.union_all([lots[k].envelope.buffer(50) for k in frontier])
        for zone in sh.get_parts(extent):
            box = zone.bounds
            if b != "valdez":
                add(query(url, cols, box=box))
        graph = ob.edges(lots)
        check = frontier | set().union(*(graph[k] for k in frontier))
        new = check - audit.keys()
        zones = sh.union_all([lots[k].envelope.buffer(20) for k in new])
        for zone in [zones.envelope] if b == "valdez" and new else sh.get_parts(zones):
            areas = [
                (a["ADMIN_AGENCY_CODE"], p)
                for a, p in query(SMA, ["ADMIN_AGENCY_CODE"], box=zone.bounds)
            ]
            for k in sorted(new):
                if k in audit or not zone.covers(lots[k]):
                    continue
                status, p, cut = ownership(b, labels[k], lots[k], areas)
                audit[k] = {"status": status, "area_m2": lots[k].area, "overlap": cut}
                if p is not None:
                    clipped[k] = p
        done.update(frontier)
        frontier = {
            n
            for k in frontier
            if k in clipped
            for n in graph[k]
            if n in clipped
            and n not in done
            and (not name and depth < 3 or name and names[k] and names[k] == names[n])
        }
        depth += 1
        print(b, depth, len(audit), len(frontier), meter(), flush=True)
    clipped = {k: sh.set_precision(p.buffer(0), 0.000001) for k, p in clipped.items()}
    graph = ob.edges(clipped)
    blocks = set()
    for k in sorted(roots & graph.keys()):
        blocks.add(
            tuple(
                sorted(
                    ob.component(
                        k, graph, names if name else dict.fromkeys(graph, True)
                    )
                )
            )
        )
    out = {
        "seeds": src,
        "missing": sorted(missing),
        "lots": audit,
        "blocks": [
            {
                "id": i + 1,
                "parcels": x,
                "same_owner": bool(name and names[x[0]] and len(x) > 1),
            }
            for i, x in enumerate(sorted(blocks))
        ],
        "geometry": {k: p.wkb_hex for k, p in clipped.items()},
    }
    save(W / b / "lots.json", out)


class Ranges(io.RawIOBase):
    def __init__(self, k):
        self.key = k
        self.url = lidar.URL + k + ".tif"
        self.size = int(requests.head(self.url, timeout=25).headers["Content-Length"])
        self.pos = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, n, whence=0):
        self.pos = [0, self.pos, self.size][whence] + n
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if n < 0 or n >= self.size:
            raise ValueError("unbounded read")
        end = min(self.size, self.pos + n)
        chunks = []
        size = 262144
        while self.pos < end:
            i = self.pos // size
            a = i * size
            b = min(self.size, a + size)
            f = W / f"{self.key}.{i}.chunk"
            if not f.exists():
                r = request(self.url, headers={"Range": f"bytes={a}-{b - 1}"})
                if (
                    r.headers["Content-Range"] != f"bytes {a}-{b - 1}/{self.size}"
                    or len(r.content) != b - a
                ):
                    raise ValueError("bad range")
                f.write_bytes(r.content)
            chunks.append(f.read_bytes()[self.pos - a : min(end, b) - a])
            self.pos = min(end, b)
        return b"".join(chunks)


@lru_cache(None)
def laser(k):
    def opener(path, mode="rb"):
        if not str(path).endswith(k + ".tif"):
            raise FileNotFoundError(path)
        return Ranges(k)

    ds = rio.open(k + ".tif", opener=opener)
    if ds.units[0] != "US survey foot" or abs(ds.res[0] - 3) > 0.01:
        raise ValueError("not 3 ft DTM")
    return ds


def lidar_grid(box):
    x, y, X, Y = box.bounds
    t = from_origin(x, Y, 3, 3)
    z = np.full((int((Y - y) / 3), int((X - x) / 3)), np.nan, "float32")
    keys = []
    for k, g in read(W / "lidar").items():
        if not box.intersects(sh.from_wkb(g)):
            continue
        ds = laser(k)
        w = (
            ds.window(*transform_bounds(3338, ds.crs, *box.buffer(6).bounds))
            .round_offsets()
            .round_lengths()
        )
        a = ds.read(1, window=w, masked=True, boundless=True).filled(np.nan)
        reproject(
            a * (1200 / 3937),
            z,
            src_transform=ds.window_transform(w),
            src_crs=ds.crs,
            src_nodata=np.nan,
            dst_transform=t,
            dst_crs="EPSG:3338",
            dst_nodata=np.nan,
            resampling=rio.enums.Resampling.average,
            init_dest_nodata=False,
        )
        keys.append(k)
    return z, t, keys


def data(b):
    d = read(W / b / "lots.json")
    g = {k: sh.from_wkb(p).buffer(0) for k, p in d["geometry"].items()}
    roots = set(itertools.chain.from_iterable(d["seeds"].values())) & g.keys()
    return d, g, roots


def tiles(p):
    x, y, X, Y = p.buffer(25).bounds
    return [
        (i, j)
        for i in range(int(x // 5000), int(X // 5000) + 1)
        for j in range(int(y // 5000), int(Y // 5000) + 1)
    ]


def tilebox(i, j):
    return sh.box(5000 * i, 5000 * j, 5000 * (i + 1), 5000 * (j + 1))


def rounded(p, s):
    x, y, X, Y = p.buffer(20).bounds
    return sh.box(
        math.floor(x / s) * s,
        math.floor(y / s) * s,
        math.ceil(X / s) * s,
        math.ceil(Y / s) * s,
    )


@lru_cache(16)
def cached(i, j):
    return dtm(tilebox(i, j), 5)


DGGS = "https://geoportal.dggs.dnr.alaska.gov/arcgis/rest/services/elevation/"
SERVICES = {
    "fairbanks": [
        "fairbanks_ql1_2017_dtm",
        "fairbanks_ql2_2017_dtm",
        "infrastructure_corridor_2011_dtm",
    ],
    "kenai": ["homer_2019_dtm"],
    "matsu": ["infrastructure_corridor_2011_dtm"],
    "valdez": ["infrastructure_corridor_2011_dtm"],
}


@lru_cache(None)
def metadata(key):
    from pyproj import Transformer

    path = W / (key + ".meta")
    if not path.exists():
        save(path, request(DGGS + key + "/ImageServer", {"f": "json"}).json())
    d = read(path)
    if (
        d["name"] != "elevation/" + key
        or not key.endswith("_dtm")
        or d["pixelType"] != "F32"
    ):
        raise ValueError("DTM required")
    e = d["extent"]
    wk = e["spatialReference"]["latestWkid"]
    return transform(
        Transformer.from_crs(
            "ESRI:102447" if wk == 102447 else wk, 3338, always_xy=True
        ).transform,
        sh.box(*[e[k] for k in ["xmin", "ymin", "xmax", "ymax"]]),
    )


def spans(p):
    x, y, X, Y = rounded(p, 3).bounds
    return [
        (i, j)
        for i in range(int(x // 3000), int(X // 3000) + 1)
        for j in range(int(y // 3000), int(Y // 3000) + 1)
    ]


@lru_cache(18)
def dggs_tile(key, i, j):
    path = W / f"{key}-{i}-{j}.npy"
    if not path.exists():
        x, y = i * 3000, j * 3000
        tile = sh.box(x, y, x + 3000, y + 3000)
        if not metadata(key).intersects(tile):
            return None
        u = DGGS + key + "/ImageServer/exportImage"
        res = request(
            u,
            {
                "bbox": ",".join(map(str, tile.bounds)),
                "bboxSR": 3338,
                "imageSR": 3338,
                "size": "1000,1000",
                "format": "tiff",
                "pixelType": "F32",
                "interpolation": "RSP_BilinearInterpolation",
                "f": "image",
            },
        )
        with rio.MemoryFile(res.content) as m, m.open() as ds:
            if (
                ds.crs.to_epsg() != 3338
                or ds.shape != (1000, 1000)
                or not ds.transform.almost_equals(from_origin(x, y + 3000, 3, 3))
            ):
                raise ValueError("alignment")
            z = ds.read(1, masked=True).filled(np.nan)
            z[(z == 0) | (z < -50) | (z > 10000)] = np.nan
            if key.startswith("fairbanks"):
                z *= 1200 / 3937
            np.save(path, z)
    return np.load(path, mmap_mode="r")


def local_lidar(p, b, reference, t):
    x, y, X, Y = rounded(p, 3).bounds
    z = np.full((int(Y - y) // 3, int(X - x) // 3), np.nan, "float32")
    dst = from_origin(x, Y, 3, 3)
    m = geometry_mask([p], z.shape, dst, invert=True)
    ids = []
    for key in SERVICES[b]:
        if not metadata(key).intersects(p):
            continue
        for i, j in spans(p):
            tile = dggs_tile(key, i, j)
            if tile is None:
                continue
            u, v = 3000 * i, 3000 * j
            a, c, A, C = map(
                int, (max(x, u), max(y, v), min(X, u + 3000), min(Y, v + 3000))
            )
            if a >= A or c >= C:
                continue
            out = z[
                int(Y - C) // 3 : int(Y - c) // 3, int(a - x) // 3 : int(A - x) // 3
            ]
            src = tile[
                (v + 3000 - C) // 3 : (v + 3000 - c) // 3, (a - u) // 3 : (A - u) // 3
            ]
            take = ~np.isfinite(out) & np.isfinite(src)
            if take.any():
                out[take] = src[take]
                ids.append(f"{key}:{i}:{j}")
        if m.any() and np.isfinite(z[m]).all():
            # Reject vertical unit or alignment discrepancies against independent terrain.
            from scipy.ndimage import binary_dilation

            if not np.isfinite(z[binary_dilation(m)]).all():
                continue
            h = np.full_like(z, np.nan)
            reproject(
                reference,
                h,
                src_transform=t,
                src_crs="EPSG:3338",
                dst_transform=dst,
                dst_crs="EPSG:3338",
                src_nodata=np.nan,
                dst_nodata=np.nan,
            )
            if np.nanmedian(np.abs(h[m] - z[m])) < 15:
                return z, dst, ids, "lidar"
    return None


def surface(p, b):
    if b == "anchorage":
        try:
            z, t, ids = lidar_grid(rounded(p, 3))
            m = geometry_mask([p], z.shape, t, invert=True)
            if ids and m.any() and np.isfinite(z[m]).all():
                return z, t, ids, "lidar"
        except (OSError, ValueError, requests.RequestException):
            pass
    x, y, X, Y = rounded(p, 5).bounds
    z = np.full((int((Y - y) / 5), int((X - x) / 5)), np.nan, "float32")
    for_ids = set()
    for i, j in tiles(p):
        u, v = i * 5000, j * 5000
        a, c, A, C = map(
            int, (max(x, u), max(y, v), min(X, u + 5000), min(Y, v + 5000))
        )
        if a >= A or c >= C:
            continue
        part, ids = cached(i, j)
        for_ids.update(ids)
        z[int(Y - C) // 5 : int(Y - c) // 5, int(a - x) // 5 : int(A - x) // 5] = part[
            (v + 5000 - C) // 5 : (v + 5000 - c) // 5, (a - u) // 5 : (A - u) // 5
        ]
    if b in SERVICES:
        try:
            grid = local_lidar(p, b, z, from_origin(x, Y, 5, 5))
            if grid:
                return grid
        except (OSError, ValueError, requests.RequestException):
            pass
    return z, from_origin(x, Y, 5, 5), sorted(for_ids), "ifsar5"


def classify(r):
    cfg = route.us.CFG
    gates = {
        "relief": route.us.gate(r["drop"], cfg["minimum_vertical_m"]),
        "return": route.us.gate(r["return_m"], cfg["minimum_return_m"]),
        "road": route.us.gate(r["road_m"], cfg["road_limit_m"], True),
        "capacity": route.us.gate(r["dry_days"], cfg["capacity_target_days"]),
    }
    failed = [k for k, g in gates.items() if not g["pass"]]
    if not r["cat_clear"]:
        failed.append("cat")
    if not r["return_clear"]:
        failed.append("descent")
    review = (
        r["steep_max_run_m"] >= route.terrain.SUSTAINED_M
        and r["cat_clear"]
        and r["return_clear"]
    )
    cls = "terrain_confirmed_" + ("lidar" if r["dem"] == "lidar" else "ifsar")
    short = {k: -gates[k]["margin"] for k in ("relief", "return") if k in failed}
    if failed:
        cls = (
            "weakened"
            if len(failed) == 1
            and short
            and max(short.values()) <= cfg["discretion_margin_m"]
            else "fails_terrain"
        )
    return {
        "terrain_class": cls,
        "failed": failed,
        "steep_review": review,
        "shortfall_m": short,
    }


def measure(p, b, tree):
    z, t, ids, dem = surface(p, b)
    m = geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    if not m.any() or not np.isfinite(slope[m]).all() or not np.isfinite(z[m]).all():
        raise ValueError("incomplete DTM")
    steep = m & (slope > 35)
    run, _ = route.terrain.steep_runs(z, steep, t.a)
    allowed = m & ~steep
    edges = route.links(z, allowed, p, t)
    line = route.descent(edges, z, slope, -np.inf)
    low = float(z[m].min())
    high = float(z[m].max())
    base = line[-1] if line else int(np.where(m, z, np.inf).argmin())
    peak = int(np.where(m, z, -np.inf).argmax())
    a, c, length, grade = edges
    ok = np.abs(grade) <= 25
    graph = route.csr_matrix((length[ok], (a[ok], c[ok])), shape=(z.size, z.size))
    dist, parent = route.dijkstra(
        graph, indices=base, directed=False, return_predecessors=True
    )
    reachable = allowed & np.isfinite(dist.reshape(z.shape))

    def path(seq):
        v = route.describe(seq, z, t, p, ak.inverse)
        if not v:
            return []
        xy = sh.LineString(route.coords(t, seq, z.shape))
        touched = geometry_mask([xy], z.shape, t, invert=True, all_touched=True)
        return [] if (steep & touched).any() else v["polyline"]

    cat = path(route.follow(parent, peak)[::-1]) if np.isfinite(dist[peak]) else []
    ret = path(line)
    hit = p.intersection(sh.union_all(tree.geometries[tree.query(p)]))
    entry = (
        np.flatnonzero(
            reachable & geometry_mask([hit], z.shape, t, invert=True, all_touched=True)
        )
        if not hit.is_empty
        else []
    )
    link = (
        path(route.follow(parent, entry[np.argmin(dist[entry])])[::-1])
        if len(entry)
        else []
    )
    dry = (
        route.us.above_floor((z, reachable, slope, t.a**2), {"floor_m": low})
        if reachable.any()
        else {"ski_ac_above_floor": 0.0, "vert_above_floor_m": 0.0}
    )
    days = route.us.capacity(dry["ski_ac_above_floor"], dry["vert_above_floor_m"])[
        route.us.CFG["active"]
    ]["days_without_refill"]
    r = {
        "dem": dem,
        "tiles": ids,
        "drop": high - low,
        "road_m": float(p.distance(tree.geometries[tree.nearest(p)])),
        "steep_max_run_m": float(run),
        "pct_ge35": float((slope[m] >= 35).mean() * 100),
        "return_m": float(z.flat[line[0]]) - float(z.flat[line[-1]]) if ret else 0.0,
        "cat_clear": bool(cat),
        "return_clear": bool(ret),
        "private_road_link": bool(link),
        "dry_days": days,
        "reachable_ac": dry["ski_ac_above_floor"],
        "floor_m": None,
        "capacity_days": None,
    }
    return dict(**r, **classify(r), cat=cat, descent=ret, road_link=link)


def evaluate(b):
    d, g, roots = data(b)
    tree = roads(b)
    graph = ob.edges(g)
    blocks = [set(v["parcels"]) for v in d["blocks"] if v["same_owner"]]
    prior = {tuple(sorted(v)) for v in d["seeds"].values()}
    folder = W / b / "checks"
    folder.mkdir(exist_ok=True)

    def same(group):
        return len(group) > 1 and any(set(group) <= v for v in blocks)

    def assess(group):
        key = folder / ("+".join(group) + ".json")
        if key.exists():
            return read(key)
        p = sh.union_all([g[k] for k in group])
        try:
            r = measure(p, b, tree)
        except ValueError as e:
            if "service unavailable" in str(e):
                raise
            r = {"reason": "DTM gap", "area_m2": p.area}
        result = dict(parcels=group, same_owner=same(group), **r)
        save(key, result)
        return result

    records = []
    wins = set()
    # Shared-edge groups are produced in increasing size. Assess every seed and
    # all pairs first. Rank larger connected cuts for each seed separately.
    distance = {
        k: float(v.distance(tree.geometries[tree.nearest(v)])) for k, v in g.items()
    }

    def order(group):
        return (
            group not in prior,
            not same(group),
            min(distance[k] for k in group) > 1000,
            -sum(g[k].area for k in group),
            group,
        )

    for size, items in itertools.groupby(ob.groups(graph, sorted(roots)), len):
        groups = sorted(items, key=order)
        quota = Counter()
        total = 0
        for group in groups:
            candidates = set(group) & roots
            if size > 3:
                candidates -= wins
            if not candidates:
                continue
            if (
                size >= 3
                and group not in prior
                and all(quota[k] >= (3 if size == 3 else 1) for k in candidates)
            ):
                continue
            quota.update(candidates)
            r = assess(group)
            if r.get("terrain_class", "").startswith("terrain_confirmed"):
                wins.update(group)
            records.append(r)
            total += 1
            if total % 50 == 0:
                print(b, size, total, len(groups), meter(), flush=True)
        print(b, size, total, len(groups), len(wins), meter(), flush=True)
        d.setdefault("funnel", {})[size] = {
            "connected": len(groups),
            "measured": total,
            "not_selected": len(groups) - total,
        }
    save(W / b / "result.json", {"layouts": records, "funnel": d.get("funnel", {})})


def prior_ids():
    before = set()
    for b in ("anchorage", "fairbanks", "matsu", "kenai"):
        d = read(DOC / (b + ".json"))
        for v in d["rows"] + d.get("rejected", []):
            before.update(v["parcel"].split(" + "))
    return before


def order(v):
    return (
        v["terrain_class"] == "fails_terrain",
        v["terrain_class"] == "weakened",
        not (v["cat_clear"] and v["return_clear"]),
        len(v["failed"]),
        v["steep_review"],
        not v["same_owner"],
        len(v["parcels"]),
        -v["return_m"],
        -v["drop"],
        v["parcels"],
    )


def disjoint(rows):
    used = set()
    for r in sorted(rows, key=order):
        if used.isdisjoint(r["parcels"]):
            yield r
            used.update(r["parcels"])


def publish(b):
    d, g, roots = data(b)
    result = read(W / b / "result.json")
    before = prior_ids()
    checked = []
    for v in result["layouts"]:
        v.update(
            site="new_site" if before.isdisjoint(v["parcels"]) else "known_site_variant"
        )
        if "reason" not in v:
            checked.append(v)
    strong = [v for v in checked if v["terrain_class"].startswith("terrain_confirmed")]
    new = list(disjoint([v for v in strong if v["site"] == "new_site"]))
    verified = [v for v in checked if v["terrain_class"] != "fails_terrain"]
    shortlist = list(disjoint(verified))
    for v in disjoint([x for x in checked if x["cat_clear"] and x["return_clear"]]):
        if len(shortlist) >= 2:
            break
        if all(set(v["parcels"]).isdisjoint(other["parcels"]) for other in shortlist):
            shortlist.append(v)
    cards = []

    def geo(p):
        return sh.geometry.mapping(transform(ak.inverse, p))

    for v in shortlist:
        keys = v["parcels"]
        p = sh.union_all([g[k] for k in keys])
        lon, lat = ak.inverse(p.centroid.x, p.centroid.y)
        info = [d["lots"][k] for k in keys]
        flags = sorted({r["status"] for r in info})
        cards.append(
            dict(
                **{k: val for k, val in v.items() if k != "parcels"},
                snowrecon_id="AKB-" + b.upper() + "-" + "-".join(keys),
                parcel=" + ".join(keys),
                parcels=[geo(g[k]) for k in keys],
                geometry=geo(p),
                lat=lat,
                lon=lon,
                m2=p.area,
                area=b.title() + ", AK",
                tier="unverified",
                passed=False,
                binding_gate="ak_validation",
                ak_validation="not_validated",
                ownership=flags,
                strips=[r["overlap"] for r in info if r["overlap"]],
                basis="same_owner"
                if v["same_owner"]
                else "single"
                if len(keys) == 1
                else "contiguity",
            )
        )
    maximum = max(
        [
            v["return_m"]
            for v in checked
            if v["return_clear"] and v["steep_max_run_m"] < route.terrain.SUSTAINED_M
        ],
        default=0,
    )
    full = max([v["return_m"] for v in checked if v["return_clear"]], default=0)
    report = dict(
        borough=b,
        source={
            "anchorage": "AK-5t leaders and terrain-ready singles",
            "valdez": "Private parcels intersecting relief and road cells",
            "matsu": "#268 routed examples in descending return order",
            "fairbanks": "AK-5t measurements >=100 m",
            "kenai": "Kenai evidence >=100 m",
        }[b],
        **{k: v for k, v in d.items() if k != "geometry"},
        eligible_seeds=len(roots),
        blocks_by_basis=Counter(
            "same_owner"
            if v["same_owner"]
            else "single"
            if len(v["parcels"]) == 1
            else "contiguity"
            for v in d["blocks"]
        ),
        lot_outcomes=Counter(v["status"] for v in d["lots"].values()),
        funnel=result["funnel"],
        sites_by_lot_count=Counter(len(v["parcels"]) for v in checked),
        classes_by_dem={
            dem: Counter(v["terrain_class"] for v in checked if v["dem"] == dem)
            for dem in ("ifsar5", "lidar")
        },
        gaps=sum("reason" in v for v in result["layouts"]),
        max_nonsteep_return_m=maximum,
        max_clear_return_m=full,
        beats_anchorage=maximum > 212.94458104831028,
        new_sites=[r["parcels"] for r in new],
        binding_terrain_gates=Counter(f for v in checked for f in v["failed"]),
        layouts=[
            {k: a for k, a in v.items() if k not in ("descent", "cat", "road_link")}
            for v in result["layouts"]
        ],
    )
    if b == "valdez":
        report.update(invalid_seed_records=read(W / "valdez/invalid.json"))
        if not d["seeds"]:
            report.update(
                reason="no_relief_road_cells"
                if not any(
                    h - l >= 150
                    for x, y, l, h, ids in read(OUT / b / "cells.json")["cells"]
                )
                else "no_private_seeds"
            )
    save(OUT / b / "report.json", report)
    save(
        DOC / f"blocks-{b}.json",
        {
            "rows": cards,
            "notice": f"{b.title()} · {len(checked)} terrain checks · {len(new)} new terrain-confirmed sites · AK-0 unverified",
        },
    )
    print(
        b,
        len(checked),
        report["classes_by_dem"],
        maximum,
        full,
        len(new),
        len(cards),
        flush=True,
    )


def finish():
    shards = ["fairbanks", "anchorage", "kenai", "matsu"]
    plans = {}
    for b in CONFIG:
        publish(b)
        shards.append("blocks-" + b)
        plans[b] = [v["snowrecon_id"] for v in read(DOC / f"blocks-{b}.json")["rows"]]
    (DOC / "index.json").write_text(json.dumps({"shards": shards}, indent=2) + "\n")
    tile_ids = {
        i
        for b in CONFIG
        for v in read(OUT / b / "report.json")["layouts"]
        for i in v.get("tiles", [])
        if v.get("dem") == "ifsar5"
    }
    tile_ids.update(
        i for *_, ids in read(OUT / "valdez/cells.json")["cells"] for i in ids
    )
    dtms = {
        str(f["attributes"]["OBJECTID"]): f["attributes"]
        for f in read(W / "tiles")["features"]
        if f["attributes"]["OBJECTID"] in tile_ids
    }
    save(
        OUT / "products.json",
        {
            "ifsar5": dtms,
            "dggs": {
                name: DGGS + name + "/ImageServer"
                for name in sorted(
                    set(itertools.chain.from_iterable(SERVICES.values()))
                )
            },
            "anchorage": lidar.META,
        },
    )
    save(
        OUT / "handoff_dd.json",
        {
            "leads": plans,
            "easements": "unknown",
            "exchange": "unknown",
            "deed_limits": "unknown",
            "winter_road": "unknown",
            "sale": "unknown",
        },
    )
    save(
        OUT / "meter.json",
        {
            "downloaded_bytes": meter(),
            "limit": LIMIT,
            "disk_free_before_gib": read(W / "before") // 2**30,
            "disk_free_after": guard(),
            "scratch_bytes": sum(p.stat().st_size for p in W.rglob("*") if p.is_file()),
            "lidar_index": lidar.INDEX,
            "lidar_metadata": lidar.META,
            "ifsar": ak.DEM,
        },
    )


def run():
    setup()
    if (W / "meter").exists():
        raise RuntimeError("Use fresh scratch for a new survey")
    save(W / "before", guard())
    sources()
    for b in CONFIG:
        if shutil.disk_usage(ROOT).free < 5 * 2**30:
            save(
                OUT / "plan.json",
                {
                    "remaining": list(CONFIG)[list(CONFIG).index(b) :],
                    "reason": "disk guard",
                },
            )
            return
        roads(b)
        if b == "valdez":
            valdez()
        discover(b)
        if b == "anchorage":
            try:
                save(W / "lidar", {k: p.wkb_hex for k, p in lidar.catalog().items()})
            except (ValueError, requests.RequestException):
                save(W / "lidar", {})
        evaluate(b)
    finish()


if __name__ == "__main__":
    run()
