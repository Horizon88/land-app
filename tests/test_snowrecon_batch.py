import io
import sys
from pathlib import Path
from unittest.mock import patch

import shapely as sh
from test_snowrecon_parcels_src import sample

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_batch as batch
    import snowrecon_bst as bst
    import snowrecon_tohoku as region
    import snowrecon_merge as merge
    import snowrecon_tbar as tbar
    import snowrecon_inputs as inputs


def test_split_and_edge():
    lots = [sh.box(i, 0, i + 1, 1) for i in range(4)]
    tree = sh.STRtree([lots[2]])
    clear, forest = batch.filter_lots(lots, tree, sh.STRtree([]))
    assert clear == [0, 1, 3] and forest == [2]
    groups = batch.scan.components(clear, [(0, 1)])
    assert max(groups, key=len) == [0, 1]
    assert batch.edge(sh.union_all(lots[:2]), [lots[2]]) == 1


def test_agriculture_even_sliver():
    lots = [sh.box(i, 0, i + 1, 1) for i in range(2)]
    assert batch.filter_lots(lots, sh.STRtree([]), sh.STRtree([sh.box(0, 0, 0.000001, 1)])) == ([1], [])


def test_public_lot_fields():
    xml = sample().decode().replace("<筆>", "<筆><大字名>試験</大字名><地番>1-2</地番>")
    ((_, fields),) = batch.scan.parcels.polygons(io.BytesIO(xml.encode()), labels=True)
    assert fields == {"所在": "試験", "地番": "1-2"}


def test_growth_and_relief():
    assert list(batch.grow([0, 1], {0: {1}, 1: {0}}, [(200, 300), (151, 201)])) == []
    assert list(batch.grow([0, 1], {0: {1}, 1: {0}}, [(200, 300), (150, 201)])) == [[0, 1]]


def test_ids_and_exclusions():
    assert {"MP-01", "RB-002", "RN-07"} <= batch.excluded()
    rows = [dict(mesh="64400001", area_ha=2), dict(mesh="64400001", area_ha=1)]
    assert batch.number(rows) == batch.number(rows[::-1])
    assert batch.number(rows)["HB-001"]["area_ha"] == 1


def test_gap_requires_mapped_strip():
    a, b = sh.box(0, 0, 10, 10), sh.box(25, 0, 35, 10)
    # Project from a local UTM window, retain the measured gap.
    from shapely.affinity import translate

    def mapped(g):
        return batch.core.from_metres(translate(g, 500000, 4800000), 32654)

    lots = [mapped(a), mapped(b)]
    assert not batch.graph(lots, sh.STRtree([]))
    road = mapped(sh.LineString([(17, -10), (17, 20)]))
    assert batch.graph(lots, sh.STRtree([road])) == [(0, 1)]


def test_reject_extra_personal_fields():
    import pytest
    import check_snowrecon_privacy as privacy

    data = batch.read("data/snowrecon_batch.json")
    sent = batch.read("data/snowrecon_handoff.json")
    for key in ("owner", "address", "氏名", "所有者"):
        row = data["plots"]["HB-001"]["parcels"][0]
        row[key] = ""
        with pytest.raises(ValueError):
            privacy.check_batch(data, sent)
        del row[key]
    with pytest.raises(ValueError):
        privacy.check_batch(data, dict(sent, recipient=""))


def test_published_batches_are_new_and_disjoint():
    data = batch.read("data/snowrecon_batch.json")
    plots = batch.read("docs/snowrecon_plots.geojson")["features"]
    old = [
        sh.geometry.shape(f["geometry"]).buffer(0)
        for f in plots
        if f["properties"]["deck"] != "hokkaido-batch"
    ]
    for pid, r in data["plots"].items():
        g = sh.union_all([sh.geometry.shape(p) for p in r["parcel_geometries"]])
        assert not any(batch.scan.substantial_overlap(g, h) for h in old if g.intersects(h))
        assert r["floor"] == "pass" and r["cat"] and r["tbar"]
        old.append(g)


def test_sheet_fragments_are_gated_as_one_lot():
    ref = {"所在": "試験", "地番": "1"}
    a, b = sh.box(0, 0, 1, 1), sh.box(1, 0, 2, 1)
    ((lot, fields),) = batch.whole_lots([(a, ref), (b, ref)])
    assert fields == ref and lot.equals(a.union(b))
    assert batch.filter_lots([lot], sh.STRtree([b]), sh.STRtree([])) == ([], [0])
    assert batch.filter_lots([lot], sh.STRtree([]), sh.STRtree([b])) == ([], [])


def test_point_and_short_edges_do_not_connect():
    def box(x, y):
        return batch.core.from_metres(sh.box(500000 + x, 4800000 + y, 500031 + x, 4800031 + y), 32654)

    a = box(0, 0)
    for offset in (31, 26):
        assert not batch.graph([a, box(31, offset)], sh.STRtree([]))
    assert batch.graph([a, box(31, 0)], sh.STRtree([])) == [(0, 1)]


