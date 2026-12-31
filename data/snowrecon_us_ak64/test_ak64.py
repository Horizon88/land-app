import os, sys, re, subprocess
from pathlib import Path
from unittest.mock import patch
import requests

D = Path(__file__).parent
os.environ.setdefault("SG_WORK", os.devnull)
sys.path[:0] = [
    str(D),
    "scripts",
    str(D.parent / "snowrecon_us_sweetgrass_rule10"),
    str(D.parent / "snowrecon_us_mt_cadastral"),
]
from floor64 import read, compute, qualify, BOROUGHS, rows
from audit64 import status
from ladder64 import equivalent
from ledger64 import screen, common, connected
from cards64 import DOC


def test_floor_offline():
    with patch.object(
        requests.sessions.Session, "request", side_effect=AssertionError
    ), patch("subprocess.check_output", side_effect=AssertionError):
        r = compute()
    assert r == read(D / "floors.json") and len(r["sites"]) == 10
    assert len(r["qualified"]) == 9 and len(r["ghcn"]) == 37
    assert all(i.startswith("USS") for i in r["ghcn"].values())
    assert not qualify(5, 1) and not qualify(6, 0.39999) and qualify(6, 0.4)
    assert all(
        v["status"] == "no_R0_floor"
        and v["floor_m"] is None
        and v["n"] == len(v["stations"])
        and not v["same_station_fit"]
        for v in r["sites"].values()
    )
    assert all(
        r["tier"] == "unverified" and not r["passed"] for b in BOROUGHS for r in rows(b)
    )
    assert set(read(DOC)) == set(r["sites"])
    access = read("docs/snowrecon_access.json")["plots"]
    assert all(len(access[i]) >= 14 for i in r["sites"])


def test_sources():
    one = dict(id=1, vertical_delta_m=0.5, return_delta_m=-0.5, steep_unchanged=True)
    assert equivalent([one, dict(one, id=2)])
    for change in [
        {},
        {"id": 2, "return_delta_m": 0.501},
        {"id": 2, "vertical_delta_m": -0.501},
        {"id": 2, "steep_unchanged": False},
    ]:
        assert not equivalent([one, dict(one, **change)])
    assert status({"floor_m": 0}, "ifsar5") == "no_verified_lidar"
    assert status({"floor_m": None}, "lidar") == "no_R0_floor"
    l = read(D / "ladder.json")
    assert not l["kenai"]["lidar_dtm"] and l["matsu"]["lot_envelope_hits"] == {
        "66912": [],
        "77049": [77],
    }
    assert all(v["products"] == 0 and not v["accepted"] for v in l.values())


def test_blocks_and_privacy():
    audit = read(D / "audit.json")
    for b in BOROUGHS[:4]:
        d = read(D / (b + ".json"))
        assert set(d["contacts"]) == set(d["flags"]) == set(audit[b]["decisions"])
        assert not audit[b]["promote"]
        labels = {i: f["block"] for i, f in d["flags"].items()}
        for k, f in d["flags"].items():
            assert set(f) == {
                "block",
                "land_class",
                "irs_eo",
                "building_positive",
                "plat_present",
                "zoning_present",
                "openskimap",
                "rule10",
            }
            assert f["block"] is None or type(f["block"]) is int
            assert re.fullmatch(
                r"no_match \(142 orgs compared\)|owner_fields_missing", f["irs_eo"]
            )
            assert k.isdigit() and d["contacts"][k]
        if b == "matsu":
            assert d["same_owner"] is None and common(d["ids"], labels)
        else:
            assert common(d["ids"], labels) == d["same_owner"]
        original = {
            "+".join(sorted(r["parcels"])): r
            for r in read("data/snowrecon_ak_blocks/" + b + "/report.json")["layouts"]
        }
        for k, v in d["groups"].items():
            assert common(k.split("+"), labels) and len(k.split("+")) <= 5
            assert v["reason"] == "no_R0_floor"
            if v["terrain"]:
                assert all(original[k][key] == val for key, val in v["terrain"].items())
    assert not read(D / "kenai.json")["same_owner"]
    assert not common(["a", "b"], {"a": None, "b": None})
    a = read(D / "anchorage.json")
    assert len(a["contacts"]) == 19 and len(a["groups"]) == 3 and a["same_owner"]
    assert a["groups"]["+".join(a["ids"])]["terrain"]["dry_days"] == 1.4217191126616693
    for path in [*D.glob("*.json"), DOC, *D.glob("*.md")]:
        assert not re.search(
            r'(?i)owner_?(name|address|city|zip)|"street"|"mailing_address"|"owner"|[\w.-]+@[\w.-]+|/Users/',
            path.read_text(),
        )
    assert (
        int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
        > 5 * 2**20
    )


def test_footprint_and_steep_addition():
    for inside, near in [(True, True), (False, True), (False, False)]:
        assert (
            screen(dict(inside=inside, within_5m=near), "no_match").startswith(
                "not a lead"
            )
            == near
        )
    graph = {"upper": {"base"}, "base": {"upper", "extra"}, "extra": {"base"}}
    assert connected(["upper", "base"], graph) and connected(
        ["upper", "base", "extra"], graph
    )
    from snowrecon_ak_owner_blocks import classify

    r = dict(
        dem="lidar",
        drop=220,
        return_m=160,
        road_m=0,
        dry_days=4,
        cat_clear=True,
        return_clear=True,
        steep_max_run_m=0,
    )
    assert classify(r)["terrain_class"].startswith("terrain_confirmed")
    assert classify(dict(r, steep_max_run_m=150))["steep_review"]
    assert classify(r)["terrain_class"].startswith("terrain_confirmed")


def test_assessment_and_zoning_flags():
    values = read(D / "values.json")
    assert [k for k, v in values["flags"].items() if v["total"]] == ["19113056"]
    assert all(v["buildings"] is not True for v in values["flags"].values())
    assert "High assessed value flag" in str(
        read(DOC)[rows("kenai")[0]["snowrecon_id"]]
    )
    for b, layers in read(D / "zones.json").items():
        for layer in layers.values():
            assert set(layer) == set(read(D / (b + ".json"))["ids"])
            assert all(v["resort_indicator"] is False for v in layer.values())
