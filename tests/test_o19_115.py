"""Guard the native control, the route floor and the difference between reach and permission."""

import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from snowrecon_publish_block115 import D, P, read, select, reach, status
    from snowrecon_ravalli113 import connected
    from check_snowrecon_story import safe


def get(k):
    return read(D / f"{k}.json")


def test_control_before_additions():
    assert (
        read(P.parent / "ravalli/stop-105.json")["best"]["road_m"] == 359.27110475571095
    )
    assert get("route-2")["paths"] == read(P / "route-1.json")["paths"]
    rows = select()
    assert rows == get("results") and len(rows) == 12
    pair, best = rows[:2]
    assert pair["lots"] == ["14", "15"]
    assert (
        pair["days"] == 6.011474827264323 and pair["vertical_m"] == 197.19800184183623
    )
    assert get("high-1")["days"] == read(P / "summits.json")["1"]["days"]
    assert best["days"] == max(r["days"] for r in rows) == 11.299598532890144
    assert best["lots"] == ["10", "11", "14", "15", "N7"]
    assert len(get("basin/native")[0]["tests"]) == 4
    assert (
        get("basin/native")[0]["info"]["sha256"]
        == "1de6a70118c4f61082627612d9779909206aee32dedfdd8ddd86eab55232f168"
    )
    for row in rows:
        assert row["label"] == "terrain gates met (steep review)"
        assert row["return_m"] == 172.4990234375 and row["road_m"] == 179.29998685675005
        assert row["margin_m"] == 90.30957410746123 and row["exposure_m2"] == 184
        assert len(row["travel"]) == 7
    frozen = read(
        Path(__file__).resolve().parents[1] / "data/snowrecon_us_mt163/layouts.json"
    )
    control = next(x for x in frozen["replayed"] if x["rank"] == 122)
    assert (
        control["return_m"] == 162.933349609375
        and control["road_from_stop_m"] == 298.75053301348777
    )


def test_sets_and_floor():
    sets = get("candidates")
    assert len(sets) == 75 and sum("replay" in v for v in sets) == 12
    rest = [v for v in sets if not v["prior"] and "replay" not in v]
    assert len(rest) == 58 and max(v["screen_days"] for v in rest) == 8.202177766256947
    edges = get("edges")
    assert not connected(["11", "15"], {"11": {"15": 0}})
    assert len(edges) == 10
    for v in sets:
        assert "15" in v["lots"] and len(v["lots"]) <= 5 and connected(v["lots"], edges)
        assert v["fit"]["n"] == 8 and v["fit"]["floor_m"] == 1907.3879356581638
        assert all(get("ring")[k]["block"] == "O19-A" for k in v["lots"])
    for margin in (
        read(P / "floor.json")["margin_m"],
        1934.6490478515625 - 2120.5685980673557,
        2226.083251953125 - 2260.161513643619,
    ):
        assert status(True, margin, "discretion") == "start_below_floor"
    assert status(False, 1, "discretion") == "ownership_unverified"


def test_walk():
    walk = get("walk")
    all_parts = [x for v in walk for x in v["parts"]]
    assert len(all_parts) == 100 and not reach(all_parts)
    assert reach(walk[0]["parts"]) and not reach([])
    assert not reach([dict(status="same_block", parcels=[dict(block="different")])])
    assert sum(x["length_m"] for x in walk[0]["parts"][1:]) == pytest.approx(
        177.47948354008807
    )
    for seg in walk:
        at = 0
        for x in seg["parts"]:
            assert x["start_m"] == at and x["right"] == "no_record_found"
            at = x["end_m"]
        assert at == seg["length_m"]
    assert get("hazard")["status"] == "unresolved"
    assert all(not any(x.values()) for x in get("control")["lots"].values())
    assert get("permit") and all(x["distance_m"] is None for x in get("permit"))


def test_scope():
    safe((D / "README.md").read_text())
    disk = get("disk")
    assert disk["removed"] and disk["metered"] < disk["limit"] == 2**29
    assert all(
        x["free_bytes"] >= 6 * 2**30 and "?" not in x["url"]
        for v in get("requests").values()
        for x in v["requests"]
    )
