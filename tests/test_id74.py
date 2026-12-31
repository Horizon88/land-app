"""Read-only acceptance of the pinned Idaho screen, including CAL-SG-YC."""

import hashlib
import subprocess
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_id74 as x
    from check_snowrecon_story import safe

g = x.gate
D = x.read(x.OUT / "sites.json")
C = x.read(x.OUT / "calibration.json")


def test_pinned_controls():
    assert (
        hashlib.sha256(
            subprocess.check_output(
                ["git", "show", f"{x.PIN}:scripts/snowrecon_search_gate2.py"],
                cwd=Path(__file__).resolve().parents[1],
            )
        ).hexdigest()
        == "bc53aeec0ceebaff3893b3a8eca3356c0932519ee18177d28df14e5b1343f39e"
    )
    for key in ["ranking", "corridor", "options", "lidar"]:
        assert C[key] == x.read(x.cal.DOC / "calibration.json")[key]
    assert set(C["ranking"][0]["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert C["ranking"][0]["result"] == "steep terrain review"
    assert C["ranking"][-1]["land"] == g.EXCLUDED
    assert C["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert C["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741
    assert C["corridor"]["bottom_m"] < C["corridor"]["fit"]["floor_m"]
    assert C["corridor"]["calibration"]["n"] >= 8
    assert C["lidar"]["hits"] == {"cat": 0, "return_line": 0}


def test_reopened_sites():
    near = x.read(x.OUT / "floor_near_miss.json")
    assert len(near["sites"]) == 56
    assert len(near["alternatives"]) == 100
    for f in [*near["sites"].values(), *near["alternatives"].values()]:
        assert g.floor_status(f) == "floor_near_miss"
        assert len(f["stations"]) == f["n"] == 5 and f["r2"] is not None
        assert all(v["ghcn"].startswith("USS") for v in f["stations"])
    assert len([r for r in D["sites"].values() if r["county"] == "Bonner"]) == 23
    k = D["sites"]["ASM-ID-EE6E217113BBA2B7"]
    assert (
        k["fit"]["r2"] == 0.9037426925436824
        and k["comparison"]["shortfall_m"] == 1.10302734375
    )
    assert k["same_record"] is False
    assert sum("weber-blocks" in r["source"][0] for r in D["sites"].values()) == 5
    for r in D["sites"].values():
        assert r["neighbors"] == len(set(r["ledger"]) - set(r["lots"]))
        assert len(r["travel"]) == 7
    assert sum("measured_return_m" in v for v in D["earlier"].values()) == 11
    for v in D["earlier"].values():
        assert v["fit"]["floor_m"] == v["prior"]["floor_m"]
        assert len(v["travel"]) == 7
        if "measured_return_m" in v:
            assert v["lots"] in v["groups"]
    assert all(r.get("ledger") for r in D["rings"].values())


def test_record_equality_and_per_lot():
    assert len(D["layouts"]) == 674
    for j, d in D["layouts"].items():
        lots = j.split("+")
        assert len(lots) <= 5
        for k in d["parents"]:
            records = D["sites"][k]["ledger"]
            blocks = {records[i]["block"] for i in lots}
            assert None not in blocks and len(blocks) == 1
        if d["status"] == "boundary review":
            assert any(
                s["depth_m"] > 5 for i in lots for s in D["cuts"][i]["cuts"].values()
            )
        if "fit" in d:
            assert len(d["travel"]) == 7
        if d["status"] == "qualified":
            assert j in D["measured"]


def test_native():
    assert len(D["measured"]) == 15
    assert Counter(v["decision"] for v in D["measured"].values()) == {
        "fail": 12,
        "floor_near_miss": 3,
    }
    assert D["measured"]["RP62N02W110000A"]["return_m"] == 171.4368896484375
    assert D["measured"]["48N01E215000"]["days"] == 1.959046535414374
    for j, v in D["measured"].items():
        assert v["fit"] == D["layouts"][j]["fit"]
        assert v["missing"] == 0 and v["required"] > 0
        assert all(
            "/Elevation/1m/" in w["url"] and w["cog"] for w in v["native"]["windows"]
        )
        for i in j.split("+"):
            cuts = D["cuts"][i]["cuts"]
            assert set(cuts) == {"pad", "idl", "sma"}
            assert all(max(s["depth_m"], s["width_m"]) <= 5 for s in cuts.values())
            assert not D["cuts"][i]["operating"]["trigger"]
            assert D["affiliation"]["lots"][i]["land"] == "unresolved"
        assert v["exposure"]["avalanche_exposure"]["source_cell_m"] == 1
        assert set(x.read(x.OUT / v["lines"])) == {"cat", "tracked", "return"}
        assert len(v["travel"]) == 7
        if v["decision"] == "floor_near_miss":
            assert v["fit"]["floor_m"] is None and "days" not in v
        else:
            assert v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
    assert not x.read(x.OUT / "handoff.json")


def test_hint_and_corridors():
    d = x.read(x.OUT / "index.json")
    assert (
        d["method"] == "SEARCH-GATE-2" and d["regional_verdict"] == "partial coverage"
    )
    boxes = x.read(x.OUT / "coverage.json")["windows"]
    assert d["windows"] == len(boxes)
    assert d["screened"] == sum("count" in b for b in boxes)
    assert all(
        "count" in b or b["reason"] == "no_10m_window" and b["missing"] for b in boxes
    )
    assert any(not b["hint"] and "count" in b for b in boxes)
    assert sum(b.get("count", 0) for b in boxes) == d["origins"] >= d["bottoms"]
    rows = x.read(x.OUT / "corridors.geojson")["features"]
    assert len(rows) == 40
    assert any(
        r["properties"]["bottom_m"] < r["properties"]["provisional_m"] for r in rows
    )
    assert len({tuple(r["properties"]["bottom"]) for r in rows}) == 40
    last = float("inf")
    for i, r in enumerate(rows, 1):
        v = r["properties"]
        assert v["rank"] == i and v["rank_m"] <= last
        last = v["rank_m"]
        assert v["drop_m"] == pytest.approx(v["top_m"] - v["bottom_m"])
        assert (
            v["triage_only"]
            and g.shortlist(v["drop_m"], C["corridor"]["calibration"])["keep"]
        )
        assert v["upper"]["upper_m"] >= 50 and v["upper"]["above_floor_m"] >= 150
        assert v["land"]["services"] and v["land"]["status"] != "pass"
        assert sh.geometry.shape(r["geometry"]).length > 0


def test_privacy():
    for p in x.OUT.rglob("*.json"):
        safe(x.read(p))
    for p in x.OUT.glob("*.geojson"):
        safe(x.read(p))
    assert D["sources"]["module"] == x.PIN
    meter = x.read(x.OUT / "meter.json")
    assert meter["bytes"] <= 2**31
    assert min(meter["free_bytes"]) == meter["minimum_free"] >= 5 * 2**30


def test_earlier_results_unchanged():
    import json
    import subprocess

    previous = json.loads(
        subprocess.check_output(
            ["git", "show", x.PRIOR + ":docs/snowrecon_us/id73/index.json"]
        )
    )
    new = x.read(x.m.a.D / "id73/index.json")
    assert new.pop("regional_verdict") == "SEARCH-GATE-2 (partial coverage)"
    assert previous.pop("regional_verdict") == "pending_regate"
    assert new == previous


def test_queued_groups_are_only_triage():
    queue = x.read(x.OUT / "queue.json")
    assert queue["layouts"]
    for j, v in queue["layouts"].items():
        assert v["status"] != "pass"
        assert 1 <= len(j.split("+")) <= 5
        if v["status"] == "pending_lidar":
            assert len(j.split("+")) <= 3
            assert g.floor_status(v["fit"]) == "qualified"
            for i in j.split("+"):
                assert all(
                    max(s["width_m"], s["depth_m"]) <= 5
                    for s in queue["cuts"][i]["cuts"].values()
                )
            assert len(v["travel"]) == 7
