"""Sweep evidence, rule boundaries and regression controls. No external cache."""

from pathlib import Path
import sys
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_sweep as sweep
from snowrecon_honshu_sweep import rules


def test_public_boundaries():
    assert rules.national(5.0, 5.0, False, 0) is None
    for a, b in [(5.0000001, 0), (0, 5.0000001)]:
        assert rules.national(a, b, False, 0) == "national_depth"
    assert rules.national(0, 0, False, 1e-12) == "protected_base"
    assert rules.national(0, 0, True, 0) == "contract_10m"
    assert rules.resort_land(0.10000001)


def test_exact_discretion_and_steep():
    assert rules.vertical(145, 150, 140) == (
        "discretion",
        [dict(metric="relief", value_m=145, shortfall_m=5)],
    )
    for triple in [(144.99, 150, 140), (149, 149, 140), (150, 149, 139)]:
        assert rules.vertical(*triple)[0] == "fail"
    for cat, ret in [(True, False), (False, False), (False, True)]:
        assert rules.steep(100, cat, ret) == "steep"
    assert rules.steep(100, True, True) == "steep_penalty"


def test_base_required():
    with pytest.raises(ValueError, match="lot count"):
        sweep.measure(None, range(6), None)
    base = sh.box(0, 0, 1, 1)
    assert sweep.low_stop(base, sh.Point(1.1, 0.5)) == "low_outside_base"
    assert sweep.low_stop(base, sh.Point(0.1, 0.5)) is None


def test_budget_is_explicit():
    rows, tiles = sweep.screen_options(
        type("Town", (), dict(code=None, usable=lambda *args: None))(), [[1], [2]], 0
    )
    assert not tiles
    assert rows == [dict(first_stop="deferred_budget")] * 2


def test_funnel_and_controls():
    data = sweep.inputs.cached_payload(sweep.OUT)
    sweep.check(data)
    assert {r["prior_stop"] for r in data["controls"].values()} == {"snow_fail_g02_22", "return"}
    assert (sweep.inputs.ROOT / sweep.PACKET).read_text() == sweep.packet(data["rows"])
    assert sweep.read(sweep.SOURCES)["moj"].keys() == data["towns"].keys()
    (edge,) = [r for r in data["rows"] if r["key"] == sweep.read(sweep.EDGE)["card"]["key"]]
    assert sorted((p["地番"], p["through"]) for p in edge["parcels"]) == [
        ("622-1", True),
        ("622-2", False),
    ]
    edge["parcels"][0]["owner"] = "injected"
    with pytest.raises(ValueError):
        sweep.check(data)
