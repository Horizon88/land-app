"""Replay the same native grid with sustained cells removed from cat edges."""

from native92 import *


def alternate(key):
    f = stem(key)
    initial = read(f.with_suffix(".lidar"))
    p = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
    folder = W / f.stem
    lidar.W = mosaic.W = measure.W = W
    urls = [w["url"] for w in initial["grid"]["windows"]]
    with ThreadPoolExecutor(3) as pool:
        mosaic.acquire(f.stem, p, urls, pool, epsg=32612)
    assert read(folder / "block.info") == initial["grid"]
    nw = n.nw
    route = nw.a.route
    ascent = route.ascent
    runs = route.terrain.steep_runs
    blocked = None

    def remember(*args, **kw):
        nonlocal blocked
        length, blocked = runs(*args, **kw)
        return length, blocked

    def avoid(edges, z, start, end, limit):
        a, b, _, _ = edges
        # Include both side cells of every diagonal, then verify all touched cells.
        good = ~(blocked.flat[a] | blocked.flat[b])
        d = (b - a) % z.shape[1]
        dx = np.where(d == z.shape[1] - 1, -1, d)
        good &= ~(blocked.flat[a + dx] | blocked.flat[b - dx])
        return ascent(tuple(v[good] for v in edges), z, start, end, limit)

    x, _, _, y = initial["grid"]["bounds"]
    with patch.object(route.terrain, "steep_runs", remember), patch.object(
        route, "ascent", avoid
    ):
        v = nw.measure(
            folder,
            key[3:],
            transform(project(32612, 4326), p),
            np.load(folder / "block.npy", mmap_mode="r"),
            rasterio.transform.from_origin(x, y, 1, 1),
            measure.roads(p),
        )
    assert (
        v["return_m"] == initial["inputs"]["return_15_25_m"]
        and v["steep_max_run_m"] == initial["longest_m"]
    )
    print(key, {k: a["clear"] for k, a in v["routes"].items()}, flush=True)
    write(
        f.with_suffix(".avoid"),
        {k: a for k, a in v["routes"].items() if k in ["cat", "return"]},
    )
    shutil.rmtree(folder)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        alternate("UT|Summit|CD-2272+CD-728+CD-729")
