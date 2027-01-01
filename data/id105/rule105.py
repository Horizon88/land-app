"""UsaB c5c1d9d3 original-lot measurements. v21.05 uses depth alone for permission."""

from snowrecon_fs_edge_corners import polygon
from snowrecon_owner_blocks import overlap
from snowrecon_rank_mt55 import width


def permitted_footprint(p, public):
    raw = p
    details = {}
    for k, m in public.items():
        g = p.intersection(m)
        depth = overlap(p, g)["max_depth_m"] if g.area else 0
        trim = depth > 5
        details[k] = dict(
            area_m2=g.area, depth_m=depth, width_m=width(g) if g.area else 0, trim=trim
        )
        if trim:
            raw = polygon(raw.difference(m))
    return raw, details
