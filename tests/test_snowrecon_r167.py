from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r167 import source, verify, read, inp, unpack


def test_frozen_census_and_native_gates():
    c, l = source()
    d = read(inp.R167)
    verify(d, c, l)
    d["frontier"][0]["base"]["road"] = 1000.001
    with pytest.raises(AssertionError):
        verify(d, c, l)


def test_gap_line_cannot_close():
    c, l = source()
    state = unpack(l["outcomes"])
    k = next(k for k in l["lines"] if state[int(k)] == 9)
    l["lines"][k]["status"] = "fail"
    with pytest.raises(AssertionError):
        verify(read(inp.R167), c, l)
