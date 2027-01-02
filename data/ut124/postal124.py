"""Cross-check the entire postal suffix on the block, beyond the standard five digits."""

from refresh124 import *


def run():
    rows = m.load("ownership")["lots"]
    needed = sorted(
        set(ids) | {i for i, x in rows.items() if x["block"] == rows[ids[0]]["block"]}
    )
    data = query(
        tax,
        where="Parcel IN (" + ",".join(map(repr, needed)) + ")",
        outFields=columns,
        returnGeometry="false",
    )

    def strict(i):
        return {
            (taxkey(x["attributes"]), key(x["attributes"]["Zip"]))
            for x in data
            if x["attributes"]["Parcel"] == i
        }

    reference = strict(ids[0])
    assert len(reference) == 1 and all(next(iter(reference))[0])
    flags = {i: strict(i) == reference for i in needed}
    print(flags)
    assert all(flags[i] == (rows[i]["block"] == rows[ids[0]]["block"]) for i in flags)
    m.save("postal", flags)


if __name__ == "__main__":
    with live():
        run()
