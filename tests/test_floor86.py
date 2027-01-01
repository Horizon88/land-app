import hashlib
import os
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_floor86 as f
    from check_snowrecon_story import safe


def get(name):
    return f.read(f.D / (name + ".json"))


def test_comparison_does_not_write_back():
    data = f.audit()
    flags = f.select(data)
    assert sum(bool(v.get("replay_status")) for v in data.values()) == 1595
    rows = get("compare")
    assert set(flags) == set(rows) and len(rows) == 123
    assert {v["state"] for v in rows.values()} == {"WA"}
    assert not any(f.excluded(v) for v in flags.values())
    archive = f.ROOT / "data/snowrecon_us_block_meagher/retries.json"
    initial = archive.read_bytes()
    history = {(v["lots"], v["floor_m"]): v["result"] for v in f.read(archive)}
    with patch.object(f, "save", side_effect=AssertionError):
        for k, r in rows.items():
            x = history[k, r["old"]["floor_m"]]
            original = deepcopy(x)
            result = f.compare(x, r["old"], r["own"])
            assert x == original and all(
                r[key] == value for key, value in result.items()
            )
            assert all(r["own"][i] == v for i, v in flags[k]["fit"].items())
            for fit in (r["own"], r["old"]):
                assert len(fit["stations"]) == fit["n"]
            assert len(r["travel"]) == 7
    assert archive.read_bytes() == initial
    assert Counter(x["classification"] for x in rows.values()) == {
        "unchanged": 119,
        "pass_to_fail": 4,
    }
    assert sum(x["after"] == "steep terrain review" for x in rows.values()) == 20
    assert all(
        not x["published"]
        for x in rows.values()
        if x["classification"] == "pass_to_fail"
    )
    pair = rows["0221109001+0321109001"]
    assert pair["published"] and pair["vertical_m"] == 428.85024296409824
    assert not get("summary")["attention"] and not get("summary")["queue"]


def test_only_own_fit_decides():
    k, v = next(
        (k, r)
        for k, r in get("compare").items()
        if r["classification"] == "pass_to_fail"
    )
    x = next(
        h["result"]
        for h in f.read(f.ROOT / v["source"])
        if h["lots"] == k and h["floor_m"] == v["old"]["floor_m"]
    )
    assert f.compare(x, v["old"], v["old"])["after"] == "steep terrain review"
    assert f.compare(x, v["old"], v["own"])["after"] == "fail"
    for n, status in [(5, "floor_near_miss"), (4, "no_R0_floor")]:
        assert (
            f.compare(x, v["old"], dict(v["own"], n=n))["classification"]
            == "to_" + status
        )


def test_edge_only_and_tax_match_never_ownership():
    ledger = {k: {"county": "33", "neighbours": []} for k in "abc"}
    for i, j, length in [("a", "b", 0), ("a", "c", 1), ("c", "b", 2)]:
        ledger[i]["neighbours"].append({"lot": j, "county": "33", "edge_m": length})
    assert not f.connected(["a", "b"], ledger)
    assert f.connected(["a", "b", "c"], ledger)
    gaps = get("gaps")
    assert all(gaps[k]["ownership"] == "ownership_unverified" for k in get("compare"))
    assert not get("idaho")["RP57N03W011502A+RP57N03W017200A+RP57N03W020301A"][
        "same_record"
    ]
    assert len(get("adjacency")) == 144
    assert all(
        v["edge"] == (v["edge_m"] > 0)
        for root in get("adjacency").values()
        for v in root["neighbours"]
    )
    assert all(
        v["missing"] > 0 and v["status"] == "pending_lidar"
        for v in get("summary")["native"].values()
    )


def test_holds_and_calibration():
    g = get("gaps")
    assert len(g) == 757
    for v in g.values():
        if v["deferred"]:
            assert not v["evidence"]
    for rank in (2, 157, 384, 459):
        assert any(
            g[k]["deferred"]
            for k, v in f.audit().items()
            if k in g and rank in v["ranks"]
        )
    for lot in ["204905-6400", "RP38N14E270010A"]:
        assert f.excluded({"lots": [lot], "ranks": []})
    s = get("summary")
    assert [r["label"] for r in s["controls"]] == [
        "Idaho County",
        "Cache",
        "Weber 57",
        "Powder Mountain",
        "Madison",
        "Yellowstone Club",
    ]
    assert s["controls"][0]["land"] == "operating land review"
    assert all(v["land"] == f.gate.EXCLUDED for v in s["controls"][1:])
    assert (
        hashlib.sha256(Path(f.gate.__file__).read_bytes()).hexdigest()
        == s["sha256"]
        == f.c.SHA
    )
    d = get("calibration")
    assert d["ranking"] == f.read(f.D.parent / "id83/calibration.json")["ranking"]
    assert d["corridor"]["fit"]["floor_m"] == 2236.420707153126
    assert d["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert d["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741


def test_scope():
    s = get("summary")
    assert 0 < s["bytes"] < 2**31 and min(s["free_bytes"]) >= 5 * 2**30
    for p in f.D.glob("*.json"):
        safe(f.read(p))
