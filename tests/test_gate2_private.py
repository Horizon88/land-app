import sys
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from itertools import islice

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_gate2_private as s
    from check_snowrecon_story import safe

d = s.read(s.DOC / "report.json")
rows = d["layouts"]


def test_wy_top40():
    land = d["land"]
    assert len(land) == 138
    ranked = list(islice((p for p in s.paths() if p["state"] == "WY"), 40))
    assert [v["id"] for v in ranked] == list(land)[:40]
    assert len([v for v in land.values() if v["st"] == "WY"]) == 103
    for j, v in enumerate(ranked, 1):
        r = land[v["id"]]
        assert r["wy_rank"] == j and r["parcels"] and not r["outside_m"]
        assert abs(r["length_m"] - r["public_m"]) < 1e-5
    for v in land.values():
        for i in v["anchors"]:
            assert d["rings"][v["st"]][i]["anchor"]
    assert Counter(v["reason"] for v in d["rings"]["WY"].values() if v["anchor"]) == {
        "PAD-US overlap": 12,
        "USFS gap": 1,
        "overlap wider or deeper than 5 m": 1,
    }


def test_blocks():
    assert (
        sum(len(v["neighbours"]) - 1 for rr in d["rings"].values() for v in rr.values())
        == 759
    )
    for v in rows.values():
        assert not v["claim"] and not v["promote"] and len(v["getting_there_km"]) == 7
        assert 1 <= len(v["lots"]) <= 3
        rr = d["rings"][v["state"]]
        members = set(v["objects"])
        connected = {v["objects"][0]}
        for _ in members:
            connected.update(
                {
                    j
                    for i in connected
                    for j, p in rr[i]["neighbours"].items()
                    if j in members
                    and p["reason"] == "same block"
                    and p["boundary"]["connected"]
                }
            )
        assert connected == members
        for i in members:
            r = rr[i]
            assert (
                s.a.m.permitted(r["sources"])
                and max(r["sma_gap_m"], r["pad_gap_m"]) <= 5
            )
            assert r["neighbours"][i]["reason"] == "anchor"
        if "lidar" not in v:
            continue
        l = v["lidar"]
        assert v["grid"]["missing"] == l["missing"] == 0 and v["native"]
        assert l["fit"]["floor_m"] == v["fit"]["floor_m"]
        assert "avalanche_exposure" in l["exposure"]
        if v["reason"] == "floor_near_miss":
            assert (
                v["fit"]["n"] == 5
                and l.get("days") is None
                and l["fit"]["floor_m"] is None
            )
        if v["reason"] == "steep terrain review":
            assert l["routes"]["cat"]["clear"] and l["routes"]["return"]["clear"]
            assert {k for k, g in l["gates"].items() if not g["pass"]} == {"steep"}
            assert v["comparison"]["id"] == "FSE-13-MT-40F05849CEF88824"
            assert (
                l["return_m"] == 222.078857421875
                and l["vertical_m"] == 285.1725258657161
            )
            assert (
                v["diligence"]["easement_pct"] == 0
                and v["rule10"] == "affiliation unresolved"
            )
    assert len(rows) == 40 and sum("lidar" in v for v in rows.values()) == 12
    assert sum(v["reason"] == "steep terrain review" for v in rows.values()) == 2
    assert sum(v["reason"] == "floor_near_miss" for v in rows.values()) == 3
    assert [v["attempt"]["missing"] for v in rows.values() if "attempt" in v] == [
        167996
    ]


def test_privacy_and_budget():
    audit = s.read(s.OUT / "audit.json")
    safe(audit)
    safe(d)
    safe(s.read(s.DOC / "paths.geojson"))
    assert not audit["claims"] and not audit["leads"]
    assert (
        audit["transfer"] == d["transfer"] <= 2**31
        and min(audit["free_bytes"]) >= 5 * 2**30
    )
    assert d["screen"]["lots"]["49034222301010000"]["improved"]
