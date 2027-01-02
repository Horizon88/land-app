from snowrecon_eor120 import *
from snowrecon_screen118 import (
    masks,
    fs,
    permitted_footprint,
    gate,
    proxy,
    transform,
    cal,
    ski,
    e,
    patch,
)
from snowrecon_extension119 import offline, us
from functools import lru_cache


def load(name, code):
    return read(D / (name + code + ".json"))


def land(codes):
    with patch.object(ski, "W", W), patch.object(e, "W", W):
        if not (W / "shapes").exists():
            ski.footprints()
        index = e.operating_index()
    trees = masks()
    for code in codes:
        result = {}
        shapes = {}
        for k, v in read(W / ("geometry" + code)).items():
            g = sh.from_wkb(v)
            p, layers = permitted_footprint(
                g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
            )
            shapes[k] = p.wkb_hex
            result[k] = dict(
                layers=layers,
                area_m2=p.area,
                removed_m2=g.area - p.area,
                **e.screen(g, index)
            )
        save(W / ("land" + code), shapes)
        save(D / ("cuts" + code + ".json"), result)
        print(code, len(result), flush=True)


def fit(p):
    with patch.object(us.sl, "fetch", offline):
        return gate.site_fit(transform(fs.ll, p))


def generate(code, reported):
    polygons = {k: sh.from_wkb(v) for k, v in read(W / ("land" + code)).items()}
    cuts = load("cuts", code)
    graph = load("contacts", code)
    inv = load("inventory", code)
    adj = {
        k: {j for j, v in x["neighbors"].items() if v["same"] and v["edge_m"] > 0}
        for k, x in graph.items()
    }

    @lru_cache(None)
    def edge(a, b):
        return polygons[a].boundary.intersection(polygons[b].boundary).length

    items = defaultdict(set)
    for row in inv:
        if ("rank" in row) != reported:
            continue
        lots = row["lots"]
        if not set(lots) <= polygons.keys():
            continue
        # Prior pairs with different records are retained separately in the inventory.
        for k in lots:
            wave = {frozenset([k])}
            for _ in range(3):
                for group in wave:
                    items[tuple(sorted(group))].add(row["id"])
                wave = {
                    group | {j} for group in wave for i in group for j in adj[i] - group
                }
    out = []
    for keys, roots in sorted(items.items(), key=lambda kv: (len(kv[0]), kv[0])):
        p = sh.union_all([polygons[k] for k in keys])
        reached = {keys[0]}
        for _ in keys:
            reached.update(
                [
                    k
                    for k in keys
                    if any(k in adj[j] and edge(k, j) > 0 for j in reached)
                ]
            )
        flags = any(
            cuts[k]["inside_or_5m"] or cuts[k]["run_or_lift_within_30m"] for k in keys
        )
        if flags:
            status = "resort review"
        elif any(polygons[k].is_empty for k in keys):
            status = "empty after cuts"
        elif len(reached) != len(keys):
            status = "disconnected after cuts"
        else:
            status = "fit"
        f = fit(p) if status == "fit" else None
        out.append(
            dict(
                lots=keys,
                roots=sorted(roots),
                fit=f,
                status=f["status"] if f else status,
            )
        )
    save(D / (("reported" if reported else "sets") + code + ".json"), out)
    print(code, reported, len(out), Counter(r["status"] for r in out), flush=True)


if __name__ == "__main__":
    land(sys.argv[1:])
    for code in sys.argv[1:]:
        generate(code, True)
