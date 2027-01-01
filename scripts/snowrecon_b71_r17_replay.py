"""Replay prior bases from frozen #668 geometry and native-only DEM."""

from snowrecon_b71_r17_roads import *


def one(q):
    h = q["shape"]
    f = R / ("test" + h)
    if f.exists():
        return
    d = test15(q["k"], q)
    assert d["verdict"] == "road pending"
    old = prior()["pending"].get(h)
    if old:
        assert points(d) == [(t["index"], t["base"]) for t in old["roads"]]
        t = d["votes"][old["roads"][0]["index"]]
        if old["group"] == [45832]:
            assert (t["median"], t["p25"], t["votes"]) == (186.21161417736135, 185.80530832330598, 16)
    write(f, d)


if __name__ == "__main__":
    setup17()
    orig = prior()["pending"]
    jobs = {}
    for k in [A, "05210", "06367"]:
        for q in read(W / ("cases" + k))["queue"]:
            h = q["shape"]
            if h in orig and q["row"] == orig[h]["row"]:
                jobs[h] = dict(q, k=k)
    assert len(jobs) == 156
    for x in orig.values():
        for t in x["smaller"]:
            if t.get("roads") and t["shape"] not in jobs:
                jobs[t["shape"]] = dict(t, k=x["k"])
    write(R / "jobs", jobs)
    with mp.get_context("fork").Pool(4) as pool:
        list(pool.imap_unordered(one, sorted(jobs.values(), key=lambda q: len(q["group"]))))
