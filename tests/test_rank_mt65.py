from pathlib import Path
from unittest.mock import patch
import sys
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt65 as a
    import snowrecon_rank_mt61 as prior
    from check_snowrecon_story import safe


def load(name):
    return a.read(a.OUT / (str(name) + ".json"))


def test_scope_and_floor_first():
    rank = load("ranking")
    assert rank["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    rows = load("sites")
    assert list(rows) == [s["id"] for s in rank["sites"]]
    assert set(rows) == set(a.read(a.CARD))
    assert [r["rank"] for r in rows.values()] == [
        261,
        265,
        270,
        271,
        276,
        282,
        283,
        285,
        290,
        294,
        297,
        298,
        299,
        300,
        304,
        305,
        315,
        316,
        319,
        321,
        324,
        326,
        327,
    ]
    assert [r["fit"]["n"] for r in rows.values()] == [
        6,
        5,
        4,
        4,
        4,
        4,
        3,
        4,
        5,
        9,
        2,
        4,
        4,
        3,
        4,
        5,
        4,
        4,
        4,
        5,
        9,
        4,
        4,
    ]
    for r in rows.values():
        f = r["fit"]
        assert len(f["stations"]) == f["n"] and len(r["getting_there_km"]) == 7
        if r["rank"] in (294, 324):
            a.m.require_floor(f)
            assert load(r["rank"])["roots"] == r["lots"]
        else:
            with pytest.raises(ValueError):
                a.m.require_floor(f)
            assert (
                r["outcome"] == "no_R0_floor"
                and r["vertical_m"] is r["days"] is None
                and r["prior"]["lots"] == r["lots"]
            )
    assert rows["MT-6A39664930F41ED9"]["fit"]["r2"] == 0.7383176414764251


def test_clusters():
    c = load("clusters")
    assert set(c["prefixes"]) == {"07407", "56439", "56406", "07383"}
    assert len(c["groups"]) == 33
    graph = {i: set() for key in c["links"] for i in key.split("+")}
    for key, v in c["links"].items():
        if v["connected"] and v["same_block"]:
            i, j = key.split("+")
            graph[i].add(j)
            graph[j].add(i)
    assert {a.n.key(g) for g in a.n.ob.groups(graph, c["roots"]) if len(g) > 1} == set(
        c["groups"]
    )
    assert all(f["floor_m"] is None for f in c["groups"].values())


@pytest.mark.parametrize("rank,count,ring", [(294, 73, 15), (324, 8, 9)])
def test_all_layouts(rank, count, ring):
    c = load(rank)
    assert len(c["ledger"]) == ring
    graph = {i: set() for i in c["layers"]}
    for k, v in c["links"].items():
        i, j = k.split("+")
        if v["connected"]:
            assert v["shared_m"] or v["overlap_m2"]
            assert c["ledger"][i]["block"] == c["ledger"][j]["block"] == str(rank)
            graph[i].add(j)
            graph[j].add(i)
    expected = {a.n.key(g) for g in a.n.ob.groups(graph, c["roots"])}
    assert len(expected) == count and expected == set(c["layouts"])
    assert set(c["native"]) == {v["url"] for v in c["grid"]["windows"] if "window" in v}
    screen = load("screen")
    for key, r in c["layouts"].items():
        assert a.n.key(r["lots"]) == key and 1 <= len(r["lots"]) <= 5
        assert not r["claim"] and not r["promote"] and len(r["getting_there_km"]) == 7
        assert all(
            set(c["layers"][i]) == {"pad", "state", "sma"}
            and a.m.permitted(c["layers"][i])
            for i in r["lots"]
        )
        assert a.prev.screened(r["lots"], screen, screen["cadastral"])
        a.m.require_floor(r["fit"])
        if rank == 324:
            assert (
                r["status"] == "pending_lidar"
                and r["missing"] == r["required"] > 0
                and "assessment" not in r
            )
        else:
            assert r["status"] == "measured" and r["missing"] == 0
            assert "avalanche_exposure" in r["exposure"]
            if r["assessment"] in ("pass", "steep terrain review"):
                assert r["routes"]["cat"]["clear"] and r["routes"]["return"]["clear"]
    assert c["affiliation"] == "unresolved"


def test_prior_footprint_and_no_ql2_substitution():
    c = load(294)
    assert c["prior"] == a.citations()
    old = c["prior"]["layouts"][c["root"]]
    assert (
        old["id"] == c["id"]
        and old["floor_m"] == 2049.9575065819927
        and old["return_m"] == 183.8560791015625
    )
    assert c["layouts"][c["root"]]["fit"]["floor_m"] == 2130.1652553944823
    assert c["ledger"]["47169805101010000"]["reason"] == "corner only"
    assert all("47169805101010000" not in key for key in c["layouts"])
    d = load(324)
    assert d["ql2"] == a.ql2() and not d["ql2"]["accepted"]
    assert not any(prior.independent(pair) for pair in d["ql2"]["controls"].values())
    assert d["grid"]["missing"] == 9689497


def test_meter_and_privacy():
    for path in [*a.OUT.glob("*.json"), a.CARD]:
        safe(a.read(path))
    s = load("sources")
    assert 0 < s["bytes_reserved"] <= s["limit"] == 2**31
    assert min(s["df_free_bytes"]) >= 5 * 2**30


def test_road_alternatives_keep_same_vertical_limit():
    c = load(294)
    assert c["counts"] == {"fail": 73}
    assert set(c["prior"]["layouts"]) <= set(c["layouts"])
    assert c["comparison"] == "47169810101010000+47169811201010000"
    assert c["road_touch"] == "47169809101010000+" + c["comparison"]
    assert max(v["vertical_m"] for v in c["layouts"].values()) == 143.2016879648927
    for key, gap in [(c["comparison"], 353.06778758331416), (c["road_touch"], 0)]:
        layout = c["layouts"][key]
        assert layout["road_m"] == gap
        assert layout["return_m"] == 155.6173095703125
        assert layout["gates"]["floor"]["margin"] == -6.7983120351073
        assert all(layout["routes"][route]["clear"] for route in ("cat", "return"))
    assert load(324)["counts"] == {"pending_lidar": 8}
