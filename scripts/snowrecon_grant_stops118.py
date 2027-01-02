"""Direct, unwarped 1 m source windows and #689 endpoint search."""

from snowrecon_front117 import m, patch
from snowrecon_grant_native118 import (
    W,
    D,
    read,
    save,
    geom,
    utm,
    transform,
    Transformer,
    sh,
    np,
    rio,
    geometry_mask,
)
from snowrecon_stops110 import route_grid, stops
import rasterio.warp


def measure():
    rows = read(D / "tnm.json")[:6]
    layouts = read(D / "layouts.json")[:6]
    inv = Transformer.from_crs(26911, 4326, always_xy=True).transform
    ps = [transform(utm, geom(r["lots"])) for r in rows]
    save(
        W / "shapes",
        {str(i): sh.geometry.mapping(transform(inv, p)) for i, p in enumerate(ps)},
    )
    with patch.object(m.b, "W", W):
        m.b.travel()
    trips = read(W / "travel")
    out = []
    for i, (r, p, row) in enumerate(zip(rows, ps, layouts)):
        assert row["lots"] == r["lots"] and row["fit"]["status"] == "qualified"
        good = [x for x in r["products"] if x["valid"] and x["valid"] == x["cells"]]
        if not good:
            out.append(dict(lots=r["lots"], status="incomplete native coverage"))
            continue
        (source,) = good
        # All six footprints share the same source. Lock the analysis grid
        # to the union window so adding a lot cannot shift the 3 m lattice.
        anchor = next(
            j
            for j, x in enumerate(rows)
            if set(x["lots"]) == set().union(*(y["lots"] for y in rows))
        )
        assert ps[anchor].buffer(0.001).covers(p)
        (file,) = W.glob(f"{anchor}-*.npz")
        grid = np.load(file)
        z = grid["z"]
        t = rio.Affine(*grid["affine"])
        with rio.open(W / source["url"].split("/")[-1]) as src:
            win = rio.features.geometry_window(src, [ps[anchor]], pad_x=8, pad_y=8)
            assert src.window_transform(win) == t and np.array_equal(
                src.read(1, window=win, masked=True).filled(np.nan), z, equal_nan=True
            )
        assert np.isfinite(
            z[geometry_mask([p.buffer(5)], z.shape, t, invert=True)]
        ).all()
        k = str(i)
        job = m.f.n.row(k, transform(inv, p))
        opt = dict(row, travel_km=trips[k])

        def local(*args, **kw):
            kw.update(src_crs=26911, dst_crs=26911)
            return rasterio.warp.reproject(*args, **kw)

        with patch.multiple(
            m.sweep,
            W=W,
            window=lambda _: (z, t, job, p, inv),
            options={k: opt},
            reproject=local,
        ):
            res = m.sweep.screen(i, k)
        floor = row["fit"]["floor_m"]
        a, b = route_grid(z, t, 26911)
        roads = m.f.n.roads(sh.geometry.shape(job["geometry"]), job["lon"])
        control = stops(a, b, p, roads, floor)
        assert (
            control["above_within"] == res["above_within"] == 0
            and res["longest"]["drop_m"] < 145
        )
        res.update(
            source=source["url"],
            valid=source["valid"],
            transform=list(t)[:6],
            relief_m=control["relief_m"],
            vertical_m=control["vertical_m"],
            start_margin_m=res["longest"]["start_m"] - floor,
            short_m=150 - res["longest"]["drop_m"],
            status="return_short",
        )
        print(row["lots"], res["longest"], res["start_margin_m"], flush=True)
        out.append(res)
    save(D / "measured.json", out)


if __name__ == "__main__":
    measure()
