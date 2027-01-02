"""Reconcile the frozen Broadwater package and Montana's first post-520 batch."""

import hashlib
import sys
from collections import Counter
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_corners117 as c
    from check_snowrecon_story import safe

rows = c.read(c.D / "screen.json")
run = c.read(c.D / "run.json")
hits = c.read(c.D / "shortlist.json")
freeze = c.read(c.D / "freeze.json")


def test_freeze():
    assert freeze["status"] == "free_sources_exhausted"
    assert freeze["code"] == {
        "CSE_TYPE_NR": "232113",
        "BLM_PROD": "FOREST SERVICE NATIONAL FORESTS WITHDRAWAL",
    }
    assert freeze["patented_land"] == "unknown"
    assert "Withdrawn lands in Federal ownership" in freeze["definition"]
    old = c.read(c.y.D / "evidence.json")
    assert len(freeze["items"]) == 10
    assert all(
        v["status"] == "unresolved" and v["reopen_if"] for v in freeze["items"].values()
    )
    for k, v in old["services"].items():
        dates = freeze["items"][k]["attempts_utc"]
        assert len(set(dates)) == 3 and dates == [r["date"] for r in v["attempts"]]
    assert freeze["native"] == c.read(c.y.D / "run.json")["native"]
    assert freeze["control"] == dict(
        return_m=224.04833984375, road_m=340.79615208920313, days=16.549615801234065
    )


def test_batch():
    queue = c.inventory()
    assert run["pins"] == c.PINS and len(queue) - len(rows) == 5431
    assert [r["rank"] for r in rows] == list(range(521, 546))
    prior = c.prior_ids()
    for r, b in zip(rows, queue):
        assert all(r[k] == v for k, v in b.items())
        assert prior.keys().isdisjoint(r["flags"])
        assert r["flags"].keys() == r["links"].keys() == r["boundary"].keys()
        assert all(v["verified"] for v in r["flags"].values())
        graph = {
            i: {
                j
                for j, v in edges.items()
                if v["reason"] == "same group" and j in r["flags"]
            }
            for i, edges in r["links"].items()
        }
        groups = c.a.gate.same_owner(
            graph, dict.fromkeys(graph, r["id"]), [r["corner"]]
        )
        assert [v["lots"] for v in r["layouts"]] == [
            list(g) for g in groups if len(g) <= 3
        ]
        for v in r["layouts"]:
            assert "return_m" not in v and "measurement" not in v
            assert all(s["ghcn"].startswith("USS") for s in v["fit"]["stations"])
            assert c.a.gate.floor_status(v["fit"]) == v["fit"]["status"]
            drop = v["screen"]["maximum_m"]
            assert v["r_median"] == drop * 0.7617123451188657
            assert v["r_p90"] == drop * 0.9306833983331612
            if v["fit"]["status"] == "qualified":
                assert v["r_p90"] < 150
    assert Counter(v["reason"] for r in rows for v in r["layouts"]) == {
        "floor_near_miss": 23,
        "no_R0_floor": 3,
        "below proxy threshold": 14,
    }
    flags = [v for r in rows for v in r["flags"].values()]
    assert (
        len(flags) == 34
        and sum(f["built"] for f in flags) == 17
        and sum(f["high_value"] for f in flags) == 4
    )
    assert sum(len(v) for r in rows for v in r["links"].values()) == 196
    assert (
        rows[0]["boundary"][rows[0]["corner"]]["pad"]["width_m"] > 5
        and rows[0]["layouts"][0]["screen"]["starts"] == 21
    )


def test_no_native_inference():
    assert [(h["rank"], h["lots"]) for h in hits] == [
        (r["rank"], v["lots"])
        for r in rows
        for v in r["layouts"]
        if v["screen"].get("best")
    ]
    assert [v["rank"] for v in hits] == [538, 540]
    assert all(not h["measured"] and h["status"] == "floor_near_miss" for h in hits)
    assert not hits[0]["urls"] and len(hits[1]["urls"]) == 2
    assert hits[1]["grid"]["missing"] == 60706 and all(
        i["valid"] == 0 for i in hits[1]["identity"]
    )
    for h in hits:
        v = next(v for v in rows[h["rank"] - 521]["layouts"] if v["lots"] == h["lots"])
        assert v["fit"]["n"] == 5 and v["fit"]["floor_m"] is None
        assert v["screen"]["best"]["upper_m"] >= 50 and v["r_p90"] >= 150


def test_controls():
    assert run["calibration"] == c.read(c.Path("data/s2p90/control.json"))
    assert run["calibration"]["hashes"] == 70
    prev = c.read(c.y.D / "run.json")
    assert (
        hashlib.sha256((c.US / "sweetgrass/sweetgrass.json").read_bytes()).hexdigest()
        == prev["sweetgrass_sha256"]
    )
    ref = prev["references"]
    weber = c.read(c.Path("data/ut115/cards.json"))[0]["stop"]
    pair = c.read(c.US / "report-ready/o19/comparison.json")["1"]["native"]
    mt = c.read(c.x.D / "run.json")["controls"]["MT96"]["best"]
    for name, v in [("Weber", weber), ("O19", pair), ("MT96", mt)]:
        assert [v.get("return_m", v.get("drop_m")), v["road_m"]] == ref[name]
    assert len(run["requests"]) == len(run["responses"]) == 237
    assert min(v["free"] for v in run["requests"]) >= 6 * 2**30
    assert (
        run["bytes"] == sum(v["bytes"] for v in run["responses"]) == 207540020 < 2**29
    )
    for p in c.D.glob("*.json"):
        safe(c.read(p))
