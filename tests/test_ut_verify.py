"""Offline v20.53 evidence checks. No county or raster requests."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ut_verify as u


def record(row):
    return u.read(u.OUT / (row["id"] + ".json"))


def test_scope_meter_privacy():
    cards = u.read(u.OUT / "cards.json")
    assert set(cards) == {r["id"] for r in u.UT + u.ID} | {"MT-O70"}
    assert [r["rank"] for r in u.ID] == [36, 39, 40, 42, 46, 49]
    run = u.read(u.OUT / "run.json")
    assert 0 < run["reserved_bytes"] <= run["limit"] == 2**31
    assert run["minimum_sample"] >= 5 * 2**30

    def visit(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k not in ("ownership", "same_owner"):
                    assert not re.search(
                        "owner|mailing|address|registry|person|taxpayer|assessment_code",
                        k,
                        re.IGNORECASE,
                    )
                visit(x)
        if isinstance(v, list):
            for x in v:
                visit(x)

    for path in u.OUT.glob("*.json"):
        visit(u.read(path))
    for k in cards:
        d = u.read(u.OUT / (k + ".json"))
        assert not d["lead"] and len(d["travel_km"]) == 7
        for item in [*d.get("records", {}).values(), *d.get("contacts", {}).values()]:
            assert item["block"] is None or type(item["block"]) is int
            assert item["kind"] in {
                "government",
                "unknown",
                "unverified",
                "company_or_llc",
                "timber_or_resource_company",
            }


def test_identity_and_union():
    a = u.sh.box(0, 0, 1, 1)
    table = u.duplicates([("a", a), ("b", a.reverse()), ("b", u.sh.box(1, 0, 2, 1))])
    assert table["records"][1]["duplicate_of"] == 0 and table["unique_m2"] == 2
    assert not table["needs_measurement"] and table["pairs"][0]["overlap_m2"] == 1
    assert u.needs_measurement(a, u.sh.box(0, 0, 2, 1))
    w, i = map(record, u.UT)
    assert w["same_owner"] is False and {x["block"] for x in w["records"].values()} == {
        1,
        2,
        3,
    }
    assert w["ugrc"]["230440012"]["records"] == 3
    assert w["cited"][w["best"]]["return_m"] == 406.765869140625
    t = i["unions"][i["best"]]
    assert (
        len(t["records"]) == 7
        and len(t["pairs"]) == 21
        and not any(x["equal"] for x in t["pairs"])
    )
    assert i["same_owner"] is None and "403" in i["county_source"]
    assert i["cited"][i["best"]]["return_m"] == 159.043212890625
    assert (
        i["cited"][i["best"].rsplit("+", 1)[0]]["shortfall"]["margin"]
        == -0.826904296875
    )
    for d in (w, i):
        assert not d["remeasured"] and all(
            x["changed_m2"] == 0 for x in d["unions"].values()
        )
        assert u.read(u.OUT / "handoff.json")[d["id"]]["records"] == d["records"]


def test_depth():
    v = u.read(u.OUT / "MT-O70.json")
    assert v["floor_m"] is None and v["outcome"] == "boundary_review"
    assert [
        v["layers"][k]["depth_m"]
        for k in ("PAD-US", "BLM SMA", "Montana cadastral public")
    ] == [7.182015389166446, 7.589801442708712, 5.246218750814856]
    for m in (4.999, 5, 5.001):
        assert (
            u.stats(u.sh.box(0, 0, 50, 50), u.sh.box(0, 0, m, 50))["status"]
            == "boundary_review"
        ) == (m > 5)


def test_floor_and_exact_citations():
    prior = u.old()
    count = 0
    for r in u.ID[:-1]:
        d = record(r)
        assert u.qualified(d["fit"]) and not u.qualified(dict(d["fit"], n=5))
        assert not u.qualified(dict(d["fit"], r2=0.39))
        assert d["before"] and set(r["lots"]) <= d["contacts"].keys()
        for win in (d["dem"] or {}).get("windows", []):
            assert "/Elevation/1m/" in win["url"]
            if not win["cog"]:
                assert win["native"] == win["encoded"]
        for k, v in d["layouts"].items():
            lots = k.split("+")
            assert (
                len(lots) <= 5 and len({d["contacts"][i]["block"] for i in lots}) == 1
            )
            if k in prior:
                assert v["status"] == "prior" and v["citation"] == prior[k]
            elif v["status"] == "measured":
                count += 1
                assert (
                    v["cat_hits"] == v["return_hits"] == 0
                    and v["exposure"]["source_cell_m"] == 1
                )
                assert v["assessment"] == "unverified" and v["return_m"] < 145
                assert v["traces"]["return_line"] and v["native"]["analysis_cells"] > 0
            else:
                assert v["status"] == "reserve" and len(lots) > 3
    assert count == 11
    cited = record(u.ID[-1])
    assert cited["return_m"] == 171.009521484375 and set(cited["lots"]) < set(
        cited["related"]["lots"]
    )


def test_weber_resort_exclusion():
    row = record(u.UT[0])
    result = row["rule10"]
    assert result["status"] == "not a lead: resort or club land" and not result["lead"]
    assert result["complete_references"] == 77 and result["reference_plats"] == 26
    assert result["lots"]["230440010"]["mail_unit_match"]
    assert all(v["house_count"] == 1 for v in result["lots"].values())
    assert all(result["lots"][i]["high_value"] for i in row["lots"])
    assert u.read(u.OUT / "handoff.json")[row["id"]]["rule10"] == result
    text = " ".join(u.read(u.OUT / "cards.json")[row["id"]]["lines"])
    assert "not a lead: resort or club land" in text and "162 m" in text and "OpenStreetMap" in text
    assert "negotiations" not in text and "Full county mailing" in text
