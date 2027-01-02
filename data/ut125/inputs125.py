"""Rebuild evaluator inputs from the serial native mosaic on each layout grid."""

from lane125 import *
import snowrecon_search_gate2 as gate
import numpy as np
from rasterio.warp import reproject, Resampling


def run_all():
    meta = m.load("union")
    assert meta == prior("union") and not meta["missing"]
    X, _, _, Y = meta["bounds"]
    arr = np.load(m.W / "union" / "block.npy", mmap_mode="r")
    out = m.load("inputs") if (m.D / "inputs.json").exists() else {}
    n = native.n
    evaluate = gate.us.evaluate
    for v in prior("layouts"):
        k = v["key"]
        if k in out:
            continue
        g = f.transform(f.grid.inv, f.sh.geometry.shape(v["geometry"]))
        x, l, r, y = [
            int(fn(b / 3)) * 3
            for fn, b in zip(
                (np.floor, np.floor, np.ceil, np.ceil),
                f.sh.geometry.shape(v["geometry"]).buffer(65).bounds,
            )
        ]
        z = arr[Y - y : Y - l, x - X : r - X]
        t = n.from_origin(x, y, 1, 1)
        t3 = t * native.b.rt.Affine.scale(3)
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
        captured = {}

        def capture(data):
            captured.update(data)
            return evaluate(data)

        job = dict(
            n.nw.n.row(k, g),
            rule="R0",
            floor_m=v["fit"]["floor_m"],
            road_m={**prior("results"), **m.load("results")}[k]["endpoints"]["longest"][
                "road_m"
            ],
        )
        with patch.object(gate.us, "evaluate", capture):
            a = n.nw.a.analyse(job, (a.astype(float), t3))
        assert captured and captured["return_15_25_m"] == a["return_m"]
        out[k] = dict(
            inputs=captured,
            cat=a["cat"]["polyline"] if a["cat"] else [],
            descent=a["return_line"]["polyline"],
            days=a["days"],
        )
        print(k, a["days"], a["return_m"], flush=True)
        m.save("inputs", out)


if __name__ == "__main__":
    run_all()
