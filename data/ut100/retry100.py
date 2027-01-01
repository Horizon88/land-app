"""One public retry against other Summit County layers. No record material leaves memory."""

from budget100 import bounded
from summit97 import *
import summit97
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from check_snowrecon_story import safe


def incomplete(p):
    keys = query(COUNTY, **spatial(p), returnIdsOnly="true")["objectIds"]

    def select(j):
        q = query(
            COUNTY,
            objectIds=",".join(map(str, keys[j : j + 200])),
            outFields=fields,
            returnGeometry="true",
            outSR=4326,
        )
        assert len(q["features"]) == len(keys[j : j + 200])
        return [
            a["attributes"]["SERIAL"]
            for a in q["features"]
            if not all(person(a["attributes"]))
            and a.get("geometry")
            and sh.make_valid(geometry(a["geometry"])).intersection(p).area > 0
        ]

    with ThreadPoolExecutor(4) as pool:
        return [
            i for group in pool.map(select, range(0, len(keys), 200)) for i in group
        ]


def check(rows, targets):
    return dict(
        located=sum(bool(group) for group in rows),
        complete=sum(len(group) == 1 and all(group[0]) for group in rows),
        entity=any(
            t[0] and t[0] == v[0] for group in rows for v in group for t in targets
        ),
        mail=any(
            t[1] and t[1] == v[1] for group in rows for v in group for t in targets
        ),
    )


def run():
    targets = [person(v) for v in snap().values()]
    assert len(targets) == 9 and all(map(all, targets))
    prior = read("data/ut97/review.json")["rule10"]["references"]
    need = {
        k: r["records"] - r["complete"]
        for k, r in prior.items()
        if r["records"] > r["complete"]
    }
    groups = {}
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        a = json.loads(line.rstrip(b",\n\r"))
        k = a["properties"].get("name")
        if k in need and a["properties"].get("status") == "operating":
            groups[k] = incomplete(
                sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
            )
            assert len(groups[k]) == need[k]
            print(k, len(groups[k]), flush=True)
    assert groups.keys() == need.keys()
    sources = {
        "ParcelService": ["OwnershipTable_" + c for c in fields.split(",")],
        "Parcels": ["Serial"] + fields.split(",")[1:],
        "TaxParcels": [
            "PARCELID",
            "OWNERNME1",
            "PSTLADDRESS",
            "ADDRESS2",
            "PSTLCITY",
            "PSTLSTATE",
            "PSTLZIP5",
        ],
    }
    out = dict(
        checked=date.today().isoformat(),
        areas={k: dict(requested=v) for k, v in need.items()},
        sources={},
    )
    covered = defaultdict(set)
    for service, cols in sources.items():
        u = ROOT + service + "/FeatureServer/0"
        rows = defaultdict(list)
        try:
            ids = sorted({i for g in groups.values() for i in g if i})
            for j in range(0, len(ids), 25):
                clause = ",".join(
                    "'" + i.replace("'", "''") + "'" for i in ids[j : j + 25]
                )
                q = query(
                    u,
                    where=cols[0] + " IN (" + clause + ")",
                    outFields=",".join(cols),
                    returnGeometry="false",
                )
                for f in q["features"]:
                    v = dict(zip(fields.split(","), (f["attributes"][c] for c in cols)))
                    rows[v["SERIAL"]].append(person(v))
            out["sources"][service] = dict(url=u, status="checked")
        except Exception as ex:
            out["sources"][service] = dict(url=u, status=status(ex))
        for k, g in groups.items():
            out["areas"][k][service] = check([rows[i] for i in g], targets)
            covered[k].update(
                j
                for j, i in enumerate(g)
                if i and len(rows[i]) == 1 and all(rows[i][0])
            )
    for k, g in groups.items():
        out["areas"][k]["remaining"] = len(g) - len(covered[k])
    safe(out)
    write(W / "retry", out)
    print(out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
