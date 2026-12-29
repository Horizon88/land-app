"""Candidate book contracts, independent of network, model and XML caches."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_candidate_book as book
from check_snowrecon_candidate_book import check, privacy


def test_transitive_alternatives():
    def site(*keys):
        return {"map": {"parcels": [{"hash": h} for h in keys]}}

    a, b, c, d = site("a"), site("b"), site("a", "b"), site("d")
    assert book.group_lots([a, b, c, d]) == [[a, b, c], [d]]


def test_canopy():
    # Synthetic heights along two recorded endpoints.
    doc = book.read(book.REPORT)
    start = doc["groups"][0]["view"]["gsi"]["observer"]
    end = doc["targets"]["yotei"]
    assert book.ray(start, end, lambda x, y: np.zeros_like(x))["clear"]

    def canopy(x, y):
        z = np.zeros_like(x)
        z[1] = max(start[2], end[2]) + 10
        return z

    hit = book.ray(start, end, canopy)
    assert not hit["clear"] and hit["at_m"] == 60
    with pytest.raises(ValueError):
        book.ray(start, end, lambda x, y: np.full_like(x, np.nan))


def test_winter_requires_explicit_service():
    for tags in (
        {},
        {"seasonal": "no"},
        {"highway": "primary"},
        {"winter_service": "no"},
    ):
        assert book.winter(tags) == "unverified"
    assert book.winter({"winter_service": "yes"}) == "winter_service=yes"


def test_packet_and_order():
    doc = book.read(book.REPORT)
    check(doc)
    rows = doc["groups"]
    assert len(rows) == 14 and sum(len(r["alternatives"]) for r in rows) == 16
    assert [s["id"] for s in rows if book.lookup(s)] == ["R93-1a6410910877"]
    s = rows[0]
    assert not book.lookup(dict(s, lane="verify-doyu"))
    assert book.ranking(s) < book.ranking(dict(s, needs=s["needs"] + ["discretion"]))
    assert doc["decision_only"] == book.control()
    assert doc["copernicus"] == book.PIN
    assert doc["source_stamps"] == {
        **book.inputs.stamp(book.DEPS),
        book.inputs.BATCH: book.sha(book.ROOT / book.inputs.BATCH),
    }


def test_source_equality():
    rows = book.read(book.REPORT)["groups"]
    for s in rows:
        source = book.read(s["source"])
        if s["source"] == book.inputs.WHOLELOT:
            for alt in [s] + s["alternatives"]:
                ref = next(
                    r for r in source["records"] if r["fingerprint"] == alt["id"]
                )
                assert ref["values"]["median"] == alt["median"]
                assert ref["snow"] == alt["snow"]
        else:
            ref = next(
                r
                for r in source.get("cards", source.get("sites"))
                if r["id"] == s["id"]
            )
            for k in [
                "median",
                "p25",
                "road_m",
                "relief",
                "steep",
                "view_clear_m",
                "km",
            ]:
                assert s[k] == ref[k]
        assert abs(s["road_m"] - s["access"]["straight_m"]) < 0.01
        for key, value in s["view_clear_m"].items():
            assert s["view"]["gsi"]["view_clear_m"][key] == round(value, 4)
        assert "pending" not in s["layers"]


def test_no_personal_keys():
    with pytest.raises(ValueError, match="personal"):
        privacy({"groups": [{"owner": None}]})


def test_source_lots_and_packet_membership():
    import csv

    doc = book.read(book.REPORT)
    packet = list(csv.DictReader(book.PACKET.read_text().splitlines()))
    assert len(packet) == len({r["lot_sha256"] for r in packet}) == 83
    assert {r["group"] for r in packet} == {s["id"] for s in doc["groups"]}
    for s in doc["groups"]:
        rows = [r for r in packet if r["group"] == s["id"]]
        for c in [s, *s["alternatives"]]:
            selected = [r for r in rows if c["id"] in r["configurations"].split("|")]
            assert {r["lot_sha256"] for r in selected} == set(c["audit"]["hashes"])
            assert c["audit"]["status"] in book.inputs.PASSING
            assert not c["audit"]["errors"] and not c["audit"]["fixes"]
        assert all((r["lookup_now"] == "yes") == book.lookup(s) for r in rows)
    assert len([r for r in packet if r["lookup_now"] == "yes"]) == 2


def test_summit_and_best_are_distinct():
    doc = book.read(book.REPORT)
    for s in doc["groups"]:
        v = s["view"]
        assert set(v["bare"]) == set(doc["targets"]) == set(v["dsm"])
        for k, margin in v["gsi"]["view_clear_m"].items():
            assert v["bare"][k] == (margin >= book.inputs.MIN_VIEW_CLEARANCE_M)
        assert len(v["best"]["dsm"]["clear"]) >= len(book.clear_targets(s))
        for best in v["best"].values():
            assert book.outline(s).covers(book.sh.Point(best["observer"][:2]))
        assert s["access"]["winter"] == book.winter(s["access"]["osm"])
        rd = s["access"]["rdcl"]
        if rd:
            assert len(doc["rdcl"][rd["tile"]]) == 64
    first = doc["groups"][0]["view"]
    assert first["bare"]["yotei"] and not first["dsm"]["yotei"]["clear"]
    assert "yotei" in first["best"]["dsm"]["clear"]
