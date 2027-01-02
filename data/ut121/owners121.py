from search121 import *
from schema121 import urls
from source111 import query, literal
import maps112

url = urls[0] + "/0"
cols = "Parcel_Number,Owner_Name,Mailing_Address_Line_1,Mailing_Address_Line_2,Mailing_Address_City,Mailing_Address_State,Mailing_Address_Zip"


def fingerprint(c, a):
    names = cols.split(",")[1:]
    name, l1, l2, city, state, z = [str(a[k] or "").strip() for k in names]
    entity = f.s.normalize(name)
    mail = f.s.ut63.tuple_key(l1 + " " + l2, city + " " + state, z)
    if (
        entity
        and mail
        and entity not in ("UNKNOWN", "REDACTED", "PRIVATE", "WITHHELD", "N A")
    ):
        return entity, mail


def prior():
    rows = {
        k.split("|")[-1]: v
        for k, v in read("data/ut94/review.json")["lots"].items()
        if "|Sevier|" in k
    }
    ids = set(rows) | {
        a["parcel"] for v in rows.values() for a in v["neighbours"] if a["private"]
    }
    d = {}
    r = {}
    try:
        for a in query(
            url, cols, "Parcel_Number IN (" + ",".join(map(literal, sorted(ids))) + ")"
        ):
            x = a["attributes"]
            k = x["Parcel_Number"]
            d[k] = fingerprint("Sevier", x) if k not in d else None
    except Exception as e:
        print(type(e).__name__)
    for i, v in rows.items():
        r[i] = dict(verified=bool(d.get(i)), contacts=[])
        for a in v["neighbours"]:
            j = a["parcel"]
            why = (
                "other class"
                if not a["private"]
                else (
                    "unknown"
                    if not d.get(i) or not d.get(j)
                    else "same" if d[i] == d[j] else "different"
                )
            )
            r[i]["contacts"].append(dict(lot=j, edge=a["shared_m"], relation=why))
    m.save("prior-ring", r)
    print(
        len(d),
        sum(bool(x) for x in d.values()),
        [
            (k, a["lot"])
            for k, v in r.items()
            for a in v["contacts"]
            if a["relation"] == "same"
        ],
    )


if __name__ == "__main__":
    with live():
        prior()
