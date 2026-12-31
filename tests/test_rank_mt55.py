from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt55 as m
    import snowrecon_mt55_madison as screen
    from check_snowrecon_story import safe


def load(key):
    return m.read(m.OUT / (key + ".json"))


def test_scope_and_floor_first():
    sites = load("sites")
    assert list(sites) == [s["id"] for s in load("ranking")["sites"]]
    assert set(m.read(m.CARD)) == set(sites) | {m.O["id"], m.M["id"]}
    assert [s["rank"] for s in sites.values()] == [
        51,
        55,
        61,
        67,
        70,
        72,
        77,
        78,
        80,
        81,
        84,
        85,
        86,
        88,
        89,
    ]
    assert [s["fit"]["n"] for s in sites.values()] == [
        3,
        3,
        5,
        2,
        6,
        4,
        3,
        3,
        8,
        5,
        5,
        9,
        5,
        4,
        3,
    ]
    with patch.object(m.e, "acquire") as acquire:
        with pytest.raises(ValueError):
            m.grid(m.M["id"], {}, m.O["fit"])
        for s in sites.values():
            f = s["fit"]
            assert f["n"] == len(f["stations"])
            assert all(x["ghcn"].startswith("USS") for x in f["stations"])
            if s["rank"] == 80:
                assert f["floor_m"] == 2042.5414722172177
                assert s["grid"]["missing"] == 0 and len(s["layouts"]) == 2
                assert all(
                    r["assessment"] == "fail" and r["return_m"] == 91.60009765625
                    for r in s["layouts"].values()
                )
                continue
            assert f["n"] < 6 or f["r2"] < 0.4
            assert s["vertical_m"] is s["days"] is f["floor_m"] is None
            assert "grid" not in s and s["outcome"] == "no_R0_floor"
            with pytest.raises(ValueError):
                m.grid("MT-O211", {}, f)
        acquire.assert_not_called()


def test_boundary_and_exact_replay():
    h = load("higher")
    src = h["overlaps"][m.EDGE]
    assert not m.permitted(src) and m.comparison_only(src)
    assert not m.permitted(
        {"a": dict(depth_m=1, width_m=1), "b": dict(depth_m=1, width_m=5.01)}
    )
    assert h["outcome"] == load("handoff")["status"] == "boundary_review"
    assert m.read(m.CARD)["MT-O19"][0].startswith(
        "Boundary review · PAD-US depth 7.014155498347245 m"
    )
    assert m.permitted({"one": dict(depth_m=5, width_m=5)})
    assert not m.permitted({"one": dict(depth_m=5.01, width_m=5)})
    four = h["four"]
    assert four["grid"]["sha256"] == m.O["grid"]["sha256"]

    def windows(grid):
        return [
            (w["url"], w["window"], w["missing"])
            for w in grid["windows"]
            if "window" in w
        ]

    assert len(windows(four["grid"])) == 2
    assert windows(four["grid"]) == windows(m.O["grid"])
    r = four["measurement"]
    assert r["terrain_assessment"] == "fail"
    assert 150 - r["return_m"] == 4.7432861328125
    assert 150 - r["vertical_m"] == 66.83910753316377
    assert set(h["groups"]).isdisjoint(h["prior_layouts"])
    assert len(h["groups"]) == 92 and all(len(k.split("+")) <= 5 for k in h["groups"])
    rows = h["measured"]
    assert set(rows) == {k for k, x in h["groups"].items() if x["reason"] == "measured"}
    assert all(
        x["assessment"] == x["status"] == "boundary_review" and x["comparison_only"]
        for x in [r, *rows.values()]
    )
    assert m.select(rows) is h["eligible_best"] is None
    best = h["context"]["best"]
    assert (
        best
        == load("handoff")["best"]
        == "13187103101010000+13187110101010000+13187115101010000"
    )
    assert rows[best]["terrain_assessment"] == "steep terrain review"
    assert rows[best]["return_m"] == 172.4990234375
    assert any(
        r["terrain_assessment"] == "discretion"
        and r["vertical_m"] >= 150
        and 145 <= r["return_m"] < 150
        for r in rows.values()
    )
    assert m.select({best: dict(rows[best], assessment="pass"), four["key"]: r}) == best
    assert not load("handoff")["promote"]


def test_shared_blocks():
    c = load("cross")
    assert [g["ranks"] for g in c["groups"]] == [[55, 78, 88], [77, 89], [84, 86]]
    assert not c["groups"][-1]["connected_fits"]
    assert all(
        f["n"] == 3 and f["floor_m"] is None
        for g in c["groups"]
        for f in g["connected_fits"].values()
    )
    assert all(x["same_block"] for x in c["links"])
    assert any(
        not x["connected"] and x["gap_m"] == 0 and x["shared_m"] == 0
        for x in c["links"]
    )
    assert not m.b.contact(m.sh.box(0, 0, 10, 10), m.sh.box(10, 10, 20, 20))[
        "connected"
    ]


def test_madison():
    p = m.sh.box(0, 0, 1, 1)
    outside = m.sh.box(2, 2, 3, 3)
    assert not screen.eligible(p, outside, "other")
    assert screen.eligible(p, p, "other") and screen.eligible(
        p, outside, screen.PICKS[0]
    )
    a = dict(
        OwnerName="ALPHA",
        OwnerAddress1="BOX",
        OwnerAddress2="UNIT A",
        OwnerAddress3="",
        OwnerCity="CITY",
        OwnerState="MT",
        OwnerZipCode="00000",
        agent="shared",
    )
    ref = {screen.identity(a)}
    assert (
        screen.match(
            screen.identity(dict(a, OwnerName="BETA", OwnerAddress2="UNIT B")), ref
        )
        == "no_match"
    )
    assert (
        screen.match(screen.identity(dict(a, OwnerName="BETA")), ref)
        == "match (mailing address)"
    )
    d = load("madison")
    assert d["outcome"] == m.BLOCK and not d["measured"]
    assert all(d["lots"][i]["match"] == "match (exact name)" for i in screen.PICKS)
    assert [k for k in m.M["lots"] if m.disposition(d["lots"][k]) == m.BLOCK] == [
        "25042620101010000"
    ]
    lines = [
        line
        for line in (m.e.DOC / "land-screen.js").read_text().splitlines()
        if "25042620101010000" in line
    ]
    assert len(lines) == 10 and all(
        "operating resort or private club land" in s for s in lines
    )


def test_scoped_privacy_and_meter():
    for path in [*m.OUT.glob("*.json"), m.CARD]:
        safe(m.read(path))
    for ledger in [
        *load("higher")["contacts"].values(),
        load("sites")["MT-O211"]["ledger"],
    ]:
        assert all(set(r) == {"block", "contacts", "reason"} for r in ledger.values())
    assert all(set(r) == {"match", "inside"} for r in load("madison")["lots"].values())
    d = load("sources")
    assert (
        min(d["df_free_bytes"]) >= 5 * 2**30
        and 0 < d["bytes_reserved"] <= d["limit"] == 2**31
    )
