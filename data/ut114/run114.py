"""Replay one footprint at a time from aligned USGS native pixels."""

from grid114 import *
from queue113 import inventory
import hashlib
from rasterio.features import geometry_mask


def replay(anchor):
    meta = read(D / (anchor + "-grid.json"))
    assert not meta["missing"] and all(v["identical"] for v in meta["windows"])
    x, _, _, y = meta["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(W / anchor / "block.npy", mmap_mode="r")
    a = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    t3 = t * rt.Affine.scale(3)
    reproject(
        z,
        a,
        src_transform=t,
        dst_transform=t3,
        src_crs=32612,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    lots = {i: sh.from_wkb(v) for i, v in read(W / anchor / "kept").items()}
    road = n.roads(transform(s.project(32612, 4326), sh.union_all(list(lots.values()))))
    pop = inventory()
    travel = read("data/snowrecon_us_blocks_ut_nv_id/travel.json")
    layouts = read("data/snowrecon_us_blocks_ut_nv_id/layouts.json")
    path = D / (anchor + "-stops.json")
    out = read(path) if path.exists() else {}
    for k in jobs()[anchor]:
        if k in out:
            continue
        ids = parts(k)
        p = sh.union_all([lots[i] for i in ids])
        g = transform(s.project(32612, 4326), p)
        fit = n.nw.snow(g)

        idx = geometry_mask([p], z.shape, t, invert=True)
        pixels = z[idx]
        assert np.isfinite(pixels).all()
        r = stops(a.astype(float), t3, p, road, fit["floor_m"])
        idset = "+".join(ids)
        prior = pop[k]["observations"][0]
        (old,) = layouts[idset]["fits"].values()
        near = r.pop("near")
        r.update(
            near_count=len(near),
            native_cells=len(pixels),
            sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),
            travel=travel[idset],
            fit=fit,
            prior=prior,
            prior_days=old["days"],
            prior_cat=old["cat_clear"],
            prior_return=old["return_clear"],
            prior_longest_steep_m=old["steep_max_run_m"],
        )
        out[k] = r
        write(path, out)
        print(len(out), r["longest_m"], r["above_within"], r["inside"], flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for key in sys.argv[1:]:
            replay(key)
