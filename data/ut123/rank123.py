"""Rank cached observations without treating a window proxy as parcel terrain."""

from lane123 import *
from forest117 import cal
import leaders
from collections import defaultdict, Counter


def audit():
    a = read("data/ut92/review.json")
    rows = {v["index"]: v for v in a["windows"] if v["county"] in counties}
    for v in read("data/ut94/review.json")["windows"]:
        if v["index"] in rows:
            r = rows[v["index"]]
            assert r["source_sha256"] == v["source_sha256"]
            r.update(v)
    for r in rows.values():
        if r["status"] == "empty private input":
            r["reason"] = (
                "no state or SMA private area"
                if not r["state_private_m2"] and not r["sma_private_m2"]
                else (
                    "no parcel hit"
                    if not r["parcel_count"]
                    else "zero retained intersection with private layers"
                )
            )
            assert r["area_m2"] == 0
    m.save("windows", list(rows.values()))
    return a["ranges"]["La Sal / Abajo"]["rows"], rows


def rank():
    ends, windows = audit()
    rows = m.load("inventory")
    bank = {c: f.load(c) for c in counties}
    keys = [(a["county"], a["lot"]) for a in rows]
    tree = f.sh.STRtree([bank[c][i] for c, i in keys])
    scores = []

    def add(source, line, ref, drop, extra=None):
        hits = sorted(map(int, tree.query(line, predicate="intersects")))
        rec = dict(
            source=source,
            ref=ref,
            drop_m=drop,
            median_m=cal["median"] * drop,
            p90_m=cal["p90"] * drop,
            hits=[list(keys[i]) for i in hits],
        )
        if extra:
            rec["prior"] = extra
        scores.append(rec)
        for i in hits:
            a = rows[i]
            a.setdefault("observations", []).append(ref)
            a["rank_m"] = max(a.get("rank_m", 0), rec["median_m"])

    for j, v in enumerate(ends):
        w = windows[v["index"]]
        g = f.sh.LineString(
            [
                (w["x"] - 995 + 10 * (i % 1000), w["y"] + 8995 - 10 * (i // 1000))
                for i in v["cells"]
            ]
        )
        add("S2-P", g, "ut92-" + str(j + 1), v["drop_m"], v["hits"])
    for r in leaders.paths("UT"):
        if r["area"] in counties:
            add("S2", r["line"], r["ref"], r["rank"] / cal["median"])
    scores.sort(key=lambda a: -a["median_m"])
    m.save("proxies", scores)
    for v in rows:
        if v["lot"] == "27S25E055400":
            v["status"] = "prior ut92 · n=2"
        if "fit" in v and "rank_m" not in v:
            v["rank_reason"] = "no cached path crosses"
    m.save("inventory", rows)
    print(
        Counter(x["source"] for x in scores),
        Counter((r["county"], r["status"]) for r in rows if "rank_m" in r),
    )


if __name__ == "__main__":
    with live():
        rank()
