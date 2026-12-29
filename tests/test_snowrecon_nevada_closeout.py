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
