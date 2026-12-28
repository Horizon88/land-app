"""Run 83 is a negative calibration. No parcel may acquire a new basis."""

import csv
import io
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest
from shapely import box

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_minyurin as m
    import snowrecon_inputs as inputs


def test_presence():
    assert m.presence(False, 500, 5, 5)
    assert not m.presence(False, 499, 5, 5)
    assert not m.presence(False, 1000, 5.01, 5.01)
    assert not m.presence(True, 500, 5, 5)
    assert m.presence(True, 500, 6, 6)


def test_unsimplified_gap():
    plan = box(0, 0, 1000, 1000)
    inventory = box(0, 0, 900, 1000)
    gap = m.uncovered(plan, inventory)
    assert gap.equals(box(915, 0, 1000, 1000))
    assert not m.presence(False, plan.area / 10000, gap.area / 10000, gap.area / 10000)
    assert gap.intersection(box(900, 0, 915, 10)).area == 0
    assert gap.intersection(box(900, 0, 920, 10)).area == 50


def test_codes():
    for code in range(10, 29):
        for column in "IJKLMN":
            assert m.designated({column: str(code)}) == (11 <= code <= 27)
    assert not m.designated({"H": "11", "O": "27"})


def test_controls_and_stop():
    report = inputs.cached_payload(m.MINYURIN)
    rows = report["rows"]
    assert report["summary"] == m.results(rows)
    assert len({r["town"] for r in rows}) == len(rows) == 54
    assert sum(not r["test_a"] and not r["listed"] for r in rows) == 9
    assert sum(r["test_b"] is True for r in rows) == 8
    assert report["sources"] == {k: v[1] for k, v in m.MINYURIN_SOURCES.items()}
    for row in rows:
        assert row["test_a"] == m.presence(row["listed"], row["plan_ha"], row["h_ha"], row["largest_ha"])
        assert 0 <= row["both_ha"] <= min(row["a13_10_ha"], row["code_ha"])
        assert row["listed"] == ((m.ZONES[row["zone"]][0], row["town"]) in m.LISTED)
        if row["town"] in m.TARGETS:
            assert 0.8 <= row["h_ha"] / row["official_ha"] <= 1.2
    with pytest.raises(ValueError):
        m.results([r for r in rows if r["town"] != "蘭越町"])
    assert not report["summary"]["test_a"]
    assert len(report["photos"]) == 6
    assert all((m.OUT / (town + ".jpg")).is_file() for town in report["photos"])


def test_no_preview_or_default_mutation():
    paths = [
        m.ROOT / p
        for p in (
            inputs.BATCH,
            inputs.POLICY_REPORT,
            inputs.POLICY,
            "data/snowrecon_handoff_preview.csv",
            "data/snowrecon_handoff_batch.csv",
        )
    ]
    before = [p.read_bytes() for p in paths]
    result = subprocess.run(
        [
            sys.executable,
            "scripts/snowrecon_batch.py",
            "--region",
            "hokkaido",
            "--mode",
            "bst",
            "--doyu-mode",
            "outside",
            "--preview",
            "minyurin-2014",
            "--towns",
            ",".join(sorted(m.TARGETS)),
        ],
        cwd=m.ROOT,
        capture_output=True,
    )
    assert result.returncode == 2 and b"failed Test A" in result.stderr
    assert before == [p.read_bytes() for p in paths]
    assert not inputs.load_policy().get("accept_minyurin_2014")


def test_conditional_packet():
    lead = json.loads((m.ROOT / "scripts/snowrecon_forest_dem.json").read_bytes())["registry_review"]
    rows = list(csv.reader(io.StringIO((m.OUT / "conditional.csv").read_text())))
    assert rows.pop(0) == ["municipality", "所在", "地番", "role", "h_overlap_m2", "status"]
    assert len(rows) == 5
    assert {(x[3], *x[1:3]) for x in rows} == {
        (role, *lot) for role in ("base", "ski") for lot in lead[role + "_lots"]
    }
    assert all(x[0] == lead["town"] and x[-1] == "unverified / graded policy pending" for x in rows)
    assert all(float(x[4]) == (33.17 if x[3] == "ski" else 0) for x in rows)


def test_registry_only_keeps_other_holds(monkeypatch):
    # Both the batch stamp and registry replay import script modules lazily.
    monkeypatch.syspath_prepend(m.ROOT / "scripts")
    batch = inputs.cached_payload(inputs.BATCH)
    policy = inputs.load_policy()
    rows = [{"town": "蘭越町", "listed": True}]
    assert m.registry_only(rows, batch["plots"], policy) == []
    held = dict(
        municipality="蘭越町",
        handoff_lane="verify-doyu",
        base_clear="unverified",
        terrain_basis="dem1a",
        coverage_ratio=0,
    )
    assert m.registry_only(rows, {"pending": held}, policy) == []
    assert held["base_clear"] == "unverified"
