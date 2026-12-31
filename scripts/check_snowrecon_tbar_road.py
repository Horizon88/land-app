"""Offline reconciliation of fixed-base trials, road tiles and return evidence."""

import csv
from collections import Counter
import snowrecon_tbar_road as m
from snowrecon_stale import changes


def check():
    d = m.source()
    v = m.r.read("tbar_road")
    assert changes(m.r.inputs.TBAR_ROAD) == [] and v["seed"] == m.SEED
    rows = d["rows"]
    assert len(rows) == 3209
    lifts = v["lifts"]
    assert set(lifts) == {str(i) for i, a in m.seeds(d)}
    assert len(lifts) == 702
    for i, q in lifts.items():
        a = rows[int(i)]
        assert a["surface"] == q["surface"]
        assert (q["reason"] == "fit") == bool(a["terrain"]["lift"])
        assert q["margin"] >= 0
        if q["reason"] == "clearance":
            assert q["margin"] == max(0, 10 - q["clearance_m"])
        if q["reason"] == "pitch":
            assert q["margin"] == max(-q["min_deg"], q["max_deg"] - 30)
    assert sum(q["reason"] == "fit" for q in lifts.values()) == 1
    trials = v["variants"]
    assert sorted(i for plan in v["plans"].values() for i in plan["attempts"]) == list(
        range(len(trials))
    )
    prior = m.prior_sets()
    for i, t in enumerate(trials):
        a = rows[t["seed"]]
        plan = v["plans"][str(t["seed"])]
        assert i in plan["attempts"] and len(plan["attempts"]) <= 40
        assert (
            t["lots"] == len(set(a["lots"] + t["added"])) <= 5 and t["area_pct"] <= 50
        )
        assert tuple(sorted(a["lots"] + t["added"])) not in prior
        assert all(
            a["ring"][k]["shared_m"] > 0 and m.belt.clear(d["parcels"][k])
            for k in t["added"]
        )
        q = t["lift"]
        if q["reason"] == "coverage":
            assert q["keys"]
        else:
            assert q["margin"] >= 0
    (fit,) = [t for t in trials if t["lift"]["reason"] == "fit"]
    a = v["fit"]["site"]
    q = fit["lift"]
    station = a["station"]
    assert fit["shape"] == a["shape"] and a["known"] and a["audit"] == "ok"
    assert a["needs"] == ["mesh_src=G02-22"] and set(a["needs"]) < set(
        rows[fit["seed"]]["needs"]
    )
    assert not a["stops"] and a["status"] == "conditional"
    assert (
        station["votes"] == m.s.crb_station_votes(station) >= 12
        and station["median"] >= 150
        and station["p25"] >= 135
    )
    assert station["road_m"] <= 1000 and station["base_ha"] >= 3
    assert a["ski_m"] > 0 and a["relief"] >= 150 and len(a["travel"]) == 7 and a["ring"]
    assert all(m.belt.clear(v["fit"]["parcels"][k]) for k in a["lots"])
    assert all(
        v["fit"]["tracks"][k]["feasible"] and v["fit"]["tracks"][k]["max_grade"] <= 25
        for k in a["cat"]
    )
    assert not any(t["touches"] for t in a["terrain"].get("contacts", {}).values())
    assert a["above_lift_m2"] >= 0 and a["terrain"]["above_m2"] >= 0
    assert (
        300 <= q["length_m"] <= 1200 and q["gain_m"] >= 80 and 8 <= q["avg_deg"] <= 27
    )
    assert (
        q["min_deg"] >= 0
        and q["max_deg"] <= 30
        and q["cross_deg"] <= 8
        and q["clearance_m"] >= 10 - 1e-7
    )
    g = m.union(a["lots"], m.parts_of(d))
    assert g.covers(m.sh.LineString(q["line"]))
    obs = a["jma"]["evidence"]
    f = m.bnb.fit(
        obs["stations"], obs["base_m"], obs["mesh"]["G02-22"], obs["required_cm"]
    )
    assert all(abs(f[k] - obs[k]) < 1e-7 for k in ("adjusted_cm", "se_cm"))
    pins = m.r.b.read(str(m.MANIFEST.relative_to(m.r.ROOT)))
    assert 0 < len(pins) <= 1500 and all(
        k.startswith("16/") and (x == "404" or len(x) == 64) for k, x in pins.items()
    )
    assert len(v["roads"]) == 273 and set(v["roads"]) == {
        str(i) for i, r in enumerate(rows) if r["binding"] == "road"
    }
    assert set(pins) == {k for x in v["roads"].values() for k in x["tiles"]}
    for i, x in v["roads"].items():
        assert (
            x["station"] == m.point(rows[int(i)])
            and not x["gate"]
            and x["road_m"] > 1000
        )
        assert x["absent"] == sum(pins[k] == "404" for k in x["tiles"])
        if x["gsi"]:
            b = x["gsi"]
            assert (
                m.scan.public_rdcl(b)
                and pins[b["tile"]] == b["sha256"]
                and b["distance_m"] >= x["road_m"]
            )
        else:
            assert not x["eligible_segments"]
        assert x["osm"]["distance_m"] == x["road_m"] and x["growth_stop"]
        if x["growth_stop"] == "snow":
            assert x["snow"]["G02-12"]["v1"]["verdict"] == "fail"
    assert len(v["tiles"]) == 950 and len(v["manifest"]) <= 2500
    assert set(v["tiles"]) == {
        str(i) for i, r in enumerate(rows) if r["binding"] == "coverage"
    }
    for k, digest in d["coverage_pins"].items():
        assert v["manifest"]["dem1a_png-" + k.replace("/", "-") + ".png"] == digest
    for i, x in v["tiles"].items():
        row = rows[int(i)]
        assert x["coverage"] == row["coverage"] < 1 and sorted(x["missing"]) == sorted(
            row["keys"]
        )
    assert (
        list(
            m.ledger(
                d,
                {int(i): q for i, q in lifts.items()},
                trials,
                {int(i): q for i, q in v["roads"].items()},
                {int(i): q for i, q in v["tiles"].items()},
            )
        )
        == v["ledger"]
    )

    def packet(suffix):
        with (m.D / (m.NAME + suffix + ".csv")).open() as stream:
            return list(csv.DictReader(stream))

    assert not packet("")
    assert Counter((x["所在"], x["地番"]) for x in packet("_review")) == Counter(
        tuple(v["fit"]["parcels"][k]["ref"][p] for p in ("所在", "地番"))
        for k in a["lots"]
    )
    export = packet("_ledger")
    assert len(export) == len(v["ledger"])
    for x, y in zip(export, v["ledger"]):
        assert all(x[k] == ("" if val is None else str(val)) for k, val in y.items())
    print(
        "702 lift checks,",
        len(trials),
        "growth trials, 273 roads,",
        len(pins),
        "road tiles, 950 DEM holds, 1 known fit, 0 live passes",
    )


if __name__ == "__main__":
    check()
