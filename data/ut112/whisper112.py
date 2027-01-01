"""Distinguish a legacy map sliver from a parcel or operating-boundary match."""

from maps112 import *
import snowrecon_field102 as field


def run():
    p = geos(CACHE)
    i = "16-012-0004"
    u = ROOT + "Planning/Whisper_Ridge/MapServer/0"
    (row,) = [
        (v, g) for v, g in shapes(u, p[i], "tax_id") if g.intersection(p[i]).area > 0
    ]
    key = row[0]["tax_id"]
    g = row[1]
    parcel = shapes(C, p[i], "tax_id", "tax_id=" + literal(i))
    (current,) = [a for _, a in parcel]
    z = shapes(
        ROOT + "Planning/Zoning/MapServer/1", p[i], "tax_id", "tax_id=" + literal(i)
    )
    (old,) = [a for _, a in z]
    return dict(
        same_id=bool(key and key.replace("-", "") == i.replace("-", "")),
        has_id=bool(key),
        sgid_overlap_m2=p[i].intersection(g).area,
        depth_m=field.edge.ob.overlap(p[i], p[i].intersection(g))["max_depth_m"],
        width_m=field.a.m.width(p[i].intersection(g)),
        county_current=distance(current, g),
        county_zone=distance(old, g),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        write(D / "whisper.json", run())
