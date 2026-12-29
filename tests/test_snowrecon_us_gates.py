"""Offline regression checks using the published station inputs, no network."""

import json
from pathlib import Path
import re

import numpy as np
import pytest

from scripts import snowrecon_us_gates as us
from scripts.check_snowrecon_privacy import check_us_calibration

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "data/snowrecon_us_calibration.json").read_bytes())


def test_mccall_and_site_fits():
    anchor = us.fitted(us.SNOW["regions"]["McCall"]["stations"])
    assert anchor == REPORT["anchor"]
    assert abs(anchor["floor_m"] - us.sl.ANCHOR) <= anchor["se_m"]
    for fit in REPORT["fits"]:
        assert us.fitted(fit["stations"]) == {
            k: v for k, v in fit.items() if k not in ("plots", "extrapolated_m")
        }
        assert fit["extrapolated_m"] == us.extrapolated_m(fit)
        raw = us.sl.fit(fit["stations"])
        height = fit["floor_m"]
        if not us.sl.qualifies(raw):
            assert height is None and fit["basis"] == "unverified"
        else:
            assert raw["slope"] * height + raw["intercept"] == pytest.approx(us.D_STAR)
            for station in fit["stations"]:
                if height == station["elev_m"]:
                    assert raw["slope"] * station["elev_m"] + raw["intercept"] == pytest.approx(
                        us.D_STAR
                    )


@pytest.mark.parametrize("days", [range(5), [1, 5, 2, 4, 3, 2], range(7, 0, -1)])
def test_weak_fits_do_not_fall_back(days):
    fit = us.fitted([dict(elev_m=1000 + i * 100, snow_days=y) for i, y in enumerate(days)])
    assert fit["floor_m"] is fit["se_m"] is None and fit["basis"] == "unverified"


def test_mask_above_crossing_and_active_model():
    z = np.array([[1100, 1500, 1600, 1650, 1800]])
    terrain = (z, np.array([[1, 1, 1, 1, 0]], dtype=bool), np.array([[20, 15, 36, 35, 20]]), us.ACRE)
    result = us.above_floor(terrain, dict(floor_m=1500))
    assert result == dict(vert_above_floor_m=150, ski_ac_above_floor=2, ski_share=2 / 3)
    assert us.above_floor(terrain, dict(floor_m=None))["ski_share"] is None
    assert us.above_floor(terrain, dict(floor_m=1700))["ski_ac_above_floor"] == 0
    models = us.capacity(150, 150)
    assert models["private_tracked"]["days_without_refill"] == pytest.approx(
        3 * models["commercial_cat"]["days_without_refill"]
    )
    row = dict(
        **result,
        road_m=1000,
        steep_sustained=False,
        return_15_25_m=150,
        transport=True,
        se_m=10,
        models=us.capacity(2, 150),
    )
    assert us.evaluate(row)["binding_gate"] == "capacity"
    row.update(ski_ac_above_floor=150, models=models)
    assert us.evaluate(row)["tier"] == "pass"
    row["vert_above_floor_m"] = 145
    assert us.evaluate(row)["tier"] == "discretion"
    row["vert_above_floor_m"] = 144
    assert us.evaluate(row)["tier"] == "fail"
    row.update(
        vert_above_floor_m=None, ski_ac_above_floor=None, se_m=None, models=us.capacity(None, None)
    )
    assert us.evaluate(row)["tier"] == "unverified"


def test_controls_and_deviations():
    assert set(REPORT["controls"]) == {v for ways in us.CFG["controls"].values() for v in ways.values()}
    for name, c in REPORT["controls"].items():
        assert c["top_m"] > c["base_m"] > 0
        assert all(m["days_without_refill"] > 0 for m in c["gross_models"].values())
        if c["floor_tier"] == "unverified":
            assert name == "Lost Trail" and c["n"] < 6 and c["floor_m"] is None
            assert REPORT["known_gaps"] == {"Lost Trail": "n=4<6 within 60 km"}
        else:
            assert c["floor_tier"] in ("pass", "near")
            assert c["vert_above_floor_m"] == pytest.approx(c["top_m"] - max(c["base_m"], c["floor_m"]))
    assert len(REPORT["v2_deviations"]) == 58
    assert list(us.deviations()) == REPORT["v2_deviations"]


