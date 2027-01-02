"""Recheck each distinct closest valid trial start on the directed graph."""

from snowrecon_b71_r21_void import *
from snowrecon_b71_r20_access import network


def run():
    setup20()
    records = read(U / "fit")
    starts = sorted({tuple(t["point"]) for t in records.values()})
    local = pickle.loads((C / "chubu/local").read_bytes())
    ski = [v.local(g) for i, t, g in local if "piste:type" in t or "aerialway" in t]
    raw = all_lots("15225")
    tree = sh.STRtree(raw)
    idx = sorted({int(j) for x in ski for j in tree.query(v.geo(x), predicate="intersects")})
    lots = list(v.local(raw[idx]))
    ways = pickle.loads((C / "chubu/network").read_bytes())
    pool = facilities()
    lines = [line for k in read(U / "groups")["road"] for line, _ in n.road.features(k, 32654)]
    out = []
    for pt in starts:
        p = v.local(sh.Point(pt))
        seg = min(lines, key=p.distance)
        gate = list(v.geo(seg.interpolate(seg.project(p))).coords[0])
        route = network(ways, pt, gate, ski, lots)
        proof = n.road.nearest(pt)
        print(len(out), p.distance(seg), proof["exact"], route["avoid"] is not None, flush=True)
        out.append(
            dict(
                point=pt,
                gate=gate,
                proof=proof,
                travel=travel(pt, pool),
                gaps=route["gaps"],
                avoid=route["avoid"],
                minimum=route["minimum"],
            )
        )
    write(U / "routes", dict(rows=out, screened=ids(raw[idx])))


if __name__ == "__main__":
    run()
