import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_return73 as r
    from check_snowrecon_story import safe

data = r.read(r.REPORT)


def test_directed_upper_bound():
    z = np.array([120.0, 116.0, 112.0, 114.0, 110.0])
    a, b = np.arange(4), np.arange(1, 5)
    grade = np.degrees(np.arctan(np.diff(z) / 10))
    assert r.maximum_drop((a, b, None, grade), z) == (8.0, 112.0)


def test_calibration_stop():
    ref = r.read(r.BASE / "sweetgrass/sweetgrass.json")["rows"]["base-north-west"]
    assert data["lots"] == ref["parcels"] == list(r.TRIO)
    assert data["target_m"] == ref["return_m"] == 482.558837890625
    assert data["top"]["n"] == 5 and not data["top"]["inside"]
    assert (
        data["bottom"]["sample_m"] < data["bottom"]["floor_m"] <= data["relaxed_end_m"]
    )
    assert data["cell_and_edge_drop_m"] <= data["relaxed_drop_m"] < data["target_m"]
    assert not data["regional_screening"] and data["result"] == "calibration_failed"
    assert min(data["free_bytes"]) >= 5 * 2**30 and data["network_bytes"] == 0
    assert len(data["controls"]) == 5 and r.controls() == data["controls"]
    assert r.median(v["ratio"] for v in data["controls"]) == data["median_ratio"]
    safe(data)


def test_local_cog_replay():
    if not (r.edge.mt.CACHE / "dem" / data["source"]).is_file():
        pytest.skip("Local USGS window unavailable")
    for k, v in r.calibration().items():
        if k not in ("free_bytes", "lots"):
            assert data[k] == v
