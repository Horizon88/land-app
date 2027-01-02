"""Continue the #731 ledger without changing the order or backfilling voids."""

from snowrecon_b71_r19_queue import *


def progress19():
    _, users, sets = schedule()
    active = set(selected("pending keys"))
    missing = {i: sets[i] & set(order()) for i in active}
    log = []
    remaining = []
    for u in order():
        if not locate19(u).exists():
            continue
        done = []
        for i in sorted(users[u] & active):
            missing[i].remove(u)
            if not missing[i]:
                done.append(i)
        log.append([u, done])
    for u in order():
        if locate19(u).exists():
            continue
        hits = users[u] & active
        remaining.append([u, sum(len(missing[i]) == 1 for i in hits), len(hits)])
    remaining.sort(key=lambda t: (-t[1], -t[2], t[0]))
    write(C / "progress", dict(log=log, ranked=remaining))
    print(len(log), len(remaining), sum(len(a) for _, a in log), flush=True)


def batch():
    setup19()
    gaps = list(cases("coarse gap"))
    if "finish" in sys.argv:
        keys = list(dict.fromkeys([u for q in gaps for u in q["keys"]] + order()))
        collect([u for u in keys if not locate19(u).exists()][: 1500 - len(used("17"))], "17")
    progress19()
    jobs = [
        q for q in gaps + list(cases("pending keys")) if all(locate19(u).exists() for u in q["keys"])
    ]
    write(C / "jobs", jobs)
    with mp.get_context("fork").Pool(4) as pool:
        counts = Counter()
        for i, label in enumerate(pool.imap_unordered(q18.one, jobs, chunksize=2)):
            counts[label] += 1
            if i % 100 == 0:
                disk()
                print(i, counts, flush=True)
        print(counts, flush=True)


if __name__ == "__main__":
    batch()
