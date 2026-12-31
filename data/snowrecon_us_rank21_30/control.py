"""Verify native pixels in each contributing COG against the assembled 1 m grid."""

from windows import *
import numpy as np, sys
from multiprocessing import get_context


def control(pid):
    meta = read(WORK / (pid + ".info"))
    grid = np.load(WORK / (pid + ".npy"), mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    windows = [w for w in meta["windows"] if "window" in w]
    ctx = get_context("spawn")
    rx, tx = ctx.Pipe(False)
    proc = ctx.Process(target=e.server, args=(tx, [w["url"] for w in windows]))
    proc.start()
    rows = []
    try:
        assert rx.poll(40)
        port = rx.recv()
        for row in windows:
            with a.rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), a.rio.open(
                f"/vsicurl/http://127.0.0.1:{port}" + e.path(row["url"])
            ) as src:
                from pyproj import Transformer

                project = Transformer.from_crs(
                    meta["epsg"], src.crs, always_xy=True
                ).transform
                assert src.res == (1, 1)
                left, top, width, height = row["window"]
                if pid == "30":
                    # Zone seam. Verify a finite mosaic pixel against the originating native grid.
                    indices = np.column_stack(np.where(np.isfinite(grid)))
                    uv = np.asarray(
                        project(x + indices[:, 1] + 0.5, Y - indices[:, 0] - 0.5)
                    ).T
                    inside = (
                        (uv[:, 0] > src.bounds.left)
                        & (uv[:, 0] < src.bounds.right)
                        & (uv[:, 1] > src.bounds.bottom)
                        & (uv[:, 1] < src.bounds.top)
                    )
                    matched = []
                    for index in np.flatnonzero(inside)[
                        :: max(1, int(inside.sum() / 4))
                    ]:
                        j, i = src.index(*uv[index])
                        value = src.read(
                            1, window=a.rio.windows.Window(i, j, 1, 1), masked=True
                        )
                        if value.count() and value[0, 0] == grid[tuple(indices[index])]:
                            matched.append([int(i), int(j)])
                    rows.append(
                        dict(
                            tile=row["url"].split("/")[-1],
                            layout=src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT"),
                            sample=matched,
                            identical=len(matched),
                        )
                    )
                    continue
                count = 0
                for fx, fy in [(0.5, 0.5), (0.25, 0.25), (0.75, 0.75)]:
                    i, j = left + int(fx * width), top + int(fy * height)
                    win = a.rio.windows.Window(i, j, 8, 8)
                    raw = src.read(1, window=win, masked=True).filled(np.nan)
                    u, v = src.transform * (i, j)
                    iy, ix = round(Y - v), round(u - x)
                    assert src.index(*project(x + ix + 0.5, Y - iy - 0.5)) == (j, i)
                    assert src.index(*project(x + ix + 7.5, Y - iy - 7.5)) == (
                        j + 7,
                        i + 7,
                    )
                    same = grid[iy : iy + 8, ix : ix + 8]
                    valid = np.isfinite(raw)
                    if not valid.any():
                        continue
                    assert np.array_equal(same[valid], raw[valid])
                    count = int(valid.sum())
                    break
                rows.append(
                    dict(
                        tile=row["url"].split("/")[-1],
                        layout=src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT"),
                        sample=[i, j],
                        identical=count,
                    )
                )
    finally:
        proc.terminate()
        proc.join()
    save(D / (pid + ".controls.json"), rows)
    print(pid, rows, flush=True)


if __name__ == "__main__":
    for pid in sys.argv[1:]:
        control(pid)
