from collections import Counter
from pathlib import Path
from unittest.mock import patch
import sys
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt68 as a
    from check_snowrecon_story import safe


def load(k):
    return a.read(a.OUT / (str(k) + ".json"))


def test_scope_and_exact_citations():
    r = load("ranking")
    assert r["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    rows = load("sites")
    assert list(rows) == [s["id"] for s in r["sites"]] == list(a.read(a.CARD))
    assert tuple(v["rank"] for v in rows.values()) == a.RANKS
    assert [v["fit"]["n"] for v in rows.values()] == [
        4,
        4,
        4,
        4,
        3,
        5,
        4,
        4,
        4,
        4,
        4,
        5,
        24,
        3,
        4,
        12,
        16,
        4,
        4,
    ]
    decks = {}
    for uid, v in rows.items():
        f = v["fit"]
        assert len(f["stations"]) == f["n"] and f["r2"] is not None
        assert v["vertical_m"] is v["days"] is f["floor_m"] is None
        with pytest.raises(ValueError):
            a.m.require_floor(f)
        assert not v["claim"] and not v["promote"]
        assert len(v["getting_there_km"]) == 7
        prior = v["prior"]
        assert v["lots"] == prior["lots"]
        src = prior["source"]
        if src not in decks:
            decks[src] = {r["snowrecon_id"]: r for r in a.read(a.e.ROOT / src)["rows"]}
        assert decks[src][uid]["return_15_25_m"] == prior["return_m"]
        if v["rank"] in a.FIRST:
            assert v["dnrc_fit"]["stations"] == f["stations"]
            assert v["lots"] == load(v["rank"])["roots"]
    assert rows["UT-WASATCH-00-0007-8613"]["fit"]["r2"] == 0.39002026540032825


@pytest.mark.parametrize(
    "k,total,counts",
    [
        (504, 47, {"no_R0_floor": 47}),
        (
            508,
            113,
            {"no_R0_floor": 99, "boundary_review": 4, "disconnected_after_clip": 10},
        ),
    ],
)
def test_block_edges_and_refits(k, total, counts):
    d = load(k)
    assert len(d["ledger"]) + len(d["unkeyed"]) == 19
    graph = {i: set() for i in d["lots"]}
    for key, l in d["links"].items():
        i, j = key.split("+")
        if l["connected"] and l["same_block"]:
            assert l["shared_m"] or l["overlap_m2"]
            assert d["ledger"][i]["block"] == d["ledger"][j]["block"]
            graph[i].add(j)
            graph[j].add(i)
    assert set(d["layouts"]) == {a.n.key(g) for g in a.n.ob.groups(graph, d["roots"])}
    assert Counter(v["status"] for v in d["layouts"].values()) == counts
    assert (
        len({(r["fit"]["lat"], r["fit"]["lon"]) for r in d["layouts"].values()})
        == total
    )
    for key, r in d["layouts"].items():
        assert key == a.n.key(r["lots"]) and 1 <= len(r["lots"]) <= 5
        assert r["held"] == [
            i for i in r["lots"] if not a.m.permitted(d["lots"][i]["sources"])
        ]
        assert len({d["ledger"][i]["block"] for i in r["lots"]}) == 1
        assert r["fit"]["floor_m"] is None and not r["claim"] and not r["promote"]
        assert len(r["getting_there_km"]) == 7
        if not r["connected"]:
            assert r["part_gaps_m"]
    if k == 504:
        assert {v["fit"]["n"] for v in d["layouts"].values()} == {4, 5}
        assert (
            sum(
                len(v["lots"]) <= 3 and v["forest_m"] <= 5 and v["road_m"] == 0
                for v in d["layouts"].values()
            )
            == 2
        )
    else:
        assert len({x["object_id"] for x in d["unkeyed"]}) == 2
        assert d["ledger"]["40070723404040000"]["reason"] == "corner only"
        assert (
            d["lots"]["40070714104010000"]["sources"]["pad"]["width_m"]
            == 7.112392048892793
        )
        assert a.n.key(d["roots"]) not in d["layouts"]


def test_screen_does_not_clear():
    s = load("screen")
    ids = set(load(504)["lots"]) | set(load(508)["lots"])
    assert ids == set(s["lots"]) == set(s["survey"])
    assert a.prev.screened(ids, s, s["cadastral"])
    assert all(
        s["cadastral"]["lots"][i]["inside"]
        for i in ["25033610101010000", "25033611101010000", "25033614101010000"]
    )
    assert not s["wasatch"]["openskimap"]["inside"]
    for v in load("sites").values():
        if v["rank"] in (504, 508, 524):
            assert v["rule10"] == "unresolved"


def test_clusters_and_privacy():
    c = load("clusters")
    assert len(c["links"]) == 2781 and len(c["groups"]) == 25
    assert all(f["floor_m"] is None for f in c["groups"].values())
    for path in [*a.OUT.glob("*.json"), a.CARD]:
        safe(a.read(path))
    s = load("sources")
    assert min(s["df_free_bytes"]) >= 5 * 2**30
    assert 0 < s["bytes_reserved"] <= s["limit"] == 2**31
