"""Transfer Central Utah QL2 only after independent paired terrain controls."""

from coverage72 import check
from catalog72 import *
from measure import candidates, roads, nw, rasterio, np, sh, transform, inv


def test_control(ref, row):
    delta = {k: row[k] - ref[k] for k in ["vertical_m", "return_m"]}
    same = ref["gates"]["steep"]["pass"] == row["gates"]["steep"]["pass"]
    return dict(
        delta=delta,
        same_steep=same,
        accepted=same and all(abs(v) <= 0.5 for v in delta.values()),
    )


def run():
    g = candidates()
    controls = {}
    for i in (3, 14, 19):
        k = pending()[i]
        if i == 19 and not all(v["accepted"] for v in controls.values()):
            break
        p = g[k]
        folder = WORK / ("state" + str(i))
        m = check(i, p)
        assert not m["missing"]
        x, _, _, y = read(folder / "block.info")["bounds"]
        z = np.load(folder / "block.npy")
        r = nw.measure(
            folder,
            k,
            sh.make_valid(transform(inv, p)),
            z,
            rasterio.transform.from_origin(x, y, 1, 1),
            roads(p),
        )
        assert not r["missing"] and r["fit"] == read(D / "cards.json")[k]["fit"]
        save(folder / "result", r)
        if i != 19:
            ref = read(WORK / str(i) / "result")
            controls[k] = dict(
                **m,
                **test_control(ref, r),
                vertical_m=r["vertical_m"],
                return_m=r["return_m"],
                steep_max_run_m=r["steep_max_run_m"]
            )
            print(k, controls[k], flush=True)
        else:
            print(k, r["assessment"], r["return_m"], flush=True)
    save(OUT / "calibration.json", controls)


if __name__ == "__main__":
    run()
