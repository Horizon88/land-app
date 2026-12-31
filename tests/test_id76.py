"""Offline acceptance for the Idaho 20.76 continuation."""

import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_id76 as x
    from check_snowrecon_story import safe


def report(name):
    return x.read(x.OUT / name)


def test_control_replay():
    c = report("calibration.json")
    assert report("sites.json")["module"] == "4b4a85e5bd7bef01148417313d1a97dce9e0ba1e"
    assert (
        report("sites.json")["module_sha256"]
        == "bc53aeec0ceebaff3893b3a8eca3356c0932519ee18177d28df14e5b1343f39e"
    )
    for field in ["ranking", "lidar", "corridor", "options"]:
        assert c[field] == x.read(x.BASE / "calibration.json")[field]
    assert (
        c["corridor"]["bottom_m"] < c["corridor"]["fit"]["floor_m"] == 2236.420707153126
    )
    assert c["ranking"][-1]["land"] == x.gate.EXCLUDED
    assert c["ranking"][0]["result"] == "steep terrain review"


def test_layouts():
    d = report("sites.json")
    assert d["history"] == x.history(d["measured"])
    assert len(d["affiliation"]["lots"]) == 8
    for row in d["affiliation"]["lots"].values():
        assert row["county_records"] and row["mail_tuple_checked"]
        assert not row["high_work_value"] and row["high_value"] is None
        assert row["land"] == "unresolved"
    assert d["history"]["neighbours"] == 11 and d["history"]["extensions"] == 56
    assert d["history"]["parent"]["return_m"] == 149.01953125
    assert len(x.TWELVE) == 12 and set(d["queued"]) == x.TWELVE
    assert len(d["measured"]) == 18
    assert max(d["measured"][j]["return_m"] for j in d["queued"]) == 125.7196044921875
    sources = x.read(x.a.DATA / "snowrecon_us_benewah_lidar.json")["source"]["products"]
    for checks in d["pixels"].values():
        assert len(checks) == 2 and all(
            r["native"] == r["mosaic"] and r["finite"] > 0 for r in checks
        )
    for j, r in d["measured"].items():
        ids = j.split("+")
        assert 1 <= len(ids) <= 3
        assert any(sorted(ids) in d["rings"][i]["groups"] for i in ids)
        assert r["missing"] == 0 and r["required"] > 0
        assert x.gate.floor_status(r["fit"]) == "qualified"
        assert all(
            v["url"] in sources and v["added_1m"] > 0 for v in r["native"]["windows"]
        )
        assert r["margin_m"] == r["return_m"] - 150
        assert r["decision"] != "pass"
        assert r["clear"] == {k: v["clear"] for k, v in report(r["lines"]).items()}
        assert set(r["gates"]) == {
            "floor",
            "road",
            "steep",
            "intermediate",
            "transport",
            "capacity",
            "vertical",
        }
        for i in ids:
            assert i in d["affiliation"]["lots"]
            for b in d["rings"][i]["ledger"].values():
                assert set(b) == {"block", "kind"}
    for ring in d["rings"].values():
        for ids in ring["groups"]:
            blocks = {ring["ledger"][i]["block"] for i in ids}
            assert len(blocks) == 1 and None not in blocks


def test_six_corridors():
    initial = report("queue.json")
    extra = report("extensions.json")
    assert initial["layouts"].keys() == x.Q["layouts"].keys()
    assert (
        len(extra["layouts"]) == 8
        and not extra["layouts"].keys() & initial["layouts"].keys()
    )
    rows = {**initial["layouts"], **extra["layouts"]}
    d = report("sites.json")
    assert Counter(v["status"] for v in rows.values()) == d["counts"]
    for table in (initial, extra):
        for j, v in table["layouts"].items():
            assert len(v["travel"]) == 7
            assert v["status"] not in ("pass", "pending_lidar")
            if j in d["measured"]:
                assert d["measured"][j]["fit"] == v["fit"]
                for i in j.split("+"):
                    cuts = table["cuts"][i]["cuts"]
                    assert set(cuts) == {"pad", "sma", "idl"}
                    assert all(
                        max(c["width_m"], c["depth_m"]) <= 5 for c in cuts.values()
                    )
    features = report("corridors.geojson")["features"]
    assert [f["properties"]["rank"] for f in features] == [7, 9, 14, 17, 35, 40]
    assert set(rows) == {
        j
        for f in features
        for l in f["properties"]["land"]["lots"]
        for j in l["layouts"]
    }
    near = report("floor_near_miss.json")
    assert len(near["measured_holds"]) == 3
    for j, r in near["measured_holds"].items():
        assert r["fit"]["n"] == 5 and r["decision"] == "floor_near_miss"
        assert r["return_m"] == x.read(x.BASE / "sites.json")["measured"][j]["return_m"]
    assert near["measured_holds"]["RP62N02W110000A"]["return_m"] == 171.4368896484375


def test_windows():
    pending = {
        (v["x"], v["y"])
        for v in x.read(x.BASE / "coverage.json")["windows"]
        if "missing" in v
    }
    d = report("index.json")
    assert len(pending) == 772 and d["screened"] > 596
    partial = []
    for path, summary in d["runs"].items():
        batch = report(path)
        assert len(batch["windows"]) == summary["count"]
        for b in batch["windows"]:
            pending.remove((b["x"], b["y"]))
            if b["finite"] < 1400**2:
                partial.append(
                    {
                        "x": b["x"],
                        "y": b["y"],
                        "missing_cells": 1400**2 - b["finite"],
                        "batch": path,
                    }
                )
        for f in batch["shortlist"]:
            p = f["properties"]
            assert p["upper"]["keep"] and p["triage_only"]
            assert p["bottom"] != p["start"]
    assert d["partial"] == partial
    assert pending == {(v["x"], v["y"]) for v in d["remaining"]}
    assert d["screened"] + len(pending) == 1368


def test_privacy_and_budget():
    for p in x.OUT.rglob("*json"):
        safe(x.read(p))
    for p in [
        *x.OUT.glob("batch*.json"),
        x.OUT / "meter.json",
        x.OUT / "gap-meter.json",
    ]:
        r = x.read(p)
        assert 0 < r["bytes"] <= 2**31 and min(r["free_bytes"]) >= 5 * 2**30


def test_regional_ledger():
    d = report("index.json")
    assert d["screened"] == 1368 and not d["remaining"] and len(d["partial"]) == 12
    assert sum(v["count"] for v in d["runs"].values()) == 772
    features = report("terrain.geojson")["features"]
    assert (
        len({tuple(f["properties"]["bottom"]) for f in features})
        == len(features)
        == 280
    )
    assert all(
        f["properties"]["triage_only"] and f["properties"]["upper"]["floor_provisional"]
        for f in features
    )
    assert Counter(f["properties"]["status"] for f in features) == {
        "mapped public corridor": 256,
        "see block ledger": 14,
        "no eligible parcel verified": 9,
        "pending_retry": 1,
    }
    ledgers = report("regional-blocks.json")
    q = report("regional-layouts.json")
    assert len(ledgers) == 9 and len(q["layouts"]) == 161
    for j, v in q["layouts"].items():
        assert len(v["travel"]) == 7 and v["status"] != "pass"
        if "fit" in v:
            assert x.gate.floor_status(v["fit"]) == "no_R0_floor"
        for root in v["roots"]:
            blocks = {ledgers[root]["ledger"][i]["block"] for i in j.split("+")}
            assert len(blocks) == 1 and None not in blocks
    assert all(c["undetermined_m2"] == 0 for c in q["cuts"].values())
