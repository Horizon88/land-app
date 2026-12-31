from pathlib import Path
import sys
from collections import Counter
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank68 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")
C = f.read(f.e.DOC / "rank68.json")
M = f.read(f.OUT / "sources.json")


def site(i):
    return S[f.R[i]["id"]]


def test_scope_and_floors():
    assert len(S) == 53 and set(S) == set(C) == {x["id"] for x in f.R.values()}
    assert not set(f.R) & {445, 460, 484, 491, 520}
    for i in f.R:
        d = site(i)
        fit = d["fit"]
        assert f.base.fit(fit["lat"], fit["lon"]) == fit
        assert all(x["ghcn"].startswith("USS") for x in fit["stations"])
        assert f.old.qualified(fit) == (i in f.FLOOR) == ("layouts" in d)
        assert len(d["getting_there_km"]) == 7
        if d["footprint"]["distance_m"] <= 20000 or i in f.FLOOR:
            assert set(d["review"]["lots"]) == set(f.R[i]["lots"])
            assert all("irs" in r for r in d["review"]["lots"].values())
        assert d["rule10"] in " ".join(C[f.R[i]["id"]])
    assert list(S)[-1] == f.R[459]["id"]
    assert site(459)["rule10"].startswith("not a lead")
    assert all(r["inside"] for r in site(459)["lot_footprints"].values())
    assert all(site(i)["rule10"] == "unresolved" for i in f.R if i != 459)


def test_blocks():
    for i in f.OB:
        assert site(i)["prior"] == f.ledger(i)
        assert set(site(i)["prior"]["exact"]) == set(f.R[i]["lots"])
    assert site(451)["layouts"][site(451)["best"]]["margin_m"] == -41.1837158203125
    wa = site(478)
    assert wa["point_clouds"] == dict(total=57, projects=["ARRA_WA_PIERCECO_2010"])
    assert not any("ARRA_WA_PIERCECO_2010" in x for x in wa["controls"])
    assert all(x["required"] == x["missing"] for x in wa["layouts"].values())
    assert wa["layouts"][wa["best"]]["missing"] == 5232016


def test_clusters_and_bounds():
    a = f.read(f.OUT / "adjacency.json")
    assert len(a["pairs"]) == 594
    assert (
        set(a["clusters"])
        == {k for k, r in a["pairs"].items() if r["gap_m"] == 0}
        == {"442+468", "444+499", "457+458"}
    )
    for key, c in a["clusters"].items():
        assert len(c["layouts"]) == 15
        assert not f.old.qualified(a["pairs"][key]["fit"])
        for row in c["layouts"].values():
            fit = row["fit"]
            assert f.base.fit(fit["lat"], fit["lon"]) == fit and not f.old.qualified(fit)
    for i in [449, 483, 496]:
        for row in site(i)["layouts"].values():
            if row["status"] == "pending_lidar":
                assert row["missing_at_least"] * 100 > row["required"]
    for layer in ["pad", "sma", "state_land"]:
        d = {"a": {layer: dict(depth_m=5)}, "b": {layer: dict(depth_m=5.000001)}}
        assert f.prev.last.prev.clear("a", d) and not f.prev.last.prev.clear("a+b", d)


def test_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(f.prev, "R", f.R)
    monkeypatch.setattr(f.h, "W", tmp_path)
    w = f.h.folder(451)
    for edit in [dict(n=5), dict(r2=0.399999), dict(floor_m=None)]:
        f.save(w / "fit", dict(site(451)["fit"], **edit))
        with pytest.raises(ValueError, match="no_R0_floor"):
            f.prev.check(451)
    f.save(w / "fit", site(451)["fit"])
    with pytest.raises(FileNotFoundError):
        f.prev.check(451)
    f.save(w / "review", site(451)["review"])
    f.save(w / "footprint", dict(inside=False, distance_m=5))
    with pytest.raises(ValueError, match="resort"):
        f.prev.check(451)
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
            fit = r["fit"]
            assert f.base.fit(fit["lat"], fit["lon"]) == fit
            if k == f.n.key(f.R[i]["lots"]):
                assert fit == d["fit"]
            if r["status"] == "measured":
                assert all(not d["ledger"][j]["footprint"]["inside"] for j in k.split("+"))
            assert len(r["getting_there_km"]) == 7 and len(k.split("+")) <= 5
            assert not {"claim", "tier", "score"} & r.keys()
            assert r.get("prior_claim") == claims.get(k)
            if r["status"] == "boundary_review":
                assert not f.prev.last.prev.clear(k, d["depths"])
            if r["status"] == "measured":
                assert f.prev.last.prev.clear(k, d["depths"]) and r["missing"] == 0
                assert r["source"].endswith(" · " + k) and f.old.qualified(r["fit"])
                assert r["margin_m"] == r["return_m"] - 150
                assert "exposure" in r and "routes" in r
    assert Counter(
        r.get("assessment", r["status"]) for i in f.FLOOR for r in site(i)["layouts"].values()
    ) == dict(reserve=38, fail=33, pending_lidar=26, boundary_review=5)


def test_privacy_meter():
    for p in [*f.OUT.glob("*.json"), f.e.DOC / "rank68.json"]:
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
    assert len(M["irs_counts"]) == 3 and all(M["irs_counts"].values())