def test_v2_inventory_and_reserved_ids():
    data = batch.read("data/snowrecon_batch.json")
    plots = data["plots"]
    targets = batch.read(batch.TARGET)
    assert targets["version"] == 3
    targets = targets["v2"]
    assert targets["version"] == 2
    assert [len(targets[k]) for k in batch.KINDS] == [365, 205, 1067]
    assert batch.number(list(plots.values())[::-1], batch.read(batch.ID_BOOK)) == plots
    assert "HB-010" not in plots and "HB-010" in batch.read(batch.ID_BOOK)
    assert any(r["failed"] == "relief" and r["vertical_m"] == 147.88 for r in data["near_misses"])
    for pid in ("HB-001", "HB-003", "HB-008"):
        assert plots[pid]["parcel_count"] == 1
    assert plots["HB-004"]["area_ha"] == 82.8789
    assert plots["HB-011"]["forest_office_m"] == 2.23
    csv = batch.handoff(plots)
    assert "EPSG:32654" in csv and "HB-006" not in csv


def test_mixed_seam_discards_linework():
    lot = sh.box(0, 0, 30, 30)
    mixed = sh.GeometryCollection([sh.box(30, 0, 40, 12), sh.LineString([(30, 12), (30, 30)])])
    assert batch.shared_edge(lot, mixed) == 12


def test_xml_replay_rejects_partial_sheet(monkeypatch):
    import hashlib
    import pytest

    raw = b"fixture"
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(batch, "read", lambda _: [{"url": "fixture", "sha256": digest}])
    monkeypatch.setattr("subprocess.check_output", lambda _: raw)
    ref = {"所在": "試験", "地番": "1"}
    a, b = sh.box(0, 0, 1, 1), sh.box(1, 0, 2, 1)
    monkeypatch.setattr(batch.scan.parcels, "archive_polygons", lambda *args, **kw: [(a, ref), (b, ref)])
    row = dict(parcels=[ref], parcel_geometries=[sh.geometry.mapping(a)])
    with pytest.raises(ValueError, match="unmatched MOJ"):
        batch.verify_archive((digest, [row]))
    row["parcel_geometries"] = [sh.geometry.mapping(sh.union_all([a, b]))]
    assert batch.verify_archive((digest, [row])) == 1


def test_graph_repairs_invalid_projection_without_mutating_lot():
    # A noded seam that crosses itself in the projected copy.
    valid = sh.box(0, 0, 20, 20)
    crossed = sh.Polygon([(20, 0), (40, 20), (40, 0), (20, 20)])
    with patch.object(batch.core, "to_metres", side_effect=lambda arr, crs: arr.copy()):
        assert batch.graph([valid, crossed], sh.STRtree([])) == [(0, 1)]
    assert not crossed.is_valid


def test_regionless_diagnostic_uses_merged_opportunity_targets(monkeypatch):
    from snowrecon_inputs import TARGETS, cached_payload

    assert batch.TARGET == batch.ROOT / TARGETS
    assert cached_payload(TARGETS)["version"] == 3
    monkeypatch.setattr(sys, "argv", [
        "scan", "--targets", TARGETS, "--mode", "parcel_first",
        "--open-kind", "open,open_except_parcels", "--dry-run",
    ])
    with patch.object(batch, "diagnostic") as diagnostic:
        batch.scan.main()
    diagnostic.assert_called_once_with(Path(TARGETS), ["open", "open_except_parcels"])


def test_honshu_prefectures_and_manifest():

    manifest = {Path(r["url"]).name[:5]: r for r in batch.read("scripts/snowrecon_moj2026.json")}
    assert set(region.PREFS) == {"03", "05", "20"}
    for code in region.TOWNS:
        assert code[:2] in batch.land.PREFS and code[:2] in batch.permits.HONSHU_CODES
        assert len(manifest[code]["sha256"]) == 64 and manifest[code]["bytes"] > 0
    with (
        patch.object(region, "checked", side_effect=Path),
        patch("snowrecon_forest.load_kind", return_value=[]) as forest,
        patch.object(batch.permits, "features", return_value=[]) as permits,
        patch.object(batch.land, "features", return_value=[]) as land,
    ):
        for pref in region.PREFS:
            region.layers(pref, sh.box(0, 0, 1, 1))
            assert {c.args[1] for c in forest.call_args_list[-2:]} == {"kokuyu", "hoan"}
            assert forest.call_args.args[0].name == f"A13-15_{pref}_GML.zip"
            assert not forest.call_args.kwargs["simplify"]
            assert permits.call_args.args[0].name == f"A12-15_{pref}_GML.zip"
            assert {c.args[0].name[:3] for c in land.call_args_list[-5:]} == {
                "A10",
                "A11",
                "A15",
                "W01",
                "W09",
            }


def test_honshu_lead_rules():
    import numpy as np

    a = sh.box(140, 39, 140.001, 39.001)
    b = sh.box(140.001, 39, 140.002, 39.001)
    outline = a.union(b)
    assert not region.match("HON-003", outline, a)
    rows = [(g, {"所在": "試験", "地番": str(i)}, "0" * 64) for i, g in enumerate((a, b), 1)]
    empty = sh.STRtree([])
    idx = (empty, sh.STRtree([b]), [], empty, empty, empty)
    z = np.array([[0.0, 49.0], [100.0, 149.0]])
    samples = (z, np.ones_like(z, dtype=bool), 10, "DEM5A")
    with (
        patch.object(region, "permit", return_value={"permit_profile": "light"}),
        patch.object(region, "snow", return_value={"floor_v1": "fail", "floor_v2": "pass"}),
        patch.object(batch.terrain, "elevation_grid", return_value=samples),
        patch.object(batch.terrain, "minimum", return_value=(0, [140, 39])),
    ):
        result = region.resolve("HON-003", outline, rows, idx, "05")
        assert result["farm"] == 1 and result["failed"] == "relief"
        assert result["vertical_m"] == 149 and result["pref_forest"] == "verify via registry"
        assert [p["地番"] for p in result["parcels"]] == ["1"]
        line = {1: {"geometry": [{"lon": 140, "lat": 39.0005}, {"lon": 140.002, "lat": 39.0005}]}}
        corridor = region.corridor(line, {"osm_ids": [1]})
        assert not corridor.intersects(sh.Point(140, 39.002))
        with patch.object(region, "sustained", side_effect=[True, False]):
            result = region.resolve("HON-027", corridor, rows, (empty, empty, [], empty, empty, empty), "20")
            assert [p["地番"] for p in result["parcels"]] == ["2"]


