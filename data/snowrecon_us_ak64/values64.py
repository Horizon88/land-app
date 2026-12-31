"""Only retain absolute threshold flags. No comparable density cohort here."""

from ledger64 import SOURCES, fetch
from floor64 import D, read, save
from snowrecon_lot_flags import ABSOLUTE

FIELDS = {
    "anchorage": ("Parcel_ID", "Appraised_Total_Value", "Appraised_Building_Value"),
    "kenai": ("PARCEL_ID", "ASSESSED_VALUE", "IMPROVEMENT_VALUE"),
    "fairbanks": ("PAN", "Total_Value", "Improvements"),
}


def build():
    out = {}
    for b, fields in FIELDS.items():
        pid, total, imp = fields
        ids = read(D / (b + ".json"))["ids"]
        values = ",".join(ids if b == "fairbanks" else map(repr, ids))
        data = fetch(
            SOURCES[b]["url"],
            where=f"{pid} IN ({values})",
            outFields=",".join(fields),
            returnGeometry="false",
        )
        for f in data["features"]:
            a = f["attributes"]
            out[str(a[pid])] = {
                kind: (
                    a[key] >= ABSOLUTE[kind]
                    if isinstance(a[key], (int, float))
                    else None
                )
                for kind, key in [("total", total), ("buildings", imp)]
            }
        assert set(ids) <= set(out)
    for i in read(D / "matsu.json")["ids"]:
        out[i] = dict(total=None, buildings=None)
    save(D / "values.json", dict(thresholds=ABSOLUTE, density="unknown", flags=out))


if __name__ == "__main__":
    build()
