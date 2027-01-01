import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r161 import read, inp, verify


def test_no_lost_growth_or_hold():
    d = read(inp.R161)
    verify(d)
    d["sourceOutcomes"].popitem()
    with pytest.raises(AssertionError):
        verify(d)
    d = read(inp.R161)
    d["growth"]["rows"][0]["members"].clear()
    with pytest.raises(AssertionError):
        verify(d)


def test_no_false_road_credit():
    d = read(inp.R161)
    d["trials"][d["order"][0]]["road"] = 1000.001
    with pytest.raises(AssertionError):
        verify(d)
