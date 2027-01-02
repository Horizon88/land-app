"""In-memory comparison on spatially matched public tax polygons."""

from blocks120 import *
from corners117 import s
import re

sources = {
    "Duchesne": (
        "https://services1.arcgis.com/nSnGtAgSmNZcvEzK/arcgis/rest/services/Duchesne_County___Parcels__Dec_31__2025_/FeatureServer/171",
        "ParcelID,Parcel,Serial,Owner_Name,Second_Own,Mailing_Ad,Mailing__1,City,State,Zip",
    ),
    "Daggett": (
        "https://services6.arcgis.com/vwXcbukl07DNCbkC/arcgis/rest/services/TaxParcelService/FeatureServer/0",
        "PARCEL_ID,Serial,Name1,Name2,Add1,Add2,City,State,Zip",
    ),
    "Uintah": (
        "https://services2.arcgis.com/hXpEabPCti3ndOBX/arcgis/rest/services/Uintah_County_Parcels/FeatureServer/0",
        "TAX_NUM,SERIALNUM,OWNER,ADDRESS_1,MCITY,MSTATE,MZIP",
    ),
}


def attrs(c, p):
    url, cols = sources[c]
    return b.shapes(url, p, cols)


if __name__ == "__main__":
    with live():
        for c, (url, cols) in sources.items():
            try:
                v = requests.get(url, params={"f": "json"}).json()
                print(
                    c,
                    v.get("geometryType"),
                    [a["name"] for a in v["fields"]][:55],
                    flush=True,
                )
            except Exception as ex:
                print(c, type(ex).__name__)


def fingerprint(c, a):
    keys = {
        "Duchesne": (
            "Owner_Name Second_Own",
            "Mailing_Ad Mailing__1",
            "City State",
            "Zip",
        ),
        "Daggett": ("Name1 Name2", "Add1 Add2", "City State", "Zip"),
        "Uintah": ("OWNER", "ADDRESS_1", "MCITY MSTATE", "MZIP"),
    }

    def fields(key):
        return " ".join(str(a[x]).strip() for x in key.split() if a[x])

    name, street, city, code = map(fields, keys[c])
    entity = s.normalize(name)
    mail = s.ut63.tuple_key(street, city, code)
    if (
        entity
        and mail
        and entity not in ("UNKNOWN", "REDACTED", "PRIVATE", "WITHHELD", "N A")
    ):
        return entity, mail


def match(c, lot, records):
    hits = [
        (a, lot.intersection(g).area / max(g.area, lot.area))
        for a, g in records
        if g.intersects(lot)
    ]
    valid = [a for a, coverage in hits if coverage >= 0.99]
    return (fingerprint(c, valid[0]) if len(valid) == 1 else None), max(
        [v for a, v in hits], default=0
    )
