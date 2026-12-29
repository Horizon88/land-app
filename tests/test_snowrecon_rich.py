import json
from itertools import combinations
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import box

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_rich as rich
    import check_snowrecon_privacy
    from check_snowrecon_polygons import check_inholdings


def read(name):
    return json.loads((rich.OUT / (name + ".json")).read_bytes())


def test_window_separation():
    previous = json.loads(Path(__file__).with_name("snake_schell_windows.json").read_bytes())
    assert {"167", "183", "190"} <= previous.keys()
    new = [box(*b) for b in rich.WINDOWS.values()]
    for a, b in combinations(new, 2):
        assert not a.intersection(b).area
    old = [box(*b) for pr in previous.values() for b in pr["windows"].values()]
    old.extend(
        box(*v["bounds"])
        for v in json.loads((rich.OUT.parent / "snake-schell/fits.json").read_bytes()).values()
    )
    assert not any(a.intersection(b).area for a in new for b in old)


def test_inventory_and_fits():
    fits, report, rows = read("fits"), read("report"), read("plots")["rows"]
    assert set(fits) == set(report["zones"]) == set(rich.WINDOWS)
    ref = fits["Monte Cristo"]
    assert (ref["n"], round(ref["r2"], 2), round(ref["floor_m"]), round(ref["se_m"])) == (
        15,
        0.78,
        2184,
        46,
    )
    rich.validate(rows)
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        assert not check_inholdings(rows)
    assert report["passes"] == sum(r["passed"] for r in rows)
    assert report["distinct_pass_sites"] == rich.distinct_pass_sites(rows)
    for name, zone in report["zones"].items():
        selected = [v for v in rows if v["zone"] == name]
        assert zone["distinct_pass_sites"] == rich.distinct_pass_sites(selected)
        for stats in zone["counts"].values():
            assert stats["records"] >= stats["private_proxy"] >= stats["terrain"]
        if fits[name]["floor_m"] is None:
            assert all(v["tier"] == "unverified" for v in selected)


def test_privacy():
    assert rich.FIELDS == "PARCEL_ID"
    for path in rich.OUT.glob("*"):
        assert not re.search(
            r"owner|mail_|situs_|site_add|propertycardlink|coparcel_url|geocode|svc\.mt\.gov/msl/cadastral",
            path.read_text(),
            re.I,
        )
    rows = read("plots")["rows"]
    rows[0]["parcels"][0]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        rich.validate(rows)


def test_no_unknown_discretion():
    rows = read("plots")["rows"]
    row = next(v for v in rows if v["tier"] == "unverified")
    row.update(tier="discretion", return_15_25_m=145)
    with pytest.raises(ValueError):
        rich.validate(rows)


def test_distinct_sites_transitive():
    def row(ids):
        return dict(area="Rich, UT", parcel=ids, passed=True)

    assert rich.distinct_pass_sites([row("1 + 2"), row("3 + 4"), row("2 + 3"), row("5")]) == 2


def test_countywide_duplicate_fragments():
    row = dict(area="Rich, UT", parcel="12-17-000-0002")
    with patch.object(rich.requests, "get") as get:
        get.return_value.json.return_value = {
            "features": [{"attributes": {"PARCEL_ID": row["parcel"]}}] * 2
        }
        assert not rich.unique_ids([row])
        params = get.call_args.kwargs["params"]
        assert params["where"] == "PARCEL_ID IN ('12-17-000-0002')"
        assert params["outFields"] == "PARCEL_ID" and "geometry" not in params
