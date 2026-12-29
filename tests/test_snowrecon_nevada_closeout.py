import json

import pytest

from scripts.snowrecon_nevada_closeout import OUT, summarize


def test_nevada_windows():
    data = json.loads(OUT.read_bytes())
    windows = data["windows"]
    assert len(windows) == 15
    assert sum(w["tiers"].get("pass", 0) for w in windows.values()) == 3
    assert sum(w["resort_controls"] for w in windows.values()) == 1
    assert sum(w["tiers"].get("unverified", 0) for w in windows.values()) == 11
    for row in [*windows.values(), *data["diagnostics"].values()]:
        assert [(f["radius_km"], f["diagnostic"]) for f in row["fits"]] == [
            (60, False),
            (80, True),
            (100, True),
        ]
    assert all(w["stop"] for w in windows.values())


def test_discretion_requires_known_gates():
    with pytest.raises(ValueError):
        summarize([dict(tier="discretion", gates=dict(floor=None, intermediate=False))])


def test_santa_rosa_recomputes_binding_and_exact_shortfall():
    row = dict(
        snowrecon_id="NV-HUMBOLDT-4014113",
        tier="unverified",
        binding_gate="floor",
        return_15_25_m=145.63569963221198,
        private_days=None,
        gates=dict(floor=None, capacity=None, intermediate=False, vertical=True),
    )
    result = summarize([row])
    assert result["binding"] == {"return": 1}
    assert result["decisions"] == [dict(
        snowrecon_id=row["snowrecon_id"], tier="unverified", binding_gate="return",
        measured_m=row["return_15_25_m"], threshold_m=150, shortfall_m="4.36430036778802",
    )]
    window = json.loads(OUT.read_bytes())["windows"]["Santa Rosa"]
    assert result["decisions"][0] in window["decisions"]
    unresolved = [d["binding_gate"] for d in window["decisions"] if d["tier"] == "unverified"]
    assert sorted(unresolved) == ["floor"] * 4 + ["return"]
    assert window["binding"]["return"] == sum(d["binding_gate"] == "return" for d in window["decisions"])
