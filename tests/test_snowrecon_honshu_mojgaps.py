from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_honshu_mojgaps as m


def released():
    return m.c.batch.inputs.cached_payload(str(m.OUT))


def test_unique_diagnoses_and_backup():
    data = released()
    m.check(data)
    assert len(data["gaps"]) == 408
    assert data["counts"] == dict(a=9, b=334, c=62, d=3)
    assert sum(map(Counter, data["towns"].values()), Counter()) == data["counts"]
    assert data["shift"] == "skipped_under_10_percent"
    for row in data["gaps"]:
        assert row["category"] == m.classify(
            row, row["on_strip"], row["arbitrary"], row["public_envelope"] or row["public_district"]
        )
        assert not row["near"] or 0 <= row["near"]["distance_m"] <= 50
        if row["category"] == "a":
            assert row["near"]["loss_m"] >= 0
        if row["category"] == "b":
            assert all(name in data["requests"][row["code"]] for name in row["arbitrary"])
        if row["category"] == "c":
            assert row["near"] is None


def test_replay_and_stops():
    data = released()
    rows = data["corridors"]
    assert len(rows) == 515 and sum(bool(r["baseline"]) for r in rows) == 25
    assert sum(r["cover_count"] for r in rows) == 71
    assert sum(bool(r["covers"]) for r in rows) == 38
    for r in rows:
        assert r["cover_count"] == len(r["covers"]) <= 8
        if r["baseline"]:
            assert r["baseline"] in {p["key"] for p in r["covers"]}
        assert bool(r["first_stop"]) != bool(r["covers"])
    assert len(data["resorts"]) == 40 and all(r["first_stop"] for r in data["resorts"])
    assert len(data["rows"]) == 1
    assert data["rows"][0]["tier"] == "fail" and data["rows"][0]["first_stop"] == "no_dem"
    assert not any(r["accepted"] for r in data["holdout"].values())
    for r in data["holdout"].values():
        assert r["selected"] == r["fitted"] + r["unplaced"] == 200
        assert r["median_rms_m"] > 5 and r["p90_rms_m"] > 15


def test_blind_similarity_recovers_known_translation():
    a = np.array([[0, 0], [10, 0], [3, 8], [10, 10], [8, 3], [0, 4], [11, 7], [12, 15]], dtype=float)
    local = a - a.mean(0)
    np.testing.assert_allclose(m.fit(local, a, a.mean(0) + 0.05), a, atol=1e-10)


def test_owner_key_rejected():
    data = released()
    data["gaps"][0]["owner"] = None
    with pytest.raises(ValueError):
        m.check(data)


def test_unverified_rows_stay_out_of_packet():
    assert m.packet({"rows": [{"tier": "unverified"}]}) == m.packet({"rows": []})


@pytest.mark.parametrize("tier", ["pass", "discretion"])
@pytest.mark.parametrize("weak", [None, "marginal", "fail"])
def test_positive_tier_requires_verified_snow_before_hash(tier, weak):
    row = dict.fromkeys(m.c.SNOW_FIELDS, "pass")
    row.update(tier=tier, snow_status="pass", gates={"G7": True})
    for change in [{"snow_status": "unverified"}, {"gates": {"G7": None}}, {"gates": {"G7": False}}] + [
        {field: weak} for field in m.c.SNOW_FIELDS
    ]:
        with pytest.raises(ValueError, match="unverified snow on positive tier"):
            m.check({"rows": [dict(row, **change)]})
    for relief in (160, 146):
        assert m.c.vertical_tier(relief, 160, 150, snow="unverified", capacity_verified=True)["tier"] == "unverified"
