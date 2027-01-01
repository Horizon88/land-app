import os
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_idwa110 as b
    from check_snowrecon_story import safe


def get(name):
    return b.read(b.D / (name + ".json"))


def test_scope_and_exclusions(tmp_path, monkeypatch):
    rows = get("inventory")
    monkeypatch.setattr(b, "W", tmp_path)
    b.inventory()
    replay = b.read(tmp_path / "inventory")
    assert set(rows) == set(replay)
    assert len(rows) == 322
    assert {i for i, x in replay.items() if x["status"] == "selected"} == set(
        get("stops")
    )
    assert Counter(
        x["county"] for x in rows.values() if x["status"] in ("fail", "15-layout limit")
    ) == {"King": 1, "Valley": 35, "Bear Lake": 18, "Idaho": 2, "Bonner": 1}
    assert sum(x["status"] == "15-layout limit" for x in rows.values()) == 42
    assert len(get("sources")["clearwater"]) == 48
    assert len([i for i in rows if i.startswith("669/")]) == 4
    assert [x["status"] == b.scan.gate.EXCLUDED for x in rows.values()] == [
        False
    ] * 319 + [True] * 3
    for x in rows.values():
        assert len(x["travel"]) == 7 and x["status"]
        if x["status"] in ["fail", "15-layout limit"]:
            assert x["reason"] and x["land"] == "unresolved"
            assert x["county"] not in ["Shoshone", "Benewah", "Kootenai"]
            assert "RP38N14E270010A" not in x["ids"]


def test_selection_boundaries():
    gates = {
        "intermediate": {"value": 150, "pass": True},
        "road": {"value": 2500, "pass": False},
        "floor": {"value": 130, "pass": False},
        "vertical": {"value": 170, "pass": True},
    }
    assert b.reasons(gates) == ["return", "supported vertical", "relief"]
    gates["floor"].update(value=171, **{"pass": True})
    gates["vertical"]["value"] = 180
    gates["intermediate"]["value"] = 151
    assert b.reasons(gates) == ["road"]
    gates["road"]["value"] = 2500.01
    assert not b.reasons(gates)
    gates["intermediate"]["value"] = 120
    assert b.reasons(gates) == ["return"]


def test_pinned_controls():
    c = get("controls")
    assert c["pin"] == b.PIN
    assert c["calibration"] == b.read(b.r.g.ROOT / "data/s2p90/control.json")
    assert (
        c["sg"]["drop_m"] == 482.558837890625
        and c["sg"]["floor_m"] == 2236.420707153126
    )
    assert c["mt"]["best"]["drop_m"] == 157.9189453125
    assert c["mt"]["best"]["road_m"] == 784.0867941459047
    assert c["mt"]["within"] == 23


def test_native_stops():
    rows = get("inventory")
    results = get("stops")
    assert len(results) == 15
    assert sum(x["sweep"]["endpoints"] for x in results.values()) == 2724615
    assert (
        max(x["sweep"]["longest"]["drop_m"] for x in results.values()) == 143.8876953125
    )
    for i, x in results.items():
        t, s = x["measurement"], x["sweep"]
        assert x["key"] == i and rows[i]["status"] == x["verdict"] == "fail"
        assert t["required"] > 0 and t["missing"] == 0
        assert not any(x["operating"].values())
        assert set(x["records"]) == set(x["overlaps"]) == set(rows[i]["ids"])
        assert (
            t["fit"]["floor_m"] == s["fit"]["floor_m"]
            and s["fit"]["status"] == "qualified"
        )
        assert s["within"] == s["qualifying"] == 0 and s["best"] is None
        assert s["inside"] == s["longest"]
        assert s["inside"]["road_m"] <= 1000
        assert s["inside"]["drop_m"] == t["return_m"] < 145
        assert s["inside"]["bottom"] == t["routes"]["return"]["line"]["polyline"][-1]
        assert s["arcs"] >= s["endpoints"] > 0
    assert results["636/Central-Cascades/King-3022109001"]["records"]["3022109001"][
        "high_value"
    ]


def test_pixels_and_budget():
    d = get("sources")
    for g in d["grids"].values():
        assert not g["info"]["missing"] and sum(i["valid"] for i in g["identity"]) > 0
        assert all(i["resolution_m"] == 1 and not i["different"] for i in g["identity"])
    assert sum(x["bytes"] for x in d["meters"].values()) < 2**30
    assert min(min(x["disk"]) for x in d["meters"].values()) >= 6 * 2**30
    for f in b.D.glob("*.json"):
        safe(b.read(f))
