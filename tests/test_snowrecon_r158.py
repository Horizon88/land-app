import pytest, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r158 import verify, read, inp


def test_frozen_packet():
    d = read(inp.R158)
    verify(d)
    x = d["rows"][d["order"][0]]
    for record, k, v in [
        (x, "status", "pass"),
        (d["atlas"][1], "sites", 3),
        (x, "travel", {}),
        (x, "median", x["median"] + 0.001),
    ]:
        old = record[k]
        record[k] = v
        with pytest.raises(AssertionError):
            verify(d)
        record[k] = old
