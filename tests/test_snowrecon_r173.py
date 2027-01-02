import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r173 import check, data, verify


def test_publication():
    check()


@pytest.mark.parametrize("case", ["gap", "limit", "archive", "prior"])
def test_refuse_changed_evidence(case):
    d = data("r173")
    if case == "gap":
        next(x for x in d["rows"] if x.get("void"))["outcome"] = "fail"
    if case == "limit":
        d["rows"][0]["lift"]["closest"]["road"] = 1000.01
    if case == "archive":
        d["archives"]["requests"] = 1
    if case == "prior":
        next(x for x in d["rows"] if x.get("sources"))["sources"] = []
    with pytest.raises(AssertionError):
        verify(d, data("r173_census"))
