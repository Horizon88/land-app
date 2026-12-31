"""Fetch only occupied 3DEP tiles by HTTP byte range. Scratch is sparse."""

from edges import *
import rasterio, math, os
from snowrecon_nv_sweep import TNM
from collections import defaultdict


def key(x, y):
    return f"n{y:02}w{-x:03}"


def part(k, a, b):
    path = W / (k + ".tif")
    mark = W / f"{k}.{a}-{b}"
    if mark.exists():
        return
    for attempt in range(2):
        try:
            r = get(f"{TNM}/{k}/USGS_13_{k}.tif", headers={"Range": f"bytes={a}-{b}"})
            assert (
                r.status_code == 206
                and len(r.content) == b - a + 1
                and r.headers["Content-Range"].startswith(f"bytes {a}-{b}/")
            )
            with path.open("r+b" if path.exists() else "wb") as f:
                f.seek(a)
                f.write(r.content)
            mark.touch()
            return
        except requests.HTTPError as e:
            if e.response.status_code < 500:
                raise
        except requests.Timeout:
            pass
    raise ValueError(k)


def tiles(g):
    a, b, c, d = g.bounds
    for x in range(math.floor(a), math.ceil(c)):
        for y in range(math.floor(b) + 1, math.ceil(d) + 1):
            if g.intersects(sh.box(x, y - 1, x + 1, y)):
                yield key(x, y)


def header(k):
    part(k, 0, 32767)
    with rasterio.open(W / (k + ".tif")) as ds:
        assert (
            ds.crs.to_epsg() in (4269, 4326)
            and abs(ds.res[0] - 1 / 10800) < 1e-10
            and ds.block_shapes == [(512, 512)]
        )
        print(k, ds.overviews(1), flush=True)


def span(ds, i, j):
    a, b = [
        int(ds.get_tag_item(f"BLOCK_{field}_{i}_{j}", "TIFF", bidx=1))
        for field in ["OFFSET", "SIZE"]
    ]
    return a, a + b - 1


if __name__ == "__main__":
    m = sh.geometry.shape(read(D / "mask.geojson")["geometry"])
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(header, tiles(m)))


def overview(k):
    with rasterio.open(W / (k + ".tif"), OVERVIEW_LEVEL=2) as ds:
        a = span(ds, 0, 0)[0]
        b = span(ds, 2, 2)[1]
        assert b - a < 10000000
    part(k, a, b)


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(overview, tiles(m)))
