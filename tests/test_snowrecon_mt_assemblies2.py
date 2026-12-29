import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_mt_assemblies2 as wave
    from check_snowrecon_privacy import check_us_metrics


def test_frontage_counts_boundary_once():
    parcel = sh.box(0, 0, 100, 100)
    fee = sh.STRtree([sh.box(-20, 0, 0, 100), sh.box(-30, 20, 0, 90), sh.box(50, 100, 80, 110)])
    assert wave.frontage(parcel, fee) == 130
    assert wave.frontage(parcel, sh.STRtree([sh.box(101, 0, 130, 100)])) == 0


@pytest.mark.parametrize("blocked", ["public", "tribal"])
def test_shared_edge_cap_and_no_bridge(blocked):
    parcels = {i: sh.box(i * 20, 0, i * 20 + 20, 20) for i in range(7)}
    parcels[7] = sh.box(0, -10, 19.999, 0)
    grow = wave.asm.grow
    assert list(grow((0,), parcels, lambda k: True, lambda k: 0)) == [tuple(range(n)) for n in range(2, 6)]
    barrier = sh.STRtree([sh.box(21, 1, 39, 19)])
    empty = sh.STRtree([])
    trees = (barrier, empty, empty) if blocked == "public" else (empty, empty, barrier)
    with patch.object(wave.recovery, "context", return_value=trees):

        def eligible(k):
            return not wave.recovery.exclusion(parcels[k], {"PropType": "Improved Property"}, "MT")

        assert not list(grow((0,), parcels, eligible, lambda k: 0))


def test_allowlist():
    fields = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
    assert wave.FIELDS == wave.sweep.FIELDS == wave.asm.service("MT", "Park")[1] == fields
    properties = dict.fromkeys(fields.split(","))
    with pytest.raises(ValueError):
        wave.asm.checked([dict(properties=dict(properties, extra=None), geometry=None)], fields)


def test_no_regression():
    wave.validate(wave.OUT, check_us_metrics)
    seeds = wave.read(wave.OUT / "seeds.json")
    assert seeds["decisions"] == wave.decisions()
    # Source decision snapshot on b35951c6, including all #240 Montana groups.
    assert (
        wave.digest(seeds["decisions"])
        == "9c5db1ac7295bd2f4e119fac19bb8019a5b9cd5f1e74e8c8b977a6a8a6c65d5d"
    )
    assert set(seeds["regeneration"]) == {"a", "b"}
    assert all(len(h) == 64 for h in seeds["regeneration"].values())
    excluded = set(wave.read(wave.asm.OUT / "assemblies.json")["parcels"])
    for row in seeds["rows"]:
        assert not excluded.intersection(row["id"].split("-"))
        assert row["floor_m"] is not None and row["binding_gate"] not in ("floor", "steep")
    prior, passes = wave.prior()
    for row in wave.read(wave.OUT / "assemblies.json")["rows"]:
        assert row["area"].endswith(", MT")
        assert not wave.asm.existing(wave.members(row), prior, passes)


def test_discretion():
    row = next(r for r in wave.read(wave.OUT / "index.json")["rows"] if r["passed"])
    for value, tier in [(145, "discretion"), (144.9999, "fail"), (150, "pass")]:
        row["return_15_25_m"] = value
        wave.us.apply(row)
        assert row["calibration"]["tier"] == tier
        assert row["passed"] is (tier == "pass")


def test_extensions_are_not_new_sites():
    report = wave.read(wave.OUT / "report.json")
    assert report["new_pass_sites"] == 0
    assert report["extension_sites"] == report["distinct_pass_sites"] == 2
    passes = {r["snowrecon_id"] for r in wave.read(wave.OUT / "index.json")["rows"] if r["passed"]}
    assert len(passes) == 20 and set(report["extensions"]) == passes
    assert "ASM-MT-D69DA6EA1AD53120" in report["extensions"]["ASM-MT-3FFC3E889881C72E"]
    assert "ASM-MT-3C220778867CD07B" in report["extensions"]["ASM-MT-1BA943C07878D7E9"]
