"""Count only whole sets closed by each marginal request across all belts."""

from snowrecon_b71_r16_roads import *


def schedule():
    setup16()
    zone = read(L / "zone")
    reserve = set(zone["need"])
    rows = {}
    mesh = set()
    cache = {}
    for k, a in prior15()["towns"].items():
        x = read(L / ("screen" + k))["data"]
        for q in read(W / ("cases" + k))["queue"]:
            i = q["row"]
            if a["labels"][a["final"][i]][0] != "unresolved (native coverage)":
                continue
            r = rows.setdefault((k, i), [set(), set()])
            codes = x[q["shape"]][0]
            if codes:
                r[0].update(codes)
                r[1].update(q["keys"])
                mesh.update(codes)
    assert len(rows) == 246595
    margins = {
        c: table()["G02-22"][c] - 182.7093405229941
        for c in sorted(mesh)
        if table()["G02-22"].get(c) != None
    }
    top = float(np.quantile(list(margins.values()), 0.75))
    todo = {}
    belts = {}
    users = defaultdict(set)
    for (k, i), (codes, keys) in rows.items():
        if not codes:
            continue
        band = (
            "former"
            if k in fourteen()["meta"]["former"]
            else (
                "Iwate"
                if k.startswith("03")
                else (
                    "north"
                    if k[:2] in ("02", "05", "06") and k != K
                    else (
                        "deep"
                        if any(margins.get(c, -math.inf) >= top for c in codes)
                        else "alternates" if k in (K, "15225") else "outside"
                    )
                )
            )
        )
        h = k + "/" + str(i)
        for u in keys:
            if u not in cache:
                p = locate15(u)
                cache[u] = (
                    "empty"
                    if p.exists() and not p.stat().st_size
                    else (
                        "cached"
                        if p.exists()
                        else (
                            "error"
                            if any(
                                x.with_suffix(".error").exists() for x in [p, current(u), locate16(u)]
                            )
                            else "missing"
                        )
                    )
                )
        todo[h] = {u for u in keys if cache[u] in ("missing", "error")}
        belts[h] = band
        for u in todo[h]:
            users[u].add(h)
    log = []

    def take(u, band):
        hits = users.pop(u, set())
        for h in hits:
            todo[h].remove(u)
        log.append(dict(key=u, belt=band, demand=len(hits), completed=sum(not todo[h] for h in hits)))

    for u in sorted(reserve):
        take(u, "corridor")
    for band in ["former", "Iwate", "north", "deep", "alternates"]:
        pool = {
            u: {h for h in hits if belts[h] == band}
            for u, hits in users.items()
            if cache[u] == "missing"
        }
        pool = {u: h for u, h in pool.items() if h}
        last = Counter(next(iter(t)) for h, t in todo.items() if belts[h] == band and len(t) == 1)
        while pool and len(log) < 1500:
            u = min(pool, key=lambda u: (-last[u], -len(pool[u]), u))
            take(u, band)
            for h in pool.pop(u):
                if len(todo[h]) == 1:
                    last[next(iter(todo[h]))] += 1
    ranked = sorted(
        [[u, sum(len(todo[h]) == 1 for h in hits), len(hits)] for u, hits in users.items()],
        key=lambda t: (-t[1], -t[2], t[0]),
    )
    print(
        len(rows),
        Counter(belts.values()),
        len(log),
        len(ranked),
        sum(x["completed"] for x in log),
        flush=True,
    )
    write(L / "plan", dict(top=top, belts=belts, cache=cache, log=log, ranked=ranked, margins=margins))


if __name__ == "__main__":
    setup16()
    if not (L / "plan").exists():
        schedule()
    request([x["key"] for x in read(L / "plan")["log"]], "17")
