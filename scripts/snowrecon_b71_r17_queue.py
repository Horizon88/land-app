"""Continue exactly the frozen published order, counting actual marginal completions."""

from snowrecon_b71_r17_roads import *


def schedule():
    p = prior()["plan"]
    keys = [u for u, _, _ in p["ranked"]]
    assert len(keys) == 4401
    users = defaultdict(set)
    sets = defaultdict(set)
    for k, a in prior()["towns"].items():
        g = prior15()["towns"][k]
        for i in a["outcomes"].get("pending keys", []):
            h = f"{k}/{i}"
            for _, j in g["pieces"][str(i)]:
                if a["pool"][str(j)][1] != "pending keys":
                    continue
                win = g["pool"][j][1]
                for t in g["windows"][win]:
                    u = g["keys"][t]
                    if u not in prior()["receipts"]:
                        users[u].add(h)
                        sets[h].add(u)
    assert len(sets) == 26910 and set(users) == set(keys)
    return keys, users, sets


def progress():
    keys, users, sets = schedule()
    used = read(R / "used17")
    log = []
    for u in keys:
        if u not in used:
            continue
        assert locate17(u).exists()
        done = []
        for h in sorted(users.pop(u)):
            sets[h].remove(u)
            if not sets[h]:
                done.append(h)
        log.append([u, done])
    ranked = sorted(
        [[u, sum(len(sets[h]) == 1 for h in hits), len(hits)] for u, hits in users.items()],
        key=lambda t: (-t[1], -t[2], t[0]),
    )
    print(len(log), sum(len(t) for _, t in log), len(ranked))
    write(R / "progress", dict(log=log, ranked=ranked))


if __name__ == "__main__":
    setup17()
    keys = [t[0] for t in prior()["plan"]["ranked"]]
    if sys.argv[1] != "offline":
        fetch17(keys[: int(sys.argv[1])], "17")
    progress()
