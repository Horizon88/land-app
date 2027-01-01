"""Recover only pinned whole geometries and join by normalized member hashes."""

from snowrecon_b71_r12_dossier import *
from snowrecon_b71_r12_resume import priority
from snowrecon_b71_r9_cadastre import verified
import pickle

K = "06322"
P = "docs/snowrecon_b71_r13"
OLD = "docs/snowrecon_b71_r12"


@lru_cache(None)
def ledger():
    return read(OLD + "_ledger.json")


@lru_cache(None)
def growth():
    return read(OLD + "_growth.json")


def members(k):
    m = dict(ledger()["members"].get(k, {}))
    for i, h in growth()["towns"][k]["members"].items():
        assert m.get(i, h) == h
        m[i] = h
    return m


def restore(k):
    disk()
    out = T / ("parts" + k)
    if out.exists():
        return
    assert k in priority() and not k.startswith("01")
    source = verified(read(CENSUS)["towns"][k]["file"])
    assert hashfile(source) == ledger()["archives"][k]
    lookup = {h: int(i) for i, h in members(k).items()}
    data = {}
    allparts = []
    labels = {}
    chunk = []

    def flush():
        for h, (g, num) in zip(ids([x[0] for x in chunk]), chunk):
            if h in lookup:
                data[lookup[h]] = g
            if k == K:
                allparts.append(g)
                labels[h] = num
        chunk.clear()

    for g, props in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(source)):
        chunk.append((g, props["地番"] if k == K else None))
        if len(chunk) >= 5000:
            flush()
    if chunk:
        flush()
    assert len(data) == len(lookup), (k, len(data), len(lookup))
    if k == K:
        write(T / "labels", labels)
        (T / "wholeN").write_bytes(pickle.dumps(np.array(allparts)))
    out.write_bytes(pickle.dumps(data))
    print(k, len(data), flush=True)


@lru_cache(2)
def parts(k):
    return pickle.loads((T / ("parts" + k)).read_bytes())


def geom(q):
    return sh.union_all([parts(q["k"])[i] for i in q["group"]])


if __name__ == "__main__":
    banned = {h for r in read(T / "run161")["cases"] for h in r["members"]}
    order = [K, "15225"] + [k for k in priority() if k not in (K, "15225") and members(k)]
    assert all(banned.isdisjoint(members(k).values()) for k in order)
    with mp.get_context("fork").Pool(3, maxtasksperchild=1) as pool:
        list(pool.imap_unordered(restore, order))
