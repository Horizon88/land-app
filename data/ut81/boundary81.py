from audit import lots
from geometry81 import *

edges.W = lots.WORK = W


def run():
    lots.areas()
    lots.fee("UT")
    lots.ski()
    for name in lots.SERVICES:
        lots.local_layer(name)
    lots.budget = lambda: int((W / "bytes").read_text())
    jobs = []
    for c in ["Weber", "Iron"]:
        jobs.extend([(("UT", c + "|" + i), g) for i, g in geometries(c, []).items()])
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lots.one, jobs))
    out = {}
    for (s, k), p in jobs:
        r = read(lots.stem(s, k))
        out[k] = {
            a: r.get(a)
            for a in [
                "neighbours",
                "neighbour_errors",
                "boundary_ok",
                "boundaries",
                "ski_gap_m",
                "land",
            ]
        }
    save("boundary", out)


if __name__ == "__main__":
    run()
