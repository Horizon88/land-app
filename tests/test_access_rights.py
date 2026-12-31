"""Offline access checks. No registry lookup or personal fields."""

import hashlib
import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_access_rights as a

lines = a.read(a.INDEX)
records = {key: a.read(a.filename(key)) for key in lines}
items = {"legal_access", "winter_road_evidence"}


def test_original_payloads_and_tiers_unchanged():
    # Canonical digest of the 44 original DD records on 7dc350f8.
    originals = {
        key: {k: v for k, v in d.items() if k not in items}
        for key, d in records.items()
        if key not in a.IDS
    }
    assert len(originals) == 44
    assert (
        hashlib.sha256(json.dumps(originals, sort_keys=True).encode()).hexdigest()
        == "ddae1ff34a54822470c7a5a04e4b43df0915cc62c6c1c1e1a8935a9e9e1bf045"
    )
    assert all(set(records[k]) == items for k in a.IDS)
    assert set(a.TOP) <= records.keys()
    assert all(a.card(k, d) == lines[k] for k, d in records.items())


def test_route_conservation_and_verdict():
    for d in records.values():
        w = d["winter_road_evidence"]
        legal = d["legal_access"]
        path = (
            w.get("path")
            or d.get("winter")
            or d["winter_access"].get("path")
            or d["winter_access"]
        )
        seg = w["segments"]
        assert sum(s["length_m"] for s in seg) == pytest.approx(w["total_m"])
        assert w["total_m"] == pytest.approx(
            path["length_m"] + (path.get("boundary_gap_m") or 0), abs=0.01
        )
        for i, original in enumerate(path["segments"]):
            pieces = [s for s in seg if s.get("path_index") == i]
            assert sum(s["length_m"] for s in pieces) == pytest.approx(
                original["length_m"], abs=0.01
            )
        assert a.weakest(seg) == w["status"]
        for label, status in [("unknown_km", "unknown"), ("unplowed_km", "not_plowed")]:
            assert w[label] * 1000 == pytest.approx(
                sum(s["length_m"] for s in seg if s["winter"] == status)
            )
        assert legal["status"] != "public_road_all_the_way"
        for s in seg:
            assert s["length_m"] > 0 and s["jurisdiction"] and s["access_status"]
            if s["winter"] == "plowed":
                src = w["sources"][s["source"]]
                assert (
                    src["url"].startswith("https://")
                    and src["query"]
                    and src["date"]
                    and s["route"]
                )
                assert s["source"] != "ITD reporting"
            if s["winter"] == "seasonal_closure":
                assert s["season"] and w["sources"]["closure"]["url"]
            if isinstance(s["mlrs"], list):
                assert set(s["mlrs"]) <= legal["cases"].keys()
            if s["access_status"] == "terms_not_public":
                assert any(
                    legal["cases"][k]["third_party_use"] == "terms_not_public"
                    for k in s["mlrs"]
                )
        for src in [*w["sources"].values(), *legal["sources"].values()]:
            assert src["url"].startswith("https://") and src["date"] and src["query"]
            if src["status"] == "unknown":
                assert src["reason"]
    assert (
        a.weakest([{"winter": k} for k in ["unknown", "plowed", "not_plowed"]])
        == "not_plowed"
    )


def test_idaho_and_seasonal_exception():
    b = records[a.BEN]
    assert (
        b["legal_access"]["cases"]["IDID105932189"]["third_party_use"]
        == "terms_not_public"
    )
    w = b["winter_road_evidence"]
    assert w["segments"][-1]["route"]["Route"] == "SH-3"
    assert w["unknown_km"] == pytest.approx(26.3530575)
    assert all(
        s["sections"] and (isinstance(s["mlrs"], list) or s["mlrs"] == "no_case_found")
        for s in w["segments"]
    )
    assert records[a.TOP[3]]["winter_road_evidence"]["status"] == "seasonal_closure"
    for key in a.IDS[1:]:
        assert records[key]["winter_road_evidence"]["segments"][-1]["route"][
            "snow_plow"
        ] in ["3", "6"]


def test_no_registry_fields():
    content = json.dumps([{k: d[k] for k in items} for d in records.values()])
    assert not re.search(
        r"owner|mailing|situs|address|phone|CUST_NM|CSE_NAME|DisplayNam|lastsell",
        content,
        re.IGNORECASE,
    )
    for d in records.values():
        for case in d["legal_access"]["cases"].values():
            assert set(case) == {"source", "type", "disposition", "third_party_use"}
    for bad in ("legal", "legal_description", "mailing", "situs", "ownername"):
        with pytest.raises(ValueError):
            a.mt.privacy([{"legal_access": {bad: "sentinel"}}], set())
