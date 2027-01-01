from blocks113 import *
import snowrecon_lot_flags as fl


def lookup(i):
    u, cols = urls["Wasatch"]
    try:
        where = " OR ".join(
            k + "=" + literal(v)
            for k in ["Parcel", "Serial_1", "PARCEL_ID"]
            for v in [i, i.replace("-", "")]
        )
        fs = query(u, cols, where)
        if len(fs) != 1:
            return ("ambiguous" if fs else "no alternate key"), None
        v = fs[0]["attributes"]
        return token(v)
    except Exception as e:
        return error(e), None


def flags(lots):
    u = fl.sources("UT", "Wasatch")[0].removesuffix("/query")
    q = dict(
        features=query(
            u,
            "PARCEL_ID,TOTAL_MKT_VALUE,PARCEL_ACRES,BLDG_SQFT",
            s.ut63.clause(sorted(lots)),
        )
    )
    out = {}
    for f in q["features"]:
        v = f["attributes"]
        out[v["PARCEL_ID"]] = dict(
            sqft=v["BLDG_SQFT"],
            **fl.valuation(v["TOTAL_MKT_VALUE"], v["PARCEL_ACRES"], None)
        )
    assert set(out) == set(lots)
    write(D / "flags.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run(lookup)
        flags(read(D / "blocks.json")["lots"])
