import pytest
import shapely as sh

import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_batch as batch
    import snowrecon_replay as replay
    import snowrecon_scan as scan


def test_public_only():
    assert scan.public_rdcl(dict(rdCtg="市町村道", state="通常部"))
    for category, state in (("その他", "通常部"), ("市区町村道等", "通常部"),
                            ("国道", "建設中"), ("都道府県道", "")):
        assert not scan.public_rdcl(dict(rdCtg=category, state=state))


@pytest.mark.parametrize("metres", [800, 900, 1000, 1001])
def test_access(monkeypatch, metres):
    monkeypatch.setattr(batch.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(batch.core, "from_metres", lambda g, crs: g)
    def line(x):
        return sh.LineString([(x, -1), (x, 1)])
    roads = sh.STRtree([line(1200), line(metres)])
    roads.rdcl = {1: dict(rdCtg="市町村道")}
    monkeypatch.setattr(roads, "query", lambda _: [0, 1])
    hit = batch.access((0, 0), roads, details=True)
    assert hit["road_src"] == "gsi_rdcl" and hit["distance_m"] == metres
    assert replay.access_ok(hit) == (metres <= 1000)


def test_municipalities():
    a, b, c = ("後志", "ニセコ町"), ("後志", "留寿都村"), ("胆振", "壮瞥町")
    polygons = {a: sh.box(0, 0, 1, 1), b: sh.box(1, 0, 2, 1), c: sh.box(2, 0, 3, 1)}
    lots = [(g, town) for town, g in polygons.items()]
    enabled = {"allow_near_miss_replay": True}
    assert not replay.municipalities(lots[:2], polygons)
    assert not replay.municipalities(lots[:1], polygons, policy={"allow_near_miss_replay": False})
    assert replay.municipalities(lots[:2], polygons, policy=enabled)["handoff_lane"] == "verify-doyu"
    assert not replay.municipalities(lots, polygons, policy=enabled)
    assert not replay.municipalities([(polygons[a], b)], polygons, policy=enabled)
    assert not replay.municipalities([(sh.box(-.1, 0, 1, 1), a)], polygons, policy=enabled)


def test_preserve():
    old = dict(failed="road")
    row = replay.annotate(old, "road")
    assert row.pop("replayed") == {"gate": "road", "verdict": "rejected"}
    assert row == old


def test_filtered_tile_and_nearest_source(monkeypatch):
    import json
    # Synthetic metric offsets from an existing HB point, never a production input.
    point = sh.Point(next(iter(batch.read(replay.BATCH)["plots"].values()))["run"][-1])
    crs = batch.core.local_crs(point)
    x, y = batch.core.to_metres(point, crs).coords[0]

    def line(m):
        return batch.core.from_metres(sh.LineString([(x+m, y-10), (x+m, y+10)]), crs)

    def feature(distance, category, state="通常部"):
        return dict(geometry=sh.geometry.mapping(line(distance)),
                    properties=dict(rdCtg=category, state=state, rnkWidth="3m未満"))

    raw = json.dumps(dict(features=[feature(300, "その他"), feature(200, "国道", "建設中"),
                                   feature(900, "市町村道")])).encode()
    monkeypatch.setattr(scan, "road_tile", lambda key: raw)
    monkeypatch.setattr(replay.inputs, "RDCL", "fixture-missing.json")
    manifest = {}
    tree = scan.gsi_road_index(point, manifest=manifest)
    assert len(tree.geometries) == 1
    combined = scan.combined_roads(sh.STRtree([line(1200)]), tree)
    hit = batch.access(point, combined, details=True)
    assert hit["road_src"] == "gsi_rdcl" and hit["distance_m"] == pytest.approx(900)
    assert manifest[hit["tile"]] == hit["sha256"] == batch.hashlib.sha256(raw).hexdigest()
    assert set(hit) == set("basis road_src rdCtg state rnkWidth point distance_m tile sha256".split())
    assert batch.access(point, scan.combined_roads(sh.STRtree([line(800)]), tree),
                        details=True)["road_src"] == "osm"


def test_replay_has_only_closed_verdicts():
    from collections import Counter
    data = batch.read(replay.BATCH)
    results = [row["replayed"] for row in data["near_misses"] if "replayed" in row]
    assert all(set(r) == {"gate", "verdict"} and r["verdict"] == "rejected" for r in results)
    assert Counter(r["gate"] for r in results) == {"road": 6, "return": 4, "coverage": 5}


@pytest.mark.parametrize("lane", replay.inputs.REPLAY_LANES)
def test_replay_requires_explicit_publication_policy(lane):
    from snowrecon_bst_publish import publish
    inputs = replay.inputs
    assert batch.read("scripts/snowrecon_policy.json")["allow_near_miss_replay"] is False
    row = dict(lane=lane)
    for value in (None, False, 1, "true"):
        assert not inputs.ready(row, {"allow_near_miss_replay": value})
    assert not inputs.ready(row, {})
    inputs.require_replay_policy([row], {"allow_near_miss_replay": True})
    with pytest.raises(ValueError, match="allow_near_miss_replay"):
        publish({"plots": {}}, [row])
    with pytest.raises(ValueError, match="allow_near_miss_replay"):
        batch.publish({"plots": {"fixture": row}})


def test_mixed_town_cannot_bypass_boundary_lane():
    row = {"municipality": "ニセコ町 / 留寿都村"}
    enabled = {"allow_near_miss_replay": True}
    assert not replay.inputs.replay_allowed(row, enabled)
    assert not replay.inputs.replay_allowed(dict(row, lane="replay-access"), enabled)
    row.update(lane="replay-boundary")
    assert not replay.inputs.replay_allowed(row, {})
    assert replay.inputs.replay_allowed(row, enabled)
