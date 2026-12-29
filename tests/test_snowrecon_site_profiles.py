from pathlib import Path
from unittest.mock import patch
import sys

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_site_profiles as profiles

a = profiles.a
rows = a.read(a.OUT / "index.json")["rows"]


def test_preserve_decisions_and_representatives():
    profiles.check()
    # #240 at 31ac302f, including the rejected examples.
    assert (
        a.digest([(a.identity(r), r["tier"], r["passed"]) for r in rows])
        == "4ef539144833bff780e8da72f59f4a3104eb895374ab4ccd6d5708bcaac1a49a"
    )
    assert not any("composite" in r for r in rows)
    buckets = profiles.groups(rows)
    assert buckets == profiles.groups(reversed(rows))
    assert sum(b[0]["passed"] for b in buckets) == 13
    assert len(buckets) == 17
    assert sorted(a.identity(x) for b in buckets for x in b) == sorted(
        a.identity(x) for x in rows if x["tier"] in ("pass", "discretion")
    )
    for b in buckets:
        assert b[0] == min(
            b,
            key=lambda r: (
                r["tier"] != "pass",
                -r["calibration"]["vert_above_floor_m"],
                r["road_m"],
                len(a.members(r)),
                a.identity(r),
            ),
        )


def test_exact_shared_edge_and_gap():
    p = sh.box(0, 0, 100, 100)
    g = sh.box(100, 20, 150, 80)
    assert profiles.shared(p, [g, g, sh.box(100, 60, 130, 90)]) == 70
    assert profiles.shared(p, [sh.box(100.001, 0, 120, 100), sh.box(100, 100, 110, 110)]) == 0


def test_no_unsupported_winter_claims():
    data = a.payload(profiles.PRODUCT, a.read(profiles.FILE))
    assert all(s["winter_status"] == "unknown" for s in data["sites"])
    data["sites"][0]["winter_status"] = "plowed"
    with pytest.raises(ValueError):
        profiles.validate(data, rows)


def test_penalty_only_for_sustained_terrain():
    reps = [g[0] for g in profiles.groups(rows)]
    r = reps[0]

    def score(**kwargs):
        return profiles.composite(dict(r, **kwargs), reps, 9)

    assert score(steep_max_run_m=0) == score(steep_max_run_m=99)
    assert score() - score(steep_sustained=True) == pytest.approx(profiles.WEIGHTS["steep"][0])
    assert score(road_m=0) - score(road_m=a.us.CFG["road_limit_m"]) == pytest.approx(
        profiles.WEIGHTS["road"][0]
    )


def test_route_fallback_and_gate():
    for s in a.read(profiles.FILE)["sites"]:
        r = next(x for x in rows if a.identity(x) == s["representative"])
        assert s["return_vertical_m"] == r["return_15_25_m"]
        assert (s["usfs_gap_within_50_m"] is not None) == r["usfs_adjacent"]
        if s["profile"] == "partial":
            assert s["missing_tiles"] and all(s[k] is None for k in profiles.DETAIL)
        if s["tier"] == "discretion":
            miss = r["calibration"]["shortfall"]
            assert -a.us.CFG["discretion_margin_m"] <= miss["margin"] < 0
            assert all(g["pass"] is (k != miss["gate"]) for k, g in r["calibration"]["gates"].items())
