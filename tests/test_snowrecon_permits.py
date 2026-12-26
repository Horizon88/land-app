import sys
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from snowrecon_permits import profile
from snowrecon_forest import layer_kind


def test_metric_permits():
    lot = box(0, 0, 200, 100)
    field = box(0, 0, 12, 100)
    forest = box(0, 0, 120, 100)
    heavy = profile(lot, [field, field], [forest], [lot], [(lot, "商業地域")])
    assert heavy == dict(permit_profile="heavy", nouyouchi_pct=6, farmland_ha=None,
                         forestplan_ha=1.2, rinchi_permit=True, toshi=True, youto="商業地域")
    assert profile(lot, [], [forest, forest])["permit_profile"] == "standard"
    for width in (80, 100):
        assert profile(lot, [], [box(0, 0, width, 100)])["permit_profile"] == "light"
    assert profile(lot, [box(0, 0, 10, 100)], [forest])["permit_profile"] == "light"
    assert [layer_kind(f"a{i:02}.shp") for i in (8, 9, 10)] == ["kokuyu", "private_plan", "hoan"]


def test_permit_schema_rejects_extra_fields_and_untrusted_text():
    import json
    import pytest
    from check_snowrecon_privacy import check_permits
    from snowrecon_inputs import ROOT, PERMITS

    for change in ({"extra": 1}, {"youto": "untrusted"}, {"nouyouchi_pct": 101},
                   {"forestplan_ha": -1}, {"rinchi_permit": False}):
        data = json.loads((ROOT / PERMITS).read_bytes())
        data["RB-002"].update(change)
        with pytest.raises(ValueError):
            check_permits(data)


def test_display_only_merge():
    from snowrecon_merge import merge_card

    original = dict(base_clear=False, deck_rank=2)
    row = dict(original, permit_profile=profile(box(0, 0, 50, 50), [], []))
    assert merge_card(original, row, set(original)) == row
