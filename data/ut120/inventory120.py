from forest120 import *


def proxy(p):
    try:
        return coarse(p)
    except (ValueError, KeyError, AssertionError, OSError):
        return estimate(p)


def inventory():
    old = exclusions()
    out = []
    forest_edge = forest().boundary
    for c in COUNTIES:
        geos = load(c)
        for i, g in sorted(geos.items()):
            gap = forest_edge.distance(g)
            a = dict(
                county=c,
                lot=i,
                area_m2=g.area,
                gap_m=gap,
                origin=list(transform(grid.inv, g).centroid.coords[0]),
            )
            out.append(a)
            if i.startswith("unkeyed"):
                a["status"] = "unkeyed"
            elif i in old:
                a["status"] = "prior or excluded"
            elif gap > 5:
                a["status"] = "outside 5 m edge search"
            elif not g.area:
                a["status"] = "no area"
            else:
                try:
                    a["fit"] = n.nw.snow(transform(grid.inv, g))
                    a["fit_status"] = grade(a["fit"])
                    if g.envelope.area > 120e6:
                        a["status"] = "large window pending"
                    else:
                        a.update(proxy(g))
                        a["status"] = (
                            "estimate" if "r_p90_m" in a else "missing coverage"
                        )
                except Exception as ex:
                    a["status"] = "pending " + type(ex).__name__
        print(
            c,
            len(geos),
            Counter(r["status"] for r in out if r["county"] == c),
            flush=True,
        )
        m.save("inventory", out)


if __name__ == "__main__":
    inventory()
