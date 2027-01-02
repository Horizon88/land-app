from group120 import *


def select():
    groups = m.load("groups")
    seen = {}
    rows = []
    shapes = grid.load(m.W / "polygons.gz")
    journeys = []
    for g in groups:
        c = g["county"]
        for v in g["layouts"]:
            if "key" not in v:
                continue
            k = v["key"]
            ids = v["lots"]
            key = (c, tuple(sorted(ids)))
            if key in seen:
                v["duplicate_of"] = seen[key]
                continue
            seen[key] = k
            p = sh.from_wkb(shapes[k])
            journeys.append(
                [k, None, None, sh.geometry.mapping(transform(grid.inv, p))]
            )
            rows.append(
                dict(
                    v,
                    scope="SGID",
                    county=c,
                    flags={i: g["flags"][i] for i in ids},
                    available_fit=v["fit"],
                    identity=g["identity"],
                    geometry=sh.geometry.mapping(p),
                )
            )
    data = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut120", journeys)]
    )
    for v in rows:
        v["travel"] = travel(data, v["key"])
    rows.sort(key=score)
    jobs = [
        v for v in rows if v["fit_status"] == "qualified" and v["status"] == "estimate"
    ][:15]
    for v in rows:
        v["shortlist"] = v in jobs
        print(
            v["key"],
            v["lots"],
            v["fit_status"],
            round(v.get("high_m", 0) - (v["fit"]["floor_m"] or 0)),
            round(v.get("r_p90_m", 0)),
            len(list(b.products("UT", sh.geometry.shape(v["geometry"])))),
            v["shortlist"],
        )
    m.save("groups", groups)
    m.save("uintas", rows)


if __name__ == "__main__":
    select()
