"""The no-run hand-off must never promote a site or imply a measured mismatch."""

import json
import re
from unittest.mock import patch

import pytest

from scripts import snowrecon_nrcs_refit as n

nv = n.nv
DATA = json.loads(n.OUT.read_bytes())


def test_evidence_and_unavailable_controls():
    assert n.retained(DATA["workflow"]) == DATA
    assert (
        DATA["workflow"]["steps"]
        == DATA["workflow"]["artifacts"]
        == DATA["workflow"]["runner_id"]
        == 0
    )
    assert (
        DATA["status"] == "runner_not_started"
        and DATA["equivalence"] == "not_evaluated"
    )
    assert DATA["manifest"] is DATA["manifest_sha256"] is None
    assert DATA["refit_performed"] is DATA["accepted"] is False
    checks = DATA["controls"]
    assert {r["id"]: r["ghcn_id"] for r in checks} == nv.fetch.CONTROLS
    for r in checks:
        assert [w["end"] for w in r["years"]] == list(nv.comparison.YEARS)
        assert all(
            w["ghcn"] is not None and w["awdb"] is w["abs_delta"] is None
            for w in r["years"]
        )
        assert not r["agrees"] and r["reasons"] == ["runner_not_started"]
    with pytest.raises(ValueError, match="not accepted"):
        nv.additions(None, None, checks, {})
    assert not re.search(
        rb"owner|mailing|situs|assessor|legal_description", n.OUT.read_bytes(), re.I
    )


def test_reject_executed_job_or_existing_artifact():
    run = dict(
        event="workflow_dispatch",
        path=".github/workflows/awdb-fetch.yml",
        run_attempt=1,
        conclusion="failure",
    )
    job = dict(name="fetch", run_id=1, conclusion="failure", runner_id=0, steps=[])
    for changes, count in [({"steps": [{}]}, 0), ({"runner_id": 1}, 0), ({}, 1)]:
        with patch.object(
            n,
            "api",
            side_effect=[
                run,
                dict(total_count=1, jobs=[{**job, **changes}]),
                dict(total_count=count),
            ],
        ):
            with pytest.raises(ValueError):
                n.evidence(1)


def test_all_published_fits_preserved():
    baseline = json.loads(nv.OUT.read_bytes())
    assert DATA["baseline_files"] == baseline["baseline_files"]
    for name, digest in DATA["baseline_files"].items():
        assert nv.us.file_digest(nv.ROOT / name) == digest
    assert (
        DATA["other_cells"]
        == DATA["nevada"]["changed"]
        == DATA["nevada"]["newly_qualified"]
        == []
    )
    cells = DATA["nevada"]["cells"]
    assert len(cells) == len(baseline["nevada"]["cells"])
    for c, original in zip(cells, baseline["nevada"]["cells"]):
        assert c == dict(original, after=original["before"])


def test_ak0_rules_and_incomplete_station_exclusion():
    base = json.loads(nv.fetch.AK.read_bytes())
    stations = [s for s in base["stations"] if s["role"] == "SNTL"]
    eligible = [s for s in stations if s["eligible"]]
    assert all(len(s["years"]) == nv.sl.SEASONS for s in eligible)
    regions = nv.comparison.summary(nv.ak, base, eligible)
    handoff = DATA["alaska"]
    assert handoff["after"] == handoff["before"] == regions
    assert handoff["added"] == handoff["newly_validated"] == []
    for key, row in regions.items():
        assert row["verdict"] == base["regions"][key]["verdict"] == "not_validated"
        assert row["reasons"] == base["regions"][key]["reasons"]
        assert row["qualified_cells"] == [
            i
            for i, c in enumerate(base["regions"][key]["cells"])
            if c["floor_m"] is not None
        ]
