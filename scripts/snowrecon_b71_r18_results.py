"""One row per measured permitted component, all smaller subsets and trial evidence."""

from snowrecon_b71_r18_trials import *


def decide(q, d, rd, pools):
    h = q["shape"]
    k = q["k"]
    index = rd["best"]
    t = d["votes"][index]
    base = t["base"]
    assert base["live"] == "pass" and t["votes"] >= 12 and t["status"] == "road pending"
    assert tuple(base["point"]) == tuple(next(r["base"] for r in rd["roads"] if r["index"] == index))
    gap = max(0, 150 - t["median"], 135 - t["p25"])
    assert gap <= 5
    m = rd["distance"]
    verdict = (
        "unresolved (road)"
        if m is None
        else "survey pass" if m <= 1000 else "fail" if gap else "road review"
    )
    return dict(
        rd,
        verdict=verdict,
        group=eligible15(k, q),
        k=k,
        lift=d["lines"][index],
        base=base,
        median=t["median"],
        p25=t["p25"],
        votes=t["votes"],
        gap=gap,
        discretion=gap if verdict == "survey pass" else 0,
        travel=travel(base["point"], pools),
        replay=fingerprint(d),
    )


def assess(stage):
    setup18()
    pools = facilities()
    if stage == "original":
        jobs = read(B / "original")
        prefix = "trial"
        pre = {h: v for f in ("north", "older") for h, v in read(B / f)["rows"].items()}
    else:
        jobs = {
            q["shape"]: q
            for q in read(B / "jobs")
            if read(B / ("new" + q["shape"]))["verdict"] == "road pending"
        }
        prefix = "new"
        pre = {}
        with mp.get_context("fork").Pool(3) as pool:
            pool.map(smaller, subsets(jobs, "extraSubs"))
    sub = read(B / ("subsets" if stage == "original" else "extraSubs"))
    roots = set(jobs)
    for h, q in sub["subs"].items():
        if not q.get("reason"):
            d = read(B / ("sub" + h))
            q.update(compact(d), verdict=d["verdict"])
            if d["verdict"] == "road pending":
                jobs[h] = q
    rows = {}
    trials = {}
    for h, q in jobs.items():
        d = read(B / ((prefix if h in roots else "sub") + h))
        trials[h] = d
        if h not in pre:
            rows[h] = [dict(index=i, base=pt) for i, pt in points(d)]
    with patch.object(n.road, "ring", ring):
        more = prove18(rows) if rows else dict(rows={}, log=[])
    pre.update(more["rows"])
    out = {}
    for h, q in jobs.items():
        a = decide(q, trials[h], pre[h], pools)
        if h not in roots or stage != "original":
            assert replay15(q, trials[h]) == a["replay"]
        elif h in before()["measured"]:
            original = before()["measured"][h]
            assert all(a[k] == original[k] for k in ("group", "median", "p25", "votes", "lift"))
        out[h] = a
        print(q["k"], q["group"], a["verdict"], a["distance"], flush=True)
    write(B / ("results" + stage), dict(results=out, subsets=sub, roots=sorted(roots), log=more["log"]))


if __name__ == "__main__":
    assess(sys.argv[1])
