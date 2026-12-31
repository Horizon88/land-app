"""Snapshot and independent policy checks for the Ravalli comparison."""

from pathlib import Path
import sys
from unittest.mock import patch
from collections import Counter

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ravalli75 as r
    from check_snowrecon_story import safe

d = r.read(r.DOC / "report.json")
rows = d["layouts"]
s = d["sources"]
ledger = d["ledger"]
run = r.read(r.OUT / "run.json")


def test_prior_holds():
    v = d["followup"]
    assert v["attempts"] == 1 and v["retry"] == dict(
        host="gis.blm.gov", http=500, status="pending_retry"
    )
    before = r.read(r.b.DOC / "report.json")["layouts"][v["layout"]]["attempt"]
    assert v["grid"]["windows"] == before["windows"]
    assert v["grid"]["sha256"] == before["sha256"]
    assert v["grid"]["missing"] == v["prior_missing"] == 167996


def test_sources():
    assert set(s) == set(r.scope())
    assert len(s) == 12
    assert s["BR-13156417101100000"]["fit"]["r2"] == 0.20977347082644804
    assert s["BR-13096931101070000"]["fit"]["status"] == "floor_near_miss"
    assert all(
        x["fit"]["status"] != "qualified" for k, x in s.items() if k.startswith("BR-")
    )
    assert sum(len(v["neighbours"]) - 1 for v in ledger.values()) == 179
    for i, v in ledger.items():
        assert (
            v["neighbours"][i]["reason"] == "anchor" and len(v["getting_there_km"]) == 7
        )
        for j, u in v["neighbours"].items():
            if i != j:
                assert u["boundary"]["kind"] and u["reason"]
                if u["boundary"]["kind"] == "point":
                    assert not u["boundary"]["connected"]
    joint = d["clusters"]["group-131177"]
    assert not joint["continuous"] and not joint["same_block"]
    assert d["clusters"]["group-13166533"]["same_block"]
    assert not d["clusters"]["group-13166514"]["same_block"]


def test_joint_layouts():
    assert len(rows) == 34
    for k, v in rows.items():
        assert not v["claim"] and not v["promote"] and len(v["getting_there_km"]) == 7
        assert 1 <= len(v["lots"]) <= 3 and {
            ledger[i]["block"] for i in v["objects"]
        } == {v["block"]}
        assert v["boundary_ok"] == all(
            r.a.m.permitted(ledger[i]["sources"]) for i in v["objects"]
        )
        if not v["boundary_ok"]:
            assert v["reason"] == "boundary review"
        l = v["lidar"]
        assert not l["missing"] and l["required"] > 0
        assert {"cat", "return"} <= l["routes"].keys()
        assert "avalanche_exposure" in l["exposure"]
        assert v["fit"]["status"] == r.gate.floor_status(v["fit"])
        assert all(v["fit"][j] == l["fit"][j] for j in ["n", "r2", "floor_m"])
        assert len(v["fit"]["stations"]) == v["fit"]["n"]
        if v["fit"]["status"] != "qualified":
            assert (
                v["reason"] != "pass"
                and l.get("days") is None
                and l.get("vertical_m") is None
            )
        if v["site"] == "MT-10":
            assert v["badge"] == v["shadow"]["badge"] == r.BADGE
            assert v["fit"]["status"] == "no_R0_floor"
    assert rows[s["MT-10"]["exact_layout"]]["fit"]["r2"] == 0.3415782766857998
    assert Counter(
        (v["fit"]["n"], v["fit"]["r2"]) for v in rows.values() if v["site"] == "MT-10"
    ) == {(7, 0.3415782766857998): 27, (8, 0.2795172297521649): 1}
    assert r.a.m.permitted({"pad": dict(depth_m=5, width_m=5)})
    assert not r.a.m.permitted({"pad": dict(depth_m=5, width_m=5.00001)})
    graph = {"base": {"other"}, "other": {"base"}}
    assert r.gate.same_owner(graph, dict(base=1, other=2), {"base"}) == [("base",)]
    assert r.gate.same_owner(graph, dict(base=1, other=1), {"base"}) == [
        ("base",),
        ("base", "other"),
    ]


def test_exact_lidar():
    mt2 = rows[s["MT-2"]["exact_layout"]]
    assert mt2["fit"]["floor_m"] == 1608.4416198093156
    assert mt2["lidar"]["return_m"] == 128.331787109375
    assert {k for k, v in mt2["lidar"]["gates"].items() if not v["pass"]} == {
        "intermediate"
    }
    assert d["forest"]["pad_gap_m"] > 5 > d["forest"]["sma_gap_m"]
    assert d["forest"]["dual_edge_cell"] is None
    assert rows[s["MT-10"]["exact_layout"]]["lidar"]["return_m"] == 111.6768798828125
    assert (
        max(v["lidar"]["return_m"] for v in rows.values() if v["boundary_ok"])
        == 129.133544921875
    )
    for grid in run["grids"].values():
        assert not grid["missing"] and len(grid["sha256"]) == 64
        for window in grid["windows"]:
            if "window" in window:
                proof = window["identity"]
                assert (
                    proof["valid"] > 0
                    and proof["different"] == 0
                    and proof["resolution_m"] == 1
                )
                assert "MT_RavalliGraniteCusterPowder_2019_B19" in window["url"]


def test_privacy_and_meter():
    safe(d)
    for p in r.OUT.glob("*.json"):
        safe(r.read(p))
    assert all(not v["cadastral"]["inside"] for v in d["checks"]["lots"].values())
    assert 0 < run["meter"] <= 2**31 and min(run["free_bytes"]) >= 5 * 2**30
    assert not r.read(r.OUT / "handoff.json")["claims"]
    ids = [
        p for k in r.read(r.D / "snowrecon_us_lidar_claims.json") for p in k.split("+")
    ]
    assert len(ids) == len(set(ids))
