import io
import sys
from pathlib import Path
from unittest.mock import patch

import shapely as sh
from test_snowrecon_parcels_src import sample

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_batch as batch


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
    assert targets["version"] == 2
    assert [len(targets[k]) for k in batch.KINDS] == [359, 81, 1067]
    assert batch.number(list(plots.values())[::-1], batch.read(batch.ID_BOOK)) == plots
    assert "HB-010" not in plots and "HB-010" in batch.read(batch.ID_BOOK)
    assert any(r["failed"] == "relief" and r["vertical_m"] == 147.88 for r in data["near_misses"])
    for pid in ("HB-001", "HB-003", "HB-008"):
        assert plots[pid]["parcel_count"] == 1
    assert plots["HB-004"]["area_ha"] == 82.8789
    assert plots["HB-011"]["forest_office_m"] == 2.23
    csv = batch.handoff(plots)
    assert "EPSG:32654" in csv and "HB-006 + HB-007" in csv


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
    assert cached_payload(TARGETS)["version"] == 2
    monkeypatch.setattr(sys, "argv", [
        "scan", "--targets", TARGETS, "--mode", "parcel_first",
        "--open-kind", "open,open_except_parcels", "--dry-run",
    ])
    with patch.object(batch, "diagnostic") as diagnostic:
        batch.scan.main()
    diagnostic.assert_called_once_with(Path(TARGETS), ["open", "open_except_parcels"])
