"""Replace each coarse gap with observed extrema and a native trial."""

from snowrecon_b71_r19_void import *


def bounds():
    setup19()
    out = {}
    for q in cases("coarse gap"):
        g = geom15(q["k"], q)
        a, tf = v.source(g, q["keys"])[:2]
        mask = geometry_mask([core.to_metres(g, 3857)], a.shape, tf, invert=True, all_touched=True)
        values = a[mask]
        valid = values[np.isfinite(values)]
        item = dict(
            keys=q["keys"],
            pixels=len(values),
            valid=len(valid),
            minimum=float(valid.min()),
            maximum=float(valid.max()),
            observed=float(np.ptp(valid)),
        )
        if len(valid) < len(values):
            item["avoid"] = search(q)
            assert not any(t.get("safe") for t in item["avoid"]["parts"])
        out[q["shape"]] = item
        print(q["shape"][:7], item["observed"], item["pixels"] - item["valid"], flush=True)
    write(C / "bounds", out)


if __name__ == "__main__":
    bounds()
