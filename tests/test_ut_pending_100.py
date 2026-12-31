"""Reconcile the Utah retry against its exact #435 footprint and R0 floor."""

import re, sys
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ut_pending_100 as p


def packet(name):
    return p.read(p.OUT / (name + ".json"))


def test_scope_and_results():
    report = packet("sites")
    items = packet("layouts")
    expected = {(r["id"], k, r["snow"]["floor_m"]) for r in p.ROWS for k in p.keys(r)}
    assert expected == {
        (pid, k, x["floor_m"]) for pid, row in items.items() for k, x in row.items()
    }
    assert len({(k, f) for pid, k, f in expected}) == len(expected) == 100
    assert (report["before"], report["after"], report["after_nv436"]) == (130, 30, 0)
    for pid, row in items.items():
        s = report["sites"][pid]
        assert s["pending"] == 0 and s["pending_before"] == len(row)
        assert s["layouts"] == p.SITES[pid]["layouts"]
        assert s["most_like_edmund"] == p.pick(row)
        assert "tier" not in s
        card = p.read(p.b.CARDS)[pid]
        assert "published decision unchanged" in card and "ordering only" in card
        assert s["most_like_edmund"]["layout"] in card
        for key, x in row.items():
            assert len(x["travel_km"]) == 7 and 1 <= len(key.split("+")) <= 5
            assert (
                x["status"] == "measured"
                and x["required_cells"] > 0 == x["missing_grid_cells"]
            )
            assert x["connectivity"]["connected"] and set(x["lots"]) == set(
                key.split("+")
            )
            assert x["assessment"] in (
                "pass",
                "fail",
                "steep terrain review",
                "discretion",
            )
            if x["assessment"] != "fail":
                assert x["cat_clear"] and x["return_clear"]
            if x["assessment"] == "discretion":
                assert -5 <= x["shortfall"]["margin"] < 0
            assert x["source"] == "USGS 1 m"
            assert x["steep_pct"] >= 0 and x["steep_max_run_m"] >= 0


def test_pick_and_sweet_grass():
    trio = {"40111708101010000", "40111705101010000", "40111707101010000"}
    assert any(
        set(r["lots"]) == trio
        for r in p.read(
            p.ROOT / "data/snowrecon_us_due_diligence/sweet-grass-close.json"
        ).values()
    )
    box = p.sh.box
    assert not p.u.contact(box(0, 0, 10, 10), box(10, 10, 20, 20))["connected"]
    assert p.u.contact(box(0, 0, 50, 50), box(45, 0, 95, 50))["connected"]
    assert (
        "Point contact"
        in packet("sites")["sites"]["UT-SUMMIT-PP-59--PP-67-A-X"]["reason"]
    )
    for pid, row in packet("layouts").items():
        pick = p.pick(row)
        if pick["pattern_matched"]:
            x = row[pick["layout"]]
            hi, lo = [x["lots"][pick[k]] for k in ("upper", "base")]
            assert hi["high_m"] > lo["high_m"] and hi["steep_pct"] > lo["steep_pct"]
            assert lo["return_length_m"] > 0 and x["road_link"]["connected"]


def test_no_erasure_or_new_claims():
    old = p.read(p.BASE / "handoff.json")
    new = packet("handoff")
    assert all(x in new for x in old)
    for pid, s in packet("sites")["sites"].items():
        if p.SITES[pid]["best"]:
            assert s["best"] == p.SITES[pid]["best"]
            assert s["best_metrics"] == p.SITES[pid]["best_metrics"]
        if s["best"]:
            assert p.u.ORIG[s["best"]]["basis"] != "contiguity_only"
    lots = [lot for k in p.read(p.n.CLAIMS) for lot in k.split("+")]
    assert len(lots) == len(set(lots))
    for f in [*p.OUT.glob("*.json"), p.b.CARDS]:
        assert not re.search(
            "ownername|owner[12]|mailing|grantee|holder_name|parcel_add|@",
            f.read_text(),
            re.I,
        )


def test_meters_source_and_control():
    runs = packet("sources")
    assert set(runs) == {"Morgan", "Summit", "Cache", "Weber"}
    for record in runs.values():
        assert 0 < record["bytes_reserved"] <= record["limit"] == 2**31
        assert min(record["start_free"], record["end_free"]) >= 5 * 2**30
        for tile in record["grid"]["windows"]:
            assert tile["url"].startswith(
                "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/"
            )
            if "valid_added" in tile:
                assert tile["resolution_m"] == [1, 1]
    control = runs["Morgan"]["control"]
    assert (
        control["result"] == p.read(p.BASE / "routes.json")[control["parent"]]["rerun"]
    )


def test_cache_steep_additions_leave_the_single_intact():
    pid = "UT-CACHE-17-009-0003--17-010-0006"
    site = packet("sites")["sites"][pid]
    assert (
        site["best"] == "17-010-0006" and site["best_metrics"]["assessment"] == "pass"
    )
    additions = [
        x for k, x in packet("layouts")[pid].items() if site["best"] in k.split("+")
    ]
    assert additions and all(
        x["steep_max_run_m"] >= 100 and x["assessment"] == "steep terrain review"
        for x in additions
    )
    assert site["best_metrics"]["steep_max_run_m"] == 81
    assert site["best_metrics"] == p.SITES[pid]["best_metrics"]
