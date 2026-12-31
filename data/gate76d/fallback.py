"""Native 1/3 arcsecond COG windows when ImageServer lacks a matching lock."""

from pack import *
import dem, math
import numpy as np
import rasterio as rio
from rasterio.warp import reproject, Resampling, transform_bounds


def native(s, q):
    x, y = q["x"], q["y"]
    code = win.CRS[s]
    box = win.sh.box(x - 1000, y - 1000, x + 9000, y + 9000)
    t = rio.transform.from_origin(x - 1000, y + 9000, 10, 10)
    z = np.full((1000, 1000), np.nan, "float32")
    for k in win.tiles(transform(win.project(code, 4326), box.buffer(20))):
        dem.header(k)
        path = dem.W / (k + ".tif")
        with rio.open(path) as ds:
            bounds = transform_bounds(code, ds.crs, *box.buffer(40).bounds)
            a, b, c, d = ds.window(*bounds).flatten()
            c = min(ds.width, math.ceil(a + c))
            d = min(ds.height, math.ceil(b + d))
            a = max(0, math.floor(a))
            b = max(0, math.floor(b))
            if a >= c or b >= d:
                continue
            blocks = [
                dem.span(ds, i, j)
                for i in range(a // 512, (c - 1) // 512 + 1)
                for j in range(b // 512, (d - 1) // 512 + 1)
            ]
        for start, end in blocks:
            dem.part(k, start, end)
        with rio.open(path) as ds:
            rect = rio.windows.Window(a, b, c - a, d - b)
            src = ds.read(1, window=rect, masked=True).filled(np.nan)
            reproject(
                src,
                z,
                src_transform=ds.window_transform(rect),
                src_crs=ds.crs,
                dst_crs=code,
                dst_transform=t,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                init_dest_nodata=False,
                resampling=Resampling.bilinear,
            )
    assert np.isfinite(z).all()
    with rio.open(
        win.dest(s, q),
        "w",
        driver="GTiff",
        crs=code,
        transform=t,
        width=1000,
        height=1000,
        count=1,
        dtype="float32",
    ) as f:
        f.write(z, 1)


def run():
    index = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    w = setup(index)
    dem.W = w
    tasks = tasks_for(index)

    def tile(item):
        s, q = item
        p = win.dest(s, q)
        if not p.exists() and not p.with_suffix(".lines.gz").exists():
            win.fetch(item)
        return item

    with ThreadPoolExecutor(3) as pool:
        for s, q in pool.map(tile, tasks):
            p = win.dest(s, q)
            if p.with_suffix(".lines.gz").exists():
                continue
            if not p.exists():
                try:
                    native(s, q)
                except Exception as e:
                    p.with_suffix(".error").write_text(type(e).__name__)
                    print(p, type(e).__name__, flush=True)
                    continue
            process(p)
    queries(w)
    pack(index)


if __name__ == "__main__":
    run()
