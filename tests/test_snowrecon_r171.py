"""Local regression checks. Never send a request from the test suite."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r171 import check_index, verify, read, inp
    from snowrecon_r171 import build
    import snowrecon_r171_sources as sources


def test_published_index():
    verify(read(inp.R171))


def test_missing_round_cannot_pass():
    data = read(inp.R171)
    data["rounds"] = 1
    with pytest.raises(AssertionError):
        verify(data)


def test_drift_in_copied_travel():
    data = read(inp.R171)
    data["rows"][0]["travel"]["strip"][1] += 1
    with pytest.raises(AssertionError):
        check_index(data)


def test_guard_before_network(tmp_path):
    with patch.object(sources, "ROOT", tmp_path), patch.object(
        sources.shutil, "disk_usage"
    ) as space, patch.object(sources, "build_opener") as client:
        space.return_value.free = 6 * 2**30 - 1
        with pytest.raises(RuntimeError, match="disk guard"):
            sources.request("notice", sources.NOTICE)
        client.assert_not_called()
        assert not list(tmp_path.iterdir())


def test_retry_order_and_spacing():
    data = read(inp.R171)
    receipts = data["receipts"]
    assert len(sources.sources()) == 10 and "01397" in sources.sources()[0]
    assert len(receipts) == 32
    receipts["2-0"]["start"] = receipts["1-9"]["end"]
    with pytest.raises(AssertionError):
        build(receipts)
