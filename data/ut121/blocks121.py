from owners121 import *
from rank121 import near, replay
from itertools import combinations
from collections import defaultdict
import traceback


def by_id(c, ids):
    d = defaultdict(list)
    for a in f.edges.query(
        c,
        where="PARCEL_ID IN (" + ",".join(map(literal, sorted(ids))) + ")",
        outFields="PARCEL_ID,OWN_TYPE",
        outSR=32612,
        geometryPrecision=4,
        returnGeometry="true",
    )["features"]:
        if a["attributes"]["OWN_TYPE"] == "Private":
            d[a["attributes"]["PARCEL_ID"]].append(
                f.sh.make_valid(f.s.geometry(a["geometry"]))
            )
    return {k: f.sh.union_all(v) for k, v in d.items()}


def report_error(e):
    print(
        type(e).__name__,
        [(q.name, q.lineno) for q in traceback.extract_tb(e.__traceback__)],
        flush=True,
    )


def prior_blocks():
    rows = m.load("prior-ring")
    ids = set(rows) | {
        x["lot"]
        for r in rows.values()
        for x in r["contacts"]
        if x["relation"] == "same"
    }
    bank = by_id("Sevier", ids)
    print("prior", len(bank), len(ids), flush=True)
    cuts = {}
    kept = {}
    out = []
    for i, p in bank.items():
        try:
            g, checks = gr.clip(p)
            cuts[i] = dict(checks=checks, remaining_m2=g.area)
            kept[i] = g
        except Exception as e:
            report_error(e)
            cuts[i] = dict(error=type(e).__name__)
    for i, r in rows.items():
        same = [x["lot"] for x in r["contacts"] if x["relation"] == "same"]
        for size in (1, 2):
            for more in combinations(sorted(set(same)), size):
                lots = [i, *more]
                a = dict(lots=lots)
                out.append(a)
                if not set(lots) <= kept.keys():
                    a["status"] = "missing_geometry"
                    continue
                a["edges_m"] = [
                    kept[i].boundary.intersection(kept[j].boundary).length for j in more
                ]
                if min(a["edges_m"]) <= 0:
                    a["status"] = "no retained edge"
                    continue
                p = f.sh.union_all([kept[x] for x in lots])
                geo = f.transform(f.grid.inv, p)
                fit = f.n.nw.snow(geo)
                a.update(
                    fit=fit,
                    origin=list(geo.centroid.coords[0]),
                    status=f.grade(fit),
                    fit_status=f.grade(fit),
                )
                near(a)
                if a["status"] == "qualified":
                    a["proxy"] = inv.proxy(p)
    m.save("prior-blocks", dict(cuts=cuts, rows=out))
    print(f.Counter(a["status"] for a in out))


if __name__ == "__main__":
    with live(), patch.object(maps112, "fetch", f.fetch), patch.object(
        replay.gates.sl, "fetch", replay.local
    ):
        prior_blocks()
