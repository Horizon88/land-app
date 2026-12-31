import os, sys, re, json
from pathlib import Path

D = Path(__file__).parent
os.environ.setdefault("SG_WORK", os.devnull)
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
from montana import exclude, hosted, prior, PICKS, read
from triage import triage


def test_mt():
    m = read(D / "montana.json")
    assert set(m["lots"]) == set(prior["lots"]) and len(m["lots"]) == 19
    for i, v in m["lots"].items():
        assert set(v) == set(
            "subdivision survey_present parcels built_share_pct median_acres subdivision_link inside nearest_m within_5m outcome".split()
        )
        assert v["subdivision"] == "field_null"
        assert all(
            v[k] is None
            for k in "parcels built_share_pct median_acres subdivision_link inside nearest_m within_5m".split()
        )
        assert v["outcome"] == (
            "not a lead: resort or club land" if i in PICKS else "unresolved"
        )
    assert set(prior["sites"]["MT-4794AFC2C63919B1"]) == set(
        "40111705101010000 40111707101010000 40111708101010000".split()
    )
    assert all(v == "unresolved" for k, v in m["layouts"].items() if k != "control")


def test_no_distance_override():
    for a in [True, False]:
        for b in [True, False]:
            assert exclude(a, b, None, False) == (a and b)
    for dist in [0, 4.99, 5, 5.01, 5000]:
        assert exclude(False, False, dist, False) == (dist <= 5)
    assert exclude(False, False, None, True)
    for host in ["apps.fs.usda.gov", "data.fs.usda.gov"]:
        assert not hosted("https://" + host + "/EDW")
    hub = read(D / "hub.json")
    assert hub["result"] == "not_hosted_off_EDW"
    assert all(hosted(v["url"]) and v["excluded"] for v in hub["reviewed"])


def travel(row):
    assert set(row["travel"]) == set(
        "strip public airline major town city50k city100k".split()
    )
    assert all(x >= 0 for x in row["travel"].values())


def test_ut():
    weber = read(D / "weber.json")
    assert weber["blocks"] == 3 and weber["status"].startswith("multi_owner_assemblage")
    x = read(D / "iron.json")
    assert len(x["flags"]) == 3 and len(x["layouts"]) == 2
    assert x["flags"]["D-0316-0319-0000"]["high_assessed_value"] is True
    for k, v in x["layouts"].items():
        travel(v)
        assert (
            v["rule7"] == "checked"
            and v["owner_class"] == "unverified"
            and v["rule10"] == "owner not checked"
        )
        assert (
            v["crossing"]["gap_m"] == 0
            and v["crossing"]["rights"] == v["winter"] == "unknown"
        )
        assert v["coverage"]["percentage"] == max(v["easements"].values()) == 0
        assert v["return_m"] == (
            159.043212890625 if k.count("+") == 2 else 149.173095703125
        )
        assert v["margin_m"] == v["return_m"] - 150


def test_wa():
    rows = read(D / "wa.json")["rows"]
    assert len(rows) == 75 and rows == triage()
    reasons = [r["status"] for r in rows.values()]
    assert sum("139.5 m, 10.5 m short" in r for r in reasons) == 15
    assert sum("778.5669425685808" in r for r in reasons) == 8
    assert (
        sum(
            bool(re.search(r"pending_lidar \d+ of \d+ cells missing", r))
            for r in reasons
        )
        == 60
    )
    for v in rows.values():
        travel(v)


def test_privacy():
    for p in [
        *D.glob("*.json"),
        *D.glob("*.md"),
        Path("docs/snowrecon_us/mt-subdiv.json"),
    ]:
        assert not re.search(
            r"(?i)owner_?(name|address|city|zip)|subdivision_name|certificateofsurvey|registry_number|[\w.-]+@[\w.-]+|/Users/",
            p.read_text(),
        )
    assert "unsent" in (D / "edmund.md").read_text()
    assert not any(
        "guarded(" in line and "ironcountyut" in line
        for p in D.glob("*.py")
        if p.name != "test_followup.py"
        for line in p.read_text().splitlines()
    )


def test_iron_discretion_bound():
    from iron_return import shortfall

    gates = read(Path("docs/snowrecon_us/rank-w-mt-ut/UT-IRON-D-0316-0319-0000.json"))[
        "layouts"
    ]["D-0316-0319-0000+D-0342-0000-0000"]["gates"]
    assert shortfall(150, gates) == ""
    assert shortfall(145, gates) == " · 5 m short, discretion only"
    assert shortfall(144.999999999, gates).endswith("short, fail")
    assert shortfall(149.173095703125, gates) == " · 0.826904296875 m short, discretion only"
    gates["road"]["pass"] = False
    assert shortfall(149.173095703125, gates) == " · 0.826904296875 m short, fail"
    del gates["road"]
    assert shortfall(149, gates).endswith("short, fail")
