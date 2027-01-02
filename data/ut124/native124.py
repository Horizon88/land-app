from lane124 import *
import native121 as nt, numpy as np, math
from rasterio.features import geometry_mask
from contextlib import contextmanager

n, b = nt.n, nt.b
folder = m.W / "union"


def acquire():
    rows = m.load("layouts")
    g = f.sh.union_all(
        [f.sh.geometry.shape(r["geometry"]) for r in rows if r["shortlist"]]
    )
    pool = nt.Serial()
    urls = list(
        dict.fromkeys(w["url"] for w in old["dem"]["windows"] if w.get("added_3m"))
    )
    log = []
    with nt.tiles(dict(cached_bytes=0)) as raw:

        def window(url, a, z):
            if not log or log[-1]["url"] != url:
                if log:
                    log[-1]["used"] = m.stamp()
                log.append(dict(url=url, start=m.stamp()))
            path = raw(url, a, z)
            if len(log) > 1 and "deleted" not in log[-2]:
                assert not (m.W / log[-2]["url"].split("/")[-1]).exists()
                log[-2]["deleted"] = m.stamp()
            log[-1]["fetched"] = m.stamp()
            m.save("tiles", log)
            return path

        with patch.object(n.mosaic, "window", window):
            n.mosaic.acquire("union", g, urls, pool, 32612)
        log[-1]["used"] = m.stamp()
    assert not (m.W / log[-1]["url"].split("/")[-1]).exists()
    log[-1]["deleted"] = m.stamp()
    m.save("tiles", log)
    m.save("union", read(folder / "block.info"))


def crop(i, p, urls, pool, epsg):
    meta = m.load("union")
    X, _, _, Y = meta["bounds"]
    arr = np.load(folder / "block.npy", mmap_mode="r")
    x, l, r, y = [
        int(fn(v / 3)) * 3
        for fn, v in zip(
            (math.floor, math.floor, math.ceil, math.ceil), p.buffer(65).bounds
        )
    ]
    z = arr[Y - y : Y - l, x - X : r - X]
    t = n.from_origin(x, y, 1, 1)
    mask = geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    d = m.W / i
    d.mkdir(exist_ok=True)
    n.mosaic.save(
        d / "block.info",
        dict(
            epsg=epsg,
            bounds=[x, l, r, y],
            required=int(mask.sum()),
            missing=int(np.isnan(z[mask]).sum()),
        ),
    )
    np.save(d / "block.npy", z)


def measure():
    results = m.load("results") if (m.D / "results.json").exists() else {}
    for row in m.load("layouts"):
        k = row["key"]
        if not row["shortlist"] or k in results:
            continue
        rec = {}

        def capture(*args, **kw):
            rec["endpoints"] = stops(*args, **kw)
            return rec["endpoints"]

        stops = b.stops
        with patch.object(n.mosaic, "acquire", crop), patch.object(
            b, "stops", capture
        ), patch.object(b, "ThreadPoolExecutor", nt.Serial):
            rec.update(b.measure(k, f.sh.geometry.shape(row["geometry"])))
        if "endpoints" in rec:
            assert rec["fit"] == row["fit"]
            print(k, rec["endpoints"]["longest"], rec["days"], flush=True)
        results[k] = rec
        m.save("results", results)


if __name__ == "__main__":
    with live(), patch.object(nt, "m", m), patch.object(nt.prev, "m", m), patch.object(
        n.lidar, "get", requests.get
    ), patch.object(n.lidar, "W", m.W), patch.object(n.mosaic, "W", m.W), patch.object(
        b, "W", m.W
    ), patch.object(
        n.measure, "roadfile", nt.prev.roadfile
    ):
        if not (folder / "block.npy").exists():
            acquire()
        measure()
