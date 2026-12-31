import sys, gzip, json
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rank_nw as a
from check_snowrecon_story import safe


def test_scope_and_prior():
    d = a.read(a.OUT / "sites.json")
    assert set(d) == {"MT-O129", "MT-O174", "MT-O176", a.WA, "MT-O101", "MT-O78", "MT-O50"}
    assert [r["rank"] for r in a.RANK] == [10, 12, 15, 16, 17, 18, 20]
    claims = a.read(a.e.D / "snowrecon_us_lidar_claims.json")
    with gzip.open(a.e.DOC / "owner-blocks/west/wa/ledger.json.gz") as f:
        old = next(x for x in json.load(f)["clusters"] if x["key"] == "WA-Snohomish-27082500100100")
    wa = d[a.WA]
    assert set(old["lots"][wa["ledger"]["root"]]["neighbours"]) <= set(wa["ledger"]["contacts"])
    assert old["key"] in wa["before"]["contacts"]
    assert wa["ledger"]["status"].startswith("pending_retry")
    assert (
        a.read(a.e.D / "snowrecon_us_or_blocks_lidar.json")["records"]["OBW-WA-4236CE321E7F41CF"][
            "lidar_check"
        ]["reason"]
        == "incomplete coverage"
    )
    for site in d.values():
        for key, r in site["layouts"].items():
            assert key not in claims or claims[key]["status"] == "no_lidar"
            assert not {"score", "tier", "claim"} & r.keys()
            assert r["missing"] == 0 and r["required"] > 0
            assert r["margin_m"] == r["return_m"] - 150
            assert len(r["getting_there_km"]) == 7
            if r["fit"]["floor_m"] is None:
                assert r["status"] == "pending_floor" and "assessment" not in r
            assert "avalanche_exposure" in r["exposure"]
        assert site["best"] in site["layouts"]
        for r in site["details"].values():
            if r["high"]:
                assert r["high"]["distance_m"] <= 5
        for rec in site["ledger"]["contacts"].values():
            assert set(rec) <= {"block", "type", "reason", "boundary", "parts"}
            if rec["type"] == "corner":
                assert not rec["boundary"]["connected"]
            if rec["reason"] == "disconnected whole parcel":
                assert rec["parts"] > 1


def test_contact_and_steep():
    box = a.sh.box
    q = box(0, 0, 100, 100)
    assert not a.contact(q, box(100, 100, 200, 200))["connected"]
    for depth in [4, 5, 6]:
        c = a.contact(q, box(100 - depth, 0, 200 - depth, 100))
        assert abs(c["depth_m"] - depth) < 0.00001
        assert c["connected"] == (depth <= 5)
    assert (
        a.choose({"p": {"assessment": "pass"}, "p+x": {"assessment": "steep terrain review"}}, "p", {})
        == "p"
    )


def test_disk_and_identity(monkeypatch):
    sources = a.read(a.OUT / "sources.json")
    for name, run in sources["runs"].items():
        assert run["bytes"] == sum(v["bytes"] for v in run["requests"]) <= 2**31
        assert min(min(r["before"], r["after"]) for r in run["requests"]) >= 5 * 2**30
    for t in sources["tiles"].values():
        assert t["native"] == t["verified"]
    monkeypatch.setattr(a.subprocess, "check_output", lambda *x, **kw: "root 9 8 5242879")
    with pytest.raises(RuntimeError, match="disk guard"):
        a.guard()


def test_scoped_privacy():
    for file in [*a.OUT.glob("*.json"), a.e.DOC / "rank-nw.json"]:
        safe(a.read(file))
