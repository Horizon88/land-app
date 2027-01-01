"""Prove the minimum over all base points, including road tiles outside the buffer."""

from snowrecon_b71_r16_zone import *


def prove():
    setup16()
    z = read(L / "zone")
    mask = pickle.loads((L / "mask").read_bytes())
    union16 = sh.union_all(list(mask.values()))
    keys = zone_keys(union16.buffer(600))
    present = [u for u in keys if locate16(u).exists()]
    missing = [v.local(n.road.bounds(u)) for u in keys if u not in present]
    tree = sh.STRtree([line for u in present for line, _ in n.road.features(u, 32654)])
    unknown = sh.STRtree(missing)
    seen = set()
    for (group, _), parts in zip(z["groups"], z["components"]):
        for m, h in zip(sh.get_parts(sh.union_all([mask[i] for i in group], grid_size=1e-6)), parts):
            if h in seen:
                continue
            seen.add(h)
            r = z["info"][h]
            if not r["count"]:
                continue
            points = sh.points(bar.lattice(m.buffer(-10)))
            ds = sh.distance(points, tree.geometries[tree.nearest(points)])
            i = ds.argmin()
            assert int((ds <= 1000).sum()) == r["valid"]
            bound = (
                float(sh.distance(points, unknown.geometries[unknown.nearest(points)]).min()) - 2
                if missing
                else 1600
            )
            r.update(
                point=list(v.geo(points[i]).coords[0]),
                distance=float(ds[i]),
                unseen=bound,
                exact=bool(ds[i] <= bound),
            )
            if r["valid"]:
                t = r["fit"] = read(L / ("fit" + h))
                assert t["reason"] in ("pitch", "clearance", "cross") and t["margin"] > 0
                road = n.road.nearest(t["line"][0])
                assert road["exact"] and abs(road["m"] - t["road"]) < 1e-6
                t["proof"] = {k: road[k] for k in ("point", "key", "kind", "m")}
    z["tested"] = present
    z["results"] = []
    for parts in z["components"]:
        possible = [h for h in parts if z["info"][h].get("count")]
        h = min(
            possible,
            key=lambda h: (
                -["road", "clearance", "pitch", "cross"].index(
                    z["info"][h].get("fit", {}).get("reason", "road")
                ),
                z["info"][h].get("fit", {}).get("margin", z["info"][h]["distance"] - 1000),
            ),
        )
        r = z["info"][h]
        z["results"].append(
            [
                h,
                r.get("fit", {}).get("reason", "road"),
                r.get("fit", {}).get("margin", r["distance"] - 1000),
            ]
        )
    print(Counter(x[1] for x in z["results"]), sum(not r.get("exact", True) for r in z["info"].values()))
    write(L / "proof", z)


if __name__ == "__main__":
    prove()
