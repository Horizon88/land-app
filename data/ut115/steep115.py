"""Compute native steep share in strips with a one-cell gradient halo."""

from check115 import *
from rasterio.features import geometry_mask


def measure():
    x, _, _, y = get("native")["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(W / "grid/block.npy", mmap_mode="r")
    lots = read(W / "kept")
    p = sh.union_all([sh.from_wkb(lots[i]) for i in get("gates")["lots"]])
    total = steep = 0
    for lo in range(1, len(z) - 1, 256):
        hi = min(lo + 256, len(z) - 1)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z[lo - 1 : hi + 1]))))[1:-1]
        mask = geometry_mask(
            [p], slope.shape, t * rt.Affine.translation(0, lo), invert=True
        )
        assert np.isfinite(slope[mask]).all()
        total += int(mask.sum())
        steep += int((slope[mask] > 35).sum())
    save("steep", dict(cells=total, steep=steep, pct=100 * steep / total))


if __name__ == "__main__":
    measure()
