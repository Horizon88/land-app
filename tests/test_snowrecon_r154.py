import pytest, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r154 import verify, read, inp


def test_inventory():
    verify(read(inp.R154), read(inp.R154_CENSUS))


@pytest.mark.parametrize(
    "field",
    [
        "lane",
        "cover",
        "missing",
        "gain",
        "archive",
        "gap",
        "frontier",
        "travel",
        "road",
    ],
)
def test_rejects_changes(field):
    d, c = read(inp.R154), read(inp.R154_CENSUS)
    if field == "lane":
        d["lane7"]["intersection"].append(c["queue"][0])
    if field == "cover":
        c["lots"][c["queue"][0]]["review"] = []
    if field == "missing":
        d["results"].pop("H7767")
    if field == "gain":
        d["results"]["H1946"]["bound"]["missing"] = 1
    if field == "archive":
        c["towns"]["15225"]["size"] = 0
    if field == "gap":
        d["results"]["T160"]["status"] = "pass"
    if field == "frontier":
        d["frontier"].reverse()
    if field == "travel":
        d["cards"][0]["travel"].popitem()
    if field == "road":
        d["cards"][0]["road"]["exact"] = False
    with pytest.raises(AssertionError):
        verify(d, c)
