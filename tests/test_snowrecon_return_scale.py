"""Run 82 uses synthetic metres only for the numerical unit tests."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
from rasterio.transform import from_origin
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_return_scale as scale
    import snowrecon_terrain as terrain
    import snowrecon_lidar as lidar


def plane(angle):
    return np.tile(np.arange(200) * 3 * np.tan(np.radians(angle)), (12, 1))


def scores(z):
    inside = np.ones(z.shape, dtype=bool)
    return lidar.diagnose(z, inside, 3)[1], terrain.segment_return(z, inside, 3)


def test_short_benches():
    z = plane(18)
    z[:, 7::7] = z[:, 6:-1:7]
    pixel, segment = scores(z)
    assert pixel < 150 <= segment


def test_terraces_and_steep_face():
    z = np.floor(plane(18) / 20) * 20
    assert np.ptp(z) >= 150
    for grid in (z, plane(30)):
        assert max(scores(grid)) < 150


def test_no_switchbacks_or_shortcuts_through_holes():
    z = plane(18)
    inside = np.ones(z.shape, bool)
    # The only connection around these cuts is a series of reversing traverses.
    for n, x in enumerate(range(60, 600, 60)):
        inside[:10, x//3] = False
        if n % 2:
            inside[:, x//3] = inside[::-1, x//3].copy()
    assert terrain.segment_return(z, inside, 3) < 150
    # Sub-pixel slit missed by a centre-only raster test.
    geom = sh.box(0, 0, 600, 36).difference(sh.box(299.9, 0, 300.1, 36))
    assert terrain.segment_return(z, np.ones_like(inside), 3, local=geom,
                                  dst=from_origin(0, 36, 3, 3)) < 150


def test_default_msr_byte_identity(monkeypatch):
    g = sh.box(0, 0, 550, 30)
    monkeypatch.setattr(lidar.core, "local_crs", lambda g: 3857)
    monkeypatch.setattr(lidar.core, "to_metres", lambda g, crs: g)
    source = (plane(18), from_origin(-15, 33, 3, 3), 1, None, None)
    default = lidar.msr(g, source=source)
    assert json.dumps(default) == json.dumps(lidar.msr(g, source=source, metric="pixel"))
    alternative = lidar.msr(g, source=source, metric="segment30")
    assert default["steep_msr"] == alternative["steep_msr"]
    assert len(alternative["return_msr"]["estimates"]) == 16
    assert lidar.natural_pass(alternative["return_msr"])
    assert lidar.msr(g, source=(*source[:2], .99, None, None), metric="segment30") is None
    with pytest.raises(ValueError):
        lidar.msr(g, source=source, metric="other")


def test_preregistered_thresholds():
    pos = dict(n=10, m0=7, m1=8)
    neg = dict(n=20, m0=1, m1=2)
    assert scale.decision(pos, neg)
    assert not scale.decision(dict(pos, m0=8), neg)
    assert not scale.decision(dict(pos, m1=7), neg)
    assert not scale.decision(pos, dict(neg, m1=3))
    assert not scale.decision(pos, dict(n=0, m0=0, m1=0))


def test_default_preview_unchanged():
    import hashlib
    product = scale.batch.read("docs/snowrecon_return_scale.json")
    current = scale.batch.read("docs/snowrecon_policy_report.json")
    assert product["baseline"] == current["verified_ids"]
    assert product["metric"] == "pixel" and not product["offered"]
    assert len(product["overlays"]) == 10
    for key, digest in product["overlays"].items():
        path = scale.ROOT / f"docs/evidence/run82/{key}.jpg"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert product["scenarios"] == scale.scenarios(product["history"], current)
    assert len(product["scenarios"]) == 64
    assert product["scenarios"][-1]["ids"] == current["combinations"][0]["ids"]
    assert not product["scenarios"][0]["ids"]
    assert all(scale.blockers(r, scale.SWITCHES) for r in product["history"])
    assert product["calibration"] == scale.calibration_table(product["samples"], product["history"])
    assert all(r["control"]["m0"]["median"] == r["median"]
               for r in product["history"] if "control" in r)


def test_no_simulated_hand_off_without_review():
    row = dict(run=78, kind="trim", row="test", stop="return", median=0, p25=0,
               graded=[150, 150], steep=100)
    assert scale.blockers(row, scale.SWITCHES) == {"steep"}
    assert scale.blockers(dict(row, steep=0, registry=True), scale.SWITCHES) == {"registry"}
    with pytest.raises(ValueError, match="full review"):
        scale.scenarios([dict(row, steep=0)], dict(plots={}, baseline=0))


def test_graded_and_kamikawa_are_both_needed_for_biei():
    report = scale.batch.read("docs/snowrecon_return_scale.json")
    by_key = {tuple(r["switches"]): r["ids"] for r in report["scenarios"]}
    assert not by_key["Kamikawa",]
    assert by_key["return_graded",] == ["HB-021", "HB-025", "HB-026"]
    assert by_key["return_graded", "Kamikawa"] == by_key["return_graded",] + ["HB-029"]
    assert all("relief" in scale.blockers(r, scale.SWITCHES)
               for r in report["history"] if r.get("kamikawa") == ["fail", "pass"])


def test_exhausted_search_never_marks_a_pass():
    report = scale.batch.read("docs/snowrecon_return_scale.json")
    capped = [r for r in report["history"] if r["stop"] == "limit"]
    assert any(r["town"] == "小樽市" and r["trials"] > 0 for r in capped)
    assert all("limit" in scale.blockers(r, scale.SWITCHES) for r in capped)
    assert report["scenarios"][-1]["blocked"]["limit"] == len(capped)
