"""Offline evidence tests. Never request live records in tests."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_or3_pair as a


def results():
    return a.read(a.OUT / "results.json")


def test_primary_block_and_edges():
    data = results()
    assert data["same_owner"] is True and data["owner_class"] == "entity"
    rows = data["lots"]
    assert sorted(rows) == a.roster() and len(rows) == 16
    assert sum(v["same_owner"] is True for v in rows.values()) == 11
    assert {v["block_id"] for v in rows.values() if v["same_owner"]} == {data["block_id"]}
    for k, v in rows.items():
        assert v["reason"] and v["area_m2"] > 0 and v["shared_m"]
        assert all(d > 0 for d in v["shared_m"].values())
        if v.get("corner"):
            assert 0 <= v["corner"]["gap_m"] <= 5
        if v.get("strip"):
            assert v["strip"]["max_depth_m"] <= 5
    assert sum(v["gap_m"] == 0 and v["shared_m"] == 0 for v in data["other_contacts"].values()) == 3


def test_scope_and_preservation():
    d = results()
    assert {a.joined(g) for g in a.combinations(d["lots"])} == set(d["layouts"])
    for k, v in a.SOURCE["layouts"].items():
        assert d["layouts"][k]["terrain"] == v
    for k, r in d["layouts"].items():
        if r["edge_high_m"] == d["highest_m"] and k.count("+") <= 2 and r["road_m"] <= 1000:
            assert r["terrain"]["status"] == "measured"
        if "terrain" in r and r["terrain"].get("assessment") == "pass":
            assert r["terrain"]["both_clear"] and all(x["pass"] for x in r["terrain"]["gates"].values())
    assert d["best"] == a.PAIR
    assert d["lots"][a.Q]["corner"]["elevation_m"] == d["highest_m"]
    assert sum("terrain" in v for v in d["layouts"].values()) == 26
    assert d["layouts"][a.PAIR]["terrain"]["days"] == 9.229808698154741
    assert d["layouts"][a.Q]["terrain"]["gates"]["capacity"]["margin"] == -0.0686039786242305
    assert not any("or3_pair" in v["source"] for v in a.read(a.n.CLAIMS).values())
    assert all(
        r["tier"] == "pass" for r in a.prev.candidates() if r["snowrecon_id"].startswith("WEC-41017-")
    )


def test_route_penalty_preserves_pair():
    records = {
        a.PAIR: a.SOURCE["layouts"][a.PAIR],
        "extension": dict(assessment="steep terrain review", both_clear=True),
    }
    assert a.rank(records, {a.PAIR: dict(edge_high_m=10), "extension": dict(edge_high_m=11)}) == a.PAIR
    sweet = a.read(a.PUBLIC / "sweetgrass/close.json")["layouts"]["base-north-west"]
    assert set(sweet["lots"]) == {"40111708101010000", "40111705101010000", "40111707101010000"}


def test_ground_class_and_control():
    ref = dict(vert_above_floor_m=200, return_m=170, steep_max_run_m=90)

    def usable(classes=(2,), n=99, project=True, **changes):
        return a.usable_lpc(classes, n, 100, ref, dict(ref, **changes), project)

    assert usable(return_m=170.5)
    assert not usable(n=98) and not usable(classes=(2, 5)) and not usable(project=False)
    assert not usable(vert_above_floor_m=200.5000001) and not usable(return_m=170.5000001)
    assert not usable(steep_max_run_m=101)
    assert not a.usable_lpc([2], 100, 100, None, None, True)
    assert all(
        r["status"] == "pending_lidar" and "PDAL unavailable" in r["reason"]
        for r in results()["washington"].values()
    )


def test_privacy_and_meter():
    from check_snowrecon_story import safe

    d = results()
    src = a.read(a.OUT / "sources.json")
    assert 0 < src["bytes"] <= 2**31 and min(src["free_bytes"].values()) >= 5 * 2**30
    assert all("dial.deschutes" not in x["url"] for x in src["requests"].values())
    assert a.e.accepted(src["controls"])
    assert not any("name" in k.lower() for row in d["lots"].values() for k in row)
    safe(src)

    def inspect(value):
        if isinstance(value, dict):
            if "owner_class" in value:
                assert value["owner_class"] in {"public", "entity"}
            return {k: inspect(v) for k, v in value.items() if k != "owner_class"}
        if isinstance(value, list):
            return [inspect(v) for v in value]
        return value

    safe(inspect(d))
    cards = a.read(a.PUBLIC / "lidar-ept.json")
    for uid in a.read(a.o.OUT / "results.json")["oregon"]["cards"]:
        safe(cards[uid])
        assert not any("Common ownership unknown" in v for v in cards[uid])
    prev = a.read(a.prev.OUT / "sources.json")["requests"]
    assert all(
        src["requests"][k]["sha256"] == v["sha256"] for k, v in prev.items() if k.startswith("dog")
    )


def test_missing_record_does_not_match(monkeypatch):
    # A blank result must never join unrelated missing records.
    monkeypatch.setattr(a, "dial", lambda key: None)
    empty = a.compare([a.P, a.Q])
    assert all(
        row == {"owner_class": "unverified", "same_owner": "unverified"} for row in empty.values()
    )


def test_matching_uses_full_record_without_retaining_it(monkeypatch):
    from unittest.mock import Mock

    value = object()
    monkeypatch.setattr(a, "dial", Mock(side_effect=lambda _: value))
    monkeypatch.setattr(a, "category", lambda _: "entity")
    assert a.compare([a.P, a.Q])[a.Q] == {"owner_class": "entity", "same_owner": True}
    monkeypatch.setattr(a, "dial", lambda _: object())
    assert a.compare([a.P, a.Q])[a.Q]["same_owner"] is False
