"""A union upper bound alone is never evidence for a site."""

import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_story import safe
    from snowrecon_publish_ravalli113 import validate
    from snowrecon_ravalli113 import D, R, read, connected, gate, sh, transform, xy


def get(name):
    return read(D / (name + ".json"))


def test_rebuild_required():
    rows = get("evaluation")
    choices = get("choices")
    assert len(choices) == 144 and sum(x["above"] for x in choices) == 76
    assert {
        str(i)
        for i, c in enumerate(choices)
        if len(c["lots"]) <= 3 and (c["above"] or not i)
    } == set(rows)
    assert not connected(["a", "b"], {"a": {"b": 0}})
    assert all(connected(x["lots"], get("edges")) for x in choices)
    with pytest.raises(AssertionError):
        validate("8", dict(rows["8"], lots=list(get("edges"))))
    for i, row in rows.items():
        v = validate(i, row)
        assert v["fit"] == choices[int(i)]["fit"]
        assert row["uses"] == dict(cat=["Q03"], descent=["Q03"])
        assert v["terrain"]["road_m"] == 961.1790221366665
        assert row["margin_m"] == -2.0390625
        assert row["overlap_m"] == dict(cat=0, descent=0)
        assert set(v["travel"]) == {
            "strip",
            "public",
            "airline",
            "major",
            "town",
            "city50k",
            "city100k",
        }
    for i, row in rows.items():
        assert row["label"] == get("stop-" + i)["status"] == "start_below_floor"
        assert (
            row["floor_m"] == 1608.4416198093156
            and row["start_margin_m"] == -44.985198910878125
        )
        if i != "0":
            assert (
                row["sensitivity"]["floor_m"] == 1524.8918374133364
                and "gates" not in row
            )
    assert all(v["start_margin_m"] < 0 for v in get("pairs/checks").values())
    assert (
        rows["8"]["sensitivity"]["by_lot"]["Q04"]["ski_ac_above_floor"] > 51
        and not rows["6"]["sensitivity"]["by_lot"]["Q01"]["ski_ac_above_floor"]
    )
    assert get("route-8")["exposure"]["area_m2"] == 1354


def test_m1_only():
    g = get("evaluation")["8"]["sensitivity"]["gates"]
    row = dict(
        road_m=g["road"]["value"],
        return_15_25_m=g["intermediate"]["value"],
        transport=True,
        steep_sustained=True,
        drop=g["vertical"]["value"],
        vert_above_floor_m=g["floor"]["value"],
        ski_ac_above_floor=g["floor"]["ski_ac"],
        models=gate.us.capacity(g["floor"]["ski_ac"], g["floor"]["value"]),
    )
    assert gate.steep_discretion(row, True, True)
    assert not gate.steep_discretion(row, False, True)
    for override in [
        dict(road_m=1000.01),
        dict(models=gate.us.capacity(1, 200)),
        dict(return_15_25_m=144.999),
        dict(vert_above_floor_m=149),
    ]:
        assert not gate.steep_discretion({**row, **override}, True, True)


def test_legal_and_overlay():
    rows = get("crossings")
    assert all(
        x["block"] == "Q6" and x["rights"] == "no_record_found" for x in rows.values()
    )
    assert sum(x["connector_m"] for x in rows.values()) == pytest.approx(
        961.1790221366665
    )
    assert get("rights")["inventory"]["segments"][0]["PRIVATE RANCH ROAD"]["near_m"] > 0
    assert not any(any(x.values()) for x in get("control")["lots"].values())
    assert get("plats")["MSDI"]["original_m2"] > 2500000
    ce = sh.union_all(
        [sh.geometry.shape(x["geometry"]) for x in read(R / "extended.json")]
    )
    for mode, m in [("cat", 138.76176804651283), ("descent", 142.48215089948712)]:

        def length(route):
            return transform(
                xy, ce.intersection(sh.LineString(route["paths"][mode]["polyline"]))
            ).length

        assert length(get("route-8")) == 0 and length(
            read(R / "route-100.json")
        ) == pytest.approx(m)


def test_public():
    for path in D.rglob("*.json"):
        safe(read(path))
    for ext in ["html", "md"]:
        s = (R.parent / f"ravalli-113.{ext}").read_text()
        safe(s)
        assert (
            "lead" not in s.lower()
            and "terms_unknown" in s
            and "2.0390625 m under" in s
        )
    assert get("disk")["removed"] and get("disk")["metered"] < 2**30
    assert all(
        r["free_bytes"] >= 6 * 2**30 and "?" not in r["url"]
        for v in get("requests").values()
        for r in v["requests"]
    )
