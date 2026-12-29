from collections import Counter
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import box

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import check_truckee
    from snowrecon_inputs import cached_payload, dependencies
    import snowrecon_truckee as t
    import snowrecon_sierra_evidence as evidence
    from check_snowrecon_polygons import check_inholdings
    from snowrecon_rich import distinct_pass_sites


def read(key):
    return json.loads((t.OUT / (key + ".json")).read_bytes())


def test_windows_and_fit_table():
    fits = read("fits")
    assert len(fits) == len(t.WINDOWS) == 12
    cells = []
    for name, b in t.WINDOWS.items():
        fit = fits[name]
        assert tuple(fit["bounds"]) == b and fit["n"] >= 6 and fit["r2"] >= 0.4
        assert fit["floor_m"] is not None and fit["se_m"] > 0
        cell = box(*b)
        if name.startswith("Elko"):
            assert b[3] < 42 and not cell.intersection(box(-115.62, 41.66, -115.22, 41.95)).area
        else:
            assert b[2] < -120
        assert all(not cell.intersection(old).area for old in cells)
        assert all(not cell.intersection(box(*bounds)).area for county, bounds in t.carson.WINDOWS.values())
        cells.append(cell)


@pytest.mark.parametrize(
    "state,county,allowed",
    [
        ("CA", None, {"PARCEL_APN", "FIPS_CODE", "COUNTYNAME"}),
        ("NV", "Elko", {"APN", "Acres", "County", "PIN"}),
    ],
)
def test_parcel_outfields(tmp_path, monkeypatch, state, county, allowed):
    monkeypatch.setattr(t.west, "CACHE", tmp_path)
    monkeypatch.setitem(t.west.ZONES, "test", next(iter(t.WINDOWS.values())))
    monkeypatch.setitem(t.west.PARCELS, "test", t.source(state, county))
    with patch.object(t.requests, "get") as get:
        get.return_value.json.return_value = {"features": []}
        t.west.download("test", "lots")
        assert set(get.call_args.kwargs["params"]["outFields"].split(",")) == allowed


def test_truckee_inventory_and_gates():
    rows = read("plots")["rows"]
    report = read("report")
    assert report["passes"] == report["distinct_pass_sites"] == distinct_pass_sites(rows) == 4
    assert report["new_pass_sites"] == sum(r["passed"] and not r["mapped_lifts"] for r in rows) == 3
    assert report["tiers"] == Counter(r["tier"] for r in rows) == {"pass": 4, "near": 3}
    assert report["ambiguous_or_changed"] == 0
    assert not any(zone["tiers"] for name, zone in report["zones"].items() if name.startswith("Elko"))
    with patch.object(sys, "path", [str(t.OUT.parents[2] / "scripts"), *sys.path]):
        assert not check_inholdings(rows)
    t.validate(rows)
    rows[0]["parcels"][0]["extra"] = 1
    with pytest.raises(ValueError):
        t.validate(rows)


def test_capacity_and_discretion():
    rows = read("evidence")
    assert len(rows) == 3
    for key, v in rows.items():
        assert v["active_field"] == "private_days"
        assert v["tier"] == "pass" and v["private_days"] == v["gates"]["capacity"]["value"] >= 3
        assert v["base_usfs"]["passed"] is False and v["base_usfs"]["osv_status"] == "unknown"
        for added in v["also_in"]:
            assert added["shared_m"] >= 20
            assert all(added[k] == x for k, x in evidence.decision(added).items())
            if added["tier"] == "discretion":
                assert all(g["pass"] is not None for g in added["gates"].values())
    assert rows["NV-ELKO-7070007-7080091"]["base_usfs"]["wilderness_m"] > 3000
    a = dict(rows["NV-ELKO-7070007-7080091"]["also_in"][0], return_15_25_m=145)
    assert evidence.decision(a)["tier"] == "discretion"
    a.update(private_days=None, vert_above_snowline_m=None, ski_ac_above_floor=None)
    assert evidence.decision(a)["tier"] == "unverified"
    a.update(return_15_25_m=144.999)
    assert evidence.decision(a)["tier"] == "fail"


def test_nevada_gate_orders():
    windows = json.loads((t.OUT.parents[1] / "nevada/report.json").read_bytes())["windows"]
    counts = sum((Counter(w["published_failures"]) for w in windows.values()), Counter())
    assert counts == {"intermediate": 63, "steep": 13, "road": 7}
    santa = next(
        v for v in windows["Santa Rosa"]["decisions"] if v["snowrecon_id"] == "NV-HUMBOLDT-4014113"
    )
    assert santa["tier"] == "unverified" and santa["binding_gate"] == "return"


def test_discretion_requires_every_gate_known():
    for folder in (t.OUT.parents[1] / "nevada", t.OUT.parent / "carson", t.OUT):
        name = "plots.json" if folder == t.OUT else "index.json"
        for v in json.loads((folder / name).read_bytes())["rows"]:
            if v["tier"] == "discretion":
                assert None not in v["gates"].values()
                assert list(v["gates"].values()).count(False) == 1
                assert not v["passed"]
            if v["snowrecon_id"] == "NV-HUMBOLDT-4014113":
                assert v["tier"] == "unverified"
                assert v["gates"]["capacity"] is v["gates"]["floor"] is None


def test_active_capacity_from_original_pairs():
    saved = read("evidence")
    for row in evidence.bases():
        record = saved[row["snowrecon_id"]]
        assert row["private_days"] == record["private_days"]
        assert (
            row["private_days"]
            == t.us.capacity(row["ski_ac_above_floor"], row["vert_above_snowline_m"])[t.CFG["active"]][
                "days_without_refill"
            ]
        )
        assert evidence.decision(row)["tier"] == record["tier"] == "pass"
        assert evidence.decision(dict(row, private_days=None))["tier"] == "unverified"


def test_no_california_floor_from_inland_inventory():
    with patch.object(t.us, "floor", side_effect=AssertionError), patch.object(
        t, "stations", return_value=([], {})
    ), patch.object(t.carson, "floor_for", return_value=dict(floor_m=None, se_m=None)) as sierra:
        assert t.fit_at(39.4, -120.3)["floor_m"] is None
        sierra.assert_called_once_with((39.4, -120.3), [], {})


def test_truckee_stamp_and_shared_privacy():
    assert cached_payload(t.PRODUCT) == {"rows": read("plots")["rows"]}
    for name in ("fits", "evidence", "report"):
        assert f"docs/snowrecon_us/truckee/{name}.json" in dependencies(t.PRODUCT)
    with patch.object(sys, "path", [str(t.OUT.parents[2] / "scripts"), *sys.path]):
        check_truckee.privacy(t.OUT)


@pytest.mark.parametrize("name", ["fits", "report", "evidence", "plots"])
def test_truckee_rejects_unexpected_nested_fields(tmp_path, name):
    for file in t.OUT.iterdir():
        if file.name != name + ".json":
            (tmp_path / file.name).symlink_to(file)
    data = read(name)
    if name == "fits":
        target = data["Elko 116.0"]
    elif name == "report":
        target = data["zones"]["Elko 116.0"]["counts"]["Elko"]
    elif name == "plots":
        target = data["rows"][0]["parcels"][0]
    else:
        target = data["NV-ELKO-7070007-7080091"]["also_in"][0]["gates"]["capacity"]
    target["extra"] = 1
    (tmp_path / (name + ".json")).write_text(json.dumps(data))
    with patch.object(sys, "path", [str(t.OUT.parents[2] / "scripts"), *sys.path]), pytest.raises(
        ValueError
    ):
        check_truckee.privacy(tmp_path)
