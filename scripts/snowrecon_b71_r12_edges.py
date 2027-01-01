"""Measure boundary width using the same inward buffer as lot eligibility."""

from snowrecon_b71_r12_native import *
from snowrecon_b71_r10_land import layers


def width(part):
    if not part.area:
        return 0.0
    lo, hi = 0.0, max(part.bounds[2] - part.bounds[0], part.bounds[3] - part.bounds[1]) + 1
    for _ in range(52):
        mid = (lo + hi) / 2
        if part.buffer(-mid / 2).is_empty:
            hi = mid
        else:
            lo = mid
    return hi


def overlaps(k, qs):
    gs = lots(k)
    sites = {q["shape"]: sh.union_all(gs[q["group"]]) for q in qs}
    box = sh.box(*sh.total_bounds(list(sites.values()))).buffer(0.001)
    out = {h: {} for h in sites}
    for key, tree in layers(k[:2], box):
        assert tree is not None
        for h, g in sites.items():
            cut = v.local(sh.union_all(sh.intersection(tree.geometries[tree.query(g)], g)))
            if cut.area:
                out[h][key] = dict(m2=cut.area, width=width(cut), accepted=cut.buffer(-2.5).is_empty)
    return out
