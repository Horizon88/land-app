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


def test_review_cannot_skip_lift_or_return():
    d = read(inp.R161)
    case = d["discretion"]["cases"]["growth/358"]
    assert case["relief"] == 144.69 and case["return"]["median"] == 0
    assert case["checks"]["snow"] and not case["checks"]["gain"]
    del d["discretion"]["cases"]["growth/358"]
    with pytest.raises(AssertionError):
        verify(d)


def test_public_strip_source_independence():
    import shapely as sh
    from snowrecon_field102 import permitted_footprint

    p = sh.box(0, 0, 100, 100)
    keep = sh.box(0, 0, 4.9, 100)
    wide = sh.box(94.9, 0, 100, 100)
    assert permitted_footprint(p, {"hoan": keep})[0].equals(p)
    result, evidence = permitted_footprint(p, {"hoan": keep, "A45": wide})
    assert result.equals(p.difference(wide))
    assert evidence["hoan"]["width_m"] <= 5 < evidence["A45"]["width_m"]
