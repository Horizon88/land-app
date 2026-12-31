from pathlib import Path
from unittest.mock import patch
import itertools, sys
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt59 as m
    import snowrecon_mt59_screen as screen
    from check_snowrecon_story import safe


def load(name):
    return m.read(m.OUT / (name + ".json"))


def test_whole_lots_and_exact_footprints():
    a = load("layouts")
    assert (
        a["grid"]["sha256"]
        == "c77cf1e064041e1db3c0352067c763c7e04ea54b943d60224ec96091fe447901"
    )
    assert len(a["grid"]["windows"]) == 4 and not a["grid"]["missing"]
    choices = ["13187103101020000", "13187109101010000", "13187109101020000"]
    expected = {
        m.n.key(m.PAIR + list(c))
        for size in range(4)
        for c in itertools.combinations(choices, size)
    }
    assert a["layouts"].keys() == expected | {m.TRIM}
    assert (
        a["ledger"][choices[-1]]["contacts"][m.PAIR[1]]["shared_m"]
        == 1198.2326082016289
    )
    for key in expected:
        r = a["layouts"][key]
        assert m.n.key(r["lots"]) == key and m.eligible(
            r["lots"], a["ledger"], a["layers"]
        )
        assert not r["missing"] and r["fit"]["floor_m"] == 1907.3879356581638
        assert r["vertical_m"] == 83.15930555277373 and r["assessment"] == "fail"
        assert r["forest_m"] > 5 and r["corner"] is None
        assert r["routes"]["cat"]["line"] and r["routes"]["return"]["line"]
        assert r["exposure"]["avalanche_exposure"]["area_m2"] > 0
        assert len(r["getting_there_km"]) == 7
    assert a["closest"] == m.n.key(m.PAIR + [choices[0]])
    assert a["layouts"][a["closest"]]["return_m"] == 145.2567138671875
    assert a["outcome"] == "no_no_overlap_layout_clears"
    assert not load("handoff")["promote"] and load("handoff")["candidate"] is None


def test_all_sources_every_lot():
    a = load("layouts")
    assert {i for i, v in a["layers"].items() if not m.permitted(v)} == {
        m.HIGH,
        "13187111101020000",
        "13187114101020000",
        "13187102201010000",
    }
    for i in m.PAIR:
        for src in ("pad", "state", "sma"):
            for field in ("width_m", "depth_m"):
                layers = load("layouts")["layers"]
                layers[i][src][field] = 5
                assert m.eligible(m.PAIR, a["ledger"], layers)
                layers[i][src][field] = 5.001
                assert not m.eligible(m.PAIR, a["ledger"], layers)
        ledger = load("layouts")["ledger"]
        ledger[i]["block"] = None
        assert not m.eligible(m.PAIR, ledger, a["layers"])


def test_trim_is_not_a_candidate_or_claim():
    a = load("layouts")
    r = a["layouts"][m.TRIM]
    assert not r["claim"] and not r["site"] and r["assessment"] == m.TRIM
    assert r["removed_m2"] == 5516.06433155866
    assert (r["return_m"], r["vertical_m"], r["days"]) == (
        172.4990234375,
        180.26880262308623,
        4.3236207547735805,
    )
    assert a["original_status"] == "boundary_review"
    assert m.best({m.TRIM: dict(r, assessment="pass")}) is None
    pair = m.n.key(m.PAIR)
    assert (
        m.best({**a["layouts"], pair: dict(a["layouts"][pair], assessment="pass")})
        == pair
    )


def test_scope_and_floor_first():
    sites = load("sites")
    assert list(sites) == [s["id"] for s in load("ranking")["sites"]]
    assert set(m.read(m.CARD)) == set(sites) | {"MT-O19"}
    assert [r["rank"] for r in sites.values()] == [
        133,
        135,
        137,
        140,
        141,
        145,
        150,
        154,
        155,
        159,
        160,
        162,
        166,
        167,
        168,
        170,
    ]
    assert [r["fit"]["n"] for r in sites.values()] == [
        4,
        7,
        4,
        2,
        4,
        4,
        4,
        4,
        5,
        4,
        4,
        4,
        3,
        3,
        4,
        4,
    ]
    for r in sites.values():
        assert all(v["ghcn"].startswith("USS") for v in r["fit"]["stations"])
        if r["rank"] == 135:
            continue
        with pytest.raises(ValueError):
            m.require_floor(r["fit"])
        assert r["fit"]["floor_m"] is r["days"] is r["vertical_m"] is None
        assert r["outcome"] == "no_R0_floor" and "coverage" not in r
    groups = load("cross")["connected"]
    assert len(groups) == 6 and all(
        r["same_block"] and r["fit"]["floor_m"] is None for r in groups.values()
    )


def test_assembly_and_controls():
    r = load("sites")["ASM-MT-A649EAA143C999F5"]
    assert r["prior"]["site"] == m.n.key(r["lots"]) and len(r["lots"]) == 7
    (ref,) = r["prior"]["subset_claims"]
    assert len(ref.split("+")) == 5 and set(ref.split("+")) < set(r["lots"])
    assert r["prior"]["lidar_check"]["status"] == "reference_only"
    assert (
        r["outcome"] == "pending_lidar" and r["coverage"]["grid"]["missing"] == 40250618
    )
    assert len(r["coverage"]["details"]) == 18 and len(r["block"]["ledger"]) == 22
    assert all(
        v["required"] == v["missing"] > 0 for v in r["coverage"]["details"].values()
    )
    assert all(len(k.split("+")) <= 5 for k in r["coverage"]["groups"])
    for i in screen.PICKS:
        assert r["screen"]["lots"][i]["match"] == "match (exact name)"
    assert all(
        r["screen"]["lots"][i] == dict(match="no_match", inside=False)
        for i in r["coverage"]["details"]
    )
    assert not any("25042620101010000" in k for k in m.read(m.CARD))
    assert r["flags"]["30147828101010000"] == dict(improved=True, high_value=True)


def test_scoped_privacy():
    for p in [*m.OUT.glob("*.json"), m.CARD]:
        safe(m.read(p))
    d = load("sources")
    assert (
        min(d["df_free_bytes"]) >= 5 * 2**30
        and 0 < d["bytes_reserved"] <= d["limit"] == 2**31
    )
