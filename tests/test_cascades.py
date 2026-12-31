from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_cascades as c
from snowrecon_cascades import OUT, read
from check_snowrecon_story import safe
from snowrecon_rank64 import verdict


def test_mask_first(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "OUT", tmp_path)
    c.grid()
    for name in ["nodes.csv", "stations.json", "mask.geojson"]:
        assert (tmp_path / name).read_bytes() == (OUT / name).read_bytes()
    assert sum(x["qualified"] for x in read(OUT / "stations.json")["stats"].values()) == 17490


def test_baker_remainders():
    d = read(OUT / "recheck.json")
    b = read(c.old.OUT / "blocks.json")
    assert set(d["parents"]) == {k for k, r in b["layouts"].items() if r["status"] == "boundary_review"}
    assert len(d["parents"]) == 159
    assert {k for k, x in d["lots"].items() if max(x["pad"]["depth_m"], x["sma"]["depth_m"]) > 5} == {
        "10S35E09DD02402"
    }
    assert set(d["remainders"]) == {
        j for v in d["parents"].values() for a in v.values() for j in a if j != "empty after removal"
    }
    assert max(v["vertical_m"] for v in d["remainders"].values()) == 38.092934851609016
    for v in d["remainders"].values():
        assert v["ownership"] == "ownership_unknown" and len(v["getting_there_km"]) == 7
        assert ("10S35E09DD02402" in v["lots"]) == v["requires_survey"]
        assert v["end_m"] is None or v["end_m"] >= v["fit"]["floor_m"]


def test_return_boundaries_and_operating():
    p = read(OUT / "parcels.json")
    d = read(OUT / "triage.json")
    assert len(p) == 23
    for county in p.values():
        for lot in county["lots"].values():
            if lot["status"] in ("public_dominated", "boundary_review"):
                assert lot["pad"]["depth_m"] > 5
    assert verdict(dict(inside=False, distance_m=5), {}).startswith("not a lead")
    assert verdict(dict(inside=False, distance_m=5.001), {}) == "unresolved"
    assert len(d["selected"]) == 15
    assert d["selected"] == [k for k, v in d["layouts"].items() if v["eligible"]][:15]
    prev = (False, float("-inf"))
    for k, r in d["layouts"].items():
        order = (r["rule10"] != "unresolved", -(r.get("proxy_m") or 0))
        assert order >= prev
        prev = order
        assert "pass" not in r and not set(r) & {"score", "tier", "claim"}
        assert len(r["getting_there_km"]) == 7
        f = r["fit"]
        assert c.fit(f["lat"], f["lon"]) == f
        if r.get("proxy_m") is not None:
            assert r["end_m"] >= f["floor_m"]
        for j in k.split("+"):
            lot = p[j[:5]]["lots"][j[6:]]
            assert lot["status"] == "candidate" and lot["in_mask_m2"] > 0 and lot["gap_m"] <= 5
            assert max(lot["pad"]["depth_m"], d["sma"][j]["depth_m"]) <= 5
            if verdict(d["operating"][j], {}) != "unresolved":
                assert r["rule10"].startswith("not a lead") and not r["eligible"]
            assert j in d["layouts"]


def test_lidar_controls_ownership_and_privacy():
    d = read(OUT / "lidar.json")
    t = read(OUT / "triage.json")
    assert list(d["layouts"]) == t["selected"]
    assert "403" in d["wa_dnr"] and d["state_controls"] == 0
    assert len(d["proofs"]) == 6
    for x in d["proofs"]:
        assert x["native"] == x["verified"]
    for k, r in d["layouts"].items():
        assert r["fit"]["floor_m"] == t["layouts"][k]["fit"]["floor_m"]
        assert r["missing"] == 0 and r["assessment"] == "fail" and r["return_m"] < 145
        assert set(k.split("+")) <= set(d["neighbors"]) & set(d["review"]["lots"])
        assert all(d["review"]["lots"][j]["block"] is None for j in k.split("+"))
        assert {"cat", "return", "tracked"} == set(r["routes"])
    for p in [*OUT.glob("*.json"), *c.PUBLIC.glob("*.json")]:
        safe(read(p))
    s = read(OUT / "sources.json")
    assert sum(x["bytes"] for x in s["requests"]) == s["bytes"] <= 2**31
    assert (
        min(min(x["before"], x["after"]) for x in s["requests"]) == s["minimum_free_bytes"] >= 5 * 2**30
    )
