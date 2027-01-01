import os
import sys
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_eor100 as b
    from check_snowrecon_story import safe


def data(name):
    return b.read(b.D / (name + ".json"))


def test_sources_controls_privacy():
    s = data("summary")
    assert (
        set(s["counties"])
        == set(b.COUNTIES)
        == {"41063", "41023", "41001", "41061", "41059"}
    )
    assert all(
        v["union_sha256"] == b.COUNTIES[k]["private"]["sha256"]
        for k, v in s["counties"].items()
    )
    assert (
        s["gate_sha256"]
        == sha256(Path(b.gate.__file__).read_bytes()).hexdigest()
        == "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"
    )
    assert (
        s["module"]
        == sha256(Path(b.private.__file__).read_bytes()).hexdigest()
        == b.PIN
    )
    assert s["calibration"] == b.read(b.fs.ROOT / "data/s2p90/control.json")
    assert s["calibration"]["modes"]["S2"] == s["calibration"]["modes"]["S2-P"]
    assert 0 < s["meter"] <= 2**30 and min(s["free_bytes"]) >= 6 * 2**30
    assert [x["stage"] for x in s["cleanup"] if x["removed_bytes"] > 0] == [1, 2]
    for file in b.D.glob("*.json"):
        safe(b.read(file))


def test_corners():
    s = data("summary")
    contacts = data("contacts")
    corners = data("corners")
    assert len(corners) == s["corner_features"] == 1306
    assert len({(x["county"], x["lot"]) for x in corners}) == s["distinct_keys"] == 1272
    assert sum(x["fit"]["n"] < 5 for x in corners) == 203
    assert sum(x["records"] for x in s["counties"].values()) == 94794
    for code, v in s["counties"].items():
        assert v["raw_within_5m"] == sum(v["counts"].values())
        assert sum(v["stations"].values()) == sum(x["county"] == code for x in corners)
    for x in corners:
        row = contacts[x["adjacency_index"]]
        assert (row["county"], row["lot"]) == (x["county"], x["lot"])
        assert 0 <= x["high_gap_m"] <= 5 and x["cut_m2"] >= 0 and len(x["travel"]) == 7
        assert "candidate" not in x and "tier" not in x
        if x["county"] != "41023" or row["multiplicity"] != 1:
            assert not x["record"].get("block")
        if x["status"] == "provisional floor only":
            assert b.gate.floor_status(x["fit"]) == "qualified"
    assert [v["land"] == b.EXCLUDED for v in corners] == [False] * (
        len(corners) - 7
    ) + [True] * 7
    assert corners[-1]["lot"] == "204905-6400" and "#638" in corners[-1]["previous"]
    assert data("operating")["areas"]["Spout Springs"]["status"] == "abandoned"
    assert not b.linked({"mail": True}, {"mail": True})
    assert not b.linked({"block": 1}, {"block": 2})


def test_top_twenty():
    from collections import defaultdict

    rows = data("contacts")
    graph = defaultdict(set)
    for x in rows:
        for e in x["links"]:
            if e["same_record"] and e["shared_m"] > 0:
                assert x["county"] == e["county"] == "41023"
                graph[x["lot"]].add(e["lot"])
                graph[e["lot"]].add(x["lot"])
    ranks = data("ranking")
    assert len(ranks) == 86 and ranks == sorted(ranks, key=lambda x: -x["rank_value"])
    for x in ranks:
        assert x["rank_value"] == x["area_m2"] * (x["max_m"] - x["fit"]["floor_m"])
        assert (
            x["fit"]["n"] >= 5 and 1 <= len(x["ids"]) <= 3 and x["corner"] in x["ids"]
        )
        assert tuple(x["ids"]) in b.options(x["corner"], graph)
    layouts = data("layouts")
    expected = {ids for r in ranks[:20] for ids in b.options(r["corner"], graph)}
    assert len(layouts) == 24 and expected == {tuple(x["lots"]) for x in layouts}
    lots = data("lots")
    for x in layouts:
        members = [lots[i] for i in x["lots"]]
        assert len({v["block"] for v in members}) == 1 and all(
            v["block"] for v in members
        )
        assert 1 <= len(members) <= 5 and len(x["travel"]) == 7
        assert x["land"] == "unresolved" and "tier" not in x and "candidate" not in x
        largest = max(
            max(y["width_m"], y["depth_m"])
            for v in members
            for y in v["layers"].values()
        )
        assert (largest > 5) == (x["status"] == "boundary review")
        t = x["terrain"]
        assert not t["missing"] and not t["upper"] and len(t["source_sha256"]) == 64
        assert t["best_m"] is None or t["best_m"] < t["threshold_m"]
    best = max(layouts, key=lambda x: x["terrain"]["best_m"] or 0)
    assert best["terrain"]["best_m"] == 148.4800157373479
    assert best["edge_max_m"] == 91.30580993241264 and data("summary")["native"] == 0


def test_closure_and_citations():
    c = data("closure")
    assert c["Harney"] == "no_R0_floor"
    assert len(c["king"]) == 293 and all(
        x["status"] == "adjacency_pending" for x in c["king"].values()
    )
    assert c["Lewis"] == c["Pierce"] == "pending_lidar_final"
    five = b.read(b.D.parent / "coverage88/five.json")
    assert len(five) == 16 and all(
        x["fit"]["n"] == 5 and not x["candidate"] for x in five
    )
    assert [x["id"] for x in five] == data("summary")["five_station"]
