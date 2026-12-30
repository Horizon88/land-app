"""Offline reconciliation against the stacked #430 records."""

from pathlib import Path
from unittest.mock import patch
import sys, re, json

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ut_blocks_finish as u


def packet(name):
    return u.read(u.OUT / (name + ".json"))


def test_benchmark_and_connectivity():
    sweet = u.read(u.ROOT / "data/snowrecon_us_due_diligence/sweet-grass-close.json")
    assert any(
        set(v["lots"])
        == {"40111708101010000", "40111705101010000", "40111707101010000"}
        for v in sweet.values()
    )
    p = u.sh.box(0, 0, 50, 50)
    for start, ok in [(50.00001, False), (50, True), (45, True), (44, False)]:
        assert u.contact(p, u.sh.box(start, 0, start + 50, 50))["connected"] == ok
    assert not u.contact(p, u.sh.box(50, 50, 80, 80))["connected"]
    pair = packet("routes")["UT-SUMMIT-PP-59--PP-67-A-X"]
    assert pair["verdict"] == "fail" and not pair["connectivity"]["connected"]
    link = next(iter(pair["connectivity"]["links"].values()))
    assert link["gap_m"] == link["shared_m"] == 0
    assert set(pair["parts"]) == {"PP-59", "PP-67-A-X"}


def test_ledger_and_cards():
    rows = packet("sites")
    fits = packet("layouts")
    cards = u.read(u.b.CARDS)
    assert len(fits) == len(rows["sites"]) == 12 and rows["before"] == 574
    unique = {}
    for pid, items in fits.items():
        for key, record in items.items():
            pair = (key, rows["sites"][pid]["floor_m"])
            assert unique.setdefault(pair, record) == record
    assert len(unique) == 544
    assert (
        rows["after"]
        == 30 + sum(x["status"] == "pending_retry" for x in unique.values())
        < 574
    )
    for pid, s in rows["sites"].items():
        assert s["pending_before"] == u.SITES[pid]["pending"] == len(fits[pid])
        assert s["pending"] == sum(
            x["status"] == "pending_retry" for x in fits[pid].values()
        )
        assert "tier" not in s and "published decision unchanged" in cards[pid]
        if s["outcome"] == "pending_retry":
            assert s["reason"]
        for key, v in fits[pid].items():
            assert 1 <= len(key.split("+")) <= 5
            assert u.ORIG[key]["fits"][str(s["floor_m"])]["status"] == "pending_retry"
            if v["status"] == "measured":
                assert v["connectivity"]["connected"]
                if v["assessment"] == "discretion":
                    assert -5 <= v["shortfall"]["margin"] < 0
                if v["assessment"] in ("pass", "steep terrain review"):
                    assert v["cat_clear"] and v["return_clear"]
            else:
                assert v["reason"]
    for row in packet("handoff"):
        pid = row["parent"]
        s = rows["sites"].get(pid, u.SITES[pid])
        assert s["outcome"] == "block_improvement" and row["lots"] == s["best"].split(
            "+"
        )
        assert row["metrics"] == s["best_metrics"] and len(row["travel_km"]) == 7


def test_sources_and_routes():
    src = packet("sources")
    assert 0 < src["bytes_reserved"] <= src["limit"] == 2**31
    assert min(src["start_free"], src["end_free"]) >= 5 * 2**30
    for k in u.HTTP:
        r = src["requests"][k + "-tnm"]
        assert r["host"] == "tnmaccess.nationalmap.gov" and r["attempts"] <= 3
        assert r["status"][-1] == 200 or r["attempts"] == 3
    eq = packet("calibration")
    assert eq["flaming_gorge"]["accepted"] and not all(
        r["accepted"] for r in eq["northern_central"]
    )
    for row in packet("layouts").values():
        for x in row.values():
            if x.get("source") == "UGRC":
                for w in x["windows"]:
                    assert all(
                        src["tiles"][k]["res"] == [1, 1]
                        for k in src["state_windows"][w]["tiles"]
                    )
    routes = packet("routes")
    assert routes.keys() == {r["id"] for r in u.ROUTES}
    for pid, r in routes.items():
        for d in r["parts"].values():
            for field in ("cat", "return_line"):
                assert not d[field]["clear"] or (
                    d[field]["sustained_cells"] == 0 and d[field]["outside_m"] == 0
                )
        if r["verdict"] == "clear":
            assert r["connectivity"]["connected"]
            assert all(
                x["cat"]["clear"] and x["return_line"]["clear"]
                for x in r["parts"].values()
            )
    ref = "UT-MORGAN-00-0000-0958--00-0082-5430"
    assert routes[ref]["rerun"] == u.SITES[ref]["parent"]


def test_no_identity_or_claim_changes():
    for f in [*u.OUT.glob("*.json"), u.b.CARDS]:
        assert not re.search(
            r"ownername|owner[12]|mailing|grantee|holder_name|parcel_add|@",
            f.read_text(),
            re.I,
        )
    claims = u.read(u.n.CLAIMS)
    lots = [lot for k in claims for lot in k.split("+")]
    assert len(lots) == len(set(lots))


def test_inherits_every_contact_and_keeps_exact_pending_evidence():
    sites = packet("sites")["sites"]
    for r in u.ROWS:
        for i in r["lots"]:
            assert u.TABLE[i]["status"] == "checked"
            assert all(
                x["reason"] and x["contact_m"] >= 0 and x["overlap_m2"] >= 0
                for x in u.TABLE[i]["neighbours"]
            )
    for pid, records in packet("layouts").items():
        s = sites[pid]
        assert (
            s["layouts"] == u.SITES[pid]["layouts"]
            and s["floor_m"] == u.SITES[pid]["floor_m"]
        )
        for key, item in records.items():
            if item["status"] == "pending_retry":
                assert item["host"] and item["missing_grid_cells"] > 0
            elif item["status"] == "excluded":
                assert not item["connectivity"]["connected"]
            if item.get("assessment") in ("pass", "steep terrain review"):
                assert item["connectivity"]["connected"]
    assert {x["parent"] for x in packet("handoff")} >= {
        x["parent"] for x in u.read(u.BASE / "handoff.json")
    }
