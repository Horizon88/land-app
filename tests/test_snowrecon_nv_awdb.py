"""Offline acceptance tests. Synthetic observations never enter the public report."""

from datetime import date
import hashlib
import json
import re
from unittest.mock import patch

import pytest
from scripts import snowrecon_nv_awdb as n


def checks():
    return [
        dict(
            id=k,
            ghcn_id=g,
            agrees=True,
            years=[dict(end=y, ghcn=120, awdb=122) for y in n.comparison.YEARS],
        )
        for k, g in n.fetch.CONTROLS.items()
    ]


def test_control_set_and_tolerance():
    rows = checks()
    assert n.accepted(rows)
    assert not n.accepted(rows[1:])
    rows[-1]["years"][0]["awdb"] = 123
    assert not n.accepted(rows)
    with pytest.raises(ValueError, match="not accepted"):
        n.additions(None, None, rows, {})
    rows[-1]["years"][0]["awdb"] = None
    assert not n.accepted(rows)
    rows[-1]["years"].pop(0)
    assert not n.accepted(rows)


def test_manifest_and_incomplete_observations(tmp_path):
    k = "549:NV:SNTL"
    item = dict(
        stationTriplet=k,
        data=[
            dict(
                stationElement=dict(elementCode="SNWD"),
                values=[dict(date="2026-01-01", value=20)],
            )
        ],
    )
    raw = json.dumps([item]).encode()
    path = tmp_path / n.fetch.filename(k)
    path.write_bytes(raw)
    entries = {s: dict(error="curl_28") for s in n.fetch.targets()}
    entries[k] = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    manifest = dict(
        commit="0" * 40,
        entries=entries,
        end=n.sl.END,
        run_url="https://github.com/Horizon88/land-app/actions/runs/1/attempts/1",
    )
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert n.manifest(tmp_path) == manifest
    series, error = n.series(tmp_path, manifest, k, 1)
    assert error is None and series[2][date(2026, 1, 1)] == pytest.approx(50.8)
    assert n.sl.metric(series) is None
    with patch.object(n.us, "inventory", return_value={}):
        sites = {s: dict(elevation=1, latitude=0, longitude=0) for s in entries}
        rows = n.additions(tmp_path, manifest, checks(), sites)
    assert len(rows) == 24 and not n.nearby(0, 0, rows)
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        n.manifest(tmp_path)


def test_report_and_deck_identity():
    raw = n.OUT.read_bytes()
    assert not re.search(rb"owner|mailing|situs|assessor|legal_description", raw, re.I)
    report = json.loads(raw)
    assert report["D_star"] == n.us.D_STAR and report["radius_km"] == 60
    assert report["accepted"] == n.accepted(report["controls"])
    for f, digest in report["baseline_files"].items():
        assert hashlib.sha256((n.ROOT / f).read_bytes()).hexdigest() == digest
    original = json.loads((n.DECK / "nv-sweep/fits.json").read_bytes())["rows"]
    cells = report["nevada"]["cells"]
    assert len(cells) == len(original)
    for c, r in zip(cells, original):
        assert c["cell"] == r["cell"]
        assert all(c["before"][k] == r[k] for k in n.METRICS)
        assert len(c["before"]["stations"]) == r["n"]
        if not report["accepted"]:
            assert c["after"] is None and not c["change"]
        elif not n.nearby(c["lat"], c["lon"], report["stations"]):
            assert c["before"] == c["after"]
    if report["accepted"]:
        assert report["other_cells"] == n.other_cells(report["stations"])
    else:
        assert "stations" not in report and "alaska" not in report


@pytest.mark.parametrize(
    "measured,tier", [(150, "pass"), (145, "discretion"), (144.999, "fail")]
)
def test_shared_gates(measured, tier):
    row = dict(
        vert_above_floor_m=200,
        ski_ac_above_floor=1,
        road_m=0,
        steep_sustained=False,
        return_15_25_m=measured,
        transport=True,
        models={n.us.CFG["active"]: dict(days_without_refill=5)},
    )
    result = n.us.evaluate(row)
    assert result["tier"] == tier
    if tier == "discretion":
        assert (
            result["shortfall"]["value"] == measured
            and result["shortfall"]["margin"] == -5
        )


def test_failure_evidence_stops_before_refit(tmp_path):
    entries = {s: dict(error="curl_28") for s in n.fetch.targets()}
    manifest = dict(
        commit="0" * 40,
        entries=entries,
        end=n.sl.END,
        run_url="https://github.com/Horizon88/land-app/actions/runs/1/attempts/1",
    )
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with patch.object(n, "controls", return_value=[]), patch.object(
        n, "additions", side_effect=AssertionError
    ), patch.object(n, "alaska", side_effect=AssertionError), patch.object(
        n, "nevada", return_value={}
    ) as nv:
        data = n.build(tmp_path)
    assert data["status"] == "equivalence_failed" and not data["accepted"]
    assert data["run_url"] == manifest["run_url"]
    nv.assert_called_once_with(None)
