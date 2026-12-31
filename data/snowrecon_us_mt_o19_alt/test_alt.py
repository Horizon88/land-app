import sys, os, re
from pathlib import Path
import pytest

D = Path(__file__).parent
sys.path[:0] = list(
    map(
        str,
        [
            D,
            Path("scripts"),
            D.parent / "snowrecon_us_sweetgrass_rule10",
            D.parent / "snowrecon_us_mt_cadastral",
        ],
    )
)
os.environ.setdefault("SG_WORK", os.devnull)
from screen_alt import exact, key, ids, hand, higher, read
from evidence import prerequisite
from affiliation import identity, match


def test_order():
    r = read(D / "rule10.json")
    prerequisite(r)
    for change in [
        dict(layout=ids[0]),
        dict(lots={}),
        dict(outcome="not a lead: resort or club land"),
    ]:
        with pytest.raises(ValueError):
            prerequisite(dict(r, **change))
    with pytest.raises(AssertionError):
        exact(ids[0])
    assert set(exact(key)) == set(ids) == set(r["lots"])
    assert r["boundary"] == "unresolved (EDW timeout)" and r["outcome"] == "unresolved"
    for i, v in r["lots"].items():
        assert v["match"] == exact(key)[i]["match"] == "no_match"
        assert set(v) == set(
            "match inside subdivision survey_present valuation footprint_m2 built".split()
        )
        assert v["subdivision"] == "field_null"


def test_mailing():
    a = dict(
        OwnerName="TOKEN",
        OwnerAddress1="BOX",
        OwnerAddress2="UNIT A",
        OwnerAddress3="",
        OwnerCity="CITY",
        OwnerState="MT",
        OwnerZipCode="00000",
        agent="COMMON",
    )
    ref = {identity(a)}
    other = dict(a, OwnerName="TOKEN PLUS")
    assert match(identity(other), ref) == "match (mailing address)"
    for attr in ("OwnerCity", "OwnerAddress2", "OwnerState", "OwnerZipCode"):
        assert not match(identity(dict(other, **{attr: "OTHER"})), ref).startswith(
            "match"
        )


def test_access_and_boundary():
    e = read(D / "evidence.json")
    r = read(D / "approach.json")
    assert e["layout"] == r["layout"] == key and e["rule7"] == "checked"
    assert e["travel"] == hand["getting_there_km"] and len(e["travel"]) == 7
    assert e["coverage"]["percentage"] == max(e["easements"].values()) == 0
    assert e["boundary_verify"] == higher["overlaps"][ids[-1]]
    assert all(v["rights"] == "unknown" for v in r["intervals"])
    assert abs(sum(v["length_m"] for v in r["intervals"]) - r["road_length_m"]) < 0.01
    assert (
        abs(
            sum(v["length_m"] for v in r["intervals"] if v["winter"] == "unknown")
            - r["nearest_m"]
        )
        < 0.01
    )
    assert r["mdt_segments"] and r["road_start"] != r["terrain_base"]
    for item in e["boundary_verify"].values():
        for p in [D / "ravalli.md", Path("docs/snowrecon_us/o19-alt.json")]:
            assert str(item["depth_m"]) in p.read_text()


def test_packets_privacy():
    draft = (D / "edmund.md").read_text()
    assert len(re.findall(r"^\d+\. ", draft, re.M)) == 5
    assert draft.count("$1,136,363") == draft.count("MT-O19") == 1 and "unsent" in draft
    assert (D / "ravalli.md").read_text().count(key) == 1
    for p in [
        *D.glob("*.json"),
        *D.glob("*.md"),
        Path("docs/snowrecon_us/o19-alt.json"),
    ]:
        assert not re.search(
            r"(?i)owner_?(name|address|city|zip)|subdivision_name|certificateofsurvey|registry_number|[\w.-]+@[\w.-]+|/Users/",
            p.read_text(),
        )


def test_high_lot_ring():
    from ring import alt, high, private, six

    expected = set(
        "13187114101020000 13187114301010000 13187116101010000 13187122101010000 13187121101020000 13187123101010000".split()
    )
    report = read(D / "ring.json")
    assert set(report["lots"]) == set(six) == expected
    assert len(report["ledger"]) == 15 and report["ledger"] == alt["ledger"]
    assert alt["recorded_block"]["status"] == "same_owner"
    assert report["boundary"][high]["sources"]["pad"]["width_m"] > 5
    assert report["boundary"][private]["sources"]["pad"]["width_m"] > 5
    assert report["grid"]["missing"] == 0
    for i, row in report["lots"].items():
        assert row["contacts"] == report["ledger"][i]["contacts"]
        contact = row["contacts"][high]
        assert (contact["type"] == "corner") == (contact["shared_m"] == 0)
        assert row["ceiling_m"] == row["peak_m"] - report["floor_m"]
        assert not row["rule10"]["built"] and not row["rule10"]["high_assessed_value"]
        assert row["reason"]
        if i != private:
            assert (
                row["type"] == "Exempt Property"
                and row["manager"] == "USFS (federal fee)"
            )
            assert row["forest_overlap_m2"]["Bitterroot National Forest"] > 0
        else:
            assert row["block"] == "selected" and row["type"] == "Vacant Land"
            assert row["rule10"]["cadastral_affiliation"] == "no_match"
            assert row["private_ceiling_m"] >= 145


def test_private_groups():
    from ring import alt, private

    report = read(D / "ring.json")
    assert len(report["layouts"]) == 51
    assert sum("travel" in r for r in report["layouts"].values()) == 8
    extension = "+".join(sorted([*ids, private]))
    assert (
        report["layouts"][extension]["return_m"]
        == alt["extensions"][extension]["return_m"]
    )
    assert len([k for k in report["layouts"] if k.count("+") < 3]) == 7
    for k, r in report["layouts"].items():
        lots = k.split("+")
        assert private in lots and len(lots) <= 5 and not r["promote"]
        assert r["status"] == "boundary_review"
        assert all(report["ledger"][i]["block"] == "selected" for i in lots)
        if "reason" in r:
            assert len(lots) > 3 or r["ceiling_m"] < 145
        else:
            assert len(r["travel"]) == 7
            assert r["fit"]["floor_m"] == report["floor_m"]
            assert r["return_m"] == r["gates"]["intermediate"]["value"]
    for file in [D / "ravalli.md", Path("docs/snowrecon_us/o19-alt.json")]:
        text = file.read_text()
        assert "HTTP 500" in text and "7.01468137438901" in text and private in text
