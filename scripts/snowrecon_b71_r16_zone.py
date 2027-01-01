from snowrecon_b71_r16_roads import *
from snowrecon_b71_r13_gain import sampler, profile, bar


def zone():
    setup16()
    a = read(L / "groups")
    mask = pickle.loads((L / "mask").read_bytes())
    print("missing roads", [u for u in a["roadKeys"] if not locate16(u).exists()], flush=True)
    tree = sh.STRtree([line for u in a["roadKeys"] for line, _ in n.road.features(u, 32654)])
    info = {}
    need = set()
    for group, refs in a["groups"]:
        parts = []
        for m in sh.get_parts(sh.union_all([mask[i] for i in group], grid_size=1e-6)):
            h = sha(m.normalize().wkb)
            parts.append(h)
            if h in info:
                continue
            points = bar.lattice(m.buffer(-10))
            r = info[h] = dict(count=len(points), area=m.area)
            if not len(points):
                continue
            pts = sh.points(points)
            ds = sh.distance(pts, tree.geometries[tree.nearest(pts)])
            i = ds.argmin()
            valid = np.flatnonzero(ds <= 1000)
            r.update(point=list(v.geo(pts[i]).coords[0]), distance=float(ds[i]), valid=len(valid))
            if len(valid):
                keys = v.tilekeys(v.geo(m))
                need.update(u for u in keys if not locate16(u).exists())
                r.update(keys=keys)
                (L / ("zone" + h)).write_bytes(pickle.dumps((m, points, ds)))
        a.setdefault("components", []).append(parts)
    print(
        len(info),
        sum("keys" in r for r in info.values()),
        len(need),
        min(x.get("distance", math.inf) for x in info.values()),
    )
    write(L / "zone", dict(a, info=info, need=sorted(need)))


if __name__ == "__main__":
    zone()
