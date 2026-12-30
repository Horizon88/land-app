"""Verify the Lewis County delivery evidence without fetching lidar."""

import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_lewis_lidar as lewis

report = lewis.read(lewis.OUT)


def test_footprints_and_retries():
    source, rows = lewis.inputs()
    assert len(rows) == 3
    assert {r["snowrecon_id"] for r in rows} == {r["id"] for r in report["layouts"]}
    assert set(report["hosts"]) == {lewis.S3, lewis.TNM}
    hashes = set()
    for host, v in report["hosts"].items():
        hashes.add(v["grid_sha256"])
        assert [x["url"] for x in v["attempts"]] == [lewis.mirror(p, host) for p in source["products"]]
        assert sorted(x["status"] for x in v["attempts"]) == ["non_cog", "non_cog", "read", "read"]
        for r in report["layouts"]:
            check = v["layouts"][r["id"]]
            assert 0 < check["missing_cells"] < check["required_cells"]
            assert (
                check["missing_cells"]
                == r["previous_missing"]
                == source["retry"]["missing_cells"][r["id"]]
            )
            assert r["tier"] == r["proposed_tier"] == "pending_lidar"
    assert len(hashes) == 1
    assert 0 < report["meter"]["used"] <= report["meter"]["limit"] == 2**31
    assert report["meter"]["low"] >= 5 * 2**30
    with pytest.raises(ValueError):
        lewis.mirror(source["products"][0], "https://example.org/")


def test_dnr_blocked():
    d = report["dnr"]
    assert d["query_status"] == 403 and d["extent_candidates"]
    assert all(v["head_status"] == 403 for v in d["extent_candidates"])
    assert not d["used"] and not d["accepted"] and not lewis.accepts(d["controls"])


@pytest.mark.parametrize("field", ["return_length_m", "steep_max_run_m"])
def test_equivalence_requires_three_distinct_areas_and_both_limits(field):
    controls = [
        dict(
            area=i,
            usgs=dict(return_length_m=100, steep_max_run_m=20),
            dnr=dict(return_length_m=105, steep_max_run_m=15),
        )
        for i in range(3)
    ]
    assert lewis.accepts(controls)
    assert not lewis.accepts(controls[:2] + [controls[0]])
    controls[2]["dnr"][field] = controls[2]["usgs"][field] + 5.000001
    assert not lewis.accepts(controls)


def test_card_and_privacy():
    (card,) = lewis.read(lewis.wa.OUT.parent / "wa-south.json")["rows"]
    assert card["tier"] == "pending_lidar" and card["snowrecon_id"] == report["representative"]
    assert "274,841" in card["lidar_followup"] and "403" in card["lidar_followup"]
    assert card["snowrecon_id"] in lewis.read(lewis.wa.OUT / "access.json")["plots"]
    assert card["block_basis"] == lewis.wa.BASIS and not card["same_owner"]
    assert card["owner_type"] == "unknown"
    for word in ("ownername", "mailing", "address", "@", '"owner"'):
        assert word not in lewis.OUT.read_text().lower()


def test_a_union_claim_cannot_cover_an_individual_retry():
    _, rows = lewis.inputs()
    claims = lewis.read(lewis.wa.CLAIMS)
    key = "+".join(sorted(k.split(":")[1] for k in rows[0]["lots"]))
    union = "+".join(sorted({k.split(":")[1] for r in rows for k in r["lots"]}))
    assert key != union
    claims[union] = claims.pop(key)
    original = lewis.read
    with patch.object(lewis, "read", lambda p: claims if p == lewis.wa.CLAIMS else original(p)):
        with pytest.raises(KeyError):
            lewis.inputs()
