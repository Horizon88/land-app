"""Run 160 starts, with every end kept on its original lattice."""

from snowrecon_b71_r21_land import *


def screen():
    setup20()
    g = read(U / "groups")
    parts = pickle.loads((U / "parts").read_bytes())
    roads = [(k, line) for k in g["road"] for line, _ in n.road.features(k, 32654)]
    tree = sh.STRtree([x[1] for x in roads])
    rows = {}
    cache = {}
    for i, (h, p) in enumerate(parts.items()):
        if i % 250 == 0:
            print(i, flush=True)
        inner = p.buffer(-10)
        if inner.is_empty:
            rows[h] = dict(reason="no 10 m inset", area=p.area)
            continue
        key = sha(sh.normalize(inner).wkb)
        if key in cache:
            rows[h] = dict(same=cache[key])
            continue
        cache[key] = h
        sh.prepare(inner)
        pts = v.m.free.lift.lattice(inner)
        if not len(pts):
            rows[h] = dict(reason="empty lattice", area=inner.area)
            continue
        nodes = sh.points(pts)
        idx = tree.nearest(nodes)
        dist = sh.distance(nodes, tree.geometries[idx])
        j = int(dist.argmin())
        r = dict(
            bases=int((dist <= 1000).sum()),
            point=list(v.geo(nodes[j]).coords[0]),
            knownRoad=float(dist[j]),
            tile=roads[idx[j]][0],
            lattice=len(pts),
        )
        rows[h] = r
        if not r["bases"]:
            r["reason"] = "no cached corridor start"
            continue
        r["reason"] = "trial"
    write(U / "screen", rows)
    print(Counter(t.get("reason", "same") for t in rows.values()), flush=True)


if __name__ == "__main__":
    screen()
