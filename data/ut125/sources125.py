"""Public parcel comparisons are in memory. Persist counts, classes and distances only."""

from control124 import (
    operating,
    tax,
    columns,
    taxkey,
    key,
    ad,
    layer,
    sub,
    ski,
    permit,
    query,
    envelope,
    sh,
    affiliation72,
)
from lane125 import *
from snowrecon_top_leads import UT_CE, ce
import snowrecon_sale_title as title
from collections import Counter

lots = {
    i: f.sh.geometry.shape(v["geometry"])
    for i, v in prior("cuts").items()
    if any(i in x["lots"] for x in prior("layouts"))
}
area = sh.union_all(list(lots.values()))


def strict(a):
    name, mail = taxkey(a)
    return name, (mail, key(a["Zip"])) if mail else None


def run():
    data = query(
        tax,
        where="Parcel IN (" + ",".join(map(repr, lots)) + ")",
        outFields=columns,
        returnGeometry="false",
    )
    values = {
        i: {strict(x["attributes"]) for x in data if x["attributes"]["Parcel"] == i}
        for i in lots
    }
    assert len(set.union(*values.values())) == 1 and all(values.values())
    entity, mail = next(iter(values[ids[0]]))
    assert entity and mail
    summary = dict(
        date="2027-01-02",
        source=tax,
        record_class=ad.classify(entity),
        same_full_tuple=True,
        term_signal=bool(affiliation72.terms(entity)),
        lots={},
    )
    shapes = layer(ski, area, 32612, 25000)
    refs = []
    for g in shapes:
        for x in operating(tax, columns, g, 32612):
            if not x.get("geometry"):
                continue
            p = sh.make_valid(f.s.geometry(x["geometry"]))
            if g.intersection(p).area > 0:
                refs.append(strict(x["attributes"]))
    summary.update(
        reference_records=len(refs),
        full=sum(bool(a and b) for a, b in refs),
        entity_match=any(a == entity for a, b in refs),
        mail_match=any(b == mail for a, b in refs),
    )
    for i, p in lots.items():
        summary["lots"][i] = dict(
            gap_m=min(p.distance(g) for g in shapes),
            overlap_m2=sh.union_all(shapes).intersection(p).area,
            flags=prior("flags")[i],
            operating=prior("comparison")["32612"]["lots"][i],
        )
    summary["ski_source"] = ski
    print(
        summary["record_class"],
        len(refs),
        summary["entity_match"],
        summary["mail_match"],
        flush=True,
    )
    m.save("comparison", summary)
    out = {}
    for label, u, d in [
        ("permit", permit, 60000),
        ("subdivision", sub, 2000),
        ("easements", UT_CE, 100),
        ("national", ce.NCED, 100),
        ("acquisitions", title.MLRS, 100),
        ("historic", title.HIST, 100),
    ]:
        r = out[label] = dict(source=u, buffer_m=d)
        try:
            features = query(
                u,
                where="1=1",
                outFields=("unique_id" if label == "national" else "OBJECTID"),
                returnGeometry="true",
                **envelope(area.buffer(d), 32612)
            )
            gg = [
                sh.make_valid(f.s.geometry(x["geometry"]))
                for x in features
                if x.get("geometry")
            ]
            r.update(
                records=len(features),
                polygons=len(gg),
                lots={
                    i: dict(
                        gap_m=min((p.distance(g) for g in gg), default=None),
                        overlap_m2=(
                            p.intersection(sh.union_all(gg)).area if gg else None
                        ),
                    )
                    for i, p in lots.items()
                },
            )
        except Exception as e:
            r["unknown"] = type(e).__name__
        print(label, r.get("records"), r.get("unknown"), flush=True)
        m.save("layers", out)


if __name__ == "__main__":
    with live():
        run()
