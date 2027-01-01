from freeze113 import load
from collections import defaultdict
from itertools import zip_longest


def select():
    groups = defaultdict(list)
    anchors = load("../snowrecon_us_blocks_ut_nv_id/adjacency")["lots"]
    for r in load("queue")["rows"]:
        if r["stage"] != "queued":
            continue
        key = r["key"]
        (a,) = [i for i in key.split("|")[-1].split("+") if i in anchors]
        groups[a].append((r["gap_m"], key, a))
    rounds = zip_longest(*(sorted(g) for g in groups.values()))
    return [x for layer in rounds for x in sorted(v for v in layer if v)]


def jobs():
    out = defaultdict(list)
    for gap, key, a in select()[:30]:
        out[a].append(key)
    return out


if __name__ == "__main__":
    for a, ks in jobs().items():
        print(a, len(ks), ks[:2])
