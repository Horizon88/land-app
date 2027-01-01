from union92 import *
from audit import cited
from intersect import exclude
import re

excluded = read("data/nv90/review.json")["excluded"]
blocked = {x for k, ids in excluded.items() for x in ids if isinstance(ids, list)} | {
    "220060005"
}


def pointline(a):
    r = jobs[a["index"]]
    return sh.LineString(
        [
            (r["x"] - 995 + 10 * (j % 1000), r["y"] + 8995 - 10 * (j // 1000))
            for j in a["cells"]
        ]
    )


def group(r, path):
    return next85.group(dict(area=r["area"], line=path))


def earlier():
    used = next85.prior()
    for src in ["ut85", "ut88", "nv90"]:
        used.update(read("data/" + src + "/review.json")["lots"])
    return used


def select():
    used = earlier()
    keys, tree = inventory(counties)
    pools = defaultdict(list)
    for f in sorted(W.glob("region-*.gz")):
        row = read(f)
        for a in row["leaders"]:
            line = pointline(a)
            pools[group(row, line)].append(a)
    selected = {}
    anchors = set()
    for g in groups:
        seen = set()
        rows = []
        for a in sorted(
            pools[g], key=lambda x: (-x["rank_m"], x["index"], x["cells"][0])
        ):
            line = pointline(a)
            if line.coords[-1] in seen:
                continue
            seen.add(line.coords[-1])
            if len(rows) >= 40:
                continue
            hits = {}
            for j in tree.query(line, predicate="intersects"):
                k = keys[j]
                pid = k.split("|")[-1]
                assert re.fullmatch(r"[A-Za-z0-9./ -]+", pid) and re.search(r"\d", pid)
                why = (
                    gate.EXCLUDED
                    if pid in blocked or k in blocked
                    else "prior ledger" if k in used or cited(k) else "check"
                )
                if why == "check":
                    anchors.add(k)
                hits[k] = why
            assert hits
            rows.append(dict(a, hits=hits))
        selected[g] = dict(ends=len(seen), rows=rows)
        print(g, len(seen), len(rows), len(anchors), flush=True)
    write(W / "selected", selected)
    write(
        W / "anchors.gz",
        {
            k: sh.union_all(
                [tree.geometries[i] for i, n in enumerate(keys) if n == k]
            ).wkb_hex
            for k in sorted(anchors)
        },
    )


if __name__ == "__main__":
    select()
