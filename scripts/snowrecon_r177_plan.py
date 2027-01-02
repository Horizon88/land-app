"""Offline queue on immutable Run 174 tuple indices."""

import json, gzip, hashlib
from collections import defaultdict, Counter
from pathlib import Path
import numpy as np
from snowrecon_r172 import data, DOC


def read(name):
    return json.load(gzip.open(DOC / f"snowrecon_{name}.json.gz"))


def write(name, d):
    (DOC / f"snowrecon_{name}.json.gz").write_bytes(
        gzip.compress(
            json.dumps(d, separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )


def build(raw):
    p = read("r176_plan")
    l = read("r176_ledger")
    a = read("r174_ledger")
    assert hashlib.sha256(raw).hexdigest() == p["tupleSHA"]
    sets = np.frombuffer(raw, "<u2").reshape(-1, 5)
    inventory = {}
    for row in l["pending"]:
        k = row["key"]
        (h,) = set(filter(None, p["inventory"][k]["history"].values()))
        inventory[k] = h
    assert len(inventory) == 359
    keys = {int(i): set(ks) & inventory.keys() for i, ks in p["keys"].items()}
    gaps = sorted(int(k) for k, v in l["gaps"].items() if v["outcome"] == "native gaps")
    groups = defaultdict(list)
    ranks = {}
    for j, s, *_ in l["bounds"]:
        if s != "missing pins":
            continue
        ids = [str(i - 1) for i in sets[j] if i]
        need = frozenset().union(*(keys[int(i)] for i in ids))
        assert need
        band = min(p["bands"][i] for i in ids)
        views = [p["views"][i] for i in ids if i in p["views"]]
        clear = any(v["view"]["clear"] for v in views)
        z = [a["native"][i] for i in ids if "lo" in a["native"][i]]
        relief = max(v["hi"] for v in z) - min(v["lo"] for v in z) if z else -1
        groups[need].append(j)
        ranks[j] = (band, not clear, -relief)
    queue = []
    while groups:
        candidates = {}
        for ks, js in groups.items():
            band, blind, height = min(ranks[j] for j in js)
            count = sum(ranks[j][0] == band for j in js)
            for k in ks:
                if k not in candidates or band < candidates[k][0]:
                    candidates[k] = [band, 0, True, 1, 0, k]
                r = candidates[k]
                if r[0] != band:
                    continue
                r[1] -= count if len(ks) == 1 else 0
                r[2:4] = min(r[2:4], [blind, height])
                r[4] -= count
        band, n, blind, h, demand, k = min(candidates.values())
        done = sorted(groups.pop(frozenset([k]), []))
        queue.append(
            dict(
                key=k,
                band=band,
                batch=1 + len(queue) // 100,
                withinBand=-n,
                clear=not blind,
                relief=-h if h <= 0 else None,
                sets=done,
            )
        )
        tmp = defaultdict(list)
        for ks, js in groups.items():
            tmp[ks - {k}].extend(js)
        groups = tmp
    assert (
        len(queue) == 359
        and len(gaps) == 358
        and sum(len(r["sets"]) for r in queue) == 79290
    )
    return dict(inventory=inventory, queue=queue, gaps=gaps)


if __name__ == "__main__":
    import os

    out = build((Path(os.environ["SNOWRECON_SCRATCH"]) / "sets.bin").read_bytes())
    write("r177_plan", out)
    print(
        [
            sum(len(r["sets"]) for r in out["queue"] if r["batch"] == i)
            for i in range(1, 5)
        ]
    )
