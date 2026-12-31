"""Replay #475's lot and layout checks for the #470 and #473 MT handoffs."""

from affiliation import D, PAIRS, sites, query, read, t, sh, Path
from collect import Q, flags, h, d, top, requests, patch
from snowrecon_broadwater5 import n
from snowrecon_winter_access import LAYERS
from shapely.ops import transform, nearest_points
from functools import lru_cache
import snowrecon_owner_blocks as ob

save = t.save
cohort = lru_cache(None)(flags.cohort)
keys = [r["layout"] for r in PAIRS] + [
    k
    for k in read(Path("docs/snowrecon_us/rank-w-mt-ut/MT-O79.json"))["layouts"]
    if set(k.split("+")) <= set(sites["MT-O79"])
]
ids = sorted({i for k in keys for i in k.split("+")})


def main():
    Q.mkdir(exist_ok=True)
    fs = query(
        f="geojson",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,OwnerName,TotalValue,TotalAcres,TotalBuildingValue,PropType,COUNTYCD",
        outSR=4326,
        returnGeometry="true",
    )["features"]
    g = {
        f["properties"]["PARCELID"]: sh.make_valid(sh.geometry.shape(f["geometry"]))
        for f in fs
    }
    attrs = {f["properties"]["PARCELID"]: f["properties"] for f in fs}
    assert sorted(g) == ids
    blocks = {}
    r = {"ledger": {}}
    for i in ids:
        token = ob.normalize(attrs[i]["OwnerName"])
        r["ledger"][i] = dict(
            block=blocks.setdefault(token, len(blocks) + 1) if token else None
        )
    names = "OwnerName,TotalValue,TotalAcres"
    state = "MT"

    def one(k):
        p = g[k]
        a = attrs[k]
        hit = dict(
            owner_class=h.classify((a[names.split(",")[0]] or "").upper()),
            block=r["ledger"][k]["block"],
            rule10="owner not checked",
        )
        value, acres = [a[i] for i in names.split(",")[1:3]]
        bench = None
        try:
            bench = cohort(state, "MT", a["PropType"], a["COUNTYCD"])["median_per_ha"]
        except (ValueError, KeyError, requests.RequestException):
            pass
        hit.update(flags.valuation(value, acres, bench, a.get("TotalBuildingValue")))
        try:
            hit["footprint_m2"] = flags.footprints(sh.geometry.mapping(p))
        except (ValueError, KeyError, requests.RequestException):
            hit["footprint_m2"] = None
        hit["built_on"] = (
            "present"
            if (hit["footprint_m2"] or a.get("TotalBuildingValue"))
            else ("unknown" if hit["footprint_m2"] is None else "none mapped")
        )
        hit["sale"] = "unknown"
        hit["rights"] = "unknown"
        hit["winter"] = "unknown"
        hit["deeds"] = "not_available_public"
        row = dict(id=k, state=state, lots=[k])
        results = {
            (l, nm): t.query(Q, *args) for l, nm, args in top.jobs(row, {(state, k): p})
        }
        hit["sections"] = sorted(
            {
                v["PLSSID"] + "-" + v["FRSTDIVNO"]
                for geom, v in t.features(results[k, "survey"])
                if geom.intersection(p).area
            }
        )
        for key in ["acquisitions", "sales", "forest_exchange"]:
            data = results[k, key]
            hit[key] = data.get("error") or sum(
                geom.intersection(p).area > 0 for geom, _ in t.features(data)
            )
        layers = top.easements(Q, row, p, results)
        hit["easements"] = {i: v["pct"] for i, v in layers.items()}
        hit["coverage"] = d.coverage(layers)
        return k, hit

    with ThreadPoolExecutor(4) as pool:
        out = dict(pool.map(one, g))
    save(D / "checks.json", out)
    print("lot checks done", flush=True)
    rows = []
    table = {}
    lots = []
    url, where, fields = LAYERS["MDT"]
    for i, p in g.items():
        lots.append(dict(id=i, state=state, geometry=sh.geometry.mapping(p), lots=[i]))
        hit = t.query(Q, url, fields, p.buffer(0.01).bounds, where)
        table[i] = dict(
            winter_source=dict(
                url=url,
                query=where,
                hits_in_box=(
                    len(hit.get("features", [])) if not hit.get("error") else None
                ),
                status="unknown",
            )
        )
    for k in keys:
        subset = k.split("+")
        p = sh.union_all([g[i] for i in subset])
        rows.append([k, None, None, sh.geometry.mapping(p)])
        group = {out[i]["block"] for i in subset}
        item = table.setdefault(k, {})
        item["owners"] = None if None in group else len(group)
        item["classes"] = sorted({out[i]["owner_class"] for i in subset})
        l = dict(id=k, state="MT", lots=subset)
        results = {
            (i, m): t.query(Q, *args)
            for i, m, args in top.jobs(l, {("MT", i): g[i] for i in subset})
            if m in ("state", "nced")
        }
        item["coverage"] = d.coverage(top.easements(Q, l, p, results))
        path = top.DD / ("MB-" + k.replace("+", "-") + ".access.json")
        if path.exists():
            item["chain"] = str(path)
        else:
            fwd = n.w.projector(p.centroid.x)[0]
            roads = n.roads(p, p.centroid.x)
            item["chain"] = (
                chain(
                    transform(fwd, p),
                    roads,
                    {i: transform(fwd, q) for i, q in g.items()},
                )
                if roads is not None
                else "unknown (TIGER roads unavailable)"
            )
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", rows)]
    )
    for k in keys:
        table[k]["travel"] = n.travel(data, k)
    save(D / "access.json", table)
    with patch.object(t, "BASE", "dd878c5a7a5c8bc2bedee5ad0a0ebb3b6249485a"):
        sources, matches = t.sales(lots)
    save(
        D / "sale.json",
        dict(
            sources=[
                {k: r[k] for k in ["file", "sha256", "refreshed"]} for r in sources
            ],
            lots={
                i: {
                    k: x[k]
                    for k in ["listed_count", "checked_on", "radius_m", "result"]
                }
                for i, x in matches.items()
            },
        ),
    )


def chain(p, roads, ledger):
    line = sh.LineString(nearest_points(p, roads))
    marks = {0, line.length}
    for q in ledger.values():
        for v in sh.get_coordinates(q.boundary.intersection(line)):
            marks.add(line.project(sh.Point(v)))
    intervals = []
    for a1, a2 in zip(sorted(marks), sorted(marks)[1:]):
        mid = line.interpolate((a1 + a2) / 2)
        intervals.append(
            dict(
                length_m=a2 - a1,
                through=[i for i, q in ledger.items() if q.covers(mid)],
                right="unknown",
            )
        )
    return dict(
        gap_m=line.length, intervals=intervals, rights="unknown", winter="unknown"
    )


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
