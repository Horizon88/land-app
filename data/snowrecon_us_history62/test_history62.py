import os, re, sys, subprocess
from pathlib import Path

D = Path(__file__).parent
os.environ.setdefault("SG_WORK", os.devnull)
sys.path[:0] = [
    str(D),
    "scripts",
    *[
        str(D.parent / ("snowrecon_us_" + suffix))
        for suffix in ("club60", "sweetgrass_rule10", "mt_cadastral")
    ],
]
from decisions62 import compare_history, decision, REJECT, CARD
from scope62 import BASE, SWEET, TRIO, RANKS, BW, SITES, IDS, PICKS, read
from screen60 import address, reference

review = read(D / "review.json")


def test_prior_interests():
    addr = address("BOX UNIT A", "CITY", "MT", "00000")
    other = address("BOX UNIT B", "CITY", "MT", "00000")
    ref = {("token", addr)}
    clubs = reference(
        [
            dict(
                NAME="EXAMPLE",
                ICO="AGENT",
                SUBSECTION="07",
                NTEE_CD="",
                STREET="BOX UNIT C",
                CITY="CITY",
                STATE="MT",
                ZIP="00000",
            )
        ],
        set(),
    )
    current = [("token extra", other)]
    history = [current, [("agent", other)]]
    assert (
        compare_history(history, ref, clubs)
        == "no_match (2 owners, 1 transfers compared)"
    )
    for item, rule in [
        (("token", other), "cadastral, exact name"),
        (("other", addr), "cadastral, mailing address"),
        (("example", other), "IRS EO, exact name"),
    ]:
        assert (
            compare_history(history + [[item]], ref, clubs)
            == f"match ({rule}, transfer index 2)"
        )
    for empty in [[], [current, []], [current, [("unknown entity", None)]]]:
        assert compare_history(empty, ref, clubs) == "not_available"


def test_no_waiver():
    lot = review["lots"][SWEET[0]]
    for distance in (0, 5, 5000, 47379.91383112787, 100000):
        row = dict(
            lot,
            ownership_history="no_match (2 owners, 1 transfers compared)",
            openskimap=dict(inside=False, nearest_m=distance),
        )
        assert decision({"lot": row})["outcome"] == "unresolved"
        assert (
            decision(
                {
                    "lot": dict(
                        row,
                        ownership_history="match (cadastral, exact name, transfer index 1)",
                    )
                }
            )["outcome"]
            == REJECT
        )
        row["openskimap"]["inside"] = True
        assert decision({"lot": row})["outcome"] == REJECT


def test_scope():
    assert SITES[TRIO] == [
        "40111705101010000",
        "40111707101010000",
        "40111708101010000",
    ]
    assert len(SWEET) == 4 and len(IDS) == 10
    assert SITES[BW] == read(D.parent / "snowrecon_us_sweetgrass_rule10/handoff.json")[
        "layout"
    ].split("+")
    assert set(read(CARD)) == set(SITES)
    rows = review["layouts"]
    assert list(rows)[-1] == "control" and rows["control"]["outcome"] == REJECT
    for k in PICKS:
        assert review["lots"][k]["openskimap"]["inside"] and review["lots"][k][
            "cadastral"
        ].startswith("match")
    for site, ids in SITES.items():
        assert rows[site]["outcome"] == "unresolved" and rows[site]["ids"] == ids
        assert str(rows[site]["nearest_m"]) in (D / "edmund.md").read_text()
    assert rows[TRIO]["nearest_m"] == 47379.91383112787
    assert set(review["unresolved_fields"]) == {"7080091", "RP57N03W030001A"}
    assert review["history_endpoint"] is None and review["property_card"].startswith(
        "not_script_reachable"
    )
    assert "positive building value" in str(read(CARD)[RANKS[3]])
    assert "unsent" in (D / "edmund.md").read_text()


def test_schema():
    s = read(D / "survey.json")["lots"]
    assert set(s) == set(IDS)
    old = read(D.parent / "snowrecon_us_club60/checks.json")
    fresh = read(D / "ranked.json")
    for i, l in review["lots"].items():
        assert set(l) == {
            "state",
            "irs_eo",
            "openskimap",
            "cadastral",
            "ownership_history",
        }
        assert l["ownership_history"] == "not_available"
        assert fresh["lots"][i] == old["lots"][i]
        if i in s:
            assert set(s[i]) == {
                "cadastral_cos_subdivision",
                "cos",
                "subdivision",
                "building",
                "land",
            }
            assert (
                s[i]["cadastral_cos_subdivision"] is None
                and not s[i]["cos"]
                and not s[i]["subdivision"]
            )
            assert (
                s[i]["building"] in {"zero", "positive"} and s[i]["land"] == "positive"
            )
    assert fresh["extract"]["selected"] == 218 and fresh["buffer_m"] == 25
    for p in [*D.glob("*.json"), *D.glob("*.md"), CARD]:
        assert not re.search(
            r'(?i)owner_?(name|address|zip|city)|"(street|ico|name|grantor|grantee|book|page_number|deed|transfer_date)"|[\w.-]+@[\w.-]+|/Users/|\b\d{5}-\d{4}\b',
            p.read_text(),
        )
    assert not any(p.suffix in {".csv", ".geojson", ".html"} for p in D.iterdir())
    assert (
        int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
        >= 5 * 2**20
    )
