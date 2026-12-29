"""Offline regression checks for the three R0 Wyoming windows."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import check_snowrecon_privacy
    import snowrecon_wy_ranch as ranch


def data():
    return tuple(json.loads((ranch.OUT / (file + ".json")).read_bytes()) for file in ("index", "report"))


def test_windows_and_fits(monkeypatch):
    ranch.guard()
    table = json.loads((ranch.OUT / "fits.json").read_bytes())
    assert set(table) == set(ranch.WINDOWS)
    assert ranch.us.CFG["radius_km"] == 60
    expected = {
        "bear-river-divide": (7, 0.69, 2236, 64),
        "absaroka-sunlight": (11, 0.60, 2341, 104),
        "absaroka-wapiti": (8, 0.66, 2543, 75),
    }
    for key, v in table.items():
        assert set(v) == {"center", "bounds", "radius_km", "basis", "n", "r2", "floor_m", "se_m"}
        assert v["center"] == list(ranch.WINDOWS[key])
        assert v["bounds"] == list(ranch.mt.bounds(*v["center"]))
        assert v["basis"] == "D_star" and v["radius_km"] == 60
        assert (v["n"], round(v["r2"], 2), round(v["floor_m"]), round(v["se_m"])) == expected[key]
    monkeypatch.setitem(ranch.rich.WINDOWS, "conflict", table["absaroka-sunlight"]["bounds"])
    with pytest.raises(ValueError, match="Overlapping"):
        ranch.guard()


@pytest.mark.parametrize("bad", ["extra", "count", "duplicate"])
def test_query_fails_closed(monkeypatch, tmp_path, bad):
    calls = []

    def query(url, params):
        calls.append(params)
        if params.get("returnCountOnly"):
            return {"count": 1 if bad == "extra" else 2}
        props = {"parcelnb": None}
        if bad == "extra":
            props["extra"] = None
        return {"features": [dict(properties=props, geometry=None)] * (2 if bad == "duplicate" else 1)}

    monkeypatch.setattr(ranch, "CACHE", tmp_path)
    monkeypatch.setattr(ranch.mt, "query", query)
    with pytest.raises(ValueError):
        ranch.layer("bear-river-divide", ranch.mt.bounds(*ranch.WINDOWS["bear-river-divide"]), "Lincoln")
    assert calls[0]["returnCountOnly"] == "true"
    assert calls[1]["outFields"] == "parcelnb" and calls[1]["orderByFields"] == "FID ASC"
    assert not list(tmp_path.iterdir())


def test_report_and_audit_examples():
    deck, report = data()
    ranch.validate(deck, report)
    assert not deck["passes"] and not deck["distinct_pass_sites"]
    assert all(r["tier"] == "fail" and r["winter_access"] == "unknown" for r in deck["rows"])
    for name, stats in report["zones"].items():
        assert not stats["above_floor"] and not stats["assemblies_above_floor"]
        if name.startswith("absaroka"):
            assert stats["any_above"] == 0
    row = next(r for r in deck["rows"] if r["zone"] == "bear-river-divide")
    assert row["misses"]["floor"] == row["gates"]["floor"]
    assert {k for k, v in row["gates"].items() if v["pass"] is False} == {
        "floor",
        "intermediate",
        "capacity",
    }
    # Isolate the one-miss rule, including its exact lower edge.
    row.update(active_capacity_days=3, return_15_25_m=150, vert_above_snowline_m=145)
    assert ranch.verdict(row)["tier"] == "discretion"
    row.update(vert_above_snowline_m=144.99999)
    assert ranch.verdict(row)["tier"] == "fail"
    row.update(
        vert_above_snowline_m=None, active_capacity_days=None, ski_ac_above_floor=None, return_15_25_m=149
    )
    assert ranch.verdict(row)["tier"] == "unverified"


@pytest.mark.parametrize("key", ["neighbors", "geometry", "cat", "gates", "misses"])
def test_reject_unexpected_field(key):
    deck, report = data()
    deck["rows"][0][key]["extra"] = True
    with pytest.raises(ValueError):
        ranch.validate(deck, report)
