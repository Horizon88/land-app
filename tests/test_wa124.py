"""WA specific evidence closure. No service calls."""

import sys
from datetime import datetime
from unittest.mock import patch
from collections import Counter
import pytest

sys.path.insert(0, "scripts")
import snowrecon_wa124 as m
from snowrecon_wa124 import D, ROOT, UID, load, read
from check_snowrecon_privacy import check_dossiers
from check_snowrecon_story import safe


def test_prior_and_pierce():
    assert not read(m.US / "eor123/review.json")["verified_leads"]
    p = load("pierce")
    assert p["result"] == "pending_lidar" and p["source"] == load("coverage")
    assert p["source"]["valid"] == 0 and p["source"]["required"] == 9982855
    assert (
        p["source"]["fit"]["floor_m"]
        == p["county_fit"]["floor_m"]
        == 1124.7875011856815
    )
    assert p["dnr"]["prior"] == 403 and not p["dnr"]["retried"] and not p["dnr"]["used"]
    assert (
        len(p["lots"]) == 5
        and len(p["variants"]) == 25
        and all(x["neighbors"] for x in p["lots"])
    )
    assert p["ownership"] == "ownership_unverified"
    if load("peak").get("broader_query") == "cirrussearch-too-busy-error":
        assert load("peak")["photo"] == "unknown"


def test_inventory():
    inventory = load("inventory")
    assert len(inventory) == 3788
    assert {r["corner"] for r in inventory if r["reason"] == "eligible"} == {
        r["corner"] for r in load("blocks")
    }
    assert sum(x["reason"] == "contact_only" for x in inventory) == 429
    assert len(load("excluded")["blues"]) == 24
    layouts = {r["id"]: r for r in load("layouts")}
    assert len(layouts) == 669
    assert len(load("blocks")) == 272
    for block in load("blocks"):
        assert block["county"] != "King" and block["layouts"]
        for k in block["layouts"]:
            r = layouts[k]
            assert 1 <= len(r["lots"]) <= 3 and r["corner"] == block["corner"]
            if len(r["lots"]) > 1:
                seen = {r["corner"]}
                for _ in r["lots"]:
                    for key, e in block["edges"].items():
                        pair = set(key.split("+"))
                        if (
                            pair <= set(r["lots"])
                            and e["edge_m"] > 0
                            and e["same"]
                            and pair & seen
                        ):
                            seen |= pair
                assert seen == set(r["lots"])
            if r.get("fit", {}).get("n") == 5:
                assert r["status"] == "floor_near_miss" and r["fit"]["sixth_km"] > 60
            if "estimate" in r:
                assert r["estimate"]["status"] == "estimate"
    assert all("stops" not in r for r in layouts.values())


def test_native():
    native = load("native")
    assert len(native) == 12 and set(native) == set(load("neighbors")) == {
        v["id"] for v in load("selected")
    }
    assert len({r["corner"] for r in native.values()}) == 12
    for k, r in native.items():
        assert r["fit"]["status"] == "qualified"
        assert load("neighbors")[k]["verified"]
        if "stops" in r:
            assert (
                r["valid"] == r["cells"] > 0
                and r["transform"][0] == 1
                and len(r["sha256"]) == 64
            )
            assert all(v["res"] == [1, 1] for v in r["products"] if v.get("valid"))
            if r["stops"]["longest"]:
                assert (
                    r["stops"]["longest"]["margin_m"]
                    == r["stops"]["longest"]["start_m"] - r["fit"]["floor_m"]
                )
        else:
            assert r["result"] in (
                "no_valid_product",
                "incomplete native coverage",
                "road cache missing",
            )
    assert set(load("guard")) == set(load("ranking"))
    assert not load("summary")["leads"]


def test_guards():
    f = dict(status="qualified", floor_m=1000, n=6)
    s = dict(start_m=1000, road_m=1000, drop_m=145)
    assert m.may_review(f, True, s)
    assert not m.may_review(f, False, s)
    assert not m.may_review(dict(f, n=5), True, s)
    assert not m.may_review(f, True, dict(s, start_m=999.99))
    assert not m.may_review(f, True, dict(s, road_m=1000.01))
    assert [m.delay("10", k) for k in range(3)] == [120, 240, 480]
    assert m.delay("300", 1) == 600


def test_throttle(tmp_path):
    class Reply:
        status_code = 429
        headers = {"Retry-After": "125"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def raise_for_status(self):
            raise m.requests.HTTPError

    with patch.object(m, "D", tmp_path), patch.object(
        m.requests, "get", return_value=Reply()
    ) as get, patch.object(m.time, "sleep") as wait:
        m.out("disk", dict(requests=[]))
        with pytest.raises(m.requests.HTTPError):
            m.fetch("https://example.invalid/a", "tile1")
        assert [c.args[0] for c in wait.call_args_list] == [125, 250]
        with pytest.raises(RuntimeError):
            m.fetch("https://example.invalid/b", "tile2")
        with pytest.raises(RuntimeError):
            m.fetch("https://example.invalid/c", "tile3")
        assert get.call_count == 4


def test_release():
    check_dossiers()
    for p in D.glob("*.json"):
        safe(read(p))
    log = load("disk")
    assert sum(x["bytes"] for x in log["requests"]) == log["total_bytes"] <= 2**30
    assert all(
        r["free"] >= 6 * 2**30 and r["attempt"] <= 3 and "retry_after" in r
        for r in log["requests"]
    )
    assert log["after_cleanup"]["free"] >= 5 * 2**30
    last = ""
    for v in log["tiles"]:
        assert last < v["before"]["utc"] <= v["deleted"]["utc"]
        if "error" not in v:
            assert (
                v["before"]["utc"]
                <= v["fetched"]["utc"]
                <= v["used"]["utc"]
                <= v["deleted"]["utc"]
            )
        last = v["deleted"]["utc"]
    deck = read(ROOT / "docs/dossiers/us-wa124.json")
    targets = read(ROOT / "docs/dossiers/targets.json")["parcels"]
    assert len(deck) == len(load("locations")) == len(load("travel")) == 670
    assert all(len(v) == 7 for v in load("travel").values())
    for r in deck:
        k = "D-us-wa124-" + r["id"]
        assert targets[k] == ["dossier-us-wa124", k]
