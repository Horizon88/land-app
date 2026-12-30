"""Verify the Montana shard without contacting public services."""

from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import shapely as sh
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_fs_edge_mt as mt
    import snowrecon_fs_edge_mt_dd as diligence

f = mt.edge
report = f.read(mt.INFO / "report.json")
ledger = json.loads(gzip.decompress((mt.OUT / "mt.ledger.json.gz").read_bytes()))
cards = f.read(mt.OUT / "mt.json")["rows"]
layouts = {row["snowrecon_id"]: row for entry in ledger for row in entry["layouts"]}


def test_shared_builder_and_sweet_grass():
    # Byte digest at UsaB 290df74cd8cd85c142726c79f098d4b758f4072f.
    assert (
        hashlib.sha256(Path(f.__file__).read_bytes()).hexdigest()
        == report["module_sha256"]
        == "b89635fc58b30d7a24630be490312c381ab89df736a0ac436c22e89d17c836b4"
    )
    assert set(f.benchmark()) == set(report["benchmark"]) == f.rules.TRIO
    assert any(
        b["acres"] > 500 and len(b["lots"]) > 5 for e in ledger for b in e["blocks"]
    )


def test_cells():
    assert Counter(e["fit"]["source"] for e in ledger) == {
        "clearwater": 89,
        "red-lodge": 1,
        "swmt": 14,
        "bigbelt-seam": 5,
        "garnet": 13,
        "Ravalli": 1,
    }
    assert {e["fit"]["key"] for e in ledger if e["fit"]["source"] == "clearwater"} == {
        v["cell"]
        for v in f.read(mt.DOC / "clearwater/mt-fits.json")["rows"]
        if v["floor_m"] is not None
    }
    order = [(not e["fit"]["priority"], e["fit"]["se_m"]) for e in ledger[:-1]]
    assert order == sorted(order)
    assert report["totals"] == json.loads(json.dumps(f.stats(ledger)))
    assert len(layouts) == sum(len(e["layouts"]) for e in ledger)
    ravalli = []
    for e in ledger:
        assert e["parity"] and len(e["parcels"]) <= sum(e["counts"])
        assert report["cells"][str(e["fit"]["cell"])] == json.loads(
            json.dumps(f.stats([e]))
        )
        roots = Counter()
        for r in e["parcels"]:
            assert r["outcome"]
            if r["county"] == "13":
                assert r["outcome"] == "no_r0_floor" and r["max_z"] is None
                ravalli.append(r["pid"])
            if r["outcome"] == "high_corner":
                assert (
                    r["max_z"] >= r["threshold_m"] == e["fit"]["floor_m"] + 150
                    and r["contact_m"] >= 10
                )
                roots[r["county"] + ":" + r["pid"]] += 1
            if r.get("overlap", {}).get("status") == "strip":
                assert (
                    r["overlap"]["area_m2"] > 0
                    and 0 <= r["overlap"]["max_depth_m"] <= 5
                )
        assert roots == Counter(k for b in e["blocks"] for k in b["roots"])
        for b in e["blocks"]:
            assert (
                b["outcome"]
                and b["outside_cell_acres"] >= 0
                and b["truncated_acres"] == 0
            )
            options = [v for v in e["layouts"] if v["block_id"] == b["block_id"]]
            sizes = [len(v["lots"]) for v in options]
            assert sizes == sorted(sizes) and all(1 <= n <= 5 for n in sizes)
            graph = {
                k: set(v["same"]) for k, v in b["lots"].items() if "outcome" not in v
            }
            graph = {k: g & graph.keys() for k, g in graph.items()}
            connected = set(f.ob.groups(graph, graph.keys() & set(b["roots"])))
            tested = {tuple(v["lots"]) for v in options}
            assert tested <= connected
            assert all(len(g) > 3 for g in connected - tested)
    assert len(set(ravalli)) == 2286


