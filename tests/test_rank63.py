from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank63 as f
from check_snowrecon_story import safe

S = f.read(f.OUT / "sites.json")
C = f.read(f.e.DOC / "rank63.json")
M = f.read(f.OUT / "sources.json")
H = f.read(f.OUT / "handoff.json")


def test_adams_hold():
    a = S[f.A]
    assert set(a["layouts"]) == {f.PAIR, f.TRIPLE}
    assert a["rule10"].startswith("unresolved") and a["rule10"] in C[f.A][0]
    assert H["UsaD"]["status"] == "hold" and "No promotion" in C[f.A][0]
    for k, r in a["layouts"].items():
        q = r["rule7"]
        assert q["status"] == "checked" and q["recorded_title"] == q["sale_status"] == "unknown"
        assert q["max_pct"] == max(q["easements"][x]["pct"] for x in ["nced", "pad"])
        assert q["label"] == "not_verifiable" and q["mailing_blocks"] == 1
        chain = q["approach"]
        assert chain["total_m"] == pytest.approx(sum(x["length_m"] for x in chain["crossings"]))
        assert chain["legal"] == chain["winter"] == "unknown"
        assert r["getting_there_km"] == f.OLD["travel_check"][k]
        assert r["exposure"] == f.OLD["layouts"][k]["exposure"]
        assert r["source"].endswith(k) and "tier" not in r
    assert len(list(f.OUT.glob("adams*.md"))) == 1


def test_no_second_probe(monkeypatch, tmp_path):
    records = [x for x in M["runs"]["pages"]["requests"] if x["url"] == f.SOS]
    assert len(records) == 1 and records[0]["challenge"] and not records[0]["search_form"]
    monkeypatch.setattr(f.h, "W", tmp_path)
    monkeypatch.setattr(f.nw, "guard", lambda: 10**10)
    monkeypatch.setattr(f.requests, "get", lambda *a, **kw: pytest.fail("second attempt"))
    with pytest.raises(FileExistsError):
        f.probe(f.SOS)
    assert f.outcome(dict(inside=False)).startswith("unresolved")
    assert f.outcome(dict(inside=True)).startswith("not a lead")


def test_floor_first(monkeypatch, tmp_path):
    monkeypatch.setattr(f.h, "W", tmp_path)
    assert set(S) == set(C) == {r["id"] for r in f.R.values()} and len(S) == 24
    for i, x in f.R.items():
        d = S[x["id"]]
        assert len(d["getting_there_km"]) == 7
        if i == 157:
            continue
        fit = d["fit"]
        assert d["rule10"] in " ".join(C[x["id"]])
        assert fit["n"] == len(fit["stations"]) and "r2" in fit
        w = f.h.folder(i)
        f.save(w / "fit", fit)
        if i != 259:
            assert fit["n"] < 6 or fit["r2"] < 0.4
            assert d["outcome"] == "no_R0_floor" and "layouts" not in d
            with pytest.raises(ValueError, match="no_R0_floor"):
                f.gate(i)
            continue
        f.save(w / "footprint", d["footprint"])
        f.gate(i)
        k = f.n.key(x["lots"])
        assert list(d["layouts"]) == [k] and f.prev.clear(k, d["depths"])
        assert d["prior_claim"] == f.read(f.e.D / "snowrecon_us_lidar_claims.json")[k]
        r = d["layouts"][k]
        assert r["missing"] == 0 and r["margin_m"] == r["return_m"] - 150 == -83.0531005859375
        assert len(d["ledger"]["ledger"]) == 10
        f.save(w / "fit", dict(fit, r2=0.399999))
        with pytest.raises(ValueError, match="no_R0_floor"):
            f.gate(i)
    a = H["adjacency"]
    assert not a["missing"] and len(a["links"]) == 35
    assert sorted(x["connected"] for x in a["links"].values() if x["handoff"]) == [False, True]


def test_meter_privacy():
    for p in [*f.OUT.glob("*.json"), f.e.DOC / "rank63.json"]:
        safe(f.read(p))
    rows = [x for r in M["runs"].values() for x in r["requests"]]
    assert (
        sum(x["bytes"] for x in rows) + sum(M["additional_bytes"].values()) == M["total_bytes"] <= 2**31
    )
    assert min(min(x["before"], x["after"]) for x in rows) >= 5 * 2**30
    assert len(M["tiles"]) == 4 and all(x["native"] == x["verified"] for x in M["tiles"].values())
