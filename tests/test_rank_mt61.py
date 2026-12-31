from collections import Counter
from pathlib import Path
from unittest.mock import patch
import sys
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt61 as m
    from check_snowrecon_story import safe


def load(stem):
    return m.read(m.OUT / (stem + ".json"))


def test_scope_and_floor_first():
    ranking = load("ranking")
    assert ranking["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    rows = load("sites")
    assert list(rows) == [s["id"] for s in ranking["sites"]]
    assert tuple(r["rank"] for r in rows.values()) == m.RANKS
    assert set(m.read(m.CARD)) == set(rows) | {m.UID, "MT-O19"}
    assert [r["fit"]["n"] for r in rows.values()] == [
        2,
        3,
        4,
        4,
        3,
        4,
        6,
        4,
        5,
        5,
        5,
        2,
        4,
        4,
        4,
        5,
        5,
        4,
    ]
    for r in rows.values():
        f = r["fit"]
        assert len(f["stations"]) == f["n"]
        assert f["n"] < 6 or f["r2"] < 0.4
        with pytest.raises(ValueError):
            m.prev.require_floor(f)
        assert f["floor_m"] is r["vertical_m"] is r["days"] is None
        assert r["outcome"] == "no_R0_floor" and len(r["getting_there_km"]) == 7
        assert r["lots"] == r["prior"][0]["lots"]
    assert rows[m.BR]["prior"] == m.bitterroot()
    assert [r["return_m"] for r in m.bitterroot()] == [184.05908203125, 236.31005859375]


def test_controls():
    pair = load("deerlodge")["msl"]["projects"]["POWELL"]["controls"]
    a, b = pair
    assert a["accepted"] and not b["accepted"]
    assert not m.independent([a]) and not m.independent([a, a])
    assert not m.independent(pair)
    assert m.independent([a, dict(a, offset=b["offset"])])
    ref = a["reference"]
    for field in ("return_m", "vert_above_floor_m"):
        for delta in [-0.5, 0.5, 0.501, -0.501]:
            assert m.compare(ref, {**ref, field: ref[field] + delta})["accepted"] == (
                abs(delta) <= 0.5
            )
    assert not m.compare(ref, dict(ref, steep_max_run_m=100))["accepted"]
    assert m.strict(99, 100, [0.5, -0.5])
    assert not m.strict(98, 100, [0])
    assert not m.strict(100, 100, [0, -0.501])
    assert not m.strict(100, 100, [])


def test_exact_grid_and_no_substitution():
    d = load("deerlodge")
    assert d["grid"] == m.GRID
    assert d["usgs"]["sha256"] == m.GRID["sha256"]
    assert d["required"] == 40250618
    assert len(d["usgs"]["tiles"]) == 2
    for t in d["usgs"]["tiles"]:
        assert t["identity"]["transform"][0] == 1 and t["valid"] == 0
    assert d["msl"]["combined"] == 40250591
    assert d["required"] - d["msl"]["combined"] == 27
    assert (
        sum(p["valid"] for p in d["msl"]["projects"].values()) - d["msl"]["combined"]
        == 396
    )
    for p in d["msl"]["projects"].values():
        assert len(p["controls"]) == 2
        for c in p["controls"]:
            assert c["valid"] == 6400
            for k, v in m.compare(c["reference"], c["observed"]).items():
                assert c[k] == v
        assert not m.independent(p["controls"]) and not p["accepted"]
    assert len(d["lpc"]["products"]) == 86
    assert all(d["lpc"]["target"] not in p["url"] for p in d["lpc"]["products"])
    assert (
        d["usable"]
        == d["usgs"]["valid"]
        == d["msl"]["accepted_cells"]
        == d["lpc"]["usable"]
        == 0
    )
    assert d["outcome"] == "no_1m_source" and not d["terrain_pass"]
    assert (
        d["assembly"] == m.REF["lots"]
        and d["subset"] == m.REF["prior"]["subset_claims"]
    )
    assert d["layouts"] == m.ledger()
    assert Counter(r["status"] for r in d["layouts"].values()) == {
        "boundary_review": 159,
        "pending_lidar": 464,
    }
    assert all(
        r["held_lots"] == (["30137703101010000"] if "30137703101010000" in key else [])
        for key, r in d["layouts"].items()
    )
    assert "30147828101010000" in " ".join(m.read(m.CARD)[m.UID])


def test_closure():
    c = load("closure")
    assert c == m.closure() and c["lots"] == m.prev.TRIPLE
    assert (
        c["return_short_m"] == 4.7432861328125
        and c["vertical_short_m"] == 66.84069444722627
    )
    assert c["trim"]["removed_m2"] == 5516.06433155866 and c["whole_lots_failed"] == 8
    h = load("handoff")
    assert h["lots"] == c["lots"] and not h["rule7"] and not h["promote"]


def test_meter_and_privacy():
    for path in [*m.OUT.glob("*.json"), m.CARD]:
        safe(m.read(path))
    d = load("sources")
    assert min(d["df_free_bytes"]) >= 5 * 2**30
    assert (
        sum(r["bytes"] for r in d["requests"].values()) + d["footprint"]["bytes"]
        == d["bytes_reserved"]
        <= d["limit"]
        == 2**31
    )
    assert all(
        min(r["before"], r["after"]) >= 5 * 2**30 and r["status"] in (200, 206)
        for r in d["requests"].values()
    )


def test_no_promotion_before_rule10_and_no_loss_of_smaller_sets():
    d = load("deerlodge")
    assert d["rule10_checks"] == dict(
        cadastral="no_match", irs_eo="not run", open_ski_map="not run"
    )
    assert not d["terrain_pass"] and "pass" not in {
        r["status"] for r in d["layouts"].values()
    }
    assert set(d["layouts"]) == set(m.REF["coverage"]["groups"])
    assert d["layouts"][next(iter(d["subset"]))]["status"] == "pending_lidar"
    for source in ("pad", "sma", "state"):
        assert m.prev.permitted({source: dict(depth_m=5, width_m=5)})
        assert not m.prev.permitted({source: dict(depth_m=5, width_m=5.001)})
    # Exercise the selector with a nested pair of real layout keys.
    small, large = next(
        (a, b)
        for a in d["layouts"]
        for b in d["layouts"]
        if set(a.split("+")) < set(b.split("+"))
        and d["layouts"][a]["status"] == d["layouts"][b]["status"] == "pending_lidar"
    )
    retained = {small: dict(assessment="pass", return_m=m.REF["return_m"])}
    assert (
        m.prev.best(retained)
        == m.prev.best({**retained, large: dict(assessment="fail")})
        == small
    )
