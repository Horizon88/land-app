"""White Pine County. Publish centroid fits before requesting cadastral data."""

import json
import sys
from pathlib import Path
from time import sleep

import fiona
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.windows import get_data_window, bounds
import requests
import shapely as sh
from shapely.geometry import box, shape
from scipy import ndimage

import snowrecon_inholdings as west
import snowrecon_us_gates as us

OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/snake-schell"
WINDOWS = {
    "Snake South": (-114.47, 38.84, -114.23, 39.16),
    "Snake North": (-114.47, 39.16, -114.13, 39.49),
    "Schell Creek": (-114.78, 39.05, -114.50, 39.55),
}


def fit_table():
    rows = {}
    for name, (w, s, e, n) in WINDOWS.items():
        lat, lon = (s + n) / 2, (w + e) / 2
        f = us.floor(lat, lon)
        rows[name] = dict(
            bounds=[w, s, e, n],
            lat=lat,
            lon=lon,
            **{k: f[k] for k in ("n", "r2", "floor_m", "se_m", "basis")}
        )
    return rows


CACHE = Path.home() / ".cache/snowrecon/us/snake-schell"
CFG = us.CFG
NV = "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
FIELDS = {"lots": "APN", "pad": "Own_Type"}
SOURCES = {"lots": (NV, "County='White Pine'"), "pad": (west.PAD, "1=1")}


def query(name, layer, extent):
    url, where = SOURCES[layer]
    params = dict(
        f="geojson",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, extent.bounds)),
        inSR=4326,
        outSR=4326,
        geometryPrecision=7,
        orderByFields="OBJECTID ASC",
        where=where,
        outFields=FIELDS[layer],
    )
    path = CACHE / (name + layer)
    if path.exists():
        data = json.loads(path.read_bytes())
        if data["params"] == params:
            return data["rows"]
    rows = []
    while True:
        for attempt in range(3):
            r = requests.get(url + "/query", params=dict(params, resultOffset=len(rows)), timeout=120)
            if r.status_code != 429:
                r.raise_for_status()
                data = r.json()
                if data.get("error", {}).get("code") != 429:
                    break
            if attempt == 2:
                raise ValueError("Rate limited")
            sleep(61)
        if "features" not in data:
            raise ValueError(data.get("error"))
        for f in data["features"]:
            if set(f["properties"]) != {FIELDS[layer]} or not f["geometry"]:
                raise ValueError("Unexpected fields or missing geometry")
            rows.append([f["properties"][FIELDS[layer]], f["geometry"]])
        if not (
            data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit")
        ):
            break
        if not data["features"] or len(rows) > 50000:
            raise ValueError("Incomplete pagination")
    if layer == "pad" and not rows:
        raise ValueError("Missing fee coverage")
    path.write_text(json.dumps(dict(params=params, rows=rows)))
    return rows


def terrain_mask(z, fit):
    floor = fit["floor_m"]
    eligible = np.isfinite(z)
    if floor is not None:
        eligible &= z >= floor - CFG["near_floor_se"] * fit["se_m"]
    labels, n = ndimage.label(eligible)
    if not n:
        return eligible
    ids = np.arange(1, n + 1)
    low = ndimage.minimum(z, labels, ids)
    high = ndimage.maximum(z, labels, ids)
    if floor is not None:
        low = np.maximum(low, floor)
    return np.r_[False, high - low >= CFG["minimum_vertical_m"]][labels]


def acquire(name):
    region = box(*WINDOWS[name])
    fit = json.loads((OUT / "fits.json").read_bytes())[name]
    with rasterio.open(west.download(name, "dem")) as ds:
        crs = ds.crs.to_epsg()
        zone = west.to_metres(region, crs)
        inside = geometry_mask([zone], ds.shape, ds.transform, invert=True)
        z = ds.read(1, masked=True).filled(np.nan)
        if not np.isfinite(z[inside]).all():
            raise ValueError("3DEP gap")
        z[~inside] = np.nan
        mask = terrain_mask(z, fit)

        if not mask.any():
            return None, 0
        frame = bounds(get_data_window(mask.astype("uint8"), nodata=0), ds.transform)
        extent = region.intersection(west.from_metres(box(*frame), crs))

        return extent, int(mask.sum())