def test_results():
    meter = report["lidar"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31
    assert min(meter["low"], *report["disk"].values()) > 5 * 2**30
    sources = report["sources"]
    assert all(t["cog"] for s in sources.values() for t in s.get("tiles", []))
    seen = set()
    for s in sources.values():
        for uid in s["layouts"]:
            assert uid not in seen
            seen.add(uid)
    proof = False
    for uid, r in layouts.items():
        assert r["outcome"] and bool(r["known_lots"]) == (
            r["outcome"] == "known_site_variant"
        )
        if r["tier_10m"] in ("pass", "steep_review") and not r["known_lots"]:
            assert uid in seen
        if r["tier"] == "fail":
            assert r["binding_gate"] and r["margin"] is not None
        if r["tier"] == "pass":
            assert r["lidar_class"] == "confirmed"
        if r["lidar_class"] == "no_lidar":
            assert sources[r["window"]]["products"] == []
            assert r["tier"] == r["outcome"] == r["check"]["status"] == "pending_lidar"
        if r["tier"] == "steep_review":
            assert (
                r["cat_hits"] == r["return_hits"] == 0
                and r["check"]["penalty_points"] > 0
            )
        if r["tier"] == "discretion":
            assert (
                -5 <= r["margin"] < 0
                and sum(g["pass"] is False for g in r["gates"].values()) == 1
            )
            assert (
                f.us.gate(r["shortfall"]["value"], r["shortfall"]["threshold"])[
                    "margin"
                ]
                == r["margin"]
            )
        if "regression" in r:
            p = r["regression"]
            assert (
                hashlib.sha256(json.dumps(p["metrics"]).encode()).hexdigest()
                == p["sha256"]
            )
            proof = True
    assert proof
    assert {
        i for d in f.read(mt.INFO / "plan.json")["retry"] for i in d["layouts"]
    } == {k for k, r in layouts.items() if r["tier"] == "pending_lidar" and r["lidar_class"] != "no_lidar"}


def test_claims():
    claimed = set()
    for k, v in f.read(mt.CLAIMS).items():
        lots = set(k.split("+"))
        assert claimed.isdisjoint(lots)
        claimed.update(lots)
        if v["lane"] == mt.LANE:
            assert v["id"] in layouts
    for v in layouts.values():
        if v["lidar_class"] in (
            "confirmed",
            "confirmed_with_steep_review",
            "weakened",
            "fails_on_lidar",
        ):
            assert {k.split(":")[1] for k in v["lots"]} <= claimed


def test_privacy(monkeypatch):
    marker = "opaque comparison sentinel"
    fields = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
    monkeypatch.setattr(f, "SRC", {"mt": ("", "", fields, "OwnerName")})
    monkeypatch.setattr(f, "basis", lambda st: "same_owner")
    a = dict.fromkeys(fields.split(","))
    a.update(OwnerName=marker, PropType="Vacant Land")
    monkeypatch.setattr(
        mt,
        "query",
        lambda *args, **kw: dict(features=[dict(properties=a, geometry=None)]),
    )
    monkeypatch.setattr(f, "query", mt.dnrc)
    record, token = next(mt.parcel("mt", [None], True))
    assert marker in token and marker not in json.dumps(record)
    for path in [
        mt.CLAIMS,
        mt.OUT / "mt.json",
        mt.OUT / "mt.ledger.json.gz",
        *mt.INFO.glob("*.json"),
    ]:
        text = (
            gzip.decompress(path.read_bytes()).decode()
            if path.suffix == ".gz"
            else path.read_text()
        )
        assert marker not in text and not re.search(
            r'"(?:owner(?:name)?|address|mailaddr|situs|phone|email|legal|lastsell|assessmentcode)"\s*:',
            text,
            re.I,
        )


def test_handoff():
    handoff = f.read(mt.INFO / "handoff_dd.json")["sites"]
    assert {r["id"] for r in handoff} == {
        r["snowrecon_id"] for r in cards if r["tier"] in ("pass", "steep_review")
    }
    packet = f.read(diligence.OUT)
    indexed = {v["snowrecon_id"]: v for v in cards}
    assert set(packet["sites"]) == {
        uid for uid, v in indexed.items() if v["tier"] == "pass" and v["lidar_class"] == "confirmed"
    }
    assert len(packet["sites"]) == 4
    for r in handoff:
        card = indexed[r["id"]]
        if r["id"] in packet["sites"]:
            site = packet["sites"][r["id"]]
            assert card["lots"] == site["lots"] == r["lots"]
            assert card["dd_date"] == packet["as_of"]
            assert site["neighbors"] == diligence.neighbors(dict(card, key=r["id"]), ledger)
            assert site["neighbors"]["smaller_new_passes"] == 0
            assert site["type"] in diligence.dd.CLASSES
            fields = diligence.fields(site)
            assert fields == {k: r[k] for k in fields}
            assert card["dd_lines"] == [label + " · " + text for label, text in zip(diligence.LABELS, fields.values())]
            assert len(card["dd_lines"]) == 6
            for field in ("sale_status", "winter_road", "land_swap", "deed_limits"):
                assert fields[field].startswith("unknown")
            p = site["easements"]["pad_4_0"]
            assert 0 <= p["nced_linked"]["percent"] <= p["pad"]["percent"] <= 100
            assert p["sha256"] == mt.belt.PAD_SHA
            for layer in (p["pad"], p["nced_linked"]):
                assert abs(layer["overlap_m2"] / p["area_m2"] * 100 - layer["percent"]) < 1e-9
            w = site["winter"]
            assert w["result"] == "partly_plowed"
            approach = w["path"]["boundary_gap_m"] + sum(
                seg["length_m"] for seg in w["path"]["segments"] if not seg["source"]
            )
            assert abs(approach - w["nearest_published_plowed_m"]) < 1e-6
            assert any(seg["source"] == "MDT" for seg in w["path"]["segments"])
            assert site["listing_search"]["records"] > 0
            assert not site["listing_search"]["id_or_point_hits"]
            continue
        assert "dd_lines" not in card
        assert all(
            r[k] == "unknown"
            for k in (
                "owner_type",
                "land_swap",
                "deed_limits",
                "easement_map",
                "winter_road",
                "sale_status",
            )
        )


def test_access_and_cards():
    table = f.read(mt.INFO / "access.json")
    assert (
        set(table["plots"])
        == {r["snowrecon_id"] for r in cards}
        == {k for k, r in layouts.items() if r.get("representative")}
    )
    seen = set()
    for v in cards:
        assert not v["known_lots"] and not seen.intersection(v["lots"])
        seen.update(v["lots"])
        assert v["passed"] == (v["tier"] == "pass")
        assert {v[k] for k in ["upper_lot", "road_lot", "return_lot"]} <= set(v["lots"])
        assert sh.geometry.shape(v["geometry"]).is_valid and len(v["lots"]) == len(
            v["parcel_shapes"]
        )
        row = table["plots"][v["snowrecon_id"]]
        assert len(row) == 22
        origin = tuple(round(x, 7) for x in f.travel.origin(v["geometry"]))
        for i, km in zip(row[::2], row[1::2]):
            assert round(f.travel.distance(origin, table["points"][i][-2:]) * 10) == km
        points = [table["points"][i] for i in row[::2]]
        assert (
            points[1][2] == "public"
            and points[3][5]
            and points[5][6]
            and points[9][1] >= 50000
            and points[10][1] >= 100000
        )


def test_prior_shards_keep_their_tiers():
    old = {
        v["snowrecon_id"]: (v["tier"], v["passed"])
        for state in ("id", "wy")
        for v in f.read(mt.OUT / (state + ".json"))["rows"]
    }
    assert (
        old.items()
        >= {
            "FSE-122-ID-773CACE2BBBFCB43": ("discretion", False),
            "FSE-106-ID-FDEC8870EA4CEF51": ("pending_lidar", False),
            "FSE-139-ID-40A0946A066F95A0": ("near", False),
            "FSE-29-WY-BD02C28E2ED45C63": ("discretion", False),
        }.items()
    )
    assert old.keys().isdisjoint(layouts)


def test_diligence_union_and_privacy():
    import os
    import pytest

    p = sh.box(0, 0, 10, 10)
    assert diligence.coverage(p, [p, p])["percent"] == 100
    assert diligence.coverage(p, [])["percent"] == 0
    with pytest.raises(ValueError):
        diligence.dd.privacy([{"type": "opaque comparison sentinel"}], {"opaque comparison sentinel"})
    if os.getenv("DD_MT_LIVE") == "1":
        classes, raw = diligence.dd.ownership(diligence.sites())
        assert len(classes) == 4 and raw
        diligence.dd.privacy([f.read(diligence.OUT), cards, f.read(mt.INFO / "handoff_dd.json")], raw)
