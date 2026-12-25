"""Offline station, calibration and planner checks."""
from datetime import date, timedelta
import json

import pytest

from scripts import snowrecon_snowline as snow


def linear(n=6):
    return [dict(elev_m=x, snow_days=.1*x-50, max_cm=100) for x in range(1400, 1400+100*n, 100)]


def test_anchor_and_inverse():
    fits = {"McCall": snow.fit(linear()), "other": snow.fit(
        [dict(s, elev_m=s["elev_m"]+200) for s in linear()])}
    assert fits["McCall"]["slope"] == pytest.approx(.1, rel=.01)
    assert snow.calibrate(fits) == pytest.approx(120)
    assert fits["McCall"]["floor_m"] == 1700
    assert fits["other"]["floor_m"] == pytest.approx(1900)
    assert fits["other"]["se_m"] == pytest.approx(0)


def test_weak_and_sparse_regions():
    weak = [dict(s, snow_days=i % 2) for i, s in enumerate(linear())]
    for sample in [weak, linear(5), [linear()[0]]*6, []]:
        fits = {"McCall": snow.fit(linear()), "other": snow.fit(sample)}
        snow.calibrate(fits)
        assert fits["other"]["floor_m"] is None


def test_observed_backup_is_information_only():
    fits = {"McCall": snow.fit([]), "other": snow.fit(linear())}
    assert snow.calibrate(fits) is None
    assert fits["other"]["observed_m"] == 1400
    assert snow.plot_result(dict(base=1800, region="other"), fits)["verdict"] is None


def test_bands_and_missing():
    assert [snow.verdict(b, 100, 10) for b in [89, 90, 109, 110, None]] == [
        "fail", "marginal", "marginal", "pass", None]
    assert snow.plot_result(dict(base=1800, region=None), {})["verdict"] is None


def test_missing_day_excludes_season():
    start = date(snow.END-11, 7, 1)
    daily = {start+timedelta(days=i): 0 for i in range((date(snow.END, 7, 1)-start).days)}
    for year in range(snow.END-10, snow.END+1):
        daily[date(year, 1, 1)] = 50
    del daily[date(snow.END-1, 2, 1)]
    s = snow.metric(("station", 1000, daily))
    assert s["snow_days"] == 1 and snow.END-1 not in s["years"]
    assert s["years"][0] == snow.END-10
    del daily[start]
    assert snow.metric(("station", 1000, daily)) is None


def test_published_rows():
    data = json.loads((snow.ROOT / "data/snowrecon_snowline.json").read_bytes())
    assert set(data["plots"]) == set(snow.plots())
    assert data["plots"] == snow.plot_results(
        snow.plots(), data["regions"], lambda pid, point: data["plots"][pid].get("route_m"))


def test_route_proxy_only_for_unresolved_base_with_floor():
    rows = snow.plots()
    regions = {"Iwate": {"floor_m": 903, "se_m": 162}}
    samples = []

    def sample(pid, point):
        samples.append(pid)
        return 513

    results = snow.plot_results(rows, regions, sample)
    assert samples == ["NT2-05v"]
    assert results["NT2-05v"]["base_basis"] == "route_point"
    assert results["NT2-05v"]["verdict"] == "fail"
    assert results["NT3-08"]["base_basis"] == "dem_min"


def test_ghcn_rejects_quality_flags_but_keeps_measurement_flags(monkeypatch):
    # VALUE, MFLAG, QFLAG, SFLAG. Only the second day fails quality control.
    cells = ["  500  T", "  640 XT", "  520B T"] + ["-9999   "] * 28
    line = "USS0015D01S202601SNWD" + "".join(cells)
    monkeypatch.setattr(snow, "fetch", lambda name, url: line)
    _, _, daily = snow.ghcn(("USS0015D01S", 0))
    assert daily == {date(2026, 1, 1): 50, date(2026, 1, 3): 52}


def test_base_precedence():
    assert snow.plot_base({"low": 0}, {"base_m": 20}, {"base_m": 10}) == (0, "v2_low")
    assert snow.plot_base({"low": None}, {"base_m": 20}, {"base_m": 10}) == (20, "row_base")
    assert snow.plot_base({}, {}, None) == (None, None)


def test_iwate_dem_base():
    regions = json.loads((snow.ROOT / "data/snowrecon_snowline.json").read_bytes())["regions"]
    before = json.dumps(regions)
    base, basis = snow.plot_base({}, {}, {"base_m": 640})
    result = snow.plot_result(dict(region="Iwate", base=base, base_basis=basis), regions)
    assert result["base_basis"] == "dem_min"
    assert result["verdict"] == "fail"
    assert json.dumps(regions) == before
