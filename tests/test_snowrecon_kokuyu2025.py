from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_kokuyu2025 as k


def test_contract_key():
    assert k.contract("0" * 10 + "0001" + "0" * 9)
    assert not k.contract("0" * 23)
    for code in ("", "x" * 23, "1" * 24):
        with pytest.raises(ValueError):
            k.contract(code)


def test_overlap_and_depth():
    g = sh.box(0, 0, 100, 100)
    old = k.Forest([sh.box(-50, 0, 2, 100)], [False])
    clear = k.Forest([sh.box(-50, 0, -11, 100)], [False])
    near = k.Forest([sh.box(-50, 0, -9.99, 100)], [True])
    ev = k.evidence(g, [old, clear, clear])
    assert ev["a13_fraction"] == 0.02
    assert 2 <= ev["a13_depth_upper_m"] <= 2.01
    assert all(k.allowed([ev], dict(iou=0.8, p90_m=5)).values())
    blocked = k.evidence(g, [old, near, old])
    assert blocked["contract_code_10m"] and not blocked["clear10"]
    assert not k.allowed([blocked], dict(iou=0.8, p90_m=5))["zero_a45"]
    assert not k.allowed([ev], dict(iou=0.95, p90_m=10))["agreement_guard"]
    for update in (dict(a13_fraction=0.02000001), dict(a13_depth_upper_m=5)):
        assert not k.allowed([dict(ev, **update)], dict(iou=0.8, p90_m=5))["sliver"]


def test_farm_never_base():
    r = dict(stop="farm", source="pair")
    farm = dict(farm=True, protection=False, land="none")
    assert k.base_gate(r, [farm]) == "no_base"
    assert k.base_gate(r, [farm, dict(farm, farm=False, protection=True)]) == "no_base"


def test_inventory_and_privacy():
    d = k.inputs.cached_payload(k.inputs.KOKUYU_2025)
    rows = d["diagnostics"]
    assert len(rows) == 1284 and len({r["key"] for r in rows}) == 1227
    assert len(d["towns"]) == 29
    for town in d["towns"].values():
        assert town["n"] == 50
        for kind in ("kokuyu2025", "a45"):
            x = town[kind]
            assert 0 <= x["iou"] <= 1 and 0 <= x["p50_m"] <= x["p90_m"]
    assert len(d["no_sheet"]) == 3 and not any(r["national"] for r in d["no_sheet"])
    assert sum(d["mojgaps"]["counts"].values()) == 408
    for lane, summary in d["counts"].items():
        assert Counter(r["first_stop"] for r in rows if r["tested_lane"] == lane) == summary
    assert sum(bool(r["terrain"]) for r in rows) == 349
    assert sum(all(r["conditions"].values()) for r in rows if r["stop"] == "national") == 12
    for r in rows:
        assert r["first_stop"] and r["tier"] == "fail"
        assert set(r["lot_keys"]) <= d["lots"].keys()
        if r["stop"] == "national":
            assert r["p90_m"] == d["towns"][r["code"]]["kokuyu2025"]["p90_m"]
            if r["terrain"]:
                assert all(r["conditions"].values())
        elif r["terrain"]:
            assert any(f["farm"] for f in r["flags"])
            assert any(not (f["farm"] or f["protection"]) for f in r["flags"])
    d["diagnostics"][0]["owner"] = None
    with pytest.raises(ValueError, match="unreviewed"):
        k.l.validate_evidence({}, d)
