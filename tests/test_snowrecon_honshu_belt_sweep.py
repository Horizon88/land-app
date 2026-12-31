"""Snowbelt controls and offline census. Gate edges also exercised by test_snowrecon_honshu_sweep."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_belt_sweep as belt


def test_inventory():
    data = belt.s.inputs.cached_payload(belt.OUT)
    sources = belt.read(belt.SOURCES)
    belt.check(data, sources)
    assert {t["code"]: t["name"] for t in data["towns"] if t["code"] in {"20206", "20425"}} == {
        "20206": "諏訪市",
        "20425": "木祖村",
    }
    assert sum(t["funnel"]["qualified"] for t in data["towns"]) == 3407
    assert sum(len(t["cells"]) for t in data["towns"]) == 12017
    assert belt.s.packet(data["rows"]) == Path(belt.PACKET).read_text()
    r = next(a for t in data["towns"] for a in t["assemblies"])
    r[2]["owner"] = "injected"
    with pytest.raises(ValueError):
        belt.check(data, sources)


def test_no_coarse_promotion():
    assert belt.diagnostic(147.04) == "fail"
    assert belt.diagnostic(147.05) == "marginal"
    assert belt.diagnostic(171) == "pass"
    assert belt.s.rules.vertical(145, 150, 140)[0] == "discretion"
    assert belt.s.rules.vertical(145, 149, 140)[0] == "fail"
    assert belt.s.rules.steep(100, True, True) == "steep_penalty"


def test_control():
    control = belt.read(belt.OUT)["control"]
    belt.s.regression([control])
    control["depth_m"] += 1e-8
    with pytest.raises(ValueError):
        belt.s.regression([control])
