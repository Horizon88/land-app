from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank59 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")


def site(i):
    return S[f.R[i]["id"]]


def test_scope_fits():
    assert set(f.R) == {
        95,
        100,
        103,
        109,
        124,
        136,
        138,
        139,
        144,
        146,
        147,
        148,
        149,
        153,
        157,
        158,
        161,
        163,
        164,
        165,
    }
    assert set(S) == {x["id"] for x in f.R.values()}
    for i in f.R:
        d = site(i)
        assert len(d["getting_there_km"]) == 7
        if i < 131:
            continue
        p = f.polygon(i).centroid
        r = d["fit"]
        assert (p.y, p.x) == (r["lat"], r["lon"])
        assert r["n"] == len(r["stations"])
        assert all(x["station"].endswith(":SNTL") and x["ghcn"].startswith("USS") for x in r["stations"])
        if r["n"] < 6 or r["r2"] < 0.4:
            assert r["floor_m"] is None and d["outcome"] == "no_R0_floor" and "grid" not in d
        else:
            assert i in (157, 163) and d["before"] and d["ledger"]
    assert site(164)["fit"]["n"] == 5 and site(164)["fit"]["r2"] == 0.30333091252344213


def test_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(f.h, "W", tmp_path)
    for i in (136, 139, 161, 165):
        with pytest.raises(ValueError, match="rule10_unresolved"):
            f.allowed(i)
    for i in (138, 144, 146, 148, 164):
        f.save(f.h.folder(i) / "fit", site(i)["fit"])
        with pytest.raises(ValueError, match="no_R0_floor"):
            f.allowed(i)
    assert (
        f.h.best({"p": {"assessment": "pass"}, "p+x": {"assessment": "steep terrain review"}}, "p")
        == "p"
    )


def test_boundaries():
    assert sum(len(d.get("boundary", {}).get("layouts", {})) for d in S.values()) == 34
    for source in ("pad", "idl", "sma"):
        d = {j: {k: {"depth_m": 5} for k in ("pad", "idl", "sma")} for j in ("a", "b")}
        assert f.clear("a+b", d)
        d["b"][source]["depth_m"] = 5.00000001
        assert not f.clear("a+b", d) and f.clear("a", d)
    for d in S.values():
        for k, x in d.get("layouts", {}).items():
            assert f.clear(k, d["depths"]) == (x["status"] != "boundary_review")
            assert len(x["getting_there_km"]) == 7
            if "ledger" in d:
                blocks = {d["ledger"]["ledger"][j]["block"] for j in k.split("+")}
                assert len(blocks) == 1 and None not in blocks
            if x["status"] == "measured":
                assert not x["missing"] and x["fit"]["floor_m"] is not None
                assert x["margin_m"] == x["return_m"] - 150
                assert set(x["routes"]) == {"cat", "return", "tracked"}
    a = site(109)
    assert a["grid"]["sha256"] == "76f052eefe269f215f9326563aeee758ae51e17dffe6bcf57bb188856fe81deb"
    assert a["trim"]["claim"] is False and "assessment" not in a["trim"]
    assert a["trim"]["fit"]["floor_m"] == 1260.7348418194438
    assert a["trim"]["removed_m2"] > 0
    assert a["best"] == "RP37N06E210001"
    for k in f.R[109]["lots"]:
        assert a["depths"][k]["idl"]["depth_m"] > 5 > a["depths"][k]["pad"]["depth_m"]
    assert f.n.key(f.R[157]["lots"]) in site(157)["layouts"]
    assert (
        site(157)["layouts"][f.n.key(f.R[157]["lots"])]["existing_claim"]["status"] == "fails_on_lidar"
    )


def test_sources():
    assert "ownership_unverified" in site(100)["outcome"]
    v = site(124)
    assert v["connections"]["parts"] == 2
    assert len(v["reconciliation"]["comparison"]) == 5
    assert not any(x["exact_id"] for x in v["reconciliation"]["lots"].values())
    assert len(f.read(f.OUT / "cross.json")["links"]) == 17
    for p in [*f.OUT.glob("*.json"), f.e.DOC / "rank59.json"]:
        safe(f.read(p))
    for d in S.values():
        for row in d.get("ledger", {}).get("ledger", {}).values():
            assert set(row) == {"classification", "block", "contacts"}
    runs = f.read(f.OUT / "sources.json")["runs"]
    assert len(runs["100"]["requests"]) == 6
    for r in runs.values():
        assert r["bytes"] == sum(x["bytes"] for x in r["requests"])
        assert r["bytes"] + r["window_bytes"] <= 2**31
        assert min(min(v["before"], v["after"]) for v in r["requests"]) >= 5 * 2**30
    assert f.read(f.e.DOC / "rank59.json") == {x["id"]: f.lines(i, site(i)) for i, x in f.R.items()}


def test_terrain_is_not_a_promotion():
    d = site(157)
    assert d["rule10"]["status"].startswith("unresolved")
    assert d["best"] == "RP17N02E030800+RP17N02E040001"
    assert all(r.get("assessment") != "pass" for r in d["layouts"].values())
    assert sum(r.get("assessment", "").startswith("terrain only") for r in d["layouts"].values()) == 4
    assert len(d["rule10"]["county"]["lots"]) == 5
    assert all(not any(r.values()) for r in d["rule10"]["county"]["lots"].values())
    assert d["rule10"]["osm"]["intersecting_polygons"] == d["rule10"]["osm"]["piste_members"] == 0
