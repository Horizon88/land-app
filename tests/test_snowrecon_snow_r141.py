from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_snow_r141 as verify
import snowrecon_snow_r141 as m


@pytest.fixture(scope="module")
def survey():
    return verify.check()


def test_order(survey):
    loo = survey["loo"]
    assert loo["order"][0] == "G02-22 difference"
    assert all(z["common"]["n"] == 49 for z in loo["stats"].values())
    assert loo["stats"][loo["order"][0]]["common"]["rmse"] == pytest.approx(
        2.573326882771507
    )
    assert len(loo["folds"]) == 100


def test_controls(survey):
    originals = [x for x in survey["sites"].values() if x["original"]]
    assert sorted(x["methods"]["regional"]["adjusted_cm"] for x in originals) == sorted(
        [
            141.75668177679023,
            142.89728164721126,
            144.4946685160983,
            134.39093975702414,
            134.39093975702414,
            136.67335713192298,
        ]
    )
    assert len(survey["sites"]) == 11
    for x in survey["sites"].values():
        assert x["verdict"] == ("Below floor" if x["town"] == "壮瞥町" else "Supported")
        assert x["frequency"]["pooled"][-1]["n"] == sum(
            len(years) for years in x["annual"].values()
        )
        assert x["notice"] == "gate pass, rule-10 registry check pending"


def test_leave_out(survey):
    stations = survey["station_data"]
    for k, a in stations.items():
        q = m.estimate(a, stations)
        assert k not in q["km"]
        assert all(k not in z for z in q["residuals"].values())
        assert all(
            stations[i]["elevation"] >= 50
            or i[:2] not in ("18", "19", "20", "21", "22")
            or m.low(a)
            for i in q["same"]
        )


@pytest.mark.parametrize(
    "value,se,label",
    [
        (None, 1, "Indeterminate"),
        (159.41, 10, "Supported"),
        (159.41, 10.001, "Indeterminate"),
        (156.41, 4, "Indeterminate"),
        (156.409, 4, "Below floor"),
    ],
)
def test_boundaries(value, se, label):
    assert m.verdict(value, se, 3) == label


def test_neighbours(survey):
    d = survey["neighbours"]
    assert len(d["trials"]) == 159 and len(d["reports"]) == 120
    assert sum("stop" in t for t in d["trials"]) == 19
    for k in d["neighbours"]:
        x = d["parcels"][k]
        assert x["z_min"] <= x["z_max"] and x["coverage"] == 1
        assert all(z["gap_m"] <= 5 for z in x["screen"].values())
        assert x["building_m2"] >= 0 and x["piste_m"] >= 0


def test_pool(survey):
    assert len(survey["census"]["ledger"]) == 30
    assert all(
        a["snow"] == "marginal" and a["town"] == "赤井川村"
        for a in survey["census"]["pool"]
    )
    assert all(q["start"] == 200 for q in survey["biei"]["reports"].values())
    assert m.r.inputs.POLICY_DEFAULTS["mesh_src"] == "G02-12"
