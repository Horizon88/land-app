from layers import *


def trees(layer):
    groups = defaultdict(list)
    for p in W.glob(layer + "-*.wkb.gz"):
        for code, h in load(p)["rows"]:
            groups[code].extend(sh.get_parts(sh.from_wkb(h)))
    return {k: sh.STRtree(v) for k, v in groups.items()}


def compare(geo):
    table = {}
    usable = {}
    sources = {s: trees(s) for s in SERVICES}
    for k, p in geo.items():
        rect = p.envelope.buffer(100)
        v = {}
        g = p
        for s, tree in sources.items():
            layers = {a: clipped(t, rect) for a, t in tree.items()}
            pub = sh.union_all(
                [q for a, q in layers.items() if a not in ("Private", "PVT")]
            )
            edge = sh.union_all(
                [q for a, q in layers.items() if a in ("USFS", "BLM", "ST", "SITLA")]
            )
            info, cut = boundary(p, pub, edge)
            info["uncovered_m2"] = p.difference(
                sh.union_all(list(layers.values()))
            ).area
            v[s] = info
            g = g.difference(pub)
        table[k] = v
        if all(i["ok"] and i["uncovered_m2"] < 0.1 for i in v.values()):
            usable[k] = sh.geometry.mapping(g)
    return table, usable


if __name__ == "__main__":
    initial = load(W / "inside.gz")
    a, b = compare({k: sh.geometry.shape(initial[k]) for k in load(W / "remain.gz")})
    dump(W / "compare.gz", a)
    dump(W / "eligible.gz", b)
    print(len(b), Counter(k.split("|")[0] for k in b))
