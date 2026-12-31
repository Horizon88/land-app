from lidar import *
import snowrecon_rank_nw as nw
from snowrecon_ut_blocks_finish import UT


def state(item):
    i, p = item
    path = W / f"{i}.ut"
    if path.exists():
        return
    d = get(
        UT + "/query",
        params=dict(
            f="json",
            where="1=1",
            inSR=32612,
            geometry=",".join(map(str, p.buffer(60).bounds)),
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
            outFields="PATH,TILE_INDEX",
            returnGeometry="false",
        ),
    ).json()
    assert not d.get("exceededTransferLimit")
    save(
        path,
        [
            v["attributes"]
            for v in d["features"]
            if "DEM" in str(v["attributes"]["PATH"]).upper()
        ],
    )


def acquire(i, p, urls, pool, epsg=32612):
    folder = W / str(i)
    folder.mkdir(exist_ok=True)
    x, b, r, y = [
        int(fn(v / 3)) * 3
        for fn, v in zip(
            (math.floor, math.floor, math.ceil, math.ceil), p.buffer(65).bounds
        )
    ]
    z = np.full((y - b, r - x), np.nan, dtype="float32")
    t = rasterio.transform.from_origin(x, y, 1, 1)
    required = geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    info = []
    for url in urls:
        if np.isfinite(z[required]).all():
            break
        path = window(url, 0, 131071)
        with rasterio.open(path) as ds:
            assert ds.crs.to_epsg() in (epsg - 5700, epsg) and ds.res == (1, 1)
            a, h = ds.transform.c, ds.transform.f
            assert max(abs(a - round(a)), abs(h - round(h))) < 0.001
            a = round(a)
            h = round(h)
            l = max(x, a)
            u = min(y, h)
            right = min(r, a + ds.width)
            low = max(b, h - ds.height)
            if right <= l or u <= low:
                continue
            win = rasterio.windows.Window(l - a, h - u, right - l, u - low)
            bh, bw = ds.block_shapes[0]
            todo = [
                span(ds, m, n)
                for m in range((l - a) // bw, (right - a - 1) // bw + 1)
                for n in range((h - u) // bh, (h - low - 1) // bh + 1)
            ]
        print(i, len(todo), sum(end - start + 1 for start, end in todo), flush=True)
        list(pool.map(lambda pair: window(url, *pair), todo))
        with rasterio.open(path) as ds:
            raw = ds.read(1, window=win, masked=True).filled(np.nan)
            dst = z[y - u : y - low, l - x : right - x]
            fill = np.isnan(dst) & np.isfinite(raw)
            dst[fill] = raw[fill]
            assert np.array_equal(dst[fill], raw[fill])
            info.append(
                dict(
                    url=url,
                    window=list(win.flatten()),
                    shape=list(raw.shape),
                    cells=int(fill.sum()),
                    native_sha256=sha256(raw[fill].tobytes()).hexdigest(),
                    identical=True,
                )
            )
    save(
        folder / "block.info",
        dict(
            epsg=epsg,
            bounds=[x, b, r, y],
            windows=info,
            required=int(required.sum()),
            missing=int(np.isnan(z[required]).sum()),
        ),
    )
    np.save(folder / "block.npy", z)


def run():
    g = candidates()
    with ThreadPoolExecutor(5) as pool:
        jobs1 = [pool.submit(state, (i, g[k])) for i, k in targets()]
        for i, k in targets():
            if (W / str(i) / "block.npy").exists():
                continue
            try:
                acquire(i, g[k], read(W / f"{i}.tiles"), pool)
            except Exception as e:
                print(i, type(e).__name__, str(e)[:95], flush=True)
        for j in jobs1:
            j.result()


if __name__ == "__main__":
    run()
