from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r166 import verify, read, inp


def test_reconcile():
    verify(read(inp.R166))


@pytest.mark.parametrize("field", ["current", "status", "road", "rdCtg", "hold"])
def test_reject_unproved_results(field):
    d = read(inp.R166)
    if field == "hold":
        next(iter(d["holds"].values()))["status"] = "fail"
    elif field == "rdCtg":
        d["sample"][0]["rdCtg"] = 0
    else:
        d["roads"][0][field] = (
            "pass" if field == "status" else d["controls"]["station3553623"]["road"]
        )
    with pytest.raises(AssertionError):
        verify(d)
