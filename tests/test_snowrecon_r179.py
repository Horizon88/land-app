from pathlib import Path
from unittest.mock import patch
import sys
import numpy as np
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r179 import check, validate, data, terrain


def test_atlas():
    check()


@pytest.mark.parametrize(
    "case",
    [
        "verdict",
        "download",
        "restore",
        "lost",
        "duplicate",
        "honshu",
        "weight",
        "order",
        "gain",
        "drop",
        "band",
    ],
)
def test_reject(case):
    d = data("r179")
    r = d["rows"][0]
    v = d["cells"][r["mesh"]]
    if case == "verdict":
        d["verdicts"] = 1
    if case == "download":
        d["downloads"] = 1
    if case == "restore":
        d["restore"] = "done"
    if case == "lost":
        d["rows"].pop()
    if case == "duplicate":
        d["rows"][-1] = r
    if case == "honshu":
        d["scope"]["intersection"] = 1
    if case == "weight":
        r["weighted"] += 1
    if case == "order":
        d["rank"].reverse()
    if case == "gain":
        v["lift"]["gain"] = 79
    if case == "drop":
        v["descent"]["met"] = False
    if case == "band":
        v["band"] += 1
    with pytest.raises(AssertionError):
        validate(d)


def test_connected_drop(tmp_path, monkeypatch):
    monkeypatch.setattr(terrain, "T", tmp_path)
    terrain.compile_solver()
    hole = terrain.NODATA
    for values, drop in [
        ([[9, 7, 7, 7, 0]], 9),
        ([[9, 7, 8, 1]], 7),
        ([[9, hole], [hole, 1]], 0),
        ([[9, hole, 1]], 0),
    ]:
        h = np.asarray(values, dtype=np.int32)
        out = np.zeros(3, dtype=np.int32)
        terrain.lib.descent(h.ctypes.data, h.shape[1], h.size, out.ctypes.data)
        assert out[0] == drop
