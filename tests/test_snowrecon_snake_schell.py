import json
from itertools import combinations
from pathlib import Path
import sys
from unittest.mock import patch

from shapely.geometry import box

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_snake_schell as scan


def test_separation():
    previous = json.loads(Path(__file__).with_name("snake_schell_windows.json").read_bytes())
    assert set(map(int, previous)) == {
        151,
        152,
        162,
        163,
        164,
        165,
        167,
        170,
        172,
        173,
        183,
        184,
        185,
        186,
        189,
        190,
        192,
    }
    new = [box(*b) for b in scan.WINDOWS.values()]
    for a, b in combinations(new, 2):
        assert not a.intersection(b).area
    for pr, source in previous.items():
        assert source["windows"] and len(source["commit"]) == 40
        for name, b in source["windows"].items():
            assert all(not a.intersection(box(*b)).area for a in new), (pr, name)


def test_published_early_stop():
    fits = json.loads((scan.OUT / "fits.json").read_bytes())
    report = json.loads((scan.OUT / "report.json").read_bytes())
    assert fits.keys() == report["zones"].keys() == scan.WINDOWS.keys()
    assert json.loads((scan.OUT / "plots.json").read_bytes()) == {"rows": []}
    assert report["passes"] == report["distinct_pass_sites"] == 0
    for name, (w, s, e, n) in scan.WINDOWS.items():
        f = fits[name]
        assert f["bounds"] == [w, s, e, n] and (f["lat"], f["lon"]) == ((s + n) / 2, (w + e) / 2)
        r = report["zones"][name]
        assert r["screened"] == r["outside"] + r["public"] + r["tribal"] + r["private_proxy"]
        if r["private_proxy"]:
            assert r["max_private_m"] < f["floor_m"] - scan.CFG["near_floor_se"] * f["se_m"]
        assert all(
            r[k] == 0
            for k in (
                "above_floor_minus_se",
                "above_floor",
                "assemblies",
                "passes",
                "distinct_pass_sites",
                "discretion",
                "near",
                "unverified",
            )
        )
    ref = fits["Snake South"]
    assert (ref["n"], round(ref["r2"], 2), round(ref["floor_m"]), round(ref["se_m"])) == (
        6,
        0.61,
        3066,
        178,
    )


def test_mask_and_land_policy():
    z = scan.np.array([[2800.0, 3000.0, 3149.0, 2700.0, 3000.0, 3150.0]])
    fit = dict(floor_m=3000, se_m=100)
    assert scan.terrain_mask(z, fit).tolist() == [[False, False, False, False, True, True]]
    assert not scan.public_fee("PVT")
    assert all(scan.public_fee(k) for k in ("FED", "LOC", "STAT", "NGO", "DIST", None))


def test_parcel_query_allowlist(tmp_path):
    import pytest

    with patch.object(scan, "CACHE", tmp_path), patch.object(scan.requests, "get") as get:
        get.return_value.json.return_value = {
            "features": [{"properties": {"APN": "1", "extra": "2"}, "geometry": {}}]
        }
        with pytest.raises(ValueError, match="Unexpected fields"):
            scan.query("Snake South", "lots", box(*scan.WINDOWS["Snake South"]))
        assert get.call_args.kwargs["params"]["outFields"] == "APN"
        assert not list(tmp_path.iterdir())


def test_no_empty_result_if_terrain_survives(tmp_path):
    import pytest

    with patch.object(scan, "OUT", tmp_path), patch.object(scan, "setup"), patch.object(
        scan, "tribal_areas"
    ), patch.object(scan, "screen", return_value={"above_floor_minus_se": 1}):
        with pytest.raises(ValueError, match="Terrain survived"):
            scan.publish()
        assert not list(tmp_path.iterdir())


def test_public_output_is_aggregate_only(tmp_path):
    import pytest
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        from check_snowrecon_privacy import check_snake_schell

    check_snake_schell(scan.OUT)
    for path in scan.OUT.glob("*.json"):
        (tmp_path / path.name).write_bytes(path.read_bytes())
    path = tmp_path / "report.json"
    report = json.loads(path.read_bytes())
    report["zones"]["Snake South"]["extra"] = "unexpected"
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="White Pine"):
        check_snake_schell(tmp_path)
