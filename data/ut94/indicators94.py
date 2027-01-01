"""Treat string-valued zero house counts as zero, and preserve nulls."""

from public94 import *
from native92 import geos


def run():
    out = {}
    for c in ["Beaver", "Sevier", "Summit"]:
        keys = read(W / "slots") if c == "Summit" else geos()
        ids = [k.split("|")[-1] for k in keys if k.split("|")[1] == c]
        q = get(
            us72.LIR.replace("Cache", c) + "/query",
            f="json",
            where=ut63.clause(ids),
            outFields="PARCEL_ID,HOUSE_CNT,BLDG_SQFT",
            returnGeometry="false",
        )
        for f in q["features"]:
            a = f["attributes"]
            counts = [
                float(a[k])
                for k in ["HOUSE_CNT", "BLDG_SQFT"]
                if a[k] not in [None, ""]
            ]
            out["UT|" + c + "|" + a["PARCEL_ID"]] = (
                any(n > 0 for n in counts) if counts else None
            )
    assert set(out) == set(geos()) | set(read(W / "slots"))
    write(W / "built94", out)
    print(Counter(out.values()))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
