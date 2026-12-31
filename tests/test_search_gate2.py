"""CAL-SG-YC. Pure checks on the pinned replay, plus shared algorithm regressions."""

import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import shapely as sh
from affine import Affine

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_search_gate2 as g
    import snowrecon_cal74 as c
    from check_snowrecon_story import safe


def calibration():
    return c.read(c.DOC / "calibration.json")


def test_surface_and_regression():
    report = calibration()
    r = report["corridor"]
    old = sh.geometry.shape(c.read(c.prev.DOC / "MT.geojson"))
    assert not old.covers(sh.geometry.shape(r["line"]))
    assert r["bottom_m"] < r["fit"]["floor_m"]
    assert (
        r["keep"]
        and r["upper"]["keep"]
        and r["upper"]["upper_m"] >= 50
        and r["upper"]["above_floor_m"] >= 150
    )
    assert r["fit"]["floor_m"] == 2236.420707153126 and r["fit"]["n"] == 6
    assert r["calibration"] == g.ratios(
        r["ratios"], next(v["proxy_m"] for v in r["ratios"] if v["id"] == "benchmark")
    )
    assert len({v["id"] for v in r["ratios"]}) >= 8
    assert g.shortlist(r["drop_m"], r["calibration"])["keep"]
    assert not g.shortlist(149, dict(p90=1, median=0.9))["keep"]
    assert set(r["overlaps"]) >= {c.sg.IDS["base"], c.sg.IDS["north"]}
    assert tuple(sorted(report["ranking"][0]["lots"])) in c.combinations()
    assert tuple(sorted([c.sg.IDS["base"], c.sg.IDS["east"]])) in c.combinations()
    assert set(report["ranking"][0]["lots"]) == set(c.edge.ob.SWEET_IDS[:3])


def test_unclipped_graph():
    z = np.tile(2400.0 - np.arange(65) * 3.5, (5, 1))
    t = Affine(10, 0, 0, 0, -10, 50)
    route = next(g.paths(z, t))
    assert route["drop_m"] == 217 and route["bottom_m"] < 2236
    assert g.shortlist(route["drop_m"], calibration()["corridor"]["calibration"])[
        "keep"
    ]
    assert not g.upper(z, t, route["cells"][0], 2236)["keep"]


def test_only_site_decides():
    report = calibration()
    fit = report["corridor"]["fit"]
    lidar = report["lidar"]
    assert lidar["inputs"]["return_15_25_m"] == 482.558837890625
    assert lidar["inputs"]["vert_above_floor_m"] == 804.4054647218741
    assert lidar["hits"] == dict(cat=0, return_line=0)

    def verdict(f=fit, **kw):
        args = dict(
            native_verified=True,
            land="unresolved",
            lots=lidar["parts"],
            cat_clear=True,
            descent_clear=True,
        )
        return g.decision(lidar["inputs"], f, **{**args, **kw})

    assert verdict() == "steep terrain review"
    assert verdict(native_verified=False) == "pending_lidar"
    for f in [dict(fit, n=5), dict(fit, r2=0.38), dict(fit, r2=0.3999)]:
        assert verdict(f) == "floor_near_miss"
    assert verdict(dict(fit, n=4, r2=0.25)) == "no_R0_floor"
    assert (
        verdict(lots=[dict(pad=dict(width_m=5, depth_m=5))]) == "steep terrain review"
    )
    assert (
        verdict(lots=lidar["parts"] + [dict(state=dict(width_m=5.0001, depth_m=0))])
        == "boundary review"
    )
    assert g.same_owner({"a": {"b"}, "b": {"a"}}, {"a": 1, "b": 2}, {"a"}) == [("a",)]


def test_yellowstone_and_budget():
    d = calibration()
    assert d["ranking"][-1]["lots"] == c.YC and d["ranking"][-1]["land"] == g.EXCLUDED
    assert g.land_status(inside=True) == g.EXCLUDED
    assert g.land_status(irs_category="non_club_exempt") == "unresolved"
    assert g.land_status(irs_category="ski_or_club") == "operating land review"
    assert g.land_status(near=False) == "unresolved"
    assert min(d["free_bytes"]) >= 5 * 2**30 and 0 < d["meter"] <= 2**31
    safe(d)
