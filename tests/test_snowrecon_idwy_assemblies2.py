import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_idwy_assemblies2 as d
    from check_snowrecon_privacy import check_us_metrics


def test_shard():
    d.validate(check_us_metrics)
    report = d.read(d.OUT / "report.json")
    assert (report["screened"], report["passes"], report["distinct_pass_sites"]) == (162, 22, 4)
    assert report["totals"]["usfs_shared_m"] == report["totals"]["inholding"] == 0
    assert not d.read(d.OUT / "plan.json")["pending"]
    assert all(r["area"].endswith((", ID", ", WY")) for r in d.read(d.OUT / "assemblies.json")["rows"])


def test_replay_and_prior_decisions():
    s = d.read(d.OUT / "seeds.json")
    by_source = Counter()
    for key, v in s["replayed"].items():
        by_source[key.split("-")[1]] += v["routed"]
    assert by_source == {"id": 123, "south": 10, "wy": 41, "gaps": 5}
    assert s["regeneration"] == "fb7566c64260282bdab269c68a5d19ea59e7868c0d9f25540f8c2bd1a09d9810"
    assert [sum(v.values()) for v in s["counts"].values()] == [30, 0, 8]
    for r in s["rows"]:
        if r["excluded"] == "wave1":
            assert r["also_in"]
        if not r["excluded"]:
            assert r["tier"] != "unverified" and r["binding_gate"] not in ("floor", "steep")
            if r["pool"] == "a":
                assert r["binding_gate"] in ("capacity", "intermediate", "vertical")
    assert (
        d.digest(
            [
                (k, r.get("snowrecon_id", r.get("id")), r.get("calibration", r)["tier"], r.get("passed"))
                for k, r in d.pool_c()
            ]
        )
        == s["decisions"]
    )
    assert (
        d.digest(
            [
                (r["snowrecon_id"], r["tier"], r["passed"])
                for r in d.read(d.first.OUT / "assemblies.json")["rows"]
            ]
        )
        == "57d883b47e8b3260b564352f5156c7c5d8f37218dd0759c374268a6adb8050dc"
    )


def test_frontage_and_cap():
    p = sh.box(0, 0, 20, 20)
    assert d.edge(p, sh.STRtree([sh.box(-20, 0, 0, 11), sh.box(-20, 10, 0, 20)])) == 20
    assert d.edge(p, sh.STRtree([sh.box(-20, 0, -0.01, 20)])) == 0
    polys = {n: sh.box(n * 20, 0, (n + 1) * 20, 20) for n in range(7)}
    polys[7] = sh.box(0, 20, 19.999, 40)
    groups = list(d.first.grow((0,), polys, lambda _: True, lambda _: 0))
    assert max(map(len, groups)) == 5 and all(7 not in g for g in groups)


@pytest.mark.parametrize("tribal", [False, True])
def test_no_bridge(tribal):
    land = sh.STRtree([sh.box(25, 5, 35, 15)])
    empty = sh.STRtree([])
    polys = {n: sh.box(n * 20, 0, (n + 1) * 20, 20) for n in range(3)}
    with patch.object(
        d.rec, "context", return_value=(empty, None, land) if tribal else (land, None, empty)
    ):
        assert not list(
            d.first.grow((0,), polys, lambda k: not d.rec.exclusion(polys[k], {}, "WY"), lambda _: 0)
        )


def test_allow_lists():
    for county, meta in d.read(d.ids.OUT / "sources.json").items():
        if meta["status"] == "available" and county not in d.gaps.GAPS:
            assert d.service("ID", county)[1] == meta["outFields"]
    for county in ("Adams", "Elmore"):
        assert d.service("ID", county)[1] == d.rec.FIELDS["gaps"]
    assert d.service("WY", "Teton")[1] == d.rec.FIELDS["wy"]
    for state, county in [("MT", "Park"), ("ID", "Custer"), ("ID", "Lewis")]:
        with pytest.raises(ValueError):
            d.service(state, county)
    with pytest.raises(ValueError):
        d.first.checked([dict(geometry=None, properties=dict(parcelnb=None, extra=1))], "parcelnb")
    with pytest.raises(ValueError):
        d.check_fields([{"extra": 1}, d.read(d.OUT / "seeds.json"), {}, {}, {"pending": []}])


def test_discretion():
    row = next(r for r in d.read(d.OUT / "index.json")["rows"] if r["tier"] == "discretion")
    assert row["return_15_25_m"] == 148.8630471979959 and not row["passed"]
    for value, tier in [(145, "discretion"), (144.99999, "fail"), (150, "pass")]:
        row["return_15_25_m"] = value
        d.us.apply(row)
        assert row["calibration"]["tier"] == tier
    row["return_15_25_m"] = 149
    row["calibration"]["ski_ac_above_floor"] = None
    d.us.apply(row)
    assert row["calibration"]["tier"] == "unverified"
