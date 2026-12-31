"""Area of whole-lot footprints affected within each qualifying mesh."""

from snowrecon_hok_b71 import *


def blockers():
    data, s = pickle.loads((T / "screen-fast").read_bytes())
    cells = {k: {} for k, x in data["cells"].items() if x["belt"]}
    keys = list(cells)
    tree = sh.STRtree([m.opp.snow.mesh_cell(k) for k in keys])
    frozen = read(ex.PATH)["lots"]
    groups = collections.defaultdict(list)
    for i, (g, x) in s.items():
        reason = x["stop"] or "eligible"
        if reason == "frozen" and "道有林 unresolved (municipal hold)" in frozen[i]:
            reason = "道有林 unresolved (municipal hold)"
        groups[reason].append(g)
    for reason, geoms in groups.items():
        add(tree, cells, keys, reason, geoms)
        print(reason, len(geoms), flush=True)
    dump(T / "blocks", cells)


def add(tree, cells, keys, reason, geoms):
    if not geoms:
        return
    gs = np.asarray(geoms)
    a, b = tree.query(gs, predicate="intersects")
    groups = collections.defaultdict(list)
    for i, j in zip(a, b):
        groups[j].append(i)
    for j, idx in groups.items():
        cut = sh.union_all(sh.intersection(tree.geometries[j], gs[idx]))
        area = core.to_metres(cut, 32654).area / 10000
        if area:
            cells[keys[j]][reason] = area
