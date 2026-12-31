from pathlib import Path
from unittest.mock import patch
from collections import Counter
import sys
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt63 as a
    import snowrecon_rank_mt61 as earlier
    from check_snowrecon_story import safe


def load(name):
    return a.read(a.OUT / (name + ".json"))


def test_replay_scope_and_r0():
    rank = load("ranking")
    assert rank["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    rows = load("sites")
    assert list(rows) == [s["id"] for s in rank["sites"]]
    assert set(rows) == set(a.read(a.CARD))
    assert [r["rank"] for r in rows.values()] == [
        214,
        215,
        216,
        217,
        218,
        223,
        227,
        228,
        229,
        232,
        233,
        234,
        235,
        238,
        241,
        242,
        247,
        248,
        249,
        250,
        254,
        255,
        258,
    ]
    assert [v["fit"]["n"] for v in rows.values()] == [
        4,
        4,
        4,
        4,
        5,
        8,
        4,
        4,
        7,
        4,
        5,
        4,
        4,
        4,
        3,
        4,
        4,
        4,
        3,
        6,
        4,
        4,
        4,
    ]
    for uid, r in rows.items():
        f = r["fit"]
        assert f["n"] == len(f["stations"]) and len(r["getting_there_km"]) == 7
        if uid == "MT-U09":
            a.m.require_floor(f, 1907.3879356581638)
            assert r["lots"] == [a.U] and f["r2"] == 0.4661805576253947
        else:
            with pytest.raises(ValueError):
                a.m.require_floor(f)
            assert f["n"] < 6 or f["r2"] < 0.4
            assert f["floor_m"] is r["vertical_m"] is r["days"] is None
            assert r["prior"]["lots"] == r["lots"]
    assert (
        rows["BR-13166514101020000-13166514101030000"]["fit"]["r2"]
        == 0.0118773554034416
    )
    assert rows["NW-MT-56439518101010000"]["fit"]["r2"] == 0.3525256911659188


def test_edges_and_block():
    c = load("chain")
    ledger = c["ledger"]
    assert len(ledger) == 13

    def link(i, j):
        return c["links"][a.n.key([i, j])]

    corner = link(a.U, a.PAIR[1])
    assert (
        not corner["connected"]
        and corner["gap_m"] == corner["shared_m"] == corner["overlap_m2"] == 0
    )
    assert link(a.U, a.PAIR[0])["gap_m"] == 801.6199662638057
    for bridge in ["13187103101020000", "13187109101020000"]:
        assert (
            link(a.U, bridge)["shared_m"] > 1500
            and link(bridge, a.PAIR[1])["connected"]
        )
        assert (
            ledger[bridge]["block"]
            == ledger[a.U]["block"]
            == ledger[a.PAIR[1]]["block"]
            == "chain"
        )
    grid = c["grid"]
    assert grid["missing"] == 0
    assert c["identity"]["prior"] == a.m.pinned(55, "higher")["grid"]["sha256"]
    assert c["identity"]["prior"] == c["identity"]["replay"]
    assert c["survey"] == a.read(earlier.OUT / "closure.json")
    assert not c["survey"]["promote"]
    assert c["survey"]["status"] == "boundary_review (survey)"


def test_sets_gates_and_evidence():
    c = load("chain")
    graph = {i: set() for i in c["layers"]}
    for k, link in c["links"].items():
        i, j = k.split("+")
        if link["connected"]:
            graph[i].add(j)
            graph[j].add(i)
    expected = {a.n.key(group) for group in a.n.ob.groups(graph, [a.U])}
    rows = load("layouts")
    assert set(rows) == expected
    assert Counter(r["status"] for r in rows.values()) == {
        "measured": 58,
        "boundary_review": 51,
    }
    for k, r in rows.items():
        assert a.n.key(r["lots"]) == k and a.U in r["lots"] and len(r["lots"]) <= 5
        assert all(c["ledger"][i]["block"] == "chain" for i in r["lots"])
        assert all(set(c["layers"][i]) == {"pad", "sma", "state"} for i in r["lots"])
        assert r["held_lots"] == [
            i for i in r["lots"] if not a.m.permitted(c["layers"][i])
        ]
        if r["held_lots"]:
            assert r["status"] == "boundary_review" and "assessment" not in r
            continue
        assert r["fit"]["floor_m"] == 1907.3879356581638 and not r["missing"]
        assert not r["claim"] and not r["promote"]
        assert len(r["getting_there_km"]) == 7
        assert "avalanche_exposure" in r["exposure"]
        if r["assessment"] in ("pass", "steep terrain review"):
            assert r["routes"]["cat"]["clear"] and r["routes"]["return"]["clear"]
    assert a.n.key(a.PAIR + [a.U, "13187103101020000"]) in rows
    assert a.n.key(a.PAIR + [a.U, "13187109101020000"]) in rows


def test_rule10_and_meter():
    c = load("chain")
    screen = c["screen"]
    assert set(screen["lots"]) == set(c["layers"])
    assert screen["extracts"]["MT"]["selected"] == 218
    for i, r in screen["lots"].items():
        assert (
            r["irs_eo"] == "no_match (218 orgs compared)"
            and not r["openskimap"]["inside"]
        )
        assert c["cadastral"]["lots"][i] == dict(match="no_match", inside=False)
    assert c["affiliation"] == "unresolved"
    assert all(not v["improved"] and not v["high_value"] for v in c["flags"].values())
    for path in [*a.OUT.glob("*.json"), a.CARD]:
        safe(a.read(path))
    s = load("sources")
    assert 0 < s["bytes_reserved"] <= s["limit"] == 2**31
    assert min(s["df_free_bytes"]) >= 5 * 2**30


def test_no_cross_block_chain_or_incomplete_screen():
    c = load("chain")
    i = "13187103101020000"
    # Use the actual two parcels' contact and vary only the equality decision.
    with patch.object(a.b, "connection", return_value=dict(connected=True, links={})):
        geo = {a.U: None, i: None}
        assert i in a.graph(geo, c["ledger"])[0][a.U]
        for block in (None, "different"):
            assert i not in a.graph(geo, {**c["ledger"], i: dict(block=block)})[0][a.U]
    r = c["screen"]
    assert a.screened([a.U], r, c["cadastral"])
    r["lots"][a.U]["irs_eo"] = "not_checked"
    assert not a.screened([a.U], r, c["cadastral"])
    assert all(a.U in k.split("+") for k in c["prior_bounds"])
    assert (
        c["survey_grid"]["sha256"] == a.read(a.m.OUT / "layouts.json")["grid"]["sha256"]
    )


def test_exact_triple_and_survey_separation():
    c = load("chain")
    assert c["rank_contacts"] == {"MT-O19": [a.PAIR[0]], "MT-U09": [a.U]}
    rows = load("layouts")
    assert a.n.key(a.m.TRIPLE) not in rows
    key = a.n.key([a.U, "13187103101020000", a.PAIR[1]])
    r = rows[key]
    assert r["assessment"] == "fail"
    assert 150 - r["return_m"] == 4.7432861328125
    assert 150 - r["vertical_m"] == 66.84069444722627
    assert r["days"] == 3.10170969415174
    assert rows[a.U]["return_m"] == 90.374267578125
    assert rows[a.U]["vertical_m"] == 0
