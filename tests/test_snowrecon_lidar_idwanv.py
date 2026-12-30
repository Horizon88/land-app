"""Offline validation. No station requests or raster downloads."""

import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from shapely.geometry import LineString, shape

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_lidar_idwanv as audit


@pytest.fixture(scope="module")
def report():
    return json.loads(audit.OUT.read_bytes())


def test_inventory_and_no_live_changes(report):
    plan = json.loads(audit.PLAN.read_bytes())
    sites = audit.selection()
    assert plan["sites"] == audit.manifest(sites)
    assert plan["per_tier_inventory"] == audit.manifest(audit.selection(True))
    assert Counter(
        x["state"] for x in plan["per_tier_inventory"] if x["passed_at_source"]
    ) == {"ID": 60, "WA": 13, "NV": 3}
    assert all(r["passed"] == (r["tier"] == "pass") for r in sites)
    assert len(plan["sierra_replay"]) == 2
    for r in sites:
        if r["snowrecon_id"] in plan["sierra_replay"]:
            assert r["floor_m"] == plan["sierra_replay"][r["snowrecon_id"]]["floor_m"]
    assert len(report["rows"]) <= audit.CAP == 40
    assert [r["id"] for r in report["rows"]] + plan["deferred"] == [
        r["snowrecon_id"] for r in sites
    ]
    assert [len(audit.lots(r)) for r in sites] == sorted(
        len(audit.lots(r)) for r in sites
    )
    assert report["meter"]["low"] > 4 * 2**30
    assert report["meter"]["start"] >= 4.5 * 2**30
    assert 0 < report["meter"]["used"] <= audit.LIMIT == 2**30
    assert report["diagnostic"]
    for p in (audit.PLAN, audit.OUT, audit.CARDS):
        assert not re.search(
            r'"(?:tier|passed|owner[^"]*|address|situs|mailing[^"]*|registry|accountno)"\s*:',
            p.read_text(),
            re.IGNORECASE,
        )


def test_replay_and_geometry(report):
    lines = json.loads(audit.CARDS.read_bytes())
    assert lines == {r["id"]: audit.line(r) for r in report["rows"]}
    assert dict(Counter(r["lidar_check"]["status"] for r in report["rows"])) == {
        k: n for k, n in report["counts"].items() if n
    }
    ranked = []
    for r, row in zip(audit.selection(), report["rows"]):
        assert row == audit.evidence(r, {k: row[k] for k in ("id", "dem", "metrics")})
        src = row["dem"]
        assert len(src["bounds"]) == 4
        if row["lidar_check"]["status"] == "no_lidar":
            assert row["metrics"]["reason"] in ("non-COG", "incomplete coverage")
            continue
        assert src["tiles"] and all(
            t["cog"]
            and len(t["bounds"]) == 4
            and t["url"].startswith("https://prd-tnm.s3.amazonaws.com/")
            for t in src["tiles"]
        )
        assert re.fullmatch("[a-f0-9]{64}", src["sha256"])
        v = row["metrics"]
        assert v["reachable_ski_ac"] <= v["ski_ac_above_floor"]
        assert v["return_m"] == (
            v["return_line"]["vertical_m"] if v["return_line"] else 0
        )
        for k, max_deg in [("return_line", 25), ("cat", 25), ("tracked", 15)]:
            if v[k]:
                assert (
                    shape(r["geometry"])
                    .buffer(1e-7)
                    .covers(LineString(v[k]["polyline"]))
                )
                assert v[k]["max_deg"] <= max_deg
                if k == "return_line":
                    assert max(v[k]["grade_deg"]) <= -15
        ranked.append(
            {"id": row["id"], "margin_m": v["gates"]["intermediate"]["margin"]}
        )
    assert report["ranked_by_return_margin"] == sorted(
        ranked, key=lambda x: -x["margin_m"]
    )


def test_meter_stops_before_overrun():
    with patch.object(audit.shutil, "disk_usage") as usage:
        usage.return_value.free = 6 * 2**30
        meter = audit.Meter()
        meter.charge(audit.LIMIT)
        with pytest.raises(audit.Budget):
            meter.charge(1)
        assert meter.used == audit.LIMIT
        usage.return_value.free = 4 * 2**30
        with pytest.raises(RuntimeError):
            meter.charge(0)


@pytest.mark.parametrize(
    "value,status",
    [
        (144.999999, "fails_on_lidar"),
        (145, "weakened"),
        (149.999999, "weakened"),
        (150, "confirmed"),
    ],
)
def test_unrounded_cutoff(value, status):
    v = {
        "relief_m": 200,
        "return_m": value,
        "steep_max_run_m": 0,
        "cat": {},
        "vert_above_floor_m": 180,
        "reachable_ski_ac": 500,
        "ski_ac_above_floor": 500,
    }
    v["gates"] = audit.us.evaluate(
        {
            "drop": 200,
            "road_m": 100,
            "steep_sustained": False,
            "return_15_25_m": value,
            "transport": True,
            "vert_above_floor_m": 180,
            "ski_ac_above_floor": 500,
            "models": audit.us.capacity(500, 180),
        }
    )["gates"]
    assert audit.classify({"road_m": 100}, v) == status


def test_shared_analysis_matches(report):
    import hashlib

    regression = report["replay"]
    site = next(r for r in report["rows"] if r["id"] == regression["id"])
    assert {"return_line", "cat", "tracked", "steep_max_run_m"} <= set(
        regression["fields"]
    )
    metrics = {k: site["metrics"][k] for k in regression["fields"]}
    assert (
        hashlib.sha256(json.dumps(metrics).encode()).hexdigest() == regression["sha256"]
    )
