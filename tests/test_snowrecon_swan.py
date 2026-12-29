import json
from pathlib import Path
from itertools import combinations

from shapely.geometry import box

import sys
from unittest.mock import patch
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_swan as scan
    from check_snowrecon_privacy import check_swan


def test_windows():
    inventory = json.loads(Path(__file__).with_name("swan_windows.json").read_text())
    assert set(
        "151 152 163 165 170 172 185 186 184 164 162 167 173 183 bear-river or-central-cascades".split()
    ) <= set(inventory)
    windows = [box(*scan.mt.bounds(*center)) for center in scan.WINDOWS.values()]
    for a, b in combinations(windows, 2):
        assert a.intersection(b).area == 0
    for ref, source in inventory.items():
        assert source["windows"]
        for name, bounds in source["windows"].items():
            assert all(not w.intersection(box(*bounds)).area for w in windows), (ref, name)


def test_reference_fits():
    table = json.loads((scan.OUT / "fits.json").read_text())
    for name, expected in [("swan", (7, 0.83, 1654, 66)), ("big-belt", (7, 0.82, 2077, 46))]:
        r = table[name]
        assert (r["n"], round(r["r2"], 2), round(r["floor_m"]), round(r["se_m"])) == expected


def test_transitive_sites():
    rows = [dict(parcel=k, passed=True) for k in ("1+2", "4+5", "2+4", "6")]
    rows.append(dict(parcel="5+6", passed=False))
    assert scan.pass_sites(rows) == [["1", "2", "4", "5"], ["6"]]


def test_parcel_boundary(tmp_path, monkeypatch):
    fields = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
    monkeypatch.setattr(scan, "CACHE", tmp_path)
    offsets = []

    def query(url, args):
        assert url == scan.DNRC
        if args.get("returnCountOnly"):
            return {"count": 2}
        assert args["outFields"] == fields
        offsets.append(args["resultOffset"])
        data = dict.fromkeys(fields.split(","))
        data.update(PropType="Vacant Land", PARCELID=str(len(offsets)))
        return {"features": [dict(properties=data)]}

    monkeypatch.setattr(scan.mt, "query", query)
    assert len(scan.parcels("swan")) == 2
    assert offsets == [0, 2000]
    path = next(tmp_path.glob("*.json"))
    data = json.loads(path.read_text())
    data["features"][0]["properties"]["extra"] = 1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unexpected parcel fields"):
        scan.parcels("swan")


def test_fits_precede_fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "OUT", tmp_path)
    monkeypatch.setattr(scan, "fits", lambda: {"swan": 1})
    (tmp_path / "fits.json").write_text("{}")
    with pytest.raises(ValueError, match="Publish current"):
        scan.ready()


def test_shard_and_funnel():
    read = lambda key: json.loads((scan.OUT / (key + ".json")).read_text())
    report = read("report")
    data = read("index")
    rows = data["rows"]
    assert report["fits"] == read("fits")
    assert set(scan.WINDOWS) == set(report["windows"]) == set(report["fits"])
    assert all(scan.bounds(k)[2] < -111.49 for k in scan.WINDOWS if k.startswith("madison"))
    for name, stats in report["windows"].items():
        n = lambda k: stats.get(k, 0)
        assert n("screened") == n("public") + n("tribal") + n("private")
        assert n("private") >= n("in_mask") == n("singles")
        assert n("singles") + n("assemblies") == sum(
            n(k) for k in ("invalid", "road_reject", "relief_reject", "routed")
        )
        assert n("routed") == sum(n(k) for k in scan.TIERS)
        if report["fits"][name]["floor_m"] is None:
            assert n("pass") == n("discretion") == 0
    assert len({r["parcel"] for r in rows}) == len(rows)
    assert data["passes"] == sum(r["passed"] for r in rows) == report["tiers"]["pass"]
    assert scan.pass_sites(rows) == report["sites"]
    assert len(report["sites"]) == data["distinct_pass_sites"]
    for r in rows:
        assert r["passed"] is all(v is True for v in r["gates"].values())
        assert r["passed"] is (r["tier"] == "pass")
        if r["passed"]:
            assert r["floor_m"] is not None
            assert r["vert_above_snowline_m"] >= scan.us.CFG["minimum_vertical_m"]
            assert r["calibration"]["gates"]["capacity"]["value"] >= scan.us.CFG["capacity_target_days"]
        geom = scan.project(r["geometry"])
        assert geom.is_valid and geom.area == pytest.approx(r["m2"])
        assert scan.mt.inverse(geom.centroid.x, geom.centroid.y) == pytest.approx(
            (r["lon"], r["lat"]), abs=1e-8
        )
        assert sh.geometry.shape(r["neighbors"]).is_valid
        if "+" in r["parcel"]:
            assert r["m2"] <= 2000000
    check_swan(scan.OUT)


def test_public_fee_and_tribal_exclusion():
    for code in ("FED", "STAT", "LOC", "CNTY", "TRIB", "UNK", None, "PVT"):
        assert scan.public_fee({"properties": {"Own_Type": code}}) is (code != "PVT")
    table = json.loads((scan.OUT / "report.json").read_bytes())
    assert table["windows"]["swan-west"]["tribal"] > 0
    assert table["windows"]["swan-west"]["in_mask"] == 0


@pytest.mark.parametrize(
    "gate,tier",
    [("floor", "fail"), ("capacity", "fail"), ("vertical", "discretion"), ("intermediate", "discretion")],
)
def test_single_shortfall_requires_verified_floor_and_capacity(gate, tier):
    row = json.loads((scan.OUT / "index.json").read_bytes())["rows"][0]
    row["gates"][gate] = False
    c = row["calibration"]
    c["models"][scan.us.CFG["active"]]["days_without_refill"] = 1 if gate == "capacity" else 4
    row["drop"] = 147 if gate == "vertical" else 200
    row["return_15_25_m"] = 149.0219517448627 if gate == "intermediate" else 155
    if gate == "floor":
        c["vert_above_floor_m"] = 147
    result = scan.verdict(row)
    assert result["tier"] == tier and result["binding_gate"] == gate
    assert ("shortfall" in result) == (tier == "discretion")
    if gate == "intermediate":
        assert result["shortfall"]["margin"] == -0.9780482551373
        row["gates"].update(floor=None, capacity=None)
        assert scan.verdict(row)["tier"] == "unverified"
        row["gates"].update(floor=False, capacity=True)
        assert scan.verdict(row)["tier"] == "fail"


def test_swan_rejects_floor_discretion(tmp_path):
    # A valid #176 floor exception must not escape the stricter Swan adjudication.
    for name in ("fits.json", "report.json", "README.md"):
        (tmp_path / name).write_bytes((scan.OUT / name).read_bytes())
    data = json.loads((scan.OUT / "index.json").read_bytes())
    row = data["rows"][0]
    row["calibration"]["vert_above_floor_m"] = 147
    scan.us.apply(row)
    assert row["calibration"]["tier"] == "discretion"
    row.update(tier="discretion", binding_gate="floor")
    (tmp_path / "index.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Swan gate decision"):
        check_swan(tmp_path)
