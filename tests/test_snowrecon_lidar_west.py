"""Offline checks for the western lidar overlay."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from shapely.geometry import LineString, shape
from west_audit_snapshot import audit_bytes, audit_read

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_lidar_west as w


@pytest.fixture(scope="module")
def report():
    return w.read(w.OUT)


@pytest.fixture(scope="module")
def sources():
    with patch.object(w, "read", audit_read):
        return w.selection()


def test_priority_and_coverage(report, sources):
    plan = w.read(w.PLAN)
    ids = [r["snowrecon_id"] for r in sources]
    assert ids[:4] == w.FIRST
    assert ids == [s["id"] for s in plan["sites"]]
    assert ids == [r["id"] for r in report["rows"]] + plan["deferred"]
    assert len(ids) == len(set(ids))
    deferred = w.read(w.prior.PLAN)["deferred"]
    after = [k for k in deferred if k not in w.FIRST and not k.startswith("NV-")]
    assert ids[4 : 4 + len(after)] == after
    assert set(deferred) <= set(ids)
    assert plan["sierra_replay"] == w.read(w.prior.PLAN)["sierra_replay"]
    assert report["diagnostic"]
    assert report["meter"]["low"] > 4 * 2**30
    assert 0 < report["meter"]["used"] <= report["meter"]["limit"] == 2**31
    for s, r in zip(plan["sites"], sources):
        assert s["published"] == r["tier"]
        assert s["passed_at_source"] == r["passed"]
        assert s["parcels"] == w.prior.lots(r)
    for state, summary in report["counts"].items():
        checked = [row for row, r in zip(report["rows"], sources) if r["state"] == state]
        counts = Counter(row["lidar_check"]["status"] for row in checked)
        assert summary["layouts"] == len(checked) == sum(summary[k] for k in w.CLASSES)
        assert all(counts[k] == summary[k] for k in w.CLASSES)


def test_public_fields(report):
    for path in (w.OUT, w.PLAN, w.CARDS):
        assert not re.search(
            r'owner|mailing|situs|lastsell|mailaddres|locationad|registry|"tier"|"passed"',
            path.read_text(),
            re.I,
        )
    for row in report["rows"]:
        if row["lidar_pass"] is True:
            assert row["tenure_type"] == "unknown"
            for key in ("easements", "land_exchange", "winter_road", "sale_status", "title_restrictions"):
                item = row["due_diligence"][key]
                assert item["status"] == "not_checked" and item["source"].startswith("https://")
        else:
            assert "due_diligence" not in row


def test_regression(report):
    proof = report["replay"]
    first = report["rows"][0]
    assert proof["id"] == first["id"] == w.FIRST[0]
    ref = {k: first["metrics"][k] for k in proof["fields"]}
    assert (
        hashlib.sha256(json.dumps(ref).encode()).hexdigest()
        == proof["sha256"]
        == "895222a0dd38d3270fa71384e623258d29d23182405deed4fa88505ec9dd9348"
    )
    assert [v["metrics"]["return_m"] for v in report["rows"][:4]] == [
        130.18115234375,
        87.5616455078125,
        83.05712890625,
        100.0272216796875,
    ]


def test_evidence(report, sources):
    assert w.read(w.CARDS) == {row["id"]: w.card(row) for row in report["rows"]}
    for row, r in zip(report["rows"], sources):
        assert row["id"] == r["snowrecon_id"]
        assert row["floor_m"] == r["floor_m"]
        assert row["baseline"]["return_m"] == r["return_15_25_m"]
        status = row["lidar_check"]["status"]
        if status == "no_lidar":
            assert row["lidar_pass"] == "pending" and row["dem"]["reason"]
            assert row["proposed_tier_under_standing_rules"] == "unverified"
            continue
        assert row["lidar_pass"] == (status in ("confirmed", "confirmed_with_steep_review"))
        assert row["proposed_tier_under_standing_rules"] == (
            "pass" if row["lidar_pass"] else "discretion" if status == "weakened" else "fail"
        )
        assert row["dem"]["tiles"]
        for tile in row["dem"]["tiles"]:
            assert (
                tile["cog"]
                and tile["url"].startswith("https://prd-tnm.s3.amazonaws.com/")
                and len(tile["bounds"]) == 4
            )
        v = row["metrics"]
        expected = w.evaluate_site(r, v.copy())
        expected["delta"] = {k: v[k] - value for k, value in row["baseline"].items()}
        assert row["lidar_check"] == expected
        assert v["reachable_ski_ac"] <= v["ski_ac_above_floor"]
        assert v["reachable_vertical_m"] <= v["vert_above_floor_m"]
        poly = shape(r["geometry"]).buffer(1e-7)
        for path, limit in (
            (v["cat"], 25),
            (v["tracked"], 15),
            (v["return_line"], 25),
            (v["private_road"].get("route"), 25),
        ):
            if path:
                assert poly.covers(LineString(path["polyline"]))
                assert path["max_deg"] <= limit
        if v["return_line"]:
            assert max(v["return_line"]["grade_deg"]) <= -15


@pytest.mark.parametrize(
    "value,expected",
    [(150, "confirmed"), (149.999999, "weakened"), (145, "weakened"), (144.999999, "fails_on_lidar")],
)
def test_exact_discretion(report, value, expected):
    v = dict(report["rows"][0]["metrics"], return_m=value)
    assert w.evaluate_site({"road_m": 0}, v)["status"] == expected


@pytest.mark.parametrize(
    "change,expected",
    [
        ({}, "confirmed_with_steep_review"),
        ({"cat": None}, "fails_on_lidar"),
        ({"return_line": None}, "fails_on_lidar"),
        ({"cat_steep_cells": 1}, "fails_on_lidar"),
        ({"return_steep_cells": 1}, "fails_on_lidar"),
        ({"return_m": 145}, "weakened"),
        ({"return_m": 144.99999}, "fails_on_lidar"),
    ],
)
def test_steep_needs_both_routes(report, change, expected):
    v = dict(
        report["rows"][0]["metrics"],
        return_m=160,
        steep_max_run_m=120,
        cat_steep_cells=0,
        return_steep_cells=0,
    )
    v.update(change)
    assert w.evaluate_site({"road_m": 0}, v)["status"] == expected


def test_range_guard(monkeypatch):
    monkeypatch.setattr(w.prior, "LIMIT", w.LIMIT)
    with patch.object(w.prior.shutil, "disk_usage") as usage:
        usage.return_value.free = 6 * 2**30
        meter = w.Meter()
        meter.charge(w.LIMIT - 1)
        with pytest.raises(w.prior.Budget):
            meter.charge(2)
        assert meter.used == w.LIMIT - 1


def test_context_and_steep_evidence(report):
    for row in report["rows"]:
        if row["id"] in w.FIRST or row["lidar_pass"] is True or row["lidar_check"]["status"] == "weakened":
            context = row["lot_context"]
            assert context["status"] == "counted"
            assert context["adjoining"] + context["overlaps"] <= context["queried"]
            assert context["common_control_check"] == "not_allowed"
        if row["lidar_check"]["status"] == "confirmed_with_steep_review":
            v = row["metrics"]
            assert v["steep_max_run_m"] >= w.rt.terrain.SUSTAINED_M and v["cat"] and v["return_line"]
            assert v["cat_steep_cells"] == v["return_steep_cells"] == 0


def test_unaltered_layouts(sources):
    import subprocess

    if subprocess.run(
        ["git", "cat-file", "-e", w.BASE + "^{commit}"], cwd=w.ROOT, stderr=subprocess.DEVNULL
    ).returncode:
        pytest.skip("The cited base is unavailable in this checkout")
    for path in {r["source"] for r in sources}:
        base = subprocess.check_output(["git", "show", w.BASE + ":" + path], cwd=w.ROOT)
        assert base == audit_bytes(w.ROOT / path)
