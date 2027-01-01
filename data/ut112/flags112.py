from maps112 import *
import snowrecon_lot_flags as fl


def audit():
    lots = s.get_geo(
        "Cache", [i for i, r in read(D / "contacts.json").items() if "checks" in r]
    )
    area = sh.union_all(list(lots.values()))
    named = sh.union_all(
        [
            g
            for a, g in shapes(
                ROOT + "Planning/Powder_Mountain_KMZ/MapServer/3",
                area.buffer(12000),
                "name",
            )
            if a["name"] == "Powder Mountain Boundary"
        ]
    )
    assert not named.is_empty
    out = {}
    for i, g in lots.items():
        rec = out[i] = dict(powder=distance(g, named))
        try:
            u, k, _, _, v, ac, _ = fl.sources("UT", "Cache")
            row = one(u.removesuffix("/query"), k, i, v + "," + ac + ",BLDG_SQFT")
            rec.update(fl.valuation(row[v], row[ac], None), sqft=row["BLDG_SQFT"])
        except Exception as e:
            rec["valuation_error"] = error(e)
        try:
            rec["footprint_m2"] = (
                sh.union_all([h for _, h in shapes(fl.MS, g, "OBJECTID")])
                .intersection(g)
                .area
            )
        except Exception as e:
            rec["building_error"] = error(e)
    return out


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        write(D / "flags.json", audit())
