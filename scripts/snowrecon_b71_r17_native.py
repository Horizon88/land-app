"""A new native result only when every key in the piece has a receipt."""

from snowrecon_b71_r17_roads import *
from snowrecon_b71_r16_native import native16


def jobs17():
    receipts = set(prior()["receipts"]) | set(read(R / "used17"))
    for k, a in prior()["towns"].items():
        old = prior15()["towns"][k]
        wanted = {old["pool"][int(j)][0] for j, t in a["pool"].items() if t[1] == "pending keys"}
        if not wanted:
            continue
        for q in read(W / ("cases" + k))["queue"]:
            h = q["shape"]
            if h not in wanted:
                continue
            wanted.remove(h)
            if receipts.issuperset(q["keys"]):
                assert all(locate17(u).exists() for u in q["keys"])
                yield dict(q, k=k)


def one17(q):
    h = q["shape"]
    f = R / ("new" + h)
    if f.exists():
        return
    d = (
        native16(q["k"], q)
        if any(locate17(t).stat().st_size for t in q["keys"])
        else dict(verdict=n.native.VOID, reason="no DEM1A tiles")
    )
    tmp = f.with_suffix(".pending")
    write(tmp, d)
    tmp.replace(f)
    return d["verdict"]


if __name__ == "__main__":
    setup17()
    jobs = list(jobs17())
    write(R / "allJobs", jobs)
    print(len(jobs), flush=True)
    counts = Counter()
    with mp.get_context("fork").Pool(5) as pool:
        for i, vv in enumerate(pool.imap_unordered(one17, jobs, chunksize=5)):
            counts[vv] += 1
            if i % 250 == 0:
                print(i, counts, flush=True)
    print(counts, flush=True)
