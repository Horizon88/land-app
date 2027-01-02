"""Hold the diagnostic stop fixed. A different parcel cannot shorten its TIGER gap."""

from native127 import *
from itertools import combinations


def guard(k, a, kept):
    sw = a["sweep"]
    core = sorted(i for i, t in a["track_m"].items() if any(t.values()))
    assert core
    more = sorted(set(sw["lots"]) - set(core))
    subs = {}
    z, tr, info = old.grid(W, k)
    for n in range(len(more) + 1):
        for extra in combinations(more, n):
            ids = sorted(core + list(extra))
            p = sh.union_all([sh.from_wkb(kept[i]["retained"]) for i in ids])
            v = subs["+".join(ids)] = {"connected": p.geom_type == "Polygon"}
            if not v["connected"]:
                continue
            fit = v["fit"] = e.fitted(p)
            if not n:
                fixed = fit
            job = mt.f.n.row(k, transform(edge.ll, p))
            epsg, part, inv = mt.rt.project(job)
            assert epsg == info["epsg"]
            win = z, tr, job, part, inv
            if fit["status"] == "qualified":
                v["terrain"] = mt.terrain(win, dict(sw, fit=fit))
            if fixed["status"] == "qualified":
                v["fixed_days"] = mt.terrain(win, dict(sw, fit=fixed))["days"]
    key = next(
        (
            i
            for i, v in subs.items()
            if v.get("fixed_days", 0) >= 3 and v.get("terrain", {}).get("days", 0) >= 3
        ),
        "+".join(core),
    )
    print(k, key, subs[key]["fit"]["floor_m"], flush=True)
    return dict(
        subsets=subs,
        governing=key,
        roles={
            i: (
                "route"
                if i in core
                else "capacity" if i in key.split("+") else "centroid_only"
            )
            for i in sw["lots"]
        },
    )


if __name__ == "__main__":
    out = {}
    for n, tag in enumerate(read(W / "shapes")):
        k = f"grid{n}"
        a = read(W / (k + ".result"))
        a["grid"] = read(W / (k + ".info"))
        a["guard"] = guard(k, a, read(W / "new-kept"))
        out[tag] = a
    save(D / "native.json", out)
