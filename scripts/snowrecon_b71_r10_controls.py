"""Offline replay on the original footprints, with explicit straight-line witnesses."""

from snowrecon_b71_r9_native import *
import snowrecon_r146 as terrain
from snowrecon_b71_r7_controls import controls


def witness(g):
    inner = g.buffer(-10)
    for p in forest.polygons(inner):
        a = sh.get_coordinates(p.convex_hull)
        if np.ptp(a, axis=0).sum() < 300:
            continue
        for angle in range(0, 180, 5):
            from shapely.affinity import rotate

            z = rotate(p, angle, origin=(0, 0))
            x, y, u, w = z.bounds
            if u - x < 300:
                continue
            for offset in np.arange(y + 1, w, 5):
                for l in sh.get_parts(z.intersection(sh.LineString([(x - 1, offset), (u + 1, offset)]))):
                    if l.length >= 300:
                        return rotate(l, -angle, origin=(0, 0))


def replay():
    controls()
    d = read(terrain.inp.CRB_STATION)
    pp = terrain.free.prev.parts_of(d)
    gs = {
        x["shape"][:12]: terrain.free.geometry(x, pp)
        for x in d["rows"]
        if x["shape"][:12] in ("f7d3736202f7", "142aa46bd546", "15a79502001b")
    }
    a = read("docs/snowrecon_r149.json")
    gs["3555227"] = sh.union_all([shape(a["parcels"][k]["geometry"]) for k in a["lots"]])
    out = {}
    for k, g in gs.items():
        q = core.to_metres(g, 32654)
        line = witness(q)
        assert line is not None and q.covers(line) and q.boundary.distance(line) >= 9.999999
        b = terrain.bound(terrain.coarse(g))
        assert b["gain"] >= 80 and b["relief"] >= 145
        out[k] = dict(span=line.length, bound=b)
    setup()
    write(T / "snow", read("docs/snowrecon_b71_r9_ledger.json")["snow"])
    for d in read("docs/snowrecon_b71_r9.json")["rows"]:
        if not d.get("parcel"):
            continue
        k = d["id"]
        if "Kitashiga" in xs[k]["name"] or k.endswith("571aa8673811"):
            span = n.extent(
                sh.union_all([core.to_metres(shape(g), 32654) for g in d["parcel"]["geometry"]])
            )
            assert span == 179.39308562138586
            out[k] = span
        if k.endswith(("3c8ed6f366d6", "df704c5d2784")):
            p = read(C9)["rows"].get(k, prior[k])
            g = shape(p["land"]["geometry"])
            v0 = n.native.trial(g, v.source(g, v.tilekeys(g)), [d["lift"]], False, core.local_crs(g))[0]
            assert v0["drops"] == d["vote"]["drops"]
            out[k] = v0["median"]
    print(out)
    assert len(out) == 7
    write(T / "controls", out)


if __name__ == "__main__":
    replay()
