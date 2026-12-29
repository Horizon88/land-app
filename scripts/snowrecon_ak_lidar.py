"""DGGS Anchorage 2015 bare earth via NOAA Digital Coast, dataset 8431."""

import json
from functools import lru_cache

import numpy as np
import rasterio as rio
import shapely as sh
import snowrecon_ak_matsu as ak
from rasterio.warp import reproject
from shapely.ops import transform

URL = "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/AK_Anchorage_DEM_2015_8431/"
INDEX = URL + "stac/noaa_items_m8431.ndjson"
META = URL + "ak2015_anchorage_dem_m8431_met.xml"
base = ak.heights


@lru_cache(None)
def catalog():
    if "Anchorage 2015 DTM" not in ak.request(META).text:
        raise ValueError(META)
    features = [
        json.loads(line) for line in ak.request(INDEX).text.splitlines() if line
    ]
    entries = {}
    for f in features:
        item = f["assets"]["data"]
        if (
            "NAVD88 height (ftUS)" not in item["proj:wkt2"]
            or item["href"] != URL + f["id"] + ".tif"
        ):
            raise ValueError(f["id"])
        entries[f["id"]] = transform(ak.forward, sh.geometry.shape(f["geometry"]))
    if not entries:
        raise ValueError("No lidar catalog")
    return entries


def tile(k):
    # Read the 8x overview of a 3 US survey foot grid. Convert vertical units too.
    path = ak.WORK / (k + ".npz")
    if not path.exists():
        ak.guard()
        with (
            rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_TIMEOUT="45",
                GDAL_HTTP_MAX_RETRY="3",
            ),
            rio.open(URL + k + ".tif") as ds,
        ):
            if ds.units[0] != "US survey foot" or 8 not in ds.overviews(1):
                raise ValueError(k)
            z = ds.read(
                1, out_shape=(ds.height // 8, ds.width // 8), masked=True
            ).filled(np.nan)
            np.savez_compressed(
                path,
                z=z * (1200 / 3937),
                crs=ds.crs.to_wkt(),
                grid=tuple(ds.transform * rio.Affine.scale(8)),
            )
    with np.load(path) as d:
        return d["z"], str(d["crs"]), rio.Affine(*d["grid"][:6])


def heights(region):
    z, ids, digest = base(region)
    x, _, _, y = region.bounds
    grid = rio.transform.from_origin(x, y, 10, 10)
    surface = np.full_like(z, np.nan)
    for key, poly in catalog().items():
        if not region.intersects(poly):
            continue
        src, crs, aff = tile(key)
        reproject(
            src,
            surface,
            src_transform=aff,
            src_crs=crs,
            src_nodata=np.nan,
            dst_crs="EPSG:3338",
            dst_transform=grid,
            dst_nodata=np.nan,
            init_dest_nodata=False,
            resampling=rio.enums.Resampling.bilinear,
        )
        del src
    valid = np.isfinite(surface)
    z[valid] = surface[valid]
    ak.save(
        ak.WORK / (ak.sha(region.wkb) + ".lidar"),
        {
            "bounds": region.bounds,
            "lidar_pixels": int(valid.sum()),
            "sha256": ak.sha(z.tobytes()),
        },
    )
    return z, ids, digest
