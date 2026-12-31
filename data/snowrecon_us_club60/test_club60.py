import os, sys, subprocess, json, re
from pathlib import Path

D = Path(__file__).parent
os.environ.setdefault("SG_WORK", os.devnull)
sys.path[:0] = [
    str(D),
    "scripts",
    str(D.parent / "snowrecon_us_sweetgrass_rule10"),
    str(D.parent / "snowrecon_us_mt_cadastral"),
]
from report60 import verdict, REJECT, BASE, TRIO, read, CARDS, HAND, pinned, TABS
from screen60 import reference, address, match, IDS, af, normalize, sh
from maps import classify, BUFFER_M

data = read(D / "checks.json")
review = read(D / "review.json")


def test_exact():
    row = dict(
        NAME="TOKEN A",
        ICO="TOKEN B",
        STREET="BOX UNIT A",
        CITY="CITY",
        STATE="MT",
        ZIP="00000-0001",
        SUBSECTION="07",
        NTEE_CD="",
    )
    ref = reference([row], set())
    assert match([(normalize("TOKEN A"), None)], ref) == "match (exact name)"
    assert match([(normalize("TOKEN B"), None)], ref) == "owner_fields_missing"
    full = address("BOX #A", "CITY", "MT", "00000")
    assert (
        match([(normalize("TOKEN B"), full)], ref)
        == "match (full mailing tuple and care-of)"
    )
    assert match([("other", full)], ref) == "match (full mailing tuple)"
    for i in range(4):
        bad = tuple("Z" if j == i else v for j, v in enumerate(full))
        assert match([(normalize("TOKEN A EXTRA"), bad)], ref).startswith("no_match")
    assert match([("token", address("BOX", "CITY", "MT", "00000"))], ref).startswith(
        "no_match"
    )
    assert reference([dict(row, SUBSECTION="03", NTEE_CD="N68")], set())[2] == 1
    assert reference([dict(row, SUBSECTION="03")], {"token a"})[2] == 1


def test_footprint():
    assert BUFFER_M == 25
    a = sh.box(0, 0, 10, 10)
    for offset in [-1, 0, 5, 5.001, 5000, 50000]:
        m = classify(a, [sh.box(10 + offset, 0, 20 + offset, 10)])
        assert m["inside"] == (offset < 0) and m["within_5m"] == (offset <= 5)
        row = dict(irs_eo="no_match (1 orgs compared)", openskimap=m)
        assert verdict(row, "no_match", "verified_clear")["outcome"] == (
            REJECT if offset < 0 else "unresolved"
        )
        assert (
            verdict(dict(row, irs_eo="match (exact name)"), "no_match", "field_null")[
                "outcome"
            ]
            == REJECT
        )


def test_membership():
    lots = data["lots"]
    assert set(lots) == set(review["lots"]) == set(sum(IDS.values(), []))
    assert len(lots) == 41
    assert list(review["layouts"])[-1] == "control"
    for k in af.PICKS:
        assert (
            lots[k]["openskimap"]["inside"] and review["lots"][k]["outcome"] == REJECT
        )
    assert review["layouts"][TRIO]["ids"] == [
        "40111705101010000",
        "40111707101010000",
        "40111708101010000",
    ]
    for k in review["layouts"][TRIO]["ids"]:
        assert lots[k]["irs_eo"] == "no_match (218 orgs compared)"
        assert (
            review["lots"][k]["outcome"] == "unresolved"
            and review["lots"][k]["remaining"]
        )
    assert set(read(CARDS)) == set(TABS)
    assert set(data["extracts"]) == {"MT", "OR", "NV", "ID"}
    for v in [*data["extracts"].values(), *data["maps"].values()]:
        assert v["bytes"] > 0 and re.fullmatch("[a-f0-9]{64}", v["sha256"])
    assert data["buffer_m"] == BUFFER_M


def test_carry_and_holds():
    r = review["carry"]
    assert r["handoff"] == pinned(HAND, "snowrecon_us_rank_mt59/handoff")
    assert not r["handoff"]["candidate"] and not r["handoff"]["promote"]
    assert r["rule7"] == "checked" and r["status"] == "boundary_review"
    assert (
        r["travel"]
        == read(D.parent / "snowrecon_us_mt_o19_alt/evidence.json")["travel"]
        and len(r["travel"]) == 7
    )
    assert r["unverified_winter_m"] == 16241.50146694703 and r["rule10"] == "unresolved"
    pin = "1845eccd4aad59e9c23256e135ae78d7f5f0063e"
    weber = json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                pin
                + ":docs/snowrecon_us/weber-capacity/UT-WEBER-230120211--231280034.json",
            ]
        )
    )
    assert (
        weber["rank"] == 57
        and weber["layouts"]
        and all(v["rule10"] == REJECT for v in weber["layouts"].values())
    )
    subprocess.run(
        ["node", str(D.parent / "snowrecon_us_mt_o19_alt/sort.cjs")], check=True
    )


def test_privacy():
    for r in data["lots"].values():
        assert set(r) == {"irs_eo", "state", "openskimap"}
        assert set(r["openskimap"]) == {"inside", "within_5m", "nearest_m"}
        assert re.fullmatch(
            r"no_match \(\d+ orgs compared\)|owner_fields_missing|match \((exact name|full mailing tuple(?: and care-of)?)\)",
            r["irs_eo"],
        )
    for p in [*D.glob("*.json"), *D.glob("*.md"), CARDS]:
        assert not re.search(
            r'(?i)owner_?(name|address|zip)|"NAME"|"ICO"|"STREET"|"M_ADDRESS"|[\w.-]+@[\w.-]+|/Users/|\b\d{5}-\d{4}\b',
            p.read_text(),
        )
    assert not any(p.suffix in {".geojson", ".csv"} for p in D.iterdir())
    assert "unsent" in (D / "edmund.md").read_text()