def test_stable_deck_gate_counts_and_privacy():
    for name, path in (
        ("bitterroot", "docs/bitterroot/index.json"),
        ("west-us", "docs/snowrecon_inholdings.json"),
    ):
        rows = json.loads((ROOT / path).read_bytes())["rows"]
        assert us.summary(rows, False) == REPORT["decks"][name]["after"]
        assert len(rows) >= sum(REPORT["decks"][name]["before"]["tiers"].values())
        for row in rows:
            before = json.dumps(row, sort_keys=True)
            us.apply(row)
            assert json.dumps(row, sort_keys=True) == before
    for script in ("bitterroot", "inholdings"):
        assert not re.search(
            r"12 \* 6 \* 8|np\.tan\(np\.radians\(2|1597|ANCHOR if state",
            (ROOT / f"scripts/snowrecon_{script}.py").read_text(),
        )
    check_us_calibration(REPORT)
    with pytest.raises(ValueError):
        check_us_calibration(dict(REPORT, sources={"owner": "redacted"}))


def test_storm_completeness_and_increment_variant():
    from datetime import date, timedelta

    start = date(2025, 12, 1)
    daily = {
        start + timedelta(days=i): sum(v for day, v in ((3, 10), (4, 10), (7, 1), (15, 10)) if day <= i)
        for i in range(110)
    }
    assert us.storm_days(daily)["interval"] == 12
    assert us.storm_days(daily, water=True)["interval"] == 6
    daily.pop(start)
    assert us.storm_days(daily)["interval"] is None


def test_near_requires_no_hard_failures():
    row = dict(
        vert_above_floor_m=150,
        ski_ac_above_floor=100,
        road_m=1000,
        steep_sustained=False,
        return_15_25_m=150,
        transport=True,
        se_m=5,
        models=us.capacity(100, 150),
    )
    active = row["models"][us.CFG["active"]]
    active["days_without_refill"] = us.CFG["near_capacity_ratio"] * us.CFG["capacity_target_days"]
    assert us.evaluate(row)["tier"] == "near"
    assert us.evaluate(dict(row, road_m=1001))["tier"] == "fail"
    active["days_without_refill"] -= 0.001
    assert us.evaluate(row)["tier"] == "fail"
    assert us.evaluate(dict(row, ski_ac_above_floor=0))["gates"]["floor"]["pass"] is False


def test_control_acceptance_is_not_inferred_from_gross_capacity():
    assert REPORT["controls_accepted"] is True
    for c in REPORT["controls"].values():
        gate, tier = us.floor_test(c)
        assert tier == c["floor_tier"]
        if gate["pass"] is None:
            assert all(m["days_without_refill"] is None for m in c["models"].values())
    controls = REPORT["controls"]
    assert us.control_status(controls) == (REPORT["known_gaps"], True)
    for name in controls:
        changed = dict(controls)
        del changed[name]
        assert not us.control_status(changed)[1]
        for tier in ("unverified", "fail"):
            changed[name] = dict(controls[name], floor_tier=tier, floor_m=None, n=5)
            assert not us.control_status(changed)[1]


