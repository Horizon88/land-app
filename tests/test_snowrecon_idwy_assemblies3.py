from collections import Counter
from pathlib import Path
from unittest.mock import patch
import sys
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_idwy_assemblies3 as d
    from snowrecon_public_contact import public_contact
    from check_snowrecon_privacy import check_us_metrics


def test_shared_contact():
    assert d.contact is public_contact
    p = sh.box(0, 0, 50, 50)
    fee = sh.box(53, 0, 100, 50)
    assert d.contact(p, fee, 0) == 0 and d.contact(p, fee, 5) > 0
    # PAD-US WY fee intersected with this #240 parcel envelope plus 50 m, EPSG 32612.
    fixture = d.read(Path(__file__).parent / "fixtures/idwy3_fee.json")
    row = next(
        r for r in d.read(d.first.OUT / "index.json")["rows"] if d.first.identity(r) == fixture["id"]
    )
    assert row["passed"] and row["usfs_adjacent"]
    parcel = d.swan.project(row["geometry"])
    tree = sh.STRtree([sh.geometry.shape(g) for g in fixture["fee"]])
    lengths = [d.contact(parcel, tree, t) for t in d.TOLS]
    assert lengths == pytest.approx(fixture["metres"], abs=0.0001)
    assert lengths[0] == 0 and lengths[2] > 0


def test_evidence():
    d.validate(check_us_metrics)
    s = d.read(d.OUT / "seeds.json")
    assert s["counts"] == {"240": 54, "246": 41}
    assert {
        k: sum(x[k] for x in s["contact_counts"].values()) for k in ("screened", "0", "5", "10", "20")
    } == {"screened": 953, "0": 0, "5": 121, "10": 142, "20": 214}
    assert d.digest(d.snapshots()) == "a8cc3e5c7c0889da2d75f528f0bf1c0918cf6a9195cfcb003c7f229ce1eb5ed8"
    report = d.read(d.OUT / "report.json")
    assert report["passes"] == 4 and report["distinct_pass_sites"] == 1 and report["new_pass_sites"] == 0
    assert report["by_mode"]["contact"]["passes"] == 0
    assert not report["sublette_pass"] and sum(report["sublette"].values()) == 11
    assert not any(r["pending"] for r in d.read(d.OUT / "plan.json")["rows"])


def test_growth():
    rows = d.read(d.OUT / "assemblies.json")["rows"]
    assert max(len(r["parcels"]) for r in rows) == d.CAP == 8
    for r in rows:
        assert r["growth"] == "return" and d.first.connected(r["parcels"], r["links"])
        assert all(e["m"] >= 20 for e in r["links"])
        assert not r["public_crossed"] and not r["tribal_crossed"]
    assert not d.first.connected(["a", "b"], [dict(left="a", right="b", m=19.999)])


@pytest.mark.parametrize("tribal", [True, False])
def test_no_bridge(tribal):
    polys = {str(i): sh.box(20 * i, 0, 20 * (i + 1), 20) for i in range(3)}
    land = sh.STRtree([sh.box(21, 0, 24, 5)])
    empty = sh.STRtree([])
    context = (empty, empty, land) if tribal else (land, empty, empty)
    with patch.object(d.rec, "context", return_value=context), patch.object(
        d, "inventory", return_value=(polys, {k: {} for k in polys})
    ), patch.object(d.rec, "counties", return_value={"Valley": (None, sh.box(-180, -90, 180, 90))}):
        net = d.network(dict(area="Valley, ID", starts=[dict(parcels=["0"], id="start")]))
        assert net["parts"] == ["0"]


def test_discretion():
    row = next(r for r in d.read(d.OUT / "index.json")["rows"] if r["tier"] == "discretion")
    assert not row["passed"] and row["calibration"]["shortfall"]["value"] == row["return_15_25_m"]
    for value, tier in [(145, "discretion"), (144.999999, "fail"), (150, "pass")]:
        row["return_15_25_m"] = value
        d.us.apply(row)
        assert row["calibration"]["tier"] == tier
    row["return_15_25_m"] = 149
    row["calibration"]["ski_ac_above_floor"] = None
    d.us.apply(row)
    assert row["calibration"]["tier"] == "unverified"


def test_sources():
    for county, spec in d.read(d.ids.OUT / "sources.json").items():
        if spec["status"] == "available" and county not in d.wave.gaps.GAPS:
            assert d.wave.service("ID", county)[1] == spec["outFields"]
    for county in d.wave.gaps.GAPS:
        assert d.wave.service("ID", county)[1] == d.rec.FIELDS["gaps"]
    assert d.wave.service("WY", "Lincoln")[1] == d.rec.FIELDS["wy"]
    for state, county in [("MT", "Park"), ("ID", "Custer"), ("ID", "Lewis")]:
        with pytest.raises(ValueError):
            d.wave.service(state, county)
    with pytest.raises(ValueError):
        d.first.checked([dict(geometry=None, properties=dict(parcelnb=None, extra=1))], "parcelnb")
    with pytest.raises(ValueError):
        d.check_fields([dict(extra=1), {}, {}, {}, {}])
