"""G02158 masked daily depth. No grids on disk, only aggregate winter counts."""

import calendar
import shutil
import tarfile
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib3.exceptions import HTTPError
from pathlib import Path

import numpy as np
import requests

if __package__:
    from .snowrecon_snowline import END, SEASONS
else:
    from snowrecon_snowline import END, SEASONS

URL = "https://noaadata.apps.nsidc.org/NOAA/G02158/masked/{year}/{month}/SNODAS_{day}.tar"
YEARS = tuple(range(END - SEASONS + 1, END + 1))
CACHE = Path.home() / ".cache/snowrecon/us/snodas-v19"
# 1/120 degree WGS84 pixel centres, NW first. Pre-index western US rows
# and columns for both lanes, including late-arriving control coordinates.
WEST, NORTH = -124.729166666662, 52.8708333333312
ROWS, COLS = slice(420, 2220), slice(0, 2700)
WIDTH = 6935
MM = 500
LOCAL = threading.local()


def guard(root=CACHE):
    free = shutil.disk_usage(root).free
    size = 0
    for p in root.iterdir():
        try:
            size += p.stat().st_size
        except FileNotFoundError:
            continue  # another site just committed its temporary sample
    if free < 5 * 2**30 or size + 12_000_000 > 500_000_000:
        raise RuntimeError("SNODAS disk guard")
    return free, size


def days(year):
    for month in (12, 1, 2, 3):
        y = year - (month == 12)
        for d in range(1, calendar.monthrange(y, month)[1] + 1):
            yield date(y, month, d)


def url(day):
    month = {12: "12_Dec", 1: "01_Jan", 2: "02_Feb", 3: "03_Mar"}[day.month]
    return URL.format(year=day.year, month=month, day=day.strftime("%Y%m%d"))


def sample(stream, day):
    # Ignore the other products. Inflate only through the last indexed row.
    with tarfile.open(fileobj=stream, mode="r|", bufsize=131072) as archive:
        for entry in archive:
            name = Path(entry.name).name
            if not (
                entry.isfile()
                and name.startswith("us_ssmv11036")
                and name.endswith(".dat.gz")
                and day.strftime("%Y%m%d") in name
            ):
                continue
            data = archive.extractfile(entry)
            decoder = zlib.decompressobj(31)
            buf = bytearray()
            while len(buf) < ROWS.stop * WIDTH * 2:
                block = data.read(131072)
                if not block:
                    raise ValueError("truncated depth")
                buf.extend(decoder.decompress(block))
            depth = np.frombuffer(buf, ">i2", ROWS.stop * WIDTH).reshape(-1, WIDTH)[ROWS, COLS]
            return (depth >= MM), (depth >= 0)
    raise ValueError("missing snow depth")


