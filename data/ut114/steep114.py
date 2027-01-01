"""Native footprint statistics. Prior routes do not certify a new path."""

from grid114 import *
from rasterio.features import geometry_mask


def run():
    result = {}
    for group, keys in jobs().items():
        folder = W / group
        x, _, _, y = read(folder / "block.info")["bounds"]
        t = n.from_origin(x, y, 1, 1)
        z = np.load(folder / "block.npy", mmap_mode="r")
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z))))
        lots = {i: sh.from_wkb(v) for i, v in read(folder / "kept").items()}
        stops = read(D / (group + "-stops.json"))
        for k in keys:
            p = sh.union_all([lots[i] for i in parts(k)])
            m = geometry_mask([p], z.shape, t, invert=True)
            high = float(z[m].max())
            assert np.isfinite(slope[m]).all()
            result[k] = dict(
                steep_pct=float((slope[m] > 35).mean() * 100),
                high_m=high,
                vertical_m=high - stops[k]["fit"]["floor_m"],
            )
    write(D / "native.json", result)


if __name__ == "__main__":
    run()
