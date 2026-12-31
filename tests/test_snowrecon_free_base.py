import sys
from pathlib import Path
from collections import Counter
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_free_base as verify
import snowrecon_free_base as m


@pytest.fixture(scope="module")
def data():
    return verify.check()[1]


def test_census(data):
    assert data["counts"] == {"pass": 8, "conditional": 40, "fail": 660}
    assert Counter(x["limit"] for x in data["rows"]) == {
        "fit": 49,
        "pitch": 8,
        "land": 7,
        "cross": 577,
        "return-at-base": 67,
    }
    assert sum(x["old_clearance_m"] is not None for x in data["rows"]) == 702
    assert sum(x["capped"] for x in data["reports"].values()) == 42
    assert sum(len(x.get("lines", [])) for x in data["reports"].values()) == 11275
    assert not data["manifest"]


def test_single_need(data):
    rows = [x for x in data["rows"] if x["single_need"]]
    assert Counter(x["town"] for x in rows) == {"仁木町": 10, "小樽市": 4, "壮瞥町": 5}
    niki = [x for x in rows if x["town"] == "仁木町"]
    assert all(x["limit"] == "cross" for x in niki)
    assert min(x["margin"] for x in niki) == 16.89640349057849 - 8


def test_stations(data):
    passes = [a for a in data["cards"].values() if a["status"] == "pass"]
    assert Counter(a["town"] for a in passes) == {"小樽市": 3, "壮瞥町": 3}
    for a in passes:
        assert (
            a["jma"]["evidence"]["adjusted_cm"]
            < a["snow"]["G02-12"]["v1"]["required_cm"]
        )
        assert a["station"]["votes"] == 16
        assert len(a["ring"]) >= 11
        assert all(k in data["parcels"] for k in a["ring"])
        assert a["station"]["reference"]["runout"][-1][:2] == pytest.approx(
            a["station"]["point"], abs=1e-10, rel=0
        )
        assert a["station"]["road_source"] in ("osm", "gsi_rdcl")
        assert set(a["travel"]) == {
            "strip",
            "public",
            "airline",
            "major",
            "centre",
            "50k",
            "100k",
        }


@pytest.mark.parametrize(
    "prefix,index,median",
    [
        ("15a79502", 65, 153.82605495161008),
        ("d3e48aef", 1, 166.0580318916849),
        ("c62d3fa1", 8, 150.2663180357122),
    ],
)
def test_keep_searching(data, prefix, index, median):
    k = next(k for k in data["order"] if k.startswith(prefix))
    assert data["reports"][k]["stations"][0]["median"] < 150
    t = data["cards"][k]["station"]
    assert t["line_index"] == index and t["median"] == median


def test_controls(data):
    c = data["controls"]
    assert (
        round(c["date"]["length_m"], 2) == 322.82
        and round(c["date"]["gain_m"], 2) == 136.31
    )
    assert (
        c["biei"]["length_m"] == 491.0025284127241
        and c["biei"]["gain_m"] == 150.5350269591135
    )
    q = m.lidar.summary(c["hb"])
    assert round(q["median"], 2) == 120.21 and round(q["p25"], 2) == 119.68
    assert all(
        a["status"] != "pass" and "mesh_src=G02-22" in a["needs"]
        for a in data["cards"].values()
        if a["town"] == "伊達市"
    )


def test_policy():
    assert m.r.inputs.POLICY_DEFAULTS == dict(
        dict.fromkeys(m.r.inputs.GATES, False), mesh_src="G02-12", tbar_role="gate"
    )
    assert m.r.b.read(m.r.inputs.POLICY)["mesh_src"] == "G02-12"
    assert (
        m.lift.CLEARANCE,
        m.lift.TBAR_MAX_CROSS,
        m.lift.TBAR_MAX_PITCH,
        m.lift.SAMPLE,
    ) == (10, 8, 30, 30)
