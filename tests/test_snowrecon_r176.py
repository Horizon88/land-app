from pathlib import Path
from unittest.mock import patch
import sys, pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r176 import check, validate, data, read


def test_evidence():
    check()


@pytest.mark.parametrize(
    "case", ["retry", "role", "road", "gap", "archive", "budget", "pass", "stage"]
)
def test_reject_changed_gate(case):
    d = data("r176")
    p = read("r176_plan")
    x = d["rows"][0]
    if case == "retry":
        p["inventory"][d["log"][0]["key"]]["status"] = "empty"
    if case == "role":
        d["rows"][20]["roles"][0] = "capacity"
    if case == "road":
        x["road"] = x["line"]["road"] = 1000.1
    if case == "gap":
        x["status"] = "fail"
    if case == "archive":
        d["archiveRequests"] = 1
    if case == "budget":
        d["downloadBytes"] = 2**30 + 1
    if case == "pass":
        d["passes"] = 1
    if case == "stage":
        x["margin"] = 0
    with pytest.raises(AssertionError):
        validate(d, p)