def test_control_sources_and_extrapolation():
    inputs = REPORT["control_inputs"]
    assert set(inputs["geofabrik"]) == set(us.CFG["controls"])
    assert set(inputs["ways"]) == {c["osm_way"] for c in REPORT["controls"].values()}
    assert inputs["3dep"]
    for source in inputs["geofabrik"].values():
        assert source["timestamp"].endswith("Z")
    for value in inputs["ways"].values():
        assert value["version"] >= 1
    for digest in [
        *inputs["3dep"].values(),
        *(v["sha256"] for category in ("ways", "geofabrik") for v in inputs[category].values()),
    ]:
        assert re.fullmatch("[0-9a-f]{64}", digest)
    assert next(f for f in REPORT["fits"] if "Grand Targhee" in f["plots"])["extrapolated_m"] > 0
    assert [
        us.extrapolated_m(dict(floor_m=h, stations=[dict(elev_m=100), dict(elev_m=200)]))
        for h in [None, 80, 150, 230]
    ] == [None, 20, 0, 30]


@pytest.mark.parametrize(
    "field,key", [("return_15_25_m", "intermediate"), ("vert_above_floor_m", "floor"), ("drop", "vertical")]
)
@pytest.mark.parametrize(
    "value,tier",
    [(150, "pass"), (149, "discretion"), (145, "discretion"), (144.999, "fail"), (144.99, "fail"), (144, "fail")],
)
def test_discretion_boundary(field, key, value, tier):
    row = dict(
        vert_above_floor_m=170,
        ski_ac_above_floor=300,
        road_m=1000,
        steep_sustained=False,
        return_15_25_m=160,
        transport=True,
        se_m=100,
        models=us.capacity(300, 170),
    )
    row[field] = value
    result = us.evaluate(row)
    assert result["tier"] == tier
    assert result["gates"][key]["value"] == value
    assert result["gates"][key]["pass"] is (tier == "pass")
    if tier == "discretion":
        assert result["binding_gate"] == key
        assert result["gates"][key]["margin"] == value - 150
        assert us.evaluate(dict(row, road_m=1001))["tier"] == "fail"
        assert us.evaluate(dict(row, transport=False))["tier"] == "fail"
        assert us.evaluate(dict(row, steep_sustained=True))["tier"] == "fail"
        assert us.evaluate(dict(row, ski_ac_above_floor=0))["tier"] == "fail"
        assert us.evaluate(dict(row, vert_above_floor_m=149, return_15_25_m=149))["tier"] == "fail"
        active = row["models"][us.CFG["active"]]
        active["days_without_refill"] = 2.99
        assert us.evaluate(row)["tier"] == "fail"
        row.update(vert_above_floor_m=None, ski_ac_above_floor=None, models=us.capacity(None, None))
        assert us.evaluate(row)["tier"] == "unverified"


def test_discretion_is_included_and_never_a_pass():
    assert us.CFG["discretion_margin_m"] == 5
    rows = json.loads((ROOT / "docs/snowrecon_inholdings.json").read_bytes())["rows"]
    parcel = next(r for r in rows if r["parcel"] == "RP17N02E150005")
    assert parcel["area"] == "Valley, ID"
    assert parcel["calibration"]["tier"] == "discretion"
    assert parcel["passed"] is False and parcel["gates"]["intermediate"] is False
    assert 149 <= parcel["return_15_25_m"] < 150
    assert all(v for k, v in parcel["gates"].items() if k != "intermediate")
    assert us.publishable(parcel)
    assert us.tier_order(parcel) < us.tier_order({"calibration": {"tier": "near"}})


@pytest.mark.parametrize("key,field", [("intermediate", "return_15_25_m"), ("vertical", "drop")])
def test_unverified_shortfall_retains_note_and_publication(key, field):
    row = dict(drop=160, vert_above_floor_m=None, ski_ac_above_floor=None, road_m=100,
               steep_sustained=False, return_15_25_m=150, transport=True, models=us.capacity(None, None))
    row[field] = 147
    c = us.evaluate(row)
    assert c["tier"] == "unverified" and c["binding_gate"] == "floor"
    assert c["shortfall"] == dict(gate=key, value=147, threshold=150, margin=-3)
    assert us.publishable(dict(row, calibration=c))
    for extra in (dict(road_m=1001), dict(drop=147, return_15_25_m=147), {field: 144.99}):
        failed = us.evaluate(dict(row, **extra))
        assert failed["tier"] == "fail" and "shortfall" not in failed
    assert not us.publishable(dict(drop=147, calibration={"tier": "unverified"}))


