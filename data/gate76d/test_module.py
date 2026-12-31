import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), "scripts"]
from baseline import *
import pytest


def test_m2():
    assert read(D / "before.json") == read(D / "after.json") == hashes()
    old = read(OLD / "AK-blocks.json.gz")
    new = read(D / "kenai.json.gz")
    assert len(new) == 1281 and new.keys() == old.keys()
    for k, v in new.items():
        f = v["fit"]
        assert v["result"] == "pending_lidar" and v["verification"] == "AK-0 unverified"
        assert 6 <= f["n"] <= 10 and f == gate.site_fit(Point(f["lon"], f["lat"]))
        g = old[k]["ghcn_only"]
        assert all(f[i] == g[i] for i in ("n", "r2", "floor_m"))
        assert [s["id"] for s in f["stations"]] == g["stations"]
        assert all(s["ghcn"].startswith("USS") for s in f["stations"])


def test_m1():
    d = read(OLD / "reported.json")["rows"]["Davis|040570001+040580022"]

    def verdict(short, **changes):
        args = dict(
            native_verified=True,
            lots=d["lots"],
            cat_clear=True,
            descent_clear=True,
            land=d["land"],
        )
        return gate.decision(
            dict(d["inputs"], return_15_25_m=150 - short),
            d["fit"],
            **{**args, **changes}
        )

    for miss in (1.78, 1.780029296875, 5, 5.0000000001, 5.74):
        assert verdict(miss, discretion_with_steep_review=False) == "fail"
        assert verdict(miss) == ("discretion_with_steep_review" if miss <= 5 else "fail")
        flag = dict(discretion_with_steep_review=True)
        assert verdict(miss, **flag) == (
            "discretion_with_steep_review" if miss <= 5 else "fail"
        )
        assert verdict(miss, **flag, cat_clear=False) == "fail"
        assert verdict(miss, **flag, descent_clear=False) == "fail"
        assert verdict(miss, **flag, native_verified=False) == "pending_lidar"
        assert verdict(miss, **flag, land=gate.EXCLUDED) == gate.EXCLUDED
    assert not gate.steep_discretion(dict(d["inputs"], road_m=1001), True, True, True)
    assert not gate.steep_discretion(
        dict(d["inputs"], ski_ac_above_floor=None), True, True, True
    )
    assert gate.steep_discretion(d["inputs"], True, True)


@pytest.mark.parametrize("flag", [True, False])
def test_cal_sg_yc(flag):
    c = read(OLD / "calibration.json")
    r = c["corridor"]
    assert (
        r["fit"]["floor_m"] == 2236.420707153126 and r["bottom_m"] < r["fit"]["floor_m"]
    )
    assert r["keep"] and r["upper"]["keep"]
    assert set(c["ranking"][0]["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert set(c["ranking"][-1]["lots"]) == {
        "25033610101010000",
        "25033611101010000",
        "25033614101010000",
    }
    m = c["lidar"]
    assert (
        m["inputs"]["return_15_25_m"] == 482.558837890625
        and m["inputs"]["vert_above_floor_m"] == 804.4054647218741
    )
    for i, land in [(0, "unresolved"), (-1, gate.land_status(inside=True))]:
        verdict = gate.decision(
            m["inputs"],
            r["fit"],
            lots=m["parts"],
            native_verified=True,
            land=land,
            cat_clear=True,
            descent_clear=True,
            discretion_with_steep_review=flag,
        )
        assert verdict == ("steep terrain review" if i == 0 else gate.EXCLUDED)
