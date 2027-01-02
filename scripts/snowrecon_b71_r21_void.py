"""Cached-only island search, one native measurement per distinct shape."""

from snowrecon_b71_r20_queue import *
import snowrecon_b71_r19_void as islands

U = T / "lane21"
U.mkdir(exist_ok=True)


def load20():
    return read("docs/snowrecon_b71_r20.json")


def plan():
    old = prior()
    new = load20()
    void = "unresolved (void)"
    rows = {
        i: ("new", [h for h, s in t["parts"].items() if s == void])
        for i, t in new["outcomes"].items()
        if t["verdict"] == void
    }
    assert len(rows) == 139
    for k, t in old["towns"].items():
        g = prior15()["towns"][k]
        for i in t["outcomes"].get(void, []):
            key = k + "/" + str(i)
            rows[key] = (
                old["plan"]["belts"][key],
                [g["pool"][j][0] for _, j in g["pieces"][str(i)] if t["pool"][str(j)][1] == void],
            )
    print(len(rows), Counter(x[0] for x in rows.values()), flush=True)
    assert len(rows) == 6002 and all(t[1] for t in rows.values())
    assert not set(rows).intersection(product19()["outcomes"][void])
    rows = dict(
        sorted(
            rows.items(),
            key=lambda x: (
                ["new", "former", "Iwate", "north", "deep", "alternates", "outside"].index(x[1][0]),
                x[0],
            ),
        )
    )
    wanted = {h for b, hs in rows.values() for h in hs}
    jobs = {}
    for k in sorted({i.split("/")[0] for i in rows}):
        for q in read(W / ("cases" + k))["queue"]:
            if q["shape"] in wanted:
                jobs.setdefault(q["shape"], dict(q, k=k))
    assert jobs.keys() == wanted
    queue = list(dict.fromkeys(h for b, hs in rows.values() for h in hs))
    print(
        "jobs",
        len(queue),
        "missing",
        sum(not locate20(u).exists() for q in jobs.values() for u in q["keys"]),
        flush=True,
    )
    write(U / "plan", dict(rows=rows, jobs=[jobs[h] for h in queue]))


def one(q):
    if any(not locate20(u).exists() for u in q["keys"]):
        write(U / ("void" + q["shape"]), dict(share=None, parts=[], reason="missing cache"))
        return 0
    return islands.run(q)


if __name__ == "__main__":
    setup20()
    islands.C = U
    islands.locate19 = locate20
    if not (U / "plan").exists():
        plan()
    jobs = read(U / "plan")["jobs"]
    with mp.get_context("fork").Pool(3) as pool:
        for i, a in enumerate(pool.imap(one, jobs, chunksize=4)):
            if i % 200 == 0:
                print(i, flush=True)


def partial_job(q):
    """The bounding raster still contains every missing tile as NaN."""
    out = U / ("partial" + q["shape"])
    if out.exists():
        return
    keys = v.tilekeys
    available = lambda site: [u for u in keys(site) if locate20(u).exists()]
    usable = [u for u in q["keys"] if locate20(u).exists()]
    with patch.object(v, "tilekeys", available):
        result = islands.search(dict(q, keys=usable))
    result["uncached"] = sorted(set(q["keys"]) - set(usable))
    write(out, result)


def partials():
    setup20()
    islands.C = U
    islands.locate19 = locate20
    jobs = [q for q in read(U / "plan")["jobs"] if any(not locate20(u).exists() for u in q["keys"])]
    print(len(jobs), flush=True)
    with mp.get_context("fork").Pool(3) as pool:
        for i, _ in enumerate(pool.imap_unordered(partial_job, jobs, chunksize=2)):
            if i % 100 == 0:
                print(i, flush=True)
