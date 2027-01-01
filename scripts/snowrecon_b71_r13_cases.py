"""Frozen frontier. Coarse elevation is an ordering hint only."""

from snowrecon_b71_r13_native import *
import time


def towns():
    return [k for k in priority() if k not in (K, "15225")] + [K, "15225"]


def cases(k):
    for x in growth()["towns"][k]["cases"]:
        if x["reason"] in ("native budget", "unproved chord") or x.get("verdict") == "unresolved (void)":
            yield dict(k=k, shape=x["shape"], group=x["group"], source=x.get("verdict", x["reason"]))
    for h, x in ledger()["results"].items():
        if x["k"] == k and x["verdict"] == "discretion candidate, pending":
            yield dict(k=k, shape=h, group=x["group"], source="gain", shortfall=x["margin"])


def make(k, t):
    rows = list(cases(k))
    if not rows:
        return []
    while not (T / ("parts" + k)).exists():
        time.sleep(3)
    low = t["lowCells"]
    for q in rows:
        g = geom(q)
        assert 0 < len(q["group"]) <= 5 and v.m.few.c.digest(g) == q["shape"]
        cells = [low.get(str(i)) for i in q["group"]]
        q["bound"] = (
            max(b[1] for b in cells) - min(b[0] for b in cells)
            if all(b and None not in b[:2] for b in cells)
            else None
        )
        q["keys"] = v.tilekeys(g)
    return sorted(
        rows,
        key=lambda q: (-(q["bound"] if q["bound"] is not None else -1), len(q["group"]), q["shape"]),
    )


def run(q):
    f = T / ("trial" + q["shape"])
    if not f.exists():
        d = measure(q)
        write(f, d)
    d = read(f)
    return d["verdict"], d.get("reason")


if __name__ == "__main__":
    assert (T / "controls13").exists()
    init()
    c = read(CENSUS)["towns"]
    for k in towns():
        f = T / ("queue" + k)
        if not f.exists():
            write(f, make(k, c[k]))
        rows = read(f)
        used = read(T / "keys17") if (T / "keys17").exists() else []
        avail = 1200 - len(used)
        new = {}
        for q in rows:
            if len(new) == avail:
                break
            missing = [u for u in q["keys"] if not path(u).exists() and u not in used and u not in new]
            if len(new) + len(missing) <= avail:
                new.update(dict.fromkeys(missing))
        acquire13(list(new))
        batch = {
            q["shape"]: q
            for q in rows
            if all(path(u).exists() for u in q["keys"]) and q["source"] != "unresolved (void)"
        }
        print(k, len(rows), len(batch), flush=True)
        if batch:
            parts(k)
            with mp.get_context("fork").Pool(3) as pool:
                print(collections.Counter(pool.imap_unordered(run, batch.values())), flush=True)
