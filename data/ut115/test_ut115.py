from report115 import *
from chosen115 import choose
from check_snowrecon_story import safe
from rules111 import reach
import subprocess, math


def test_publication():
    cards, table = publish()
    assert cards == get("cards") and table == (D / "ledger.md").read_text()
    assert len(cards) == 12 and len(get("layouts")) == 26
    assert sum("reason" in r for r in get("layouts")) == 14
    assert all(len(r["lots"]) <= 5 for r in get("layouts"))
    assert {r["lots"][2] for r in cards if len(r["lots"]) == 3} == set(adds)
    assert (
        cards[0]["lots"]
        == choose()["lots"]
        == get("gates")["lots"]
        == pair + ["230070039"]
    )
    assert (
        cards[0]["stop"]["return_m"] == 174.94580078125
        and cards[0]["stop"]["road_m"] == 405.71623984849856
    )
    assert cards[1]["reason"] == "discretion review · 2.58 m short"
    assert cards[1]["stop"]["short_m"] == 2.576416015625
    assert (
        get("layouts")[0]["sha256"]
        == next(iter(read("data/ut114/230070012-stops.json").values()))["sha256"]
    )
    for c in cards:
        assert len(c["travel"]) == 7 and c["flags"][pair[0]] == dict(
            built=True, high=True
        )
        assert c["flags"][pair[1]]["built"] and c["rule10"] == "rule10_unresolved"
        assert c["margin_m"] == c["stop"]["start_m"] - c["fit"]["floor_m"]
        if c["margin_m"] < 0:
            assert "inadmissible" in c["reason"]
        assert c["stop"]["return_m"] >= cards[1]["stop"]["return_m"]
    assert get("native")["missing"] == 0 and all(
        v["identical"] for v in get("native")["windows"]
    )
    assert get("gates")["clear"]["return"] and get("gates")["clear"]["cat"]
    assert (
        get("steep")["cells"]
        == get("gates")["exposure"]["avalanche_exposure"]["footprint_cells"]
    )
    assert get("lots")["210170001"]["kept_m2"] == 2545436.9001604365
    assert get("lots")["230070010"]["kept_m2"] == get("lots")["230070010"]["raw_m2"]


def test_hold(monkeypatch):
    import report115

    assert all(get("control")["block"][i] == "match" for i in ids)
    assert get("control")["block"]["230070009"] == "unknown"
    assert get("control")["excluded"] == ["different"] * 5
    assert compare(("a", "b"), ("a", "")) == "unknown"
    assert compare(("a", "b"), ("a", "b")) == "match"
    for k in ("chain", "chosen-chain"):
        v = get(k)
        assert not v["same_block_reach"] and v["legal"] == v["winter"] == "unknown"
        assert math.isclose(
            sum(r["length_m"] for r in v["parts"]), v["road_m"], abs_tol=1e-7
        )
    assert not reach([dict(lot="x", block="B2", status="same_block")])
    assert get("wasatch")["block"] == "ownership_unverified"
    m = get("morgan")
    assert m["below"]["start_m"] < m["fit"]["floor_m"] <= m["supported"]["start_m"]
    assert m["excluded"]["road_m"] > 1000 >= m["supported"]["road_m"]

    def hit(k):
        v = get(k)
        if k == "runs":
            v["Weber"]["outcomes"]["match"] = 1
        return v

    monkeypatch.setattr(report115, "get", hit)
    assert control() == "not a lead: resort or club land"


def test_pins_privacy_disk():
    assert get("calibration") == read("data/ut109/controls.json")["False"]
    assert get("calibration")["hashes"] == 70 and get("mt") == read(
        "data/ut110/mt.json"
    )
    for pin, file, x, y in [
        (
            "ae4d8762e",
            "docs/snowrecon_us/report-ready/mt-o19-native.md",
            172.4990234375,
            179.29998685675005,
        ),
        (
            "92555d2bd",
            "data/snowrecon_us_mtfinish/README.md",
            162.933349609375,
            298.75053301348777,
        ),
        (
            "092eda42a",
            "docs/snowrecon_us/queue113/README.md",
            163.6060791015625,
            359.27110475571095,
        ),
    ]:
        text = subprocess.check_output(["git", "show", pin + ":" + file]).decode()
        assert str(x) in text and str(y) in text
    for f in D.glob("*.json"):
        safe(get(f.stem))
    disk = get("disk")
    assert (
        disk["acquired_bytes"] <= 2**29
        and min(map(int, disk["before"])) >= 6 * 2**20
        and disk["checks"] == len(disk["root"])
    )
