from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank61 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")
a = S[f.A]


def site(i):
    return S[f.R[i]["id"]]


def test_exact_only():
    assert f.match([("a", None)], [("ab", None)]) == "incomplete"
    assert f.match([("a", None)], [("a", None)]) == "exact name"
    unit = ("line", "town", "state", "zip")
    assert f.match([("a", unit)], [("b", unit)]) == "full mailing tuple"
    assert f.match([("a", unit)], [("b", ("line", "town", "state", "other"))]) == "no match"
    assert f.address("", None, None, None) is None
    assert f.screen_result(dict(inside=True)).startswith("not a lead")
    assert f.screen_result(dict(inside=False)).startswith("unresolved")
    assert f.screen_result(dict(inside=False, irs="full mailing tuple")).startswith("not a lead")
    assert not f.same_block(["x", "y"], {"x": {"block": 1}, "y": {"block": 2}})
    assert not f.same_block(["x"], {"x": {"block": None}})


def test_adams_guard(monkeypatch, tmp_path):
    monkeypatch.setattr(f.h, "W", tmp_path)
    with pytest.raises(FileNotFoundError):
        f.evaluate(157)
    f.save(f.h.folder(157) / "screen", {"lots": {f.TRIPLE.split("+")[0]: {"inside": True}}})
    with pytest.raises(ValueError, match="resort"):
        f.adams_gate()
    assert f.read(f.OUT / "handoff.json")["UsaD"] == []
    assert a["rule10"]["buffer_m"] == 25 and a["rule10"]["irs_selected"] > 0
    assert f.same_block(f.TRIPLE.split("+") + ["RP17N02E102400"], a["rule10"]["lots"])
    assert all(
        x["reference"] == x["irs"] == "no match" and not x["inside"]
        for x in a["rule10"]["lots"].values()
    )
    for k in (f.PAIR, f.TRIPLE):
        r = a["layouts"][k]
        assert (
            a["travel_check"][k] == r["getting_there_km"] == f.OLD[f.A]["layouts"][k]["getting_there_km"]
        )
        assert (
            r["return_m"] == 170.1595458984375
            and r["routes"]["cat"]["clear"]
            and r["routes"]["return"]["clear"]
        )
        assert r["exposure"]["avalanche_exposure"]["area_m2"] == 200
    assert (
        f.h.best({"p": {"assessment": "pass"}, "p+x": {"assessment": "steep terrain review"}}, "p")
        == "p"
    )


def test_holds():
    assert len(a["removals"]) == 80
    assert sum(len(site(i)["removals"]) for i in (95, 103, 109, 124)) == 25
    for i in (95, 103, 109, 124, 157):
        d = site(i)
        for k, x in d["removals"].items():
            assert not f.prev.clear(k, d["depths"])
            if x["status"] != "connected":
                continue
            j = x["key"]
            r = d["layouts"][j]
            assert set(j.split("+")) < set(k.split("+")) and f.prev.clear(j, d["depths"])
            assert r["status"] == "measured" and r["fit"]["floor_m"] == d["fit"]["floor_m"]
            assert r["source"].endswith(" · " + j)
            assert r["margin_m"] == r["return_m"] - 150
    for source in ("idl", "sma", "pad"):
        depths = {"a": {source: {"depth_m": 5}}, "b": {source: {"depth_m": 5.00001}}}
        assert f.prev.clear("a", depths) and not f.prev.clear("a+b", depths)


def test_scope_floor(monkeypatch, tmp_path):
    monkeypatch.setattr(f.h, "W", tmp_path)
    assert set(f.R) == {
        95,
        103,
        109,
        124,
        157,
        171,
        172,
        173,
        178,
        180,
        183,
        184,
        187,
        188,
        192,
        195,
        196,
        197,
        198,
        199,
        200,
        201,
        202,
        209,
        210,
    }
    assert set(S) == {x["id"] for x in f.R.values()}
    for i in f.R:
        d = site(i)
        assert len(d["getting_there_km"]) == 7
        for r in d.get("layouts", {}).values():
            assert len(r["getting_there_km"]) == 7 and r.get("assessment") != "pass"
        if i <= 170:
            continue
        fit = d["fit"]
        p = f.parent(i).centroid
        assert (fit["lon"], fit["lat"]) == (p.x, p.y)
        assert fit["n"] == len(fit["stations"])
        assert all(
            x["ghcn"].startswith("USS") and x["station"].endswith(":SNTL") for x in fit["stations"]
        )
        if i in f.WA:
            assert fit["n"] >= 6 and fit["r2"] >= 0.4 and d["ledger"] and d["layouts"]
        else:
            assert d["outcome"] == "no_R0_floor" and not fit["floor_m"] and "grid" not in d
            f.save(f.h.folder(i) / "fit", fit)
            with pytest.raises(ValueError, match="no_R0_floor"):
                f.gate(i)
            f.save(f.h.folder(i) / "fit", site(178)["fit"])
            with pytest.raises(ValueError, match="rule10_unresolved"):
                f.gate(i)


def test_privacy_meter():
    for p in [*f.OUT.glob("*.json"), f.e.DOC / "rank61.json"]:
        safe(f.read(p))
    for k, rows in a["ledger"].items():
        for r in rows:
            assert set(r) == {"block", "classification", "contacts", "improved", "high_value"}
    s = f.read(f.OUT / "sources.json")
    for r in s["runs"].values():
        assert sum(x["bytes"] for x in r["requests"]) + r["windows"] <= 2**31
        assert min(min(x["before"], x["after"]) for x in r["requests"]) >= 5 * 2**30
    assert len(s["tiles"]) == 3 and all(x["native"] == x["verified"] for x in s["tiles"].values())
