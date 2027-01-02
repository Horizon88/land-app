from sources125 import *
from shapely.ops import substring


def sales():
    with patch.object(title, "BASE", "90d95ad7247e46d37616c84af03f70d0427a7e53"):
        sources, hits = title.sales(
            [
                dict(
                    id=i,
                    state="UT",
                    geometry=sh.geometry.mapping(f.transform(f.grid.inv, p)),
                    lots=[i],
                )
                for i, p in lots.items()
            ]
        )
    m.save(
        "sales",
        dict(
            files=[{k: r[k] for k in ["file", "sha256", "refreshed"]} for r in sources],
            lots={
                i: {
                    k: v[k]
                    for k in ["listed_count", "checked_on", "radius_m", "result"]
                }
                for i, v in hits.items()
            },
        ),
    )


def winter():
    line = sh.LineString(prior("results")["IR01"]["endpoints"]["longest"]["connector"])
    src = read("data/snowrecon_us_mt_subdiv/iron.json")
    out = dict(
        geometry=sh.geometry.mapping(line),
        length_m=line.length,
        passage="unknown",
        winter="unknown",
        segments=[],
    )
    for k, u, cols in [
        ("county", src["county_roads"], "OBJECTID_1,MAINTJURIS"),
        ("state", src["UDOT"], "roadname,routepriority,servicestatus"),
    ]:
        v = out[k] = dict(source=u)
        try:
            fs = query(
                u,
                where="1=1",
                outFields=cols,
                returnGeometry="true",
                **envelope(line.buffer(3000), 32612)
            )
            paths = [
                sh.LineString(path)
                for r in fs
                if r.get("geometry")
                for path in r["geometry"]["paths"]
            ]
            v.update(
                records=len(fs),
                road_end_gap_m=min(
                    (g.distance(sh.Point(line.coords[-1])) for g in paths), default=None
                ),
                alignment_m=sum(g.intersection(line.buffer(5)).length for g in paths),
            )
        except Exception as e:
            v["unknown"] = type(e).__name__
    bank = f.query("Iron", line.buffer(35))
    breaks = {0, line.length}
    for g in bank.values():
        for q in sh.get_parts(line.intersection(g.boundary)):
            breaks.update(line.project(sh.Point(x)) for x in q.coords)
    for a, b in zip(sorted(breaks), sorted(breaks)[1:]):
        mid = line.interpolate((a + b) / 2)
        out["segments"].append(
            dict(
                from_m=a,
                to_m=b,
                length_m=b - a,
                parcels=[
                    dict(lot=i, kind=t) for (i, t), g in bank.items() if g.covers(mid)
                ],
                winter="unknown",
                right="unknown",
            )
        )
    m.save("winter", out)


if __name__ == "__main__":
    with live():
        winter()
        sales()
