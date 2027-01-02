"""Compare the native elevation range on the four additions with the prior endpoints."""

from native124 import *


def run():
    a = m.load("union")
    x, _, _, y = a["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(folder / "block.npy", mmap_mode="r")
    selected = {i for v in m.load("layouts") if v["shortlist"] for i in v["lots"]}
    out = {}
    for i in sorted(selected):
        g = f.sh.geometry.shape(m.load("cuts")[i]["geometry"])
        mask = geometry_mask([g], z.shape, t, invert=True)
        cells = z[mask]
        assert np.isfinite(cells).all()
        out[i] = dict(
            min_m=float(cells.min()),
            max_m=float(cells.max()),
            above_start=int((cells > iron["heights"][0]).sum()),
            below_end=int((cells < iron["heights"][1]).sum()),
        )
    print(out)
    m.save("relief", out)


if __name__ == "__main__":
    run()
