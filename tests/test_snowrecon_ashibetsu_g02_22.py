"""Offline checks of the published survey, limits and failure handling."""

from pathlib import Path
import sys
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_ashibetsu_g02_22 as checker
import snowrecon_ashibetsu_g02_22 as a


def report():
    return a.inputs.cached_payload(a.inputs.ASHIBETSU)


def test_survey_replay():
    d = report()
    checker.check(d)
    assert d["census"] == {"芦別市": 303, "赤平市": 26}
    assert (d["measured"], d["baseline"], d["planned"]) == (41, 34, 1491)
    assert a.plan.keys(a.plan.halo(d["order"][0]["code"])) == set(
        map(tuple, d["order"][0]["keys"])
    )


def test_changed_footprint():
    d = report()
    d["order"][0]["keys"].pop()
    with pytest.raises(ValueError, match="halo keys"):
        checker.check_plan(d)


def test_archive_cannot_be_assumed():
    d = report()
    d["status"] = "archive_pending"
    d["slots"] = 1
    with pytest.raises(ValueError, match="pending results"):
        checker.check(d)


def test_native_lru():
    with pytest.raises(ValueError, match="DEM1A cap"):
        a.Cache(301 * a.MB)
    cache = a.Cache(8)
    for k in "aba":
        cache.remember(k, np.zeros(8, dtype=np.uint8))
    assert list(cache.data) == ["a"]
    assert cache.peak == 8


def test_workspace_cleanup(tmp_path, monkeypatch):
    path = tmp_path / "scratch"
    monkeypatch.setenv("SNOWRECON_SCRATCH", str(path))
    with pytest.raises(RuntimeError):
        with a.workspace() as scratch:
            assert scratch.path.exists()
            raise RuntimeError
    assert not path.exists()
