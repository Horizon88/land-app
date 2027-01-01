import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r153 import verify, read, inp


@pytest.fixture(scope="module")
def census():
    return read(inp.R153_CENSUS)


def test_reconcile(census):
    verify(read(inp.R153), census)


@pytest.mark.parametrize(
    "key", ["lane", "void", "omission", "margin", "road", "control"]
)
def test_reject(census, key):
    d = read(inp.R153)
    if key == "lane":
        d["reserved"][0] = census["ids"][0]
    if key == "void":
        d["results"]["T145"]["traces"][0]["tracks"][3] = 1
    if key == "omission":
        d["results"].pop("H9160")
    if key == "margin":
        d["frontier"][0]["margin"] = 0
    if key == "road":
        d["cards"][0]["road"]["lower"] = 0
    if key == "control":
        d["tsukioka"]["median_m"] = 150
    with pytest.raises(AssertionError):
        verify(d, census)
