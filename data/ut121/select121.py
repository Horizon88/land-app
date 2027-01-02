from corners121 import *
from pathlib import Path


def select():
    groups = m.load("groups")
    bank = f.grid.load(m.W / "polygons.gz")
    seen = {}
    rows = []
    trips = []
    for group in groups:
        c = group["county"]
        for v in group["layouts"]:
            if "key" not in v:
                continue
            sig = c, tuple(sorted(v["lots"]))
            if sig in seen:
                v["duplicate_of"] = seen[sig]
                continue
            k = v["key"]
            seen[sig] = k
            p = f.sh.from_wkb(bank[k])
            trips.append(
                [k, None, None, f.sh.geometry.mapping(f.transform(f.grid.inv, p))]
            )
            rows.append(
                dict(
                    v,
                    county=c,
                    identity=group["identity"],
                    flags={i: group["flags"][i] for i in v["lots"]},
                    geometry=f.sh.geometry.mapping(p),
                )
            )
    data = f.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut121", trips)]
    )
    rows.sort(key=lambda v: (bool(v["rule10"]["intersections"]), gr.score(v)))
    selected = set()
    polygons = {r["key"]: f.sh.geometry.shape(r["geometry"]) for r in rows}
    coincident = {
        k
        for k, p in polygons.items()
        if any(k != j and p.equals(q) for j, q in polygons.items())
    }
    for r in rows:
        k = r["key"]
        r["travel"] = f.travel(data, k)
        r["shortlist"] = False
        if r["rule10"]["intersections"]:
            r["outcome"] = r["rule10"]["status"]
        elif r["fit_status"] != "qualified":
            r["outcome"] = r["fit_status"]
        elif r["status"] != "estimate":
            r["outcome"] = r["status"]
        else:
            group = k.split("-")[0]
            pair = len(r["lots"]) > 1
            if k in coincident:
                r["outcome"] = "coincident SGID footprints · unresolved"
            elif (group, pair) in selected or len(selected) >= 15:
                r["outcome"] = "outside shortlist"
            else:
                selected.add((group, pair))
                r.update(shortlist=True, outcome="native check")
                print(
                    k,
                    r["county"],
                    round(r["r_p90_m"]),
                    round(r["high_m"] - r["fit"]["floor_m"]),
                    len(list(f.b.products("UT", f.sh.geometry.shape(r["geometry"])))),
                )
    m.save("groups", groups)
    m.save("layouts", rows)


if __name__ == "__main__":
    select()
