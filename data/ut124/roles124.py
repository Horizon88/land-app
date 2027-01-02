"""Recover the selected descent on the measured grid and audit added-lot use."""

import snowrecon_sweep109 as sweep
from native124 import *
from fit124 import fit
from rasterio.warp import reproject, Resampling


def trace(k, g, row):
    x, l, r, y = row["grid"]["bounds"]
    X, _, _, Y = m.load("union")["bounds"]
    z = np.load(folder / "block.npy", mmap_mode="r")[Y - y : Y - l, x - X : r - X]
    t = n.from_origin(x, y, 1, 1)
    t3 = t * b.rt.Affine.scale(3)
    a = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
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
    data = {}
    original = sweep.highest

    def capture(*args):
        start, parent = original(*args)
        data["parent"] = parent
        return start, parent

    _, p, _ = b.rt.project(n.nw.n.row(k, f.transform(f.grid.inv, g)))
    with patch.object(sweep, "highest", capture):
        b.stops(a.astype(float), t3, p)
    stop = row["endpoints"]["longest"]
    j = stop["cell"]
    pts = []
    while j >= 0:
        pts.append(b.rt.coords(t3, j, a.shape))
        j = data["parent"][j]
    assert float(a.flat[stop["cell"]]) + stop["return_m"] == stop["start_m"]
    return f.sh.LineString(pts)


def run():
    results = m.load("results")
    geos = {i: f.sh.geometry.shape(v["geometry"]) for i, v in m.load("cuts").items()}
    trips = []
    out = {}
    for v in m.load("layouts"):
        k = v["key"]
        g = f.sh.geometry.shape(v["geometry"])
        trips.append([k, None, None, f.sh.geometry.mapping(f.transform(f.grid.inv, g))])
        if k not in results or "endpoints" not in results[k]:
            continue
        row = results[k]
        anchor = results["IR01"]
        path = trace(k, g, row)
        lengths = {i: path.intersection(geos[i]).length for i in v["lots"]}
        keep = [ids[0]]
        roles = {}
        for i in v["lots"][1:]:
            why = role(
                lengths[i],
                anchor["endpoints"]["longest"]["road_m"],
                row["endpoints"]["longest"]["road_m"],
                anchor["days"],
                row["days"],
            )
            roles[i] = why
            if why != "centroid_only":
                keep.append(i)
        own = fit(f.sh.union_all([geos[i] for i in keep]))
        out[k] = dict(
            return_path=f.sh.geometry.mapping(path),
            lengths=lengths,
            roles=roles,
            guarded=own,
            margin_m=row["endpoints"]["longest"]["start_m"] - own["floor_m"],
        )
        print(k, roles, out[k]["margin_m"], flush=True)
    m.save("roles", out)
    data = f.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut124", trips)]
    )
    m.save("travel", {k: f.travel(data, k) for k, *_ in trips})


if __name__ == "__main__":
    with live():
        run()