def test_honshu_budget_and_policy():
    import pytest

    region.enforce_budget(range(600))
    with pytest.raises(ValueError):
        region.enforce_budget(range(601))
    with patch.object(batch.climate, "load_mesh", side_effect=lambda codes, _: dict.fromkeys(codes, 157)):
        assert region.snow([140, 39]) == {"floor_v1": "fail", "floor_v2": "pass"}
        assert batch.floor("", [140, 39], region="Tohoku") == "fail"


def test_honshu_registry_fails_closed():
    from copy import deepcopy

    row = deepcopy(batch.read("data/snowrecon_batch.json")["plots"]["HB-001"])
    row.update(region="Honshu", pref_forest="verify via registry", floor_v1="pass", floor_v2="pass")
    (card,) = merge.batch_cards({"plots": {"HB-099": row}})
    assert card["rg"] == "Honshu" and card["jp_bonus"]["base_clear"] is False
    assert card["batch"]["pref_forest"] == "verify via registry"


def test_lead_privacy_and_unverified_status():
    import check_snowrecon_privacy as privacy
    import pytest

    data = batch.read("data/snowrecon_batch.json")
    sent = batch.read("data/snowrecon_handoff.json")
    lead = data["honshu_leads"]["HON-003"]
    for k, v in [("base_clear", True), ("地番", "1"), ("氏名", "試験"), ("住所", "試験")]:
        lead[k] = v
        with pytest.raises(ValueError):
            privacy.check_batch(data, sent)
        del lead[k]
    lead["pref_forest"] = "clear"
    with pytest.raises(ValueError):
        privacy.check_batch(data, sent)


def test_direct_mesh_selection_uses_depth_without_fitted_crossing():
    # Missing observations and cells below both floors are excluded.
    area = sh.box(141, 39, 141.05, 39.01)
    with (
        patch.object(
            batch.climate, "load_mesh", side_effect=lambda codes, _: dict(zip(sorted(codes), [125, 126, 230]))
        ),
        patch.object(batch.climate, "invert", side_effect=AssertionError),
    ):
        cells = region.snow_cells(area)
    assert len(cells) == 2
    assert all(area.covers(g) for g in cells.values())


def test_shizukuishi_independent_of_station_radius():
    data = batch.read("data/snowrecon_batch.json")
    counts = data["funnel"]
    assert counts["雫石町"]["cells"] == 264
    assert counts["雫石町"]["tiles"] and counts["雫石町"]["parcels"]
    assert all(counts[k]["cells"] == 0 for k in ("盛岡市", "滝沢市"))
    assert sum(counts[k]["tiles"] for k in region.TOWNS.values()) <= 600


def test_unrounded_honshu_return_kept_as_near_miss():
    g = sh.box(140, 39, 140.001, 39.001)
    evidence = dict(
        terrain=dict(return_15_25_m=150, steep_sustained=False, steep_max_run_m=0),
        run=[[140, 39.001], [140, 39]],
        drop=160,
    )
    rows = [(g, {"所在": "試験", "地番": "1"}, "0" * 64)]
    with (
        patch.object(batch, "access", return_value=(1, [140, 39])),
        patch.object(batch, "floor", return_value="pass"),
        patch.object(batch, "status", return_value="none"),
        patch.object(batch, "measured_return", return_value=149.875),
        patch.object(tbar, "calculate", return_value=({"tbar_ok": True}, None)),
        patch.object(batch.routes, "prefetch"),
        patch.object(batch.routes, "calculate", return_value={"cat": {"feasible": True}}),
    ):
        failures, row = batch.screen("雫石町", g, evidence, rows, [], [None] * 6, region="Tohoku")
    assert failures == ["return"]
    assert row["failed"] == "return" and row["return_m"] == 149.875
    assert "parcels" not in row and "geometry" not in row


def test_honshu_failure_rows_reconcile():
    from collections import Counter

    data = batch.read("data/snowrecon_batch.json")
    for town in region.TOWNS.values():
        stats = data["funnel"][town]
        near = [r for r in data["near_misses"] if r.get("region") == "Honshu" and r["municipality"] == town]
        failed = Counter(r["failed"] for r in near)
        assert len(near) + stats["passed"] == stats["relief_pass"]
        assert all(stats[k] == n for k, n in failed.items())
        assert failed["return"] == stats.get("primary_return", 0) + stats.get("pair_return", 0)
        assert all(r["return_m"] < 150 for r in near if r["failed"] == "return")


