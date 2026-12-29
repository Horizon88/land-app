import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_pnw_assemblies as checker
    import snowrecon_pnw_assemblies as a


def test_packet():
    checker.check(a.OUT)
    data = a.read(a.OUT / "shadow_dossier.json")
    assert len(data["rows"]) == 20
    assert all(
        v["rungs"][0]["binding_gate"] == "floor"
        and v["rungs"][0]["shadow_tier"] == "unverified"
        for v in data["rows"]
    )
    assert {
        s: {k: len(v) for k, v in groups.items()} for s, groups in data["sites"].items()
    } == {"OR": {"R1": 0, "R2": 1}, "WA": {"R1": 4, "R2": 11}}
    assert data["sites"]["OR"]["R2"] == [["Baker:10S43E02300"]]
    shadow = a.read(a.ROOT / "or-gaps/shadow.json")
    for state in ("OR", "WA"):
        for k, t in enumerate(shadow["summary"][state]["rungs"], 1):
            assert t["distinct_shadow_sites"] == len(data["sites"][state]["R" + str(k)])
            assert t["shadow_passes"] == sum(
                r["state"] == state and r["rungs"][k]["shadow_tier"] == "pass"
                for r in data["rows"]
            )


def test_seeds_and_discretion():
    plan = a.read(a.OUT / "plan.json")
    assert set(plan) == {
        "status",
        "minimum_free_bytes",
        "scratch_limit_bytes",
        "estimated_bytes",
        "cells",
        "seeds",
        "minimum_shared_m",
        "max_parcels",
    }
    rows = a.seeds()["rows"]
    assert len(rows) == 12 and len({r["cell"] for r in rows}) == 8
    assert all(
        r["floor_m"] is not None and r["binding_gate"] not in {"floor", "steep"}
        for r in rows
    )
    for deck in a.DECKS:
        for v in a.deck(deck):
            if v["binding_gate"] in {"floor", "steep"}:
                assert not a.eligible(v)
            if a.eligible(v) and v["tier"] == "discretion":
                assert v["passed"] is False and v["floor_verdict"] == "pass"
                gates = v["calibration"]["gates"]
                assert all(g["pass"] is not None for g in gates.values())
                (failed,) = [k for k, g in gates.items() if not g["pass"]]
                assert failed in ("vertical", "intermediate")
                assert -a.us.CFG["discretion_margin_m"] <= gates[failed]["margin"] < 0


def test_source_keys():
    assert a.pnw.SOURCES["WA"][1] == "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"
    assert a.pnw.SOURCES["Baker"][1] == "MapTaxlot"


def test_reject_extra_metadata(tmp_path):
    import shutil

    folder = tmp_path / "packet"
    shutil.copytree(a.OUT, folder)
    p = folder / "shadow_dossier.json"
    data = a.read(p)
    data["rows"][0]["rungs"][0]["stations"][0]["extra"] = True
    a.pnw.save(p, data)
    with pytest.raises(ValueError, match="station"):
        checker.check(folder)


def test_rankings_preserved():
    fingerprints = {
        "pnw-sweep": "765307585f4069fe79a2d9179b0a91b6c24daa9332082b3f0aaa1f847472118b",
        "pnw-recovery": "d794ccc6faeda52723a67b5a5e925c9e7160180c540e7435594272941e6bd32a",
        "wa-west": "84159427917394f2d19939413bad6a8c52ac448deeecb2412b2660deed03d113",
        "south-cascades": "3c0704ce733fa7753b54975ca9210fb145ae4c17437df99800686220c91ee913",
        "warners-east-cascades": "4ea12968f53a862065b577591c1537ed1d32959b1c6e9065c4f785a18352f775",
        "east-or": "ef060c86975c4b5b0e3c4699379b28eb91ff93fd7fd8af0b3685522fd631d7e6",
        "or-gaps": "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
    }
    for slug, digest in fingerprints.items():
        data = [(r["snowrecon_id"], r["tier"], r["passed"]) for r in a.deck(slug)]
        assert hashlib.sha256(json.dumps(data).encode()).hexdigest() == digest
