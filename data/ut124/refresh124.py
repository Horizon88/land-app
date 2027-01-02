from identity124 import *
from fit124 import run as fits

tax = ic + "TaxParcels_ZoningSearch/FeatureServer/0"
columns = "Parcel,Name_1,Mailing_Address,PO,City,State,Zip,Year"


def taxkey(a):
    return ad.norm(a["Name_1"]), ad.address(
        " ".join(str(a[s] or "") for s in ("Mailing_Address", "PO")),
        a["City"],
        a["State"],
        a["Zip"],
    )


def refresh():
    rows = query(
        old["source"],
        where="PARCEL_ID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCEL_ID,OWN_TYPE",
        outSR=32612,
        geometryPrecision=4,
        returnGeometry="true",
    )
    g = {
        i: sh.union_all(
            [
                sh.make_valid(f.s.geometry(r["geometry"]))
                for r in rows
                if r["attributes"]["PARCEL_ID"] == i
                and r["attributes"]["OWN_TYPE"] == "Private"
            ]
        )
        for i in ids
    }
    bank = f.query("Iron", sh.union_all(list(g.values())).buffer(100))
    assert all(bank[i, "Private"].equals(g[i]) for i in ids)
    with patch.object(
        f, "cached", lambda c: {i: p for (i, t), p in bank.items() if t == "Private"}
    ):
        fits()
    run()


def compare():
    owner = m.load("ownership")
    lots = owner["lots"]
    where = "Parcel IN (" + ",".join(map(repr, lots)) + ")"
    rows = query(tax, where=where, outFields=columns, returnGeometry="false")
    public = query(
        url,
        where=where.replace("Parcel IN", "SERIAL IN"),
        outFields=fields,
        returnGeometry="false",
    )
    ts = []
    for i, x in lots.items():
        records = [v["attributes"] for v in rows if v["attributes"]["Parcel"] == i]
        values = {taxkey(a) for a in records}
        names = {
            ad.norm(v["attributes"]["OWNER"])
            for v in public
            if v["attributes"]["SERIAL"] == i
        }
        t = next(iter(values)) if len(values) == 1 else None
        complete = bool(t and all(t) and names == {t[0]})
        block = None
        if complete and x["coverage"] > 0.95:
            if t not in ts:
                ts.append(t)
            block = "B%02d" % (ts.index(t) + 1)
        x.update(
            complete=complete,
            block=block,
            tax_rows=len(records),
            entity_agrees=bool(t and names == {t[0]}),
        )
        if i in ids:
            print(i, block, len(records), x["entity_agrees"], flush=True)
    owner.update(
        comparison=tax,
        layouts={
            k: (
                "same_block_verified"
                if len({lots[i]["block"] for i in k.split("+")}) == 1
                and lots[ids[0]]["block"]
                else "ownership_unverified"
            )
            for k in iron["layouts"]
        },
    )
    m.save("ownership", owner)


if __name__ == "__main__":
    with live():
        refresh()
        compare()
        adams()
