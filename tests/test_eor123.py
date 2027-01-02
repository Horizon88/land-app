"""Offline checks of Baker substitutions and all eastern Oregon holds."""

import sys

sys.path.insert(0, "scripts")
from snowrecon_eor123 import D, ROOT, read, load123 as load, ends, cal, PRE
from check_snowrecon_privacy import check_dossiers
from check_snowrecon_story import safe


def test_baker():
    a = load("attribution")
    assert len(a) == 3 and set(read(PRE / "alternatives.json")) < set(a)
    assert [r["days"] for r in load("measured")] == [
        3.026256740609783,
        3.165512101288796,
        3.250834770154872,
    ]
    for k, v in a.items():
        r = load(k)
        assert r["valid"] == r["cells"] > 0 and len(r["sha256"]) == 64
        assert (
            r["fit"]["floor_m"]
            == v["governing"]["floor_m"]
            == v["route_fit"]["floor_m"]
            == 1745.8342904246324
        )
        assert r["endpoint"]["start_m"] >= r["fit"]["floor_m"]
        assert (
            r["terrain"]["road_m"] <= 1000
            and r["terrain"]["return_m"] == 186.7119140625
        )
        assert r["route"]["exposure"]["area_m2"] == 1820 and all(
            r["route"]["clear"].values()
        )
        assert r["components"][0]["endpoints"] == 868
        assert {j for j, m in v["track_m"].items() if m > 0} == {"B02035"}
        for j, x in v["roles"].items():
            assert (x["role"] == "centroid_only") == (
                j == "B02067" and k.endswith("B02050")
            )
            assert (x["role"] == "capacity") == (x["held_vertical_days"] < 3)
        d = load("overlay")[k]
        assert (
            d["pad_easement_m2"] == d["NCED"]["area_m2"] == d["permits"]["area_m2"] == 0
        )
    assert (
        load("operating")["entity_match"] is False
        and load("operating")["mail_match"] is False
    )
    assert load("review")["verified_leads"] == 0


def test_crossings():
    rows = load("ends41061") + load("ends41063")
    assert sorted(r["order"] for r in rows) == list(range(41, 91))
    assert {r["id"] for r in rows} == {r["id"] for r, l in ends()}
    assert sum(bool(r["layouts"]) for r in rows) == 43
    sets = {**load("sets41061"), **load("sets41063")}
    assert set(sets) == {k for r in rows for k in r["layouts"]}
    assert len(sets) == 67 and not load("shortlist")["eligible"]
    for r in rows:
        assert (
            r["uncovered_m"] == 0
            and r["crossings"]
            and r["r_median"] == r["drop_m"] * cal["median"]
        )
        for k in r["layouts"]:
            v = sets[k]
            a = v["ends"][str(r["order"])]
            assert len(v["lots"]) <= 3 and set(a["route"]) == set(v["lots"]) & {
                j for j, m in r["eligible_m"].items() if m > 0
            }
            assert not set(a["centroid_only"]) & set(a["route"])
            for f in (v["fit"], a["governing_fit"]):
                assert f["floor_m"] is None
                if f["n"] == 5:
                    assert f["status"] == "floor_near_miss" and f["sixth_km"] > 60
                else:
                    assert f["r2"] < 0.38 and f["status"] == "no_R0_floor"
    assert load("graph41063")["W07886"]["run_or_lift_within_30m"]


def test_umatilla():
    rows = load("umatilla")
    assert len(rows) == 236 and all(r["matches"] for r in rows)
    assert all(r["status"] == "ownership_unverified" for r in rows[:-4])
    assert all(r["status"] == "resort or club land" for r in rows[-4:])
    assert len({tuple(r["mail_group"]) for r in rows if r["mail_present"]}) == 115
    assert all(r["id"] in load("excluded")["unverified_or_resort"] for r in rows)


def test_release():
    check_dossiers()
    for p in D.glob("*.json"):
        safe(read(p))
    log = load("disk")
    assert sum(x["bytes"] for x in log["requests"]) == log["total_bytes"] <= 2**30
    assert (
        min(x["free"] for x in log["requests"]) >= 6 * 2**30
        and log["after_cleanup"]["free"] >= 5 * 2**30
    )
    assert len(log["tiles"]) == 3
    last = ""
    for tile in log["tiles"]:
        times = [tile[k]["utc"] for k in ("before", "fetched", "used", "deleted")]
        assert last < times[0] and times == sorted(times) and tile["cells"] > 0
        last = times[-1]
    deck = read(ROOT / "docs/dossiers/us-eor123.json")
    targets = read(ROOT / "docs/dossiers/targets.json")["parcels"]
    assert len(deck) == len(load("locations")) == len(load("travel")) == 356
    assert all(len(x) == 7 for x in load("travel").values())
    for r in deck:
        key = "D-us-eor123-" + r["id"]
        assert targets[key] == ["dossier-us-eor123", key]
