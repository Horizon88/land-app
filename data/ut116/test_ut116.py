from report116 import *
from check_snowrecon_story import safe
from report114 import eligibility
from rules111 import reach
import math, inspect
import snowrecon_search_gate2_m1b as m


def test_controls():
    assert (
        load116("calibration") == prior("calibration")
        and prior("calibration")["hashes"] == 70
    )
    assert inspect.signature(m.decision).parameters["m1b"].default is False
    assert load116("native") == prior("native") and load116("lots") == prior("lots")
    for file, x, y in [
        ("data/ut110/mt.json", 157.9189453125, 784.0867941459047),
        ("docs/snowrecon_us/queue113/README.md", 163.6060791015625, 359.27110475571095),
        (
            "docs/snowrecon_us/report-ready/mt-o19-native.md",
            172.4990234375,
            179.29998685675005,
        ),
        (
            "docs/snowrecon_us/report-ready/mt-43159405-163.md",
            224.04833984375,
            340.79615208920313,
        ),
    ]:
        text = subprocess.check_output(["git", "show", "cc9fa304f:" + file]).decode()
        assert str(x) in text and str(y) in text
    for gap in [-257.42980343981844, -164.99746786214428, -44.985198910878125]:
        assert eligibility(gap, {"return": 1}, "unresolved", True) == "floor failure"
    assert eligibility(1, {"return": 5}, "unresolved", True) == "M1 review only"
    assert eligibility(1, {"return": 1}, "unresolved", False) == "diagnostic only"
    for misses in [
        {"capacity": 1},
        {"road": 1},
        {"return": 5.001},
        {"return": 1, "vertical": 1},
    ]:
        assert eligibility(1, misses, "clear", True) == "outside discretion"


def test_references():
    refs = load116("references")
    assert len(refs) == 41 and sum(r["keyed"] for r in refs) == 33
    assert all(
        r["date"] and r["sources"] and r["outcome"] == "unresolved" for r in refs
    )
    for c, v in load116("counts").items():
        q = prior("runs")[c]
        assert (
            v["distinct"] == q["distinct"]
            and v["initial"]["different"] == q["outcomes"]["different"]
        )
        assert v["initial"]["unknown"] == sum(r["county"] == c for r in refs)
    assert load116("screen")["exclusions"] == ["different"] * 5
    assert verdict(refs + [dict(outcome="match")]) == "not a lead: resort or club land"
    assert compare(("a", "b"), ("a", "")) == "unknown"
    assert compare(("a", "b"), ("a", "b")) == "match"
    assert not connected(["x", "y"], [dict(a="x", b="y", same=True, edge_m=0)])


def test_route():
    v = load116("road")["segments"]
    assert [r.get("current", "unknown") for r in v] == ["same_block"] + [
        "other_owner"
    ] * 3 + ["unknown"]
    assert math.isclose(sum(r["length_m"] for r in v), 405.71623984849856)
    assert all(r["winter"] == r["road_of_record"] == "unknown" for r in v)
    assert not reach(v, triple) and not reach(
        [dict(lot="x", status="same_block", block="B2")]
    )
    assert (
        load116("distances")["footprints"]["return"]["distance_m"] == 2159.8490716530127
    )
    seg = load116("segments")
    assert sum(v["area_m2"] for v in seg) == 14047
    assert all(r["canopy_cells"] == r["area_m2"] for r in seg)
    assert max(r["route_drop_m"] for r in seg) == 174.065673828125
    assert math.isclose(seg[-1]["end_m"], load116("profile")[-1][0])
    assert math.isclose(
        load116("zones")["site_m2"],
        next(r["area_m2"] for r in load116("zones")["zones"] if r["zone"] == "Ogden"),
    )


def test_layouts():
    rows = load116("layouts")
    assert [r["lots"] for r in rows[:1]] == [triple]
    assert {tuple(r["lots"]) for r in rows[1:]} == {
        tuple(r["lots"]) for r in prior("layouts") if "reason" in r
    }
    assert len(rows) == 15 and sum("stops" in v for v in rows) == 12
    assert rows[0]["sha256"] == next(
        v["sha256"] for v in prior("layouts") if v["lots"] == triple
    )
    primary = rows[0]["stops"]["supported"]
    assert (
        primary["return_m"] == 174.94580078125
        and primary["road_m"] == 405.71623984849856
    )
    for v in cards():
        assert v["built"] == v["lots"] and "230070012" in v["high"]
        if "230070039" in v["lots"]:
            assert "230070039" in v["high"]
        if "stop" not in v:
            assert "pending" in v["reason"] and "fit" not in v
            continue
        assert len(v["travel"]) == 7
        assert v["margin_m"] == v["stop"]["start_m"] - v["fit"]["floor_m"]
        if v["margin_m"] < 0:
            assert "rejected" in v["reason"]
        if set(triple) <= set(v["lots"]):
            assert v["stop"]["return_m"] >= primary["return_m"]
            if len(v["lots"]) > 3 and v["steep_m2"] is not None:
                assert v["steep_m2"] > rows[0]["steep_m2"]


def test_publish():
    for file in D.glob("*.json"):
        safe(load116(file.stem))
    for ext, text in build().items():
        assert text == (DOC / (BASE + "." + ext)).read_text()
    d = load116("disk")
    assert (
        d["acquired_bytes"] <= 2**29
        and min(map(int, d["before"])) >= 6 * 2**20
        and len(d["root"]) == d["checks"]
    )


def test_excluded_package(monkeypatch):
    import report116

    def change(k):
        v = load116(k)
        if k == "references":
            v[-1]["outcome"] = "match"
        return v

    monkeypatch.setattr(report116, "load116", change)
    for text in build().values():
        assert (
            "not a lead: resort or club land" in text
            and "terrain gates met" not in text
        )
