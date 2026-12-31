"""Reconcile source rows and replay the paired station and lift survey."""

import argparse
import csv
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import snowrecon_free_base as m
from snowrecon_stale import changes


def replay(task):
    g, a, q = task
    result = m.measure_shape((g, a))
    assert result["fit_count"] == q["fit_count"]
    for line in result["lines"]:
        line["reverse_deg"] = max(0, -line.pop("min_deg"))
    assert result["lines"] == q["lines"], a["shape"]
    assert len(result["stations"]) == len(q["stations"])
    for x, t in zip(result["stations"], q["stations"]):
        for k, v in x.items():
            if k != "reference" or k in t:
                assert t[k] == v, (a["shape"], k)
    return len(result["lines"]), len(result["stations"])


def native(d, v):
    parts = m.prev.parts_of(d)
    with m.r.guard(), patch.object(m.lidar, "load", m.belt.load):
        assert m.controls(d, parts) == v["controls"]
        lookup = {a["shape"]: a for j, a in m.targets(d)}
        tasks = [
            (m.geometry(lookup[k], parts), lookup[k], q)
            for k, q in v["reports"].items()
            if q["fit_count"]
        ]
        with ProcessPoolExecutor(4) as pool:
            data = list(pool.map(replay, tasks))
        print(
            "Native lines / stations", sum(x for x, y in data), sum(y for x, y in data)
        )


def check():
    d = m.prev.source()
    v = m.r.read("free_base")
    assert not changes(m.r.inputs.FREE_BASE)
    assert v["rows"] == m.summarize(d, v)
    rows = v["rows"]
    assert len(rows) == 708 and sum(x["single_need"] for x in rows) == 19
    assert Counter(a["binding"] for _, a in m.targets(d)) == {
        "conditional": 410,
        "T-bar and vertical misses": 298,
    }
    assert len(v["order"]) == len(v["reports"]) == 682 and set(v["order"]) == set(
        v["reports"]
    ) == {x["shape"] for x in rows}
    assert Counter(x["status"] for x in rows) == v["counts"]
    assert len(v["manifest"]) <= 3000 and all(
        k.startswith("dem1a_png-17-") and len(pin) == 64
        for k, pin in v["manifest"].items()
    )
    assert set(v["cards"]) == {k for k, q in v["reports"].items() if q["fit_count"]}
    for k, q in v["reports"].items():
        assert q["capped"] == (q["fit_count"] > 200)
        if not q["fit_count"]:
            l = q["attempt"]
            assert (
                q["margin"]
                == {
                    "pitch": max(l["reverse_deg"], l["max_deg"] - 30),
                    "cross": l["cross_deg"] - 8,
                    "land": (
                        300 - l["length_m"]
                        if q.get("constraint")
                        else 10 - l["clearance_m"]
                    ),
                }[q["reason"]]
                > 0
            )
            continue
        a = v["cards"][k]
        assert len(q["lines"]) == min(200, q["fit_count"])
        for line in q["lines"]:
            assert (
                300 <= line["length_m"] <= 1200
                and line["gain_m"] >= 80
                and 8 <= line["avg_deg"] <= 27
            )
            assert (
                line["max_deg"] <= 30
                and line["reverse_deg"] == 0
                and line["cross_deg"] <= 8
                and line["clearance_m"] >= 10 - 1e-7
            )
        assert list(dict.fromkeys(tuple(l["line"][0]) for l in q["lines"])) == [
            tuple(t["point"]) for t in q["stations"]
        ]
        for t in q["stations"]:
            assert t["votes"] == m.s.crb_station_votes(t)
            stats = m.lidar.summary(t["estimates"])
            assert all(t[f] == stats[f] for f in ("median", "p25"))
            assert t["return_status"] == m.s.crb.verdict(
                "lidar_search", t["median"], t["p25"]
            )
            assert t["gate"] == m.belt.station_gate(
                t["votes"], t["base_ha"], t["road_m"], True, False
            )
        t = a["station"]
        assert (
            t in q["stations"]
            and a["lift"] == q["lines"][t["line_index"]]
            and a["lift"]["line"][0] == t["point"]
        )
        assert (
            t["snow"] == a["snow"]
            and len(a["travel"]) == 7
            and "tbar_flag" not in a["needs"]
        )
        if a["status"] in ("pass", "discretion"):
            assert (
                t["gate"] == "eligible"
                and a["status"] == t["return_status"]
                and not a["needs"]
                and not a["stops"]
            )
            assert (
                a["audit"] == "ok"
                and a["lot_count"] <= 5
                and a["ski_m"] > 0
                and not a["ski_overlap_m2"]
                and a["piste_m"] > 0
            )
            assert a["snow"]["G02-12"]["v1"]["verdict"] == "pass"
            assert len(a["cat"]) == 2 and all(
                v["tracks"][c]["feasible"] and v["tracks"][c]["max_grade"] <= 25
                for c in a["cat"]
            )
            assert not any(
                z["touches"] for z in a["terrain"].get("contacts", {}).values()
            )
            if a["status"] == "pass":
                assert a["notice"] == "gate pass, rule-10 registry check pending"
                if a["town"] in ("小樽市", "壮瞥町"):
                    assert a["jma"]["evidence"]["status"] == "fit"
    with (m.r.ROOT / "data" / (m.NAME + ".csv")).open() as f:
        packet = list(csv.DictReader(f))
    assert Counter(x["shape"] for x in packet) == {
        k: a["lot_count"] for k, a in v["cards"].items() if a["status"] == "pass"
    }
    print(v["counts"], len(packet), "lookup rows")
    return d, v


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    d, v = check()
    if args.native:
        native(d, v)
