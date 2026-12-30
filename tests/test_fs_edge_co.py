"""Offline checks for the Colorado stop condition and parcel-free publication."""

from collections import Counter
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_fs_edge_co as c

read = c.edge.read
tests = read(c.OUT / "controls.json")["tests"]
report = read(c.OUT / "report.json")
rows = read(c.OUT / "fits.json")["rows"]


def test_controls_and_grid():
    assert {r["osm_way"]: name for name, r in tests.items()} == c.WAYS
    assert "CO" not in read(Path(c.us.__file__).with_suffix(".json"))["states"]
    assert set(report["binding_gates"]) == {"Monarch Mountain", "Wolf Creek"}
    for name, r in tests.items():
        assert c.us.floor_test(r)[1] == r["floor_tier"]
        if name in report["binding_gates"]:
            assert r["n"] >= 6 and r["r2"] < 0.4 and r["floor_tier"] == "unverified"
        else:
            assert r["floor_tier"] == "pass"
    assert {n for r in rows for n in r["counties"]} == set(c.COUNTIES)
    cells = report["states"]["co"]["cells"]
    assert len(cells) == len(rows) == 78
    for r in rows:
        outcome = cells[r["cell"]]
        assert outcome["parcel_queries"] == outcome["new_sites"] == 0
        assert outcome["outcome"] == (
            "controls_failed" if r["floor_m"] is not None else "unverified_floor"
        )
    assert Counter(v["outcome"] for v in cells.values()) == report["states"]["co"]["totals"]


def test_preflight_stops_before_parcels(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "OUT", tmp_path / "co")
    monkeypatch.setattr(c.edge, "OUT", tmp_path)
    monkeypatch.setattr(c, "fits", lambda: rows)
    monkeypatch.setattr(c, "controls", lambda cache: tests)
    monkeypatch.setattr(c.edge, "guard", lambda: 6 * 2**30)
    with patch.object(c.edge, "screen", side_effect=AssertionError("parcel screening")), patch(
        "requests.sessions.Session.request", side_effect=AssertionError("network")
    ):
        c.main()
    assert read(tmp_path / "co.json") == read(
        Path(__file__).resolve().parents[1] / "docs/snowrecon_us/fs-edge/co.json"
    )
    assert read(tmp_path / "co.json")["rows"] == []
    with pytest.raises(ValueError):
        c.stop_report(rows, {}, {})
    with pytest.raises(RuntimeError):
        c.stop_report(rows, {k: dict(v, floor_tier="pass") for k, v in tests.items()}, {})


def test_no_parcel_attributes():
    assert report["parcel_queries"] == report["new_sites"] == report["lidar"]["used"] == 0
    assert min(report["disk"].values()) >= 5 * 2**30
    sources = read(c.OUT / "sources.json")
    assert len(sources) == 20 and set(sources) == set(c.COUNTIES)
    for v in sources.values():
        assert v == dict(
            status="not_checked", reason="controls_failed", requested_fields=[], parcel_queries=0
        )
    for path in [*c.OUT.glob("*.json"), c.edge.OUT / "co.json"]:
        assert not re.search("owner|mailing|address|accountno|assessment", path.read_text(), re.I)