def test_discretion_evidence_rejects_edits():
    from copy import deepcopy
    from scripts.check_snowrecon_privacy import check_us_metrics

    rows = json.loads((ROOT / "docs/snowrecon_inholdings.json").read_bytes())["rows"]
    original = next(r for r in rows if r["parcel"] == "RP17N02E150005")
    check_us_metrics(original)
    for edit in (
        lambda r: r.update(passed=True),
        lambda r: r["calibration"].pop("shortfall"),
        lambda r: r["calibration"]["shortfall"].update(margin=-6),
        lambda r: r["calibration"]["gates"]["intermediate"].update(margin=-6),
        lambda r: r["calibration"].update(floor_m=None),
        lambda r: r.update(drop=148),
    ):
        altered = deepcopy(original)
        edit(altered)
        with pytest.raises(ValueError):
            check_us_metrics(altered)
    for state in (False, None):
        altered = deepcopy(original)
        altered["calibration"]["gates"]["capacity"]["pass"] = altered["gates"]["capacity"] = state
        with pytest.raises(ValueError):
            check_us_metrics(altered)


def test_bitterroot_unverified_note_survives_re_evaluation():
    from scripts.check_snowrecon_privacy import check_us_metrics

    rows = json.loads((ROOT / "docs/bitterroot/index.json").read_bytes())["rows"]
    row = next(r for r in rows if r["calibration"]["floor_m"] is None)
    row.update(road=0, sustained=0, cat=True, return_m=147, drop=170)
    us.apply(row)
    check_us_metrics(row)
    assert row["calibration"]["tier"] == "unverified" and not row["passed"]
    assert row["calibration"]["shortfall"]["gate"] == "intermediate"
    row.update(drop=147, return_m=150)
    us.apply(row)
    check_us_metrics(row)
    assert row["calibration"]["shortfall"]["gate"] == "vertical"
    assert us.publishable(row)
    row.update(drop=150)
    us.apply(row)
    assert "shortfall" not in row["calibration"]


@pytest.mark.parametrize("snow_line, supported, tier", [
    (1700, 147, "discretion"),  # Snow line below the parcel
    (1802, 145, "discretion"),  # Snow line inside the parcel
    (1802.01, 144.99, "fail"),
])
def test_short_relief_counts_once_with_verified_snow(monkeypatch, snow_line, supported, tier):
    from scripts.check_snowrecon_privacy import check_us_metrics

    # 147 m of relief over 400 m of intermediate terrain. Isolate the
    # vertical decision by supplying a passing independent return gate.
    z = np.tile(np.linspace(1800, 1947, 41), (200, 1))
    terrain = z, np.ones_like(z, dtype=bool), np.full_like(z, 20), 100
    fit = dict(floor_m=snow_line, se_m=50, n=8, r2=0.8, basis="D_star")
    monkeypatch.setattr(us, "floor", lambda *_: fit)
    row = dict(drop=float(np.ptp(z)), calibration=us.measure(terrain, 0, 0),
               road=20, sustained=0, cat=True, return_m=150)
    us.apply(row)
    c = row["calibration"]
    assert c["vert_above_floor_m"] == pytest.approx(supported)
    assert c["tier"] == tier and c["binding_gate"] == "floor"
    assert row["passed"] is False
    assert us.publishable(row) is (tier == "discretion")
    assert [k for k, ok in row["gates"].items() if not ok] == ["floor"]
    if tier == "discretion":
        assert c["shortfall"]["value"] == supported
        assert c["shortfall"]["margin"] == supported - 150
    check_us_metrics(row)

    # A return on the same short terrain is a second, independent miss.
    row["return_m"] = 147
    us.apply(row)
    assert c["tier"] == "fail" and "shortfall" not in c
    assert not us.publishable(row)
