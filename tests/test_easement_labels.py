"""Offline review of display evidence and exact footprints."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh
from shapely.ops import transform

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_easement_labels as e

rows = e.read(e.OUT / "labels.json")
cards = e.read(e.OUT / "cards.json")
inputs = e.read(e.OUT / "inputs.json")


@pytest.mark.parametrize(
    "pct,label",
    [
        (0, "none_mapped"),
        (0.001, "edge"),
        (4.999, "edge"),
        (5, "partial"),
        (49.999, "partial"),
        (50, "majority"),
        (94.999, "majority"),
        (95, "near_total"),
        (100, "near_total"),
    ],
)
def test_thresholds(pct, label):
    layer = {"pct": pct, "holder_class": ["unknown"]}
    result = e.label({"a": layer, "b": layer}, True)
    assert result["easement_label"] == label and result["percentage"] == pct
    assert e.label({"a": layer}, False)["easement_label"] == "not_verifiable"


def test_union_and_projection():
    # Overlapping polygons in one layer and overlapping lots must each count once.
    p = sh.union_all([sh.box(-110, 45, -109.9, 45.2), sh.box(-110, 45.1, -109.9, 45.3)])
    part = sh.box(-110, 45, -109.9, 45.15)
    result = e.coverage(p, [(part, {}), (part, {})])
    project = e.top.sub.PROJECT
    assert project.__self__.target_crs.to_epsg() == 5070
    assert result["pct"] == pytest.approx(
        100
        * transform(project, sh.segmentize(part, 0.0001)).area
        / transform(project, sh.segmentize(p, 0.0001)).area
    )
    assert result["pct"] != pytest.approx(50)


def test_meagher_and_sweet_grass():
    k = e.mt.IDS[4]
    ref = e.read(e.top.OUT / (k + ".json"))
    lots = e.mt.rows[k]["parcel_shapes"]
    overlay = e.shape(ref["easements"]["state"]["geometry"])
    pct = (
        100 * e.top.area(overlay) / e.top.area(sh.union_all([e.shape(g) for g in lots]))
    )
    assert pct == rows[k]["percentage"] == 99.99974959117206
    assert rows[k]["layer"] == "MT"
    sweet = rows[e.SWEET]
    assert sorted(sweet["lots"]) == [
        "40111705101010000",
        "40111707101010000",
        "40111708101010000",
    ]
    assert (
        sweet["easement_label"] == "edge" and round(sweet["percentage"], 5) == 0.05228
    )
    assert sweet["percentage"] == pytest.approx(
        e.read(e.mt.DOC.parent / "sweetgrass/close.json")["easements"]["easement_pct"],
        abs=3e-8,
    )


def test_labels_and_inputs():
    assert set(rows) == set(inputs)
    assert len(cards) == 156
    for k, r in rows.items():
        assert all(
            set(x["holder_class"])
            <= {"unknown", "FED", "STAT", "LOC", "NGO", "TRIB", "PVT", "JNT"}
            for x in r["checked_layers"].values()
        )
        assert r["terms_verified"] is False
        assert r["percentage"] == max(x["pct"] for x in r["checked_layers"].values())
        assert 0 <= r["percentage"] <= 100
        if r["state"] in ["ID", "NV"]:
            assert (
                set(r["checked_layers"]) == {"NCED", "PAD-US"}
                and r["easement_label"] == "not_verifiable"
            )
        assert ("easement_terms" in inputs[k]["open_items"]) == (r["percentage"] >= 50)
        assert not {"tier", "verdict", "claim", "passed"} & set(inputs[k])
        assert not {"tier", "verdict", "claim", "passed"} & set(r)
        if k in cards:
            assert cards[k][0] == e.line(r)
            for a in inputs[k].get("alternatives", []):
                assert any(e.line(rows[a]) in text for text in cards[k][1:])
    for k, key in e.neighbours():
        assert any(e.n.key(rows[a]["lots"]) == key for a in inputs[k]["alternatives"])
    assert len(inputs["FSE-41-MT-8D1F445629539F15"]["alternatives"]) == 9


def test_search():
    tried = measured = 0
    for k in e.HEAVY:
        result = e.read(e.OUT / (k + ".json"))
        graph = result["graph"] if k == e.ASM else e.block(k)["graph"]
        keys = {
            e.n.key(group)
            for group in e.n.ob.groups({i: set(v) for i, v in graph.items()})
        }
        assert set(result["layouts"]) == keys
        assert result["layouts_tried"] == len(keys)
        assert result["min_pct"] == min(v["pct"] for v in result["layouts"].values())
        assert result["outcome"] == "no_easement_free_layout"
        tried += len(keys)
        for v in result["layouts"].values():
            assert v["pct"] == max(v["layers"].values())
            assert (v["status"] == "measured") == (v["pct"] < 5)
            if v["pct"] < 5:
                measured += 1
                assert result["source"]["source_m"] == 1
                assert v["assessment"] == "fail"
                assert (
                    any(
                        g["pass"] is False
                        for gate, g in v["gates"].items()
                        if gate != "steep"
                    )
                    or not (v["cat_clear"] and v["return_clear"])
                    or v["cat_hits"]
                    or v["return_hits"]
                )
    assert (tried, measured) == (796, 67)
    for k in [e.mt.IDS[4], e.PARK]:
        assert rows[k]["avoid_search"] == rows[k + "@corner"]["avoid_search"] == k


def test_meter_and_privacy():
    audit = e.read(e.OUT / "audit.json")
    assert 0 < audit["meter_bytes"] <= audit["limit"] == 2**31
    assert min(audit["start_free"], audit["end_free"]) >= 5 * 2**30

    def check(obj):
        if isinstance(obj, dict):
            for key, v in obj.items():
                assert key.lower() not in {
                    "owner",
                    "ownername",
                    "address",
                    "grantee",
                    "easeholder",
                    "ease_hold",
                    "situs",
                    "owner_hash",
                }
                check(v)
        elif isinstance(obj, list):
            for v in obj:
                check(v)

    for file in e.OUT.glob("*.json"):
        check(json.loads(file.read_bytes()))


def test_pad_us_4_native_measurements():
    assert e.read(e.OUT / "audit.json")["pad_sha256"] == e.PINS
    for r in rows.values():
        assert r["state"] in e.PINS
        pad = r["checked_layers"]["PAD-US"]
        assert pad["pct"] == min(100, 100 * pad["overlap_m2"] / pad["area_m2"])
    item = rows["FSE-41-MT-8D1F445629539F15"]["checked_layers"]["PAD-US"]
    assert item["overlap_m2"] == pytest.approx(2052.467392864961)
    assert item["area_m2"] == pytest.approx(6610340.263176192)
    assert item["pct"] == pytest.approx(0.031049345588131008)
