"""Invoke #668 directly from its pinned module, independently per lot and source."""

from snowrecon_b71_r14_greedy import *
from snowrecon_b71_r10_land import layers


@lru_cache(None)
def engine():
    root = Path(__file__).parent
    assert (
        hashfile(root / "snowrecon_field102.py")
        == "64c045a9873a3a2849670dba585c3f51fb3cbef56b9decbcd1379d4a921d623d"
    )
    from snowrecon_field102 import permitted_footprint

    return permitted_footprint


def inspect(k, indices):
    gs = parts(k)
    masks = dict(layers(k[:2], sh.box(*sh.total_bounds([gs[i] for i in indices])).buffer(0.001)))
    assert all(t is not None for t in masks.values())
    out = {}
    for i in sorted(indices):
        g = gs[i]
        p = v.local(g)
        sources = {}
        for key, t in masks.items():
            cuts = t.geometries[t.query(g, predicate="intersects")]
            if len(cuts):
                sources[key] = v.local(sh.union_all(cuts))
        allowed, details = engine()(p, sources)
        hits = {a: b for a, b in details.items() if b["area_m2"]}
        for key, b in hits.items():
            b["accepted"] = engine()(p, {key: sources[key]})[0].equals(p)
            if b["depth_m"] <= 5 and b["width_m"] <= 5:
                assert b["accepted"]
        if not allowed.equals(p):
            (T / f"cut{k}-{i}").write_bytes(p.difference(allowed).wkb)
        if hits:
            out[i] = dict(cuts=hits, whole=allowed.equals(p))
    return out


if __name__ == "__main__":
    for k, rows in [
        (K, prev()["sites"][:3]),
        ("15225", [read(OLD + ".json")["forest"]["expansions"][0]]),
    ]:
        x = inspect(k, {i for q in rows for i in q["group"]})
        print(k, x, flush=True)
        write(T / ("survey" + k), x)


def masks14():
    d = read(T / "plan")
    selected = {x["key"] for x in d["log"]}
    bytown = defaultdict(set)
    for r in d["rows"].values():
        if all(u in selected or d["before"][u][0] != "never requested" for u in r["keys"]):
            bytown[r["k"]].update(r["group"])
    for k, group in bytown.items():
        target = T / ("mask" + k)
        if target.exists():
            continue
        data = inspect(k, group)
        print(k, len(group), len(data), sum(not r["whole"] for r in data.values()), flush=True)
        write(target, data)


if __name__ == "__main__":
    masks14()
