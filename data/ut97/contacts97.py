from native92 import *
from summit97 import ids


def run():
    geo = {"UT|Summit|" + k: sh.from_wkb(h) for k, h in read(W / "geo97").items()}
    write(W / "anchors.gz", {k: v.wkb_hex for k, v in geo.items()})
    lots.WORK = edges.W = W
    areas()
    lots.ski()
    lots.fee("UT")
    with patch.object(compare, "W", Path(".west/ut71")), patch.object(
        lots, "budget", win.budget
    ):
        for name in lots.SERVICES:
            lots.local_layer(name)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lots.one, [(("UT", k[3:]), p) for k, p in geo.items()]))
    write(W / "extras", {})


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
