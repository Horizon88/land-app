"""Offline checks for #403 inventory matches and unchanged access decisions."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from shapely.geometry import LineString, box

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_road_framework as f


def test_cutoffs_and_class_collision():
    def check(distance, length=100, group="county"):
        return f.measure(
            LineString([(0, 0), (length, 0)]),
            {("MSDI", group): box(0, -1, distance, 1)},
        )["jurisdiction"]

    assert f.RADIUS <= 15
    assert (
        check(84.999) == check(59.999, 60) == check(100, group="unknown") == "unknown"
    )
    assert check(85) == check(60, 60) == "county"
    line = LineString([(0, 0), (100, 0)])
    assert (
        f.measure(
            line,
            {
                ("MSDI", "county"): line.buffer(12),
                ("Gallatin", "private"): line.buffer(12),
            },
        )["reason"]
        == "conflicting classes"
    )
    assert f.classify("MSDI", {"Ownership": "unrecognized"}) == "unknown"
    assert f.classify("LRI", {"LRI_Jurisdiction_Primary": 999999}) == "unknown"


def test_unknown_segment_coverage_and_sources():
    queries = f.c.read(f.OUT / "queries.json")
    seen = set()
    counts = Counter()
    unknown = Counter()
    labels = {"federal", "private", "state", "county", "state maintenance"} | {
        v + " County" for v in f.COUNTY.values()
    }
    # Exact #403 layout set, excluding Sweet Grass.
    assert (
        hashlib.sha256(json.dumps(f.KEYS).encode()).hexdigest()
        == "f2a7b1c98072b72fa1b6ed40f7317709c0b19b1f28de5bee3ab92a60e2336015"
    )
    assert len(f.KEYS) == 106
    for key in f.KEYS:
        d = f.c.read(f.c.filename(key))
        w = d["winter_road_evidence"]
        state = f.c.COUNTIES[w["county_sources"][0]]
        assert "Sweet Grass" not in w["county_sources"]
        segments = w["segments"]
        assert w["status"] == f.a.weakest(segments)
        assert d["legal_access"]["status"] == f.c.verdict(segments)
        assert sum(s["length_m"] for s in segments) == pytest.approx(
            w["total_m"], rel=0.01
        )
        for name, ref in w["framework_queries"].items():
            seen.add(ref)
            src = queries[ref]
            assert (
                src["status"] == "checked" and src["url"] == f.MAPS[name][0] + "/query"
            )
            assert src["query"]["outFields"] == f.MAPS[name][1]
        for s in segments:
            assert ("framework" in s) == (s["winter"] == "unknown")
            if "framework" not in s:
                continue
            unknown[state] += 1
            m = s["framework"]
            assert 0 <= m["match_m"] <= s["length_m"] * 1.01 and 0 <= m["share"] <= 1
            if m["source"]:
                assert m["source"] in w["framework_queries"]
            if m["confidence"] == "high":
                assert m["match_m"] >= 60 and m["share"] >= 0.85
                assert (
                    m["jurisdiction"] in labels
                    and m["winter_check"]
                    and not m["reason"]
                )
                counts[state] += 1
            else:
                assert m["jurisdiction"] == "unknown" and m["reason"]
            assert not re.search(
                "situs|mailing|owner|grantee|holder|@|address|phone",
                json.dumps(m),
                re.IGNORECASE,
            )
    assert seen == queries.keys()
    assert unknown == {"MT": 560, "ID": 142, "UT": 72, "NV": 11}
    assert counts == {"MT": 57, "ID": 23, "UT": 1, "NV": 2}
