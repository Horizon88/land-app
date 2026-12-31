from copy import deepcopy
from pathlib import Path
import sys

import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_rules as rules


def test_limits():
    assert rules.national(5, 5, False, 0) is None
    for a, b in [(5.0000001, 0), (0, 5.0000001)]:
        assert rules.national(a, b, False, 0) == "national_depth"
    assert rules.national(0, 0, True, 0) == "contract_10m"
    assert rules.national(0, 0, False, 1e-12) == "protected_base"
    assert rules.national(None, 0, False, 0) == "boundary_unknown"
    assert rules.steep(100, True, True) == "steep_penalty"
    for cat, descent in [(False, False), (True, False), (False, True)]:
        assert rules.steep(100, cat, descent) == "steep"
    assert rules.vertical(145, 150, 140) == (
        "discretion",
        [dict(metric="relief", value_m=145, shortfall_m=5)],
    )
    assert rules.vertical(144.99, 150, 140)[0] == "fail"
    assert rules.vertical(149, 149, 140)[0] == "fail"


def test_resort_exclusion():
    site = sh.box(0, 0, 100, 100)
    assert not rules.resort_land(0.1)
    assert rules.resort_land(0.1000001)
    for shape in [site, sh.box(0, 0, 50, 100), sh.LineString([(50, 0), (50, 100)]).buffer(30)]:
        assert rules.resort_land(rules.share(site, sh.STRtree([shape])))


def test_hold_is_explicit():
    card = rules.read(rules.order.EDGE)["card"]
    assert card["tier"] == "pass" and card["first_stop"] == "registry_hold"
    obs = card["rule_refresh"]
    assert obs["pref_forest"] == "verify via registry"
    assert obs["grouping"] == "unknown" and obs["registry"] == "hold"
    assert obs["lots"][0]["areas_m2"] == {"06": 0, "08": 0, "10": 0}
    assert obs["lots"][1]["areas_m2"]["10"] > 0
    assert all(p["resort_fraction"] == 0 and p["land"] == "none" for p in obs["lots"])
    assert rules.read(rules.inputs.HONSHU_ORDER)["cards"][card["id"]]["class"] == 0
    for k in ("06", "08", "10"):
        bad = deepcopy(obs)
        bad["lots"][0]["areas_m2"][k] = 0.001
        with pytest.raises(ValueError):
            rules.edge_result(card, bad)


def test_replay_accounting():
    d = rules.inputs.cached_payload(rules.OUT)
    rules.check(d)
    groups = d["groups"]
    for name, count in {
        "rows": 522,
        "alternatives": 826,
        "edge": 1,
        "edge_alternatives": 5,
        "closed": 84,
        "corridors_a.corridors": 443,
        "corridors_b.corridors": 72,
        "mojgaps.rows": 1,
        "mojgaps.gaps": 408,
        "mojgaps.corridors": 515,
    }.items():
        assert len(groups[name]) == sum(d["counts"][name].values()) == count
        assert all("old_first_stop" in r and r["rule_refresh"] and r["reason"] for r in groups[name])
    assert all(
        r["rule_refresh"] == "over_cap" for r in groups["rows"] + groups["alternatives"] if r["lots"] > 5
    )
    assert sum("http_history" in r for r in groups["closed"]) == 19
    assert len(d["growth"]) == 13
    for w in d["growth"]:
        assert not w["missing_municipalities"]
        for a in w["attempts"]:
            assert 1 <= len(a["lots"]) <= 5 and a["first_stop"]
            assert all(str(i) in w["lots"] for i in a["lots"])
    d["groups"]["closed"][0]["owner_name"] = "forbidden"
    with pytest.raises(ValueError):
        rules.check(d)
