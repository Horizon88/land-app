"""Check public parcel geometry and compare complete records in memory."""

from grid114 import *
from refs111 import webref
from itertools import combinations
import snowrecon_lot_flags as fl


def identify(c, i, g):
    try:
        if c == "Weber":
            v = one(a.VIEW, "PARCEL_ID", i, "NAME_ONE,STREET,CITY_STATE,ZIPCODE")
            if v:
                z = s.ut63.tuple_key(v["STREET"], v["CITY_STATE"], v["ZIPCODE"])
                if v["NAME_ONE"] and z:
                    return s.normalize(v["NAME_ONE"]), " ".join(z)
            return webref(i)
        if c == "Morgan":
            u, fields = urls[c]
            pt = g.representative_point()
            oid = fetch(u, params=dict(f="json")).json()["objectIdField"]
            fs = query(
                u,
                oid,
                "1=1",
                True,
                geometryType="esriGeometryPoint",
                inSR=32612,
                outSR=32612,
                geometry=f"{pt.x},{pt.y}",
            )
            hits = []
            for f in fs:
                q = sh.make_valid(s.geometry(f["geometry"]))
                if q.intersection(g).area >= 0.99 * max(q.area, g.area):
                    hits.append(f["attributes"][oid])
            if len(hits) != 1:
                return None
            v = one(u, oid, str(hits[0]), fields)
            t = s.ut63.tuple_key(
                v["PSTLADDRESS"],
                " ".join(filter(None, [v["PSTLCITY"], v["PSTLSTATE"]])),
                v["PSTLZIP5"],
            )
            return s.normalize(v["OWNERNME1"] or ""), " ".join(t or ())
    except Exception as e:
        print(c, error(e), flush=True)


def run(group, keys):
    c = keys[0].split("|")[1]
    raw, kept = [
        {k: sh.from_wkb(v) for k, v in read(W / group / f).items()}
        for f in ["geo", "kept"]
    ]
    u = fl.sources("UT", c)[0].removesuffix("/query")
    vals = query(
        u,
        "PARCEL_ID,TOTAL_MKT_VALUE,PARCEL_ACRES,BLDG_SQFT,HOUSE_CNT,BUILT_YR,SUBDIV_NAME",
        s.ut63.clause(sorted(raw)),
    )
    records = {}
    for f in vals:
        v = f["attributes"]
        i = v["PARCEL_ID"]
        records[i] = dict(
            building=bool(v["BLDG_SQFT"] or v["HOUSE_CNT"] or v["BUILT_YR"]),
            subdivision=bool(v["SUBDIV_NAME"]),
            resort_term=bool(
                re.search(
                    "ski|resort|club|powder mountain|snowbasin",
                    v["SUBDIV_NAME"] or "",
                    re.I,
                )
            ),
            **fl.valuation(v["TOTAL_MKT_VALUE"], v["PARCEL_ACRES"], None),
        )
    assert set(records) == set(raw)
    groups = {}
    for i, g in raw.items():
        v = identify(c, i, g)
        records[i]["block"] = (
            groups.setdefault(v, "B" + str(len(groups) + 1)) if v and all(v) else None
        )
    pairs = []
    for i, j in combinations(sorted(kept), 2):
        p, q = kept[i], kept[j]
        edge = p.boundary.intersection(q.boundary).length
        same = bool(records[i]["block"] and records[i]["block"] == records[j]["block"])
        pairs.append(
            dict(
                a=i,
                b=j,
                edge_m=edge,
                overlap_m2=p.intersection(q).area,
                same=same,
                eligible=same and edge > 0,
            )
        )
    write(D / (group + "-block.json"), dict(lots=records, pairs=pairs))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for group, keys in jobs().items():
            if group in sys.argv:
                run(group, keys)