def test_hokkaido_replay_keeps_honshu():
    from copy import deepcopy

    data = deepcopy(batch.read(inputs.BATCH))
    data["plots"]["other"] = {"region": "Honshu"}
    with (
        patch.object(sys, "argv", ["batch", "--region", "hokkaido"]),
        patch.object(inputs, "cached_payload", return_value=data),
        patch.object(batch, "publish") as publish,
    ):
        batch.main()
    publish.assert_called_once_with(data)
    assert "geometry" in data["plots"]["HB-001"]
    assert "geometry" not in data["plots"]["other"]


def test_regional_prepare_rejects_stale_shared_inputs():
    import pytest

    assert "--region japan --prepare" in inputs.PRODUCTS[inputs.BATCH][1]
    for name in ("hokkaido", "honshu"):
        with (
            patch.object(sys, "argv", ["batch", "--region", name, "--prepare"]),
            patch.object(inputs, "cached_payload", side_effect=ValueError("stale")),
            patch.object(batch, "publish") as publish,
            pytest.raises(ValueError, match="stale"),
        ):
            batch.main()
        publish.assert_not_called()


def test_registry_scope_and_gates():
    from snowrecon_merge import batch_cards

    data = batch.read("data/snowrecon_batch.json")
    cells = batch.verify_cells(batch.VERIFY_TOWNS)
    assert len(cells) == len(set(cells)) == 926
    cards = {r["snowrecon_id"]: r for r in batch_cards(data)}
    verify = {k for k, r in data["plots"].items() if r["municipality"] in batch.VERIFY_TOWNS}
    assert not verify and sum("lane" not in c["batch"] for c in cards.values()) == 14
    assert all(card["jp_bonus"]["base_clear"] is True for card in cards.values())
    lots = [sh.box(0, 0, 1, 1), sh.box(1, 0, 2, 1)]
    assert batch.filter_lots(lots, sh.STRtree([sh.box(0, 0, 0.001, 1)]), sh.STRtree([])) == ([1], [0])


