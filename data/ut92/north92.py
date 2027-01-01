"""After the 15 native slots, spend remaining allowance on unvisited Uinta cores."""

from union92 import *


def fill(r):
    s, q = "UT", r
    path = win.dest(s, q)
    if path.exists() or win.budget() >= 2060000000:
        return
    x, y = q["x"], q["y"]
    b = (x - 1000, y - 1000, x + win.SIZE + 1000, y + win.SIZE + 1000)
    try:
        r = edges.get(
            win.IMAGE,
            params=dict(
                mosaicRule=json.dumps(
                    dict(
                        mosaicMethod="esriMosaicLockRaster",
                        lockRasterIds=win.locks(s, q),
                    )
                ),
                bbox=",".join(map(str, b)),
                bboxSR=win.CRS[s],
                imageSR=win.CRS[s],
                size="1000,1000",
                format="tiff",
                pixelType="F32",
                interpolation="RSP_BilinearInterpolation",
                f="image",
            ),
        )
        with rasterio.MemoryFile(r.content) as mem, mem.open() as ds:
            assert (
                ds.shape == (1000, 1000)
                and ds.crs.to_epsg() == win.CRS[s]
                and max(abs(u - v) for u, v in zip(ds.bounds, b)) < 0.001
            )
        tmp = path.with_suffix(".part")
        tmp.write_bytes(r.content)
        tmp.rename(path)
        print(path, win.budget(), flush=True)
    except Exception as ex:
        print(path, type(ex).__name__, flush=True)
        path.with_suffix(".error").write_text(type(ex).__name__)


if __name__ == "__main__":
    pending = [
        r
        for r in ranks()
        if r["area"] in groups["Uintas"]
        and not tile(r).exists()
        and read(W / f"union-{r['index']}")["area_m2"] > 0
    ]
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        3
    ) as pool:
        list(pool.map(fill, pending[:34]))
