"""Run 86 stays separate from the verified and preview lanes."""

import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import snowrecon_decision_deck as deck
    import snowrecon_inputs as inputs


@pytest.fixture(autouse=True)
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))


def test_transitive_and_verified_alternatives():
    cards = inputs.cached_payload(inputs.DECISIONS)["cards"]

    def assembly(*positions):
        lots = [cards[i]["map"]["parcels"][0] for i in positions]
        return dict(
            municipality=cards[1]["municipality"],
            parcels=lots,
            parcel_geometries=[lot["geometry"] for lot in lots],
        )

    rows = dict(a=assembly(1), b=assembly(1, 2), c=assembly(2), d=assembly(3))
    labels, shares, _ = deck.groups(rows)
    assert labels == dict(a="a", b="a", c="a", d="d")
    assert shares["a"] == ["b"] and shares["b"] == ["a", "c"]
    alternatives = [dict(id=p, needs=["graded"]) for p in "bcd"]
    assert deck.scenarios(alternatives, ["a"], labels)[1]["groups"] == ["d"]
    rows["a"]["parcels"] = rows["d"]["parcels"]
    labels, shares, pairs = deck.groups(rows)
    assert pairs[0]["lots"] == 0 and pairs[0]["m2"] > 0
    assert labels["a"] == labels["b"] and "b" not in shares["a"]


def test_rebuild_isolated_and_audited():
    live = [inputs.POLICY, inputs.PREVIEW_CSV, inputs.BATCH, "data/snowrecon_handoff_batch.csv"]
    before = [(inputs.ROOT / p).read_bytes() for p in live]
    deck.generate(check=True)
    assert before == [(inputs.ROOT / p).read_bytes() for p in live]
    report = inputs.cached_payload(inputs.DECISIONS)
    cards = report["cards"]
    assert [s["total"] for s in report["scenarios"]] == [5, 8, 5, 12, 5, 9, 5, 13]
    assert len(report["pairs"]) == 78 and all(not p["m2"] and not p["lots"] for p in report["pairs"])
    verified = {r["id"] for r in csv.DictReader(before[-1].decode().splitlines())}
    rows = list(csv.DictReader(deck.PACKET.read_text().splitlines()))
    extra = [c for c in inputs.cached_payload(inputs.CURRENT_CARDS)["cards"] if c["lane"] == "conditional"]
    assert len(rows) == 46 + sum(len(c["map"]["parcels"]) for c in extra) and len(verified) == 5
    assert {r["id"] for r in rows} == {c["id"] for c in cards + extra}
    assert all(
        r["id"] not in verified
        and r["map_link"]
        == f"https://raw.githack.com/Horizon88/land-app/main/docs/index.html?plot={r['id']}#snowrecon-decisions"
        and r["audit"] in inputs.PASSING
        and r["lane"] == r["check"] == "conditional"
        for r in rows
    )
    flags = {p for p, _, _ in deck.flag_rows()}
    assert len(flags) == 4 and not flags.intersection(inputs.cached_payload(inputs.BATCH)["plots"])
    assert sum(r["id"] in flags for r in rows) == 32
    for pid in verified:
        r = inputs.cached_payload(inputs.BATCH)["plots"][pid]
        assert inputs.ready(r, inputs.policy())
        assert not inputs.ready(dict(r, lane="conditional"), inputs.policy())


def test_capacity_and_views():
    cards = inputs.cached_payload(inputs.DECISIONS)["cards"]
    for c in cards:
        days = c["capacity_days"]
        assert c["lasts_to_refill"] is (None if days is None else days >= c["storm_days"])
        assert all(set(p) == {"所在", "地番", "area_m2", "geometry"} for p in c["map"]["parcels"])
    assert {c["id"] for c in cards if c["lasts_to_refill"] is None} == {"HB-026", "HB-029"}
    assert [c["id"] for c in cards if c["view_targets"]] == ["HB-029"]


def test_only_recorded_lifts():
    nodes = json.loads((inputs.ROOT / inputs.DECISION_PROOF).read_bytes())["lifts"]
    areas = dict(deck.lift_areas())
    for card in inputs.cached_payload(inputs.DECISIONS)["cards"]:
        point = sh.geometry.shape(card["map"]["base"]).centroid
        assert card["km"] == deck.proximity((point.x, point.y), nodes, areas)
    for field in ("way", "point"):
        wrong = dict(nodes, furano={**nodes["furano"], field: nodes["niseko"][field]})
        with pytest.raises(ValueError, match="wrong lift"):
            deck.proximity((point.x, point.y), wrong, areas)
