"""Historical width-only control. Run r12_permit and r12_remainder for current decisions."""

from snowrecon_b71_r12_resume import priority
from snowrecon_b71_r12_edges import *
from snowrecon_b71_r10_land import layers

SOURCES = ("protection", "national", "A45")


def town(k):
    dest = T / ("forest" + k)
    if dest.exists():
        return
    disk()
    gs = whole(k)
    flags = np.array(read(T / ("land" + k))["flags"])
    selected = np.flatnonzero(np.isin(flags, SOURCES))
    if not len(selected):
        write(dest, {})
        return
    g = gs[selected]
    box = sh.box(*sh.total_bounds(g)).buffer(0.001)
    rows = {i: dict(previous=flags[j], clips={}, index=int(j)) for i, j in enumerate(selected)}
    for source, tree in layers(k[:2], box):
        assert tree is not None
        a, b = tree.query(g, predicate="intersects")
        by = collections.defaultdict(list)
        for j, part in zip(a, sh.intersection(g[a], tree.geometries[b])):
            if part.area:
                by[j].append(part)
        for j, parts in by.items():
            clip = v.local(sh.union_all(parts))
            accepted = clip.buffer(-2.5).is_empty
            rows[j]["clips"][source] = dict(m2=clip.area, width=width(clip), accepted=accepted)
    out = {}
    for j, h in enumerate(ids(g)):
        item = rows[j]
        assert item["previous"] in item["clips"], (k, j, item)
        item["admitted"] = all(t["accepted"] for t in item["clips"].values())
        assert h not in out
        out[h] = item
    write(dest, out)
    print(k, len(out), sum(t["admitted"] for t in out.values()), flush=True)


if __name__ == "__main__":
    with mp.get_context("fork").Pool(3, maxtasksperchild=1) as pool:
        list(
            pool.imap_unordered(
                town, ["06322", "15225"] + [k for k in priority() if k not in ("06322", "15225")]
            )
        )
