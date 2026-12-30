import json, re, sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_finish_pierce_ut as run

f = run.f
audit = f.read(run.OUT)


def test_claims_before_host():
    with patch.object(f, "claimed", side_effect=ValueError("reserved")), patch.object(
        f, "guard"
    ), patch.object(f.west.prior, "gateway") as client:
        with pytest.raises(ValueError, match="reserved"):
            run.retry()
        client.assert_not_called()


def test_bounded_retry_and_no_dnr_measurement():
    assert (
        audit["status"] == "unreachable"
        and audit["proposed_tier"] == f.read(f.WA)["rows"][0]["tier"] == "pending_lidar"
    )
    rows = audit["attempts"]
    assert [r["attempt"] for r in rows] == [1, 2, 3] * 3
    assert all(
        r["error"] == "incomplete coverage" and "prd-tnm.s3" in r["url"]
        for r in rows[:3]
    )
    assert all(
        "rockyweb.usgs.gov" in r["url"] and r["header"] == audit["header_sha256"]
        for r in rows[3:6]
    )
    assert all(r["url"] == run.DNR and r["http"] == 403 for r in rows[6:])
    assert audit["dnr_gate"] == "untested, no DTM used"
    m = audit["meter"]
    assert 0 < m["used"] <= m["limit"] == 2**31 and min(m["low"], m["end"]) >= 5 * 2**30


def test_utah_claims_products_and_privacy():
    assert run.utah() == audit["utah"]
    assert {r["id"] for r in audit["utah"]["sites"]} == {
        r["id"] for r in f.read(f.UT)["sites"]
    }
    assert not re.search(
        r'"(?:owner\w*|displaynam|address|mailaddr|situs|phone|email)"\s*:',
        json.dumps([audit, f.read(f.ROOT / "data/snowrecon_us_nrcs_triplets.json")]),
        re.I,
    )
