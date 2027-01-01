"""Offline checks. Use separate processes for the Honshu and Hokkaido cache layouts."""

from snowrecon_b71_r7_scope import *
import os, sys


def previous():
    from snowrecon_b71_r6_native import replay, s, sh

    mesh = read(s.ROOT / "cells.json")
    rows = []
    for x in read(SOURCE)["cards"]:
        if x["outcome"] != "fail":
            continue
        lots = [v for v in x["lots"].values() if v["member"] and not v["stop"]]
        if "native" in x:
            native = replay([sh.geometry.shape(v["geometry"]) for v in lots])
            assert native["fit"] == x["native"]["fit"]
        else:
            actual = max(mesh[lots[0]["code"]][k][0] for k in x["snow"])
            assert 172 + 10.709340522994108 - actual == x["margin"]
        rows.append(x["margin"])
    assert len(rows) == 4
    print(rows)


def controls():
    import snowrecon_hok_b71 as h

    folder = Path(os.environ["SNOWRECON_SCRATCH"])
    for p in (Path.home() / ".cache/snowrecon/hok-b71-r6").glob("dem1a_png-17-1169*-4809*.png"):
        if not (folder / p.name).exists():
            (folder / p.name).symlink_to(p)
    d = h.controls()["native"]
    assert d["date"]["length_m"] == 322.8203834952186 and d["date"]["gain_m"] == 136.30673982238034
    assert d["hb"] == 120.2129897380309 and d["otaru"] == 179.4794851945877
    print(d)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        previous()
    else:
        controls()
        subprocess.run([sys.executable, __file__, "previous"], check=True)