def setup():
    CACHE.mkdir(exist_ok=True, parents=True)
    west.CACHE = CACHE
    west.ZONES.update(WINDOWS)
    if fit_table() != json.loads((OUT / "fits.json").read_bytes()):
        raise ValueError("Publish updated fits before screening")


def tribal_areas():
    archive = CACHE / "tl_2025_us_aiannh.zip"
    if not archive.exists():
        r = requests.get(
            "https://www2.census.gov/geo/tiger/TIGER2025/AIANNH/" + archive.name, timeout=120
        )
        r.raise_for_status()
        archive.write_bytes(r.content)
    region = sh.union_all([box(*b) for b in WINDOWS.values()])
    with fiona.open("zip://" + str(archive)) as src:
        return sh.union_all([sh.make_valid(shape(f.geometry)) for f in src.filter(bbox=region.bounds)])


def public_fee(kind):
    return kind != "PVT"


def screen(name, tribal):
    fit = json.loads((OUT / "fits.json").read_bytes())[name]
    region = box(*WINDOWS[name])
    extent, cells_kept = acquire(name)
    stats = dict(
        terrain_cells=cells_kept,
        screened=0,
        outside=0,
        tribal=0,
        public=0,
        private_proxy=0,
        max_private_m=None,
        above_floor_minus_se=0,
        above_floor=0,
        assemblies=0,
        passes=0,
        distinct_pass_sites=0,
        discretion=0,
        near=0,
        unverified=0,
    )
    if extent is None:
        return stats
    lots = query(name, "lots", extent)
    fees = query(name, "pad", region)
    public = sh.union_all(
        [sh.make_valid(shape(g)).intersection(region) for kind, g in fees if public_fee(kind)]
    )

    with rasterio.open(CACHE / (name + "dem")) as ds:
        crs = ds.crs.to_epsg()
        for _, geom in lots:
            g = sh.make_valid(shape(geom))
            stats["screened"] += 1
            if g.intersects(tribal):
                stats["tribal"] += 1
                continue
            part = g.intersection(region)
            if not part.area:
                stats["outside"]+=1
                continue
            p=west.to_metres(part,crs)
            if west.to_metres(part.intersection(public),crs).area > 0.01 * p.area:
                stats["public"] += 1
                continue
            stats["private_proxy"] += 1
            w = geometry_window(ds, [p])
            z = ds.read(1, window=w, masked=True).filled(np.nan)
            inside = geometry_mask([p], z.shape, ds.window_transform(w), invert=True, all_touched=True)
            cells = z[inside]
            if not cells.size:
                raise ValueError("No raster coverage")
            if not np.isfinite(cells).all():
                raise ValueError("3DEP void")
            floor = fit["floor_m"]
            high = float(cells.max())
            if stats["max_private_m"] is None or high > stats["max_private_m"]:
                stats["max_private_m"] = high
            if floor is None or high >= floor - CFG["near_floor_se"] * fit["se_m"]:
                stats["above_floor_minus_se"] += 1
            if floor is not None and high >= floor:
                stats["above_floor"] += 1
    return stats


def publish():
    setup()
    tribal = tribal_areas()
    zones = {name: screen(name, tribal) for name in WINDOWS}
    if any(row["above_floor_minus_se"] for row in zones.values()):
        raise ValueError("Terrain survived. Run assemblies and shared gates before publishing.")
    report = dict(zones=zones, passes=0, distinct_pass_sites=0)
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (OUT / "plots.json").write_text(json.dumps({"rows": []}) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["fits"]:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "fits.json").write_text(json.dumps(fit_table(), indent=2) + "\n")
    elif sys.argv[1:] == ["screen"]:
        publish()
    else:
        raise SystemExit("Run fits first, publish the table, then run screen")
