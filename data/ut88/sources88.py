import alternates72
from batch88 import *


def ladder():
    keys = list(base["backup"])
    shapes = {k: sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes()) for k in keys}
    with patch.object(alternates72, "pending", lambda: keys), patch.object(
        alternates72, "candidates", lambda: shapes
    ):
        write(W / "ladder", dict(alternates72.check(i) for i in range(len(keys))))


def wasatch(key):
    p = sh.from_wkb(stem(key).with_suffix(".wkb").read_bytes())
    url = next(u for u in products("UT", p) if "2013" in u)
    path = lidar.window(url, 0, 131071)
    x, b, r, y = base["options"][key]["lidar"]["grid"]["bounds"]
    with mosaic.rasterio.open(path) as ds:
        assert ds.crs.to_epsg() == 26912 and max(abs(v - 1) for v in ds.res) < 1e-7
        i = x - round(ds.transform.c)
        j = round(ds.transform.f) - y
        win = mosaic.rasterio.windows.Window(i, j, r - x, y - b)
        bh, bw = ds.block_shapes[0]
        todo = [
            mosaic.span(ds, a, h)
            for a in range(i // bw, (i + r - x - 1) // bw + 1)
            for h in range(j // bh, (j + y - b - 1) // bh + 1)
        ]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda z: lidar.window(url, *z), todo))
    with mosaic.rasterio.open(path) as ds:
        raw = ds.read(1, window=win, masked=True).filled(mosaic.np.nan)
        t = ds.window_transform(win)
        mask = mosaic.geometry_mask([p.buffer(5)], raw.shape, t, invert=True)
        info = dict(
            url=url,
            resolution=ds.res,
            transform=list(t),
            window=list(win.flatten()),
            required=int(mask.sum()),
            missing=int((~mosaic.np.isfinite(raw[mask])).sum()),
            sha256=lidar.sha256(raw.tobytes()).hexdigest(),
        )
        print(info, flush=True)
        write(stem(key).with_suffix(".alternate"), info)


def exact(key):
    info = read(stem(key).with_suffix(".alternate"))
    p = sh.from_wkb(stem(key).with_suffix(".wkb").read_bytes())
    with mosaic.rasterio.open(W / info["url"].split("/")[-1]) as ds:
        win = mosaic.rasterio.windows.Window(*info["window"])
        raw = ds.read(1, window=win, masked=True).filled(mosaic.np.nan)
        t = ds.window_transform(win)
        assert (
            list(t) == info["transform"]
            and info["sha256"] == lidar.sha256(raw.tobytes()).hexdigest()
        )
        assert not info["missing"] and mosaic.np.array_equal(
            raw, ds.read(1, window=win), equal_nan=True
        )
    folder = W / stem(key).stem
    folder.mkdir(exist_ok=True)
    try:
        write(
            folder / "block.info",
            dict(epsg=32612, bounds=base["options"][key]["lidar"]["grid"]["bounds"]),
        )
        mosaic.np.save(folder / "block.npy", raw)
        v = n.nw.measure(
            folder, key[3:], transform(project(32612, 4326), p), raw, t, n.roads(p)
        )
        assert (
            not v["missing"]
            and v["fit"]["floor_m"] == read(stem(key))["fit"]["floor_m"]
        )
        g = v["gates"]
        inputs = dict(
            drop=v["relief_m"],
            road_m=v["road_m"],
            steep_sustained=not g["steep"]["pass"],
            return_15_25_m=v["return_m"],
            transport=bool(v["routes"]["cat"]["line"]),
            vert_above_floor_m=g["floor"]["value"],
            ski_ac_above_floor=g["floor"]["ski_ac"],
            models={gate.us.CFG["active"]: dict(days_without_refill=v["days"])},
        )
        assert gate.us.evaluate(inputs)["gates"] == g
        grid = dict(
            epsg=26912,
            windows=[dict(info, identical=True)],
            required=info["required"],
            missing=0,
        )
        write(
            stem(key).with_suffix(".exact"),
            dict(
                grid=grid,
                inputs=inputs,
                gates=g,
                steep_pct=v["steep_pct"],
                longest_m=v["steep_max_run_m"],
                exposure=v["exposure"],
                safe={a: b["clear"] for a, b in v["routes"].items()},
            ),
        )
        print(key, inputs, flush=True)
    finally:
        shutil.rmtree(folder)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guarded):
        ladder()
        for k in base["backup"]:
            wasatch(k)
            exact(k)
