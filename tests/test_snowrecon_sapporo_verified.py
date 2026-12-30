import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_sapporo_verified as run
import check_snowrecon_sapporo_verified as check


@pytest.fixture(scope="module")
def report():
    return run.b.read(run.inputs.SAPPORO_VERIFIED)


def test_report(report):
    check.validate(report)


def test_geography(report):
    for code, meta in run.regions().items():
        assert all(report["wards"][code][k] == v for k, v in meta.items())
    assert report["wards"]["01106"]["name"] == "南区"
    assert len(report["wards"]["01391"]["cells"]) == 2


def test_steep_stop_scope(report):
    assert len(report["stops"]) == 8
    assert {x["town"] for x in report["stops"]} == {"古平町"}
    assert all(x["steep_m"] == 107.5 for x in report["stops"])
    assert report["rules"]["steep_touch"] == "enters_steep_cell"
    assert report["rules"]["steep_buffer_m"] == 0


def test_preference_and_ledger(report):
    assert report["preflight"]
    for ward in report["wards"].values():
        if "sets" not in ward:
            continue
        assert len(ward["closest"]) <= 5
        for x in ward["sets"]:
            if x.get("review"):
                assert x["gate"] != "eligible"
            if x.get("growth"):
                assert x["growth"]["added"] in x["lots"]
            if x.get("existing"):
                assert x["id"] not in report["sites"]
            if x.get("id") in ward["closest"]:
                assert set(run.adjoining(report, x)) <= report["adjacent"].keys()
            if x["gate"] == "eligible":
                assert x["id"] in report["sites"]
                assert x["roles"].keys() == set(x["lots"])
                assert set(x["view"]["margins"]) == set(report["targets"])


def test_cache_identity():
    assert run.memo_key(["a"], {"tile": "x"}, "s") != run.memo_key(
        ["a"], {"tile": "y"}, "s"
    )
    assert run.memo_key(["a"], {"tile": "x"}, "s") != run.memo_key(
        ["a"], {"tile": "x"}, "t"
    )


def test_smaller_requires_no_extra_decision():
    small = {"needs": ["return_graded"]}
    large = {"needs": ["return_graded", "tbar_flag"]}
    assert run.smaller(["a", "b"], large, {("a",): small}) is small
    assert not run.smaller(["a", "b"], small, {("a",): large})
    assert not run.smaller(["a", "b"], large, {("a",): dict(small, avoidance=True)})
    assert not run.smaller(["a", "b"], large, {("c",): small})


def test_slivers(report):
    lots = [v for t in report["wards"].values() for v in t.get("records", {}).values()]
    assert any(v["review"] for v in lots)
    for v in lots:
        assert not set(v["blocks"]).intersection(v["review"])
        assert all(0 <= v["overlaps"][kind][2] <= 5 for kind in v["review"])
        for kind in {"kokuyu", "hoan"} & v["overlaps"].keys():
            assert kind in (v["review"] if v["overlaps"][kind][2] <= 5 else v["blocks"])


def test_bankei_and_access(report):
    rows = [
        x for ward in report["wards"].values() for x in ward.get("sets", [])
        if x["gate"] == "eligible"
    ]
    assert {x["id"] for x in rows if min(x["bankei"]["area_m"], x["bankei"]["line_m"]) <= 50} == {
        "63483c49a430", "f482e0a57535", "dcdc1f7c5d76", "9509ed5b9381", "425d624a1f0d"
    }
    import snowrecon_access as access

    data = run.b.read("docs/snowrecon_access.json")
    for x in rows:
        gap = x["bankei"]
        assert min(gap["area_m"], gap["line_m"]) > 0
        assert gap["line_way"] in report["bankei"]["lines"]
        point = tuple(round(v, 7) for v in access.origin(x["geometry"]))
        values = data["plots"][x["id"]]
        assert len(values) == 22
        for i, tenths in zip(values[::2], values[1::2]):
            assert tenths == round(10 * access.distance(point, data["points"][i][-2:]))
