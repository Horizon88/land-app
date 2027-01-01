import json, sys, re, hashlib
from pathlib import Path

D = Path(__file__).parent
sys.path[:0] = [str(D), "scripts"]
from match81 import match, BLOCKED, ruling
from check_snowrecon_story import safe
from snowrecon_us72 import category


def get(key):
    return json.loads((D / (key + ".json")).read_text())["data"]


r = get("review")


def test_queue():
    rows = r["others"]
    assert (
        len(rows) == 11
        and not r["discretion_candidates"]
        and not r["raw_pass_candidates"]
    )
    records = json.load(open("data/gate76d/comparison.json"))["records"]
    indices = set()
    for k, a in rows.items():
        assert a["basis"] == (
            "multi_owner_assemblage"
            if k.startswith("Weber")
            else "ownership_unverified"
        )
        assert a["boundary_ok"] == (not k.startswith("Weber"))
        assert a["fit"]["status"] == "qualified" and a["fit"]["n"] == len(
            a["fit"]["stations"]
        )
        assert a["safe"]["cat"] and a["safe"]["return"] and a["longest_m"] >= 100
        assert len(a["travel"]) == 7 and a["exposure"]["area_m2"] >= 0
        assert (
            a["status"] == "discretion with steep review"
            and a["rule10"] == "unresolved"
        )
        assert (
            0 < 150 - a["return_m"] <= 5 and a["range_m"] == [150 - a["return_m"]] * 2
        )
        for obs in a["records"]:
            i = obs["index"]
            assert i not in indices and obs == dict(records[i], index=i)
            indices.add(i)
    assert len(indices) == 13
    for item in get("replay").values():
        assert all(
            "/1m/" in w["url"] and w["identical"] for w in item["grid"]["windows"]
        )


def test_exclusions():
    prior = json.load(open("data/nv78/report.json"))["cache_review"]
    assert (
        r["excluded"]["Powder Mountain neighbours"] == prior["excluded"]
        and len(prior["excluded"]) == 4
    )
    assert (
        set(r["cache"]["groups"]) == set(prior["groups"]) and len(prior["groups"]) == 30
    )
    web = r["excluded"]["Weber #481/#496"]
    assert len(web) == 5 and all(
        i in Path("docs/snowrecon_us/land-status.js").read_text() for i in web
    )
    assert not set(web).intersection(get("weber"))
    assert not get("weber")["230070009"]["comparable"]
    assert get("boundary")["Weber|230070009"]["boundaries"]["pad"]["width_m"] > 5


def test_match():
    refs = [("A", "unit city region zip")]
    assert not any(match(("B", "unit"), refs).values())
    assert not any(match((None, None), [(None, None)]).values())
    assert match(("B", refs[0][1]), refs) == dict(entity=False, full_tuple=True)
    assert match(("A", None), refs) == dict(entity=True, full_tuple=False)
    assert (
        category(dict(NAME="", SUBSECTION="03", NTEE_CD="N"), "") == "non_club_exempt"
    )
    assert category(dict(NAME="", SUBSECTION="07", NTEE_CD="N"), set()) == "ski_or_club"


def test_block():
    a = r["cache"]
    assert (
        a["rule10"] == BLOCKED
        and a["return_m"] == 167.487060546875
        and len(a["travel"]) == 7
    )
    assert a["flags"]["building"] == "conflicting" and a["flags"]["high"]
    assert len(get("affiliation")["lots"]) == 10
    for v in get("affiliation")["lots"].values():
        assert all(v["matches"]["Powder Mountain Ski Resort"].values())
    assert len(get("overlap")) == 2 and all(
        not v["block_member"] and v["runs"]["length_m"] > 0 for v in get("overlap")
    )
    chain = a["rule7"]["chain"]
    assert (
        abs(sum(i["length_m"] for i in chain["crossings"]) / chain["total_m"] - 1)
        < 0.01
    )
    assert chain["legal"] == chain["winter"] == "unknown"
    assert get("probes")["https://businessregistration.utah.gov/"] == "HTTP 403"
    assert 'if (D / "probes.json").exists()' in (D / "flags81.py").read_text()
    assert (
        BLOCKED
        in Path("docs/snowrecon_us/discretion-ut/cache-16-014-0002.md").read_text()
    )
    assert len(a["lots"]) == 10 and set(a["lots"].values()) == set(
        a["groups"].values()
    ) == {BLOCKED}


def test_operating_run():
    overlap = [{"block_member": False, "runs": {"length_m": 1}}]
    assert ruling(True, overlap) == BLOCKED
    assert ruling(False, overlap) == "unresolved"
    overlap[0]["runs"]["length_m"] = 0
    assert ruling(True, overlap) == "unresolved"


def test_scope():
    assert r["pin"] == "0105f9648868dce15ed3caf315d675a05dd22e5d"
    assert (
        r["sha256"]
        == hashlib.sha256(
            Path("scripts/snowrecon_search_gate2.py").read_bytes()
        ).hexdigest()
        == "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"
    )
    assert (
        r["meter"]["minimum_free_bytes"] >= 5 * 2**30
        and 0 < r["meter"]["acquired_bytes"] < 2**31
    )
    assert (
        get("east")["status"] == "pending_lidar_final" and len(get("east")["tnm"]) == 3
    )
    for file in D.glob("*.json"):
        obj = json.loads(file.read_text())
        assert obj["discretion_with_steep_review"]
        safe(obj)
        assert not re.search(
            r"owner_name|owner_address|owner_city|registry_number|mailing_address|agent_name|\bP\.?O\.? Box\b|@",
            file.read_text(),
            re.I,
        )
