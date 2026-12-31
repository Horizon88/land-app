"""Offline reconciliation against #398 and #407."""

from collections import Counter
from datetime import datetime
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_retry as t


@pytest.fixture(scope="module")
def report():
    d = t.inputs.cached_payload(t.OUT)
    t.check(d)
    return d


def test_three_attempts_and_coverage(report):
    assert len(report["archives"]) == 27
    for row in report["archives"].values():
        assert row["status"] == "archive_unavailable"
        times = [datetime.fromisoformat(x["utc"]) for x in row["history"] if x["kind"] == "catalogue"]
        assert len(times) == 3
        assert min((y - x).total_seconds() for x, y in zip(times, times[1:])) >= 600
    assert len(report["unavailable_windows"]) == 19
    c = report["coverage"]
    assert c["checked_gap"] == 55 / 65 and c["optimistic_gap"] == 55 / 84
    assert c["checked_exceeds_70"] and not c["optimistic_exceeds_70"]
    h = t.read(t.PINS)["archive_history"]
    h.pop(next(iter(h)))
    with pytest.raises(ValueError):
        t.archives(h)


def test_whole_lot_attempts(report):
    source = t.read(t.rules.OUT)["growth"]
    pins = t.read(t.PINS)["sources"]
    assert len(report["growth"]) == len(source) == 13
    checked = Counter()
    for old, new in zip(source, report["growth"]):
        assert old["site"] == new["site"] and old["lots"] == new["lots"]
        assert old["edges_m"] == new["edges_m"]
        assert [a["lots"] for a in old["attempts"]] == [a["lots"] for a in new["attempts"]]
        for a in new["attempts"]:
            assert 1 <= len(a["lots"]) <= 5
            if "surfaces" not in a:
                continue
            layers = a["surfaces"]
            assert [s["layer"] for s in layers] == ["dem5a_png", "dem1a_png", "dem_png"][: len(layers)]
            assert all("span_m" not in s for s in layers[:-1])
            assert all(tile["id"] in pins for s in layers for tile in s["tiles"])
            m = layers[-1]
            assert not m["missing"] and sum(t["pixels"] for t in m["tiles"]) > 0
            assert a["relief_m"] == m["max_m"] - m["min_m"] < 145
            assert a["shortfall_m"] == 150 - a["relief_m"]
            assert a["first_stop"] == "relief"
            assert a["provisional"] == (m["layer"] == "dem_png")
            checked[m["layer"]] += 1
    assert checked == {"dem5a_png": 4, "dem_png": 24}
    assert report["counts"]["stops"] == {"protected_low": 2, "under_size": 2, "relief": 40}
    assert not report["counts"]["passes"] and not report["counts"]["discretion"]


def test_all_missing_footprints(report):
    targets = t.wanted()
    rows = report["alternatives"]
    assert len(rows) == len(targets) == 764
    assert {a["key"] for a in rows} == targets.keys()
    for a in rows:
        assert set(a["lot_fractions"]) == set(targets[a["key"]][1])
        f = list(a["lot_fractions"].values())
        assert all(x is None or 0 <= x <= 1 + 1e-9 for x in f)
        if a["verdict"] == "clear_of_mapped_resort":
            assert None not in f and max(f) <= 0.10
        elif a["verdict"] == "resort_land":
            assert any(x is not None and x > 0.10 for x in f)
        else:
            assert a["verdict"] == "footprint_unmapped" and None in f
    assert Counter(a["verdict"] for a in rows) == report["counts"]["resort"]
    assert report["registry"] == "hold" and report["pref_forest"] == "verify via registry"
