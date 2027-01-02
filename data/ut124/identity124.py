from geo124 import *
from collections import defaultdict
from corners117 import affiliation72

url = ic + "Parcels_Public/FeatureServer/0"
fields = "SERIAL,OWNER,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_ST,MAIL_ZIP,subdiv"


def envelope(p, z):
    return dict(
        geometry=",".join(map(str, p.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=z,
        outSR=z,
        spatialRel="esriSpatialRelIntersects",
    )


def key(x):
    return re.sub("[^A-Z0-9]", "", str(x or "").upper())


def token(a):
    return ad.norm(a["OWNER"]), ad.address(
        " ".join(str(a[s] or "") for s in ("MAIL_ADD1", "MAIL_ADD2")),
        a["MAIL_CITY"],
        a["MAIL_ST"],
        a["MAIL_ZIP"],
    )


def run():
    geos = iron_geos()
    box = sh.union_all(list(geos.values())).buffer(100)
    bank = f.query("Iron", box)
    rings = {}
    for i in ids:
        p = bank[i, "Private"]
        rings[i] = [
            dict(
                lot=j,
                kind=t,
                gap_m=p.distance(g),
                edge_m=p.boundary.intersection(g.boundary).length,
                overlap_m2=p.intersection(g).area,
            )
            for (j, t), g in bank.items()
            if i != j and p.distance(g) <= 5
        ]
        print(i, len(rings[i]), p.symmetric_difference(geos[i]).area)
    m.save("rings", rings)
    fs = query(
        url,
        where="1=1",
        outFields=fields,
        returnGeometry="true",
        **envelope(box, 32612)
    )
    records = defaultdict(list)
    for v in fs:
        a = v["attributes"]
        records[key(a["SERIAL"])].append(
            (a, sh.make_valid(f.s.geometry(v["geometry"])))
        )
    print("county", len(fs), sum(all(token(v["attributes"])) for v in fs))
    tokens = []
    ledger = {}
    for i in sorted(set(ids) | {r["lot"] for ring in rings.values() for r in ring}):
        recs = records[key(i)]
        ts = {token(a) for a, g in recs}
        t = next(iter(ts)) if len(ts) == 1 else None
        p = next(g for (j, _), g in bank.items() if j == i)
        q = sh.union_all([g for _, g in recs])
        coverage = p.intersection(q).area / p.area if p.area else 0
        block = None
        if t and all(t) and coverage > 0.95:
            if t not in tokens:
                tokens.append(t)
            block = "B%02d" % (tokens.index(t) + 1)
        ledger[i] = dict(
            count=len(recs),
            coverage=coverage,
            complete=bool(t and all(t)),
            block=block,
            subdivision=any(ad.norm(a["subdiv"]) for a, g in recs) if recs else None,
            term_signal=bool(affiliation72.terms(t[0])) if t and t[0] else None,
        )
        if i in ids:
            print(i, ledger[i])
    m.save("ownership", dict(source=url, lots=ledger))


if __name__ == "__main__":
    with live():
        run()
