from pathlib import Path
import sys
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt58 as m
    from check_snowrecon_story import safe


def load(name):
    return m.read(m.OUT / (name + ".json"))


def test_conservative_survey():
    def layer(x):
        return dict(width_m=x, depth_m=x)

    src = dict(pad=layer(5), sma=layer(4), state=layer(5))
    assert m.boundary(src)["status"] == "clear"
    src["pad"]["width_m"] = 5.00001
    assert m.boundary(src)["boundary_verify"] == "survey"
    a = load("alternate")
    d = a["boundary"][m.HIGH]
    assert d["within_5m"] == dict(pad=False, sma=True, state=True)
    assert [d["sources"][k]["depth_m"] for k in ["pad", "sma", "state"]] == [
        7.014155498347245,
        2.1847287057165827,
        0.14487677363345217,
    ]
    assert a["boundary_verify"] == "survey" and a["status"] == "boundary_review"
    assert not a["promote"] and not load("handoff")["promote"]


def test_neighbours_and_same_block():
    assert (
        m.block(["a", "a", "a"])
        and not m.block(["a", "b", "a"])
        and not m.block([None, None])
    )
    a = load("alternate")
    assert a["recorded_block"]["status"] == "same_owner"
    assert set(a["recorded_block"]["classes"]) == set(m.ROOTS)
    assert set(a["ledger"]) == set(m.H["contacts"]["selected"])
    assert {k for k, r in a["ledger"].items() if r["reason"] == "parent"} == set(
        m.ROOTS
    )
    for r in a["ledger"].values():
        assert set(r) == {"reason", "contacts", "block"}
        for link in r["contacts"].values():
            if link["type"] == "corner":
                assert not link["connected"]
    assert all(k.count("+") >= 3 for k in a["prior"]["reserve"])
    assert all(m.H["groups"][k]["ceiling_m"] < 145 for k in a["prior"]["below_145m"])
    assert a["prior"] == m.prior()


def test_terrain_comparison():
    a = load("alternate")
    assert a["source_grid_sha256"] == m.H["grid"]["sha256"]
    assert a["comparison"] == m.H["measured"][m.BEST]
    assert all(a["comparison"]["routes"][k]["clear"] for k in ("cat", "return"))
    assert a["comparison"]["return_m"] == 172.4990234375
    assert a["forest"]["grid"]["missing"] == 0
    high = a["forest"]["lots"][m.HIGH]["high"]
    assert high["distance_m"] <= 5
    expected = {
        m.n.key([*m.ROOTS, i])
        for i, r in a["forest"]["lots"].items()
        if r["high"] and r["high"]["elevation_m"] > high["elevation_m"]
    }
    assert expected and set(a["extensions"]) == expected
    for key, r in a["extensions"].items():
        assert key not in m.H["measured"]
        assert r["status"] == "boundary_review" and not r["missing"]
    assert load("handoff")["lots"] == m.ROOTS


def test_privacy_and_meter():
    for p in [*m.OUT.glob("*.json"), m.CARD]:
        safe(m.read(p))
    d = load("sources")
    assert (
        min(d["df_free_bytes"]) >= 5 * 2**30
        and 0 < d["bytes_reserved"] <= d["limit"] == 2**31
    )


def test_scope_floor_and_connected_sites():
    rows = load("sites")
    assert [s["rank"] for s in rows.values()] == [
        92,
        93,
        94,
        96,
        98,
        99,
        118,
        119,
        121,
        122,
        129,
    ]
    assert list(rows) == [s["id"] for s in load("ranking")["sites"]]
    assert set(m.read(m.CARD)) == {"MT-O19", *rows}
    assert [s["fit"]["n"] for s in rows.values()] == [3, 4, 4, 5, 4, 5, 4, 4, 4, 4, 4]
    for s in rows.values():
        f = s["fit"]
        assert f["n"] == len(f["stations"]) and all(
            st["ghcn"].startswith("USS") for st in f["stations"]
        )
        assert f["floor_m"] is s["vertical_m"] is s["days"] is None
        assert s["outcome"] == "no_R0_floor" and "grid" not in s
        assert set(s["getting_there_km"]) == {
            "strip",
            "public",
            "airline",
            "major",
            "town",
            "city50k",
            "city100k",
        }
    cross = load("cross")
    pairs = {tuple(x["ranks"]): x for x in cross["links"]}
    assert not pairs[92, 55]["connected"] and pairs[92, 55]["gap_m"] == 0
    assert (
        pairs[92, 78]["connected"] and pairs[92, 78]["shared_m"] == 1611.2817874756024
    )
    assert pairs[118, 119]["same_block"] is False
    assert set(cross["connected"]) == {
        "07396328401010000+07396333101010000",
        "07396327301010000+07396328401010000+07396333101010000",
    }
    assert all(
        x["same_block"] and x["fit"]["n"] == 3 and x["fit"]["floor_m"] is None
        for x in cross["connected"].values()
    )


def test_no_mosaic_for_unqualified_floor():
    import pytest

    with patch.object(m.e, "acquire") as acquire:
        for r in load("sites").values():
            with pytest.raises(ValueError):
                m.prev.grid("higher", {}, r["fit"])
        acquire.assert_not_called()