def test_polygon_evidence_supersedes_registry(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setattr(batch, "ROOT", tmp_path)
    path = tmp_path / batch.DOYU_POLYGONS
    path.parent.mkdir()
    path.touch()
    with pytest.raises(ValueError, match="doyu-polygons"):
        batch.registry_mode()


def test_companion_requires_unverified_doyu_and_zero_forest():
    row = dict(base_clear="unverified", doyu_basis="unverified", kokuyu_pct=0,
               hoan_pct=0, doyu_muni="蘭越町")
    rows = batch.companion({"a": row, "b": dict(row, hoan_pct=1),
                            "c": dict(row, doyu_basis=None), "d": dict(row, base_clear=True)}, [])
    assert list(rows) == ["a"]
    assert not rows["a"]["parcels"]
    assert "resolve before lookup" in rows["a"]["outline"]


def test_legacy_references_require_exact_union():
    result = batch.legacy_companion()
    assert result == batch.read("data/snowrecon_batch.json")["companion"]
    assert result["MP-03"]["parcels"]
    assert result["RN-06"]["parcels"] == []  # outline differs from the parcel union
    assert "HON-003" not in result


def registry_fixture():
    # Exercise the pending lane even when all actual sites are withdrawn.
    data = batch.read(inputs.BATCH)
    row = data["plots"]["HB-001"]
    row.update(batch.registry_mode(), lidar_coverage="partial", lidar_m=None,
               lidar_return_5m=None, lidar_return_10m=150, resort="niseko", resort_km=1,
               view_targets=[], view_clear_m={})
    return data, row


def test_registry_cannot_be_promoted_by_cached_data():
    import pytest
    import check_snowrecon_privacy as privacy

    data, row = registry_fixture()
    card = next(merge.batch_cards(data))
    assert card["jp_bonus"]["base_clear"] == "unverified"
    assert card["batch"]["pref_forest"] == "verify via registry"
    assert card["handoff_lane"] == "verify-doyu"
    row["base_clear"] = True
    with pytest.raises(ValueError, match="registry-only lane"):
        privacy.check_batch(data, batch.read("data/snowrecon_handoff.json"))


def test_ski_gate_and_unrounded_dem1a():
    g = sh.box(0, 0, 1, 1)
    crossing = sh.STRtree([sh.LineString([(-1, .5), (2, .5)])])
    edge = sh.STRtree([sh.LineString([(0, 0), (0, 1)])])
    row = dict(handoff_lane="verify-doyu", land_use="none", lidar_coverage="full")
    with patch.object(batch, "lidar_returns", return_value=[149.6447, 151.05]):
        assert batch.review_gate(row, g, crossing) == "active_resort"
        assert batch.review_gate(row, g, edge) == "lidar_return"
        row["lidar_coverage"] = "partial"
        assert batch.review_gate(row, g, edge) == "lidar_return"
    for spans, expected in [([127.45, 177.84], "lidar_return"), ([None, 149.99], "lidar_return"),
                            ([149.99, None], "lidar_return"), ([None, 150], None), ([150, 150], None)]:
        with patch.object(batch, "lidar_returns", return_value=spans):
            assert batch.review_gate(row, g, edge) == expected


def test_withdrawals_and_watcher():
    import csv

    data = batch.read(inputs.BATCH)
    withdrawn = {r["reserved_id"]: r for r in data["near_misses"] if "reserved_id" in r}
    assert set(withdrawn) == {"HB-016", "HB-017", "HB-018", "HB-019", "HB-020",
                              "HB-022", "HB-023", "HB-024", "HB-027", "HB-028", "HB-030"}
    assert withdrawn.keys() <= batch.read(batch.ID_BOOK).keys()
    assert not withdrawn.keys() & data["plots"].keys()
    hb16 = withdrawn["HB-016"]
    assert hb16["failed"] == "lidar_return" and hb16["lidar_coverage"] == "partial"
    assert round(hb16["lidar_return_5m"], 2) == 127.45
    assert round(hb16["lidar_return_10m"], 2) == 177.84
    assert withdrawn["HB-019"]["failed"] == "active_resort"
    assert withdrawn["HB-018"]["special_zone_m"] == 1.1
    assert withdrawn["HB-020"]["lidar_return_5m"] < 150
    rows = list(csv.DictReader(io.StringIO(batch.handoff(data["plots"]))))
    for row in rows:
        assert row["id"] not in withdrawn
        revision = inputs.RETURN_MAP_REV if "lane" in data["plots"][row["id"]] else inputs.MAP_REV
        assert revision in row["map_link"]
        assert row["lane"] != "verify-doyu"
    fixture, _ = registry_fixture()
    assert "HB-001" not in batch.handoff(fixture["plots"])


def test_low_margin_view_suppressed():
    data, site = registry_fixture()
    site.update(view_targets=["yotei"], view_clear_m={"yotei": 3.15})
    card = next(merge.batch_cards(data))
    assert not card["view_targets"] and not card["jp_bonus"]["resort_view"]


def test_graded_switchbacks_and_cliff():
    import numpy as np

    width = 180 / np.tan(np.radians(30))
    spacing = width / 63
    x, y = np.meshgrid(np.linspace(0, width, 64), np.arange(32) * spacing)
    xy = np.column_stack([x.ravel(), y.ravel()])
    z = 180 * (1 - x.ravel() / width)
    metrics, _ = batch.terrain.diagnose(z.reshape(x.shape), np.ones_like(x, bool), spacing, "DEM5A")
    assert metrics["return_15_25_m"] == 0
    outline = sh.box(-6, -6, 321, 161)
    path = batch.shortest_track(xy, z, outline.buffer(-5))
    assert z[path[0]] - z[path[-1]] == 180
    assert np.ptp(xy[path, 1]) > 0
    assert batch.track_metrics(xy[path], z[path], outline)["return_graded_m"] == 180
    narrow = xy[:, 1] == 0
    assert batch.shortest_track(xy[narrow], -x.ravel()[narrow] * np.tan(np.radians(40)), outline) is None
    import pytest
    with pytest.raises(ValueError):
        batch.track_metrics(xy[path], z[path], outline.difference(sh.box(150, -10, 160, 170)))


def test_return_frontier():
    lots = [sh.box(0, 0, 100, 100), sh.box(100, 0, 140, 100), sh.box(140, 0, 200, 100)]
    assert batch.grow_return([0], lots, {0: {1}, 1: {0, 2}, 2: {1}},
                             lambda g: g.bounds[2] + 10) == ([0, 1], 150)


def test_preview_policy():
    row = batch.read(inputs.BATCH)["plots"]["HB-029"]
    assert merge.batch_policy(row, {}) == ("pending", False)
    assert merge.batch_policy(row, {"regions": {"Kamikawa": "v2"}}) == ("pass", False)
    assert merge.batch_policy(row, {"return_graded": True}) == ("pending", True)


def test_return_publication_audit():
    import json
    import re

    data = batch.read(inputs.BATCH)
    baseline = [r for r in data["near_misses"] if r["failed"] == "return"
                and r["municipality"] not in batch.VERIFY_TOWNS]
    assert len(data["return_audit"]) == len(baseline) == 53
    for seed, audit in zip(baseline, data["return_audit"]):
        assert audit["mesh"] == seed["mesh"]
        if audit["status"].startswith("HB-"):
            row = data["plots"][audit["status"]]
            assert row["seed_mesh"] == seed["mesh"] and row["municipality"] == seed["municipality"]
            assert row["seed_count"] == seed["parcel_count"]
            if row["grown"]:
                assert row["return_m"] >= 150 and row["area_ha"] <= seed["area_ha"] * 1.5
            else:
                assert row["return_graded_m"] >= 150 and row["return_m"] == seed["return_m"]
    assert not re.search(r"owner|address|recipient", json.dumps(data), re.I)
    assert all(set(lot) == {"所在", "地番", "area_m2"} for r in data["plots"].values() for lot in r["parcels"])


def test_subrounding_xml_seam_is_order_independent():
    a = sh.box(0, 0, 20, 20)
    b = sh.box(2, 19.9999, 20, 40)
    assert 0 < a.intersection(b).area < .005
    assert batch.shared_edge(a, b) == batch.shared_edge(b, a) >= batch.MIN_SHARED_M


def test_dem1a_grid_decisions_and_exclusions():
    data = batch.read(inputs.BATCH)
    withdrawn = {r["reserved_id"]: r for r in data["near_misses"] if "lane" in r}
    assert [r["steep_m"] for r in withdrawn["HB-027"]["lidar_grids"]] == [110, 108]
    assert withdrawn["HB-027"]["failed"] == "lidar_steep"
    assert withdrawn["HB-024"]["park_zone"] == inputs.TOYA_PARK
    for pid in ("HB-023", "HB-027", "HB-030"):
        row = withdrawn[pid]
        assert row["return_m"] >= 150
        assert all(g["return_m"] < 150 for g in row["lidar_grids"])
        assert inputs.lidar_failure(row)
    assert withdrawn["HB-030"]["failed"] == "lidar_return"
    for pid in ("HB-022", "HB-024", "HB-028"):
        assert withdrawn[pid]["failed"] == "lidar_track"
    for pid, row in data["plots"].items():
        if "lane" in row:
            assert row["return_mode"] == "graded" and inputs.lidar_failure(row) is None
            assert merge.batch_policy(row, {})[1] is False


def test_policy_never_overrides_lidar():
    from copy import deepcopy

    row = deepcopy(batch.read(inputs.BATCH)["plots"]["HB-029"])
    approved = {"regions": {"Kamikawa": "v2"}, "return_graded": True}
    for changes in (dict(lidar_min_deg=7.999), dict(lidar_max_deg=25.001),
                    dict(lidar_track_m=149.99), dict(lidar_grids=[])):
        assert merge.batch_policy(dict(row, **changes), approved) == ("fail", False)
    row.update(return_mode="natural", return_m=180)
    a, b = row["lidar_grids"]
    a["valid"] -= 1
    a["covered"] -= 1
    b["return_m"] = 149.999
    assert inputs.lidar_failure(row) == "lidar_return"
    b["return_m"] = 150
    assert inputs.lidar_failure(row) is None
    a["steep_m"] = 100
    assert inputs.lidar_failure(row) == "lidar_steep"


def test_bad_native_pitch_eliminates_dem5a_edge():
    import numpy as np

    xy = np.array([[0., 0.], [30., 0.]])
    inset = sh.box(-1, -1, 31, 1)
    z = np.array([10., 0.])
    assert batch.shortest_track(xy, z, inset) == [0, 1]
    assert batch.shortest_track(xy, z, inset, (z, z, np.array([15., 0.]))) is None


def test_bst_forest_and_construction():
    base, slope = sh.box(0, 0, 200, 200), sh.box(0, 200, 200, 600)
    assert bst.roles([base, slope], sh.STRtree([slope]), sh.STRtree([]), sh.STRtree([])) == ([0], [1])
    assert bst.roles([base, slope], sh.STRtree([slope]), sh.STRtree([]), sh.STRtree([slope])) == ([0], [])
    line = sh.LineString([(100, 10), (100, 180)])
    crossing = sh.LineString([(100, 10), (100, 400)])
    assert bst.contained(base, line, None)
    assert not bst.contained(base, crossing, None)
    assert not bst.contained(base, line, crossing)


def test_bst_valley_dem1a_and_policy(monkeypatch):
    import numpy as np
    from rasterio.transform import from_origin

    # Synthetic metres. Natural 18.4 degree descent, 180 m in 540 m.
    base = sh.box(0, 0, 200, 200)
    union = base.union(sh.box(0, 200, 200, 543))
    lidar = batch.lidar
    def surface(g):
        return None, None, 1, (180 if g == union else 66), "0" * 64

    def grid(g, raw, src, step, origin_offset=(0, 0)):
        height = (540 if g == union else 198) // step + 1
        z = np.repeat(np.arange(height, dtype=float)[:, None], 66, axis=1) * step / 3
        return z, from_origin(0, height * step, step, step), np.ones_like(z, dtype=bool)

    monkeypatch.setattr(lidar, "surface", surface)
    monkeypatch.setattr(lidar, "resample", grid)
    monkeypatch.setattr(lidar.core, "to_metres", lambda geom, crs: geom)
    assert inputs.terrain_failure(lidar.verify(base)) == "relief"
    metrics = lidar.verify(union, graded=batch.graded_return, graded_within=base)
    assert metrics["return_1a"] == 180 and metrics["graded_1a"] is None
    row = dict(metrics, lane=bst.LANE, base_ha=4, skithru_ha=6.86, base_clear=True,
               base_parcels=[{}], skithru_parcels=[{}], cat=True, tbar=True, road_m=0,
               floor="pass", land_use="none", permit="light", return_mode="natural")
    assert inputs.terrain_failure(row) is None
    assert not inputs.ready(row, {}) and not inputs.ready(row, {"allow_skithrough": False})
    assert inputs.ready(row, {"allow_skithrough": True})
    monkeypatch.setattr(lidar, "surface", lambda g: (None, None, .99, 180, "0" * 64))
    row.update(lidar.verify(union))
    assert inputs.terrain_failure(row) == "pending"
    assert not inputs.ready(row, {"allow_skithrough": True})


def test_bst_parcel_roles_and_privacy():
    import json
    row = next(iter(batch.read(inputs.BATCH)["plots"].values()))
    refs = row["parcels"]
    split = dict(lane=bst.LANE, base_parcels=refs[:1], skithru_parcels=refs[1:])
    assert inputs.parcel_refs(split) == refs
    assert all(set(lot) == {"所在", "地番", "area_m2"} for lot in inputs.parcel_refs(split))
    assert "owner" not in json.dumps(split).lower()


def test_bst_role_csv_and_card(monkeypatch):
    import csv
    import json
    plots = batch.read(inputs.BATCH)["plots"]
    pid, original = next((key, row) for key, row in plots.items()
                         if inputs.ready(row, {}) and len(row["parcels"]) > 1)
    row = original.copy()
    refs = row.pop("parcels")
    row.update(lane="base+skithrough", base_parcels=refs[:-1], skithru_parcels=refs[-1:],
               base_ha=4, skithru_ha=2, skithru_share=1/3, base_clear=True, return_mode="natural",
               resort=None, resort_km=None)
    card, = merge.batch_cards({"plots": {pid: row}})
    assert card["handoff_lane"] == "bst" and not card["batch"]["bst_ready"]
    assert "parcels" not in card and inputs.parcel_refs(dict(card, lane=row["lane"])) == refs
    assert not list(csv.DictReader(inputs.batch_csv({pid: row}, set()).splitlines()))
    policy = inputs.ROOT / "scripts/snowrecon_policy.json"
    read = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda p: inputs.encode_policy({"allow_skithrough": True})
                        if p == policy else read(p))
    handoff = list(csv.DictReader(inputs.batch_csv({pid: row}, set()).splitlines()))
    assert [r["role"] for r in handoff] == ["base"] * (len(refs)-1) + ["skithru"]
    assert "no clearing" in handoff[-1]["check"]
    assert "cat track through 保安林" in handoff[-1]["check"]
    assert [r["地番"] for r in handoff] == [p["地番"] for p in refs]


