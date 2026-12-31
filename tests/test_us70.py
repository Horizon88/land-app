"""Offline checks for the Utah and northern Idaho evidence release."""

import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_us70 as m
    from check_snowrecon_story import safe

D = m.read(m.OUT / "index.json")
T = m.read(m.OUT / "triage.json")
UT = {r["rank"]: r for r in D["utah"]}
ID = D["idaho"]


def test_thresholds_and_reconciliation():
    assert not m.qualifies({"n": 5, "r2": 1, "floor_m": 1000})
    assert not m.qualifies({"n": 6, "r2": 0.3999, "floor_m": 1000})
    assert m.qualifies({"n": 6, "r2": 0.4, "floor_m": 1000})
    assert len(UT) == 25 and [i for i, r in UT.items() if not m.qualifies(r)] == [591]
    assert UT[591]["r2"] == 0.39002026540032825 and UT[591]["n"] == 24
    assert "layouts" not in UT[591]
    assert sum(r["status"] == "boundary review" for r in UT.values()) == 6
    assert all(r["qualifies"] == m.qualifies(r) for r in UT.values())


def test_grid_and_mask_first(tmp_path, monkeypatch):
    d = m.read(m.OUT / "nodes.json")
    assert d["crs"] == 5070 and d["step_m"] == 2000
    assert all(v["ghcn_id"].startswith("USS") for v in d["stations"].values())
    hits = 0
    for x, y, n, r2, floor, ids in d["nodes"]:
        assert x % 2000 == y % 2000 == 0 and len(ids) == n
        assert all(str(i) in d["stations"] for i in ids)
        hits += m.qualifies({"n": n, "r2": r2, "floor_m": floor})
    assert hits == d["qualified"] == 11593 and len(d["nodes"]) == 29519
    monkeypatch.setattr(m, "W", tmp_path)
    monkeypatch.setattr(m, "idmask", m.sh.Polygon)
    with patch.object(m.edge, "pad") as parcels:
        m.paths()
        parcels.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_triage_and_ledger():
    rows = [r for table in T.values() for r in table.values()]
    cited = [r for r in rows if r["status"] == "cited"]
    assert len(cited) == 4240 and all(r["source"] and "triage" not in r for r in cited)
    trials = [r["triage"] for r in rows if "triage" in r]
    assert len(trials) == 1742
    assert all("pass" not in v["status"] for v in trials)
    assert sum(v["status"] == "triaged" for v in trials) == 24
    claimed = {j for key in m.read(m.n.CLAIMS) for j in key.split("+")}
    assert len(ID) == len({(r["county"], r["block"]) for r in ID}) == 15
    for r in ID:
        assert r["root"] not in claimed
        d = T[r["county"]][r["root"]]
        assert d["outside_m2"] < 0.001 and d["edge_m"] <= 5
        assert (
            d["triage"]["selection"] == "selected block"
            and d["triage"]["margin_m"] >= 0
        )
        for key, v in r["layouts"].items():
            for j in key.split("+"):
                q = r["contacts"][j]
                assert q["block"] == r["block"] and all(
                    cut["depth_m"] <= 5 for cut in q["cuts"].values()
                )
            if "return_m" in v:
                assert v["high_corner"]["gap_m"] <= 5


def test_layout_floors_and_lidar():
    count = 0
    for r in [*UT.values(), *ID, *(p for site in ID for p in site["components"])]:
        for j, v in r.get("layouts", {}).items():
            assert len(j.split("+")) <= 5 and len(v["travel_km"]) == 7
            assert v["status"] != "pass"
            if "return_m" not in v:
                continue
            count += 1
            assert m.qualifies(v["fit"]) and v["missing"] == 0 and v["required"] > 0
            assert v["margin_m"] == v["return_m"] - 150
            assert "exposure" in v and (m.OUT / v["lines"]).is_file()
            for win in r["dem"]["windows"]:
                assert "/Elevation/1m/" in win["url"]
                if "window" in win and not win["cog"]:
                    assert win["native"] == win["encoded"]
    assert count == 70
    assert len({v["fit"]["floor_m"] for v in UT[737]["layouts"].values()}) == 3
    assert (
        len(
            {
                p["layouts"][r["root"]]["fit"]["floor_m"]
                for r in ID
                for p in r["components"]
            }
        )
        == 2
    )
    assert (
        UT[601]["contacts"]["230420043"]["cuts"]["pad"]["depth_m"] == 6.236407398973608
    )


def test_holds_and_resort():
    assert ID[-1]["status"] == m.EXCLUDED
    assert (
        ID[-1]["contacts"][ID[-1]["root"]]["operating"]["overlap_m2"]
        == 31546.291853948384
    )
    v = UT[669]["layouts"]["17-008-0002+17-008-0003"]
    assert (
        v["citation"]
        and v["return_m"] == 183.798828125
        and v["clear"]["cat"]
        and v["clear"]["return"]
    )
    assert len(UT[669]["holds"]) == 8 and "review" in v["status"]
    assert m.outcome(
        dict(v, status="measured", assessment="pass"),
        {"a": {"operating": {"trigger": False}}},
        ["a"],
    ).endswith("review")
    assert (
        m.outcome(
            dict(v, status="measured", assessment="pass"),
            {"a": {"operating": {"trigger": True}}},
            ["a"],
        )
        == m.EXCLUDED
    )
    assert m.outcome(dict(v, missing=1), {"a": {}}, ["a"]) == "pending_lidar"


def test_scoped_privacy_and_disk():
    for p in m.OUT.rglob("*.json"):
        safe(m.read(p))
    assert min(m.read(m.OUT / "disk.json")["df_samples"]) == D["meter"]["minimum_free"]
    assert D["meter"]["bytes"] < 2**31 and D["meter"]["minimum_free"] >= 5 * 2**30
    assert len({r["id"] for r in UT.values()}) == 25
