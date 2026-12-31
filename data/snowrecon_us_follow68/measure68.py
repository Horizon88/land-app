"""Re-fit each exact union, then extend the #532 grid analysis to four and five lots."""

from pathlib import Path
import math, sys, hashlib
import numpy as np
from measure66 import private, roads, approved, e, nw, sh, n, WORK, read, save, D

OUT = Path(__file__).parent
TEMP = WORK.parent / "follow68"
RANKS = (356, 370, 396)


def refit(r):
    ledger = read(D / f"{r}.json")
    raw = private(r)
    result = {}
    for k, v in ledger["layouts"].items():
        ids = k.split("+")
        assert (
            1 <= len(ids) <= 5 and len({ledger["lots"][i]["block"] for i in ids}) == 1
        )
        g = sh.union_all([raw[i] for i in ids])
        f = nw.snow(g)
        assert f == v["fit"], k
        result[k] = (g, f)
    return result


def run(r, part=0, count=1):
    fits = refit(r)
    approved(r)
    folder = WORK / f"compare{r}"
    meta = read(folder / "block.info")
    assert meta == read(D / f"{r}-grid.json")["meta"]
    z = np.load(folder / "block.npy", mmap_mode="r")
    assert hashlib.sha256(z).hexdigest() == meta["sha256"]
    x, _, _, y = meta["bounds"]
    t = e.a.Affine(1, 0, x, 0, -1, y)
    road = roads(sh.union_all(list(private(r).values())))
    prior = read(D / "outcomes.json")[str(r)]
    keys = [k for k in fits if k.count("+") >= 3]
    for k in keys[part::count]:
        g, f = fits[k]
        if f["floor_m"] is None:
            continue
        assert g.geom_type == "Polygon" and prior[k]["status"].startswith("reserve")
        path = TEMP / k
        if path.exists():
            continue
        epsg, p, _ = e.a.route.project(n.row(k, g))
        assert epsg == meta["epsg"]
        l, b, h, j = p.buffer(15).bounds
        col = max(0, 3 * math.floor((l - x) / 3))
        row = max(0, 3 * math.floor((y - j) / 3))
        sub = z[row : 3 * math.ceil((y - b) / 3), col : 3 * math.ceil((h - x) / 3)]
        out = nw.measure(folder, k, g, sub, t * e.a.Affine.translation(col, row), road)
        assert out["fit"] == f and not out["missing"]
        out["clear"] = {j: a["clear"] for j, a in out.pop("routes").items()}
        save(path, out)
        print(k, out["return_m"], out["assessment"], flush=True)


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
