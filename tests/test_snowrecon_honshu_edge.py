from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_honshu_edge as edge


@pytest.fixture(scope="module")
def report():
    data = edge.inputs.cached_payload(edge.OUT)
    edge.check(data)
    return data


def test_one_site(report):
    c = report["card"]
    assert c["tier"] == "pass" and c["registry"] == "hold"
    assert c["first_stop"] == "registry_hold" and c["rule_refresh"]["old_first_stop"] == "national_10m_through" and not c["forest"]["clear10"]
    assert c["canopy"] == "unconfirmed"
    assert [p["地番"] for p in c["lots"]] == ["622-2", "622-1"]
    assert len(c["alternatives"]) == 5
    assert [len(a) for a in c["alternatives"]] == [1, 1, 2, 2, 2]
    base, through = [sh.geometry.shape(p["geometry"]) for p in c["lots"]]
    assert base.touches(through)
    assert base.covers(sh.Point(c["cut"]["low"]))
    assert edge.terrain(c["cut"]) and not edge.terrain(c["setback"])
    assert c["forest"]["depth_upper_m"] < 2.115
    assert c["cut"]["snow_g02_22_cm"] == 251


def test_complete_audit(report):
    a = report["ledger"]
    assert a["counts"] == dict(rows=522, alternatives=826, no_overlap=1197, depth=3, no_forest_evidence=2)
    assert a["first_stops"] == {"return": 54, "low_outside_base": 85, "relief": 2, "no_dem": 5}
    assert len(a["stops"]) == 146 and a["edge_only"] == a["subtracted"] == 0


def test_no_combined_exceptions(report):
    t = report["card"]["cut"]
    for key, value in (
        ("return_m", 149.9999),
        ("relief_m", 149.9999),
        ("road_m", 1000.01),
        ("dem", "DEM5A"),
        ("low_on_base", False),
        ("steep_m", 100),
    ):
        assert not edge.terrain(dict(t, **{key: value}))
    for key, value in (("p25_m", 139.99), ("median_m", 149.99), ("max_steep_m", 100)):
        assert not edge.terrain(dict(t, robustness=dict(t["robustness"], **{key: value})))


def test_edge_limit_is_inclusive_and_cannot_bypass_other_checks():
    row = dict(
        gates=dict.fromkeys(edge.GATES, True),
        dem="DEM1A",
        provisional=False,
        snow_g02_22_v2="pass",
        snow_v2="pass",
        public_or_contract_30m=False,
        p2=None,
        robustness={"passed": True},
        kokuyu2025={"test": dict(overlap=True, clear10=False, depth_upper_m=5, contract_code_10m=False)},
    )
    assert edge.edge_stop(row) is None
    for key in ("snow_g02_22_v2", "snow_v2"):
        assert edge.edge_stop(dict(row, **{key: "marginal"})) == "snow"
    assert edge.edge_stop(dict(row, dem="DEM5A")) == "dem"
    assert edge.edge_stop(dict(row, gates=dict(row["gates"], G1=False))) == "land"
    row["kokuyu2025"]["test"]["depth_upper_m"] = 5.00000001
    assert edge.edge_stop(row) == "depth"


@pytest.mark.parametrize(
    "key,value", [("tier", "verified"), ("tier", "discretion"), ("registry", "cleared"), ("owner", "synthetic"), ("住所", "synthetic")]
)
def test_reject_changes(report, key, value):
    changed = deepcopy(report)
    changed["card"][key] = value
    with patch.object(edge, "build", return_value=report), pytest.raises(ValueError):
        edge.check(changed)