def test_bst_preview_includes_v2_limit_and_unresolved_parcel_cells():
    groups = batch.read("docs/snowrecon_opportunity.json")["cells"]
    # Run 64 remains open-only. Run 66 rechecks unresolved lots against MOJ XML.
    for town, counts in zip(bst.PREVIEW, [(20, 37, 2), (6, 42, 11), (1, 10, 5), (1, 3, 0)]):
        kinds = ("open", "limit", "open_except_parcels")
        assert tuple(len(batch.preview_cells([town], [k])) for k in kinds) == counts
        selected = batch.preview_cells([town], batch.KINDS)
        expected = {code for r in groups if r["town"] == town and r["v2"] == "pass"
                    and r.get("resumed_from", r["screen"]) in {"open", "limit", "no_parcel", "parcel_unknown"}
                    for code in r["codes"]}
        assert set(selected) == expected and len(selected) == sum(counts)


def test_bst_pending_logs_native_fraction_and_diagnosis(monkeypatch, capsys):
    base, ski = sh.box(0, 0, 200, 200), sh.box(0, 200, 200, 600)
    monkeypatch.setattr(batch.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(batch, "status", lambda g, indices: "none")
    monkeypatch.setattr(batch.lidar, "prefetch", lambda g: None)
    for ratio, reason in [(.9999, "partial_coverage"), (1., "empty_diagnosis")]:
        stats = batch.Counter(bases=1)
        with patch.object(batch.lidar, "verify", return_value=dict(terrain_basis="dem5a (no lidar)",
                                                                  coverage_ratio=ratio)):
            assert bst.evaluate(bst.PREVIEW[0], [(base, {}, None)], [(ski, {}, None)],
                                None, sh.STRtree([]), stats) is None
        assert stats[reason] == stats["pending"] == 1 and stats["coverage"] == 0
        assert capsys.readouterr().out.strip() == f"Pending 美瑛町 base 1 {reason} coverage_ratio {ratio}"


def test_bst_adjacent_bases_get_one_growth_outcome(monkeypatch, capsys):
    # Synthetic metres. Only the upper half touches the ski-through lot.
    low, high, ski = (sh.box(0, y, 200, y+100) for y in (0, 100, 200))
    monkeypatch.setattr(batch.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(batch.core, "local_crs", lambda g: None)
    monkeypatch.setattr(batch, "read", lambda path: {"features": []})
    monkeypatch.setattr(batch, "status", lambda g, idx: "none")
    empty = sh.STRtree([])
    indices = (sh.STRtree([ski]), empty, None, None, None, empty)
    rows = [(g, {}, True) for g in (low, high, ski)]
    for heights, reason in [
        ({high: (10, 20), low: (11, 15), ski: (20, 40)}, "chain_under_3ha"),
        ({high: (10, 20), low: (0, 15), ski: (10, 19)}, "no_higher_slope"),
        ({high: (10, 20), low: (0, 15)}, "no_slope_height"),
        ({high: (10, 20), low: (0, 15), ski: (20, 40)}, None),
    ]:
        monkeypatch.setattr(batch, "heights_for", lambda lots: {
            i: heights[g] for i, g in enumerate(lots) if g in heights})
        stats = batch.Counter()
        grown = list(bst.assemblies(rows, indices, empty, stats, name=bst.PREVIEW[0]))
        assert stats["adjacent"] == 1
        log = capsys.readouterr().out
        if reason:
            assert not grown and stats[reason] == 1
            assert log.strip() == f"Ungrown 美瑛町 base 1 {reason}"
        else:
            assert len(grown) == 1 and not log


def test_batch_distance_privacy():
    import pytest
    import check_snowrecon_privacy as privacy

    manifest = batch.read("docs/shards/manifest.json")
    cards = [r for r in batch.read("docs/" + manifest["views"]["snowrecon"]["path"])
             if r.get("deck") == "hokkaido-batch"]
    assert privacy.check_batch_distances([]) == {}
    assert privacy.check_batch_distances(cards)
    with pytest.raises(ValueError, match="batch distances"):
        privacy.check_batch_distances(cards + [cards[0]])
    cards[0]["ski_r"] = "unreviewed text"
    with pytest.raises(ValueError, match="batch distances"):
        privacy.check_batch_distances(cards)


def test_northern_inventory_preserves_base_only_and_excludes_limit():
    import pytest
    targets = batch.read(batch.TARGET)
    assert [len(batch.town_targets(targets["v2"], [k], batch.TOWNS)) for k in batch.KINDS] == [359, 81, 1067]
    north = batch.town_targets(targets, batch.NORTH_KINDS, batch.NORTHERN)
    assert len(set(north)) == 244 and not set(north).intersection(targets["limit"])
    funnel = batch.read(inputs.BATCH)["northern"]
    assert list(funnel) == batch.NORTHERN
    assert [r["cells"] for r in funnel.values()] == [40, 60, 14, 2, 0, 3, 31, 0, 87, 0, 0, 7, 0]
    assert bst.TOWN_SECONDS == 2700
    with pytest.raises(ValueError):
        bst.windows(["枝幸町", "枝幸町"], northern=True)


def test_northern_order_and_timeouts(monkeypatch):
    import signal
    towns = ["枝幸町", "天塩町", "和寒町"]
    seen, alarms = [], []
    windows = [(n, [None], sh.box(0, 0, 1, 1)) for n in towns[::-1] if n != "天塩町"]
    monkeypatch.setattr(bst, "windows", lambda names, northern: windows)
    monkeypatch.setattr(signal, "alarm", alarms.append)
    monkeypatch.setattr(signal, "signal", lambda *args: None)
    monkeypatch.setattr(batch, "layers", lambda mask: None)
    monkeypatch.setattr(bst, "public_index", lambda mask: None)
    monkeypatch.setattr(batch, "ski_index", lambda: None)
    monkeypatch.setattr(bst, "assemblies", lambda *args, name: seen.append(name) or [])
    with patch("concurrent.futures.ProcessPoolExecutor"):
        bst.run(towns, northern=True, audit=lambda *args: None)
    assert seen == ["枝幸町", "和寒町"]
    assert alarms == [2700, 0, 2700, 0]


def test_northern_source_replay(tmp_path, monkeypatch):
    """Opt in with the reviewed Hokkaido caches and original MOJ archives."""
    import os
    import pytest
    if not os.environ.get("SNOWRECON_REPLAY_NORTH"):
        pytest.skip("requires Hokkaido source archives and GSI tiles")
    import snowrecon_handoff_audit as audit

    monkeypatch.setattr(audit, "ROOT", tmp_path)
    (tmp_path / "docs/snowrecon_neighbors").mkdir(parents=True)
    checked = []

    def inspect(name, ordinal, lower, upper, indices, pistes):
        assert (name, ordinal) == ("中頓別町", 12)
        parts = [g for g, _, _ in lower + upper]
        union = sh.union_all(parts)
        base = sh.union_all(parts[:len(lower)])
        metrics = batch.lidar.verify(union, graded=batch.graded_return, graded_within=base)
        assert metrics["coverage_ratio"] == 1
        assert metrics["relief_1a"] == 40.38
        assert len(metrics["return_msr"]["estimates"]) == 16
        assert round(metrics["return_msr"]["median"], 2) == 17.91
        assert not batch.lidar.natural_pass(metrics["return_msr"])
        digest, = {h for _, _, h in lower + upper}
        crs = batch.core.local_crs(union)

        def refs(lots):
            return [dict(所在=p["所在"], 地番=p["地番"],
                         area_m2=round(batch.core.to_metres(g, crs).area, 2)) for g, p, _ in lots]

        row = dict(lane=bst.LANE, municipality=name, parcel_count=len(parts),
                   base_parcels=refs(lower), skithru_parcels=refs(upper),
                   parcel_geometries=[sh.geometry.mapping(g) for g in parts],
                   area_ha=batch.core.to_metres(union, crs).area / 10000,
                   chiban_source="MOJ 2026 XML " + digest)
        source = audit.archive((digest, [row]))
        result = audit.audit("sample", row, dict(geometry=sh.geometry.mapping(union)), source, {})
        checked.append((result["status"], result["parcels"]))

    bst.run(["中頓別町"], northern=True, audit=inspect)
    assert checked == [("ok", 3)]


def test_belt_delta_separates_active_and_kamikawa_preview():
    targets = batch.read(batch.TARGET)
    kinds = batch.NORTH_KINDS
    active = set(batch.town_targets(targets, kinds, batch.BELT_TOWNS))
    old = set(batch.town_targets(targets["v2"], kinds, batch.BELT_TOWNS))
    delta = set(batch.resumed_cells(batch.BELT_TOWNS))
    preview = set(batch.resumed_cells(bst.PREVIEW))
    assert delta.isdisjoint(old)
    assert delta - preview == active - old
    assert len(delta) == 402 and len(preview) == 126
    assert not active.intersection(preview)
    assert not set(batch.resumed_cells(batch.VERIFY_TOWNS))


def test_belt_command_only_publishes_complete_order(monkeypatch):
    command = ["batch", "--region", "hokkaido", "--mode", "bst", "--towns"]
    with patch.object(bst, "run") as run:
        monkeypatch.setattr(sys, "argv", command + [",".join(reversed(batch.BELT_TOWNS))])
        batch.main()
        run.assert_called_once_with(batch.BELT_TOWNS, resumed=True)
    with patch.object(bst, "run") as run:
        monkeypatch.setattr(sys, "argv", command + ["美瑛町", "--targets-since", "v2"])
        batch.main()
        run.assert_called_once_with(["美瑛町"], resumed=True)
