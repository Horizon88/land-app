from pathlib import Path
import sys
from collections import Counter
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank66 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")
C = f.read(f.e.DOC / "rank66.json")
M = f.read(f.OUT / "sources.json")
K = f.read(f.OUT / "klickitat.json")


def site(i):
    return S[f.R[i]["id"]]


def test_klickitat():
    assert set(K["depths"]) == set(f.K["depths"]) and K["grid"] == f.K["grid"]
    for k, d in K["depths"].items():
        assert set(d) == {"pad", "sma", "wa"}
        assert all(f.K["depths"][k][j] == d[j] for j in ["pad", "sma"])
    for layer in ["pad", "sma", "wa"]:
        d = {"a": {layer: dict(depth_m=5)}, "b": {layer: dict(depth_m=5.000001)}}
        assert f.last.prev.clear("a", d) and not f.last.prev.clear("a+b", d)
    assert all(f.last.prev.clear(k, K["depths"]) for k in K["layouts"])
    assert Counter(r["status"] for r in K["layouts"].values()) == {"measured": 1, "pending_lidar": 7}
    assert K["layouts"]["03113011000100"]["margin_m"] == -130.536376953125
    t = K["trimmed"]
    assert t["label"] == "trimmed_footprint (requires survey)" and t["missing"] == 1320679
    assert not {"assessment", "claim", "tier", "pass"} & t.keys()
    assert K["status"] == "no_no_overlap_layout_clears"


def test_no_second_retry(tmp_path, monkeypatch):
    c = f.read(f.OUT / "chelan.json")
    assert c["attempts"] == 2 and c["retries"] == 1 and len(c["dates"]) == 2
    assert len(c["sites"]) == 5 and len(M["runs"]["chelan"]["requests"]) == 1
    monkeypatch.setattr(f, "W", tmp_path)
    monkeypatch.setattr(f.nw, "fetch", lambda *a: pytest.fail("extra retry"))
    with pytest.raises(FileExistsError):
        f.retry()


def test_scope_and_rule10():
    assert len(S) == 39 and set(S) == {r["id"] for r in f.R.values()}
    assert not {350, 375}.intersection(f.R)
    assert set(C) == set(S) | {f.old.R[i]["id"] for i in [277] + f.CHELAN}
    for i, x in f.R.items():
        d = site(i)
        fit = d["fit"]
        assert fit["n"] == len(fit["stations"]) and "r2" in fit
        assert all(r["ghcn"].startswith("USS") for r in fit["stations"])
        assert f.old.qualified(fit) == (i in f.FLOOR) == ("layouts" in d)
        assert len(d["getting_there_km"]) == 7
        if f.state_for(i) == "NV":
            p = f.parent(i).centroid
            assert f.base.fit(p.y, p.x) == fit
        if i == 339 or d["footprint"]["distance_m"] <= 20000:
            assert set(d["review"]["lots"]) == set(x["lots"])
            assert all("irs" in a for a in d["review"]["lots"].values())
        assert d["rule10"] in " ".join(C[x["id"]])
    assert list(S)[-1] == f.R[384]["id"]
    assert all(x["inside"] for x in site(384)["lot_footprints"].values())
    assert site(384)["rule10"].startswith("not a lead")
    assert all(site(i)["rule10"] == "unresolved" for i in f.R if i != 384)


def test_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(f.h, "W", tmp_path)
    w = f.h.folder(332)
    for edit in [dict(n=5), dict(r2=0.399999), dict(floor_m=None)]:
        f.save(w / "fit", dict(site(332)["fit"], **edit))
        with pytest.raises(ValueError, match="no_R0_floor"):
            f.check(332)
    f.save(w / "fit", site(332)["fit"])
    with pytest.raises(FileNotFoundError):
        f.check(332)
    f.save(w / "review", site(332)["review"])
    f.save(w / "footprint", dict(inside=False, distance_m=5))
    with pytest.raises(ValueError, match="resort"):
        f.check(332)
    assert f.old.verdict(dict(inside=False, distance_m=5.001), {}) == "unresolved"
    assert (
        f.h.best({"a": {"assessment": "pass"}, "a+b": {"assessment": "steep terrain review"}}, "a")
        == "a"
    )


def test_measured_sets():
    claims = f.read(f.e.D / "snowrecon_us_lidar_claims.json")
    for i in f.FLOOR:
        d = site(i)
        assert f.n.key(f.R[i]["lots"]) in d["layouts"]
        for k, r in d["layouts"].items():
            if i == 362:
                fit = r["fit"]
                assert f.base.fit(fit["lat"], fit["lon"]) == fit
            assert len(r["getting_there_km"]) == 7 and len(k.split("+")) <= 5
            assert not {"claim", "tier", "score"} & r.keys()
            assert r.get("prior_claim") == claims.get(k)
            if r["status"] == "boundary_review":
                assert not f.last.prev.clear(k, d["depths"])
            if r["status"] == "measured":
                assert f.last.prev.clear(k, d["depths"]) and r["missing"] == 0
                assert r["source"].endswith(" · " + k) and f.old.qualified(r["fit"])
                assert r["margin_m"] == r["return_m"] - 150
                assert "exposure" in r and "routes" in r
    assert site(347)["point_clouds"] == dict(count=59, projects=["OR_Western_D23"])
    a = f.read(f.OUT / "adjacency.json")
    assert a["same_state"]["358+399"]["connected"]
    assert (
        len(a["lake"]["layouts"]) == 15
        and max(r["fit"]["n"] for r in a["lake"]["layouts"].values()) == 1
    )


def test_privacy_meter():
    for p in [*f.OUT.glob("*.json"), f.e.DOC / "rank66.json"]:
        safe(f.read(p))
    for i in f.FLOOR:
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
                "resort_flag",
            }
    rows = [x for r in M["runs"].values() for x in r["requests"]]
    assert sum(x["bytes"] for x in rows) == sum(M["bytes_per_run"].values())
    assert max(M["bytes_per_run"].values()) <= 2**31
    assert min(min(x["before"], x["after"]) for x in rows) >= 5 * 2**30
    assert all(r["native"] == r["verified"] for r in M["tiles"].values())
    assert len(M["irs_counts"]) == 6 and all(M["irs_counts"].values())
