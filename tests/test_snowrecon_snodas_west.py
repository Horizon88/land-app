"""Offline replay of western comparisons, without downloading any grids."""

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_negative_controls as neg
    import snowrecon_snodas_truth_west as west

sn = west.sn


def test_lane_a_shared_module():
    # Lane A 96e8dc853c60b6249c6133d4594601b7f252c1cc
    assert (
        hashlib.sha256(Path(sn.__file__).read_bytes()).hexdigest()
        == "e9128e91aa108ab71953d94eb8ae328aa638da05457439719de2e74c42dd622e"
    )


def test_negative_sources_and_series():
    data = json.loads(neg.OUT.read_bytes())
    assert data["diagnostic"] and data["D_star"] == west.us.D_STAR
    assert [
        (r["region"], r["query"]) for r in data["osm"]["checks"] if not r["ways"]
    ] == list(neg.queries())
    assert {s["state"] for s in data["controls"]} == {
        "MT",
        "ID",
        "WY",
        "OR",
        "WA",
        "NV",
    }
    assert tuple(s["station_id"] for s in data["controls"]) == neg.STATIONS
    for s in data["controls"]:
        key = s["station_id"]
        line = s["station_record"]
        assert re.fullmatch("USC[0-9]{8}", key) and line[:11] == key
        assert s["diagnostic"] and s["source"] == neg.SERIES.format(key) and s["reason"]
        assert (
            float(line[12:20]),
            float(line[21:30]),
            float(line[31:37]),
            line[38:40],
        ) == (s["lat"], s["lon"], s["elev_m"], s["state"])
        assert len({a["end"] for a in s["seasons"]}) == len(s["seasons"]) == 10
        for a in s["seasons"]:
            y = a["end"]
            assert 2014 <= y <= west.us.sl.END
            assert a["observed"] == (date(y, 7, 1) - date(y - 1, 7, 1)).days
            assert 0 <= a["snow_days"] <= a["observed"]
            assert (a["max_mm"] >= sn.MM) == (a["snow_days"] > 0)
        assert (
            mean(a["snow_days"] for a in s["seasons"])
            == s["snow_days"]
            < data["D_star"] / 4
        )


def test_no_deck_mutations(tmp_path, monkeypatch):
    data = json.loads(west.OUT.read_bytes())
    baseline = {
        p: p.read_bytes()
        for p in (west.ROOT / path for path in data["_inputs"])
        if "docs" in p.parts
    }
    # Replay the actual publisher with its destination redirected to a scratch data directory.
    output = tmp_path / "data" / west.OUT.name
    output.parent.mkdir()
    monkeypatch.setattr(west, "ROOT", tmp_path)
    monkeypatch.setattr(west, "OUT", output)
    west.publish({k: v for k, v in data.items() if k != "_inputs"})
    assert json.loads(output.read_bytes()) == data
    assert not (tmp_path / "docs").exists()
    assert all(p.read_bytes() == content for p, content in baseline.items())


def test_diagnostic_only():
    for path in (neg.OUT, west.OUT):
        raw = path.read_text()
        assert json.loads(raw)["diagnostic"] is True
        assert not re.search(
            r'"(tier|passed|gates|score|shadow_tier)"\s*:|situs|sub_address|data_link|owner|mailing|deed|lastsell',
            raw,
            re.IGNORECASE,
        )


def test_coverage_and_replay():
    data = json.loads(west.OUT.read_bytes())
    assert data["years"] == list(sn.YEARS) and data["depth_mm"] == 500
    assert data["shadow_summary"] == {
        "OR": {"configurations": 1, "distinct_sites": 1},
        "WA": {"configurations": 17, "distinct_sites": 11},
    }
    rows = data["rows"]
    target = list(west.targets())
    assert len(rows) == len(target) == 132
    assert Counter(r["state"] for r in rows if r["group"] == "calibration") == {
        "OR": 48,
        "WA": 25,
        "NV": 16,
        "outside": 11,
    }
    assert Counter(r["state"] for r in rows if r["group"] == "shadow") == {
        "OR": 1,
        "WA": 17,
    }
    total_days = sum(len(list(sn.days(y))) for y in sn.YEARS)
    for r, (key, source, group) in zip(rows, target):
        assert r["diagnostic"] and r["group"] == group
        assert (r["id"], r["lat"], r["lon"]) == (key, source["lat"], source["lon"])
        if group in ("NV", "OR"):
            assert r["verdict"] == west.verdict(r)
        if group == "shadow":
            assert r["fits"]["R2"]["floor_m"] == source["rungs"][1]["fit"]["floor_m"]
        else:
            assert r["fits"]["R0"]["floor_m"] == source["floor_m"]
        for rung, fit in r["fits"].items():
            stations = [
                {"id": st, "elev_m": z, "snow_days": d}
                for st, z, d in r["station_sample"]
                if rung == "R2" or st not in r["coop"]
            ]
            rebuilt = west.us.fitted(stations)
            assert fit == {k: rebuilt[k] for k in fit}
        i, j = sn.pixels(r["lat"], r["lon"])
        assert len(i) == r["pixels"]
        samples = r["samples"]
        assert len({s[0] for s in samples}) == len(samples) == r["n"] > 0
        assert {s[0] for s in samples} <= set(i * sn.WIDTH + j)
        assert all(0 <= s[2] <= total_days for s in samples)
        m = sn.fit(
            np.asarray([s[1] for s in samples]),
            np.asarray([s[2] for s in samples], float) / len(sn.YEARS),
        )
        for k, value in m.items():
            if isinstance(value, float):
                assert r[k] == pytest.approx(value)
            else:
                assert r[k] == value
        pairs = r["elevation_ranges_m"]
        assert len(pairs) == r["private_parcels"] and all(a <= b for a, b in pairs)
        for rung, total in r["above_150_m"].items():
            floor = (
                r["snodas_floor_m"] if rung == "SNODAS" else r["fits"][rung]["floor_m"]
            )
            assert total == (
                None
                if floor is None
                else sum(b - max(floor, a) >= 150 for a, b in pairs)
            )
    for state, metrics in data["calibration"].items():
        relevant = [
            r
            for r in rows
            if r["group"] == "calibration"
            and r["state"] != "outside"
            and state in ("all", r["state"])
        ]
        assert metrics["all_fits"] == west.calibration(relevant)
        assert metrics["within_sample"] == west.calibration(relevant, True)


def test_counts_are_not_discretion_or_assembly_counts():
    assert west.counts([(100, 249.99), (150, 250), (99, 250)], 100) == 1
    assert west.counts([], None) is None
    assert west.counts([], 0) == 0
