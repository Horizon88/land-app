from population110 import *
from publish110 import table
from check_snowrecon_story import safe
import subprocess, re


def test_population():
    rows = inventory()
    assert rows == read("ut110/population.json")
    assert len(rows) == 1358 and sum(bool(v["bands"]) for v in rows.values()) == 1183
    assert rows[TRIPLE]["audit"]["reachable"] == 0
    assert all(k.startswith("UT|") for k in rows)
    assert [v["status"].startswith("not a lead") for v in rows.values()] == [
        False
    ] * 1350 + [True] * 8
    assert bands(150, 171, 171, 2500, ["road"]) == ["return", "road"]
    assert not bands(151, 171, 171, 2500, ["road", "capacity"])
    assert bands(120, 130, 170, 0, []) == ["return", "vertical", "relief"]


def test_stops():
    rows = inventory()
    r = read("ut110/stops.json")
    cards = table(rows, r)
    assert cards == read("ut110/cards.json") and len(cards) == 24 and len(r) == 15
    for k, v in cards.items():
        assert rows[k]["basis"] in ["checked", "same_owner", "2024 ranch"]
        assert len(rows[k]["travel"]) == 7
        if k in r:
            assert rows[k]["floor_m"] == r[k]["floor_m"]
            assert r[k]["longest_m"] >= v["prior_m"]
            assert all(0 < q["short_m"] <= 5 for q in r[k]["near"])
    assert r[SUMMIT]["supported"]["outside_m"] == 536.7602631481683
    assert r[CACHE]["supported"]["outside_m"] == 0
    assert r[CACHE]["supported"]["road_m"] == 627.4230621216215
    assert {k: v["reach"] for k, v in cards.items() if v["reach"]} == {
        SUMMIT: 106,
        CACHE: 4345,
    }
    assert all(
        v["high"] and v["building"] == "conflicting"
        for v in cards[CACHE]["flags"].values()
    )


def test_packages_and_privacy():
    for p in D.glob("*.json"):
        safe(json.loads(p.read_bytes()))
    for name, n in [("summit-cd728-729", 24), ("cache-16-012-0001-16-012-0004", 20)]:
        p = Path("docs/snowrecon_us/report-ready", name + ".md")
        s = p.read_text().lower()
        assert "lead" not in s and "unknown" in s and "unresolved" in s
        assert str(n) + " incomplete" in s and "flag off" in s
        assert all(
            (p.parent / u).exists() for u in re.findall(r"\]\(([^)]+)\)", p.read_text())
        )
    m = read("ut110/disk.json")
    assert m["acquired_bytes"] < 2**30 and min(map(int, m["before"])) >= 6 * 2**20


def test_pins():
    for rev, file in [
        ("0105f964", "search_gate2"),
        ("a8a61903", "search_gate2_private"),
        ("13be8122", "search_gate2_m1b"),
        ("10f52814", "sweep109"),
        ("10f52814", "reach109"),
    ]:
        path = "scripts/snowrecon_" + file + ".py"
        assert Path(path).read_bytes() == subprocess.check_output(
            ["git", "show", rev + ":" + path]
        )
    assert read("ut110/calibration.json") == read("ut109/controls.json")["False"]
    assert read("ut110/sg.json")["longest_m"] == 482.558837890625
    mt = read("ut110/mt.json")
    assert (
        mt["best"]["drop_m"],
        mt["best"]["road_m"],
        mt["within"],
        mt["qualifying"],
    ) == (157.9189453125, 784.0867941459047, 23, 1137)
