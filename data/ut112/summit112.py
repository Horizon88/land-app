from boundary112 import *
import gap111
from shapely.ops import substring


def audit():
    gap = gap111.audit()
    target = targets(SUMMIT)
    line = sh.LineString(
        read("data/ut110/stops.json")[SUMMIT]["supported"]["connector"]
    )
    (part,) = [
        v for v in read("data/ut111/Summit.json")["parts"] if v["status"] == "unknown"
    ]
    hole = substring(line, part["start_m"], part["end_m"])
    gap["alternates"] = {}
    for label, v in read("data/ut108/sources.json").items():
        if "Parcel" not in label:
            continue
        rec = gap["alternates"][label] = dict(url=v["url"])
        try:
            md = fetch(v["url"], params={"f": "json"}).json()
            oid = md["objectIdField"]
            key = (
                "PARCELID"
                if label == "TaxParcels"
                else next(
                    f["name"]
                    for f in md["fields"]
                    if f["name"].lower().endswith("serial")
                )
            )
            rows = shapes(v["url"], hole.buffer(1), key + "," + oid)
            rec["hits"] = []
            for a, g in rows:
                m = g.intersection(hole).length
                if m:
                    i = a[key]
                    known = i in ("CD-727", "CD-728", "CD-729")
                    hit = dict(
                        lot=i if known else "unidentified",
                        length_m=m,
                        status="same_block" if known else "unknown",
                    )
                    rec["hits"].append(hit)
                    if known:
                        continue
                    cols = {f["name"].upper(): f["name"] for f in md["fields"]}
                    fields = (
                        [
                            "OWNERNME1",
                            "PSTLADDRESS",
                            "ADDRESS2",
                            "PSTLCITY",
                            "PSTLSTATE",
                            "PSTLZIP5",
                        ]
                        if label == "TaxParcels"
                        else s.fields.split(",")[1:]
                    )
                    keys = [cols[k] for k in fields if k in cols]
                    if not keys:
                        continue
                    attrs = one(v["url"], oid, str(a[oid]), ",".join(keys))
                    if not attrs:
                        continue
                    data = {
                        dst: attrs.get(cols.get(src))
                        for src, dst in zip(fields, s.fields.split(",")[1:])
                    }
                    person = s.person(data)
                    hit.update(
                        entity_available=bool(person[0]), mail_available=bool(person[1])
                    )
                    if all(person):
                        hit["status"] = classify(target, person)
        except Exception as e:
            rec["error"] = error(e)
    write(D / "gap.json", gap)


def planning():
    lots = geos(SUMMIT)
    p = sh.union_all(list(lots.values()))
    layers = {}
    for url, v in read("data/ut108/planning.json").items():
        if not v["fields"]:
            continue
        try:
            rows = shapes(url, p, ",".join(v["fields"]))
            layers[url] = {}
            for i, g in lots.items():
                hits = [a for a, h in rows if g.intersection(h).area > 0]
                layers[url][i] = dict(
                    count=len(hits),
                    signal=bool(
                        re.search(
                            r"\bPUD\b|planned unit|ski resort|park city mountain|deer valley",
                            str(hits),
                            re.I,
                        )
                    ),
                )
        except Exception as e:
            layers[url] = dict(error=error(e))
    for q in [
        'orgid:gyfpgFh2Wj2gglYD AND ("development agreement" OR "resort master" OR "approved plat")',
        '"Park City Mountain" AND "development agreement"',
        '"Deer Valley" AND "master development"',
    ]:
        try:
            r = fetch(AG, params=dict(q=q, f="json", num=50)).json()
            layers[q] = dict(url=AG, count=r["total"])
        except Exception as e:
            layers[q] = dict(error=error(e))
    write(D / "summitPlans.json", layers)
    write(
        D / "summitPermit.json",
        federal(
            p,
            [
                '"Park City Mountain" AND "special use permit"',
                '"Deer Valley" AND "NEPA"',
                '"Uinta" AND "ski" AND "special use permit"',
            ],
        ),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        planning()
        audit()
