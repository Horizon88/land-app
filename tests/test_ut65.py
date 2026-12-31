"""Offline regressions for v20.65 Utah."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ut65 as a


def site(k):
    return a.read(a.OUT / (k + ".json"))


def test_house_flags_do_not_change_results():
    d = site(a.ID)
    assert set(d["houses"]) == set(a.LOTS)
    assert d["footprints"]["layer_release"] == "2018-10-12"
    for i, row in d["houses"].items():
        assert row["built_on"] == a.built(row) == "conflicting"
        assert row["ms_m2"] == 0 and row["state"]["HOUSE_CNT"] == "1"
        assert row["county"]["NUM_RES_IMPS"] == row["county"]["NUM_COM_IMPS"] == 0
        assert row["naip"]["date"] == "2024-07-10" and row["occupancy"] == "unknown"
        assert row["ratio"] == a.BASE["flags"][i]["ratio"]
        assert a.built(dict(row, ms_m2=1)) == "conflicting"
    assert sum(x["high_value"] for x in d["houses"].values()) == 2
    assert all(
        x["clears_terrain"] and not x["lead"] and not x["claim"]
        for x in d["layouts"].values()
    )


def test_exact_grid_and_single():
    d = site(a.ID)
    layouts = d["layouts"]
    assert layouts == a.layouts()
    assert d["best"] == a.a.choose(layouts) == "230110005"
    single, pair, triple = [layouts["+".join(a.LOTS[:i])] for i in range(1, 4)]
    assert single["days"] == 6.045492900890252 and single["return_m"] == 166.82421875
    assert pair["days"] > triple["days"] > single["days"]
    assert single["link_m"] == pair["link_m"] > triple["link_m"]
    for k, v in layouts.items():
        assert v["source"].endswith("/layouts/" + k)
        assert v["connected"] and v["road_m"] == 0
        assert v["cat_hits"] == v["return_hits"] == 0
        assert all("/Elevation/1m/" in x["url"] for x in d["dem"][v["grid"]]["windows"])
        if "+" in k:
            v["clears_terrain"] = False
    assert a.a.choose(layouts) == d["best"]


def test_one_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "W", tmp_path)
    with (
        patch.object(a.time, "sleep") as backoff,
        patch.object(a, "host", side_effect=a.requests.ConnectTimeout) as call,
    ):
        a.retry("Weber", call)
        with pytest.raises(FileExistsError):
            a.retry("Weber", call)
        call.assert_called_once()
        backoff.assert_called_once_with(2)
        assert a.read(tmp_path / "Weber")["status"] == "rule10_unresolved"
    zones = site(a.ID)["zoning"]
    assert zones["Rich"]["result"]["zones"][a.f.RICH["lots"][0]] == ["FR-40"]
    assert not any(zones["Weber"]["result"]["zones"].values())
    assert all(
        v["status"] == "rule10_unresolved" and v["attempts"] == 1
        for v in zones.values()
    )


def test_screen_precedes_terrain():
    for r in a.R[1:3]:
        d = site(r["id"])
        with pytest.raises(AssertionError):
            a.outcome(r, d["fit"], None)
        review = d["rule10"]
        op = review["operating"]["lots"][r["lots"][0]]
        assert not op["inside"] and not op["within_5m"]
        assert review["verdict"] == a.a.verdict(op) == "unresolved"
        assert review["county"]["error"] == "ConnectTimeout"
        assert review["comparison"].startswith("unresolved")
        blocked = a.a.verdict(dict(op, inside=True))
        assert (
            a.outcome(r, d["fit"], dict(review, verdict=blocked))
            == "not a lead: resort or club land"
        )
    summit = site(a.R[1]["id"])["rule10"]
    assert summit["all_uses"]["inside"] and len(summit["intersections"]) == 2
    assert all(
        set(x["uses"]) == {"hike", "fatbike"} and not x["linked_areas"]
        for x in summit["intersections"]
    )
    assert summit["operating"]["lots"]["PCH-2-D"]["nearest_m"] == 6.469178191688026


def test_floors():
    assert [r["rank"] for r in a.R] == [267, 278, 279, 286, 307, 308, 309, 310]
    for r in a.R:
        d = site(r["id"])
        fit = d["fit"]
        assert d["score"] == r["score"] and not a.u.qualified(fit)
        assert fit["n"] < 6 or fit["r2"] < 0.4
        assert d["outcome"] == "no_r0_floor" and "layouts" not in d
        assert str(fit["r2"]) in site("cards")[r["id"]]["lines"][-1]
    assert site(a.R[2]["id"])["fit"]["r2"] == 0.39002026540032825
    assert site(a.R[4]["id"])["fit"]["n"] == 2
    with pytest.raises(ValueError):
        a.outcome(a.R[0], a.OLD["fit"], None)


def test_scope_privacy():
    assert set(site("cards")) == {a.ID, *[r["id"] for r in a.R]}
    for k in site("cards"):
        d = site(k)
        assert not d["lead"] and len(d["travel_km"]) == 7
    for file in a.OUT.glob("*.json"):
        assert not re.search(
            r'"[^"]*(?:address|mailing|owner_name|taxpayer|registry|assessment_code|person|serial_num|account_num|ein|cse_nr|name_one|zipcode|city_state|street)[^"]*"\s*:',
            file.read_text(),
            re.IGNORECASE,
        )
    run = site("run")
    assert (
        0 < run["reserved_bytes"] <= run["limit"] == 2**31
        and run["minimum_sample"] >= 5 * 2**30
    )
