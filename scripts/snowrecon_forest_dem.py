"""Run 68. Catalogue and coverage audit. Never infer a height datum from a horizontal CRS."""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from statistics import median
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import rasterio
from rasterio.features import geometry_window, rasterize
import snowrecon_core as core

MANIFEST = Path(__file__).with_suffix(".json")
CATALOGUE = "https://www.geospatial.jp/ckan/api/3/action/package_search"


def cross_check(pairs):
    """Each pair contains (relief, MSR median) for GSI and the candidate."""
    if not pairs:
        return False
    errors = np.abs(np.asarray(pairs, dtype=float)[:, 0] - np.asarray(pairs, dtype=float)[:, 1])
    return bool(np.isfinite(errors).all() and median(errors[:, 0]) <= 3 and median(errors[:, 1]) <= 10)


def validate(entry):
    if entry.get("licence") not in {"CC-BY", "CC0"}:
        raise ValueError("open licence required")
    if entry.get("vertical_datum") != "TP/JGD2011":
        raise ValueError("undocumented or incompatible vertical datum")
    if entry.get("resolution_m") not in (0.5, 1):
        raise ValueError("unsupported native resolution")


@lru_cache(maxsize=4)
def checked_file(path, size, modified, digest):
    with open(path, "rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    if h.hexdigest() != digest:
        raise ValueError("raster hash mismatch")
    return digest


@lru_cache(maxsize=4)
def window(path, digest, bounds):
    with rasterio.open(path) as src:
        w = rasterio.windows.Window(*bounds)
        raw = src.read(1, window=w, masked=True, boundless=True, out_dtype="float64")
        return raw.filled(np.nan), src.window_transform(w)


def forest_surface(geom, path, entry):
    """Local pinned single GeoTIFF. Out-of-file pixels count against coverage."""
    validate(entry)
    stat = Path(path).stat()
    if stat.st_size != entry["bytes"]:
        raise ValueError("raster size mismatch")
    digest = checked_file(path, stat.st_size, stat.st_mtime_ns, entry["sha256"])
    with rasterio.open(path) as src:
        if src.crs != rasterio.crs.CRS.from_epsg(entry["epsg"]) or src.res != (entry["resolution_m"],)*2:
            raise ValueError("raster grid mismatch")
        local = core.to_metres(geom, entry["epsg"])
        pad = 40 / entry["resolution_m"]
        w = geometry_window(src, [local], pad_x=pad, pad_y=pad, boundless=True)
    raw, transform = window(path, digest, w.flatten())
    mask = rasterize([local], out_shape=raw.shape, transform=transform).astype(bool)
    values = raw[mask & np.isfinite(raw)]
    ratio = values.size / int(mask.sum()) if mask.any() else 0
    return raw, transform, ratio, float(np.ptp(values)) if values.size else None, digest


def trusted(row):
    if row.get("lane") != "base+skithrough" or row.get("return_mode") != "natural":
        return False
    report = json.loads(MANIFEST.read_text())
    for item in report["sources"]:
        if item["id"] == row.get("manifest_id") and item["id"] in report["accepted"]:
            validate(item)
            pairs = [p["values"] for p in report["pairs"] if p["id"] == item["id"]]
            return item["sha256"] == row.get("forest_sha256") and cross_check(pairs)
    return False


def audit():
    report = json.loads(MANIFEST.read_text())
    if report["accepted"] or report["pairs"]:
        raise ValueError("new evidence requires review before enabling Forestry terrain")
    print(f'{len(report["pending"])} pending · 0 approved rasters · cross-check unavailable (0 pairs)')


def footprints(item, blob):
    """Conservative bounds under both CRS descriptions. Never sample heights."""
    import io
    import zipfile
    from xml.etree import ElementTree
    import shapely as sh
    from rasterio.warp import transform_bounds

    if item["url"].endswith(".geojson"):
        for feature in json.loads(blob)["features"]:
            yield sh.make_valid(sh.geometry.shape(feature["geometry"]))
    elif item["url"].endswith(".kml"):
        for ring in ElementTree.fromstring(blob).findall(".//{*}LinearRing/{*}coordinates"):
            yield sh.Polygon([tuple(map(float, p.split(",")[:2])) for p in ring.text.split()])
    else:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for name in archive.namelist():
                if name.endswith(".zip"):
                    yield from footprints(item, archive.read(name))
                elif name.endswith(".tif"):
                    with rasterio.MemoryFile(archive.read(name)) as mem, mem.open() as src:
                        for code in (src.crs, item["catalogue_epsg"]):
                            yield sh.box(*transform_bounds(code, 4326, *src.bounds))


def check_coverage(report, item, blob):
    import shapely as sh
    from snowrecon_inputs import ROOT, PLOTS
    boxes = [sh.box(*r["bounds"]) for r in report["pending"]]
    plots = [sh.geometry.shape(f["geometry"]) for f in json.loads((ROOT / PLOTS).read_bytes())["features"]
             if f["properties"]["deck"] == "hokkaido-batch"]
    areas = list(footprints(item, blob))
    if not areas or any(a.intersects(g) for a in areas for g in boxes + plots):
        raise ValueError("review changed coverage: " + item["id"])
    print(item["id"], len(areas), "footprints or CRS bounds, no intersections")


def probe():
    report = json.loads(MANIFEST.read_text())
    for query in report["queries"]:
        url = CATALOGUE + "?" + urlencode(dict(q=query, rows=1000))
        with urlopen(url, timeout=60) as response:
            result = json.load(response)["result"]
        if result["count"] != len(result["results"]):
            raise ValueError("incomplete catalogue response")
        print(query, result["count"], "records")
        for row in result["results"]:
            if ("北海道" in (row["title"] + (row.get("area") or "")) and
                    any(t in row["notes"] for t in report["towns"])):
                print(row["name"], row["license_id"])
    for item in report["sources"]:
        with urlopen(item["url"], timeout=60) as response:
            blob = response.read()
        if len(blob) != item["bytes"] or hashlib.sha256(blob).hexdigest() != item["sha256"]:
            raise ValueError("source changed: " + item["id"])
        check_coverage(report, item, blob)
        print(item["id"], len(blob), item["sha256"])
    audit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", action="store_true", required=True)
    parser.parse_args()
    probe()
