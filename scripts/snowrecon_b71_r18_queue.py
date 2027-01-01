"""Account for partial groups as well as groups completed in the ranked prefix."""

from snowrecon_b71_r18_roads import *
from snowrecon_b71_r17_queue import schedule


def progress():
    keys, users, sets = schedule()
    log = []
    rank = []
    active = set(before()["outcomes"]["pending keys"]["pending keys"])
    order = [u for u, _, _ in before()["queue"]["ranked"]]
    assert set(order) == set(keys) - set(before()["receipts"])
    missing = {i: sets[i] - set(before()["receipts"]) for i in active}
    for u in order:
        if not locate18(u).exists():
            continue
        done = []
        for i in sorted(users[u] & active):
            missing[i].remove(u)
            if not missing[i]:
                done.append(i)
        log.append([u, done])
    for u in order:
        if not locate18(u).exists():
            hits = users[u] & active
            rank.append([u, sum(len(missing[i]) == 1 for i in hits), len(hits)])
    rank.sort(key=lambda a: (-a[1], -a[2], a[0]))
    print(len(log), sum(len(q) for _, q in log), len(rank), flush=True)
    write(B / "progress", dict(log=log, ranked=rank))


def jobs():
    ready = (
        set(prior()["receipts"])
        | set(before()["receipts"])
        | {u for u, _ in read(B / "progress")["log"]}
    )
    for k, t in prior()["towns"].items():
        g = prior15()["towns"][k]
        want = {g["pool"][int(j)][0] for j, (_, s, _) in t["pool"].items() if s == "pending keys"} - set(
            before()["measured"]
        )
        if not want:
            continue
        for q in read(W / ("cases" + k))["queue"]:
            if q["shape"] in want:
                want.remove(q["shape"])
                if ready.issuperset(q["keys"]):
                    yield dict(q, k=k)


def one(q):
    h = q["shape"]
    p = B / ("new" + h)
    if p.exists():
        return read(p)["verdict"]
    d = (
        native16(q["k"], q)
        if any(locate18(u).stat().st_size for u in q["keys"])
        else dict(verdict=n.native.VOID, reason="no DEM1A tiles")
    )
    write(p.with_suffix(".part"), d)
    p.with_suffix(".part").replace(p)
    return d["verdict"]


if __name__ == "__main__":
    setup18()
    order = [u for u, _, _ in before()["queue"]["ranked"]]
    if sys.argv[1] == "finish":
        order = [u for u in order if not locate18(u).exists()][: 800 - len(used("17"))]
    else:
        order = order[: int(sys.argv[1])]
    acquire(order, "17")
    progress()
    todo = list(jobs())
    print(len(todo), flush=True)
    write(B / "jobs", todo)
    with mp.get_context("fork").Pool(5) as pool:
        counts = Counter()
        for i, label in enumerate(pool.imap_unordered(one, todo, chunksize=3)):
            counts[label] += 1
            if i % 100 == 0:
                print(i, counts, flush=True)
        print(counts, flush=True)
