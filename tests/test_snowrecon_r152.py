import pytest
from scripts import snowrecon_inputs as inp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r152 import read, verify


def test_reconciles():
    verify(read(inp.R152))


@pytest.mark.parametrize(
    "field", ["overlap", "missing", "void", "snow", "road", "unmeasured"]
)
def test_rejects_corruption(field):
    d = read(inp.R152)
    x = d["results"]["12763"]
    if field == "overlap":
        d["lane5"]["intersection"].append(d["cards"][0]["id"])
    elif field == "missing":
        d["outer"].popitem()
    elif field == "void":
        d["outer"]["112"]["samples"][0]["tracks"][0] = 1
    elif field == "snow":
        x["margin"] = 0
    elif field == "road":
        x["traces"][0]["road"]["exact"] = False
    else:
        next(z for z in d["results"].values() if z["status"] == "unmeasured")[
            "status"
        ] = "fail"
    with pytest.raises(AssertionError):
        verify(d)
