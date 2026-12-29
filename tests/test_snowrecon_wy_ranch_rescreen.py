"""Offline checks of both lowered windows and the read-only impact audit."""

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_wy_ranch_rescreen as c


def test_floors_impact_and_no_requests():
    hits = c.load(c.LEDGER)["other_r0_grids"]
    source = {(r["deck"], r["cell"]): r for r in hits}
    with (
        patch("requests.sessions.Session.request", side_effect=AssertionError),
        patch("subprocess.check_output", side_effect=AssertionError),
    ):
        raised = c.load(c.AUDIT)
        assert (
            len(raised["cells"]) == 8 and not raised["rows"] and raised["changes"] == 0
        )
        assert c.audit(source) == raised
        for row in raised["cells"]:
            assert not row["would_change"] and row["routed"] == 0
            assert row["new_floor_m"] > row["old_floor_m"]
        report = c.load(c.REPORT)
        for row in report["windows"]:
            hit = source["wy-ranch", row["name"]]
            assert row["old_floor_m"] == hit["before"]["floor_m"]
            assert row["new_floor_m"] == hit["after"]["floor_m"]
            assert row["se_m"] == hit["after"]["se_m"]
            assert row["band_min_m"] == row["new_floor_m"] + 150
            assert row["band_max_exclusive_m"] == row["old_floor_m"] + 150
            assert row["band_m2"] > 0
            assert row["band_m2"] == pytest.approx(
                row["remaining_m2"] + row["public_m2"] + row["tribal_m2"]
            )
            assert row["new_parcel_queries"] == 0
            assert all(
                not x["would_change"] and x["old_tier"] == x["would_tier"] == "fail"
                for x in row["re_evaluated"]
            )
            assert len(row["re_evaluated"]) == 1
            assert row["disk"]["free"] > 4 * 2**30
        assert (
            sum(
                w["existing_options"]["singles"] + w["existing_options"]["assemblies"]
                for w in report["windows"]
            )
            == 2179
        )
        assert all(
            c.us.file_digest(ROOT / path) == digest
            for path, digest in report["source_sha256"].items()
        )
        assert not c.load(c.OUTPUT)["rows"]
        assert (
            report["passes"]
            == report["distinct_pass_sites"]
            == report["new_sites"]
            == 0
        )


def test_band_and_shared_discretion():
    assert c.band(
        np.array([2499.0, 2500.0, 2599.0, 2600.0]), 2450.0, 2350.0
    ).tolist() == [False, True, True, False]
    r = {
        "drop": 300.0,
        "road_m": 0.0,
        "cat": {"feasible": True},
        "steep_sustained": False,
        "vert_above_snowline_m": 160.0,
        "ski_ac_above_floor": 100.0,
        "active_capacity_days": 5.0,
    }
    for value, tier in [
        (144.9999, "fail"),
        (145.0, "discretion"),
        (149.999, "discretion"),
        (150.0, "pass"),
    ]:
        result = c.ranch.verdict(dict(r, return_15_25_m=value))
        assert result["tier"] == tier
        if tier == "discretion":
            assert result["shortfall"]["value"] == value
    assert (
        c.ranch.verdict(dict(r, return_15_25_m=149.0, active_capacity_days=2.0))["tier"]
        == "fail"
    )


def test_no_bridging():
    polys = {
        "a": sh.box(0, 0, 40, 40),
        "b": sh.box(40, 0, 80, 40),
        "point": sh.box(80, 40, 120, 80),
        "gap": sh.box(81, 0, 121, 39),
    }
    groups = set(c.growth(polys, {"a"}, lambda _: 0, lambda _: (0, None), lambda _: 0))
    assert groups == {("a",), ("a", "b")}


def test_publish_paths(tmp_path, monkeypatch):
    # Run the real publisher on a copy of the results with all external reads disabled.
    report = c.load(c.REPORT)
    audit = c.load(c.AUDIT)
    shard = c.load(c.OUTPUT)
    for attr in ("OUTPUT", "REPORT", "AUDIT"):
        monkeypatch.setattr(
            c, attr, tmp_path / getattr(c, attr).relative_to(c.ranch.OUT)
        )
    with patch("requests.sessions.Session.request", side_effect=AssertionError):
        c.publish(report, audit, shard)
    assert {
        p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()
    } == {"impact_audit.json", "rescreen.json", "rescreen/report.json"}


def test_fields():
    row = {"properties": {"parcelnb": "key"}, "geometry": None}
    batch = {"fields": "parcelnb", "rows": [row]}
    c.check_fields(batch)
    row["properties"]["extra"] = None
    with pytest.raises(ValueError, match="allowlist"):
        c.check_fields(batch)


def test_report_only_and_privacy():
    import re

    report = c.load(c.REPORT)
    shard = c.load(c.OUTPUT)
    assert report["fields"] == ["parcelnb"]
    assert report["routed"] == 0
    assert report["binding_gates"] == {"vertical": 1835, "floor": 342, "no_sample": 2}
    assert shard["tier_changes"] == 0
    for window in report["windows"]:
        assert window["measured"]["max_vertical_above_floor_m"] == 0
        assert window["band_mask_parcels"] == 1
        assert window["band_exclusions"] == {"public_overlap": 1}
        assert window["remaining_m2"] > window["unmatched_m2"] > 0
        assert not window["eligible_band_parcels"]
        assert not window["new_parcels"]
    for path in [c.REPORT, c.OUTPUT, c.AUDIT]:
        assert not re.search(
            rb"owner|mailing|situs|address|accountno|locationad|legal|actualvalu|assessedva|defaulttax",
            path.read_bytes(),
            re.IGNORECASE,
        )


def test_offline_station_input_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(c.us.sl, "CACHE", tmp_path)
    with (
        patch("requests.sessions.Session.request", side_effect=AssertionError),
        patch("subprocess.check_output", side_effect=AssertionError),
    ):
        with pytest.raises(FileNotFoundError):
            c.offline("missing", "unused")
        (tmp_path / "sample").write_text("local")
        assert c.offline("sample", "unused") == "local"
