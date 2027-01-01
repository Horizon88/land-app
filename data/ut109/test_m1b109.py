import json
from pathlib import Path
import pytest
import snowrecon_search_gate2_m1b as m

D = Path(__file__).parent
cal = json.loads((D.parent / "gate74d/calibration.json").read_text())


def check(values, flag=True, **kw):
    lidar = cal["lidar"]
    args = dict(
        native_verified=True,
        land="unresolved",
        lots=lidar["parts"],
        cat_clear=True,
        descent_clear=True,
    )
    row = dict(lidar["inputs"], steep_sustained=False)
    row.update(values)
    return m.decision(row, cal["corridor"]["fit"], m1b=flag, **{**args, **kw})


@pytest.mark.parametrize("key", ["drop", "vert_above_floor_m"])
@pytest.mark.parametrize("miss", [4.9, 5, 5.0000000001, 5.1])
def test_one_miss(key, miss):
    a = {key: 150 - miss}
    assert check(a) == ("discretion" if miss <= 5 else "fail")
    a["steep_sustained"] = True
    assert check(a) == (m.STEEP if miss <= 5 else "fail")
    assert check(a, cat_clear=False) == "fail"
    assert check(a, descent_clear=False) == "fail"
    assert check(a, native_verified=False) == "pending_lidar"
    assert check(a, land=m.s2.EXCLUDED) == m.s2.EXCLUDED
    assert check(a, lots=[]) == "boundary review"


def test_multiple_and_hard_limits():
    v = dict(vert_above_floor_m=145.1)
    assert check(dict(v, return_15_25_m=149)) == "fail"
    assert check(dict(v, drop=146)) == "fail"
    assert check(dict(v, drop=146), False) == "discretion"
    assert check(dict(v, ski_ac_above_floor=0)) == "fail"
    for other in [
        dict(road_m=1000.01),
        dict(models={m.s2.us.CFG["active"]: dict(days_without_refill=0)}),
    ]:
        assert check(other) == "fail" and check(dict(v, **other)) == "fail"
    assert check(dict(v, transport=False)) == "fail"
    assert check(dict(v, vert_above_floor_m=None)) == "unverified"


def test_defaults_and_controls():
    for flag in [True, False]:
        assert check(dict(steep_sustained=True), flag) == "steep terrain review"
        assert check({}, flag, land=m.s2.EXCLUDED) == m.s2.EXCLUDED
    args = dict(
        native_verified=True,
        land="clear",
        lots=cal["lidar"]["parts"],
        cat_clear=True,
        descent_clear=True,
    )
    for changes in [
        {},
        dict(vert_above_floor_m=145.1, drop=146, steep_sustained=False),
    ]:
        row = dict(cal["lidar"]["inputs"], **changes)
        fit = cal["corridor"]["fit"]
        assert m.decision(row, fit, **args) == m.s2.decision(row, fit, **args)
