import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r175 import verify, check, data


def test_ward_closure():
    check()


@pytest.mark.parametrize(
    "case", ["pin", "snow", "unknown", "zone", "area", "lot", "request", "scope"]
)
def test_invalid_closure(case):
    d = data("r175")
    x = d["rows"][0]
    r = d["cells"][x["high"]]
    if case == "pin":
        next(iter(d["archives"].values()))["sha256"] = ""
    if case == "snow":
        r["mesh"]["G02-12"] = 160
    if case == "unknown":
        r["live"] = None
    if case == "zone":
        r["zone145"] = 1
    if case == "area":
        x["area"] += 0.001
    if case == "lot":
        d["census"]["lots"] = 1
    if case == "request":
        d["requests"] = 1
    if case == "scope":
        d["scope"]["intersection"] = 1
    with pytest.raises(AssertionError):
        verify(d)
