"""Replay each road verdict and keep every smaller connected alternative."""

from snowrecon_b71_r18_roads import *


def sources():
    north = read(B / "north")["rows"]
    older = read(B / "older")["rows"]
    jobs = {q["shape"]: q for q in read(R / "allJobs") if q["shape"] in north}
    jobs.update(
        {q["shape"]: dict(q, k="05210") for q in read(W / "cases05210")["queue"] if q["shape"] in older}
    )
    assert len(jobs) == 35
    return jobs


def replay(q):
    h = q["shape"]
    k = q["k"]
    f = B / ("trial" + h)
    if f.exists():
        return
    d = test15(k, q)
    assert d["verdict"] == "road pending"
    proof = read(B / ("north" if k == "06322" else "older"))["rows"][h]
    assert {tuple(pt) for _, pt in points(d)} == {tuple(t["base"]) for t in proof["roads"]}
    write(f, d)


def subsets(jobs, dest="subsets"):
    subs = {}
    links = {}
    for h, q in jobs.items():
        k = q["k"]
        group = eligible15(k, q)
        links[h] = []
        for size in range(1, len(group)):
            for sub in combinations(group, size):
                for j, p in enumerate(sh.get_parts(union(k, sub))):
                    g = v.geo(p)
                    key = v.m.few.c.digest(g)
                    if key == h:
                        continue
                    links[h].append(key)
                    if key in jobs or key in subs:
                        continue
                    a = dict(
                        k=k,
                        shape=key,
                        group=list(sub),
                        piece=j,
                        area=p.area,
                        span=math.dist(p.bounds[:2], p.bounds[2:]),
                        keys=v.tilekeys(g),
                    )
                    if a["area"] < 6000 + 100 * math.pi or a["span"] < 300:
                        a["reason"] = "area or span bound"
                    elif not all(locate18(u).exists() for u in a["keys"]):
                        a["reason"] = "missing native keys"
                    subs[key] = a
    write(B / dest, dict(links=links, subs=subs))
    return [a for a in subs.values() if "reason" not in a]


def smaller(q):
    f = B / ("sub" + q["shape"])
    if not f.exists():
        write(f, native16(q["k"], q))


if __name__ == "__main__":
    setup18()
    jobs = sources()
    write(B / "original", jobs)
    with mp.get_context("fork").Pool(4) as pool:
        pool.map(replay, jobs.values())
        sub = subsets(jobs)
        print(len(sub), flush=True)
        pool.map(smaller, sub)
