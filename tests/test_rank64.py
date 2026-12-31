import sys
from pathlib import Path
from collections import Counter

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank64 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")
C = f.read(f.e.DOC / "rank64.json")
M = f.read(f.OUT / "sources.json")
D = f.read(f.OUT / "adjacency.json")


def site(i):
    return S[f.R[i]["id"]]


def test_adams_hold():
    a = f.read(f.OUT / "adams.json")
    assert a["status"] == "hold" and a["id"] == f.A and f.A not in C
    assert f.read(f.e.D.parent / a["handoff"])["UsaD"]["status"] == "hold"
    assert set(a["layouts"]) == {f.PAIR, f.TRIPLE}
    for k, r in a["layouts"].items():
        assert r["return_m"] == 170.1595458984375 and r["days"] == f.last.OLD["layouts"][k]["days"]
        assert r["approach_m"] == 13108.094173913747
        assert r["nced_pct"] == f.read(f.last.OUT / "sites.json")[f.A]["layouts"][k]["rule7"]["max_pct"]


def test_scope_floor():
    assert len(f.R) == 37 and set(C) == set(S) == {x["id"] for x in f.R.values()}
    assert Counter(map(f.state_for, f.R)) == dict(ID=4, OR=14, CA=4, WA=12, NV=3)
    for i, x in f.R.items():
        d = site(i)
        fit = d["fit"]
        assert d["rank"] == i and 261 <= i <= 330 and len(d["getting_there_km"]) == 7
        assert "r2" in fit and fit["n"] == len(fit["stations"])
        assert all(r["ghcn"].startswith("USS") for r in fit["stations"])
        assert f.qualified(fit) == (i in f.WA) == ("layouts" in d)
        if i not in f.WA:
            assert fit["floor_m"] is None and d["outcome"] == "no_R0_floor"
        if f.state_for(i) == "NV":
            p = f.parent(i).centroid
            assert f.base.fit(p.y, p.x) == fit
        if d["footprint"]["distance_m"] <= 20000 or f.state_for(i) == "ID":
            assert set(x["lots"]) == set(d["review"]["lots"])
            assert all("irs" in r for r in d["review"]["lots"].values())
        assert not {"score", "tier", "claim", "assessment"} & d.keys()


def test_guards(tmp_path, monkeypatch):
    monkeypatch.setattr(f.h, "W", tmp_path)
    w = f.h.folder(306)
    for edit in [dict(n=5), dict(r2=0.3999999), dict(floor_m=None)]:
        f.save(w / "fit", dict(site(306)["fit"], **edit))
        with pytest.raises(ValueError, match="no_R0_floor"):
            f.gate(306)
    f.save(w / "fit", site(306)["fit"])
    f.save(w / "footprint", dict(inside=False, distance_m=5))
    with pytest.raises(FileNotFoundError):
        f.gate(306)
    f.save(w / "review", site(306)["review"])
    with pytest.raises(ValueError, match="resort"):
        f.gate(306)
    assert f.verdict(dict(inside=False, distance_m=5.0001), {}) == "unresolved"
    assert f.verdict(dict(inside=True, distance_m=0), {}).startswith("not a lead")
    assert f.verdict(
        dict(inside=False, distance_m=6), dict(lots={"x": dict(irs="exact name")})
    ).startswith("not a lead")
    for source in ["sma", "pad"]:
        depths = {"a": {source: dict(depth_m=5)}, "b": {source: dict(depth_m=5.0001)}}
        assert f.last.prev.clear("a", depths) and not f.last.prev.clear("a+b", depths)
    assert (
        f.h.best({"a": {"assessment": "pass"}, "a+b": {"assessment": "steep terrain review"}}, "a")
        == "a"
    )


def test_exact_lidar_bounds():
    for i, counts in [
        (277, dict(boundary_review=49, pending_lidar=3)),
        (306, dict(pending_lidar=12, reserve=5)),
    ]:
        d = site(i)
        assert Counter(r["status"] for r in d["layouts"].values()) == counts
        assert f.n.key(f.R[i]["lots"]) in d["layouts"]
        for key, r in d["layouts"].items():
            assert set(key.split("+")) <= set(d["depths"]) and f.qualified(r["fit"])
            assert len(r["getting_there_km"]) == 7 and 1 <= len(key.split("+")) <= 5
            assert not {"assessment", "score", "tier", "claim"} & r.keys()
            assert f.last.prev.clear(key, d["depths"]) == (r["status"] != "boundary_review")
            if r["status"] == "pending_lidar":
                assert r["source"].endswith(" · " + key)
                assert r["missing_at_least"] <= r["missing"] <= r["required"]
                assert r["missing_at_least"] * 100 > r["required"]
            for j in key.split("+"):
                lot = d["ledger"][j]
                assert lot["footprint"]["distance_m"] > 5 and lot["block"] is not None


def test_contacts():
    assert D["same_state"]["273+296"]["connected"]
    assert len(D["grant"]["layouts"]) == 15
    assert all(x["fit"]["n"] == 5 for x in D["grant"]["layouts"].values())
    assert len(D["outside_scope"]["links"]) == 2
    assert not any(r["connected"] for k, r in D["same_state"].items() if k != "273+296")


def test_privacy_and_budget():
    for p in [*f.OUT.glob("*.json"), f.e.DOC / "rank64.json"]:
        safe(f.read(p))
    for i in f.WA:
        for x in site(i)["ledger"].values():
            assert set(x) <= {
                "block",
                "classification",
                "contacts",
                "improved",
                "high_value",
                "irs",
                "subdivision",
                "footprint",
            }
    rows = [x for r in M["runs"].values() for x in r["requests"]]
    assert sum(r["bytes"] for r in rows) == M["total_bytes"] <= 2**31
    assert min(min(x["before"], x["after"]) for x in rows) >= 5 * 2**30
    assert len(M["tiles"]) == 3 and all(x["native"] == x["verified"] for x in M["tiles"].values())
    assert len(M["irs_counts"]) == 5 and all(M["irs_counts"].values())
