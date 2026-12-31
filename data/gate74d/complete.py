"""Use the merged #567 accelerator to finish S3 beyond the sampled parcel probes."""

from scan import *
import ctypes


@lru_cache(None)
def native():
    engine = ctypes.CDLL(str(WORK / "scan.so"))
    ptr = ctypes.c_void_p
    num = ctypes.c_int
    engine.scan.argtypes = [ptr, num, num, ctypes.c_double, ptr, ptr, ptr]
    engine.upper74.argtypes = [ptr, num, num, num, ptr]
    engine.scan.restype = engine.upper74.restype = None
    return engine


def complete(path):
    s = path.name.split("-")[1]
    out = path.with_suffix(".lines.gz")
    if out.exists():
        return
    if not read(path.with_suffix(".summary")).get("status") == "screened":
        return
    fits, tree = seeds(s)
    with rasterio.open(path) as ds:
        z = ds.read(1)
        t = ds.transform
    assert z.dtype == "float32" and z.shape == (1000, 1000)
    links = np.full(z.shape, -1, np.int32)
    sink = np.full_like(links, -1)
    stats = np.zeros(3, np.int32)
    engine = native()
    engine.scan(
        z.ctypes.data,
        1000,
        1000,
        150 / CAL["p90"],
        links.ctypes.data,
        sink.ctypes.data,
        stats.ctypes.data,
    )
    loc = np.flatnonzero(sink >= 0)
    y, x = np.divmod(loc, 1000)
    ids = loc[(x >= 100) & (x < 900) & (y >= 100) & (y < 900)]
    ids = ids[np.argsort(-(z.flat[ids] - z.flat[sink.flat[ids]]), kind="stable")]
    peaks = np.empty(2)
    winners = {}
    if len(ids):
        _, idx = tree.query(gate.rt.coords(t, ids, z.shape))
        for i, j in zip(ids, idx):
            end = int(sink.flat[i])
            if end in winners:
                continue
            engine.upper74(z.ctypes.data, 1000, 1000, int(i), peaks.ctypes.data)
            f = fits[j]
            if peaks[1] < 50 or peaks[0] - f["floor_m"] < 150:
                continue
            cells = gate.rt.follow(links.ravel(), int(i))
            assert cells[-1] == end
            drop = float(z.flat[i]) - float(z.flat[end])
            winners[end] = dict(
                cells=cells,
                drop_m=drop,
                bottom_m=float(z.flat[end]),
                upper_m=float(peaks[1]),
                high_m=float(peaks[0]),
                node=[f["x"], f["y"]],
                floor_m=f["floor_m"],
                rank_m=gate.shortlist(drop, CAL)["rank_m"],
            )
    dump(out, list(winners.values()))
    print(path.name, len(winners), flush=True)


if __name__ == "__main__":
    from multiprocessing import get_context

    with get_context("spawn").Pool(2) as pool:
        list(pool.imap_unordered(complete, sorted(WORK.glob("locked-*.tif"))))
