"""Continue Run 140 in 200-pair blocks. No snow, clearance, or pitch waivers."""

from snowrecon_b71_r17_roads import *


def caps(k):
    setup17()
    a = prior()["towns"][k]
    old = prior15()["towns"][k]
    todo = {old["pool"][int(j)][0] for j, t in a["pool"].items() if t[1] == "unresolved (search cap)"}
    for q in read(W / ("cases" + k))["queue"]:
        h = q["shape"]
        if h not in todo:
            continue
        todo.remove(h)
        dest = R / ("cap" + h)
        if dest.exists():
            continue
        g = geom15(k, q)
        src = v.source(g, q["keys"])
        with patch.object(v.m.lidar, "resample", v.r3.masked), patch.object(v.m.free, "CAP", 3000):
            fit = v.m.fit(g, src)
        assert fit["fit_count"] > 1000
        lines = fit.pop("lines")
        batches = []
        for i in range(1000, len(lines), 200):
            block = lines[i : i + 200]
            bases = [snow(line["line"][0], line["base_m"], False) for line in block]
            valid = [j for j, t in enumerate(bases) if t["live"] == "pass"]
            trials = n.native.trial(g, src, [block[j] for j in valid], False, 32654) if valid else []
            candidates = []
            for j, t in zip(valid, trials):
                if t["status"] == "road pending":
                    candidates.append(
                        dict(
                            index=i + j,
                            median=t["median"],
                            p25=t["p25"],
                            votes=t["votes"],
                            snow=t["base"],
                            road=n.road.nearest(t["base"]["point"]),
                        )
                    )
            batches.append(
                dict(
                    start=i,
                    count=len(block),
                    snow=[t["cm"] for t in bases],
                    tested=len(valid),
                    candidates=candidates,
                    states=Counter(t["status"] for t in trials),
                )
            )
        write(dest, dict(fit, batches=batches, k=k, group=q["group"]))
        print(k, h[:8], len(lines), sum(len(b["candidates"]) for b in batches), flush=True)
    assert not todo


if __name__ == "__main__":
    prior()
    prior15()
    with mp.get_context("fork").Pool(2) as pool:
        pool.map(caps, ["02204", "03301"])
