"""Compare each adjoining parcel's road and gentle terrain in the existing native window only."""

from ruby92 import *


def run():
    x, _, _, y = site["lidar"]["grid"]["bounds"]
    t = rasterio.transform.from_origin(x, y, 1, 1)
    z = np.load(W / "ruby/block.npy", mmap_mode="r")
    slope = np.rad2deg(np.arctan(np.hypot(*np.gradient(z))))
    roads = measure78.roads(p)
    neighbours = read(W / "ops")["neighbours"]
    out = {}
    for c, i, _, g in getlots("NV", "NV", p.buffer(8).bounds):
        if i not in neighbours:
            continue
        cut = rf.geometry_mask([g], z.shape, t, invert=True) & np.isfinite(slope)
        out[i] = dict(
            sample_m2=int(cut.sum()),
            gentle_m2=int((cut & (slope < 15)).sum()),
            road_m=g.distance(roads),
        )
    assert set(out) == set(neighbours)
    write(W / "adjacent", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
