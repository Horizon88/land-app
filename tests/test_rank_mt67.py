import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt67 as a
    from check_snowrecon_story import safe


def load(name):
    return a.read(a.OUT / (name + ".json"))


def test_ranking():
    ranking = load("ranking")
    rows = load("sites")
    assert list(rows) == [s["id"] for s in ranking["sites"]]
    assert set(a.read(a.CARD)) == set(rows) | {a.C["id"]}
    assert tuple(v["rank"] for v in rows.values()) == a.RANKS
    assert [v["fit"]["n"] for v in rows.values()] == [
        4,
        3,
        4,
        3,
        4,
        3,
        4,
        4,
        4,
        5,
        3,
        4,
    ]
    for uid, v in rows.items():
        assert v["fit"]["r2"] is not None and len(v["fit"]["stations"]) == v["fit"]["n"]
        assert v["fit"]["floor_m"] is v["vertical_m"] is v["days"] is None
        assert v["outcome"] == "no_R0_floor"
        assert v["prior"]["lots"] == v["lots"] and len(v["getting_there_km"]) == 7
        assert not v["claim"] and not v["promote"]
        if uid.startswith("SWMT"):
            assert not any(set(v["lots"]) & set(x["lots"]) for x in ranking["prior"])
    w = next(v for v in rows.values() if v["rank"] == 473)
    assert w["fit"]["r2"] == 0.23636241819043813
    screen = load("screen")
    assert set(w["lots"]) == set(screen["lots"]) == set(screen["flags"])
    assert all(
        screen["cadastral"]["lots"][i]["match"].startswith("match")
        for i in ("25033610101010000", "25033611101010000", "25033614101010000")
    )


def test_exact_footprints():
    c = load("recovery")
    assert c["grid"]["sha256"] == a.C["grid"]["sha256"]
    assert c["grid"]["windows"] == a.C["grid"]["windows"]
    assert set(c["layouts"]) == set(a.C["layouts"])
    assert c["outcome"] == "no_same_owner_vertical_recovery"
    assert c["closest_m"] == 143.2016879648927 < 145
    assert not c["claim"] and not c["promote"]
    assert (
        len({(r["refit"]["lat"], r["refit"]["lon"]) for r in c["layouts"].values()})
        == 73
    )
    for key, r in c["layouts"].items():
        before = a.C["layouts"][key]
        assert r["refit"] == before["fit"]
        assert all(a.m.permitted(a.C["layers"][i]) for i in r["lots"])
        assert all(
            a.C["ledger"][i]["reason"] in ("eligible", "parent") for i in r["lots"]
        )
        assert len(r["lots"]) <= 5
        if any(c["lots"][i]["addition"] for i in r["lots"]) or set(a.C["roots"]) <= set(
            r["lots"]
        ):
            assert r["remeasured"]
        assert r["short_m"] > 5 and r["assessment"] == "fail"
        for field in (
            "vertical_m",
            "days",
            "return_m",
            "steep_pct",
            "steep_max_run_m",
            "exposure",
            "getting_there_km",
        ):
            assert r[field] == before[field]
        for route in ("cat", "return"):
            assert r["routes"][route]["clear"] == before["routes"][route]["clear"]


def test_floor_is_not_inherited():
    # #391 held the parent's station fit. The same four lots require a different floor.
    key = a.C["root"]
    old = a.C["prior"]["layouts"][key]
    new = load("recovery")["layouts"][key]
    assert old["floor_m"] == 2049.9575065819927
    assert new["refit"]["floor_m"] == 2130.1652553944823
    assert (
        old["vert_above_floor_m"] + old["floor_m"]
        == new["vertical_m"] + new["refit"]["floor_m"]
    )
    assert old["vert_above_floor_m"] > 150 and new["vertical_m"] < 145


def test_meter_privacy():
    for path in [*a.OUT.glob("*.json"), a.CARD]:
        safe(a.read(path))
    s = load("sources")
    assert min(s["df_free_bytes"]) >= 5 * 2**30
    assert 0 < s["bytes_reserved"] <= s["limit"] == 2**31


def test_high_corner_and_no_gap():
    c = load("recovery")
    add = [i for i, v in c["lots"].items() if v["addition"]]
    assert add == ["47169815101010000"]
    v = c["lots"][add[0]]
    assert v["highest_m"] == 1953.635498046875
    assert v["high"]["distance_m"] == 0.33424769391970405
    assert v["high"]["elevation_m"] == 1926.6424560546875
    assert all(v["delta_m"] < 0 for i, v in c["lots"].items() if i not in a.C["roots"])
    assert "47169805101010000" not in c["lots"]
    assert sum(v["remeasured"] for v in c["layouts"].values()) == 26
    assert sum(set(a.C["roots"]) < set(v["lots"]) for v in c["layouts"].values()) == 4
