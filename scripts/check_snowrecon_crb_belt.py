"""Offline reconciliation for the Run 137 audit."""

import csv
from collections import Counter
from snowrecon_crb_belt import r, ROOT, NAME, FOCUS, targets, crb, station_gate, lidar
from snowrecon_stale import changes


def check():
    d = r.read("crb_belt")
    src = r.read("crb")
    assert not changes(r.inputs.CRB_BELT)
    assert d["thresholds"] == [150, 135] and d["margin"] == crb.MARGIN == 5
    assert len(d["entries"]) == 242
    assert Counter((x["id"], x["list"]) for x in targets(src)) == Counter(
        (x["id"], x["list"]) for x in d["entries"]
    )
    assert all(
        x["id"] in d["table"] or x["status"] == "excluded • Honshu"
        for x in d["entries"]
    )
    assert len(d["manifest"]) <= 4000
    assert all(
        k.startswith("17/") and (v == "404" or len(v) == 64)
        for k, v in d["manifest"].items()
    )
    for i in FOCUS:
        a = d["table"][i]
        assert len(a["travel"]) == 7 and a["ring"]
        assert a["recorded"]["median"] == src["cards"][i].get("median")
    for i, a in d["table"].items():
        best = a["best"]
        assert len(a["points"]) == len(a["votes"])
        if best:
            assert (
                station_gate(
                    best["votes"], best["base_ha"], best["road_m"], True, False
                )
                == "eligible"
            )
            assert max(
                (t["median"], t["p25"])
                for t in a["trials"]
                if t["gate"] == "eligible" and t["median"] is not None
            ) == (best["median"], best["p25"])
            assert len(best["estimates"]) == 16
            q = lidar.summary(best["estimates"])
            assert all(best[k] == q[k] for k in ("median", "p25"))
            assert best["verdict"] == crb.verdict("lidar_search", q["median"], q["p25"])
            ref = best["reference"]
            if ref["path"]:
                assert ref["path"][-1] == ref["runout"][0]
        if i in d["recoveries"]:
            assert best and best["verdict"] in ("pass", "discretion")
            assert a["audit"] == "ok" and a["needs"] and a["lot_count"] <= 5
            assert a["lot_count"] == sum(l["base"] for l in a["ring"])
            assert len(a["travel"]) == 7 and a["snow"] and a["view"]
            assert not a["exposure"]["touches_sustained"]
            assert a["ski_m"] > 0
            assert all(c["feasible"] and c["max_grade"] <= 25 for c in a["cat"])
            assert ("tbar_flag" in a["needs"]) == (not best["tbar"])
    assert len(d["nested"]["same_station"]) >= 120
    for p, q in d["nested"]["same_station"]:
        x, y = (src["measurements"][k] for k in (p, q))
        assert x["base"] == y["base"] and all(
            b >= a for a, b in zip(x["estimates"], y["estimates"])
        )
    for p, q in d["nested"]["retained"]:
        assert d["table"][q]["portfolio"]["median"] >= d["table"][p]["best"]["median"]
    assert len(d["extensions"]) == len(
        {(x["id"], tuple(x["indices"])) for x in d["extensions"]}
    )
    for x in d["extensions"]:
        assert x["lot_count"] <= 5 and x["reason"]
        if "retained" in x:
            assert (
                src["measurements"][x["retained"]]["median"]
                == x["retained_m"]
                >= x["median"]
            )
    s = d["sweep"]
    assert Counter(
        (a["source"], a["town"], a["lots"], a["status"]) for a in s["rows"]
    ) == Counter({tuple(z[:-1]): z[-1] for z in s["census"]})
    assert len({(x["source"], x["path"]) for x in s["rows"]}) == len(s["rows"])
    for a in s["rows"]:
        assert a["reason"]
        if a["status"] == "excluded":
            continue
        q = s["measurements"][a["key"]]
        assert q["status"] == a["status"]
        if q["status"] == "crb_pending":
            assert q["keys"]
        else:
            verdict = crb.verdict("lidar_search", a["upper_m"], a["upper_p25"])
            assert (q["status"] == "bounded") == (verdict == "fail")
    assert len(d["gaps"]["rows"]) == sum(
        x["country"] == "Japan"
        and x["reason"] in ("tile budget or cache gap", "partial_coverage")
        for x in src["entries"]
    )
    rn = d["rn"]
    assert len(rn["separation"]) == 16
    for k, v in enumerate(rn["separation"]):
        assert not v["station_unknown"] and v["gap_m"] > 10
        assert rn["lower"]["estimates"][k] == rn["upper"]["estimates"][k]
    assert rn["status"] == "certified fail"
    mp = d["mp"]
    assert mp["refs"] == mp["lot_count"] == 119 and mp["legacy"] == 3
    assert all(x["drop"] >= 150 and x["outside_m"] == 0 for x in mp["segments"])
    assert len(mp["groups"]) <= 400
    with (ROOT / "data" / f"{NAME}.csv").open() as f:
        assert not list(csv.DictReader(f))
    with (ROOT / "data" / f"{NAME}_ledger.csv").open() as f:
        assert len(list(csv.DictReader(f))) == len(d["extensions"]) + len(
            d["entries"]
        ) + len(s["rows"]) + len(d["gaps"]["rows"])
    print(
        len(d["entries"]),
        "station entries,",
        len(d["recoveries"]),
        "conditional layouts,",
        len(s["rows"]),
        "sweep records,",
        len(d["manifest"]),
        "tile requests, 0 lookup rows",
    )


if __name__ == "__main__":
    check()
