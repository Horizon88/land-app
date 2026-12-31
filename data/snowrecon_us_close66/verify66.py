"""Independent native pixel checks on each tiled USGS input, including the seam."""

from grid66 import *
import numpy as np


def verify():
    out = {}
    for rank in [370, 396, 356]:
        k = f"dem{rank}"
        meta = read(WORK / f"{k}.info")
        z = np.load(WORK / f"{k}.npy", mmap_mode="r")
        x, _, _, y = meta["bounds"]
        urls = [v["url"] for v in meta["windows"]]
        with e.a.ThreadingHTTPServer(("127.0.0.1", 0), e.a.Meter) as server:
            from threading import Thread

            server.urls = {e.path(url): url for url in urls}
            server.sizes, server.failure = {}, None
            Thread(target=server.serve_forever, daemon=True).start()
            checks = []
            for url in urls:
                with e.a.rio.Env(
                    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"
                ), e.a.rio.open(
                    f"/vsicurl/http://127.0.0.1:{server.server_port}" + e.path(url)
                ) as src:
                    print(src.crs, src.res, src.transform, flush=True)
                    assert src.crs.to_epsg() in [
                        meta["epsg"],
                        26900 + meta["epsg"] % 100,
                    ] and src.res == (1, 1)
                    dx, dy = x - src.transform.c, src.transform.f - y
                    assert abs(dx - round(dx)) < 0.001 and abs(dy - round(dy)) < 0.001
                    dx, dy = round(dx), round(dy)
                    valid = np.isfinite(z)
                    valid[: max(0, -int(dy)), :] = False
                    valid[:, : max(0, -int(dx))] = False
                    valid[src.height - int(dy) :, :] = False
                    valid[:, src.width - int(dx) :] = False
                    ix = np.flatnonzero(valid)
                    assert len(ix) > 0
                    r, c = map(int, divmod(int(ix[len(ix) // 2]), z.shape[1]))
                    value = src.read(
                        1, window=e.a.rio.windows.Window(c + int(dx), r + int(dy), 1, 1)
                    )[0, 0]
                    assert value == z[r, c]
                    checks.append(
                        dict(
                            source_epsg=src.crs.to_epsg(),
                            tile=url.split("/")[-1],
                            row=r,
                            col=c,
                            native_m=float(value),
                            grid_m=float(z[r, c]),
                        )
                    )
            server.shutdown()
            out[str(rank)] = checks
    save(D / "identity.json", out)


if __name__ == "__main__":
    area = sh.union_all(list(candidates(389).values()))
    d = get(
        nw.TNM,
        bbox=",".join(map(str, area.buffer(0.005).bounds)),
        datasets="Lidar Point Cloud (LPC)",
        max=500,
        outputFormat="JSON",
    ).json()
    print("LPC", d["total"], flush=True)
    save(
        D / "coverage389.json",
        dict(dem=read(WORK / "389.dem"), lpc=[v["title"] for v in d["items"]]),
    )
    verify()
