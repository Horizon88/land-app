"""Private D8 traversal, uncut S3 terrain and one leader per downhill terminal."""

from terrain91 import *
import complete
from multiprocessing import get_context


def search(r):
    i = r["order"]
    dst = W / f"region-{i}.gz"
    if dst.exists():
        return
    meta = archive["windows"][i]
    p = sh.from_wkb((W / f"union-{i}.wkb").read_bytes())
    assert private.source_hash(p) == meta["source_sha256"]
    result = dict(
        index=i,
        area=region(r),
        source_sha256=meta["source_sha256"],
        origins=0,
        s2=0,
        s3=0,
        leaders=[],
        shortfalls={},
    )
    if p.is_empty:
        write(dst, dict(result, status="empty private input"))
        return
    path = tile(r)
    if not path.exists():
        print("missing", i, flush=True)
        return
    with rasterio.open(path) as ds:
        z = ds.read(1, masked=True).filled(np.nan)
        t = ds.transform
        assert (
            z.shape == (1000, 1000)
            and z.dtype == np.float32
            and ds.crs.to_epsg() == 32611
            and max(abs(a - b) for a, b in zip(ds.bounds, square(r).bounds)) < 0.001
        )
    assert np.isfinite(z).all()
    result.update(
        dem_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), status="screened"
    )
    fits, tree = scan.seeds("NV")
    winners = {}
    peak = np.empty(2)
    engine = complete.native()
    for a in private.paths(
        z.astype(float), t, private=p, source_sha256=meta["source_sha256"]
    ):
        top = a["cells"][0]
        y, x = divmod(top, 1000)
        if not (100 <= x < 900 and 100 <= y < 900):
            continue
        result["origins"] += 1
        score = gate.shortlist(a["drop_m"], scan.CAL)
        if not score["keep"]:
            result["shortfalls"].setdefault("below_proxy_m", a["drop_m"])
            continue
        result["s2"] += 1
        _, j = tree.query(t * (x + 0.5, y + 0.5))
        f = fits[j]
        engine.upper74(z.ctypes.data, 1000, 1000, top, peak.ctypes.data)
        if peak[1] < 50 or peak[0] - f["floor_m"] < 150:
            result["shortfalls"].setdefault(
                "upper",
                dict(
                    high_m=peak[0],
                    upper_m=peak[1],
                    provisional_floor_m=f["floor_m"],
                    drop_m=a["drop_m"],
                ),
            )
            continue
        result["s3"] += 1
        end = a["cells"][-1]
        if end in winners:
            continue
        line = sh.LineString(gate.rt.coords(t, a["cells"], z.shape))
        assert p.covers(line)
        winners[end] = dict(
            **a,
            **score,
            index=i,
            high_m=peak[0],
            upper_m=peak[1],
            provisional_floor_m=f["floor_m"],
            node=[f["x"], f["y"]],
        )
    result["leaders"] = list(winners.values())
    write(dst, result)
    print(
        i,
        region(r),
        result["origins"],
        result["s2"],
        result["s3"],
        len(winners),
        flush=True,
    )
    if path.parent == W:
        path.unlink()


if __name__ == "__main__":
    with get_context("spawn").Pool(2) as pool:
        list(pool.imap_unordered(search, queue))
