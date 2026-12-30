import json, re, sys
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_wa_north_follow as f

wa = f.read(f.OUT)
ut = f.read(f.UT)
card = f.read(f.WA)["rows"][0]


def test_pierce_footprints():
    f.claimed(card)
    assert wa["site"] == card["snowrecon_id"] and wa["lots"] == card["lots"]
    assert wa["owner_type"] == "unknown" and wa["basis"] == f.d.NO
    assert wa["lidar_class"] == "pending_retry"
    assert wa["verdict"]["host"] == "prd-tnm.s3.amazonaws.com"
    assert wa["proposed_tier"] == card["tier"] == "pending_lidar" and not card["passed"]
    assert wa["verdict"]["missing_cells"] == card["missing_cells"] > 0
    assert len(f.read(f.e.OUT / "wa-north-access.json")["plots"][wa["site"]]) == 22
    groups = {tuple(x) for n in (1, 2, 3) for x in combinations(sorted(wa["lots"]), n)}
    rows = wa["subsets_10m"]
    assert len(rows) == len(groups) and groups == {tuple(r["lots"]) for r in rows}
    graph = f.e.ob.edges(
        {k: f.sh.geometry.shape(g) for k, g in zip(card["lots"], card["parcel_shapes"])}
    )
    connected = set(f.e.ob.groups(graph))
    for r in rows:
        if tuple(r["lots"]) not in connected:
            assert r["reason"] == "disconnected"
            continue
        assert r["return_margin_m"] == r["return_m"] - 150
        if r["tier"] == "fail":
            assert r["binding_gate"] and r["margin"] is not None
            continue
        assert r["tier"] == "steep_review" and r["penalty_points"] > 0
        assert r["proposed_tier"] == "pending_lidar"
        assert wa["subset_retry"]["missing_cells"][r["id"]] == r["missing_cells"] > 0
        m = r["metrics"]
        assert (
            m["cat"]
            and m["return_line"]
            and m["cat_steep_cells"] == m["return_steep_cells"] == 0
        )
    best = min(
        (r for r in rows if r.get("tier") == "steep_review"),
        key=lambda r: (len(r["lots"]), -r["return_m"]),
    )
    assert len(best["lots"]) == 2 and str(best["return_m"]) in card["lidar_followup"]


def test_ugrc_overlap_and_limits():
    rows = ut["controls"]
    assert ut["accepted"] == f.accepts(rows)
    assert not f.accepts(rows[:2]) and not f.accepts([rows[0]] * 3)
    for row in rows:
        assert re.fullmatch("[0-9a-f]{64}", row["archive"]["sha256"])
        assert row["archive"]["url"] == f.BASE + row["id"] + ".zip"
        assert row["polyline"] and row["reference"]["sha256"]
        assert row["usgs"]["line_length_m"] == row["ugrc"]["line_length_m"]
        for k in ("return_length_m", "steep_max_run_m"):
            assert row["absolute_difference_m"][k] == abs(
                row["usgs"][k] - row["ugrc"][k]
            )
    for k in ("return_length_m", "steep_max_run_m"):
        example = deepcopy(rows)
        example[0]["usgs"][k] = 0.0
        example[0]["ugrc"][k] = 5.0
        assert f.accepts(example)
        example[0]["ugrc"][k] = 5.000001
        assert not f.accepts(example)


def test_ugrc_before_measurement():
    assert not ut["measured_sites"] and len(ut["sites"]) == 3
    inventory = f.read(f.ROOT / "data/snowrecon_us_lidar_blocks_wywaut.json")["sites"]
    assert {
        v["measured_id"] for v in inventory.values() if v.get("alt_lidar_available")
    } == {r["id"] for r in ut["sites"]}
    for row in ut["sites"]:
        assert (
            row["owner_type"] == "unknown" and row["proposed_tier"] == "pending_lidar"
        )
        assert row["claims"] and all(c["id"] == row["id"] for c in row["claims"])
        v = dict(measured_lots=row["lots"], alternative_index=dict(paths=[f.BASE]))
        assert not f.eligible(ut["controls"][:2], v, {})
        assert not f.eligible(ut["controls"], v, f.read(f.CLAIMS))
        assert f.eligible(ut["controls"], v, {})
        v["alternative_index"]["paths"] = row["indexed_products"]
        assert not f.eligible(ut["controls"], v, {})


def test_budget_and_privacy():
    assert (
        0 < wa["meter"]["used"] <= ut["meter"]["used"] <= ut["meter"]["limit"] == 2**31
    )
    assert ut["meter"]["low"] >= 5 * 2**30
    assert not re.search(
        r'"(?:owner(?:name)?[12]?|displaynam|address|mailaddr|situs|phone|email)"\s*:',
        json.dumps([wa, ut, card]),
        re.I,
    )
