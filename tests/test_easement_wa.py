"""Offline, fail-closed regression checks for the easement report."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_easement_wa as e
data = e.edge.read(e.REPORT / "report.json")


def test_all_small_layouts_and_tiers():
    assert data["meter"]["used"] < 2**31 and data["meter"]["low"] >= 5 * 2**30
    for card, layouts in e.rows():
        assert card["tier"] == "pass"
        site = data["montana"][card["snowrecon_id"]]
        assert site["floor_m"] == card["floor_m"]
        assert {x["id"]: x["lots"] for x in site["layouts"]} == {
            l["snowrecon_id"]: [p.split(":")[1] for p in l["lots"]] for l in layouts
        }
        assert (
            len(e.edge.read(e.DOC / "mt/access.json")["plots"][card["snowrecon_id"]])
            == 22
        )
        for r in site["layouts"]:
            assert sum(x["area_m2"] for x in r["components"]) == pytest.approx(
                r["remaining_m2"]
            )
            if not r["remaining_m2"]:
                assert r["reason"]
            for c in r["components"]:
                if c["cells"] < 2:
                    assert c["reason"]
                else:
                    assert c["tier"] == "fail"
                    assert c["check"]["misses"]
                    assert c["gates"]["intermediate"]["value"] == c["return_m"]
        if site["county"] == "Gallatin":
            assert len(layouts) == 26 and all(
                not x["remaining_m2"] for x in site["layouts"]
            )
        else:
            assert len(layouts) == 27 and site["lidar"]["sha256"]
            best = max(
                (c for r in site["layouts"] for c in r["components"]),
                key=lambda c: c.get("return_m", 0),
            )
            assert best["lots"] == ["49025930401010000"]
            assert (
                best["return_m"] == 153.733154296875
                and best["road_m"] > 1000
                and best["days"] < 3
            )


def test_classes_drafts_and_no_transmission(tmp_path):
    for site in data["montana"].values():
        text = (e.DRAFT / site["draft"]).read_text()
        assert text.startswith("# DRAFT ONLY — unsent")
        assert "Requester ____________________\n" in text
        assert not re.search(r"@|\d{3}[-. ]\d{3}[-. ]\d{4}|Mr\.|Mrs\.|Dear ", text)
        assert all(k in text for k in site["lots"])
        for f in site["features"]:
            assert f["holder_class"] in ("NGO", "unknown")
            assert f["terms"] == "terms_not_public"
            assert f["recording_year"] == "unknown"
            assert not set(f) & {
                "esmthldr",
                "EaseHolder",
                "EsmtHldr",
                "Unit_Nm",
                "Loc_Nm",
                "Own_Name",
                "owner",
                "sitename",
                "comments",
            }
            if f.get("unique_id") or f.get("NCED_UID"):
                assert f["purpose_code"] == "ENV" and f["access_code"] == "XA"
    with (
        patch.object(e, "W", tmp_path),
        patch.object(
            requests.sessions.Session, "send", side_effect=AssertionError
        ) as send,
        patch.object(requests, "post", side_effect=AssertionError) as post,
        patch.object(requests, "get") as get,
    ):
        get.return_value.json.return_value = {
            "features": [{"properties": {"unexpected": "sentinel"}}]
        }
        with pytest.raises(ValueError):
            e.query("bad", e.NCED, "unique_id")
        assert not (tmp_path / "bad").exists()
        send.assert_not_called()
        post.assert_not_called()


def test_noaa_controls():
    controls = [
        {
            "area": i,
            "usgs": {"return_m": 150, "steep_max_run_m": 23},
            "noaa": {"return_m": 145, "steep_max_run_m": 28},
        }
        for i in range(3)
    ]
    assert not e.source_ready(True, controls[:2])
    assert not e.source_ready(False, controls)
    assert e.source_ready(True, controls)
    assert not e.source_ready(True, [controls[0]] * 3)
    for metric in ("return_m", "steep_max_run_m"):
        with patch.dict(
            controls[1]["noaa"], {metric: controls[1]["usgs"][metric] + 5.001}
        ):
            assert not e.source_ready(True, controls)
    wa = data["wa"]
    assert not e.equivalent(wa["controls"]) and len(wa["layouts"]) == 4
    for row in wa["layouts"]:
        assert row["tier"] == "pending_lidar" and row["status"] == "lidar_unavailable"
        assert row["uncovered_m2"] > 0 and row["usgs_missing_cells"] > 0
        assert set(row["indexed_m2"]) <= wa["indexes"].keys()
