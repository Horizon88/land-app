"""Run 89 source and calibration invariants."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_floor_currency as fc


def test_named_columns():
    assert fc.snow.snow_columns(["G02_058", "G02_001"], [[999999], ["cell"]]) == (["cell"], [999999])
    assert fc.snow.normal_depth(999999) is None
    assert fc.snow.normal_depth(0) == 0
    with pytest.raises(KeyError):
        fc.snow.snow_columns(["G02_057", "G02_001"], [[], []])


def test_mixing_and_flips():
    with pytest.raises(ValueError, match="source"):
        fc.compare("G02-22", {"mesh_src": "G02-12"}, 100)
    assert fc.flip("pass", "fail") == "pass→fail"
    assert fc.flip("marginal", "pass") == "marginal→pass"
    assert fc.flip(None, "pass") == "unavailable"


def test_default_and_north():
    assert fc.inputs.policy()["mesh_src"] == fc.snow.MESH_SRC == "G02-12"
    for source in fc.SOURCES:
        assert "6841" in fc.grid.tile_hashes(source)
    raw = (fc.inputs.ROOT / fc.LINE).read_bytes()
    old = json.loads(raw)
    old.pop("regions_g02_22")
    assert fc.inputs.snowline_projection(raw, None, ()) == (json.dumps(old, indent=1)+"\n").encode()


def test_reproduce():
    report = fc.build(check=True)
    assert len(report["sites"]) == 13
    assert len(report["misses"]) == sum(r["stop"] == "floor" for r in
                                        fc.inputs.cached_payload(fc.inputs.RETURN_SCALE)["history"])
    assert all(row["G02-12"]["verdict"] == "pass" for row in report["sites"])
    for source in fc.SOURCES:
        missing = report["coverage"][source]["missing"]
        assert len(missing) + report["coverage"][source]["present"] == len(report["cells"])
        assert all(report["cells"][c][6] == report["cells"][c][9] == "unavailable" for c in missing)
    assert sum(len(g["codes"]) for g in fc.inputs.cached_payload(fc.inputs.GRID)["cells"]) == len(report["cells"])
    assert not any(k in json.dumps(report).lower() for k in ('"owner"', '"address"', '"name"'))