def fetch(day):
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
    for attempt in range(4):
        guard()
        try:
            with LOCAL.session.get(url(day), stream=True, timeout=(10, 45)) as response:
                response.raise_for_status()
                return sample(response.raw, day)
        except (OSError, ValueError, tarfile.TarError, zlib.error, HTTPError) as exc:
            print(day, str(exc)[:140], flush=True)
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def collect():
    CACHE.mkdir(exist_ok=True, parents=True)
    print("free, scratch", guard(), flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for year in YEARS:
            target = CACHE / f"{year}.npz"
            if target.exists():
                continue
            count = np.zeros((ROWS.stop - ROWS.start, COLS.stop), dtype=np.uint8)
            valid = np.zeros_like(count)
            dates = list(days(year))
            for i in range(0, len(dates), 8):
                for yes, ok in pool.map(fetch, dates[i : i + 8]):
                    count += yes
                    valid += ok
                print(dates[i], guard(), flush=True)
            temp = CACHE / "pending.npz"
            np.savez_compressed(temp, count=count, valid=valid)
            temp.replace(target)
    print("done", guard(), flush=True)


def counts(root=CACHE):
    """Mean depth-days, NaN unless all Dec–Mar days in all ten winters exist."""
    total = np.zeros((ROWS.stop - ROWS.start, COLS.stop), dtype=float)
    for year in YEARS:
        with np.load(root / f"{year}.npz") as data:
            valid, count = data["valid"], data["count"]
            if (
                count.shape != total.shape
                or valid.shape != total.shape
                or (count > valid).any()
                or (valid > len(list(days(year)))).any()
            ):
                raise ValueError(year)
            total[valid != len(list(days(year)))] = np.nan
            total += count
    return total / len(YEARS)


def pixels(lat, lon):
    """Local indices into counts(), WGS84 distance <= 5 km from query."""
    from pyproj import Geod

    i = round((NORTH - lat) * 120) - ROWS.start
    j = round((lon - WEST) * 120)
    r, c = np.mgrid[i - 7 : i + 8, j - 11 : j + 12]
    x, y = WEST + c / 120, NORTH - (r + ROWS.start) / 120
    _, _, distance = Geod(ellps="WGS84").inv(x, y, np.full_like(x, lon), np.full_like(y, lat))
    r, c = r[distance <= 5000], c[distance <= 5000]
    if r.min() < 0 or c.min() < 0 or r.max() >= ROWS.stop - ROWS.start or c.max() >= COLS.stop:
        raise ValueError("Outside v19 sample")
    return r, c


DEM = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"


def elevations(r, c, pad=0):
    """Mean of a 10x10 lattice of 3DEP heights per SNODAS pixel."""
    from rasterio.io import MemoryFile
    from rasterio.transform import from_bounds

    size = max(int(np.ptp(r)), int(np.ptp(c))) + 1 + pad
    n = size * 10
    left = WEST + (int(c.min()) - 0.5) / 120
    top = NORTH - (int(r.min()) + ROWS.start - 0.5) / 120
    bounds = left, top - size / 120, left + size / 120, top
    params = dict(
        bbox=",".join(map(str, bounds)),
        bboxSR=4326,
        imageSR=4326,
        size=f"{n},{n}",
        format="tiff",
        pixelType="F32",
        f="image",
        interpolation="RSP_BilinearInterpolation",
    )
    response = requests.get(DEM, params=params, timeout=90)
    response.raise_for_status()
    with MemoryFile(response.content) as mem, mem.open() as ds:
        if ds.crs.to_epsg() != 4326 or not ds.transform.almost_equals(from_bounds(*bounds, n, n)):
            raise ValueError("3DEP alignment")
        z = ds.read(1, masked=True).filled(np.nan)
        z[(z < -100) | (z > 6000)] = np.nan
        return z.reshape(size, 10, size, 10).mean(axis=(1, 3))[r - r.min(), c - c.min()]


def fit(height, depth_days, target=113.24):
    """OLS inverse prediction with fitted-mean SE. Flag extrapolation."""
    keep = np.isfinite(height) & np.isfinite(depth_days)
    x, y = height[keep].astype(float), depth_days[keep].astype(float)
    result = dict(n=len(x), r2=None, snodas_floor_m=None, se_m=None, extrapolated=None)
    if len(x) < 3 or not np.ptp(x) or not np.ptp(y):
        return result
    xx = np.sum((x - x.mean()) ** 2)
    slope = np.dot(x - x.mean(), y - y.mean()) / xx
    residual = y - y.mean() - slope * (x - x.mean())
    rss = np.dot(residual, residual)
    result["r2"] = float(1 - rss / np.sum((y - y.mean()) ** 2))
    if slope > 0:
        floor = x.mean() + (target - y.mean()) / slope
        se = np.sqrt(rss / (len(x) - 2) * (1 / len(x) + (floor - x.mean()) ** 2 / xx)) / slope
        result.update(
            snodas_floor_m=float(floor), se_m=float(se), extrapolated=not x.min() <= floor <= x.max()
        )
    return result


if __name__ == "__main__":
    collect()
