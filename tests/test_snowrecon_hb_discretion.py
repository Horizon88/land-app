import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_hb_discretion as rule
import snowrecon_inputs as inputs


@pytest.mark.parametrize("metric", ["Vertical", "Relief", "Return median"])
def test_exact_single_cutoff(metric):
    options = dict(floor="pass", other_gates=True)
    assert rule.review({metric: (150, 150)}, **options) is None
    assert rule.review({metric: (145, 150)}, **options)["tier"] == "discretion"
    for value in (135, 144.99999999999997):
        assert rule.review({metric: (value, 150)}, **options)["tier"] == "fail"
    close = rule.review({metric: (149.64474482681385, 150)}, **options)
    assert close["tier"] == "discretion"
    assert close["misses"][0]["shortfall_m"] == "0.35525517318615"


def test_no_second_exception_or_missing_gate():
    single = {"Median": (147, 150), "p25": (135, 135)}
    assert rule.review(single, floor="unverified", other_gates=True)["tier"] == "unverified"
    assert rule.review(single, floor="pass", other_gates=None)["tier"] == "unverified"
    assert rule.review(single, floor="pass", other_gates=False)["tier"] == "fail"
    assert rule.review(single, floor="fail", other_gates=True)["tier"] == "fail"
    assert rule.review(dict(single, p25=(134, 135)), floor="pass", other_gates=True)["tier"] == "fail"
    assert rule.review(dict(single, p25=(None, 135)), floor="pass", other_gates=True)["tier"] == "unverified"


def test_current_hokkaido_review():
    result = rule.hokkaido(inputs.cached_payload(inputs.CURRENT_SEARCH))
    assert result == inputs.cached_payload(inputs.CURRENT_CARDS)["discretion"]
    assert {r["id"]:r["tier"] for r in result["rows"]} == {
        "HB-014": "fail", "HB-019": "fail", "HB-020": "unverified"}
    assert all(r["tier"] != "pass" for r in result["rows"])
