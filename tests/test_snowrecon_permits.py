import hashlib
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_permits as permits
from snowrecon_permits import profile
from snowrecon_permit_rules import permit_level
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
    assert profile(lot, [box(0, 0, 10, 100)], [forest])["permit_profile"] == "standard"
    assert [layer_kind(f"a{i:02}.shp") for i in (8, 9, 10)] == ["kokuyu", "private_plan", "hoan"]


def test_permit_schema_rejects_extra_fields_and_untrusted_text():
    import json
    from snowrecon_permit_rules import check_permits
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


@pytest.mark.parametrize("pct,without_forest,with_forest", [
    (0, "light", "standard"),
    (0.006, "light", "standard"),
    (0.05, "light", "standard"),
    (0.051, "standard", "standard"),
    (5, "standard", "standard"),
    (5.001, "heavy", "heavy"),
])
def test_permit_boundaries(pct, without_forest, with_forest):
    assert permit_level(pct, 1) == without_forest
    assert permit_level(pct, 1.001) == with_forest


@pytest.mark.parametrize("nested", [True, False])
def test_truncated_fields_are_never_cached(monkeypatch, tmp_path, nested):
    flags = {"exceededTransferLimit": True}
    response = Mock()
    response.json.return_value = dict(features=[], **({"properties": flags} if nested else flags))
    monkeypatch.setitem(sys.modules, "requests", Mock(get=Mock(return_value=response)))
    monkeypatch.setattr(permits.japan, "CACHE", tmp_path)
    with pytest.raises(ValueError, match="Incomplete MAFF"):
        permits.farmland(box(0, 0, 1, 1), hashlib.sha256())
    assert not list(tmp_path.rglob("*.json"))


def test_unlabelled_zones_keep_geometry_and_ignore_blank_class(monkeypatch, tmp_path):
    lot = box(0, 0, 10, 10)
    monkeypatch.setattr(permits.japan, "CACHE", tmp_path)
    monkeypatch.setattr(permits, "HONSHU_CODES", ())
    monkeypatch.setattr(permits, "farmland", lambda *args: [])
    monkeypatch.setattr(permits, "projector", lambda g: lambda x, y: (x, y))
    for version in ("A12-15", "A13-15", "A09-18", "A29-19"):
        (tmp_path / f"{version}_01_GML.zip").touch()
    monkeypatch.setattr(permits, "features", lambda path, mask:
                        [(lot, ""), (lot, "商業地域")] if path.name.startswith("A29") else [])
    assert permits.build({"test": lot})["test"]["youto"] == "商業地域"
    assert profile(lot, [], [], zones=[(lot, "")])["youto"] is None
