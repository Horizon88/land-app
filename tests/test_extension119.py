"""Cached checks for the five-station audit. No online fallback."""

import sys, json
from collections import Counter
from unittest.mock import patch
import pytest

sys.path.insert(0, "scripts")
import snowrecon_extension119 as e
from check_snowrecon_story import safe
from snowrecon_publish_block115 import status


def load(k):
    return e.doc("extension119/" + k)


def test_population():
    p = load("population")
    assert len(p) == len({x["key"] for x in p}) == 1055
    assert len(load("layouts")) == len(set(r["id"] for r in p)) == 890
    assert set(sum(load("layouts").values(), [])) == {r["key"] for r in p}
    assert {r["state"] for r in p} == {"ID", "OR", "WA"}
    grant = [x for x in p if x["refs"][0]["pr"] == 748]
    assert len(grant) == 152 and sum(x["kept"] for x in grant) == 23
    assert sum(r["fit"]["n"] == 5 for r in grant) == 144
    wa = [r for r in p if r["state"] == "WA"]
    assert (
        len(wa) == 30 and sum(r["reason"] == "ownership_unverified" for r in wa) == 24
    )
    assert not any(r["kept"] for r in wa)
    assert [x["reason"] == "resort or club land" for x in p] == [False] * (
        len(p) - 4
    ) + [True] * 4
    with patch("socket.socket.connect", side_effect=AssertionError):
        for x in p:
            f = x["fit"]
            assert f == e.replay(f["lat"], f["lon"])
            assert e.floor_status(f) == "floor_near_miss"
            if x["kept"]:
                assert e.retain(f, x["p90"], x["native"]) and not x["hold"]
            if x["hold"]:
                assert x["reason"] == x["hold"]
    for x in load("missing"):
        assert x["reason"] == "missing_cache" and "corner" not in x
    assert (
        len(load("missing")) == 275
        and sum(bool(x["stations"]) for x in load("missing")) == 269
    )


def test_wy_control():
    for card in e.doc("wy109/summary")["cards"]:
        f = card["fit"]
        a = e.replay(f["lat"], f["lon"])
        assert a["n"] == 5 and 61.8 < a["stations"][5]["km"] < 62.03


def test_extensions():
    p = {x["key"]: x for x in load("population")}
    checks = load("extensions")
    assert Counter(x["status"] for x in checks) == {
        "centroid_only": 139,
        "floor_near_miss": 5,
    }
    assert min(a["fit"]["stations"][5]["km"] for a in checks) == pytest.approx(
        60.57048515125866
    )
    for x in checks:
        parent = p[x["parent"]]
        assert parent["kept"] and parent["state"] != "WA"
        assert (
            x["original"] == parent["lots"]
            and set(x["original"]) < set(x["lots"])
            and len(x["lots"]) <= 5
        )
        assert x["before"] == parent["fit"] and x["fit"]["n"] == 5
        assert x["retained_p90"] >= parent["p90"]
        assert x["terrain"]["status"] in ("estimate", "missing_cache")
        assert {r["lot"] for r in x["roles"]} == set(x["lots"]) - set(x["original"])
        if x["terrain"]["status"] == "estimate":
            assert all(r["same_block"] and r["edge_m"] > 0 for r in x["roles"])
            assert e.classify(x["fit"], x["roles"]) == x["status"]
        assert e.changed(x["before"], x["fit"])["distances"] == x["distances"]


def test_fit_alone_is_insufficient():
    f = dict(n=6, r2=0.4, floor_m=1600)
    a = dict(
        role="upper_lot", upper_gain_m=15, return_gain_m=0, same_block=True, edge_m=1
    )
    assert e.classify(f, [a]) == "floor_via_extension"
    for change in [dict(upper_gain_m=0), dict(edge_m=0), dict(same_block=False)]:
        assert e.classify(f, [dict(a, **change)]) == "centroid_only"
    assert e.classify(dict(f, n=5), [a]) == "floor_near_miss"
    assert status(True, -0.01, "discretion") == "start_below_floor"


def test_dossier_privacy():
    from check_snowrecon_privacy import check_dossiers

    check_dossiers()


def test_disk_and_links(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / e.MARK).touch()
    other = tmp_path / "other"
    other.mkdir()
    for path in [shared, other]:
        with pytest.raises(ValueError):
            e.remove(path, [shared])
    assert not load("disk")["requests"]
    for file in e.D.glob("*.json"):
        safe(e.read(file))
    targets = e.read(e.ROOT / "docs/dossiers/targets.json")["parcels"]
    deck = e.read(e.ROOT / "docs/dossiers/us-extension119.json")
    assert len(deck) == len(load("locations"))
    for r in deck:
        k = "D-us-extension119-" + r["id"]
        assert targets[k] == ["dossier-us-extension119", k]
