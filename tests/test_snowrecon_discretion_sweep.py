import sys
from pathlib import Path
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_discretion_sweep as s
import snowrecon_hb_discretion as hb


def test_import():
    assert s.hb.review is hb.review and hb.MARGIN == 5 and s.LOT == 9


@pytest.mark.parametrize(
    "value,expected",
    [(145, "discretion"), (144.99, "fail"), (150, None), (144.999999, "fail")],
)
def test_boundary(value, expected):
    d = s.classify(dict(relief_1a=150, median=value, p25=135), "natural", "pass", True)
    assert (d and d["tier"]) == expected


def test_distinct():
    m = dict(relief_1a=150, median=150, p25=132, graded_3m=150, graded_5m=145)
    assert s.classify(m, "natural", "pass", True)["misses"][0]["metric"] == "Return p25"
    assert s.classify(m, "graded", "pass", True)["tier"] == "discretion"
    for key, mode in (("median", "natural"), ("graded_3m", "graded")):
        assert s.classify({**m, key: 149}, mode, "pass", True)["tier"] == "fail"
    for floor in ["unverified", "marginal", "fail"]:
        assert s.classify(m, "graded", floor, True)["tier"] != "discretion"
    assert s.classify(m, "graded", "pass", False)["tier"] == "fail"
    assert s.miss(dict(m, coverage_ratio=1, graded_5m=150)) is None


def test_preserve_evidence():
    assert s.fill(
        dict(cat=False, road_m=0), dict(cat=True, road_m=400, floor="pass")
    ) == dict(cat=False, road_m=0, floor="pass")


def test_network():
    for url in [
        "https://www.geospatial.jp/",
        "https://data.source.coop/",
        "https://www.moj.go.jp/",
        s.native.PREFIX + "17/1/1.png?other",
    ]:
        with pytest.raises(ValueError):
            s.allowed(url)
    with patch.object(
        s.shutil, "disk_usage", return_value=type("D", (), {"free": 4 * 1024**3})
    ):
        with pytest.raises(ValueError):
            s.space()


def test_replay_is_separate_from_lookup():
    import check_snowrecon_discretion_sweep as check
    d = s.inputs.cached_payload(s.inputs.DISCRETION_SWEEP)
    check.validate(d)
    assert [r["lot_count"] for r in d["rows"]] == [3, 6]
    assert {r["lane"] for r in d["rows"]} == {"pending_moj", "verify-doyu"}
    assert len(s.packet(d["rows"], False).splitlines()) == 1
    assert len(s.packet(d["rows"], True).splitlines()) == 4
    for r in d["rows"]:
        assert "refs" not in r and r["tier"] == "discretion"
        assert r["gates"]["cat"] and r["cat_max_grade"] <= 25
        assert r["vertical"]["measured_m"] == str(r["graded"][1])
    assert set(s.CAT_REPLAY) <= set(d["rows"][1]["cat_keys"])
    assert all(
        d["manifest"][key] == "404"
        for p in d["pending"] if p["source"] == s.RING for key in p["missing"]
    )
