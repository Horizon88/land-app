from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_floor57 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")


def site(i):
    return S[f.R[i]["id"]]


def test_scope_and_centroids():
    assert set(f.R) == {
        21,
        91,
        95,
        100,
        103,
        104,
        105,
        106,
        107,
        109,
        110,
        114,
        115,
        116,
        117,
        124,
        126,
        130,
    }
    assert set(S) == {x["id"] for x in f.R.values()}
    assert {i for i in f.R if i != 21 and site(i)["fit"]["floor_m"] is not None} == set(f.TARGET)
    for i in f.R:
        s = site(i)
        assert len(s["getting_there_km"]) == 7
        if i == 21:
            continue
        fit = s["fit"]
        p = f.polygon(i).centroid
        assert (p.y, p.x) == (fit["lat"], fit["lon"])
        assert len(fit["stations"]) == fit["n"]
        assert all(
            r["station"].endswith(":SNTL") and r["ghcn"].startswith("USS") for r in fit["stations"]
        )
        if fit["n"] < 6 or fit["r2"] < 0.4:
            assert s["outcome"] == "no_R0_floor" and "grid" not in s and fit["floor_m"] is None
        else:
            assert s["before"] and s["layouts"] and s["contacts"]


def test_seed_vs_site():
    s = site(21)
    a, b = s["published"], s["centroid"]
    assert (a["n"], a["r2"], a["floor_m"]) == (6, 0.9482581931856949, 1319.7895291099082)
    assert a["station_752_km"] < 60 < b["station_752_km"]
    assert {x["station"] for x in a["stations"]} - {x["station"] for x in b["stations"]} == {
        "752:ID:SNTL"
    }
    assert b["n"] == 5 and b["floor_m"] is None
    assert s["outcome"] == "floor_provenance_review"
    assert s["return_m"] == 148.89697265625 and s["margin_m"] == -1.10302734375
    assert "grid" not in s


def test_preflight(monkeypatch, tmp_path):
    monkeypatch.setattr(f.h, "W", tmp_path)
    for i in f.BONNER:
        with pytest.raises(ValueError, match="rule10_unresolved"):
            f.acquire(i)
    for i in (107, 114, 130):
        f.save(f.h.folder(i) / "fit", site(i)["fit"])
        with pytest.raises(ValueError, match="no_R0_floor"):
            f.acquire(i)
    with pytest.raises(ValueError, match="no_R0_floor"):
        f.save(f.h.folder(95) / "fit", dict(site(95)["fit"], n=5))
        f.acquire(95)


def test_cross_site():
    cross = f.read(f.OUT / "cross.json")
    assert len(cross["lots"]) == 8 and len(cross["links"]) == 28
    assert cross["measurement_crs"] == "EPSG:32611"
    assert all(x["fit"]["floor_m"] is None for x in cross["combined"].values())
    edge = cross["links"]["RP59N02W080002A+RP59N02W090001A"]
    assert edge["same_block"] and edge["shared_m"] > 0 and edge["handoff"]
    sliver = cross["links"]["RP59N02W040001A+RP59N02W090001A"]
    assert 0 < sliver["depth_m"] < 5 and not sliver["same_block"] and sliver["handoff"]
    for s in S.values():
        for k in s.get("layouts", {}):
            assert not set(k.split("+")) & set(cross["lots"])
            assert set(k.split("+")) & set(s["parents"])


def test_identity_privacy_reuse():
    src = f.read(f.OUT / "sources.json")
    assert src["tiles"] and all(t["native"] == t["verified"] for t in src["tiles"].values())
    for r in src["runs"].values():
        assert r["bytes"] == sum(x["bytes"] for x in r["requests"])
        assert r["bytes"] + r["window_reservation"] <= 2**31
        assert min(min(v["before"], v["after"]) for v in r["requests"]) >= 5 * 2**30
    for file in [*f.OUT.glob("*.json"), f.e.DOC / "floor57.json"]:
        safe(f.read(file))
    old = {
        k: v
        for d in f.read(f.h.OUT / "sites.json").values()
        for k, v in d.get("layouts", {}).items()
        if v["status"] == "measured"
    }
    reused = 0
    for i in f.TARGET:
        s = site(i)
        for c in s["contacts"].values():
            assert set(c) == {"block", "classification", "contacts", "reason"}
        for k, v in s["layouts"].items():
            assert len(v["getting_there_km"]) == 7
            if k in old:
                reused += 1
                assert v["source"].endswith(k) and old[k] == {
                    key: x for key, x in v.items() if key != "source"
                }
    assert reused == 3
    assert (
        f.h.best({"p": {"assessment": "pass"}, "p+x": {"assessment": "steep terrain review"}}, "p")
        == "p"
    )


def test_card_text():
    assert f.read(f.e.DOC / "floor57.json") == {x["id"]: f.lines(i, site(i)) for i, x in f.R.items()}
