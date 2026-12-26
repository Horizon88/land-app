"""Run 21 checks with no GIS services or private checkout."""
import json
from copy import deepcopy

import pytest

from scripts import snowrecon_screen as screen
from scripts import snowrecon_snapshot as snapshot
from scripts.snowrecon_inputs import ROOT, WINNERS, stamp


def test_six_gates():
    good = dict(base_clear=True, floor_verdict="pass", steep_sustained=False,
                return_15_25_m=150, cat_ok=True, osm_road_m=1000)
    changes = [("base_clear", False), ("floor_verdict", "marginal"),
               ("steep_sustained", True), ("return_15_25_m", 149),
               ("cat_ok", False), ("osm_road_m", 1001)]
    rows = [good] + [dict(good, **{k: v}) for k, v in changes]
    assert [screen.failed_gates(r) for r in rows] == [
        [], ["clear"], ["floor"], ["steep"], ["return"], ["cat"], ["road"]]
    for key, _ in changes:
        partial = good.copy()
        del partial[key]
        assert screen.failed_gates(partial)
    assert screen.failed_gates(dict(good, base_clear="unverified")) == ["clear"]
    assert screen.failed_gates(dict(good, cat_ok=1, osm_road_m=False)) == ["cat", "road"]


@pytest.mark.parametrize("town", [None, ("渡島", ""), ("檜山", ""), ("後志", "岩内町")])
def test_exclusions(town):
    assert not screen.allowed(town)


def test_screen_whitelist_and_original_scores():
    pool, results = screen.checked_results()
    assert stamp([WINNERS])[WINNERS] == json.loads((ROOT / screen.POOL).read_bytes())["_inputs"][WINNERS]
    p = pool["plots"][0]
    props = dict(p, region="Hokkaido, Japan", name="private text", notes="private text")
    feature = dict(properties=props, geometry=dict(type="Point", coordinates=[p["lon"], p["lat"]]))
    select = lambda: snapshot.screen_pool([feature], set(), lambda rows: rows)
    assert select() == [p]
    assert not snapshot.screen_pool([feature], {p["id"]}, lambda rows: rows)
    for change in (dict(score=70), dict(score=59.99), dict(status="rejected"),
                   dict(audit="flag"), dict(name="Iwanai 331"), dict(region="Iwate, Japan")):
        feature["properties"] = dict(props, **change)
        assert not select()
    assert snapshot.MIN_SCORE == 70
    dirty = deepcopy(pool)
    dirty["plots"][0]["notes"] = "private text"
    with pytest.raises(ValueError):
        screen.validate_pool(dirty)
    assert all(results[r["id"]]["score"] == r["score"] for r in pool["plots"])
