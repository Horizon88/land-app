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
    rows = snow.plots()
    results = snow.plot_results(rows, data["regions"], lambda pid, point: data["plots"][pid].get("route_m"))
    assert data["plots"] == snow.enrich(rows, data["regions"], results)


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


def test_mesh_code():
    # Tokyo Station and a point exactly on two cell boundaries.
    assert snow.mesh_code(35.681236, 139.767125) == "53394611"
    assert snow.mesh_code(43 + 30/60, 142 + 36/60) == "65422408"
    assert snow.mesh_code(43.52221, 142.60612) == "65422428"


def test_mesh_inverse_and_gates():
    stations = [dict(mesh_max_cm=x, snow_days=.75*x-10) for x in range(100, 220, 20)]
    f = snow.fit_mesh(stations, 110)
    assert f["basis"] == "mesh" and f["floor_m"] is None
    assert f["mesh_cm_star"] == pytest.approx(160, rel=.01)
    assert f["mesh_se_cm"] == pytest.approx(0)
    weak = [dict(s, snow_days=i % 2) for i, s in enumerate(stations)]
    for sample in (weak, stations[:5], [], [dict(s, snow_days=-s["snow_days"]) for s in stations]):
        assert snow.fit_mesh(sample, 110)["mesh_cm_star"] is None


def test_mesh_bands(monkeypatch):
    f = dict(mesh_src=snow.MESH_SRC, basis="mesh", mesh_cm_star=150, mesh_se_cm=10)
    monkeypatch.setattr(snow, "mesh", lambda: {"cm": {"a": 139, "b": 140, "c": 159, "d": 160}})
    assert [snow.plot_result(dict(base=9999, region="Kamikawa", mesh_code=k),
                             {"Kamikawa": f})["verdict"] for k in "abcde"] == [
        "fail", "marginal", "marginal", "pass", None]


def test_one_sided_station():
    sites = {"1": {"lat": [43, 0], "lon": [142, 0]}}
    st = dict(id="1", snow_days=114, elev_m=200)
    row = dict(local_ids=snow.local_ids([142, 43.1], sites), base=200)
    assert snow.local_station(row, [st], 114) == "1"
    assert snow.local_station(row, [st], 115) is None
    assert snow.local_station(dict(row, base=199), [st], 114) is None
    assert snow.local_station(dict(row, local_ids=snow.local_ids([142, 43.2], sites)), [st], 114) is None


def test_montana_components():
    points = {"C": (46, -110), "B": (45.5, -110), "A": (45, -110), "D": (47, -110)}
    expected = {"A": "Montana A", "B": "Montana A", "C": "Montana A", "D": "Montana D"}
    assert snow.montana_clusters(points) == expected
    assert snow.montana_clusters(dict(reversed(list(points.items())))) == expected


def test_run25_fits_and_plots_unchanged():
    import hashlib
    data = json.loads((snow.ROOT / "data/snowrecon_snowline.json").read_bytes())
    assert data["calibration"]["D_star"] == pytest.approx(113.239, abs=.0005)
    from scripts.snowrecon_inputs import v1_projection
    v1_projection(data)
    assert hashlib.sha256((json.dumps(data, indent=1)+"\n").encode()).hexdigest() == (
        "85aaebed027a4982b68330168433a352a7081622fa003492342be5da791023c9")
    # SHA-256 of each fit and its plot records on c7e9f1e, including field order.
    for name, digest in {
        "McCall": "ceebe5a08cd8caa3703681b9d5b9162b8f1d49f173a05fdb0d88caad4286edc8",
        "Baker / Elkhorns": "1d46fe120eb23e2352f32ae7ecd29ec4d26fa51ba611ae282c56b873f929b591",
        "Iwate": "aea319720b8576dc1b87d6bd62400ad91e2eabc524be63e138c061343f5edf4c",
        "Ruby": "4a9474695aebdc4490a1c54f0dc69e16b53f4486f75ea2d7e14a0c7dfa14f0a4",
    }.items():
        plots = {k: r for k, r in data["plots"].items() if r["region"] == name}
        assert hashlib.sha256(json.dumps([data["regions"][name], plots]).encode()).hexdigest() == digest
    for name, f in data["regions"].items():
        if snow.regional_us(name):
            assert f["basis"] == "station"
            assert all(st["id"].endswith(":SNTL") for st in f["stations"])


def test_awdb_requires_both_network_and_triplet(monkeypatch):
    valid = dict(networkCode="SNTL", stationTriplet="123:MT:SNTL")
    mixed = [valid, dict(valid, networkCode="COOP"), dict(valid, stationTriplet="123:MT:COOP")]
    monkeypatch.setattr(snow, "fetch", lambda *args: json.dumps(mixed))
    assert snow.snotel_sites() == [valid]


def test_screen_base_cell_and_funnel():
    from scripts import snowrecon_screen as screen
    _, rows = screen.checked_results()
    assert snow.mesh()["screen"]["W7-13"] == "65422428"
    assert snow.mesh()["cm"]["65422428"] == 107
    assert rows["W7-13"]["floor_verdict"] == "fail"
    assert rows["W7-13"]["failed_gates"] == ["floor"]
    assert sum(r.get("floor_verdict") == "pass" for r in rows.values()) == 5
    assert not any(r["promoted"] for r in rows.values())


def test_operator_guards_and_bootstrap():
    area = dict(lifts=3, base_m=200, top_m=500)
    assert snow.major(area)
    assert not snow.major(dict(area, lifts=2))
    assert not snow.major(dict(area, top_m=499.99))
    areas = [dict(area, base_mesh_cm=d) for d in (10, 20, 30, 40, 50, 60)]
    audit = dict(areas=areas, basis="mesh_cm", floor_suspect=True, threshold=130, se=4)
    for ref in (dict(audit, areas=areas[:5]), dict(audit, floor_suspect=False)):
        fit = snow.operator_fit(ref)
        assert not fit["eligible"] and (fit["threshold"], fit["se"]) == (130, 4)
    fit = snow.operator_fit(audit)
    assert fit["eligible"] and fit["n_major"] == 6 and fit["threshold"] == 35
    assert fit["band"] == [22.5, 47.5] and fit["se"] > 0
    assert fit == snow.operator_fit(dict(audit, areas=areas[::-1]))
    assert snow.operator_fit(dict(audit, basis="elevation_m"))["threshold"] == 200


def test_local_inversion():
    code = snow.mesh_code(44, 142)
    cells = dict(snow.neighborhood(code))
    assert len(cells) == 25 and list(cells)[12] == code
    assert len({k[:4] for k in cells}) == 4
    samples = [(50+i, 10*i) for i in range(len(cells))]
    assert [snow.invert(samples, t) for t in (70, 55)] == [200, 50]
    assert snow.invert([(50, h) for _, h in samples], 70) is None
    assert snow.invert(samples, 200) is None
    assert snow.invert([], 70) is None


def test_regional_policy(monkeypatch):
    rules = {"SNOWRECON_FLOOR_POLICY": "v1", "regions": {"Tohoku": "v2"}}
    monkeypatch.setattr(snow, "POLICY", rules)
    assert snow.floor_policy("Tohoku") == "v2"
    assert snow.floor_policy("North44") == "v1"
    with pytest.raises(ValueError):
        snow.validate_policy({"Tohoku": {"floor_v2": {"eligible": False}}})
    snow.validate_policy({"Tohoku": {"floor_v2": {"eligible": True}}})
    rules.pop("regions")
    assert snow.floor_policy("Tohoku") == "v1"
