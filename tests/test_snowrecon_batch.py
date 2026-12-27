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
