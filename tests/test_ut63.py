"""Offline regressions for v20.63 Utah."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ut63 as a


def site(k):
    return a.read(a.OUT / (k + ".json"))


def test_block():
    row = site(a.ID)
    assert row["best"] == "230110005" and len(row["contacts"]) == 10
    assert {x["block"] for x in row["block"]["lots"].values()} == {1}
    for v in row["contacts"].values():
        for x in v["contacts"].values():
            assert x["type"] == a.contact_type(x)
    assert len(row["layouts"]) == 3
    for key, v in row["layouts"].items():
        old = a.OLD["layouts"][key]
        assert v["source"].endswith("/layouts/" + key)
        assert a.b.same_block(key, row["contacts"])
        assert v["clears_terrain"] == a.f.c.clears(old)
        assert v["exposure"]["source_cell_m"] == 1 and not v["lead"] and not v["claim"]
        assert all(
            "/Elevation/1m/" in w["url"]
            for i in old["windows"]
            for w in a.OLD["dem"][i]["windows"]
        )
    v = row["layouts"][row["best"]]
    assert (v["return_m"], v["days"]) == (166.82421875, 6.045492900890252)
    for key, x in row["layouts"].items():
        if "+" in key:
            x["clears_terrain"] = False
    assert a.choose(row["layouts"]) == row["best"]


def test_flags_and_diligence():
    row = site(a.ID)
    assert sum(x["high_assessed_value"] for x in row["flags"].values()) == 2
    for x in row["flags"].values():
        assert x["built_on"] and x["footprint_m2"] == 0 and x["houses"] == 1
        assert x["cohort"]["eligible"] == 3869
        assert (
            x["ratio"]
            == a.lf.valuation(x["value"], x["acres"], 98842.15258686614)["ratio"]
        )
        assert x["ratio"] < 3
    assert row["layouts"][row["best"]]["clears_terrain"]
    dd = row["rule7"]
    assert dd["status"] == "checked" and dd["lot"] == row["best"] and dd["records"] == 1
    assert dd["deeds"] == "not_available_public" and dd["for_sale"] == "unknown"
    assert dd["easement"]["easement_label"] == "none_mapped"
    assert dd["access"]["winter"] == dd["access"]["legal"] == "unknown"
    assert sum(x["length_m"] for x in dd["access"]["crossings"]) == pytest.approx(
        dd["access"]["total_m"]
    )
    assert dd["priority"]["seasonal"] and dd["priority"]["along_5m"] == 0
    assert dd["minerals"]["oil_gas"] == ["Closed"]
    assert len(dd["glo"]["sections"]) == 2 and len(dd["sale"]["sources"]) == 4


def test_affiliation():
    row = site(a.ID)
    assert set(row["rule10"].values()) == {"unresolved"}
    assert (
        row["block"]["reference_records"] == 77 and row["affiliation"]["subset"] == 178
    )
    assert row["affiliation"]["all_file_name_subsections"] == ["03"]
    assert not any(row["affiliation"]["club"].values())
    assert not any(row["affiliation"]["powder"].values())
    op = row["operating"]["lots"][row["best"]]
    assert op["nearest_m"] == 22082.545892160182 and a.verdict(op) == "unresolved"
    assert a.verdict(dict(op, inside=True)).startswith("not a lead")
    assert a.verdict(op, resort=True) == "unresolved"
    assert a.verdict(op, resort=True, built_out=True).startswith("not a lead")
    assert not any(a.comparison(("a", ("u", 1)), [("ab", ("u", 2))]).values())
    assert a.comparison(("a", None), [("a", None)]) == {
        "record_match": True,
        "unit_match": False,
    }
    assert a.comparison((None, ("u", 1)), [(None, ("u", 1))])["unit_match"]
    assert not a.tuple_key("", None, None)


def test_tls(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "W", tmp_path)
    with (
        patch.object(a.u, "disk_sample"),
        patch.object(
            a.mt, "metered", side_effect=a.requests.exceptions.SSLError()
        ) as call,
    ):
        a.rich_tls()
        with pytest.raises(FileExistsError):
            a.rich_tls()
        assert (
            call.call_count == 1
            and call.call_args.kwargs["verify"] == "/etc/ssl/cert.pem"
        )
    rich = site(a.f.RICH["id"])
    assert "unable to get local issuer certificate" in rich["tls"]["error"]
    assert rich["tls"] == site("handoff")[1]["tls"] and list(
        map(len, rich["groups"])
    ) == [7, 2]


def test_floors_and_scope():
    assert set(site("cards")) == {a.ID, a.f.RICH["id"], *[r["id"] for r in a.R]}
    for r in a.R:
        k = r["id"]
        v = site(k)
        assert v["score"] == r["score"] and not a.u.qualified(v["fit"])
        assert (
            v["fit"]["r2"] < 0.4 and v["fit"]["floor_m"] is None and "layouts" not in v
        )
        if a.county(r) == "Wasatch":
            assert (
                set(v["rule10"]) == set(r["lots"])
                and v["fit"]["r2"] == 0.39868276924190077
            )
            assert "resort status unresolved" in site("cards")[k]["lines"][0]
            assert v["irs"]["status"].startswith("unresolved")
    for k in site("cards"):
        v = site(k)
        assert not v["lead"] and len(v["travel_km"]) == 7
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
