from edges import *
from collections import Counter
from snowrecon_rank_mt55 import width
from snowrecon_owner_blocks import overlap
from snowrecon_top_leads import SMA

STATE = "https://gis.trustlands.utah.gov/mapping/rest/services/Land_Ownership/FeatureServer/0"


def boundary(p, public, edge):
    gap = p.distance(edge) if not edge.is_empty else None
    cut = p.intersection(public)
    v = dict(gap_m=gap, area_m2=cut.area)
    if cut.area:
        o = overlap(p, cut)
        v.update(
            width_m=width(cut), depth_m=o["max_depth_m"], strip=o["status"] == "strip"
        )
    v["ok"] = bool(
        gap is not None
        and gap <= 5
        and (not cut.area or (v["strip"] and v["width_m"] <= 5 and v["depth_m"] <= 5))
    )
    return v, p.difference(cut)


def clipped(tree, rect):
    return sh.union_all(
        [
            sh.make_valid(sh.clip_by_rect(tree.geometries[i], *rect.bounds))
            for i in tree.query(rect)
        ]
    )


def screen():
    pts = load(W / "inside.gz")
    trees = [sh.STRtree(x) for x in pad()]
    fwd = project(32612, 5070)
    back = project(5070, 32612)

    @lru_cache(400)
    def tile(x, y):
        rect = sh.box(x - 10000, y - 10000, x + 20000, y + 20000)
        return [clipped(t, rect) for t in trees]

    out = {}
    remain = {}
    for k, geo in pts.items():
        p = transform(fwd, sh.geometry.shape(geo))
        a, b, c, d = p.bounds
        edge, pub = (
            tile(int(a // 10000) * 10000, int(b // 10000) * 10000)
            if max(c - a, d - b) < 9000
            else [clipped(t, p.envelope.buffer(100)) for t in trees]
        )
        info, g = boundary(p, pub, edge)
        out[k] = info
        if info["ok"]:
            remain[k] = sh.geometry.mapping(transform(back, g))
    dump(W / "pad.gz", out)
    dump(W / "remain.gz", remain)
    print(len(out), len(remain), Counter(k.split("|")[0] for k in remain))


if __name__ == "__main__":
    screen()
