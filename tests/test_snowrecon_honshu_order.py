import json
import sys
from collections import Counter
from pathlib import Path

import pytest
from shapely.geometry import Point, box, mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_order as deck
from snowrecon_inputs import HONSHU_ORDER, ROOT, cached_payload


def test_winter_sports_status():
    assert deck.operating({"landuse": "winter_sports"})
    assert not deck.operating({"disused:landuse": "winter_sports"})
    assert not deck.operating({"landuse": "winter_sports", "abandoned": "yes"})
    assert not deck.operating({"landuse": "winter_sports", "status": "disused"})


def test_marker_and_footprint_independently():
    # Unit square in a synthetic plane, unrelated to the inventory.
    area = {"geometry": mapping(box(0, 0, 1, 1)), "properties": {"landuse": "winter_sports"}}
    index = deck.area_index([area])
    outside = Point(2, 2)
    partial = box(0, 0, 2, 2)
    assert deck.containing(index, outside, partial) is None
    assert deck.containing(index, outside, box(0, 0, 1, 1))["contains"] == "footprint"
    hit = deck.containing(index, Point(0.5, 0.5), partial)
    assert hit["status"] == "mapped (OSM), operation unverified"
    area["properties"] = {"disused:landuse": "winter_sports"}
    assert not deck.containing(deck.area_index([area]), Point(0.5, 0.5), partial)


def test_pass_near_review_and_blocked():
    f = dict(kokuyu_pct=0, hoan_pct=0, base_clear="unverified")
    assert deck.classify("pass", dict(f, base_clear=True), None) == (0, [])
    for tier in ("discretion", "boundary_review"):
        assert deck.classify(tier, None, None) == (1, [])
    assert deck.classify(None, f, None) == (2, [])
    assert deck.classify(None, dict(f, hoan_pct=0.01), None)[0] == 3


def test_all_cards_and_separate_lift_status():
    report = cached_payload(HONSHU_ORDER)
    assert report["source"]["sha256"] == deck.PIN
    cards = report["cards"]
    inventory = [
        r for r in json.loads((ROOT / deck.DECKS).read_bytes())["cards"] if r["deck"] == "honshu"
    ]
    ids = [r["snowrecon_id"] for r in sorted(inventory, key=lambda r: r["deck_rank"])]
    assert Counter(r["class"] for r in cards.values()) == {0: 1, 2: 2, 3: 34}
    ordered = ["HON-EDGE-01"] + sorted(ids, key=lambda k: (k == "HON-010", cards[k]["class"]))
    assert [cards[k]["order"] for k in ordered] == list(range(1, 38))
    assert ordered[1:3] == ["HON-003", "HON-033"] and ordered[-1]=="HON-010"
    forest = json.loads((ROOT / deck.inputs.FOREST).read_bytes())
    for k, r in cards.items():
        assert r["unscored_reason"]
        assert bool(r["fails"]) == (r["class"] == 3)
        if k in forest:
            assert [f["value"] for f in r["fails"] if f["gate"] != "ski area"] == [
                forest[k][key] for key in ("kokuyu_pct", "hoan_pct") if forest[k][key] > 0
            ]
    card = cards["HON-010"]
    assert card["lift_status"] == "disused"
    assert card["operating_resort"]["status"] == "operating"
    assert card["operating_resort"]["osm_id"] == "way/1201230619"
    assert [x["value"] for x in card["fails"]] == [42, 55, "operating"]


def test_pin_mismatch(tmp_path):
    path = tmp_path / "areas"
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="snapshot changed"):
        deck.extract(path, True)


@pytest.mark.skipif(not deck.CACHE.exists(), reason="pinned source absent")
def test_offline_rebuild():
    result = deck.build(deck.extract(deck.CACHE, True))
    assert deck.encode(result).encode() == (ROOT / HONSHU_ORDER).read_bytes()
