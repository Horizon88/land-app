import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r156 import verify, read, inp


def test_growth():
    verify(read(inp.R156))


@pytest.mark.parametrize(
    "field",
    [
        "hold",
        "anchor",
        "travel",
        "snow",
        "gate",
        "lot",
        "contact",
        "margin",
        "overlap",
        "road",
        "steep",
        "replay",
    ],
)
def test_drift(field):
    d = read(inp.R156)
    x = d["rows"][d["order"][0]]
    y = d["sets"][x["best"]]
    if field == "hold":
        d["holds"].popitem()
    if field == "anchor":
        d["anchors"][0]["count"] = 1
    if field == "travel":
        x["travel"].popitem()
    if field == "snow":
        x["snow"]["live"] = "fail"
    if field == "gate":
        y["status"] = "pass"
    if field == "lot":
        y["lots"].append(y["lots"][0])
    if field == "contact":
        x["contacts"].popitem()
    if field == "margin":
        y["margin"] = 0
    if field == "overlap":
        d["intersection"].append(x["lots"][0])
    if field == "road":
        y["road"]["exact"] = False
    if field == "steep":
        y["longestM"] = -1
    if field == "replay":
        d["replayed"].pop()
    with pytest.raises(AssertionError):
        verify(d)


def test_gain_only_cannot_fail():
    d = read(inp.R156)
    p = next(iter(d["discretion"].values()))
    p.update(median=150, p25=135, pitchMin=0, pitchMax=25, cross=7, clearance=11, inside=True, failures={})
    with pytest.raises(AssertionError):
        verify(d)
