"""Review only. Omit all cadastral responses and identifying attributes."""

from windows import *
from snowrecon_lot_flags import top, h, t, d
import snowrecon_lot_flags as flags
import meter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

Q = WORK / "dd"
Q.mkdir(exist_ok=True)
meter.WORK = Q
cohort = lru_cache(None)(flags.cohort)


def lincoln():
    ids = sorted({i for k in read(D / "handoff.json") for i in k.split("+")})
    data = list(
        n.w.raw(
            URL,
            ["PARCELID", "OwnerName"],
            "PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        )
    )
    blocks = {}
    ledger = {}
    geom = {}
    for props, p in data:
        i = props["PARCELID"]
        token = n.ob.normalize(props["OwnerName"])
        ledger[i] = dict(
            block=blocks.setdefault(token, len(blocks) + 1) if token else None
        )
        geom[i] = p
    assert sorted(geom) == ids
    save(WORK / "56.geo", {i: sh.geometry.mapping(p) for i, p in geom.items()})
    return dict(ledger=ledger, source=URL), geom


def site(rank):
    r, g = inputs(rank) if rank != 56 else lincoln()
    state = "ID" if rank == 21 else "MT"
    url = r["source"]
    field, names = (
        ("PIN", "Name,Gross_Val,Acres")
        if rank == 21
        else (
            "PARCELID",
            "OwnerName,TotalValue,TotalAcres,TotalBuildingValue,PropType,COUNTYCD",
        )
    )
    attrs = guarded(
        url + "/query",
        params=dict(
            where=field + " IN (" + ",".join(map(repr, g)) + ")",
            outFields=field + "," + names,
            f="json",
            returnGeometry="false",
        ),
        timeout=40,
    ).json()["features"]
    attrs = {x["attributes"][field]: x["attributes"] for x in attrs}
    assert attrs.keys() == g.keys()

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
        if rank != 21:
            try:
                bench = cohort(state, "MT", a["PropType"], a["COUNTYCD"])[
                    "median_per_ha"
                ]
            except Exception:
                pass
        hit.update(flags.valuation(value, acres, bench, a.get("TotalBuildingValue")))
        try:
            hit["footprint_m2"] = flags.footprints(sh.geometry.mapping(p))
        except Exception:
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
    save(D / f"{rank}.checks.json", out)
    print(rank, len(out), flush=True)


def travel():
    rows = []
    for rank in sites:
        _, g = inputs(rank)
        layouts = read(D / f"{rank}.layouts.json")
        for k in layouts["rows"]:
            p = sh.union_all([g[i] for i in k.split("+")])
            rows.append([k, None, None, sh.geometry.mapping(p)])
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", rows)]
    )
    save(D / "travel.json", {k: n.travel(data, k) for k in data["plots"]})


if __name__ == "__main__":
    travel()
    with patch.object(requests, "get", guarded):
        for rank in [21, 29, 25, 30, 56]:
            if not (D / f"{rank}.checks.json").exists():
                site(rank)
