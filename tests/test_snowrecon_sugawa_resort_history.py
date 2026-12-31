"""A former resort point cannot clear a lot or prove that it was resort land."""

import json
import sys
from pathlib import Path

import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_sugawa_resort_history as history


@pytest.fixture
def data():
    return json.loads((history.inputs.ROOT / history.OUT).read_bytes())


def test_review_coverage(data):
    history.check(data)
    originals = [r for r in data["lots"] if r["original"]]
    assert {r["index"] for r in originals} == {222855, 222858, 222859, 222867}
    assert {r["index"] for r in data["lots"] if not r["original"]} == {
        206404, 222846, 222848, 222856, 223712
    }
    assert min(r["operating_area_m"] for r in originals) == 3705.404890441545
    assert min(r["point_distance_m"] for r in originals) == 1489.1438155619808
    assert min(r["point_distance_m"] for r in data["lots"]) == 1351.5905026929663
    result = history.screen(data, history.ORIGINAL | history.NEIGHBOURS)
    assert not result["excluded"]
    assert result["verdict"] == "former_resort_footprint_unmapped"
    assert result["warning"] == "beside former 越後アクシオム; land history unknown"


@pytest.mark.parametrize("index", sorted(history.ORIGINAL | history.NEIGHBOURS))
def test_inside_excludes_and_sorts_last(data, index):
    lot = sh.box(0, 0, 1, 1)
    assert history.verdict(lot, None) == "unmapped"
    assert history.verdict(lot, sh.box(1, 0, 2, 1)) == "outside"
    row = next(r for r in data["lots"] if r["index"] == index)
    row["verdict"] = history.verdict(lot, sh.box(0.99, 0, 2, 1))
    excluded = history.screen(data, history.ORIGINAL | {index})
    assert excluded["verdict"] == "not a lead: resort or club land"
    assert str(index) in excluded["reason"]
    other = history.screen(data, history.ORIGINAL - {index})
    ranked = sorted([(excluded, 1), (other, 2)], key=lambda r: (r[0]["excluded"], r[1]))
    assert ranked[-1][0] is excluded


@pytest.mark.parametrize("field", ["owner", "name", "address", "phone", "reply"])
def test_reject_personal_fields(data, field):
    for record in (data, data["lots"][0], data["sources"]["gsi"]):
        record[field] = "injected"
        with pytest.raises(ValueError):
            history.check(data)
        del record[field]
