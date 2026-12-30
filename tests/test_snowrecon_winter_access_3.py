from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_winter_access_3 as n


def test_scope_and_display_only():
    bundle = n.read(n.OUT)
    rows = bundle["rows"]
    assert Counter(r["state"] for r in rows) == dict(MT=12, ID=9, WA=4, WY=6, AK=5)
    table = n.read(n.ROOT / "data/snowrecon_us_r2_decision_table.json")["rows"]
    groups = [(s, g) for s in ("MT", "ID", "WA") for g in table[s]["sites_by_lot_count"]]
    assert [(r["state"], r["parcels"]) for r in rows[:25]] == sorted(
        groups, key=lambda v: 0 if v[0] == "MT" else len(v[1])
    )[:25]
    assert [r["parcels"] for r in rows[25:31]] == [
        s["example"]["ids"] for s in n.read(n.WY)["site_examples"]
    ]
    assert [r["snowrecon_id"] for r in rows[31:]] == [
        r["site_id"]
        for r in n.read(n.AK)["rows"]
        if r["terrain_ready"] and r["site_id"] == r["snowrecon_id"]
    ]
    assert 0 < bundle["scratch_bytes"] <= 200000000
    assert min(bundle["free_before"], bundle["free_after"]) > 4 * 2**30
    assert n.projection(rows) == n.read(n.DISPLAY)
    for path in [n.OUT, n.DISPLAY]:

        def check(d):
            assert not set(d) & {
                "tier",
                "gates",
                "gate",
                "composite",
                "passed",
                "score",
                "owner",
                "address",
                "mailing",
            }
            return d

        json.loads(path.read_bytes(), object_hook=check)


def covered():
    r = deepcopy(n.read(n.OUT)["rows"][0])
    v = r["paths"][0]
    end = v["segments"][-1]
    assert end["source"] == "MDT"
    v.update(
        segments=[end],
        length_m=end["length_m"],
        local_m=0,
        boundary_gap_m=0,
        unverified_m=0,
        connector=[end["line"][0]] * 2,
        road_start=end["line"][0],
    )
    for item in (r, v):
        item.update(access_winter_status="plowed", nearest_published_plowed_m=0)
    n.validate(r)
    return r


@pytest.mark.parametrize(
    "key,value",
    [
        ("role", "context"),
        ("hits", 0),
        ("query", {}),
        ("url", ""),
        ("status", "unavailable"),
        ("geometry_sha256", ""),
    ],
)
def test_plowed_requires_citation(key, value):
    r = covered()
    r["sources"][0][key] = value
    with pytest.raises((ValueError, KeyError)):
        n.validate(r)


def test_no_uncovered_segment_or_gap():
    for mutation in ("gap", "segment", "first"):
        r = covered()
        v = r["paths"][0]
        if mutation == "gap":
            v.update(boundary_gap_m=1, unverified_m=1)
        elif mutation == "segment":
            v["segments"][0]["source"] = None
        else:
            v["segments"].insert(
                0, dict(v["segments"][0], source=None, line=v["segments"][0]["line"][::-1])
            )
            v["connector"][1] = v["segments"][0]["line"][0]
            v["unverified_m"] = v["length_m"]
            v["length_m"] *= 2
        with pytest.raises(ValueError):
            n.validate(r)


def test_nearest_of_multiple_services_and_unknowns():
    rows = n.read(n.OUT)["rows"]
    assert all(r["nearest_published_plowed_m"] is None for r in rows if r["state"] in ("ID", "WY"))
    chelan = next(r for r in rows if "Chelan" in r["counties"])
    assert chelan["paths"][chelan["selected"]]["target_source"] == "Chelan County"
    chelan["selected"] = 0
    with pytest.raises(ValueError):
        n.validate(chelan)
