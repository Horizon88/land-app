"""Unverified identities cannot form an extension. Retain full private contact evidence."""

from lane123 import *
from rank121 import near
from group120 import screen


def run():
    a = m.load("inventory")
    out = m.load("groups") if (m.D / "groups.json").exists() else []
    if out and out[-1].get("error") == "AssertionError":
        m.save("expanded", out.pop())
    for c in counties:
        bank = f.load(c)
        eligible = [
            r for r in a if r["county"] == c and r["status"] == "missing coverage"
        ]
        ranked = sorted(
            [r for r in eligible if "rank_m" in r], key=lambda r: -r["rank_m"]
        )
        others = sorted(
            [r for r in eligible if "rank_m" not in r],
            key=lambda r: (-r["fit"]["n"], -r["area_m2"]),
        )
        for seed in ranked + others[:4]:
            i = seed["lot"]
            if any(v["county"] == c and v["anchor"] == i for v in out):
                continue
            v = dict(
                key="L%02d" % (len(out) + 1),
                county=c,
                anchor=i,
                lots=[i],
                identity="ownership_unverified",
                ring=[],
                proxy_median_m=seed.get("rank_m"),
                observations=seed.get("observations", []),
            )
            out.append(v)
            try:
                lots = f.query(c, bank[i].buffer(70))
                p = lots[i, "Private"]
                envelope = bank[i].envelope
                for _ in range(3):
                    if envelope.buffer(65).covers(p):
                        break
                    envelope = p.envelope
                    lots = f.query(c, p.buffer(70))
                    p = lots[i, "Private"]
                assert envelope.buffer(65).covers(p)
                for (j, kind), g in lots.items():
                    if j == i or g.distance(p) > 5:
                        continue
                    e = p.boundary.intersection(g.boundary).length
                    v["ring"].append(
                        dict(
                            lot=j,
                            edge_m=e,
                            gap_m=p.distance(g),
                            overlap_m2=p.intersection(g).area,
                            reason=(
                                "other class"
                                if kind != "Private"
                                else (
                                    "no positive edge"
                                    if not e
                                    else "ownership_unverified"
                                )
                            ),
                        )
                    )
                v["flags"] = f.flags(c.replace(" ", ""), {i: p})
                q, checks = f.clip(p)
                v.update(checks=checks, remaining_m2=q.area)
                if q.is_empty:
                    v["status"] = "no retained area"
                else:
                    g = f.transform(f.grid.inv, q)
                    fit = f.n.nw.snow(g)
                    v.update(
                        fit=fit,
                        fit_status=f.grade(fit),
                        origin=list(g.centroid.coords[0]),
                        geometry=f.sh.geometry.mapping(q),
                        rule10=screen(q),
                        status=(
                            "insufficient stations" if fit["n"] < 6 else f.grade(fit)
                        ),
                    )
                    near(v)
            except Exception as e:
                import traceback

                v.update(
                    status="missing_geometry", error=type(e).__name__, stamp=m.stamp()
                )
                print(
                    [(t.name, t.lineno) for t in traceback.extract_tb(e.__traceback__)]
                )
            print(c, i, len(v["ring"]), v["status"], flush=True)
            m.save("groups", out)
    trips = [
        [
            v["key"],
            None,
            None,
            f.sh.geometry.mapping(
                f.transform(f.grid.inv, f.sh.geometry.shape(v["geometry"]))
            ),
        ]
        for v in out
        if "geometry" in v
    ]
    data = f.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut123", trips)]
    )
    for v in out:
        if "geometry" in v:
            v["travel"] = f.travel(data, v["key"])
    m.save("groups", out)


if __name__ == "__main__":
    with live():
        run()
