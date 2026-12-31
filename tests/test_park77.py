"""Park exact lot reuse, GNIS coverage and lidar safety."""

from collections import Counter
from pathlib import Path
from unittest.mock import patch
import sys

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_park77 as p
    from check_snowrecon_story import safe

d = p.read(p.DOC / "report.json")
h = p.read(p.DOC / "handoff.json")
r = p.read(p.OUT / "run.json")
rows = d["layouts"]


def test_closure():
    c = d["closure"]
    assert c == p.read(p.OUT / "closure.json")
    assert c["status"].startswith("pending_lidar_final")
    assert c["grid"]["missing"] == 167996 and c["products"] == [
        c["grid"]["windows"][0]["url"]
    ]
    assert c["wy"]["blm_query"] == "http_500 (2 attempts)"
    assert c["wy"]["public_overlap"]["area_m2"] == 0 and not c["wy"]["cadastral_public"]


def test_exact_pair():
    prior = p.read(p.b.DOC / "report.json")["layouts"][p.PAIR]
    original = p.read(p.DOC.parent / "top-leads" / (p.FSE + ".json"))
    assert prior["lots"] == h["lots"] == sorted(original["lots"])
    assert prior["lidar"] == h["lidar"] and h["lidar"]["return_m"] == 222.078857421875
    assert h["lidar"]["exposure"]["avalanche_exposure"]["area_m2"] == 16589
    assert h["getting_there_km"] == original["travel_km"] == prior["getting_there_km"]
    assert h["rule10"]["status"].startswith("unresolved") and not h["promote"]
    assert h["rule10"]["lots"][h["lots"][1]]["built_on"] == "present"
    dd = h["rule7"]
    assert len(dd["checks"]) == 6 and all(t["checked"] for t in dd["checks"].values())
    assert [dd["land"][i]["mineral_pct"] for i in h["lots"]] == [0, 99.96103505726892]
    assert dd["owners_count"] == 1 and not dd["sent"] and len(dd["crossings"]) == 12
    packet = (
        p.DOC.parent.parent / "snowrecon_records_requests" / dd["packet"]
    ).read_text()
    assert packet.count(", ".join(h["lots"])) == 1 and "mineral reservation" in packet


def test_gazetteer():
    features = p.read(p.OUT / "gnis.json")["features"]
    assert [
        (v["feature_id"], v["prim_lat_dec"], v["prim_long_dec"]) for v in features
    ] == [
        ("779479", "45.8190864", "-114.067026"),
        ("779481", "46.16131", "-114.1575912"),
        ("779504", "46.3835332", "-114.214267"),
        ("792817", "46.1689773", "-114.2855078"),
    ]
    paths = p.read(p.OUT / "corridors.json")
    assert len(paths) == d["unique"] == 2260 and d["private"] == 80
    assert any(v["bottom_m"] < v["floor_m"] for v in paths.values())
    for v in paths.values():
        assert v["triage_only"] and v["keep"] and max(v["features_m"].values()) <= 10000
        assert v["high_m"] - v["floor_m"] >= 150 and v["upper_m"] >= 50
    for a, f in zip(d["areas"]["features"], features):
        assert all(a[k] == v for k, v in f.items())
        subset = [v for v in paths.values() if f["feature_id"] in v["features_m"]]
        assert len(subset) == a["corridors"]
        assert (
            sum(v["reason"] == "private intersection" for v in subset) == a["private"]
        )


def test_blocks():
    ledger = d["ledger"]
    assert sum(len(v["neighbours"]) - 1 for v in ledger.values()) == 551
    assert len(rows) == 103 and not set(rows) & set(
        p.read(p.prev.DOC / "report.json")["layouts"]
    )
    assert Counter(v["fit"]["status"] for v in rows.values()) == {
        "qualified": 6,
        "no_R0_floor": 97,
    }
    assert d["near_misses"] == []
    for k, v in rows.items():
        assert k == p.edge.bid("MT", v["lots"]) and 1 <= len(v["lots"]) <= 3
        assert len({ledger[i]["block"] for i in v["objects"]}) == 1
        assert len(v["getting_there_km"]) == 7 and not v["claim"] and not v["promote"]
        assert v["fit"]["status"] == p.gate.floor_status(v["fit"])
        if "lidar" in v:
            assert all(p.a.m.permitted(ledger[i]["sources"]) for i in v["objects"])
            assert any(
                max(ledger[i]["pad_m"], ledger[i]["sma_m"]) <= 5
                for i in v["objects"]
                if ledger[i]["sma_m"] is not None
            )
            assert not v["grid"]["missing"] and v["native"]
            assert all(
                c["different"] == 0 and c["resolution_m"] == 1 for c in v["native"]
            )
            assert v["lidar"]["fit"]["floor_m"] == v["fit"]["floor_m"]
            assert all(i in d["checks"]["lots"] for i in v["lots"])
            if v["fit"]["status"] != "qualified":
                assert v["reason"] == "no_R0_floor" and v["lidar"].get("days") is None
    measured = [v for v in rows.values() if "lidar" in v]
    assert len(measured) == 8
    assert (
        max(
            v["lidar"]["return_m"]
            for v in measured
            if v["fit"]["status"] == "qualified"
        )
        == 37.3814697265625
    )
    assert sum(c["valid"] for v in measured for c in v["native"]) == 2892762


def test_privacy_and_pin():
    for folder in [p.OUT, p.DOC]:
        for path in folder.glob("*.json"):
            safe(p.read(path))
    assert (
        not r["claims"]
        and 0 < r["meter"] <= 2**31
        and min(r["free_bytes"]) >= 5 * 2**30
    )
    assert r["gate_blob"] == "f2116589b652a614c3d535b6888be7c76826a6bb"
