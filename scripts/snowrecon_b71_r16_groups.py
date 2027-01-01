"""Grow only from real adjoining land around the 13 measured reviews."""

from snowrecon_b71_r16_roads import *


def generate():
    setup16()
    a = prior15()
    g = ledger15(K)
    roots = [
        q
        for q in read(W / ("cases" + K))["queue"]
        if q["shape"] in a["survey"] and a["survey"][q["shape"]]["verdict"] == "road review"
    ]
    assert len(roots) == 13
    gs = all_lots(K)
    hs = ids(gs)
    inverse = {h: i for i, h in enumerate(hs)}
    tree = sh.STRtree(gs)
    lookup = {**members(K), **g["members"]}
    index = {h: int(i) for i, h in lookup.items()}
    assert hs[3533] == "e07ef027ffd8479cab87b604de59cf3624785ccb773808b8ddee47671f503d2e"
    index.setdefault(hs[3533], "raw:3533")
    originals = {i for q in roots for i in q["group"]}
    adjacency = {
        i: set(map(int, tree.query(gs[inverse[lookup[str(i)]]], predicate="intersects")))
        for i in originals
    }
    near = sorted(set.union(*adjacency.values()))
    mask = {}
    land = {}
    for j, (row, m) in zip(near, measure_lots(K, gs[near])):
        h = hs[j]
        code = index.get(h)
        land[h] = dict(row, ordinal=code)
        assert code is not None, h
        if code in pieces(K):
            assert abs(pieces(K)[code].area - m.area) < 0.1, (code, pieces(K)[code].area, m.area)
            m = pieces(K)[code]
        if m.area:
            mask[code] = m
    adj = {i: set() for i in mask}
    for i, j in combinations(mask, 2):
        touch = sh.intersection(mask[i], mask[j], grid_size=1e-6)
        if touch.length and touch.buffer(-2.5).is_empty:
            adj[i].add(j)
            adj[j].add(i)
    groups = defaultdict(list)
    for q in roots:
        t = set(q["group"])
        fringe = {index[hs[j]] for i in t for j in adjacency[i] if hs[j] in index} - t
        for n1 in range(6 - len(t)):
            for extra in combinations(sorted(fringe, key=str), n1):
                z = t | set(extra)
                grown = set(t)
                while True:
                    step = grown | (set.union(*(adj[i] for i in grown)) & z)
                    if step == grown:
                        break
                    grown = step
                if grown == z:
                    groups[tuple(sorted(z, key=str))].append(q["row"])
    print("groups", len(groups), flush=True)
    write(
        L / "groups",
        dict(
            roots=roots,
            land=land,
            adj={i: sorted(x, key=str) for i, x in adj.items()},
            raw={i: [hs[j] for j in sorted(x)] for i, x in adjacency.items()},
            groups=[[t, refs] for t, refs in sorted(groups.items(), key=str)],
            roadKeys=zone_keys(sh.union_all(list(mask.values()))),
        ),
    )
    (L / "mask").write_bytes(pickle.dumps(mask))
    seen = {}
    for q in roots:
        h = q["shape"]
        if h in seen:
            continue
        d = test15(K, q)
        r = a["roads"][h]
        assert fingerprint(d) == a["survey"][h]["replay"]
        road = n.road.nearest(d["votes"][r["best"]]["base"]["point"])
        assert road["exact"] and road["m"] == r["distance"]
        seen[h] = [fingerprint(d), road["m"]]
        write(L / "controls", seen)


if __name__ == "__main__":
    generate()
