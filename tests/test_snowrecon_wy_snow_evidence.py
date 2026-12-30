"""Offline replay of Wyoming snow evidence and the diagnostic boundary."""

import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import check_wy_snow_evidence as checker
    import snowrecon_wy_snow_evidence as wy

DATA = json.loads((ROOT / wy.OUT).read_bytes())
CARDS = json.loads((ROOT / wy.SHARD).read_bytes())["rows"]


def test_sites_no_live_decisions():
    checker.check()
    assert DATA["source"] == "GHCN-Daily"
    assert DATA["target_days"] == wy.w.us.D_STAR
    assert DATA["window"] == list(range(2017, 2027))
    assert len(DATA["stations"]) == 108
    assert DATA["disk_bytes"]["after"] > 4 * 2**30
    src = json.loads(wy.w.OUT.read_bytes())
    assert sum(s["layouts"] for s in DATA["sites"]) == src["terrain_ready"] == 56
    for s, card, example in zip(DATA["sites"], CARDS, src["site_examples"]):
        assert "tier" not in s and "tier" not in card
        assert (
            s["floor"] is card["floor_m"] is s["capacity"] is card["capacity"] is None
        )
        assert all(s[k] == v for k, v in example["example"].items())
        assert s["R0"]["failures"] and s["R2"]["failures"]
        assert card["wy_snow"]["n0"] == s["R0"]["n"]
        assert card["wy_snow"]["n2"] == s["R2"]["n"]
        assert card["wy_snow"]["nearest"] == next(
            x
            for x in s["nearby"]
            if x["network"] in ("COOP", "SNTL") and x["snow_days"] is not None
        )
        assert s["top_m"] - s["base_m"] == s["drop_m"]
        assert s["floor_needed_m"] == s["top_m"] - 150
        assert card["wy_snow"]["floor_needed_m"] == s["floor_needed_m"]
        assert s["controls"] == (
            [664507547, 664509572] if s["cell"] != 139 else "no_control"
        )
    for s in DATA["sites"] + DATA["controls"]:
        for k, v in wy.evidence(s, DATA["stations"]).items():
            assert s[k] == v
        assert all(x["distance_km"] <= 60 for x in s["inventory"])
        assert all(
            x["distance_km"] <= 25
            and s["base_m"] - 300 <= x["elev_m"] <= s["top_m"] + 300
            for x in s["nearby"]
        )


def test_converse_and_controls():
    c = DATA["sites"][0]
    assert c["ids"] == ["32773410000800"]
    assert c["floor_needed_m"] == 2069.969482421875
    assert c["steep_max_run_m"] == 50
    assert c["public_contact_m"] == pytest.approx(523.6266, abs=0.001)
    p = wy.w.swan.project(CARDS[0]["geometry"])
    line = sh.LineString([wy.w.mt.project(*xy) for xy in c["return_polyline"]])
    assert p.buffer(0.001).covers(line)
    assert line.length == pytest.approx(30 * (len(line.coords) - 1))
    assert {a["way_id"] for a in DATA["controls"]} == {664509572, 664507547}
    assert all(a["base_m"] < a["top_m"] and a["sites"] for a in DATA["controls"])


def test_noaa_only(tmp_path, monkeypatch):
    monkeypatch.setattr(wy, "D", tmp_path)
    monkeypatch.setattr(wy.sl, "CACHE", tmp_path)
    monkeypatch.setattr(wy, "guard", lambda *_: None)

    def reject(*args, **kwargs):
        pytest.fail("Unexpected network request")

    monkeypatch.setattr(wy.sl, "snotel_sites", reject)
    monkeypatch.setattr(wy.sl, "fetch", reject)
    monkeypatch.setattr(wy.w.wy.requests.sessions.Session, "request", reject)
    urls = []

    def retrieve(args):
        urls.append(args[-1])
        assert urlsplit(args[-1]).hostname in {
            "noaa-ghcn-pds.s3.amazonaws.com",
            "www.ncei.noaa.gov",
        }
        return b"USS0006G01S202501SNWD" + b"  500   " * 31 + b"\n"

    monkeypatch.setattr(wy.subprocess, "check_output", retrieve)
    for key in ("stations", "ghcnd-inventory.txt"):
        wy.ghcn_path(key)
    sample = wy.station(DATA["stations"]["USS0006G01S"])
    assert (
        len(urls) == 3
        and sample["complete_seasons"] == 0
        and sample["snow_days"] is None
    )
    assert sample["fit_sample"] is None
    assert wy.stats({2026: [49.9, 50, 70]}, [2026])["snow_days"] == 2
