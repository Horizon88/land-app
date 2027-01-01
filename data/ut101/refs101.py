"""One public retry against other Summit County layers. No record material leaves memory."""

from budget100 import bounded
from summit97 import *
import summit97
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from check_snowrecon_story import safe


from retry100 import incomplete, check
from urllib.parse import urlsplit
from gate101 import outcome

D = Path("data/ut101")
PAIR = ["CD-728", "CD-729"]


def clause(col, keys):
    return (
        col
        + " IN ("
        + ",".join("'" + i.replace("'", "''") + "'" for i in keys if i)
        + ")"
    )


def alternate(groups, targets):
    result = []
    for k, group in groups.items():
        if not group:
            continue
        keys = sorted(set(i for i in group if i))
        checks = {
            i: dict(geometry=False, entity=False, mail=False, available=False)
            for i in group
        }
        for url, col, cols in [
            (LIR, "PARCEL_ID", "PARCEL_ID"),
            (
                ROOT + "Parcels_for_Affordable_Housing/FeatureServer/23",
                "Serial",
                "Serial,Owner",
            ),
            (
                ROOT + "Parcels_for_Affordable_Housing_Weighted/FeatureServer/0",
                "Serial",
                "Serial,Owner",
            ),
        ]:
            if not keys:
                continue
            try:
                q = query(
                    url,
                    where=clause(col, keys),
                    outFields=cols,
                    returnGeometry="true" if col == "PARCEL_ID" else "false",
                )
                for f in q["features"]:
                    a = f["attributes"]
                    i = a[col]
                    if i not in checks:
                        continue
                    if col == "PARCEL_ID":
                        checks[i]["geometry"] = bool(f.get("geometry"))
                    elif a.get("Owner"):
                        checks[i]["available"] = True
                        checks[i]["entity"] |= normalize(a["Owner"]) in {
                            v[0] for v in targets
                        }
            except Exception as e:
                for i in checks:
                    checks[i].setdefault("errors", []).append(
                        dict(host=urlsplit(url).hostname, error=status(e))
                    )
        for j, i in enumerate(group):
            a = checks[i]
            result.append(
                dict(
                    area=k,
                    observation=j + 1,
                    hosts=["services1.arcgis.com", "services2.arcgis.com"],
                    date=date.today().isoformat(),
                    status="not_checked",
                    reason="no full mailing fields" if i else "missing join key",
                    **a
                )
            )
    return result


def run():
    raw = snap()
    targets = [person(v) for v in raw.values()]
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
    missing = {
        k: [i for j, i in enumerate(group) if j not in covered[k]]
        for k, group in groups.items()
    }
    assert {k: len(v) for k, v in missing.items()} == {
        k: v["remaining"]
        for k, v in read("data/ut100/review.json")["retry"]["areas"].items()
    }
    rows = alternate(missing, [person(raw[i]) for i in PAIR])
    assert len(rows) == 24
    safe(rows)
    write(D / "comparisons.json", rows)
    print(
        len(rows),
        sum(a["geometry"] for a in rows),
        sum(a["available"] for a in rows),
        sum(a["entity"] for a in rows),
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
