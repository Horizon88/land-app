import gzip, json, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_wa_ranks as w
from check_snowrecon_story import safe

sites = w.read(w.OUT / "sites.json")
sources = w.read(w.OUT / "sources.json")


def test_three_ranks_and_adjoining_ledger():
    ranking = w.read(w.OUT / "ranking.json")
    assert ranking["sha"].startswith("b9b95575")
    assert [r["rank"] for r in ranking["sites"]] == [12, 31, 33]
    assert set(sites) == {r["id"] for r in ranking["sites"]} == set(w.PARENTS)
    with gzip.open(w.e.DOC / "owner-blocks/west/wa/ledger.json.gz") as f:
        clusters = {c["key"]: c for c in json.load(f)["clusters"]}
    for uid, d in sites.items():
        root = d["ledger"]["root"]
        contacts = d["ledger"]["contacts"]
        old = clusters["WA-" + w.PARENTS[uid]["county"] + "-" + root]
        assert set(old["lots"][root]["neighbours"]) <= set(contacts)
        assert all(
            set(x) == {"boundary", "block", "type", "classification", "reason"}
            and x["block"] is None
            and x["classification"] == "unknown"
            for x in contacts.values()
        )
        edges = {k for k, x in contacts.items() if x["type"] == "edge"}
        import itertools

        assert set(d["layouts"]) == {
            w.n.key([root, *combo]) for size in range(5) for combo in itertools.combinations(edges, size)
        }
        for k, r in d["layouts"].items():
            assert w.valid(r["fit"]) and len(r["getting_there_km"]) == 7
            if k != root:
                assert r["ownership"] == "ownership_unverified"
            if uid == w.S:
                assert r["return_m"] == 139.5 and r["margin_m"] == -10.5 and r["assessment"] == "fail"
            else:
                assert r["status"] == "pending_lidar" and r["missing"] > 0 and "assessment" not in r
    assert len(w.read(w.OUT / "handoff.json")) == 75


def test_exact_reuse_and_identity():
    s = sites[w.S]
    root = s["ledger"]["root"]
    assert s["layouts"][root] == w.OLD["layouts"][root]
    assert sum(bool(r.get("boundary_review")) for r in s["layouts"].values()) == 8
    (tile,) = s["grid"]["windows"]
    assert (
        sources["tiles"][tile["tile"]]["native"]
        == w.read(w.nw.OUT / "sources.json")["tiles"][tile["tile"]]["native"]
    )
    for t in sources["tiles"].values():
        assert t["native"] == t["verified"]


def test_floor_first(monkeypatch):
    monkeypatch.setattr(w.nw, "grid", lambda *args: pytest.fail("unexpected mosaic"))
    good = sites[w.S]["floor_check"]
    for bad in [dict(good, n=5), dict(good, r2=0.39), dict(good, floor_m=None)]:
        for parent, layout in [(bad, good), (good, bad)]:
            with pytest.raises(RuntimeError, match="no_R0_floor"):
                w.checked_grid(None, None, parent, {"layout": layout})


def test_scoped_privacy_and_meter():
    for f in [*w.OUT.glob("*.json"), w.e.DOC / "wa-ranks.json"]:
        safe(w.read(f))
    for run in sources["runs"].values():
        assert run["bytes"] == sum(r["bytes"] for r in run["requests"]) <= 2**31
        assert min(min(r["before"], r["after"]) for r in run["requests"]) >= 5 * 2**30


def test_only_deliberate_card_replacement():
    ept, northwest, washington = [
        set(w.read(w.e.DOC / f"{stem}.json")) for stem in ("lidar-ept", "rank-nw", "wa-ranks")
    ]
    assert ept.isdisjoint(northwest | washington)
    assert northwest & washington == {w.S}
