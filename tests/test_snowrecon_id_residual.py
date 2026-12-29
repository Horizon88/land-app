"""Offline replay of the residual screen and the unchanged published decisions."""

import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_id_residual as residual
    import snowrecon_id_sweep as sweep


def test_coverage_and_exclusions():
    residual.validate()
    report = residual.read("id-residual/report")
    cells = report["r0"]
    assert (cells["inside"], cells["qualified"], cells["without_fit"]) == (196, 54, 142)
    selected = [
        (c["county"], c["cell"], c["eligible_pixels"])
        for c in cells["county_parts"]
        if c["outcome"] == "screened"
    ]
    assert selected == [("Bonneville", 66, 20763)]
    assert len(cells["untested_cells"]) == 24
    assert all(c["eligible_pixels"] > 0 and c["floor_m"] is not None for c in cells["untested_cells"])
    assert report["screen"]["layers"]["Bonneville"]["excluded"] == {"public": 20}
    assert report["screen"]["unique_records"] == 20 and report["screen"]["also_in"] == []
    assert report["screen"]["private_seeds"] == report["assemblies"] == report["routed"] == 0
    assert report["disk"]["peak_scratch_bytes"] <= 1.5 * 2**30
    assert min(report["disk"]["free_before"], report["disk"]["free_after"]) >= 5 * 2**30


def test_sources():
    sources = residual.read("id-residual/sources")["counties"]
    for n, c in sources.items():
        assert c["state_count"] == 0
        assert any(a["url"].startswith(residual.HUB) for a in c["tried"])
        if n in residual.RESTRICTED:
            assert c["status"] == "restricted" and not c["layers"]
            assert not any(a.get("method") == "POST" for a in c["tried"])
    assert sources["Custer"]["tried"][-1]["error"] == 403
    for n in ("Lemhi", "Adams", "Gem", "Cassia", "Caribou"):
        assert sources[n]["excluded_catalog_ids"]
    assert {k for k, v in sources.items() if v["status"] == "found"} == {
        "Jefferson",
        "Twin Falls",
        "Bonneville",
    }


def test_fields(monkeypatch):
    expected = {
        "Bonneville": "pin",
        "Apr": "parcelnumb,parcelnu_1,parcelnu_2",
        "April": "parcelnumb,parcelnu_1,parcelnu_2",
        "Original": "pin",
        "Twin Falls": "PARCEL_ID,Acres",
        "Jefferson": "PIN,ACRES",
    }
    assert {k: v[1] for k, v in residual.LAYERS.items()} == expected
    monkeypatch.setattr(sweep, "query", lambda url, fields, where, params: params)
    monkeypatch.setattr(residual, "disk", lambda: None)
    for label, fields in expected.items():
        args = dict(f="geojson", outFields=fields)
        assert residual.query(label, args) == args
        for unsafe in ({}, dict(args, outFields="*"), dict(args, outFields=fields + ",extra")):
            with pytest.raises(ValueError):
                residual.query(label, unsafe)


def test_shadow_only_and_prior_ids():
    r = residual.read("id-residual/report")
    original = residual.read("mtid-gaps/shadow")["summary"]["states"]["ID"]
    assert r["r2"]["shadow_only"] is True
    assert {k: r["r2"][k] for k in original} == original
    assert original["shadow_passes"] == 20 and original["distinct_shadow_sites"] == 13
    assert r["new_sites"] == r["passes"] == r["distinct_pass_sites"] == r["tiers"]["discretion"] == 0
    decks = ["id-sweep", "mtidwy-assemblies", "idwy-assemblies-2", "idwy-assemblies-3", "idwy-newsites"]
    decisions = [
        [x["snowrecon_id"], x["tier"], x["passed"]]
        for d in decks
        for x in residual.read(d + "/index")["rows"]
    ]
    # All 453 published decisions on 0c266ca5.
    assert (
        hashlib.sha256(json.dumps(sorted(decisions)).encode()).hexdigest()
        == "216fb15d5820dab64c80916ed1c8265cb7c3e05047ba1d583fcbde48e6569165"
    )
