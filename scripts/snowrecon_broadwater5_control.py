"""Isolate the source-window effect using the same published #313 polygons and evaluator."""

from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
import numpy as np
import snowrecon_broadwater5 as b
from snowrecon_broadwater5 import e, a, n, sh, read, save, guard

W = b.W / "control"
e.WORK = W
OLD = read(e.D / "snowrecon_us_owner_blocks.json")["sources"]["window-OB-023"]
NEW = b.REF["dem"]


def fetch():
    W.mkdir(exist_ok=True, parents=True)
    if not (W / "bytes").exists():
        save(W / "start", guard())
        (W / "bytes").write_text("0")
    e.setup()
    ctx = get_context("spawn")
    rx, tx = ctx.Pipe(False)
    urls = [v["url"] for v in OLD["windows"]]
    proc = ctx.Process(target=e.server, args=(tx, urls))
    proc.start()
    try:
        assert rx.poll(40)
        port = rx.recv()

        def tile(i):
            guard()
            path = W / f"{i}.npy"
            if path.exists():
                return
            before, after = [d["windows"][i] for d in [OLD, NEW]]
            assert before["url"] == after["url"] and before["cog"] and after["cog"]
            win = a.rio.windows.union(
                *[a.rio.windows.Window(*v["window"]) for v in [before, after]]
            )
            with a.rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_MULTIRANGE="YES",
                GDAL_CACHEMAX=64000000,
            ), a.rio.open(
                f"/vsicurl/http://127.0.0.1:{port}" + e.path(before["url"])
            ) as src:
                raw = src.read(1, window=win, masked=True).filled(np.nan)
                assert guard() - raw.nbytes > 5 * 2**30
                save(
                    W / f"{i}.meta",
                    dict(
                        origin=[win.col_off, win.row_off], transform=list(src.transform)
                    ),
                )
                np.save(path, raw)
                print(i, raw.shape, flush=True)

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(tile, range(len(urls))))
    finally:
        proc.terminate()
        proc.join()


def surface(d):
    x, y, X, Y = d["bounds"]
    t = a.Affine(3, 0, x, 0, -3, Y)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, "float32")
    for i, v in enumerate(d["windows"]):
        meta = read(W / f"{i}.meta")
        l, h = meta["origin"]
        c, r, w, f = v["window"]
        raw = np.load(W / f"{i}.npy", mmap_mode="r")[
            r - h : r - h + f, c - l : c - l + w
        ]
        layer = np.full_like(z, np.nan)
        e.reproject(
            raw,
            layer,
            src_transform=a.Affine(*meta["transform"]) * a.Affine.translation(c, r),
            src_crs=v["crs"],
            dst_transform=t,
            dst_crs=d["epsg"],
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=e.Resampling.bilinear,
        )
        np.copyto(z, layer, where=np.isnan(z))
    return z.astype(float), t


def replay():
    data = read(b.OUT / "comparison.json")
    keys = [data["best"], data["best"] + "+43169529101010000"]
    deck = {
        r["snowrecon_id"]: r for r in read(e.DOC / "owner-blocks/layouts.json")["rows"]
    }
    out = {}
    for name, dem in [("published_window", OLD), ("comparison_window", NEW)]:
        z, t = surface(dem)
        for k in keys:
            guard()
            r = deck["MB-" + k.replace("+", "-")]
            assert r["floor_m"] == b.FLOOR
            _, p, _ = a.route.project(r)
            win = (
                a.rio.windows.from_bounds(*p.buffer(12).bounds, t)
                .round_offsets()
                .round_lengths()
            )
            grid = (z[win.toslices()].copy(), a.rio.windows.transform(win, t))
            result = a.analyse(dict(r, rule="R0"), grid)
            out.setdefault(k, {})[name] = {
                key: result[key]
                for key in ("return_m", "steep_max_run_m", "vertical_m")
            }
            print(k, name, out[k][name], flush=True)
    save(
        b.OUT / "window-check.json",
        dict(
            checks=out,
            windows={"published_window": OLD, "comparison_window": NEW},
            start_free=read(W / "start"),
            end_free=guard(),
            bytes_reserved=int((W / "bytes").read_text()),
            limit=n.LIMIT,
        ),
    )


if __name__ == "__main__":
    fetch()
    replay()
