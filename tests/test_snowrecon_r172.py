"""No network or local tile cache required."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r172 import check, data, verify


def test_hokkaido_peaks():
    check()


@pytest.mark.parametrize("field", ["licence", "credit", "url", "source"])
def test_incomplete_photo_evidence(field):
    cards = data("peaks_hokkaido")
    card = next(c for c in cards.values() if c["photos"])
    card["photos"][0][field] = ""
    with pytest.raises(AssertionError):
        verify(data("r172"), cards)


def test_road_review_cannot_be_promoted():
    report = data("r172")
    row = next(r for r in report["rows"].values() if r.get("config") == "3555227")
    row["status"] = "pass"
    with pytest.raises(AssertionError):
        verify(report, data("peaks_hokkaido"))


def test_blocked_source_not_retried():
    report = data("r172")
    prior = report["requests"]["peakbagger"]
    report["requests"]["repeat"] = dict(prior, start="2027-01-03T00:00:00+00:00")
    with pytest.raises(AssertionError):
        verify(report, data("peaks_hokkaido"))
