"""Offline delivery authentication, controls, and shadow-only impact."""

from datetime import date
from hashlib import sha256
import json
import re

import pytest
from scripts import snowrecon_awdb_impact as impact
from scripts import snowrecon_nv_awdb as nv

REPORT = json.loads(nv.MANUAL_OUT.read_bytes())
SHADOW = json.loads(impact.OUT.read_bytes())


def test_exact_manual_origin_only(tmp_path, monkeypatch):
    key = next(iter(nv.fetch.CONTROLS))
    payload = json.dumps(
        [
            dict(
                stationTriplet=key,
                data=[
                    dict(
                        stationElement=dict(elementCode="SNWD"),
                        values=[
                            dict(date="2026-01-01"),
                            dict(date="2026-01-02", value=0),
                        ],
                    )
                ],
            )
        ]
    ).encode()
    path = tmp_path / nv.fetch.filename(key)
    path.write_bytes(payload)
    entries = {s: dict(error="invalid_or_empty_response") for s in nv.fetch.targets()}
    entries[key] = dict(bytes=len(payload), sha256=sha256(payload).hexdigest())
    m = dict(
        run_url="manual: fixture",
        provenance=dict(method="manual", github_actions=False),
        commit="a" * 40,
        end=nv.sl.END,
        entries=entries,
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_bytes(json.dumps(m).encode())
    with pytest.raises(ValueError, match="origin"):
        nv.manifest(tmp_path)
    monkeypatch.setattr(nv, "MANUAL_SHA256", sha256(manifest.read_bytes()).hexdigest())
    approved = nv.manifest(tmp_path)
    assert approved["run_url"] is None
    item, error = nv.series(tmp_path, approved, key, 1)
    assert error is None and item[2] == {date(2026, 1, 2): 0}
    missing = next(k for k in entries if k != key)
    assert nv.series(tmp_path, approved, missing, 1) == (
        None,
        "invalid_or_empty_response",
    )
    path.write_bytes(payload + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        nv.manifest(tmp_path)
    manifest.write_bytes(manifest.read_bytes() + b" ")
    with pytest.raises(ValueError, match="origin"):
        nv.manifest(tmp_path)


def test_provenance_and_scope():
    assert REPORT["run_url"] is None
    assert (
        REPORT["manifest_sha256"]
        == nv.MANUAL_SHA256
        == "36c5b7ee84747d443cf460ea787d0779a6775e9ff19efc1e9dafaf4f8a031743"
    )
    assert REPORT["commit"] == "046dad671b8c9defeebc775f9df9bd92d194c3d8"
    p = REPORT["provenance"]
    assert p["method"] == "manual" and p["github_actions"] is False
    assert len(p["chunked_stations"]) == 23
    assert len(REPORT["station_sha256"]) == 105 and len(REPORT["errors"]) == 7
    assert set(REPORT["station_sha256"]) | set(REPORT["errors"]) == set(
        nv.fetch.targets()
    )
    assert all(
        s["metric"] is None and s["complete"] is None
        for s in REPORT["stations"]
        if s["id"] in REPORT["errors"]
    )
    for f in [nv.MANUAL_OUT, impact.OUT]:
        assert not re.search(
            rb"owner|mailing|situs|assessor|legal_description", f.read_bytes(), re.I
        )


def test_west_and_alaska_are_independent():
    assert REPORT["accepted"] and nv.accepted(REPORT["controls"])
    assert all(w["abs_delta"] == 0 for r in REPORT["controls"] for w in r["years"])
    ak = REPORT["alaska"]
    assert not ak["accepted"] and not ak["added"]
    assert len(ak["checks"]) == 51 and sum(c["agrees"] for c in ak["checks"]) == 32
    assert all(
        "different_complete_seasons" in c["reasons"]
        for c in ak["checks"]
        if not c["agrees"]
    )
    assert [
        w["abs_delta"]
        for c in ak["checks"]
        for w in c["years"]
        if w["abs_delta"] is not None
    ] == [0] * 429
    assert ak["before"] == ak["after"]
    assert all(v["verdict"] == "not_validated" for v in ak["after"].values())


def test_r0_refits():
    assert REPORT["rule"] == "R0" and REPORT["D_star"] == nv.us.D_STAR
    assert {s["id"] for s in REPORT["stations"] if s["metric"]} == {
        "549:NV:SNTL",
        "750:NV:SNTL",
        "2170:NV:SNTL",
        "807:WY:SNTL",
    }
    assert all(
        s["metric"]["years"] == list(nv.comparison.YEARS)
        for s in REPORT["stations"]
        if s["metric"]
    )
    assert REPORT["nevada"]["newly_qualified"] == [331, 346, 347]
    for cell in REPORT["nevada"]["cells"]:
        added = nv.nearby(cell["lat"], cell["lon"], REPORT["stations"])
        if not added:
            assert cell["after"] == cell["before"]
        else:
            assert set(cell["after"]["stations"]) == set(cell["before"]["stations"]) | {
                s["id"] for s in added
            }
    for name, digest in REPORT["baseline_files"].items():
        assert nv.us.file_digest(nv.ROOT / name) == digest


def test_dossier_and_existing_terrain_limits():
    assert SHADOW["shadow_only"] and SHADOW["manifest_sha256"] == nv.MANUAL_SHA256
    assert len({s["id"] for s in SHADOW["dossiers"]}) == 39
    for s in SHADOW["dossiers"]:
        assert s["shadow_only"] and not s["fit_changed"]
        for point, key in [
            ("fit_point", "nearest_to_fit"),
            ("center", "nearest_to_center"),
        ]:
            assert impact.nearest(s[point], REPORT["stations"]) == s[key]
            assert s[key]["km"] > REPORT["radius_km"]
    assert len(SHADOW["other_r0_grids"]) == len(REPORT["other_cells"]) == 22
    assert all(
        (r["before"]["floor_m"] is None) == (r["after"]["floor_m"] is None)
        for r in SHADOW["other_r0_grids"]
    )
    assert [
        r["cell"]
        for r in SHADOW["changed_shadow_cells"]
        if r["after"]["floor_m"] is not None
    ] == [347]
    jarbidge = next(v for v in SHADOW["nevada_existing_terrain"] if v["cell"] == 347)
    assert (
        jarbidge["terrain_ready"] == 252
        and jarbidge["max_vertical_m"] < nv.us.screening_relief_m()
    )


def test_wyoming_terrain_ready_cells_outside_new_station_coverage():
    study = json.loads((nv.ROOT / "data/snowrecon_us_wy_terrain_first.json").read_bytes())
    terrain = [r for r in study["rows"] if r["terrain_ready"]]
    assert len(terrain) == study["terrain_ready"] == 56
    cells = {r["cell"]: r for r in study["cells"]}
    for key in {r["cell"] for r in terrain}:
        c = cells[key]
        assert not nv.nearby(c["lat"], c["lon"], REPORT["stations"])
