import sys
from pathlib import Path
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r165 import FULL, read, inp, verify, check_mask, check_return


def test_rebuild_census_and_votes():
    verify(read(inp.R165), read(FULL))


@pytest.mark.parametrize("layer", ["line", "corridor", "samples", "track"])
def test_real_void_rejects_crossing(layer):
    x = read(inp.R165)["cards"][0]
    check_mask(x)
    hole = sh.geometry.shape(x["voids"]).representative_point()
    bad = list(hole.coords[0])
    if layer == "line":
        x["line"]["coordinates"][0] = bad
    elif layer == "corridor":
        x["corridor"] = x["voids"]
    elif layer == "samples":
        x["samples"][0][1] = bad
    else:
        x["crb"]["grids"][0]["track"][1] = bad
    with pytest.raises(AssertionError):
        check_mask(x)


def test_no_missing_base_vote():
    r = read(inp.R165)["cards"][0]["crb"]
    r["grids"][0]["baseValid"] = False
    with pytest.raises(AssertionError):
        check_return(r)
