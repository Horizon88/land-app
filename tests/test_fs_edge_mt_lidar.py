"""Offline checks for the five #349 exceptions."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_fs_edge_mt_lidar as audit


def test_no_empty_index_exception_on_failure_or_partial_coverage():
    r = {"tier_10m": "pass", "primary": {"total": 0}, "seamless": {"total": 0}}
    assert audit.decision(r) == ("no_lidar", "pending_lidar")
    assert audit.decision(dict(r, error={"host": "tnmaccess.nationalmap.gov"})) == (
        "pending_retry",
        "pending_lidar",
    )
    r.update(primary={"total": 1}, coverage={"required": {"missing": 1}})
    assert audit.decision(r) == ("pending_retry", "pending_lidar")
    r["coverage"]["required"]["missing"] = 0
    with pytest.raises(RuntimeError, match="route"):
        audit.decision(r)


def test_incomplete_catalog_rejected():
    with patch.object(audit.requests, "get") as get:
        res = get.return_value.__enter__.return_value
        res.iter_content.return_value = [b'{"total":1,"items":[]}']
        with pytest.raises(OSError):
            audit.query(audit.PRIMARY, (1, 2, 3, 4), audit.edge.Meter())


def test_private_gaps_do_not_include_outside_cells():
    assert audit.count(
        np.array([True, True, False]), np.array([True, False, False])
    ) == {"cells": 2, "covered": 1, "missing": 1}


def test_card_parity_and_source_evidence():
    e = audit.edge
    data = e.read(audit.OUT)
    meter = data["meter"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31 and meter["low"] >= 5 * 2**30
    cards = {r["snowrecon_id"]: r for r in audit.selected()}
    access = e.read(e.OUT / "mt/access.json")["plots"]
    assert len(cards) == len(data["rows"]) == 5
    assert set(cards) == {r["snowrecon_id"] for r in data["rows"]}
    for r in data["rows"]:
        uid = r["snowrecon_id"]
        card = cards[uid]
        assert len(access[uid]) == 22
        assert all(
            r[k] == card[k]
            for k in (
                "lots",
                "area",
                "return_10m",
                "tier_10m",
                "tier",
                "road_m",
                "lidar_class",
            )
        )
        assert audit.decision(r) == (r["status"], card["tier"])
        assert "error" not in r and not r["seamless"]["total"]
        assert card["tier"] == "pending_lidar" and not card["passed"]
        if card["lidar_class"] == "no_lidar":
            assert r["status"] == "no_lidar" and not r["primary"]["total"]
            continue
        c = r["coverage"]
        assert c["required"]["missing"] >= c["private"]["missing"] > 0
        assert set(c["by_lot"]) == set(r["lots"])
        for k in ("covered", "cells", "missing"):
            assert c["private"][k] == sum(lot[k] for lot in c["by_lot"].values())
        assert [t["url"] for t in c["tiles"]] == r["primary"]["products"]
    assert not any(
        key in json.dumps(data).lower()
        for key in ("owner", "situs", "address", "assessment", "mailing")
    )


def test_teton_covered_pair_road_gate():
    import gzip

    e = audit.edge
    row = next(r for r in e.read(audit.OUT)["rows"] if r["area"] == "Teton, MT")
    covered = {lot for lot, m in row["coverage"]["by_lot"].items() if m["missing"] == 0}
    ledger = json.loads(gzip.decompress((e.OUT / "mt.ledger.json.gz").read_bytes()))
    (pair,) = [r for g in ledger for r in g["layouts"] if set(r["lots"]) == covered]
    assert pair["snowrecon_id"] == "FSE-60-MT-EF5FB86D24AB53F6"
    assert pair["binding_gate"] == "road" and pair["road_m"] == 2325.8356109236147
