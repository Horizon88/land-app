import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_inland as h
from check_snowrecon_story import safe

sites = h.read(h.OUT / "sites.json")
sources = h.read(h.OUT / "sources.json")


def site(i):
    return sites[h.R[i]["id"]]


def test_scope_and_privacy():
    assert set(h.R) == {21, 25, 29, 30, 53, 59, 64, 65, 66, 68, 69}
    assert set(sites) == set(h.read(h.e.DOC / "inland.json")) == {v["id"] for v in h.R.values()}
    for f in [*h.OUT.glob("*.json"), h.e.DOC / "inland.json"]:
        safe(h.read(f))
    for d in sites.values():
        assert d["before"] and d["outcome"] and len(d["getting_there_km"]) == 7
        assert set(d["parents"]) <= set(d["contacts"])
        for v in d["contacts"].values():
            assert set(v) == {"block", "classification", "contacts", "reason"}
            assert v["block"] is None or isinstance(v["block"], int)
            assert v["reason"]
        for key, r in d.get("layouts", {}).items():
            assert len(key.split("+")) <= 5 and len(r["getting_there_km"]) == 7
            if r.get("missing"):
                assert r["status"] == "pending_lidar" and "assessment" not in r


def test_kootenai_source_and_exact_parent():
    s = site(21)
    assert s["grid"]["sha256"] == h.read(h.OLD / "21.windows.json")["sha256"]
    old = h.read(h.OLD / "21.diagnostic.json")
    assert s["best"] == old["lots"] == s["root"]
    assert s["layouts"][s["root"]]["assessment"] == "discretion"
    assert max(r.get("return_m", 0) for r in s["layouts"].values()) == 148.89697265625
    assert len(s["contacts"]) == 14
    for r in s["layouts"].values():
        if r["status"] == "measured":
            assert r["fit"] == old["result"]["fit"]
    assert (
        h.best({"p": {"assessment": "pass"}, "p+x": {"assessment": "steep terrain review"}}, "p") == "p"
    )


def test_avoid():
    s = site(25)
    c = s["coverage"]
    assert len(c["layouts"]) == 92 and len(c["lots"]) == 8
    assert c["layouts"][s["root"]]["coverage"]["easement_label"] == "near_total"
    assert s["minimum_pct"] == min(v["coverage"]["percentage"] for v in c["layouts"].values()) >= 5
    for v in [*c["lots"].values(), *(x["coverage"] for x in c["layouts"].values())]:
        assert set(v["checked_layers"]) == {"PAD-US", "MT", "NCED"}
        assert v["percentage"] == max(x["pct"] for x in v["checked_layers"].values())


def test_independent_boundary_decisions():
    for i in (29, 30):
        assert site(i)["outcome"] == "boundary_review"
        for v in site(i)["overlaps"].values():
            assert (v["status"] == "boundary_review") == (max(v["depth_m"], v["width_m"]) > 5)
        assert site(i)["overlaps"]["BLM SMA"]["status"] == "strip"
        assert site(i)["overlaps"]["PAD-US"]["status"] == "boundary_review"


def test_exclusions_before_acquisition(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "W", tmp_path)
    for i in (59, 64, 68):
        d = site(i)
        assert d["rule10"]["status"] == "rule10_unresolved" and "grid" not in d
        monkeypatch.setattr(h, "block_review", lambda rank: d["rule10"])
        with pytest.raises(ValueError, match="rule10"):
            h.surface(i, {})
    h.save(h.folder(30) / "floor", site(30)["fit"])
    with pytest.raises(ValueError, match="no_R0_floor"):
        h.surface(30, {})
    for i in (53, 65, 66, 69):
        assert site(i)["fit"]["n"] >= 6 and site(i)["fit"]["r2"] >= 0.4
    assert site(69)["layouts"][site(69)["root"]]["source"] == "data/snowrecon_us_lidar_pending_west.json"


def test_disk_and_identity():
    for t in sources["tiles"].values():
        assert t["native"] == t["verified"]
    for r in sources["runs"].values():
        assert r["bytes"] == sum(x["bytes"] for x in r["requests"])
        assert r["bytes"] + r["window_reservation"] <= 2**31
        assert min(min(x["before"], x["after"]) for x in r["requests"]) >= 5 * 2**30


def test_effective_lines_and_handoff():
    cards = h.read(h.e.DOC / "inland.json")
    assert cards == {v["id"]: h.lines(i, site(i)) for i, v in h.R.items()}
    handoff = h.read(h.OUT / "handoff.json")
    for i in h.R:
        s = site(i)
        for k, r in s.get("coverage", s).get("layouts", {}).items():
            if set(k.split("+")) - set(s["parents"]):
                assert handoff[k]["getting_there_km"] == r["getting_there_km"]
    assert site(53)["layouts"][site(53)["root"]]["missing"] == 1461103
    assert site(66)["layouts"][site(66)["root"]]["missing"] == 5140754
