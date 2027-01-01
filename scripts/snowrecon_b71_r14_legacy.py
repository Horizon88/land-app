"""Retrieve only pinned Honshu members absent from the later restores."""

import snowrecon_b71_r13_scope as base
from snowrecon_b71_r13_native import *
from snowrecon_b71_r13_gain import examine
from snowrecon_b71_r13_cases import towns
import time

P14 = "docs/snowrecon_b71_r14"


@lru_cache(None)
def prev():
    return read(P + ".json")


@lru_cache(None)
def ten():
    return read(inp.B71_R10_LEDGER)


@lru_cache(None)
def census():
    return read(CENSUS)


def recover(k):
    target = T / ("prior" + k)
    if target.exists():
        return
    prior = ten()["members"][k]
    assert not k.startswith("01") and set(prior.values()).isdisjoint(
        {h for r in read(T / "run161")["cases"] for h in r["members"]}
    )
    folder = T / ("old" + k)
    folder.mkdir(exist_ok=True)
    with patch.object(base, "T", folder), patch.object(base, "members", lambda _: prior), patch.object(
        base, "priority", lambda: [k]
    ), patch.object(base, "ledger", lambda: {"archives": {k: census()["towns"][k]["sha256"]}}):
        base.restore(k)
    (folder / ("parts" + k)).replace(target)


@lru_cache(3)
def oldparts(k):
    return pickle.loads((T / ("prior" + k)).read_bytes())


def geometry(q):
    if q.get("lane") == 10:
        return sh.union_all([oldparts(q["k"])[i] for i in q["group"]])
    return geom(q)


if __name__ == "__main__":
    with mp.get_context("fork").Pool(3) as pool:
        pool.map(recover, ["15225", "20583", "02204"])
