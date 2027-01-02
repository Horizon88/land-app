from recovery119 import disk, read, Path
from corners117 import cached, cal, grid, transform, sh
from collections import Counter
from functools import lru_cache

from forest117 import gate, rasterio, np, geometry_mask
from rasterio.merge import merge
from contextlib import ExitStack


@lru_cache(None)
def windows():
    out = []
    for path in sorted(Path(".west/d74").glob("*UT-*.tif")):
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() == 32612 and ds.res == (10, 10):
                out.append((path, sh.box(*ds.bounds)))
    return out


def estimate(g):
    paths = [path for path, bounds in windows() if bounds.intersects(g)]
    if not paths:
        return dict(reason="missing_cache · no complete 10 m window")
    with ExitStack() as stack:
        sources = [stack.enter_context(rasterio.open(p)) for p in paths]
        z, t = merge(
            sources,
            bounds=g.buffer(35).bounds,
            res=10,
            target_aligned_pixels=True,
            dtype="float64",
            nodata=np.nan,
        )
    mask = geometry_mask([g], z[0].shape, t, invert=True)
    pix = z[0][mask]
    if not len(pix) or not np.isfinite(pix).all():
        return dict(
            reason="missing_cache · incomplete 10 m coverage",
            missing=int(np.isnan(pix).sum()),
        )
    path = next(gate.paths(z[0], t, footprint=g), None)
    drop = path["drop_m"] if path else 0
    return dict(
        proxy_m=drop,
        r_median_m=cal["median"] * drop,
        r_p90_m=cal["p90"] * drop,
        high_m=float(pix.max()),
        low_m=float(pix.min()),
        windows=[p.name for p in paths],
    )


def check():
    assert disk.load("calibration") == read("data/ut117/calibration.json")
    bank = lru_cache(None)(cached)
    out = {}
    for key, f in disk.load("ut").items():
        c, i = key.split("|")
        g = bank(c)[i]
        center = transform(grid.inv, g).centroid
        assert (
            abs(center.x - f["centroid"][1]) + abs(center.y - f["centroid"][0]) < 1e-8
        )
        out[key] = estimate(g)
    disk.save("terrain", out)
    print(Counter(r.get("reason", "ok") for r in out.values()))
    print([(k, v["r_p90_m"]) for k, v in out.items() if v.get("r_p90_m", 0) >= 130])
    weber = bank("Weber")
    legacy = read(".west/d74/UT.geo.gz")
    availability = {}
    for r in read("data/ut117/corners.json"):
        if r["block"] not in ("B04", "B05"):
            continue
        for i, v in r["cuts"].items():
            availability[i] = dict(
                in_d74=("Weber|" + i in legacy),
                raw_cached_m2=weber[i].area if i in weber else None,
                prior_retained_m2=v["remaining_m2"],
            )
    disk.save("coverage", availability)


if __name__ == "__main__":
    check()
    disk.cleanup("terrain")
