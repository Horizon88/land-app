import inspect, math
from report112 import *
from rules111 import reach, classify
from check_snowrecon_story import safe
import snowrecon_search_gate2_m1b as m


def test_layouts():
    cards, ledger = report()
    assert cards == load("cards") and ledger == (D / "ledger.md").read_text()
    for c, prior, count in zip(cards, load("../ut111/cards"), [20, 24]):
        assert c["after"] == prior["after"] and len(c["travel"]) == 7
        assert len(c["comparisons"]) == count
        assert all(
            r["result"] == HOLD and r["a"] and r["b"] and r["c"]
            for r in c["comparisons"]
        )
        assert c["status"] == HOLD and min(c["distance"].values()) > 0
    assert (
        outcome([], True)
        == outcome([dict(outcome="match")])
        == "not a lead: resort or club land"
    )
    assert all(r["rights"] == r["winter"] == "unknown" for r in cards[0]["segments"])
    assert len(load("sale")) == 4 and all(
        r["checked_on"] == "2027-01-01" for r in load("sale")
    )
    assert load("whisper")["sgid_overlap_m2"] > 0 and not load("whisper")["same_id"]


def test_additions():
    table = load("contacts")
    assert len(table) == 13
    rows = load("cards")[0]["extensions"]
    assert {v["lot"] for v in rows} == {i for i, r in table.items() if connected(r)}
    assert len(rows) == 5 and best(150, 149) == 150
    assert max(r["days"] for r in rows) == 7.8635120197044115
    for r in rows:
        v = load(r["lot"])
        assert v["grid"]["missing"] == 0 and v["clear"]["cat"] and v["clear"]["return"]
        assert r["measured_m"] == r["retained_m"] == 269.721435546875
        assert r["road_m"] == 627.4230621216215 and r["nearest_m"] == 244.09565551340071
    assert not connected(dict(table[rows[0]["lot"]], shared_m={"x": 0.0}))
    assert easement(12, 3) == dict(area_m2=12, route_m=3, flag=True, terms="unknown")


def test_gap():
    g = load("gap")
    assert len(g["alternates"]) == 5
    assert all("hits" in layer for layer in g["alternates"].values())
    for layer in g["alternates"].values():
        for row in layer["hits"]:
            if row["lot"] == "unidentified":
                assert (
                    row["status"] == "unknown"
                    and not row["entity_available"]
                    and not row["mail_available"]
                )
    assert g["shared_m"] == {"CD-728": 0, "CD-729": 0} and not reach(g["chain"])
    assert math.isclose(
        sum(
            v["length_m"]
            for v in g["chain"]
            if v["lot"] == "unmapped" and v["status"] == "unknown"
        ),
        89.14694877777191,
    )
    assert classify((1, 2), (3, 2)) != "same_block"
    assert not reach([dict(lot="x", status="same_block", block="B2")])


def test_pins_and_privacy():
    assert load("calibration") == load("../ut109/controls")["False"]
    assert load("calibration")["hashes"] == 70
    assert inspect.signature(m.decision).parameters["m1b"].default is False
    for f in ["cache-16-012-0001-16-012-0004", "summit-cd728-729"]:
        assert (
            "Flag off" in Path("docs/snowrecon_us/report-ready", f + ".md").read_text()
        )
    for p in D.glob("*.json"):
        safe(load(p.stem))
    logs = load("disk")
    assert (
        logs["checks"] == len(logs["before"])
        and min(map(int, logs["before"])) >= 6 * 2**20
    )
    assert logs["acquired_bytes"] < 2**30
