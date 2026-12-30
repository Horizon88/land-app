"""Offline checks of the nine parent-only Montana layout comparisons."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_mt_fs_blocks as m


def packet(k):
    return m.read(m.OUT / (k + ".json"))


def test_scope_no_tier_or_claim_changes():
    cards = m.read(m.OUT / "cards.json")
    assert set(cards) == set(m.IDS) == set(m.rows)
    claims = m.read(m.n.CLAIMS)
    assert len(claims) == len({frozenset(key.split("+")) for key in claims})
    layouts = set()
    for k in m.IDS:
        d = packet(k)
        assert d["parent"] == k and d["parent_lots"] == m.roots(k)
        assert d["published_tier"] == m.rows[k]["tier"]
        assert d["published_return_m"] == m.rows[k]["return_m"]
        assert d["floor_m"] == m.rows[k]["floor_m"]
        assert cards[k]["outcome"] == d["outcome"]
        assert not layouts.intersection(d["layouts"])
        layouts.update(d["layouts"])
        assert "tier" not in cards[k]
        assert all("tier" not in item for item in d["layouts"].values())
    assert {x["parent"] for x in m.read(m.OUT / "handoff.json")} == {
        k for k in cards if cards[k]["outcome"] == "block_improvement"
    }


def test_all_adjoining_lots_and_connected_sets():
    for k, count in zip(m.IDS, [10, 11, 18, 25, 14, 19, 14, 9, 9]):
        d = packet(k)
        assert len(d["neighbours"]) == count
        graph = {i: set(adj) for i, adj in d["graph"].items()}
        for i, v in d["neighbours"].items():
            assert set(v) <= {
                "same_owner",
                "private",
                "parts",
                "contact",
                "reason",
                "area_m2",
                "overlap",
                "forest_contact_m",
            }
            assert v["reason"] and v["area_m2"] > 0
            assert i in m.roots(k) or (
                v["contact"] and set(v["contact"]) <= set(m.roots(k))
            )
            assert (i in graph) == (v["reason"] in ("eligible", "parent"))
            if i in graph:
                assert v["private"] and v["same_owner"]
                assert i in m.roots(k) or any(
                    x["length_m"] > 0 for x in v["contact"].values()
                )
                assert all(i in graph[j] for j in graph[i])
                if v["overlap"]:
                    assert v["overlap"]["max_depth_m"] <= 5
            if v["reason"] == "boundary_review":
                assert (
                    v["overlap"]["status"] == "boundary_review"
                    and v["overlap"]["area_m2"] > 0
                )
        assert set(d["layouts"]) == {m.n.key(g) for g in m.n.ob.groups(graph)}
        for key, v in d["layouts"].items():
            assert key.count("+") < 5
            assert (
                0
                <= max(v["state_pct"], v["pad_pct"])
                <= v["easement_pct"] + 1e-8
                <= 100.000001
            )
            assert len(v["travel_km"]) == 7 and min(v["travel_km"].values()) >= 0
            if k in m.IDS[-2:]:
                assert v["status"] == "awaiting_lidar" and "assessment" not in v
            elif v["connected"] and key.count("+") < 3:
                assert v["status"] == "measured"


def test_join_is_ephemeral(tmp_path, monkeypatch):
    k = m.IDS[0]
    lot = m.roots(k)[0]
    other = next(i for i in packet(k)["graph"] if i != lot)

    def fake(*args):
        for i, p in [(lot, sh.box(0, 0, 1, 1)), (other, sh.box(1, 0, 2, 1))]:
            if args[-1] is None and i != lot:
                continue
            yield (
                {
                    "PARCELID": i,
                    "OwnerName": "TEST_SENTINEL",
                    "PropType": "Vacant Land",
                },
                p,
            )

    monkeypatch.setattr(m, "W", tmp_path)
    monkeypatch.setattr(m.n.w, "raw", fake)
    m.collect_one(k)
    assert m.read(tmp_path / k)[other]["same_owner"]
    assert "sentinel" not in (tmp_path / k).read_text().lower()
    for file in m.OUT.glob("*.json"):
        assert not re.search(
            r"ownername|situs|address|grantee|owner_hash|assessment_code",
            file.read_text(),
            re.IGNORECASE,
        )


def test_width_not_area():
    p = sh.box(0, 0, 100, 100)
    for depth in [4.99, 5, 5.01]:
        assert (m.n.ob.overlap(p, sh.box(0, 0, depth, 100))["status"] == "strip") == (
            depth <= 5
        )


def test_forest_witness_and_lidar():
    for k in m.IDS[:7]:
        d = packet(k)
        assert d["source"]["source_m"] == 1
        assert m.highest(d["terrain"]) == d["highest_edge_lot"] is not None
        for v in d["terrain"].values():
            h = v["high"]
            if not h:
                continue
            gap = sh.Point(*m.edge.xy(h["lon"], h["lat"])).distance(
                sh.Point(h["forest_point_5070"])
            )
            assert gap == pytest.approx(h["forest_gap_m"], abs=1e-6)
            assert gap <= 5 and h["edge_m"] <= 5
        for key, item in d["layouts"].items():
            if item["status"] != "measured":
                continue
            assert item["connected"] and k in item["windows"]
            if item["assessment"] == "fail":
                continue
            assert item["cat_clear"] and item["return_clear"]
            assert item["cat_hits"] == item["return_hits"] == 0
            assert item["return_lots"] and item["road_lot"] in key.split("+")
            if not item["gates"]["steep"]["pass"]:
                assert item["steep_review"] and item["assessment"] != "pass"
            if item["shortfall"]:
                assert -5 <= item["shortfall"]["margin"] < 0
        best = d["best_high_corner"]
        if best:
            assert d["highest_edge_lot"] in best.split("+")
            assert d["layouts"][best]["assessment"] != "fail"
            assert all(d["comparison_routes"][best].values())


def test_reference_parity_and_caps():
    audit = m.read(m.OUT / "audit.json")
    assert 0 < audit["meter_bytes"] <= audit["limit"] == 2**31
    assert audit["free_bytes"] >= 5 * 2**30
    check = audit["parity"]
    item = packet(check["site"])["layouts"][check["layout"]]
    assert {k: item[k] for k in check["reference"]} == check["reference"]
    assert item["return_m"] == 241.3807373046875


def test_improvement_uses_exact_measured_set_and_scoped_handoff():
    for entry in m.read(m.OUT / "handoff.json"):
        d = packet(entry["parent"])
        key = m.n.key(entry["lots"])
        assert key == d["best_high_corner"] == d["selected"]
        v = d["layouts"][key]
        parent = m.n.key(d["parent_lots"])
        assert (
            m.rank(key, v) < m.rank(parent, d["layouts"][parent])
            or d["layouts"][parent]["assessment"] == "fail"
        )
        assert v["status"] == "measured"
        assert d["parent_land_status"] == "no resort or club evidence"
        assert entry["checks"] == d["alternative_checks"]
        assert entry["checks"]["legal_access"] == "unknown"
        for field in entry.keys() - {"checks", "parent", "lots"}:
            assert entry[field] == v[field]
    gallatin = packet(m.IDS[0])
    pair = gallatin["layouts"][gallatin["selected"]]
    assert pair["road_link"]["connected"] and pair["road_m"] == 0
    assert pair["assessment"] == "steep terrain review"
    park = packet(m.IDS[3])
    assert len(park["selected"].split("+")) == 3
    assert park["layouts"][park["selected"]]["days"] > 6
