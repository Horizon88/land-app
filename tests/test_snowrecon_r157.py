from pathlib import Path
import sys, pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r157 import verify, read, inp


def test_resolution():
    data = read(inp.R157)
    verify(data)
    x = data["rows"][data["order"][0]]
    for record, key, value in [
        (x, "status", "pass"),
        (x, "travel", {}),
        (x["fine"], "gain", 80),
        (data["lane9"], "intersection", ["conflict"]),
        (data["controls"], "hb", 121),
        (x, "margin", 0),
    ]:
        old = record[key]
        record[key] = value
        with pytest.raises(AssertionError):
            verify(data)
        record[key] = old
