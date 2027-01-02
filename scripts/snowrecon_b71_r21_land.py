"""Rebuild each whole neighbour before trimming. No connections across gaps."""

from snowrecon_b71_r21_void import *
from snowrecon_b71_r12_permit import measure_lots
from snowrecon_b71_r18_route import context18
from snowrecon_b71_r16_roads import zone_keys


def build():
    setup20()
    old = read(J / "newSite")
    hs = sorted({i for t in old["variants"].values() for i in [*t["lots"], *t["neighbours"]]})
    whole = all_lots("15225")
    ix = {h: i for i, h in enumerate(ids(whole)) if h in hs}
    raw = whole[[ix[h] for h in hs]]
    assert ids(raw) == hs
    ways = pickle.loads((C / "chubu/local").read_bytes())
    context18(
        [dict(id=h, members=[mapping(g)]) for h, g in zip(hs, raw)],
        ways,
        north15.previous.nearby(sh.union_all(raw)),
        U,
    )
    ctx = read(U / "context")
    eligible = {}
    for h, (rec, p) in zip(hs, measure_lots("15225", raw)):
        x = ctx[h]
        x["land"] = rec
        assert rec["clips"] == old["lots"][h]["clips"]
        stop = (
            "resort or development"
            if x["inside"]
            else "built" if x["buildings"][0] else "no remainder" if p.is_empty else None
        )
        x["stop"] = stop
        if not stop:
            eligible[h] = p
    print(len(eligible), Counter(t["stop"] for t in ctx.values()), flush=True)
    allg = sh.union_all(list(eligible.values()))
    keys = zone_keys(allg)
    road = {k: hashfile(locate20(k)) for k in keys if locate20(k).exists()}
    lines = [g for k in road for g, _ in n.road.features(k, 32654)]
    missing = sorted(set(keys) - set(road))
    print("road", len(road), len(lines), len(missing), flush=True)
    groups = []
    edges = {
        h: {i for i, y in eligible.items() if h != i and p.intersects(y)} for h, p in eligible.items()
    }
    layer = {(h,) for h in eligible}
    for size in range(1, 6):
        groups.extend(sorted(layer))
        layer = {tuple(sorted((*g, a))) for g in layer for h in g for a in edges[h] if a not in g}
    print("groups", len(groups), flush=True)
    rows = []
    parts = {}
    for g in groups:
        union = sh.union_all([eligible[h] for h in g])
        r = []
        for p in sh.get_parts(union):
            h = sha(p.wkb)
            r.append(h)
            parts.setdefault(h, p)
        rows.append((g, r))
    write(U / "groups", dict(land=ctx, road=road, missing=missing, rows=rows))
    (U / "parts").write_bytes(pickle.dumps(parts))
    print("parts", len(parts), flush=True)


if __name__ == "__main__":
    build()
