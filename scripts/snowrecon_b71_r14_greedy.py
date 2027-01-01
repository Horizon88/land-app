"""Dynamic marginal coverage. A completed key list does not imply usable pixels."""

from snowrecon_b71_r14_queue import *
from datetime import date


def order(rows, keys):
    elevations = {}
    seed_bases = {}
    for x in read("docs/snowrecon_b71_r6.json")["cards"]:
        attempt = x.get("native", {}).get("fit", {}).get("attempt")
        if not attempt:
            continue
        for k in x["towns"]:
            if k.startswith("01"):
                continue
            b = snow(attempt["line"][0], attempt["base_m"], False)
            if b["live"] == "pass":
                elevations[k] = max(elevations.get(k, 0), b["z"])
                seed_bases[k] = dict(id=x["id"], **b)
    for i in (7, 8, 9):
        for x in read(f"docs/snowrecon_b71_r{i}.json")["rows"]:
            b = x.get("vote", {}).get("base") or x.get("reference") or {}
            k = x["code"]
            if k and b.get("live") == "pass" and b.get("z") is not None:
                elevations[k] = max(elevations.get(k, 0), b["z"])
    limits = snow([*prev()["sites"][0]["road"]["base"]], None, False)["required"]
    margins = {
        cell: table()["G02-22"][cell] - limits
        for cell in sorted({c for r in rows.values() for c in r["cells"]})
        if table()["G02-22"].get(cell) != None
    }
    quartile = float(np.quantile(list(margins.values()), 0.75))
    for r in rows.values():
        k = r["k"]
        r["deep"] = any(margins.get(c, -1e9) >= quartile for c in r["cells"])
        if k in (K, "15225"):
            r["belt"] = "alternates"
        elif k in elevations:
            r["belt"] = "former"
        elif k[:2] == "03":
            r["belt"] = "Iwate"
        elif k[:2] in ("02", "05", "06"):
            r["belt"] = "north"
        elif r["deep"]:
            r["belt"] = "deep"
        else:
            raise ValueError(k)
        labels = {keys[u][0] for u in r["keys"]}
        r["before"] = (
            "never requested"
            if "never requested" in labels
            else "empty or partial" if labels != {"complete"} else "already complete"
        )
    return dict(
        required=limits,
        seedBases=seed_bases,
        quartile=quartile,
        margins=margins,
        former={
            k: elevations[k]
            for k in elevations
            if any(x["k"] == k and x["belt"] == "former" for x in rows.values())
        },
    )


def picks(rows, keys, meta, budget):
    unseen = {u for u, d in keys.items() if d[0] == "never requested"}
    todo = {h: set(x["keys"]) & unseen for h, x in rows.items()}
    chosen = []
    for band in ["former", "Iwate", "north", "deep", "alternates"]:
        bykey = defaultdict(set)
        last = Counter()
        for h, r in rows.items():
            if r["belt"] != band:
                continue
            for u in todo[h]:
                bykey[u].add(h)
            if len(todo[h]) == 1:
                last[next(iter(todo[h]))] += 1
        while bykey and len(chosen) < budget:
            u = min(bykey, key=lambda k: (-last[k], -len(bykey[k]), k))
            hits = bykey.pop(u)
            chosen.append(dict(key=u, belt=band, completed=last[u], demand=len(hits)))
            for h in hits:
                todo[h].remove(u)
                if len(todo[h]) == 1:
                    last[next(iter(todo[h]))] += 1
        seen = {t["key"] for t in chosen}
        for group in todo.values():
            group.difference_update(seen)
        if len(chosen) == budget:
            break
    return chosen


def configure14():
    init()
    parent.locate = current
    setup()
    n.tiles.D = n.road.D = D14
    n.tiles.locate = lambda k: D14 / path(k).name
    n.native.locate = n.road.locate = v.h.location = current


def request(keys):
    for level, cap in [("17", 1500), ("16", 100)]:
        dest = T / ("used" + level)
        used = read(dest) if dest.exists() else []
        extra = [u for u in dict.fromkeys(keys) if u.startswith(level + "/") and u not in used]
        assert len(used) + len(extra) <= cap
        for i in range(0, len(extra), 100):
            batch = extra[i : i + 100]
            subprocess.run(["df", "-h", "."], check=True)
            disk()
            used += batch
            write(dest, used)
            n.tiles.acquire(batch)
            print("attempts", len(used), flush=True)


def plan():
    rows = {}
    keys = {}
    for k in towns():
        p = T / ("inventory" + k)
        if not p.exists():
            continue
        inv = read(p)
        rows.update(inv["rows"])
        for u, x in inv["keys"].items():
            assert keys.setdefault(u, x) == x
    assert len(rows) == 27910
    meta = order(rows, keys)
    redo = set(prev()["sites"][0]["hazard"]["missingKeys"])
    for r in rows.values():
        if all(keys[u][0] == "empty" for u in r["keys"]):
            redo.update(
                u for u in r["keys"] if date.fromtimestamp(path(u).stat().st_mtime) < date(2027, 1, 1)
            )
    corrected = picks(rows, keys, meta, 1500 - len(redo))
    # Audit the actual Iwate batch against its own demand. Preserve the missing
    # lane 6 priority explicitly and never spend the original allowance twice.
    log = picks({h: r for h, r in rows.items() if r["belt"] == "Iwate"}, keys, meta, 1500 - len(redo))
    print(
        Counter(r["before"] for r in rows.values()),
        Counter(t["belt"] for t in log),
        sum(t["completed"] for t in log),
        flush=True,
    )
    write(
        T / "plan",
        dict(rows=rows, before=keys, meta=meta, redo=sorted(redo), log=log, corrected=corrected),
    )


if __name__ == "__main__":
    configure14()
    plan()
