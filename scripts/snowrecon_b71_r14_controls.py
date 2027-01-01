"""Replay base surveys, prior single-gate discretion and disqualifying cross-slope."""

from snowrecon_b71_r14_discretion import *
import runpy

if __name__ == "__main__":
    init()
    xs = prev()["sites"]
    rows = {}
    for x in [xs[0], xs[-1]]:
        q = dict(k=K, group=x["group"], shape=x["id"])
        h, rd = test(dict(q, keys=v.tilekeys(geom(q))))
        assert x["road"]["m"] == rd[0]["m"]
        t = read(T / ("trial" + h))["votes"][rd[0]["index"]]
        assert t["drops"] == x["vote"]["drops"]
        rows[h] = [t["median"], rd[0]["m"]]
    assert 150 - rows[xs[-1]["id"]][0] == 0.4635334423620634
    assert rows[xs[0]["id"]] == [243.46110005610427, 411.703177909207]
    q = next(x for x in prev()["rows"] if x["shape"] == prev()["frontier"][0])
    checks = profile(q)
    assert checks["otherMisses"]["cross"] == 3.961632424146986 and q["margin"] == 0.08199247826877354
    while not (T / "parts15225").exists():
        time.sleep(4)
    runpy.run_module("snowrecon_b71_r13_controls", run_name="__main__")
    write(T / "checks14", dict(read(T / "controls13"), north=rows, closest=checks))
