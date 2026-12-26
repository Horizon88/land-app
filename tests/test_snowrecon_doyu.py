"""R3 district geometry and recovery checks, without live services."""
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

import fiona
from pyproj import Geod
import pytest
from shapely.geometry import Polygon, box, mapping, shape
from shapely.ops import transform

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_forest as forest
    import snowrecon_doyu_watch as watch


def test_gsi_mesh_64424000():
    # GSI TKY2JGD.par v2.1.1, Tokyo 43 N 142 E, offsets in arcseconds.
    tr, shift = forest.datum_transform(30172)
    point = tr.transform(-20380.748531, -111048.817526)
    error = Geod(ellps="GRS80").inv(*point, 142-13.47313/3600, 43+8.89850/3600)[2]
    print(f"GSI 64424000 {shift} error {error:.3f} m")
    assert error <= (2 if shift == "TKY2JGD" else 15)


def test_district(tmp_path):
    code = "1991300"
    square = box(-100, -111100, 100, -110900)
    with fiona.open(tmp_path/"kanriku.shp", "w", driver="ESRI Shapefile", crs="EPSG:30172",
                    schema=dict(geometry="Polygon", properties={"unused": "int"})) as src:
        src.write(dict(geometry=mapping(square), properties={"unused": 42}))
    archive = tmp_path/(code + ".zip")
    with zipfile.ZipFile(archive, "w") as z:
        for path in tmp_path.glob("kanriku.*"):
            z.write(path, "nested/" + path.name)
        z.writestr("林小班.shp", b"must never open")
    tr, shift = forest.datum_transform(30172)
    centre = transform(forest.METRIC, transform(tr.transform, square)).centroid
    feature, method = forest.district_feature(code, archive, centre.buffer(2000))
    assert method == shift
    assert set(feature["properties"]) == {"kanriku_code", "vintage", "source_url", "sha256"}
    assert "unused" not in json.dumps(feature)
    poly = transform(forest.METRIC, shape(feature["geometry"]))
    assert poly.area == pytest.approx(40000, rel=.01)
    x, y = centre.x, centre.y

    def check(dx):
        lot = box(x+dx, y-20, x+dx+40, y+20)
        return forest.screened_gate(lot, Polygon(), Polygon(), ("後志", "蘭越町"),
                                    poly, code+"/2021", shift)

    blocked = check(0)
    assert blocked["base_clear"] is False and blocked["block_basis"] == "doyu"
    assert check(600)["base_clear"] is True
    assert check(101)["base_clear"] == "unverified"
    clipped, _ = forest.district_feature(code, archive, centre.buffer(50))
    assert transform(forest.METRIC, shape(clipped["geometry"])).area < 8000


def test_watch():
    assert watch.maintenance("現在、メンテナンス<b>作業中</b>のため、ダウンロードをご利用いただけません")
    assert not watch.maintenance("道有林 ダウンロード")
    with patch.object(watch, "urlopen") as get:
        get.return_value.__enter__.return_value.status = 200
        assert watch.head("1991200") == 200
        assert get.call_args.args[0].method == "HEAD"
        get.side_effect = watch.HTTPError("", 503, "", {}, None)
        assert watch.head("1991200") == 503
        get.side_effect = OSError()
        assert watch.head("1991200") == 0
    report = dict(dns_ok=True, http={"1991200": 200}, maintenance_notice=False)
    with patch.object(watch.subprocess, "check_output", side_effect=[watch.TITLE+"\n", ""]), \
            patch.object(watch.subprocess, "run") as create:
        watch.notify(dict(report, maintenance_notice=True))
        watch.notify(dict(report, dns_ok=False))
        watch.notify(dict(report, http={"1991200": 503}))
        watch.notify(report)
        create.assert_not_called()
        watch.notify(report)
        create.assert_called_once()


def test_offline_copy_and_privacy(tmp_path, monkeypatch):
    from scripts import check_snowrecon_privacy as privacy
    from scripts import snowrecon_inputs as inputs

    data = tmp_path / "data"
    data.mkdir()
    (tmp_path / "docs").mkdir()
    for name in (inputs.WINNERS, inputs.OUTLINES, inputs.PLOTS, forest.POOL, inputs.DOYU_TABLE):
        (tmp_path / name).write_text("{}")
    watch_path = data / watch.WATCH.name
    report = json.loads(watch.WATCH.read_bytes())
    watch_path.write_text(json.dumps(report))
    mirror = tmp_path / "docs" / watch.WATCH.name
    mirror.write_bytes(watch_path.read_bytes())
    copy = tmp_path / inputs.DOYU_POLYGONS
    monkeypatch.setattr(forest, "COPY", copy)
    monkeypatch.setattr(forest, "clip_inputs", lambda: inputs.stamp(
        (inputs.WINNERS, inputs.OUTLINES, inputs.PLOTS, forest.POOL), tmp_path))
    monkeypatch.setattr(forest, "download", lambda code, cache: cache)
    monkeypatch.setattr(forest, "clip_mask", Polygon)

    def fixture(code, path, mask):
        geo = mapping(box(141, 43, 141.01, 43.01)) if code == "1991200" else None
        props = dict(kanriku_code=code, vintage="R3", source_url=watch.url(code), sha256="0"*64)
        return dict(type="Feature", properties=props, geometry=geo), "helmert"

    monkeypatch.setattr(forest, "district_feature", fixture)
    assert inputs.DOYU_POLYGONS not in inputs.dependencies(inputs.FOREST, tmp_path)
    copy.write_text(forest.build_copy(tmp_path))
    assert inputs.DOYU_POLYGONS in inputs.stamped(inputs.FOREST, {}, tmp_path)["_inputs"]
    (_, polygons), method = forest.load_doyu()
    assert method == "helmert" and len(polygons) == 1
    privacy.check_doyu(data)
    watch_path.write_text(json.dumps(dict(report, unexpected=True)))
    mirror.write_bytes(watch_path.read_bytes())
    with pytest.raises(ValueError):
        privacy.check_doyu(data)
    watch_path.write_text(json.dumps(report))
    mirror.write_bytes(watch_path.read_bytes())
    contents = json.loads(copy.read_bytes())
    contents["features"][0]["properties"]["extra"] = "reject"
    copy.write_text(json.dumps(contents))
    with pytest.raises(ValueError):
        privacy.check_doyu(data)
    (tmp_path / inputs.PLOTS).write_text("changed")
    with pytest.raises(ValueError, match="stale"):
        forest.load_doyu()


def test_unreachable_preserves_data(tmp_path, monkeypatch):
    monkeypatch.setattr(forest, "COPY", tmp_path/"copy.geojson")
    monkeypatch.setattr(forest, "FOREST_PATH", tmp_path/"forest.json")
    monkeypatch.setattr(sys, "argv", ["forest", "--doyu-polygons", "--cache", str(tmp_path)])
    with patch.object(forest.urllib.request, "urlopen", side_effect=OSError()):
        with pytest.raises(SystemExit, match="server unreachable"):
            forest.main()
    assert not list(tmp_path.iterdir())
